"""
Observabilidad: logs JSON por petición con `request_id` y métricas Prometheus.

Dos piezas, ambas sin estado compartido entre instancias:

1. **Logs estructurados.** Cada línea es un objeto JSON con `timestamp`
   (UTC, ISO 8601), `level`, `logger`, `message` y el `request_id` de la
   petición en curso. El middleware escribe además UNA línea `http_request`
   por petición con método, ruta, estado y duración. Render (o cualquier
   recolector) los muestra y filtra por campo.

   La ruta que se registra es la PLANTILLA (`/v1/accounts/{account_id}`), nunca
   la URL real ni la query: `/v1/directory/resolve?dni=…` llevaría un DNI al
   log. Por la misma razón no se registran cabeceras ni cuerpos.

2. **Métricas.** `/metrics` en formato Prometheus, para que Grafana Cloud (o
   un Prometheus) las recoja. Expone peticiones por ruta y estado, un
   histograma de latencia por ruta (sus cubetas incluyen 0.2 s, el SLA del
   motor transaccional), el pool de conexiones y, en Linux, CPU y memoria del
   proceso. Solo existe si hay `METRICS_TOKEN`; sin él responde 404, como si
   no existiera.

El `request_id` viene en `X-Request-ID` si el cliente manda uno válido (así la
app y el log comparten el mismo id) y si no se genera. Siempre vuelve en la
respuesta.
"""

import contextvars
import hmac
import json
import logging
import re
import time
import uuid
from base64 import b64decode
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    PlatformCollector,
    ProcessCollector,
    generate_latest,
)
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector


_request_id: contextvars.ContextVar = contextvars.ContextVar("request_id", default=None)

# Lo que se acepta del cliente: corto y sin caracteres que rompan un log.
_REQUEST_ID_VALIDO = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

# Campos que `logging.LogRecord` trae de serie: todo lo demás es un `extra=`.
_CAMPOS_DEL_RECORD = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "color_message"}

# Cubetas en segundos. 0.2 es el SLA del motor transaccional y 1.5 el del
# ingreso con PIN: tener una cubeta justo en cada umbral permite contar qué
# fracción de peticiones lo cumple sin interpolar.
_CUBETAS_LATENCIA = (0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0, 1.5, 2.5, 5.0, 10.0)


def request_id_actual():
    return _request_id.get()


def _instalar_fabrica_de_registros():
    """
    Cada `LogRecord` nace con el `request_id` de la petición en curso.

    Se copia AL CREAR el registro y no al formatearlo: un handler que formatea
    después (en otro hilo, o el `caplog` de los tests) ya no ve el contextvar.
    """
    anterior = logging.getLogRecordFactory()
    if getattr(anterior, "_cuycash", False):
        return

    def fabrica(*args, **kwargs):
        record = anterior(*args, **kwargs)
        if not hasattr(record, "request_id"):
            record.request_id = _request_id.get()
        return record

    fabrica._cuycash = True
    logging.setLogRecordFactory(fabrica)


_instalar_fabrica_de_registros()


class FormatoJson(logging.Formatter):
    """Una línea JSON por registro, con el `request_id` de la petición en curso."""

    def format(self, record):
        linea = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None) or _request_id.get()
        if request_id:
            linea["request_id"] = request_id
        for clave, valor in vars(record).items():
            if clave not in _CAMPOS_DEL_RECORD and clave not in linea and clave != "request_id":
                linea[clave] = valor
        if record.exc_info:
            linea["exception"] = self.formatException(record.exc_info)
        return json.dumps(linea, ensure_ascii=False, default=str)


def configurar_logs(nivel=logging.INFO):
    """
    Todo el proceso escribe JSON por stdout, también uvicorn.

    uvicorn configura sus propios loggers ANTES de importar la app, con
    `propagate=False`; por eso se les cambia el handler aquí. El log de acceso
    de uvicorn se apaga: el middleware ya escribe una línea por petición, con
    más datos y sin la query.
    """
    handler = logging.StreamHandler()
    handler.setFormatter(FormatoJson())

    raiz = logging.getLogger()
    raiz.handlers[:] = [handler]
    raiz.setLevel(nivel)

    for nombre in ("uvicorn", "uvicorn.error"):
        logger = logging.getLogger(nombre)
        logger.handlers[:] = [handler]
        logger.propagate = False
    logging.getLogger("uvicorn.access").disabled = True


