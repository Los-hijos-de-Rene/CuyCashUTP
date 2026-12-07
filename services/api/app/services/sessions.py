from datetime import timedelta
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import new_token, token_digest
from app.db.models import Session as SessionRow
from app.db.models import utcnow


async def open_session(
    session: AsyncSession, user_id: str, device_id: str
) -> tuple:
    """Devuelve (token en claro, fila). El token solo existe aquí; se guarda su hash."""
    token = new_token()
    row = SessionRow(
        user_id=user_id,
        device_id=device_id,
        token_hash=token_digest(token),
        expires_at=utcnow() + timedelta(seconds=settings.SESSION_TTL_SECONDS),
    )
    session.add(row)
    await session.flush()
    return token, row


async def resolve(session: AsyncSession, token: str) -> Optional[SessionRow]:
    """Valida el token y desliza el vencimiento si sigue vivo."""
    result = await session.execute(
        select(SessionRow).where(SessionRow.token_hash == token_digest(token))
    )
    row = result.scalar_one_or_none()
    if row is None or row.revoked_at is not None:
        return None

    expires = row.expires_at
    if expires.tzinfo is None:
        from datetime import timezone

        expires = expires.replace(tzinfo=timezone.utc)
    if expires <= utcnow():
        return None

    # Deslizar el vencimiento como mucho una vez por intervalo, y GUARDARLO.
    #
    # Antes se hacía un UPDATE en CADA petición autenticada: bloqueo de la fila
    # de la sesión y una tupla muerta por lectura. Y como las rutas GET no hacen
    # commit, ese UPDATE se descartaba al cerrar la petición: trabajo perdido, y
    # una sesión usada solo para consultar vencía igual. Ahora la gran mayoría
    # de las peticiones no escribe nada; cuando toca renovar, se confirma aquí
    # mismo (antes de que la ruta empiece su trabajo, así no mezcla nada suyo).
    ahora = utcnow()
    renovada = ahora + timedelta(seconds=settings.SESSION_TTL_SECONDS)
    if renovada - expires >= timedelta(seconds=settings.SESSION_SLIDE_INTERVAL_SECONDS):
        row.expires_at = renovada
        await session.commit()
    return row


async def revoke(session: AsyncSession, row: SessionRow) -> None:
    row.revoked_at = utcnow()
    await session.flush()


async def revoke_all(session: AsyncSession, user_id: str) -> int:
    """
    Cierra TODAS las sesiones del usuario, incluida la del teléfono que
    disparó el cambio: restablecer el PIN no otorga acceso.

    Poder hacer esto en una sentencia es la razón de usar tokens opacos en base
    y no JWT autocontenidos.
    """
    result = await session.execute(
        update(SessionRow)
        .where(SessionRow.user_id == user_id, SessionRow.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    await session.flush()
    return result.rowcount or 0


async def revoke_all_except(session: AsyncSession, user_id: str, device_id: str) -> int:
    """Cierra las sesiones del usuario en los OTROS dispositivos."""
    result = await session.execute(
        update(SessionRow)
        .where(
            SessionRow.user_id == user_id,
            SessionRow.device_id != device_id,
            SessionRow.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    )
    await session.flush()
    return result.rowcount or 0


async def revoke_device(session: AsyncSession, user_id: str, device_id: str) -> int:
    """Cierra las sesiones del usuario en UN dispositivo."""
    result = await session.execute(
        update(SessionRow)
        .where(
            SessionRow.user_id == user_id,
            SessionRow.device_id == device_id,
            SessionRow.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    )
    await session.flush()
    return result.rowcount or 0
