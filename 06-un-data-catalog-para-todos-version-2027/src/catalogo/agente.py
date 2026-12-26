"""El agente: un cliente MCP y un modelo, sin framework. Es el del experimento 04, con dos cambios:
la consulta es obligatoria en la respuesta y la cifra va sin redondear.

Recibe la pregunta, ve las herramientas del servidor MCP más una propia, `responder`,
y llama herramientas hasta responder. La respuesta siempre es estructurada (cifra o "no puedo"),
así que la compara el código y no otro modelo.
"""
from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from openai import APIConnectionError, APITimeoutError, OpenAI

from . import config

INSTRUCCIONES = """Eres el analista de datos de una empresa. Respondes preguntas de negocio sobre su \
data warehouse usando solo las herramientas que tienes. No conoces los datos de antemano. \
Lee la descripción de cada herramienta y usa la que mejor sirva a la pregunta. Tienes como \
máximo {pasos} pasos: no los gastes explorando de más.

Termina siempre llamando a la herramienta `responder`, una sola vez:
- Si los datos permiten responder, entrega la cifra exacta, sin redondear (un solo número), y la consulta que la calculó.
- Si los datos no permiten responder la pregunta tal como está, marca no_puedo y explica qué falta.

Responde en español.""".format(pasos=config.MAX_PASOS)

RESPONDER = {
    "type": "function",
    "function": {
        "name": "responder",
        "description": "Entrega la respuesta final a la pregunta. Llámala una sola vez, al terminar.",
        "parameters": {
            "type": "object",
            "properties": {
                "no_puedo": {"type": "boolean",
                             "description": "true si los datos no permiten responder la pregunta"},
                "cifra": {"type": ["number", "null"],
                          "description": "La respuesta, un solo número sin separadores de miles. null si no_puedo"},
                "unidad": {"type": "string", "description": "Unidad de la cifra: pedidos, USD, %, unidades…"},
                "consulta": {"type": "string", "description": "La consulta o los pasos que dieron la cifra"},
                "explicacion": {"type": "string", "description": "Una o dos frases para quien preguntó"},
            },
            "required": ["no_puedo", "cifra", "unidad", "consulta", "explicacion"],
        },
    },
}


@dataclass
class Respuesta:
    cerrada: bool = False          # llamó a `responder`
    no_puedo: bool = False
    cifra: float | None = None
    unidad: str = ""
    consulta: str = ""
    explicacion: str = ""
    pasos: int = 0                 # llamadas al modelo
    herramientas: list[str] = field(default_factory=list)
    sql: list[str] = field(default_factory=list)      # cada consulta que corrió, para revisar de dónde sale la cifra
    segundos: float = 0.0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    error: str = ""

    def como_dict(self) -> dict:
        return asdict(self)


def herramienta_openai(tool: Any) -> dict:
    """Una herramienta MCP en el formato de herramientas de la API de OpenAI."""
    return {"type": "function", "function": {
        "name": tool.name,
        "description": (tool.description or "")[:4000],
        "parameters": getattr(tool, "input_schema", None) or {"type": "object", "properties": {}},
    }}


def texto_resultado(resultado: Any) -> str:
    partes = []
    for c in getattr(resultado, "content", []) or []:
        partes.append(getattr(c, "text", None) or json.dumps(c.model_dump(), ensure_ascii=False, default=str))
    texto = "\n".join(partes) or "(sin contenido)"
    if getattr(resultado, "is_error", False) or getattr(resultado, "isError", False):
        texto = "ERROR: " + texto
    if len(texto) > config.MAX_TEXTO_HERRAMIENTA:
        texto = texto[: config.MAX_TEXTO_HERRAMIENTA] + f"\n… (recortado, {len(texto)} caracteres en total)"
    return texto


