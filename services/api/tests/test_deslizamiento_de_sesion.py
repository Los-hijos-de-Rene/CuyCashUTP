"""
El vencimiento deslizante de la sesión: se renueva como mucho una vez por
`SESSION_SLIDE_INTERVAL_SECONDS` y la renovación SÍ se guarda, también cuando la
ruta es de solo lectura.

Antes cada petición autenticada hacía un UPDATE de su fila en `sessions` (bloqueo
de fila + tupla muerta) y, como las rutas GET no hacen commit, ese UPDATE se
descartaba al cerrar la petición: trabajo perdido en cada lectura y una sesión
que, usada solo para consultar, vencía igual.
"""

from datetime import timedelta, timezone

from sqlalchemy import select, update

from app.core.config import settings
from app.db.models import Session as SessionRow
from app.db.models import utcnow


async def _vence(db, user_id):
    db.expire_all()
    fila = (await db.execute(select(SessionRow).where(SessionRow.user_id == user_id))).scalar_one()
    vence = fila.expires_at
    return vence if vence.tzinfo else vence.replace(tzinfo=timezone.utc)


async def test_una_lectura_reciente_no_reescribe_la_sesion(client, registrado, db_de_client):
    antes = await _vence(db_de_client, registrado.user_id)
    for _ in range(3):
        assert (await client.get("/v1/accounts", headers=registrado.auth)).status_code == 200
    assert await _vence(db_de_client, registrado.user_id) == antes


async def test_pasado_el_intervalo_una_lectura_renueva_y_lo_guarda(client, registrado, db_de_client):
    # La sesión lleva 2 h sin renovarse: le quedan TTL - 2 h.
    viejo = utcnow() + timedelta(seconds=settings.SESSION_TTL_SECONDS) - timedelta(hours=2)
    await db_de_client.execute(
        update(SessionRow).where(SessionRow.user_id == registrado.user_id).values(expires_at=viejo)
    )
    await db_de_client.commit()

    assert (await client.get("/v1/accounts", headers=registrado.auth)).status_code == 200

    nuevo = await _vence(db_de_client, registrado.user_id)
    esperado = utcnow() + timedelta(seconds=settings.SESSION_TTL_SECONDS)
    # Se guardó (la ruta es GET y no hace commit por su cuenta).
    assert abs((nuevo - esperado).total_seconds()) < 60


async def test_una_sesion_vencida_sigue_rechazada(client, registrado, db_de_client):
    await db_de_client.execute(
        update(SessionRow)
        .where(SessionRow.user_id == registrado.user_id)
        .values(expires_at=utcnow() - timedelta(seconds=1))
    )
    await db_de_client.commit()
    assert (await client.get("/v1/accounts", headers=registrado.auth)).status_code == 401
