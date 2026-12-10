# 4 · Alta disponibilidad y recuperación de desastres (4 pts)

Exponen: **Jair L.** (entorno, escenarios, métricas, HA, conclusiones) y
**Andersson** (recuperación DR-1 a DR-3). La guía exige evidencias separadas
de HA (continuidad ante fallo) y de recuperación (restauración tras pérdida).

## 1. Escenarios simulados

| ID | Fallo inducido | Dónde | Cómo se induce |
|---|---|---|---|
| HA-1 | Cae 1 de 3 réplicas de la API con tráfico | Laboratorio HA | `docker compose kill api2` durante k6 |
| HA-2 | Cae el Postgres primario | Laboratorio HA | `docker compose kill pg-primario`; el vigilante promueve la réplica |
| HA-3 | Indisponibilidad de una API externa (KYC) | Nube (Render) | Suspender `cuycash-kyc` en Render |
| DR-1 | Pérdida total de la base | GitHub Actions | Restaurar el respaldo cifrado en un Postgres 18 vacío |
| DR-2 | Datos dañados (`UPDATE` masivo sin `WHERE`) | Neon | *Instant restore* (PITR) de la rama a un instante anterior |
| DR-3 | Despliegue defectuoso | Render | `rollback-backend.yml` al commit sano |

## 2. Métricas de recuperación

| Métrica | Definición | Objetivo | Medido |
|---|---|---|---|
| RTO | Tiempo máximo para volver a operar | DR-1 ≤ 30 min · DR-2 ≤ 30 min · DR-3 ≤ 10 min | DR-1 **11 s** automatizado (ver nota) · DR-2 **7 min 11 s** · DR-3 **36 s** técnico · 6 min 12 s con la espera de aprobación |
| RPO | Datos máximos que se pueden perder (en tiempo) | Respaldo diario: ≤ 24 h · PITR: minutos · HA-2: 0 | DR-1: 151 s en el simulacro (≤ 24 h por política) · DR-2: **0 filas perdidas** (punto elegido al segundo) · HA-2: **0** · DR-3: **0** |
| Conmutación (failover) | Del primer al último error visto por el cliente | HA-1 < 5 s · HA-2 < 15 s | HA-1 **0 s** (ningún error) · HA-2 **6.28 s** |
| Disponibilidad | Peticiones exitosas ÷ totales durante la prueba | ≥ 99 % | **98.58 %** en 232 s (39 errores de 2 746, todos en la conmutación de la base) |

Justificación de los objetivos: es una banca de demostración con datos
sintéticos; un día de pérdida es tolerable para el respaldo lógico porque el
PITR de Neon cubre las últimas 6 h. En HA-2 el RPO debe ser 0 porque son
movimientos de dinero: por eso la réplica es **síncrona**.

Prototipo manual (2026-12-06, Postgres 18 local, una API, 10 VUs): el primario
se detuvo y la réplica se promovió 3.2 s después; el cliente vio 21 errores de
1 457 peticiones (98.56 %) en una ventana de 2.35 s, la API se recuperó sola sin
reiniciarse y el libro mayor quedó íntegro (`0,0,0`).

Simulacro en Docker (GitHub Actions, PR #146, 2026-12-07; 10 VUs, 3 réplicas
de 0.5 vCPU):

| Ventana | Peticiones | Errores | Disponibilidad | p95 |
|---|---:|---:|---:|---:|
| Antes de los fallos | 352 | 0 | 100.00 % | 145 ms |
| HA-1: 1 de 3 réplicas caída | 690 | 0 | 100.00 % | 591 ms |
| HA-2: primario caído y conmutación (15 s) | 204 | 39 | 80.88 % | 657 ms |
| Después de la conmutación | 1 500 | 0 | 100.00 % | 380 ms |

RPO de HA-2: 99 envíos confirmados al cliente, 99 en la base que sobrevivió
(**0 perdidos**, gracias a la réplica síncrona). Integridad `0,0,0`. La
disponibilidad global (98.58 %) queda bajo la meta de 99 % por los 6.28 s de
conmutación de la base: el vigilante espera 3 s antes de promover y las
conexiones del pool deben reabrirse. Mejora posible: bajar la espera a 1–2 s
(con más riesgo de falsos positivos) o un pooler delante de Postgres.

