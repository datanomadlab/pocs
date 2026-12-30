"""Servidor MCP con dos herramientas: ver las tablas y consultarlas. Entra al catálogo como `agente`.

Es el mismo en las dos vueltas. Si las tablas tienen descripciones, vienen del catálogo; si no, solo
van los nombres y los tipos. Uso: python -m catalogo.servidor_mcp
"""
from __future__ import annotations

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

from . import config, definiciones, polaris
from .motores import DuckDB, ErrorMotor

MAX_FILAS = 50
SOLO_LECTURA = ToolAnnotations(read_only_hint=True)


def texto_tabla(t: dict) -> str:
    cabeza = t["tabla"] + (f": {t['descripcion']}" if t["descripcion"] else "")
    columnas = [f"  {c['nombre']} {c['tipo']}" + (f": {c['descripcion']}" if c["descripcion"] else "")
                for c in t["columnas"]]
    return "\n".join([cabeza, *columnas])


def crear() -> MCPServer:
    yo = polaris.identidades()["agente"]
    motor = DuckDB({"agente": yo})
    # Sin acceso a los archivos del equipo: el agente solo ve lo que Polaris le abre.
    motor.conexion("agente").execute(f"USE {config.CATALOGO}.{config.VENTAS}; "
                                     "SET disabled_filesystems = 'LocalFileSystem'; SET lock_configuration = true")
    servidor = MCPServer("catalogo")

    @servidor.tool(annotations=SOLO_LECTURA)
    def ver_tablas() -> str:
        """Todas las tablas que puedes consultar, con sus columnas, tipos y la descripción que tenga el catálogo."""
        http = polaris.sesion(yo.cliente, yo.secreto)
        return "\n\n".join(texto_tabla(definiciones.de_la_tabla(http, config.VENTAS, t))
                           for t in polaris.listar(http, config.VENTAS))

    @servidor.tool(annotations=SOLO_LECTURA)
    def consultar(sql: str) -> str:
        """Corre una consulta SQL de solo lectura (dialecto de DuckDB) y devuelve hasta 50 filas."""
        try:
            filas = motor.ejecutar(sql, como="agente")
        except ErrorMotor as e:
            return f"ERROR: {e}"
        cuerpo = "\n".join(" | ".join(str(v) for v in f) for f in filas[:MAX_FILAS])
        return cuerpo + (f"\n… {len(filas) - MAX_FILAS} filas más" if len(filas) > MAX_FILAS else "") or "(sin filas)"

    return servidor


if __name__ == "__main__":
    crear().run()
