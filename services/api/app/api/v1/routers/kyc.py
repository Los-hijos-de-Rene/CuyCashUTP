
import asyncio
import json
import logging
import time
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ApiError, ErrorCode
from app.db.base import get_session
from app.services import kyc_tickets
from app.services.circuit_breaker import CircuitBreaker, CircuitoAbierto, registrar

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/kyc", tags=["KYC"])


# Si el KYC no responde ni tras el período de despertar `KYC_CB_FAILURES` veces
# seguidas, se deja de llamarlo durante `KYC_CB_OPEN_SECONDS`: la app recibe un
# 503 al instante (con cuándo reintentar) en vez de esperar 60 s por persona.
kyc_circuito = registrar(
    CircuitBreaker(
        "kyc",
        umbral=lambda: settings.KYC_CB_FAILURES,
        espera=lambda: settings.KYC_CB_OPEN_SECONDS,
        # Una sonda dura como mucho el período de despertar más un margen.
        limite_de_sonda=lambda: settings.KYC_WAKE_TIMEOUT_SECONDS + 15,
    )
)


# Último golpe de calentamiento (reloj monotónico). Evita que cada registro
# abierto dispare una llamada al KYC si ya se le tocó hace poco.
_ultimo_calentamiento: float = float("-inf")
_CALENTAMIENTO_MIN_INTERVALO = 60.0


@router.post("/warmup", status_code=status.HTTP_202_ACCEPTED)
async def warmup(background: BackgroundTasks):
    """
    Despierta el KYC sin hacer esperar a la app.

    La app lo llama al abrir el registro: mientras la persona llena sus datos y
    fotografía el DNI (más de un minuto), el servicio arranca en frío. Responde
    202 al instante y el toque al KYC corre en segundo plano. Sin KYC
    configurado no hace nada: precalentar es una cortesía, nunca un error.
    """
    global _ultimo_calentamiento
    ahora = time.monotonic()
    if (
        settings.KYC_BASE_URL
        and ahora - _ultimo_calentamiento >= _CALENTAMIENTO_MIN_INTERVALO
    ):
        _ultimo_calentamiento = ahora
        background.add_task(_despertar_kyc)
    return {"status": "accepted"}


async def _despertar_kyc() -> None:
    """Un GET al `/health` del KYC. Cualquier respuesta, o ninguna, es válida:
    lo que importa es que el borde de Render lo vea y lo arranque."""
    url = f"{settings.KYC_BASE_URL.rstrip('/')}/health"
    try:
        async with httpx.AsyncClient(timeout=settings.KYC_WAKE_TIMEOUT_SECONDS) as client:
            await client.get(url)
    except httpx.HTTPError as error:
        logger.info("Calentamiento del KYC sin respuesta (%s)", type(error).__name__)


@router.post("/liveness/challenge")
async def challenge(request: Request):
    """Abre un desafío de liveness: el servicio decide las tareas y su orden."""
    return await _reenviar("liveness/challenge", request)


@router.post("/document/validate")
async def validate_document(request: Request):
    """Calidad del frente del DNI, al momento de fotografiarlo (paso 2)."""
    return await _reenviar("document/validate", request)


@router.post("/document/mrz")
async def read_document_back(request: Request):
    """Lee el reverso del DNI y lo coteja con el número declarado (paso 2)."""
    return await _reenviar("document/mrz", request)


@router.post("/identity/verify-full")
async def verify_full(
    request: Request,
    x_device_id: Optional[str] = Header(None, alias="X-Device-Id", max_length=128),
    session: AsyncSession = Depends(get_session),
):
    """
    Verificación completa: documento + todos los segmentos del liveness.

    Si el servicio aprueba TODO, aquí se emite el `kyc_ticket` que exige
    `/register`: el veredicto deja de ser algo que la app "dice" y pasa a ser
    algo que el backend recuerda.
    """
    response = await _reenviar("identity/verify-full", request)

    if response.status_code != status.HTTP_200_OK:
        return response

    try:
        verdict = json.loads(response.body)
    except ValueError:
        return response

    if not isinstance(verdict, dict):
        return response

    ticket = await kyc_tickets.issue(session, verdict, x_device_id or "")

    if ticket is not None:
        verdict["kyc_ticket"] = ticket

    return JSONResponse(content=verdict)


