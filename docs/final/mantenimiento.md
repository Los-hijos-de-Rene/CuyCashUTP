# 2 · Monitoreo y mantenimiento del sistema (ISO/IEC 25010) (4 pts)

Expone: **Jeremy**. Característica evaluada: **mantenibilidad**
(modularidad, analizabilidad, modificabilidad, capacidad de ser probado).

## 1. Monitoreo de recursos

| Qué | Cómo se recoge | Dónde se ve |
|---|---|---|
| CPU, memoria, red de la API | Render (automático por instancia) | Render → servicio → *Metrics* |
| CPU y memoria del proceso, peticiones, latencia por ruta, pool de conexiones, estado del circuit breaker | `/metrics` (Prometheus) en la API, `app/core/observabilidad.py`; protegido con `METRICS_TOKEN` | Grafana Cloud (lo recoge cada 60 s) |
| Base: almacenamiento, conexiones, consultas | Neon (automático) + `scripts/monitoreo.sql` | Neon → *Monitoring*; consola SQL |
| Eventos de la aplicación | Log JSON por petición (`timestamp`, `level`, `request_id`, `route`, `status`, `duration_ms`) | Render → *Logs* |
| Disponibilidad | `/health` (Render lo usa como *health check*) y `/health/db` | Render *Events*; Grafana |

Métricas propias expuestas: `cuycash_http_requests_total{method,route,status}`,
`cuycash_http_request_duration_seconds` (cubetas en 0.2 s y 1.5 s, los dos
SLA), `cuycash_db_pool_checked_out`, `cuycash_db_pool_size`,
`cuycash_circuit_breaker_state{name}`, `cuycash_circuit_breaker_rejected`,
más `process_*` (CPU, memoria residente) y `python_*`.

## 2. Reportes y capturas

**[Capturas pendientes]** en `docs/final/evidencias/monitoreo/`: tablero de
Grafana en reposo y durante la carga de k6 (peticiones/s, p95 por ruta,
errores, CPU, memoria); Render *Metrics* del mismo intervalo.

## 3. Perfilamiento de código

**Estático.** radon sobre `services/api/app` (`evidencias/perfilamiento/`):

| Métrica | Resultado | Meta del equipo |
|---|---|---|
| Bloques analizados | 306 | — |
| Complejidad ciclomática media | **A (2.65)** | < 10 por función |
| Funciones A / B / C-D | 275 / 25 / 6 | 0 en D o peor |
| Índice de mantenibilidad por archivo | Todos **A** (mínimo 40.99) | Todos ≥ B |
| Comentarios / líneas de código | 18 % (incluye docstrings) | — |
| Verificación estática en CI | `ruff` (bloquea el merge), `flutter analyze` (0 issues), `pip-audit` | Cero issues |

Las 6 funciones más complejas: `ledger.post` D (28), `calcular_cronograma`
D (22), `qr.pagar` C (19), `loan_disbursement.disburse` C (15),
`transfers.transferir` C (12), `Settings.validate_cors_origins` C (11).
Opcional: SonarQube Cloud (repo público, análisis automático) para
duplicación y deuda técnica: lo conecta Jeremy en sonarcloud.io.

**Dinámico.** `scripts/perfilar.py` (pyinstrument) perfila envíos y lecturas
dentro del proceso. Primera corrida (15 envíos, Postgres 18 local):

| Función | Tiempo | % del envío |
|---|---:|---:|
| `exigir_pin_de_operacion` → `averify_pin` (argon2) | 0.384 s | 86 % |
| `ledger.post` (motor de asientos) | 0.023 s | 5 % |
| `commit` | 0.009 s | 2 % |
| `sessions.resolve` (autenticación de la sesión) | 0.023 s por 30 peticiones | — |

## 4. Observaciones del monitoreo

1. **Componente crítico por complejidad:** `ledger.post` (D, 28). Es el
   corazón del dinero; su riesgo está contenido por pruebas de concurrencia
   en Postgres real. Candidato a *Extract Method* (validación, idempotencia,
   bloqueo, asientos) en un siguiente ciclo.
2. **Componente crítico por consumo:** la verificación del PIN con argon2. Es
   CPU pura: en 0.1 vCPU dominará la latencia de envíos e ingresos. Es una
   decisión de seguridad (parámetros OWASP), no un defecto: se documenta y se
   escala la CPU en lugar de debilitar el hash.
3. **Trabajo desperdiciado detectado con la carga:** cada petición autenticada
   hacía un UPDATE de su sesión que las rutas GET descartaban. Es el cambio
   del punto 5.
4. **Estado en memoria del proceso** (ingreso pendiente con OTP, tope
   antienumeración): impide escalar a varias réplicas sin afinidad o Redis.
   Visto al armar el laboratorio de HA.

## 5. Escenario del cambio

**Problema:** `sessions.resolve` deslizaba el vencimiento con un UPDATE en
**cada** petición autenticada. Como las rutas GET no hacen commit, ese UPDATE
se deshacía al cerrar la petición: bloqueo de fila y tupla muerta por lectura,
y una sesión usada solo para consultar vencía igual (defecto funcional).

**Cambio** (rama `perf/sesion-ligera`, `services/api/app/services/sessions.py`):
renovar como mucho una vez por `SESSION_SLIDE_INTERVAL_SECONDS` (1 h) y
confirmarlo en el acto. Con 30 días de vigencia, el usuario no nota diferencia.

## 6. Casos de prueba antes y después

| Suite | Antes del cambio | Después del cambio |
|---|---|---|
| `pytest` backend (SQLite) | 581 passed, 8 skipped | 584 passed, 8 skipped (+3 casos nuevos) |
| `pytest -m postgres` (CI, Postgres 18) | [enlace a la corrida de CI] | [enlace a la corrida de CI] |
| k6 `carga.js` 20 VUs, 2 min | 0 % errores | 0 % errores |

Casos nuevos (`tests/test_deslizamiento_de_sesion.py`): una lectura reciente no
reescribe la sesión; pasado el intervalo, una lectura renueva y **lo guarda**
(este caso fallaba antes del cambio: reproduce el defecto); una sesión vencida
sigue rechazada.

## 7. Impacto medido

Laboratorio local (`evidencias/mantenimiento/cambio-sesion-local/`):

| Métrica | Antes | Después | Mejora |
|---|---:|---:|---:|
| UPDATE en `sessions` por 4 9xx lecturas | 5 043 | 0 | −100 % |
| Tuplas muertas en `sessions` | 107 | 0 | −100 % |
| Filas actualizadas en toda la base | 5 506 | 475 | −91 % |
| Lecturas p95 (CPU y disco locales) | 15 ms | 16 ms | igual |

Producción (README, pasos 3–5): **[pendiente]** p95 de lecturas y tiempo de
servidor de `GET /v1/accounts` antes y después, desde `/metrics` y k6.

## 8. Estado final y conclusiones

**[Redactar]** Puntos de apoyo: arquitectura por *features* con capas
`domain/application/infrastructure` (modularidad); cada interfaz con su doble
en memoria y 584 pruebas que corren sin base real (capacidad de ser probado);
logs con `request_id` y métricas por ruta (analizabilidad); un cambio
localizado en una función, con su prueba que reproduce el defecto
(modificabilidad); umbrales cumplidos: complejidad media A, todos los archivos
con mantenibilidad A, 0 issues de análisis estático.
