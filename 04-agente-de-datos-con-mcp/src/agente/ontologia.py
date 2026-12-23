"""Auto-Ontology: se instala, se le apunta la bodega, compila su ontología sola y atiende al agente por MCP.

Corre en Docker (cuatro servicios) con el mismo modelo local que el agente, a través del contador de
tokens. Nadie edita ni certifica la ontología: la ruta mide lo que da el borrador automático.

Su MCP solo acepta usuarios que inician sesión por OAuth en el navegador; no hay token para el
servidor. Aquí el flujo se completa sin navegador con la cuenta de administrador local: se inicia
sesión, se acepta el consentimiento y el código vuelve al cliente MCP, como lo haría el navegador.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import shutil
import socket
import subprocess
import time
import urllib.parse as up
from pathlib import Path

import httpx
import httpx2

from . import config

ADMIN = "admin@example.com"
ESPERA_COMPILACION = 3 * 3600  # segundos: con un modelo local de 9B tarda, y es parte de lo que se mide
ALCANCE = "openid profile email offline_access"
REDIRECCION = "http://127.0.0.1:9/callback"  # nunca se abre: el código se lee de la respuesta


def _env(ruta: Path) -> dict[str, str]:
    return dict(linea.split("=", 1) for linea in ruta.read_text().splitlines()
                if "=" in linea and not linea.startswith("#"))


def _docker(*args: str, repo: Path = config.ONTOLOGIA_DATOS, capturar: bool = False) -> str:
    r = subprocess.run(["docker", "compose", *args], cwd=repo, text=True,
                       capture_output=capturar, check=False)
    if r.returncode != 0:
        raise RuntimeError(f"docker compose {' '.join(args)} falló. ¿Está Docker Desktop abierto?\n{r.stderr or ''}")
    return r.stdout or ""


def escribir_env(repo: Path) -> None:
    """Configura los cuatro modelos de Auto-Ontology hacia el contador, con claves nuevas al azar."""
    modelo_por = f"http://host.docker.internal:{config.PUERTO_CONTADOR}/v1"
    clave = secrets.token_hex(16)
    lineas = {
        "POSTGRES_HOST": "localhost", "POSTGRES_PORT": "5432", "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": secrets.token_hex(16), "POSTGRES_DATABASE": "auto_ontology",
        "CONNECTION_STRINGS": "duckdb:////datos/bodega.duckdb",
        "PGADMIN_EMAIL": ADMIN, "PGADMIN_PASSWORD": secrets.token_hex(12),
        "APP_URL": config.AUTO_ONTOLOGY_WEB, "AUTO_ONTOLOGY_MCP_PUBLIC_URL": "http://localhost:3003",
        "INGESTION_SERVICE_URL": "http://localhost:3002",
        "AUTO_ONTOLOGY_ADMIN_EMAIL": ADMIN, "AUTO_ONTOLOGY_ADMIN_PASSWORD": clave,
        "AUTH_SECRET": secrets.token_urlsafe(32), "DATOS_LAB": str(config.DATOS),
        # Un modelo local responde más lento que uno en la nube: 120 s, el valor por defecto, no alcanza.
        "LLM_INVOKE_TIMEOUT_S": "600",
    }
    for rol, modelo in (("DEFAULT_MODELS", config.MODELO), ("REASONING", config.MODELO),
                        ("NON_REASONING", config.MODELO), ("EMBED", config.MODELO_EMBEDDINGS),
                        ("RERANK", config.MODELO)):
        lineas |= {f"{rol}_API_KEY": "ollama", f"{rol}_ENDPOINT": modelo_por, f"{rol}_MODEL": modelo}
    (repo / ".env").write_text("".join(f"{k}={v}\n" for k, v in lineas.items()))
    # La bodega entra a los contenedores en solo lectura.
    (repo / "docker-compose.override.yml").write_text(
        "services:\n"
        "  auto-ontology:\n    volumes:\n      - ${DATOS_LAB}:/datos:ro\n"
        "  ingestion-service:\n    volumes:\n      - ${DATOS_LAB}:/datos:ro\n")


def instalar() -> None:
    """Clona Auto-Ontology en el commit fijado y construye sus imágenes. No se repite si ya está."""
    repo = config.ONTOLOGIA_DATOS
    if not (repo / ".git").exists():
        subprocess.run(["git", "clone", "-q", config.AUTO_ONTOLOGY_REPO, str(repo)], check=True)
        subprocess.run(["git", "-c", "advice.detachedHead=false", "checkout", "-q",
                        config.AUTO_ONTOLOGY_COMMIT], cwd=repo, check=True)
    if not (repo / ".env").exists():
        escribir_env(repo)
    _docker("build", "-q")


SERVICIOS = ("postgres", "auto-ontology", "ingestion-service", "auto-ontology-frontend")


def levantar() -> None:
    _docker("up", "-d", "--wait", *SERVICIOS)


def bajar(borrar_datos: bool = False) -> None:
    if (config.ONTOLOGIA_DATOS / "docker-compose.yml").exists():
        _docker("down", *(["-v"] if borrar_datos else []))


def sesion() -> httpx.Client:
    """Una sesión de navegador como el administrador local."""
    clave = _env(config.ONTOLOGIA_DATOS / ".env")["AUTO_ONTOLOGY_ADMIN_PASSWORD"]
    s = httpx.Client(base_url=config.AUTO_ONTOLOGY_WEB, headers={"origin": config.AUTO_ONTOLOGY_WEB},
                     timeout=60)
    for _ in range(30):
        try:
            r = s.post("/api/auth/sign-in/email", json={"email": ADMIN, "password": clave})
            if r.status_code == 200:
                return s
        except httpx.TransportError:
            pass
        time.sleep(5)
    raise RuntimeError("No se pudo iniciar sesión en Auto-Ontology en http://localhost:3000")


def estado(s: httpx.Client) -> dict:
    return s.get("/api/semantic-compilation/status").json()


def compilar(s: httpx.Client, mostrar=print) -> float:
    """Activa la compilación semántica y espera a que termine. Devuelve los segundos que tomó."""
    inicio = time.time()
    if estado(s).get("calculated"):
        return 0.0
    s.put("/api/configurations/semantic-compilation", json={"enabled": True}).raise_for_status()
    ultimo = ""
    while time.time() - inicio < ESPERA_COMPILACION:
        e = estado(s)
        if e.get("calculated") and not e.get("running"):
            return time.time() - inicio
        if e.get("last_failure_at") and not e.get("running"):
            raise RuntimeError(f"La compilación de Auto-Ontology falló: {e}")
        aviso = f"    compilando la ontología… {int(time.time() - inicio) // 60} min"
        if aviso != ultimo:
            mostrar(aviso)
            ultimo = aviso
        time.sleep(30)
    raise RuntimeError("La compilación de Auto-Ontology no terminó en el tiempo máximo")


def terminos(s: httpx.Client) -> int:
    r = s.get("/api/terms", params={"limit": 1})
    r.raise_for_status()
    datos = r.json()
    return int(datos.get("total") or datos.get("count") or len(datos.get("items", [])))


# ----------------------------------------------------------------------------- el servidor MCP

def servidor_mcp() -> subprocess.Popen:
    """Levanta el MCP de Auto-Ontology en el commit fijado, solo en este equipo."""
    env = {**os.environ, "AUTO_ONTOLOGY_API_URL": config.AUTO_ONTOLOGY_WEB,
           "AUTO_ONTOLOGY_MCP_HOST": "127.0.0.1", "AUTO_ONTOLOGY_MCP_PORT": "3003",
           "AUTO_ONTOLOGY_MCP_PUBLIC_URL": "http://localhost:3003"}
    for _ in range(30):  # si quedó uno anterior cerrándose, se espera a que suelte el puerto
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", 3003)) != 0:
                break
        time.sleep(1)
    else:
        raise RuntimeError("El puerto 3003 sigue ocupado: hay otro MCP de Auto-Ontology corriendo")
    origen = f"git+{config.AUTO_ONTOLOGY_REPO}@{config.AUTO_ONTOLOGY_COMMIT}#subdirectory=mcp"
    proceso = subprocess.Popen(["uvx", "-q", "--from", origen, "auto-ontology-mcp"], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(120):
        try:
            if httpx.get("http://127.0.0.1:3003/.well-known/oauth-protected-resource/mcp").status_code == 200:
                return proceso
        except httpx.TransportError:
            time.sleep(1)
    proceso.terminate()
    raise RuntimeError("El MCP de Auto-Ontology no respondió en el puerto 3003")


def autorizar(s: httpx.Client, url: str) -> dict:
    """Lo que haría el navegador: abrir la URL de autorización y aceptar el consentimiento."""
    r = s.get(url)
    destino = r.headers.get("location", "")
    if "/oauth/consent" in destino:
        r = s.post("/api/auth/oauth2/consent", json={"accept": True, "oauth_query": up.urlsplit(destino).query})
        r.raise_for_status()
        destino = r.json()["url"]
    if not destino.startswith(REDIRECCION):
        raise RuntimeError(f"La autorización OAuth no volvió con un código: {r.status_code} {destino[:200]}")
    return dict(up.parse_qsl(up.urlsplit(destino).query))


def _pkce() -> tuple[str, str]:
    verificador = secrets.token_urlsafe(48)
    reto = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    return verificador, reto


def token(s: httpx.Client) -> str:
    """Un token de acceso para el MCP, con el flujo OAuth completo: registro, PKCE, consentimiento y canje.

    Se hace a mano porque el SDK de MCP 2.3.0 compara el emisor que anuncia el MCP
    (http://localhost:3000) con el que declara el servidor de autorización
    (http://localhost:3000/api/auth), y como no coinciden corta la conexión.
    Auto-Ontology no se modifica.
    """
    meta = s.get("/.well-known/oauth-authorization-server").json()
    registro = s.post(meta["registration_endpoint"], json={
        "client_name": "lab-experimento-04", "redirect_uris": [REDIRECCION],
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none", "scope": ALCANCE})
    registro.raise_for_status()
    cliente = registro.json()["client_id"]
    verificador, reto = _pkce()
    estado = secrets.token_urlsafe(16)
    url = meta["authorization_endpoint"] + "?" + up.urlencode({
        "response_type": "code", "client_id": cliente, "redirect_uri": REDIRECCION, "scope": ALCANCE,
        "state": estado, "code_challenge": reto, "code_challenge_method": "S256",
        "resource": config.AUTO_ONTOLOGY_MCP})
    respuesta = autorizar(s, url)
    if respuesta.get("state") != estado:
        raise RuntimeError("La autorización OAuth volvió con otro state")
    canje = s.post(meta["token_endpoint"], data={
        "grant_type": "authorization_code", "code": respuesta["code"], "redirect_uri": REDIRECCION,
        "client_id": cliente, "code_verifier": verificador, "resource": config.AUTO_ONTOLOGY_MCP})
    if canje.status_code != 200:
        raise RuntimeError(f"El canje del código OAuth falló: {canje.status_code} {canje.text[:200]}")
    return canje.json()["access_token"]


class Portador(httpx2.Auth):
    """Pone el token en cada pedido al MCP y pide uno nuevo si el servidor responde 401."""

    def __init__(self, s: httpx.Client) -> None:
        self.s = s
        self.actual: str | None = None

    def auth_flow(self, request):
        if self.actual is None:
            self.actual = token(self.s)
        request.headers["Authorization"] = f"Bearer {self.actual}"
        respuesta = yield request
        if respuesta.status_code == 401:
            self.actual = token(self.s)
            request.headers["Authorization"] = f"Bearer {self.actual}"
            yield request


def borrar() -> None:
    bajar(borrar_datos=True)
    if config.ONTOLOGIA_DATOS.exists():
        shutil.rmtree(config.ONTOLOGIA_DATOS)
