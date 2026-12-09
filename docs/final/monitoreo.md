# 3 · Validación del monitoreo automático en la nube (2 pts)

Expone: **Andersson**. Para los 2 pts: **CPU, memoria, disco y red + logs de
la aplicación** en la plataforma Cloud. Sin red, baja a 1.5.

## Qué se muestra y dónde

| Recurso | Plataforma y ruta | Métrica | Captura |
|---|---|---|---|
| Memoria (RAM) | Render → `cuycash-auth` → *Metrics* → Memory · Grafana: `process_resident_memory_bytes` | MB usados frente al tope de 512 MB | `grafana-carga-y-estres-antes.png` (panel Memoria); Neon RAM en `neon-monitoring-antes.png` |
| CPU | Render → *Metrics* → CPU · Grafana: `rate(process_cpu_seconds_total[5m])` | % de la CPU asignada, en reposo y bajo k6 | `grafana-carga-y-estres-antes.png` (panel CPU) y CPU de Neon |
| Disco | Neon → proyecto → *Monitoring* (almacenamiento, lecturas/escrituras) · `scripts/monitoreo.sql` consultas 1 y 2 | Tamaño de la base frente a 0.5 GB; filas insertadas/actualizadas | `neon-monitoring-antes.png` (Rows) · **[falta: tamaño de la base]** |
| Red | Render → *Metrics* → *Bandwidth* / HTTP requests · Neon → conexiones | Bytes salientes, peticiones y conexiones activas | `render-red-antes.png` · conexiones en `neon-monitoring-antes.png` |
| Logs | Render → *Logs* | Una línea JSON por petición con `level`, `timestamp`, `request_id`, `route`, `status`, `duration_ms` | **[falta: `logs.png`]** |

Capturas en `evidencias/monitoreo/`, tomadas el 2026-12-09 durante la carga
(02:33–02:43 Lima) y el estrés (02:49–03:08) en producción:

| Recurso | Lectura de la captura |
|---|---|
| CPU (API) | Sube a ~11 % de un núcleo en las dos pruebas: el tope de 0.1 vCPU. Es el cuello de botella |
| CPU (Neon) | Muy por debajo de 0.25 vCPU: la base **no** es el límite |
| Memoria | 100 → ~170 MiB en el pico, lejos de los 512 MB |
| Conexiones | Pool de la API lleno (4 de 4) mientras dura cada prueba: las peticiones esperan CPU con la conexión tomada |
| Disco / filas | Neon *Rows*: pico de ~3.2 K filas **actualizadas**, la escritura de la sesión en cada lectura (lo que corrige #147) |
| Red | Render *Outbound*: ~9 MB en la hora de las pruebas (28 MB en el mes) |
| Errores | 5xx en 0 % y circuito del KYC cerrado todo el tiempo |

## Demo de 30 segundos (en vivo)

1. En la app, hacer un envío.
2. En Render → *Logs*, filtrar por `"route": "/v1/transfers"`: aparece la línea
   con `status` 201, su `request_id` y lo que tardó.
3. En Render → *Metrics*, señalar el pico de CPU y de red de ese minuto.
4. En Grafana, el panel de peticiones/s sube en el mismo minuto.

## Conectar Grafana Cloud (una vez)

1. Generar un token largo (`openssl rand -hex 32`) y guardarlo en Render →
   *Environment* como `METRICS_TOKEN`. Comprobar:
   `curl -s -u x:$TOKEN https://cuycashutp.onrender.com/metrics | head`.
2. Grafana Cloud (cuenta gratuita) → *Connections* → buscar la integración
   **Metrics Endpoint** → URL `https://cuycashutp.onrender.com/metrics`,
   autenticación *Basic*, usuario cualquiera, contraseña = el token, intervalo
   de 60 s. (Los nombres exactos del menú pueden variar: seguir el asistente.)
3. Crear el tablero *CuyCash* con estos paneles (PromQL):
   - Peticiones/s por ruta: `sum by (route) (rate(cuycash_http_requests_total[1m]))`
   - p95 por ruta: `histogram_quantile(0.95, sum by (le, route) (rate(cuycash_http_request_duration_seconds_bucket[5m])))`
   - Errores 5xx: `sum(rate(cuycash_http_requests_total{status=~"5.."}[5m]))`
   - CPU: `rate(process_cpu_seconds_total[5m])`
   - Memoria: `process_resident_memory_bytes`
   - Pool de conexiones: `cuycash_db_pool_checked_out` y `cuycash_db_pool_size`
   - Circuit breaker del KYC: `cuycash_circuit_breaker_state{name="kyc"}`
4. (Opcional) *Synthetic Monitoring* de Grafana sobre `/health` cada minuto:
   da el % de disponibilidad para el criterio de HA.

Nota: el plan Free de Render se duerme a los 15 min sin tráfico; mientras
duerme no hay métricas. Despertarlo 5 min antes de la demo.

## Evidencia de logs del laboratorio

Los simulacros de `infra/ha/` dejan los mismos logs JSON de cada réplica y del
balanceador (`resultados/api*.log`, `nginx.log`) y el uso de CPU, memoria y
red de cada contenedor cada 2 s (`resultados/recursos.csv`).
