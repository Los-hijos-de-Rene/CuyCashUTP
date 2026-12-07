"""
Circuit breaker para dependencias externas (hoy, el microservicio de KYC).

POR QUÉ. Sin él, con el KYC caído cada petición del registro esperaba hasta
`KYC_WAKE_TIMEOUT_SECONDS` (60 s) reintentando antes de rendirse: una
dependencia muerta retenía conexiones y tiempo del servidor por cada persona
que intentaba registrarse. Con el circuito ABIERTO se responde al instante con
un 503 controlado (el fallback), y el resto de CuyCash ni se entera.

ESTADOS (sesión 31 del curso):
- CERRADO: tráfico normal; cuenta fallos SEGUIDOS.
- ABIERTO: tras `umbral` fallos seguidos. Rechaza sin llamar durante
  `espera` segundos.
- SEMIABIERTO: pasada la espera, deja pasar UNA llamada de prueba. Si sale
  bien, CERRADO; si falla, ABIERTO otra vez. Mientras la prueba está en curso,
  las demás se rechazan.

Qué cuenta como fallo lo decide quien llama: para el KYC, solo que el servicio
no responda (ni tras el período de despertar). Un 4xx de negocio es una
respuesta: el servicio está vivo.

Estado en memoria del proceso: cada réplica decide por su cuenta, lo cual está
bien para un breaker (cada una protege sus propios recursos).
"""

import logging
import time
from typing import Callable, Dict

logger = logging.getLogger(__name__)

CERRADO, SEMIABIERTO, ABIERTO = "cerrado", "semiabierto", "abierto"
VALOR_DE_ESTADO = {CERRADO: 0, SEMIABIERTO: 1, ABIERTO: 2}


class CircuitoAbierto(Exception):
    def __init__(self, nombre: str, reintentar_en: int):
        super().__init__(f"circuito {nombre} abierto")
        self.reintentar_en = reintentar_en


class CircuitBreaker:
    def __init__(
        self,
        nombre: str,
        umbral: Callable[[], int],
        espera: Callable[[], float],
        limite_de_sonda: Callable[[], float],
        reloj: Callable[[], float] = time.monotonic,
    ):
        # Umbrales como funciones: se leen de `settings` en cada uso, así un
        # test (o un cambio de configuración) los ajusta sin recrear el objeto.
        self.nombre = nombre
        self._umbral = umbral
        self._espera = espera
        self._limite_de_sonda = limite_de_sonda
        self._reloj = reloj
        self.reiniciar()

    def reiniciar(self):
        self.estado = CERRADO
        self.fallos_seguidos = 0
        self._abierto_desde = 0.0
        self._sonda_desde = None
        self.rechazadas = 0

    def permitir(self) -> None:
        """Lanza `CircuitoAbierto` si la llamada no debe hacerse."""
        ahora = self._reloj()
        if self.estado == ABIERTO:
            restante = self._abierto_desde + self._espera() - ahora
            if restante > 0:
                self.rechazadas += 1
                raise CircuitoAbierto(self.nombre, max(1, round(restante)))
            self._cambiar(SEMIABIERTO)
        if self.estado == SEMIABIERTO:
            # Una sola sonda. Si la anterior quedó colgada (p. ej. el cliente
            # cortó la conexión y nunca se llamó a exito/fallo), se libera tras
            # `limite_de_sonda` para no quedar rechazando para siempre.
            if self._sonda_desde is not None and ahora - self._sonda_desde < self._limite_de_sonda():
                self.rechazadas += 1
                raise CircuitoAbierto(self.nombre, max(1, round(self._espera())))
            self._sonda_desde = ahora

    def exito(self) -> None:
        self.fallos_seguidos = 0
        self._sonda_desde = None
        if self.estado != CERRADO:
            self._cambiar(CERRADO)

    def fallo(self) -> None:
        self.fallos_seguidos += 1
        self._sonda_desde = None
        if self.estado == SEMIABIERTO or self.fallos_seguidos >= self._umbral():
            self._abierto_desde = self._reloj()
            if self.estado != ABIERTO:
                self._cambiar(ABIERTO)

    def _cambiar(self, nuevo: str) -> None:
        logger.warning(
            "circuit_breaker",
            extra={"breaker": self.nombre, "desde": self.estado, "hacia": nuevo,
                   "fallos_seguidos": self.fallos_seguidos},
        )
        self.estado = nuevo


# Registro de breakers del proceso, para exponerlos en /metrics.
BREAKERS: Dict[str, CircuitBreaker] = {}


def registrar(breaker: CircuitBreaker) -> CircuitBreaker:
    BREAKERS[breaker.nombre] = breaker
    return breaker
