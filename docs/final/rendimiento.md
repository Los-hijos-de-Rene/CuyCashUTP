# 1 · Evaluación de rendimiento (4 pts)

Expone: **Gian Piero**. Ocho elementos obligatorios; omitir uno baja a 3 pts.
Todos los valores salen de corridas en producción (2026-12-09).

## 1. Entorno de pruebas

| Capa | Producción (lo que se evalúa) | Laboratorio (antes/después controlado) |
|---|---|---|
| API | Render Web Service, Docker (`services/api/Dockerfile`), plan Free: 0.1 vCPU, 512 MB, Oregón; 1 instancia; uvicorn 1 proceso | La misma imagen en GitHub Actions con `--cpus 0.1 --memory 512m` |
| Base de datos | Neon, Postgres 18, plan Free (0.5 GB, se suspende tras 5 min); región **AWS us-east-2 (Ohio)**; la API está en Oregón, así que cada consulta cruza EE. UU. | Postgres 18 en el mismo runner |
| Pool | `DB_POOL_SIZE=2`, `DB_MAX_OVERFLOW=2` (máx. 4 conexiones), `pool_pre_ping` | Igual |
| Hash del PIN | argon2id 64 MiB, `PIN_HASH_CONCURRENCY=2` | Igual |
| Generador de carga | k6 desde GitHub Actions (EE. UU.) o desde una laptop en Lima | k6 en el runner (sin red de por medio) |
| Datos iniciales | Usuarios sintéticos `00002001…` con S/ 1 000 cada uno, creados por `setup()` de k6; base con los datos reales de la demo | Base vacía + los mismos usuarios sintéticos |

## 2. Métricas evaluadas

| Métrica | Definición | Fuente |
|---|---|---|
| Latencia media | Promedio de `http_req_duration` (envío → último byte de la respuesta) | k6 |
| P95 / P99 | Tiempo bajo el cual quedan el 95 % / 99 % de las peticiones | k6 (`summaryTrendStats`) |
| Throughput (RPS) | Peticiones completadas por segundo (`http_reqs.rate`) | k6 |
| VUs concurrentes | Usuarios virtuales activos; cada VU es una persona usando la app | k6 (`vus`, `vus_max`) |
| Tasa de errores HTTP | `http_req_failed`: respuestas 5xx o sin respuesta ÷ total | k6 |
| Tiempo de servidor | Duración dentro de la API, sin la red: histograma `cuycash_http_request_duration_seconds` y `duration_ms` del log | `/metrics`, logs de Render |

## 3. Herramientas

- **k6** (`perf/k6/`): `humo.js`, `carga.js`, `estres.js`; reporte HTML del
  dashboard web de k6 (`K6_WEB_DASHBOARD_EXPORT`) y resumen JSON.
- **Recolectores durante la prueba:** métricas de Render (CPU, memoria, red),
  Neon *Monitoring* (conexiones, consultas), Grafana Cloud leyendo `/metrics`
  de la API, y el log JSON por petición (cada petición de k6 lleva un
  `X-Request-ID` `k6-…` que aparece en el log).
- En laboratorio: `docker stats` cada 2 s (`recursos.csv`).

## 4. Resultados y comparación con el SLA

| Operación | Umbral | Origen | Carga (20 VUs) | Estrés (hasta 50 VUs) | ¿Cumple? |
|---|---|---|---|---|---|
| Lecturas p95 | < 300 ms | Meta del curso (sesión 27) | 5 350 ms | 8 174 ms | No |
| Envío, tiempo de servidor | < 200 ms | SLA motor transaccional | 2.5–3.4 s (`duration_ms` del log de Render) | no se midió aparte | No (argon2 del PIN en 0.1 vCPU) |
| Envío p95 extremo a extremo | < 1 s | Meta del equipo | 8 331 ms | 11 192 ms | No |
| Ingreso con PIN p95 | < 1.5 s | SLA autenticación | 7 125 ms | 9 969 ms | No |
| Errores HTTP | < 1 % | Meta del curso | 0.00 % (1 892 peticiones) | 0.00 % (5 715 peticiones) | Sí |

