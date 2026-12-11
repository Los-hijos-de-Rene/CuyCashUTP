# Proyecto final · evidencias por criterio

Rúbrica S12F-PROY-2026A (20 pts). Guía oficial: `final/Guía de Presentación del
Proyecto Final.pdf` (fuera del repositorio). Cada criterio tiene un documento
con sus elementos obligatorios, los números medidos y dónde está la evidencia.

| Criterio (pts) | Documento | Expone | Herramienta / artefacto en el repo |
|---|---|---|---|
| 1. Rendimiento (4) | [rendimiento.md](rendimiento.md) | Gian Piero | `perf/k6/`, workflow *Rendimiento (k6)* |
| 2. Monitoreo y mantenimiento (4) | [mantenimiento.md](mantenimiento.md) | Jeremy | `app/core/observabilidad.py`, `scripts/perfilar.py`, radon, rama `perf/sesion-ligera` |
| 3. Validación del monitoreo (2) | [monitoreo.md](monitoreo.md) | Andersson | Render *Metrics/Logs*, Neon *Monitoring*, Grafana Cloud |
| 4. Alta disponibilidad y DRP (4) | [alta-disponibilidad.md](alta-disponibilidad.md) | Jair L. (HA) · Andersson (DR) | `infra/ha/`, workflows *Simulacro de alta disponibilidad* y *Respaldo y simulacro de restauración*, circuit breaker del KYC |
| 5. Sustentación (2) | [guion.md](guion.md) | Todos · demo: Jair L. (con Andersson) | — |
| 6. Observaciones APF3 (4) | [observaciones-apf3.md](observaciones-apf3.md) | Jair C. | GitHub Projects, `gh pr list` |

**Anexo:** [usabilidad.md](usabilidad.md), evaluación heurística de la HU #104 (Jair L., PR #163).

**Diapositivas:** [CuyCash · Presentación final](https://claude.ai/artifact/61d8qX7yx7XQHDWrzEwngH), con el expositor al pie de cada lámina y su texto en las notas del orador.

**Informe técnico (PDF):** [`informe-final.pdf`](informe-final.pdf), armado
con `python docs/final/generar_informe.py` desde estos mismos documentos (no
se edita a mano: si cambia un número, se cambia el `.md` y se regenera).

## Orden de ejecución (importa)

El cambio de mantenimiento se mide **antes y después en producción**. Si se
despliega todo junto, se pierde el "antes".

1. Desplegar la observabilidad, k6, HA, DR y el circuit breaker (PR de
   `feat/final-observabilidad`). Cargar `METRICS_TOKEN` en Render y conectar
   Grafana Cloud.
2. Configurar los secretos del environment `production`: `K6_PIN`,
   `NEON_BACKUP_URL`, `BACKUP_PASSPHRASE`.
3. **Medir el ANTES en producción:** *Rendimiento (k6)* → `produccion` ·
   `carga`, y luego `estres`. Guardar artefactos y capturas de Render/Grafana
   del mismo intervalo.
4. Desplegar el cambio (`perf/sesion-ligera`).
5. **Medir el DESPUÉS** con la misma prueba y comparar (mantenimiento §7).
6. Correr *Simulacro de alta disponibilidad* y *Respaldo y simulacro de
   restauración*; DR-2 (PITR en Neon) y DR-3 (rollback) a mano, con capturas.

## Lo medido hasta hoy (2026-12-06)

Todo en una laptop (Apple Silicon) con Postgres 18 local; sirve para validar
las herramientas y el cambio. **No reemplaza** las corridas en Render/Neon.

| Medición | Resultado |
|---|---|
| Humo k6 (1 VU) contra Postgres | 0 % errores; lecturas p95 12 ms; envío p95 47 ms; ingreso 355 ms (piso anti-enumeración) |
| Estrés k6, 60 VUs (CPU sin límite) | 213.7 RPS; lecturas p95 132 ms; errores 0.33 %, todos 429 del tope antienumeración |
| Perfil de un envío (pyinstrument) | 86 % del tiempo en verificar el PIN (argon2); motor de asientos 5 % |
| Complejidad (radon) | 306 bloques, media A (2.65); 6 en C/D, el peor `ledger.post` D (28) |
| Cambio de sesión, 20 VUs 2 min | UPDATE en `sessions` 5 043 → 0; filas actualizadas 5 506 → 475 (−91 %) |
| Conmutación de Postgres (prototipo manual) | 21 errores de 1 457 (98.56 %) en 2.35 s; API se recupera sola; libro mayor íntegro |
| Respaldo → restauración en base vacía | Filas idénticas en las 21 tablas; integridad `0,0,0` |
| **Humo k6 con 0.1 vCPU y 512 MB (GitHub Actions, límites de Render Free)** | Lecturas p95 92 ms; **envío p95 2.3 s; ingreso p95 2.3 s** (argon2 sin CPU); 0 % errores. Envío e ingreso no cumplen el SLA de 1.5 s en esa CPU |
| **Simulacro de HA en Docker (GitHub Actions, PR #146)** | HA-1: 0 errores. HA-2: conmutación 6.28 s, 39 errores; RPO 0 (99 de 99 envíos confirmados); integridad `0,0,0`; disponibilidad 98.58 % en 232 s |
