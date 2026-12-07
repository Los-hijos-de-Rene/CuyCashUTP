"""
Perfilamiento dinámico de un envío de dinero (pyinstrument).

Levanta la app EN EL PROCESO (sin servidor ni red), prepara dos titulares con
saldo y perfila N envíos y N lecturas de movimientos. El reporte dice qué
funciones se llevan el tiempo: hash del PIN (argon2), motor de asientos, base
de datos, validación… Es la evidencia de "consumo de CPU por método" del
criterio de mantenimiento.

    cd services/api
    pip install pyinstrument
    DATABASE_URL=postgresql+asyncpg://…/cuycash_perfil python -m scripts.perfilar --envios 50

Con Postgres, la base debe estar migrada (`alembic upgrade head`) y ser
DESECHABLE: el script registra usuarios (DNI 00003001/00003002 + un sufijo).
Sin DATABASE_URL usa SQLite en memoria.
Deja `reportes/perfil-envio.html` y `reportes/perfil-envio.txt`.
"""

import argparse
import asyncio
import os
import secrets
import sys
import time
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
# El retardo uniforme del ingreso es un sleep: taparía el resto del perfil.
os.environ.setdefault("UNIFORM_RESPONSE_SECONDS", "0")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from httpx import ASGITransport, AsyncClient  # noqa: E402
from pyinstrument import Profiler  # noqa: E402

PIN = "258036"


async def _preparar_sqlite():
    from app.db.base import Base, engine

    if engine.dialect.name == "sqlite":
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)


async def _registrar(c, dni, n):
    h = {"X-Device-Id": f"perfil-{dni}-{n}"}
    r = await c.post("/v1/auth/register", headers=h, json={
        "dni": dni, "nombres": "Perfil", "apellidos": "Sintetico",
        "email": f"perfil-{dni}@example.org", "pin": PIN})
    r.raise_for_status()
    h["Authorization"] = "Bearer " + r.json()["session_token"]
    cuenta = (await c.get("/v1/accounts", headers=h)).json()["cuentas"][0]["id"]
    return h, cuenta


async def main(envios: int, salida: Path):
    await _preparar_sqlite()
    from app.main import app

    sufijo = secrets.randbelow(900) + 100
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://perfil") as c:
        a, cuenta_a = await _registrar(c, f"00003{sufijo:03d}", 1)
        _, cuenta_b = await _registrar(c, f"00004{sufijo:03d}", 2)
        (await c.post("/v1/topups", headers=a, json={
            "cuenta_id": cuenta_a, "monto_centimos": 100000,
            "idempotency_key": f"perfil-recarga-{sufijo}"})).raise_for_status()

        perfil = Profiler(interval=0.0005, async_mode="enabled")
        inicio = time.perf_counter()
        perfil.start()
        for i in range(envios):
            r = await c.post("/v1/transfers", headers=a, json={
                "cuenta_origen_id": cuenta_a, "cuenta_destino_id": cuenta_b,
                "monto_centimos": 100, "pin": PIN,
                "idempotency_key": f"perfil-{sufijo}-{i:05d}"})
            # 429 = tope antienumeración (20 destinatarios cada 10 min): no es un fallo del perfil.
            if r.status_code not in (201, 429):
                raise SystemExit(f"envío {i}: HTTP {r.status_code} {r.text}")
            (await c.get("/v1/movements?limit=5", headers=a)).raise_for_status()
        perfil.stop()
        total = time.perf_counter() - inicio

    salida.mkdir(parents=True, exist_ok=True)
    (salida / "perfil-envio.html").write_text(perfil.output_html())
    texto = perfil.output_text(unicode=True, color=False, show_all=False)
    (salida / "perfil-envio.txt").write_text(texto)
    print(texto)
    print(f"{envios} envíos + {envios} lecturas en {total:.2f} s "
          f"({1000 * total / envios:.1f} ms por par). Reporte: {salida}/perfil-envio.html")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    p.add_argument("--envios", type=int, default=15)
    p.add_argument("--salida", type=Path, default=Path("reportes"))
    a = p.parse_args()
    asyncio.run(main(a.envios, a.salida))