**Carga en producción, ANTES del cambio de sesión** (2026-12-09 07:34–07:42 UTC,
[run 48253000080](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48253000080),
commit `386a726`; artefactos en `evidencias/rendimiento/produccion-antes/`): 20 VUs,
1 892 peticiones, 4.1 RPS, 579 visitas, **0 % de errores** y 1 846 de 1 846
comprobaciones correctas. Latencia: media 3.1 s, p95 5.8 s, p99 7.2 s. Con 20
personas a la vez la API **no se cae pero se satura**: 0.1 vCPU no alcanza y
todas las peticiones hacen cola, incluso las lecturas que no usan argon2
(p95 5.3 s frente a 92 ms con 1 VU en el laboratorio de igual CPU).

**Estrés en producción, ANTES** (2026-12-09 07:50–08:07 UTC,
[run 48255228398](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48255228398),
tope 50 VUs en escalones 3 → 8 → 17 → 25 → 33 → 50): 5 715 peticiones, 5.8 RPS,
**0 % de errores**, p95 8.2 s, máx. 19 s. Visitas completadas por segundo, por minuto
(del log de k6):

| VUs | 3 | 8 | 17 | 25 | 33 | 50 |
|---|---|---|---|---|---|---|
| Visitas/s | 1.0–1.5 | 2.0 | 2.2 | 2.1 | 2.1 | 2.0 |

El sistema llega a su techo con ~8 usuarios simultáneos y se mantiene plano:
no rechaza peticiones (no hay 5xx ni *timeouts*), las encola. Es el patrón de
un servidor limitado por CPU, no por la base (el pool de 4 se llena porque las
peticiones esperan CPU con la conexión tomada).

Referencia de laboratorio local (CPU sin límite, no es Render): carga de 20
VUs → lecturas p95 15 ms, envío p95 57 ms, ingreso p95 357 ms, 0 % errores,
23.4 RPS.

## 5. Gráficos y reportes

Reportes y capturas de las corridas en producción:

1. Reporte HTML de k6 de la carga (latencia y VUs en el tiempo):
   `evidencias/rendimiento/produccion-antes/carga.html` y
   `produccion-despues/carga.html`, con su resumen JSON.
2. Reporte HTML de k6 del estrés: `produccion-antes/estres.html`.
3. Grafana en el mismo intervalo (peticiones/s, p95 por ruta, CPU, memoria,
   pool): `evidencias/monitoreo/grafana-carga-y-estres-antes.png` y
   `grafana-carga-despues.png` (al final de este capítulo y del siguiente).
4. Render (red) y Neon (CPU, conexiones, filas): capturas del capítulo 3.

## 6. Pruebas de carga y estrés

| | (a) Carga normal | (b) Estrés |
|---|---|---|
| Script | `carga.js` | `estres.js` |
| Perfil | 0 → 20 VUs en 1 min, 5 min sostenidos, bajada 30 s | Escalones de 2 min. En producción, con `VUS_MAX=50`: 3 → 8 → 17 → 25 → 33 → 50 VUs (la misma proporción del perfil de laboratorio 10 → 25 → 50 → 75 → 100 → 150) |
| Pausa entre visitas | 1–3 s (persona real) | 0.2 s (presión máxima) |
| Mezcla | 3 lecturas por visita; 10 % envía S/ 1; 5 % vuelve a ingresar | Igual, con 2 % de envíos (para no medir el tope antienumeración) |
| Punto de saturación | — | **~8 VUs**: desde ahí el throughput no sube (≈ 2 visitas/s, ≈ 6 RPS) y cada usuario extra solo agrega cola. Sin errores hasta 50 VUs |

## 7. Cuellos de botella