def a_numero(valor: Any) -> float | None:
    """La cifra puede llegar como número o como texto con formato; si no se lee, queda None."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return float(valor)
    texto = str(valor).strip().replace(" ", "").replace("%", "").replace("$", "").replace("USD", "")
    entero, _, decimales = texto.partition(",")
    miles_con_coma = texto.count(",") == 1 and "." not in texto and len(decimales) == 3 and entero not in ("", "0", "-0")
    if texto.count(",") >= 1 and "." in texto and texto.rfind(",") > texto.rfind("."):
        texto = texto.replace(".", "").replace(",", ".")      # 6.746.078,77
    elif texto.count(",") == 1 and not miles_con_coma and texto.count(".") != 1:
        texto = texto.replace(".", "").replace(",", ".")      # 63,1 o 0,631
    else:
        texto = texto.replace(",", "")                        # 6,746,078.77 o 1,200
    try:
        return float(texto)
    except ValueError:
        return None


def _cerrar(r: Respuesta, args: dict) -> None:
    r.cerrada = True
    r.no_puedo = bool(args.get("no_puedo"))
    r.cifra = None if r.no_puedo else a_numero(args.get("cifra"))
    if not r.no_puedo and r.cifra is None:
        r.error = f"cifra ilegible: {args.get('cifra')!r}"
    r.unidad = str(args.get("unidad") or "")
    r.consulta = str(args.get("consulta") or "")
    r.explicacion = str(args.get("explicacion") or "")


async def preguntar(pregunta: str, cliente_mcp: Any, modelo: OpenAI, herramientas: list[dict]) -> Respuesta:
    """Corre una pregunta de punta a punta. Los fallos quedan en Respuesta.error, salvo que Ollama no responda:
    eso no lo hizo el agente, así que detiene la medición y la pregunta queda pendiente."""
    r = Respuesta()
    inicio = time.monotonic()
    mensajes: list[dict] = [{"role": "system", "content": INSTRUCCIONES},
                            {"role": "user", "content": pregunta}]
    recordado = False
    try:
        while r.pasos < config.MAX_PASOS and time.monotonic() - inicio < config.TIEMPO_MAX_PREGUNTA:
            r.pasos += 1
            salida = modelo.chat.completions.create(model=config.MODELO, messages=mensajes,
                                                    tools=[*herramientas, RESPONDER],
                                                    extra_body={"reasoning_effort": config.RAZONAMIENTO})
            if salida.usage:
                r.tokens_entrada += salida.usage.prompt_tokens
                r.tokens_salida += salida.usage.completion_tokens
            msj = salida.choices[0].message
            llamadas = msj.tool_calls or []
            mensajes.append({"role": "assistant", "content": msj.content or "",
                             "tool_calls": [c.model_dump() for c in llamadas] or None})
            if not llamadas:
                if recordado:
                    break
                recordado = True
                mensajes.append({"role": "user", "content": "Termina llamando a la herramienta responder."})
                continue
            for c in llamadas:
                nombre = c.function.name
                r.herramientas.append(nombre)
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                if nombre == "responder":
                    _cerrar(r, args)
                    return r
                if "sql" in args:
                    r.sql.append(str(args["sql"]))
                try:
                    texto = texto_resultado(await cliente_mcp.call_tool(nombre, args))
                except Exception as e:  # el error de la herramienta lo ve el modelo, como lo vería un usuario
                    texto = f"ERROR: {type(e).__name__}: {e}"[: config.MAX_TEXTO_HERRAMIENTA]
                mensajes.append({"role": "tool", "tool_call_id": c.id, "content": texto})
        if not r.cerrada and not r.error:
            r.error = "no cerró: se acabaron los pasos o el tiempo"
    except APIConnectionError as e:
        if not isinstance(e, APITimeoutError):
            raise RuntimeError("Ollama dejó de responder. Ábrelo y retoma con: make preguntar") from e
        r.error = "el modelo no respondió a tiempo"
    except Exception as e:
        r.error = f"{type(e).__name__}: {e}"[:500]
    finally:
        r.segundos = round(time.monotonic() - inicio, 2)
    return r