async def _reenviar(path: str, request: Request) -> Response:
    """
    Reenvía al microservicio de KYC agregando la API key.

    Es lo que cierra el R1 del ADR-0001: la app deja de llevar la clave,
    que en un binario es extraíble con `strings` o con un proxy mirando
    el tráfico.

    Solo las rutas que usa el registro, no un comodín: con `/{path}`
    cualquiera podía usar con nuestra clave las rutas sueltas del
    servicio (`/verify`, `/liveness/evaluate`), que la app no necesita.

    Si el KYC está DESPERTANDO, se reintenta (ver `_pedir_con_reintento`).
    Para poder reenviar, el cuerpo se guarda en memoria en vez de pasarlo
    como stream: un `verify-full` son aproximadamente 1-2 MB.
    """

    if not settings.KYC_BASE_URL or not settings.KYC_API_KEY:
        raise ApiError(
            ErrorCode.SERVICE_UNAVAILABLE,
            "La verificación de identidad no está disponible.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    url = f"{settings.KYC_BASE_URL.rstrip('/')}/api/v1/{path}"

    headers = {
        "X-API-Key": settings.KYC_API_KEY,
        "content-type": request.headers.get(
            "content-type", "application/json"
        ),
    }

    try:
        kyc_circuito.permitir()
    except CircuitoAbierto as abierto:
        # Fallback: respuesta degradada inmediata. El resto de CuyCash (ingreso,
        # envíos, QR) no depende del KYC y sigue atendiendo.
        raise ApiError(
            ErrorCode.SERVICE_UNAVAILABLE,
            "La verificación de identidad no está disponible por ahora. "
            "Inténtalo en unos minutos.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            extra={"retry_after_seconds": abierto.reintentar_en},
        )

    try:
        upstream = await _pedir_con_reintento(
            request.method,
            url,
            headers,
            await request.body(),
        )
    except Exception:
        # No respondió (ni tras despertar) o se cortó: cuenta como fallo.
        kyc_circuito.fallo()
        raise
    # Cualquier respuesta, también un 4xx de negocio, prueba que está vivo.
    kyc_circuito.exito()

    # Un 401/403 del servicio significa que nuestra API key
    # está mal configurada. El cliente no puede solucionarlo.
    if upstream.status_code in (
        status.HTTP_401_UNAUTHORIZED,
        status.HTTP_403_FORBIDDEN,
    ):
        logger.error(
            "El KYC rechazó la API key del backend (%s)",
            upstream.status_code,
        )

        raise ApiError(
            ErrorCode.SERVICE_UNAVAILABLE,
            "La verificación de identidad no está disponible.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    # ============================================================
    # INT-K3: VALIDACIÓN DE RESPUESTAS JSON DEL SERVICIO EXTERNO
    # ============================================================
    # Una respuesta HTTP exitosa no garantiza que el contenido
    # sea válido. Si el KYC devuelve JSON malformado, se responde
    # con HTTP 502 en lugar de aceptar incorrectamente un HTTP 200.
    #
    # No se registra el cuerpo de la respuesta para evitar
    # exponer información personal del usuario.
    # ============================================================

    if 200 <= upstream.status_code < 300:
        try:
            json.loads(upstream.content)

        except ValueError:
            logger.error(
                "KYC devolvió una respuesta JSON inválida (HTTP %s)",
                upstream.status_code,
            )

            raise ApiError(
                ErrorCode.SERVICE_UNAVAILABLE,
                "La verificación de identidad devolvió una respuesta inválida.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

    # Si la respuesta es válida, se reenvía al cliente.
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
    )


# Lo que responde el borde de Render mientras el servicio arranca o se
# reinicia. La petición NO llegó a procesarse en el KYC, así que
# repetirla es seguro.
_DESPERTANDO = {
    status.HTTP_502_BAD_GATEWAY,
    status.HTTP_503_SERVICE_UNAVAILABLE,
    status.HTTP_504_GATEWAY_TIMEOUT,
}


async def _pedir_con_reintento(
    method: str,
    url: str,
    headers: dict,
    body: bytes,
) -> httpx.Response:
    """
    Llama al KYC y, si está despertando, reintenta hasta
    KYC_WAKE_TIMEOUT_SECONDS.

    Solo se reintenta lo que NO llegó al KYC:
    502/503/504 del borde, conexión rechazada.

    Un timeout de lectura no debe reintentarse porque el servicio
    pudo haber procesado la petición y podría consumir el token
    de desafío dos veces.
    """

    limite = time.monotonic() + settings.KYC_WAKE_TIMEOUT_SECONDS
    intento = 0

    async with httpx.AsyncClient(timeout=120) as client:

        while True:
            intento += 1

            try:
                upstream = await client.request(
                    method,
                    url,
                    headers=headers,
                    content=body,
                )

                if upstream.status_code not in _DESPERTANDO:
                    return upstream

                motivo = f"HTTP {upstream.status_code}"

            except (httpx.ConnectError, httpx.ConnectTimeout) as error:
                upstream = None
                motivo = type(error).__name__

            except httpx.HTTPError as error:
                logger.error(
                    "KYC no alcanzable: %s",
                    error,
                )

                raise ApiError(
                    ErrorCode.SERVICE_UNAVAILABLE,
                    "No pudimos contactar la verificación de identidad.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

            if (
                time.monotonic() + settings.KYC_RETRY_DELAY_SECONDS
                > limite
            ):
                logger.error(
                    "KYC sigue sin responder tras %d intentos (%s)",
                    intento,
                    motivo,
                )

                raise ApiError(
                    ErrorCode.SERVICE_UNAVAILABLE,
                    "La verificación de identidad está iniciando. "
                    "Inténtalo en un momento.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

            logger.warning(
                "KYC despertando (%s); reintento %d",
                motivo,
                intento,
            )

            await asyncio.sleep(settings.KYC_RETRY_DELAY_SECONDS)
