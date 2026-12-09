"""HA-3: el KYC (servicio externo) cae y el resto de CuyCash sigue atendiendo.

Uso (desde services/api, con su .venv):

    K6_PIN=… METRICS_TOKEN=… .venv/bin/python ../../infra/ha/ha3_kyc_caido.py antes
    # suspender cuycash-kyc en Render
    K6_PIN=… METRICS_TOKEN=… .venv/bin/python ../../infra/ha/ha3_kyc_caido.py caido
    # reanudar cuycash-kyc en Render
    K6_PIN=… METRICS_TOKEN=… .venv/bin/python ../../infra/ha/ha3_kyc_caido.py recuperado

Solo usa los usuarios sintéticos de k6 (00002001 y 00002002) y envía S/ 0.01
entre ellos. Imprime una tabla en Markdown (pegarla en la evidencia) y nunca
muestra el PIN ni los tokens.
"""

import asyncio
import os
import re
import sys
import time
import uuid
from datetime import datetime, timezone

import httpx

API = os.environ.get("BASE_URL", "https://cuycashutp.onrender.com").rstrip("/")
KYC = os.environ.get("KYC_URL", "https://cuycash-kyc.onrender.com").rstrip("/")
PIN = os.environ.get("K6_PIN", "")
TOKEN_METRICAS = os.environ.get("METRICS_TOKEN", "")
YO, OTRO = "00002001", "00002002"
ESTADOS = {0: "cerrado", 1: "semiabierto", 2: "abierto"}

filas: list[tuple[str, str, str, str]] = []


def cabeceras(dni: str, token: str | None = None) -> dict:
    h = {
        "Content-Type": "application/json",
        "X-Device-Id": f"k6-carga-{dni}",
        "X-Device-Name": "k6|ha3",
        "X-Request-ID": f"ha3-{uuid.uuid4()}",
    }
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


def anotar(paso: str, r: httpx.Response | None, segundos: float, nota: str = "") -> None:
    estado = str(r.status_code) if r is not None else "sin respuesta"
    if r is not None and r.status_code >= 400:
        try:
            cuerpo = r.json()
            nota = nota or cuerpo.get("code", "")
            if "retry_after_seconds" in cuerpo:
                nota += f" · reintentar en {cuerpo['retry_after_seconds']:.0f} s"
        except ValueError:
            pass
    filas.append((datetime.now(timezone.utc).strftime("%H:%M:%S"), paso, estado, f"{segundos * 1000:,.0f} ms", nota))


async def medir(cliente: httpx.AsyncClient, paso: str, metodo: str, url: str, **kw):
    inicio = time.monotonic()
    try:
        r = await cliente.request(metodo, url, **kw)
    except httpx.HTTPError as error:
        anotar(paso, None, time.monotonic() - inicio, type(error).__name__)
        return None
    anotar(paso, r, time.monotonic() - inicio)
    return r


async def circuito(cliente: httpx.AsyncClient) -> str:
    if not TOKEN_METRICAS:
        return "?"
    r = await cliente.get(f"{API}/metrics", headers={"Authorization": f"Bearer {TOKEN_METRICAS}"})
    m = re.search(r'^cuycash_circuit_breaker_state\{name="kyc"\} (\S+)', r.text, re.M)
    rechazos = re.search(r'^cuycash_circuit_breaker_rejected\{name="kyc"\} (\S+)', r.text, re.M)
    estado = ESTADOS.get(int(float(m.group(1))), "?") if m else "?"
    return f"{estado} (rechazos acumulados: {float(rechazos.group(1)):.0f})" if rechazos else estado


def desafio(cliente: httpx.AsyncClient, paso: str):
    return medir(cliente, paso, "POST", f"{API}/v1/kyc/liveness/challenge",
                 headers=cabeceras(YO), json={})


async def operaciones_del_banco(cliente: httpx.AsyncClient) -> None:
    """Lo que hace un cliente que NO se está registrando: no depende del KYC."""
    await medir(cliente, "Salud de la API", "GET", f"{API}/health")
    r = await medir(cliente, "Ingreso con PIN", "POST", f"{API}/v1/auth/authenticate",
                    headers=cabeceras(YO), json={"identifier": YO, "pin": PIN})
    if r is None or r.status_code != 200:
        return
    token = r.json()["session_token"]
    r = await medir(cliente, "Consultar cuentas", "GET", f"{API}/v1/accounts", headers=cabeceras(YO, token))
    origen = r.json()["cuentas"][0]["id"]
    r2 = await cliente.post(f"{API}/v1/auth/authenticate", headers=cabeceras(OTRO),
                            json={"identifier": OTRO, "pin": PIN})
    destino = (await cliente.get(f"{API}/v1/accounts", headers=cabeceras(OTRO, r2.json()["session_token"]))).json()["cuentas"][0]["id"]
    await medir(cliente, "Envío de S/ 0.01", "POST", f"{API}/v1/transfers", headers=cabeceras(YO, token),
                json={"cuenta_origen_id": origen, "cuenta_destino_id": destino, "monto_centimos": 1,
                      "motivo": "HA-3", "pin": PIN, "idempotency_key": f"ha3-{uuid.uuid4()}"})
    await medir(cliente, "Movimientos", "GET", f"{API}/v1/movements?limit=5", headers=cabeceras(YO, token))


async def main(fase: str) -> None:
    if not PIN:
        sys.exit("Falta K6_PIN (el PIN de los usuarios sintéticos).")
    async with httpx.AsyncClient(timeout=130) as cliente:
        print(f"## HA-3 · fase «{fase}» · {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC\n")
        print(f"Circuito al empezar: **{await circuito(cliente)}**\n")
        if fase == "antes":
            await medir(cliente, "KYC directo /health", "GET", f"{KYC}/health")
            await desafio(cliente, "KYC por el proxy")
            await operaciones_del_banco(cliente)
        elif fase == "caido":
            await medir(cliente, "KYC directo /health", "GET", f"{KYC}/health")
            # Dos registros a la vez con el KYC caído: el proxy reintenta (por si
            # está despertando) y al rendirse cuenta 2 fallos → abre el circuito.
            # Mientras esperan, el banco atiende al resto en paralelo.
            await asyncio.gather(desafio(cliente, "Registro 1 (KYC caído)"),
                                 desafio(cliente, "Registro 2 (KYC caído)"),
                                 operaciones_del_banco(cliente))
            print(f"Circuito tras 2 fallos: **{await circuito(cliente)}**\n")
            for i in range(3):
                await desafio(cliente, f"Registro {i + 3} (circuito abierto)")
            await operaciones_del_banco(cliente)
        elif fase == "recuperado":
            await medir(cliente, "KYC directo /health", "GET", f"{KYC}/health")
            await desafio(cliente, "KYC por el proxy")
            await operaciones_del_banco(cliente)
        else:
            sys.exit("Fase: antes | caido | recuperado")
        print("| Hora (UTC) | Paso | HTTP | Tiempo | Nota |")
        print("|---|---|---:|---:|---|")
        for fila in sorted(filas, key=lambda f: f[0]):
            print("| " + " | ".join(fila) + " |")
        print(f"\nCircuito al terminar: **{await circuito(cliente)}**")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else ""))
