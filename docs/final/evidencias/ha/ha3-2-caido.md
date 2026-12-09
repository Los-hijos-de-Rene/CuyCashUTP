## HA-3 · fase «caido» · 2026-12-09 20:20:15 UTC

Circuito al empezar: **cerrado (rechazos acumulados: 0)**

Circuito tras 2 fallos: **abierto (rechazos acumulados: 0)**

| Hora (UTC) | Paso | HTTP | Tiempo | Nota |
|---|---|---:|---:|---|
| 20:20:15 | KYC directo /health | 503 | 209 ms |  |
| 20:20:15 | Salud de la API | 200 | 264 ms |  |
| 20:20:19 | Ingreso con PIN | 200 | 3,380 ms |  |
| 20:20:20 | Consultar cuentas | 200 | 883 ms |  |
| 20:20:27 | Envío de S/ 0.01 | 201 | 3,586 ms |  |
| 20:20:27 | Movimientos | 200 | 600 ms |  |
| 20:21:11 | Registro 1 (KYC caído) | 503 | 56,268 ms | SERVICE_UNAVAILABLE |
| 20:21:12 | Registro 2 (KYC caído) | 503 | 56,832 ms | SERVICE_UNAVAILABLE |
| 20:21:12 | Registro 3 (circuito abierto) | 503 | 190 ms | SERVICE_UNAVAILABLE · reintentar en 30 s |
| 20:21:13 | Registro 4 (circuito abierto) | 503 | 203 ms | SERVICE_UNAVAILABLE · reintentar en 29 s |
| 20:21:13 | Registro 5 (circuito abierto) | 503 | 182 ms | SERVICE_UNAVAILABLE · reintentar en 29 s |
| 20:21:13 | Salud de la API | 200 | 226 ms |  |
| 20:21:15 | Ingreso con PIN | 200 | 2,271 ms |  |
| 20:21:16 | Consultar cuentas | 200 | 531 ms |  |
| 20:21:22 | Envío de S/ 0.01 | 201 | 3,598 ms |  |
| 20:21:23 | Movimientos | 200 | 552 ms |  |

Circuito al terminar: **abierto (rechazos acumulados: 3)**
