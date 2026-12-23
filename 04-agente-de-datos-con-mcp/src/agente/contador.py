"""Proxy delante de Ollama que anota los tokens de cada llamada al modelo.

Las tres rutas llaman al modelo, pero Auto-Ontology lo hace también por dentro (su propio agente
y sus embeddings), donde el cliente no ve los tokens. Si todo el tráfico pasa por aquí, el costo
por pregunta se cuenta igual en las tres: se suman las llamadas entre el inicio y el fin de cada
pregunta, que se corren de a una.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx

from . import config

REGISTRO = config.DATOS / "tokens.jsonl"
_cerrojo = threading.Lock()


def _anotar(registro: Path, fila: dict) -> None:
    with _cerrojo, registro.open("a", encoding="utf-8") as f:
        f.write(json.dumps(fila) + "\n")


def _uso(cuerpo: bytes) -> dict:
    """Saca 'usage' de una respuesta JSON o del último evento SSE que lo traiga."""
    texto = cuerpo.decode("utf-8", errors="replace").strip()
    candidatos = [texto] if texto.startswith("{") else [
        linea[5:].strip() for linea in texto.splitlines() if linea.startswith("data:")]
    for c in reversed(candidatos):
        try:
            uso = json.loads(c).get("usage")
        except (json.JSONDecodeError, AttributeError):
            continue
        if uso:
            return uso
    return {}


def _ajustar_embeddings(cuerpo: bytes) -> bytes:
    """Pide vectores del largo que espera Auto-Ontology."""
    try:
        pedido = json.loads(cuerpo)
    except json.JSONDecodeError:
        return cuerpo
    if not isinstance(pedido, dict):
        return cuerpo
    pedido.setdefault("dimensions", config.DIMENSIONES_EMBEDDINGS)
    return json.dumps(pedido).encode()


def _ajustar(cuerpo: bytes) -> bytes:
    """Fija el modo del modelo en toda llamada de chat y, si es por streaming, pide el uso al final.

    El modo (con o sin la etapa de razonamiento) se fija aquí y no en cada cliente para que las
    tres rutas, y el agente interno de Auto-Ontology, usen el modelo exactamente igual.
    """
    try:
        pedido = json.loads(cuerpo)
    except json.JSONDecodeError:
        return cuerpo
    if not isinstance(pedido, dict):
        return cuerpo
    pedido["reasoning_effort"] = config.RAZONAMIENTO
    if pedido.get("stream"):
        pedido["stream_options"] = {**(pedido.get("stream_options") or {}), "include_usage": True}
    return json.dumps(pedido).encode()


def manejador(destino: str, registro: Path) -> type[BaseHTTPRequestHandler]:
    cliente = httpx.Client(base_url=destino, timeout=httpx.Timeout(900.0, connect=10.0))

    class Proxy(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args) -> None:  # silencioso: el registro va a tokens.jsonl
            pass

        def _reenviar(self) -> None:
            largo = int(self.headers.get("content-length") or 0)
            cuerpo = self.rfile.read(largo) if largo else b""
            if self.path.endswith("/chat/completions"):
                cuerpo = _ajustar(cuerpo)
            elif self.path.endswith("/embeddings"):
                cuerpo = _ajustar_embeddings(cuerpo)
            cabeceras = {k: v for k, v in self.headers.items()
                         if k.lower() not in ("host", "content-length", "connection", "accept-encoding")}
            inicio = time.time()
            recibido = bytearray()
            with cliente.stream(self.command, self.path, content=cuerpo, headers=cabeceras) as r:
                self.send_response(r.status_code)
                for k, v in r.headers.items():
                    if k.lower() not in ("content-length", "transfer-encoding", "connection", "content-encoding"):
                        self.send_header(k, v)
                self.send_header("transfer-encoding", "chunked")
                self.end_headers()
                for trozo in r.iter_raw():
                    recibido.extend(trozo)
                    self.wfile.write(f"{len(trozo):x}\r\n".encode() + trozo + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            uso = _uso(bytes(recibido))
            _anotar(registro, {"inicio": inicio, "fin": time.time(), "ruta": self.path,
                               "entrada": uso.get("prompt_tokens", 0),
                               "salida": uso.get("completion_tokens", 0)})

        do_POST = _reenviar
        do_GET = _reenviar

    return Proxy


def servir(puerto: int = config.PUERTO_CONTADOR, destino: str = config.OLLAMA,
           registro: Path = REGISTRO) -> ThreadingHTTPServer:
    registro.parent.mkdir(parents=True, exist_ok=True)
    # Solo en este equipo. Docker Desktop lleva host.docker.internal a 127.0.0.1 del Mac, así que
    # los contenedores de Auto-Ontology lo alcanzan sin abrirlo a la red.
    servidor = ThreadingHTTPServer(("127.0.0.1", puerto), manejador(destino, registro))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


def tokens_entre(inicio: float, fin: float, registro: Path = REGISTRO) -> tuple[int, int, int]:
    """Tokens de entrada, de salida y llamadas al modelo que empezaron dentro de [inicio, fin]."""
    if not registro.exists():
        return 0, 0, 0
    entrada = salida = llamadas = 0
    for linea in registro.read_text(encoding="utf-8").splitlines():
        fila = json.loads(linea)
        if inicio <= fila["inicio"] <= fin and "chat/completions" in fila["ruta"]:
            entrada += fila["entrada"]
            salida += fila["salida"]
            llamadas += 1
    return entrada, salida, llamadas
