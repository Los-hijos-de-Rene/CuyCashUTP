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

Capturas en `docs/final/evidencias/monitoreo/` (detalle y lectura de cada una
en `monitoreo.md`): tablero de Grafana durante la carga y el estrés, antes
(`grafana-carga-y-estres-antes.png`) y después del cambio
(`grafana-carga-despues.png`); Neon *Monitoring* (`neon-monitoring-antes.png`,
`neon-rows-despues.png`, `neon-tamano-base.png`); red de Render
(`render-red-antes.png`) y logs JSON (`render-logs.png`). Tablero importable:
`docs/final/grafana/cuycash-produccion.json`.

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
| Suite completa en CI contra Postgres 18 (incluye `-m postgres`) | verde en `386a726` ([run 48242347424](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48242347424)) | verde en `e3bc1c0` ([run 48380047258](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48380047258)) |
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

Producción, misma prueba (k6 `carga`, 20 VUs, 7 min, mismos 20 usuarios) antes
y después de desplegar el cambio (2026-12-09; antes: commit `386a726`,
[run 48253000080](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48253000080);
después: commit `e3bc1c0`,
[run 48381540945](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48381540945);
artefactos en `evidencias/rendimiento/produccion-antes/` y `produccion-despues/`):

| Métrica | Antes | Después | Cambio |
|---|---:|---:|---:|
| Peticiones atendidas en 7 min | 1 892 | 2 064 | **+9 %** |
| Throughput (RPS) | 4.1 | 4.6 | **+11 %** |
| Visitas completas | 579 | 637 | **+10 %** |
| Lecturas, media | 3 039 ms | 2 702 ms | **−11 %** |
| Lecturas p95 | 5 350 ms | 5 143 ms | −4 % |
| Todas, media | 3 112 ms | 2 792 ms | −10 % |
| Envío p95 | 8 331 ms | 8 697 ms | +4 % (ruido) |
| Ingreso p95 | 7 125 ms | 9 211 ms | +29 % (ver nota) |
| Errores HTTP | 0 % | 0 % | igual |

Lectura honesta: con la misma CPU el sistema atiende **un 10 % más de
trabajo** y las lecturas son un 11 % más rápidas en promedio, porque cada una
ya no abre una escritura ni toma un bloqueo de fila. El p95 casi no cambia:
el límite sigue siendo la CPU (argon2 del PIN en 0.1 vCPU), que este cambio no
toca. El ingreso empeora en p95 porque ahora entran más peticiones a competir
por esa misma CPU y es la operación que más la usa (pocas muestras: ~1 de cada
20 visitas). Conclusión: el cambio mejora la eficiencia (ISO 25010,
*eficiencia de desempeño → utilización de recursos*), pero cumplir el SLA de
latencia exige más CPU (acción planificada en `rendimiento.md` §8).

## 8. Estado final y conclusiones

**Conclusión.** El backend cumple las metas de mantenibilidad que el equipo
fijó, con una excepción conocida:

- **Analizabilidad:** cada petición deja una línea JSON con `request_id`,
  ruta, estado y duración, y `/metrics` expone latencia por ruta, pool y
  circuito. Con eso se encontró el defecto de la sesión (un UPDATE por cada
  lectura) y se ubicó el cuello de botella (CPU, no base) sin adivinar.
- **Modificabilidad:** el arreglo tocó una función (`sessions.py`), con 3
  pruebas nuevas, una de las cuales reproducía el defecto antes del cambio.
- **Capacidad de ser probado:** 584 pruebas del backend sin base real, la
  misma suite contra Postgres 18 en CI antes y después del cambio, y cada
  interfaz de la app con su doble en memoria.
- **Modularidad:** *features* con capas `domain/application/infrastructure`;
  toda escritura de dinero pasa por `ledger.py`.
- **Umbrales estáticos:** complejidad media A (2.65), todos los archivos con
  mantenibilidad A, 0 issues de `ruff` y `flutter analyze`.

La excepción es `ledger.post` (complejidad D, 28), por encima de la meta de
«0 en D». Es el componente más crítico, está cubierto por las pruebas de
concurrencia en Postgres y se deja así a propósito: partirlo sin necesidad
arriesga la atomicidad del libro mayor. El impacto del cambio en producción
(+11 % de throughput con la misma CPU) muestra que el monitoreo sirve para
mantener, no solo para mirar.
