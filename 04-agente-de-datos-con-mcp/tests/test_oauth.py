"""El flujo OAuth contra Auto-Ontology, sin levantar nada: transportes simulados."""
import asyncio
import base64
import hashlib

import httpx
import httpx2

from agente import config, ontologia


def test_pkce_reto_es_sha256_del_verificador():
    verificador, reto = ontologia._pkce()
    esperado = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).rstrip(b"=").decode()
    assert reto == esperado and len(verificador) >= 43


def test_autorizar_acepta_el_consentimiento_y_lee_el_codigo():
    def responder(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.path == "/api/auth/oauth2/authorize":
            return httpx.Response(302, headers={"location": "/oauth/consent?client_id=c&state=s"})
        assert pedido.url.path == "/api/auth/oauth2/consent"
        return httpx.Response(200, json={"url": f"{ontologia.REDIRECCION}?code=abc&state=s"})

    s = httpx.Client(base_url=config.AUTO_ONTOLOGY_WEB, transport=httpx.MockTransport(responder))
    assert ontologia.autorizar(s, "/api/auth/oauth2/authorize?x=1") == {"code": "abc", "state": "s"}


def test_portador_pide_otro_token_si_el_servidor_responde_401(monkeypatch):
    emitidos = iter(["viejo", "nuevo"])
    monkeypatch.setattr(ontologia, "token", lambda s: next(emitidos))
    vistos = []

    def responder(pedido: httpx2.Request) -> httpx2.Response:
        vistos.append(pedido.headers["Authorization"])
        return httpx2.Response(401 if vistos[-1] == "Bearer viejo" else 200)

    async def correr() -> int:
        async with httpx2.AsyncClient(auth=ontologia.Portador(None), transport=httpx2.MockTransport(responder)) as c:
            return (await c.get("http://localhost:3003/mcp")).status_code

    assert asyncio.run(correr()) == 200
    assert vistos == ["Bearer viejo", "Bearer nuevo"]
