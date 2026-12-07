"""Circuit breaker (services/circuit_breaker.py) y su uso en el proxy del KYC."""
import httpx
import pytest

from app.api.v1.routers.kyc import kyc_circuito
from app.core.config import settings
from app.services.circuit_breaker import (
    ABIERTO,
    CERRADO,
    SEMIABIERTO,
    CircuitBreaker,
    CircuitoAbierto,
)


def _breaker(reloj):
    return CircuitBreaker("prueba", umbral=lambda: 2, espera=lambda: 30,
                          limite_de_sonda=lambda: 10, reloj=lambda: reloj[0])


def test_abre_tras_el_umbral_de_fallos_seguidos_y_rechaza_sin_llamar():
    reloj = [0.0]
    b = _breaker(reloj)
    b.permitir(); b.fallo()
    assert b.estado == CERRADO
    b.permitir(); b.fallo()
    assert b.estado == ABIERTO
    with pytest.raises(CircuitoAbierto) as e:
        b.permitir()
    assert e.value.reintentar_en == 30
    assert b.rechazadas == 1


def test_un_exito_reinicia_la_cuenta_de_fallos():
    reloj = [0.0]
    b = _breaker(reloj)
    b.fallo(); b.exito(); b.fallo()
    assert b.estado == CERRADO


def test_tras_la_espera_deja_pasar_una_sola_sonda_y_cierra_si_sale_bien():
    reloj = [0.0]
    b = _breaker(reloj)
    b.fallo(); b.fallo()
    reloj[0] = 31
    b.permitir()                       # la sonda
    assert b.estado == SEMIABIERTO
    with pytest.raises(CircuitoAbierto):
        b.permitir()                   # otra mientras la sonda está en curso
    b.exito()
    assert b.estado == CERRADO
    b.permitir()


def test_si_la_sonda_falla_vuelve_a_abrir():
    reloj = [0.0]
    b = _breaker(reloj)
    b.fallo(); b.fallo()
    reloj[0] = 31
    b.permitir(); b.fallo()
    assert b.estado == ABIERTO
    with pytest.raises(CircuitoAbierto):
        b.permitir()


def test_una_sonda_colgada_se_libera_tras_su_limite():
    reloj = [0.0]
    b = _breaker(reloj)
    b.fallo(); b.fallo()
    reloj[0] = 31
    b.permitir()                       # sonda que nunca reporta
    reloj[0] = 42
    b.permitir()                       # pasó el límite de 10 s: otra sonda


@pytest.fixture
def kyc_caido(monkeypatch):
    """El KYC no acepta conexiones; cuenta cuántas veces se le intentó llamar."""
    monkeypatch.setattr(settings, "KYC_BASE_URL", "http://kyc.test")
    monkeypatch.setattr(settings, "KYC_API_KEY", "clave-del-servidor")
    monkeypatch.setattr(settings, "KYC_WAKE_TIMEOUT_SECONDS", 0)
    monkeypatch.setattr(settings, "KYC_RETRY_DELAY_SECONDS", 0)
    monkeypatch.setattr(settings, "KYC_CB_FAILURES", 2)
    monkeypatch.setattr(settings, "KYC_CB_OPEN_SECONDS", 30)
    estado = {"llamadas": 0, "vivo": False}

    async def manejar(request):
        estado["llamadas"] += 1
        if not estado["vivo"]:
            raise httpx.ConnectError("conexión rechazada", request=request)
        return httpx.Response(200, json={"token": "t", "steps": ["izquierda"], "expires_in": 180})

    real = httpx.AsyncClient

    def falso(*args, **kwargs):
        kwargs["transport"] = httpx.MockTransport(manejar)
        return real(*args, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", falso)
    reloj = [1000.0]
    monkeypatch.setattr(kyc_circuito, "_reloj", lambda: reloj[0])
    return estado, reloj


async def test_kyc_caido_abre_el_circuito_y_responde_503_sin_llamar(client, kyc_caido):
    estado, _ = kyc_caido
    for _ in range(2):
        r = await client.post("/v1/kyc/liveness/challenge")
        assert r.status_code == 503
    assert estado["llamadas"] == 2

    r = await client.post("/v1/kyc/liveness/challenge")
    assert r.status_code == 503
    assert r.json()["code"] == "SERVICE_UNAVAILABLE"
    assert r.json()["retry_after_seconds"] == 30
    assert estado["llamadas"] == 2  # el fallback no tocó al KYC


async def test_el_circuito_se_cierra_cuando_el_kyc_vuelve(client, kyc_caido):
    estado, reloj = kyc_caido
    for _ in range(2):
        await client.post("/v1/kyc/liveness/challenge")
    estado["vivo"] = True
    reloj[0] += 31
    r = await client.post("/v1/kyc/liveness/challenge")
    assert r.status_code == 200
    assert kyc_circuito.estado == CERRADO


async def test_un_4xx_de_negocio_no_abre_el_circuito(client, monkeypatch):
    monkeypatch.setattr(settings, "KYC_BASE_URL", "http://kyc.test")
    monkeypatch.setattr(settings, "KYC_API_KEY", "clave-del-servidor")

    async def manejar(request):
        return httpx.Response(400, json={"detail": "Token de desafío inválido o expirado."})

    real = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient",
                        lambda *a, **k: real(*a, **{**k, "transport": httpx.MockTransport(manejar)}))
    for _ in range(5):
        r = await client.post("/v1/kyc/identity/verify-full", data={"liveness_frames": "{}"})
        assert r.status_code == 400
    assert kyc_circuito.estado == CERRADO


async def test_con_el_kyc_caido_el_resto_de_la_api_sigue_atendiendo(client, kyc_caido):
    for _ in range(3):
        await client.post("/v1/kyc/liveness/challenge")
    assert kyc_circuito.estado == "abierto"
    assert (await client.get("/health")).status_code == 200
    assert (await client.get("/health/db")).status_code == 200
