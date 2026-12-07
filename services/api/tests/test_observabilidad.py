"""Logs JSON con request_id y /metrics protegido (core/observabilidad.py)."""
import base64
import json
import logging

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.core import observabilidad


def _app(token=""):
    app = FastAPI()
    observabilidad.instalar(app, metrics_token=token)

    @app.get("/v1/cosas/{cosa_id}")
    async def cosa(cosa_id: str):
        logging.getLogger("prueba").info("dentro de la ruta")
        return {"id": cosa_id}

    @app.get("/v1/explota")
    async def explota():
        raise RuntimeError("falla de prueba")

    return app


def _cliente(app):
    return AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False),
                       base_url="http://test")


@pytest.mark.asyncio
async def test_genera_request_id_y_lo_devuelve():
    async with _cliente(_app()) as c:
        r = await c.get("/v1/cosas/1")
    assert r.status_code == 200
    assert len(r.headers["X-Request-ID"]) == 32


@pytest.mark.asyncio
async def test_respeta_el_request_id_valido_del_cliente_y_descarta_el_invalido():
    async with _cliente(_app()) as c:
        propio = await c.get("/v1/cosas/1", headers={"X-Request-ID": "app-1234abcd"})
        malo = await c.get("/v1/cosas/1", headers={"X-Request-ID": "x\ninyectado"})
    assert propio.headers["X-Request-ID"] == "app-1234abcd"
    assert malo.headers["X-Request-ID"] != "x\ninyectado"


@pytest.mark.asyncio
async def test_la_linea_de_log_es_json_con_plantilla_de_ruta_y_sin_query(caplog):
    caplog.set_level(logging.INFO)
    async with _cliente(_app()) as c:
        r = await c.get("/v1/cosas/70123456?dni=70123456", headers={"X-Request-ID": "req-abcdefgh"})
    registros = [x for x in caplog.records if x.name == "cuycash.http"]
    assert len(registros) == 1
    linea = json.loads(observabilidad.FormatoJson().format(registros[0]))
    assert linea["message"] == "http_request"
    assert linea["level"] == "INFO"
    assert linea["request_id"] == "req-abcdefgh"
    assert linea["route"] == "/v1/cosas/{cosa_id}"
    assert linea["status"] == 200
    assert linea["timestamp"].endswith("Z")
    assert isinstance(linea["duration_ms"], float)
    # Ni el DNI de la ruta ni el de la query llegan al log.
    assert "70123456" not in json.dumps(linea)
    # El log de la ruta comparte el request_id de la petición.
    interno = next(x for x in caplog.records if x.name == "prueba")
    assert json.loads(observabilidad.FormatoJson().format(interno))["request_id"] == r.headers["X-Request-ID"]


@pytest.mark.asyncio
async def test_un_error_no_controlado_se_registra_como_500(caplog):
    caplog.set_level(logging.INFO)
    async with _cliente(_app()) as c:
        r = await c.get("/v1/explota")
    assert r.status_code == 500
    registro = next(x for x in caplog.records if x.name == "cuycash.http")
    assert registro.levelname == "ERROR" and registro.status == 500


@pytest.mark.asyncio
async def test_metrics_no_existe_sin_token():
    async with _cliente(_app()) as c:
        assert (await c.get("/metrics")).status_code == 404


@pytest.mark.asyncio
async def test_metrics_exige_el_token_por_bearer_o_basic():
    app = _app(token="secreto-de-prueba")
    basic = base64.b64encode(b"123456:secreto-de-prueba").decode()
    async with _cliente(app) as c:
        await c.get("/v1/cosas/1")
        assert (await c.get("/metrics")).status_code == 401
        assert (await c.get("/metrics", headers={"Authorization": "Bearer otro"})).status_code == 401
        r = await c.get("/metrics", headers={"Authorization": "Bearer secreto-de-prueba"})
        assert (await c.get("/metrics", headers={"Authorization": f"Basic {basic}"})).status_code == 200
    assert r.status_code == 200
    cuerpo = r.text
    assert 'cuycash_http_requests_total{method="GET",route="/v1/cosas/{cosa_id}",status="200"} 1.0' in cuerpo
    assert 'cuycash_http_request_duration_seconds_bucket{le="0.2"' in cuerpo
    # /metrics no se cuenta a sí mismo.
    assert 'route="/metrics"' not in cuerpo


@pytest.mark.asyncio
async def test_rutas_inexistentes_comparten_una_sola_etiqueta():
    app = _app(token="t" * 16)
    async with _cliente(app) as c:
        for i in range(3):
            await c.get(f"/no/existe/{i}")
        cuerpo = (await c.get("/metrics", headers={"Authorization": "Bearer " + "t" * 16})).text
    assert 'route="sin_ruta",status="404"} 3.0' in cuerpo
