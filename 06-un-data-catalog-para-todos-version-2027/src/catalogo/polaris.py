"""Cliente mínimo de Polaris: catálogo, identidades, permisos y carga de tablas por su API REST."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import httpx

from . import config

CREDENCIALES_TEMPORALES = {"X-Iceberg-Access-Delegation": "vended-credentials"}

# Qué puede hacer cada identidad, por espacio de nombres. El agente y el analista solo leen lo que
# se comparte; quien carga escribe ahí y administra lo privado.
LEER = ("TABLE_LIST", "TABLE_READ_DATA", "NAMESPACE_LIST")
ESCRIBIR = ("NAMESPACE_FULL_METADATA", "TABLE_FULL_METADATA", "TABLE_READ_DATA", "TABLE_WRITE_DATA")
PERMISOS = {
    "cargador": {config.VENTAS: ESCRIBIR, config.PRIVADO: ESCRIBIR, config.PRUEBA: ESCRIBIR},
    "analista": {config.VENTAS: LEER, config.PRUEBA: LEER},
    "agente": {config.VENTAS: LEER},
}


@dataclass(frozen=True)
class Identidad:
    nombre: str
    cliente: str
    secreto: str


def token(cliente: str, secreto: str) -> str:
    r = httpx.post(f"{config.POLARIS}/api/catalog/v1/oauth/tokens", timeout=10, data={
        "grant_type": "client_credentials", "client_id": cliente, "client_secret": secreto,
        "scope": "PRINCIPAL_ROLE:ALL"})
    r.raise_for_status()
    return r.json()["access_token"]


def sesion(cliente: str, secreto: str) -> httpx.Client:
    return httpx.Client(base_url=f"{config.POLARIS}/api", timeout=30,
                        headers={"Authorization": f"Bearer {token(cliente, secreto)}"})


def _pedir(http: httpx.Client, metodo: str, ruta: str, cuerpo: dict | None = None) -> dict:
    """Hace la llamada. Un 409 (ya existe) no es un error: así se puede repetir la preparación."""
    r = http.request(metodo, ruta, json=cuerpo)
    if r.status_code >= 300 and r.status_code != 409:
        raise RuntimeError(f"Polaris respondió {r.status_code} a {metodo} {ruta}: {r.text[:300]}")
    return r.json() if r.content and r.status_code != 409 else {}


def crear_catalogo(raiz: httpx.Client) -> None:
    _pedir(raiz, "POST", "/management/v1/catalogs", {"catalog": {
        "name": config.CATALOGO, "type": "INTERNAL",
        "properties": {"default-base-location": f"s3://{config.BUCKET}/tablas"},
        "storageConfigInfo": {"storageType": "S3", "roleArn": config.ROL, "region": "us-east-1",
                              "allowedLocations": [f"s3://{config.BUCKET}/tablas"],
                              "endpoint": config.S3, "stsEndpoint": config.S3, "pathStyleAccess": True}}})
    for espacio in (config.VENTAS, config.PRIVADO, config.PRUEBA):
        _pedir(raiz, "POST", f"/catalog/v1/{config.CATALOGO}/namespaces", {"namespace": [espacio], "properties": {}})


def crear_identidad(raiz: httpx.Client, nombre: str) -> Identidad:
    """Una identidad con su rol. Los permisos se dan al rol del catálogo, nunca a la persona."""
    g = "/management/v1"
    r = _pedir(raiz, "POST", f"{g}/principals", {"principal": {"name": nombre}, "credentialRotationRequired": False})
    if not r:
        raise RuntimeError(f"La identidad '{nombre}' ya existía. Parte de cero con: make destroy")
    _pedir(raiz, "POST", f"{g}/principal-roles", {"principalRole": {"name": f"rol_{nombre}"}})
    _pedir(raiz, "PUT", f"{g}/principals/{nombre}/principal-roles", {"principalRole": {"name": f"rol_{nombre}"}})
    roles = f"{g}/catalogs/{config.CATALOGO}/catalog-roles"
    _pedir(raiz, "POST", roles, {"catalogRole": {"name": f"puede_{nombre}"}})
    for espacio, privilegios in PERMISOS[nombre].items():
        for p in privilegios:
            _pedir(raiz, "PUT", f"{roles}/puede_{nombre}/grants",
                   {"grant": {"type": "namespace", "namespace": [espacio], "privilege": p}})
    _pedir(raiz, "PUT", f"{g}/principal-roles/rol_{nombre}/catalog-roles/{config.CATALOGO}",
           {"catalogRole": {"name": f"puede_{nombre}"}})
    c = r["credentials"]
    return Identidad(nombre, c["clientId"], c["clientSecret"])


def guardar(identidades: list[Identidad]) -> None:
    config.IDENTIDADES_JSON.write_text(json.dumps([asdict(i) for i in identidades], indent=2), encoding="utf-8")


def identidades() -> dict[str, Identidad]:
    if not config.IDENTIDADES_JSON.exists():
        raise RuntimeError("Faltan las identidades. Corre primero: make demo")
    return {d["nombre"]: Identidad(**d) for d in json.loads(config.IDENTIDADES_JSON.read_text(encoding="utf-8"))}


def como(nombre: str) -> httpx.Client:
    """Sesión de una de las tres identidades. El administrador no sirve para leer: Polaris no le da los datos."""
    i = identidades()[nombre]
    return sesion(i.cliente, i.secreto)


def cargar_tabla(http: httpx.Client, espacio: str, tabla: str) -> dict:
    """Lo que el catálogo le entrega a un motor al abrir una tabla: metadatos y credencial temporal."""
    r = http.get(f"/catalog/v1/{config.CATALOGO}/namespaces/{espacio}/tables/{tabla}",
                 headers=CREDENCIALES_TEMPORALES)
    r.raise_for_status()
    return r.json()


def listar(http: httpx.Client, espacio: str) -> list[str]:
    r = http.get(f"/catalog/v1/{config.CATALOGO}/namespaces/{espacio}/tables")
    r.raise_for_status()
    return sorted(t["name"] for t in r.json()["identifiers"])