## 3. Entorno de pruebas

```
k6 ──▶ nginx (balanceador) ──▶ api1 · api2 · api3   (misma imagen que Render)
                                   │ asyncpg: host1,host2 + target_session_attrs=primary
                                   ▼
            pg-primario ══ replicación síncrona ══▶ pg-replica
                   ▲                                    ▲
                   └────────────── vigilante ───────────┘
```

Producción: 1 instancia de la API en Render (Free) + Neon (cómputo sin estado;
almacenamiento replicado por el proveedor) + KYC en otro servicio de Render.
Respaldos: artefactos cifrados de GitHub Actions (30 días) + PITR de Neon (6 h).

## 4. Herramientas y configuraciones

| Mecanismo | Dónde | Configuración |
|---|---|---|
| Sonda de salud | `/health` (proceso) y `/health/db` (base) | Render `healthCheckPath: /health`; `healthcheck` de Docker cada 2 s |
| Balanceo y reintento | `infra/ha/nginx.conf` | `max_fails=1 fail_timeout=5s`, `proxy_next_upstream error timeout http_502 http_503 non_idempotent` (seguro por la `idempotency_key`) |
| Seguimiento del primario | `app/db/base.py` | Varios hosts + `target_session_attrs=primary`; `pool_pre_ping` |
| Conmutación automática | `infra/ha/vigilante.sh` | 3 s sin respuesta → `pg_promote()` |
| Circuit breaker + fallback | `app/services/circuit_breaker.py` en el proxy del KYC | Se abre tras 2 fallos seguidos, 30 s abierto, 1 sonda; responde 503 con `retry_after_seconds` |
| Retry | Proxy del KYC | Reintenta 502/503/504 y conexión rechazada hasta 60 s (arranque en frío) |
| Respaldo automático | `respaldo-bd.yml` | Diario 03:00 Lima, `pg_dump` cifrado AES-256, 30 días, con simulacro de restauración |
| Rollback | `rollback-backend.yml` | Vuelve a un commit de `main` con aprobación |

## 5. Evidencias de alta disponibilidad

- **HA-1 y HA-2:** workflow *Simulacro de alta disponibilidad* → resumen del job
  (`informe-ha.md`) con disponibilidad por ventana, errores por incidente,
  tiempo de conmutación, RPO (envíos 201 frente a filas en la base que
  sobrevivió) e integridad. Artefacto: reporte HTML de k6, logs de nginx, de
  las réplicas y del vigilante. [Run 47754102469](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/47754102469) (2026-12-07).
- **HA-3:** captura de Render con `cuycash-kyc` suspendido; en el mismo minuto,
  `/v1/auth/authenticate`, `/v1/transfers` y `/v1/qr/*` responden 200/201 y
  `/v1/kyc/*` responde 503 al instante; log `circuit_breaker` `cerrado → abierto`
  y `cuycash_circuit_breaker_state{name="kyc"} 2` en Grafana.

  **Ejecutado en producción el 2026-12-09** con `infra/ha/ha3_kyc_caido.py`
  (tablas completas en `evidencias/ha/ha3-*.md`):

  | Fase (UTC) | KYC | Registro (`/v1/kyc/*`) | Banco: ingreso · cuentas · envío · movimientos | Circuito |
  |---|---|---|---|---|
  | Antes (20:12) | 200 | 200 en 311 ms | 200 · 200 · 201 · 200 | cerrado |
  | KYC suspendido (20:20) | **503** *Service Suspended* | intentos 1–2: 503 tras **~56 s** de reintentos; intentos 3–5: **503 en ~190 ms** con `retry_after_seconds` 30 | **200 · 200 · 201 · 200**, mismos tiempos que antes (ingreso 2.3–3.4 s, envío 3.6 s) | cerrado → **abierto** (3 rechazos) |
  | KYC reanudado (20:26) | 200 | 200 en 275 ms (la sonda) | 200 · 200 · 201 · 200 | abierto → **cerrado** solo |

  Conclusión: la caída del servicio externo **no afectó a ningún cliente con
  cuenta** (0 errores en el banco). Solo el alta de cuentas nuevas quedó
  degradada, y tras 2 fallos la respuesta pasa de ~56 s a ~0.2 s con un mensaje
  claro. La recuperación no requirió intervención: la primera petición tras los
  30 s fue la sonda y cerró el circuito. Pendiente de mejora: los 2 primeros
  usuarios esperan ~1 min, porque el proxy no distingue «suspendido» de
  «despertando» (los dos son 503 en Render).