class _PoolCollector(Collector):
    """Conexiones del pool en uso y su tope: la saturación del pool se ve aquí."""

    def __init__(self, engine):
        self._engine = engine

    def collect(self):
        pool = self._engine.sync_engine.pool
        en_uso = getattr(pool, "checkedout", None)
        tamano = getattr(pool, "size", None)
        # SQLite usa pools sin estas cuentas (StaticPool/NullPool): sin datos
        # no se inventa un cero.
        if callable(en_uso) and callable(tamano):
            yield GaugeMetricFamily(
                "cuycash_db_pool_checked_out",
                "Conexiones a la base prestadas en este momento",
                value=en_uso(),
            )
            yield GaugeMetricFamily(
                "cuycash_db_pool_size",
                "Tamaño fijo del pool (sin contar el overflow)",
                value=tamano(),
            )


class _BreakerCollector(Collector):
    """Estado de cada circuit breaker: 0 cerrado, 1 semiabierto, 2 abierto."""

    def collect(self):
        from app.services.circuit_breaker import BREAKERS, VALOR_DE_ESTADO

        estado = GaugeMetricFamily(
            "cuycash_circuit_breaker_state",
            "Estado del circuit breaker (0 cerrado, 1 semiabierto, 2 abierto)",
            labels=["name"],
        )
        rechazadas = GaugeMetricFamily(
            "cuycash_circuit_breaker_rejected",
            "Llamadas rechazadas sin intentar desde que arrancó el proceso",
            labels=["name"],
        )
        for nombre, breaker in BREAKERS.items():
            estado.add_metric([nombre], VALOR_DE_ESTADO[breaker.estado])
            rechazadas.add_metric([nombre], breaker.rechazadas)
        yield estado
        yield rechazadas


class Metricas:
    """Registro propio: los tests crean apps sin chocar con el registro global."""

    def __init__(self, engine=None):
        self.registry = CollectorRegistry()
        ProcessCollector(registry=self.registry)
        PlatformCollector(registry=self.registry)
        if engine is not None:
            self.registry.register(_PoolCollector(engine))
        self.registry.register(_BreakerCollector())
        self.peticiones = Counter(
            "cuycash_http_requests_total",
            "Peticiones HTTP atendidas",
            ("method", "route", "status"),
            registry=self.registry,
        )
        self.latencia = Histogram(
            "cuycash_http_request_duration_seconds",
            "Tiempo de servidor por petición, de la entrada a la respuesta",
            ("method", "route"),
            buckets=_CUBETAS_LATENCIA,
            registry=self.registry,
        )

    def exportar(self):
        return generate_latest(self.registry)


def _plantilla_de_ruta(request: Request):
    ruta = request.scope.get("route")
    plantilla = getattr(ruta, "path", None)
    # Sin ruta resuelta (404) se agrupa todo en una sola etiqueta: usar la URL
    # real dejaría que cualquiera cree series sin límite con URLs inventadas.
    return plantilla or "sin_ruta"


def _token_valido(cabecera, esperado):
    if not cabecera:
        return False
    tipo, _, valor = cabecera.partition(" ")
    tipo = tipo.lower()
    if tipo == "bearer":
        recibido = valor.strip()
    elif tipo == "basic":
        # Grafana Cloud (Metrics Endpoint) usa Basic: el token va como clave.
        try:
            _, _, recibido = b64decode(valor.strip()).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
    else:
        return False
    return hmac.compare_digest(recibido.encode(), esperado.encode())


def instalar(app: FastAPI, *, metrics_token: str = "", engine=None):
    """Añade el middleware de logs/métricas y la ruta `/metrics` a `app`."""
    metricas = Metricas(engine)
    logger_http = logging.getLogger("cuycash.http")
    app.state.metricas = metricas

    @app.middleware("http")
    async def registrar_peticion(request: Request, call_next):
        recibido = request.headers.get("x-request-id", "")
        request_id = recibido if _REQUEST_ID_VALIDO.match(recibido) else uuid.uuid4().hex
        marca = _request_id.set(request_id)
        inicio = time.perf_counter()
        estado = 500
        try:
            response = await call_next(request)
            estado = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duracion = time.perf_counter() - inicio
            ruta = _plantilla_de_ruta(request)
            if ruta != "/metrics":
                metricas.peticiones.labels(request.method, ruta, str(estado)).inc()
                metricas.latencia.labels(request.method, ruta).observe(duracion)
            nivel = logging.ERROR if estado >= 500 else logging.INFO
            logger_http.log(
                nivel,
                "http_request",
                extra={
                    "method": request.method,
                    "route": ruta,
                    "status": estado,
                    "duration_ms": round(duracion * 1000, 1),
                },
            )
            _request_id.reset(marca)

    @app.get("/metrics", include_in_schema=False)
    async def exportar_metricas(request: Request):
        if not metrics_token:
            return Response(status_code=404)
        if not _token_valido(request.headers.get("authorization"), metrics_token):
            return Response(status_code=401, headers={"WWW-Authenticate": "Basic"})
        return Response(metricas.exportar(), media_type=CONTENT_TYPE_LATEST)

    return metricas