Diagnóstico con datos, de mayor a menor probabilidad. Se confirma o descarta
con el estrés en producción:

1. **CPU de 0.1 vCPU + argon2 del PIN.** El perfil (`evidencias/perfilamiento/perfil-envio.txt`)
   muestra que verificar el PIN es el 86 % del tiempo de un envío (~26 ms en un
   núcleo completo; en 0.1 vCPU, ~10× más). Ingreso y envío compiten por la
   misma CPU que las lecturas, y `PIN_HASH_CONCURRENCY=2` pone en cola a los
   demás. Señal esperada: CPU de Render al 100 % y p95 del ingreso creciendo antes que el de lecturas.
   **Confirmado en laboratorio** (misma imagen con 0.1 vCPU, 1 VU): envío p95
   2.3 s e ingreso p95 2.3 s, frente a 47 ms y 355 ms con CPU completa; las
   lecturas, sin argon2, quedan en 92 ms.
2. **Pool de 4 conexiones.** Con más de 4 peticiones simultáneas tocando la
   base, las demás esperan (`cuycash_db_pool_checked_out` en `/metrics` pegado en 4).
3. **Escritura de la sesión en cada petición** (encontrado con la prueba): un
   UPDATE por lectura, descartado al final. Corregido en `perf/sesion-ligera`
   (ver mantenimiento §5).
4. **Red Render (Oregón) ↔ Neon (Ohio, us-east-2)** y arranque en frío del plan Free (no es
   cuello bajo carga, pero sí en la primera petición).

Hallazgo de diseño: el ingreso nunca baja de ~350 ms porque
`UNIFORM_RESPONSE_SECONDS` iguala el tiempo de un DNI existente y uno
inexistente (anti-enumeración). Es intencional.

## 8. Conclusiones y acciones de mejora

**Conclusión.** Con 20 usuarios simultáneos el sistema en producción es
**estable pero lento**: 0 % de errores en 1 892 peticiones (y en 5 715 con el
estrés hasta 50 VUs), pero ningún umbral de latencia se cumple (lecturas p95
5.3 s frente a 300 ms; ingreso p95 7.1 s frente a 1.5 s). El punto de saturación
está en **~8 usuarios** (≈ 6 RPS): desde ahí el throughput queda plano y cada
usuario extra solo agrega cola, sin rechazos.

El límite es la **CPU de la API** (0.1 vCPU del plan Free), no la base ni la
red: Grafana muestra la CPU pegada en ~11–12 % de un núcleo (el tope) mientras
la CPU de Neon queda baja, y los logs muestran lecturas de 0.4–1 s dentro de la
API frente a 2.7 s vistas por k6 (la diferencia es la cola). El argon2 del PIN
es el 86 % del tiempo de un envío. Con la misma imagen y CPU sin límite, las
mismas 20 VUs dan lecturas p95 de 15 ms y envío p95 de 57 ms: **el código
cumple el SLA; el plan de hosting no**.

Se aplicó una mejora medida (no reescribir la sesión en cada lectura): −91 %
de filas actualizadas, +11 % de throughput y −11 % de latencia media de
lecturas en producción. El paso siguiente para cumplir el SLA es dar CPU a la
API (instancia ≥ 0.5 vCPU, ~US$ 7/mes), no más optimización de código.

Acciones ya identificadas:

| Acción | Estado | Efecto esperado |
|---|---|---|
| No escribir la sesión en cada petición | Hecho y desplegado (#151) | Medido en producción: +11 % de throughput y −11 % de latencia media de lecturas con la misma CPU (mantenimiento §7) |
| Subir a una instancia de pago (≥ 0.5 vCPU) o 2 instancias | Planificado (costo) | argon2 deja de dominar; HA real |
| Pool de conexiones acorde a la CPU | Planificado | Menos espera bajo carga |
| Caché de lecturas de saldo | Descartado por ahora | El saldo debe ser exacto; la consulta ya es rápida |