## 6. Evidencias de recuperación

- **DR-1:** workflow *Respaldo y simulacro de restauración* → resumen con RTO
  medido, antigüedad del respaldo, filas iguales al origen e integridad del
  libro mayor. [Run 48385988381](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48385988381)
  (2026-12-09), resultado:

  | Medida | Valor |
  |---|---|
  | Respaldo de Neon (`pg_dump` + AES-256) | 15 s · 126 KB · SHA-256 verificado al descifrar |
  | **RTO** (descifrar + restaurar + verificar + API arriba) | **11 s** |
  | **RPO** de este simulacro (antigüedad del respaldo) | 151 s; por política, ≤ 24 h (PITR de Neon: minutos) |
  | Filas restauradas | 1 400 en 21 tablas, **idénticas** al origen |
  | Revisión del esquema | 0003 = la de `main` |
  | Integridad del libro mayor | `0,0,0` |
  | API sobre la base restaurada | `/health/db` ok |

  Los 11 s son la parte automatizable. Un incidente real suma lo humano del
  runbook (declarar, crear la base en Neon, cambiar `DATABASE_URL`, desplegar):
  estimado 15–20 min, dentro del objetivo de 30 min.
- **DR-2:** datos dañados por un error humano, recuperados con el *Instant
  restore* (PITR) de Neon. **Ejecutado el 2026-12-10** sobre `dr2-simulacro`,
  una rama copiada de `production` en ese momento: producción no se tocó.

  | Momento (UTC) | Hecho |
  |---|---|
  | 07:40:32 | Foto del antes: 23 cuentas (23 con saldo), 388 asientos, 171 envíos |
  | entre 07:41 y 07:43 | Accidente: `UPDATE accounts SET saldo_contable = 0;` (sin `WHERE`) |
  | 07:43:42 | `integridad.sql` lo detecta: **23 de 23 cuentas** con saldo distinto del libro mayor. Empieza el RTO |
  | — | Neon → *Backup & Restore* → vista previa a las 07:40:00 (23 cuentas con saldo) → *Restore*. Neon guarda el estado dañado en `dr2-simulacro_old_…` |
  | 07:50:53 | Integridad `0` transacciones descuadradas, `0` cuentas con saldo distinto; 23 · 23 · 388 · 171, **igual que el antes** |

  **RTO: 7 min 11 s** (objetivo ≤ 30 min); la restauración en sí tarda
  segundos, el resto fue ubicar la opción y elegir el instante. **RPO: 0
  filas perdidas**: entre el punto elegido (07:40:00) y el accidente no hubo
  otras escrituras en la rama. En producción el RPO es lo escrito entre el
  instante elegido y el accidente; como Neon deja elegirlo al segundo y
  previsualizar los datos, se pierden segundos, no el día de un respaldo.
  Alcance: la historia del plan Free es de 6 h; un daño notado más tarde se
  recupera con el respaldo diario (DR-1). La restauración es en el mismo
  lugar: la cadena de conexión no cambia y la API no se redespliega.

  Capturas en `evidencias/ha/`: `dr2-1-antes.png`, `dr2-2-dano-detectado.png`,
  `dr2-3-vista-previa-0740.png`, `dr2-4-integridad-restaurada.png`.

- **DR-3:** Actions → *rollback-backend* → commit anterior; `/health` muestra
  ese commit. Tiempo desde el disparo hasta `/health` = RTO.

  **Ejecutado en producción el 2026-12-09**
  ([run 48398713926](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48398713926)):
  de `e3bc1c0` (actual) a `0d2b9ac` (anterior, mismo esquema 0003).

  | Momento (UTC) | Hecho |
  |---|---|
  | 20:31:46 | Se declara el incidente y se lanza *Rollback backend* |
  | 20:37:22 | Un integrante aprueba en el environment `production` |
  | 20:37:58 | `/health` responde con `0d2b9ac` |
  | 20:38:09 | Prueba de humo contra producción en verde |

  **RTO técnico: 36 s** (aprobación → versión anterior sirviendo); con la
  verificación, 47 s. **RTO total: 6 min 12 s**, casi todo la espera de la
  aprobación humana, dentro del objetivo de 10 min. RPO: 0 (el rollback cambia
  el código, no los datos). Render no corta el servicio durante el cambio: la
  versión vieja atiende hasta que la nueva pasa `/health`.

  Límite conocido: el rollback solo es seguro entre commits con la **misma
  revisión de esquema**. La API exige al arrancar que la base esté en su
  revisión exacta, así que volver a un commit anterior a una migración ya
  aplicada deja la API sin arrancar (Render conserva la versión que corría).
  Por eso las migraciones de este proyecto solo agregan.

### Runbook de recuperación (DR-1, una página)

1. Declarar el incidente y anotar la hora (empieza el RTO).
2. Neon → crear un proyecto o rama vacía con Postgres 18; copiar su cadena.
3. Actions → artefacto `respaldo-neon-N` más reciente → descargar.
4. `gpg -d cuycash.dump.gpg > cuycash.dump` (clave `BACKUP_PASSPHRASE`).
5. `pg_restore --no-owner --no-privileges --dbname="$NUEVA" cuycash.dump`.
6. `psql "$NUEVA" -f services/api/scripts/integridad.sql` → debe dar `0,0,0`.
7. Render → `DATABASE_URL` = nueva cadena → *Manual deploy* (o `cd-backend`).
8. `services/api/scripts/smoke_prod.sh https://cuycashutp.onrender.com`.
9. Anotar la hora (fin del RTO) y la del respaldo usado (RPO).

## 7. Estado final y conclusiones

**Conclusión.** Se probaron los 6 escenarios; 4 de ellos en la nube real (3 en
producción y el DR-2 en una copia de su base).

| Escenario | Resultado | Objetivo | ¿Cumple? |
|---|---|---|---|
| HA-1 · cae 1 de 3 réplicas (laboratorio) | 0 errores, 0 s de conmutación | < 5 s | Sí |
| HA-2 · cae el Postgres primario (laboratorio) | 6.28 s de conmutación, **0 envíos perdidos**, integridad `0,0,0` | < 15 s · RPO 0 | Sí |
| Disponibilidad del simulacro HA-1 + HA-2 | 98.58 % en 232 s | ≥ 99 % | No (por los 6.28 s de HA-2) |
| HA-3 · cae el KYC (producción) | 0 errores para clientes con cuenta; circuito abierto y cerrado solo | Degradar sin caer | Sí |
| DR-1 · pérdida de la base (respaldo) | RTO 11 s automatizado (15–20 min estimado con lo humano), filas idénticas, `0,0,0` | ≤ 30 min | Sí |
| DR-2 · datos dañados (copia de producción en Neon) | RTO 7 min 11 s, 0 filas perdidas, integridad `0,0` tras restaurar | ≤ 30 min | Sí |
| DR-3 · despliegue defectuoso (producción) | RTO 36 s técnico, 6 min 12 s total, RPO 0 | ≤ 10 min | Sí |

La aplicación **ya está preparada para alta disponibilidad**: no guarda
sesión en el proceso para la banca, cada escritura de dinero es idempotente
(se puede reintentar en otra réplica), se conecta a varios hosts y sigue al
primario. Lo que falta es infraestructura, no código: producción corre una
sola instancia de la API (plan Free) y Neon Free sin réplica en caliente; la HA
real cuesta 2 instancias de pago (~US$ 14/mes) más una base con réplica.

Límites conocidos: el vigilante del laboratorio no hace *fencing* (riesgo de
dos primarios si la red se parte); el ingreso con OTP guarda estado en el
proceso; los dos primeros registros durante una caída del KYC esperan ~1 min;
el rollback solo es seguro entre commits con la misma revisión de esquema; y
el PITR de Neon Free solo alcanza 6 h hacia atrás.
