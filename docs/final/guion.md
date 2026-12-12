# 5 · Guion de la sustentación (~40 min)

Diapositivas: [CuyCash · Presentación final](https://claude.ai/artifact/61d8qX7yx7XQHDWrzEwngH) (el expositor de cada lámina va al pie y lo que dice, en las notas del orador). Sin reparto de minutos: la sesión dura ~40 min con preguntas.

Pilares: 1) aportes · 2) orden y síntesis · 3) dominio de los artefactos ·
4) sistema funcionando con alta disponibilidad. Cada integrante muestra **su**
PR cuando le pregunten qué aportó.

| Quién | Qué | Pantalla |
|---|---|---|
| Jair C. | Problema; arquitectura en tres láminas: despliegue en la nube (app → Cloudflare → API en Render → Neon; KYC detrás del proxy con circuit breaker; Grafana; GitHub Actions y respaldo), capas del código (app y API) y el flujo de un envío de punta a punta; aportes por fase: libro mayor con partida doble e idempotencia, KYC facial, QR firmado, CI/CD con aprobación y rollback | Láminas «Qué corre dónde», «Capas» y «Un envío de dinero» |
| Gian Piero | Rendimiento: entorno, métricas, k6, carga vs. estrés, tabla SLA, cuello de botella (argon2 en 0.1 vCPU), mejoras | Reporte HTML de k6 + Render *Metrics* |
| Jeremy | Mantenimiento: monitoreo continuo, radon y perfil, el UPDATE de la sesión, pruebas antes/después, −91 % de escrituras | Grafana + `mantenimiento.md` §7 |
| Andersson | Monitoreo en vivo (CPU, memoria, disco, red, logs con `request_id`) y DR-1, DR-2 y DR-3 medidos | Render, Neon, resumen del simulacro |
| Jair L. | HA: escenarios, RTO/RPO/failover/disponibilidad, HA-1 y HA-2 del laboratorio, conclusiones | Resumen del job de HA |
| Jheampierre | **Demo en vivo** (APK del run 48428246920): ingreso → envío → «Mi QR» en un teléfono y pago con monto libre desde el otro; Andersson suspende el KYC; otro envío funciona; el registro informa que la verificación no está disponible sin romperse | Teléfono espejado + Render |
| Jair C. | Observaciones del APF3 (matriz) y cierre | `observaciones-apf3.md` |

## Antes de empezar (T−10 min)

- Despertar Render y el KYC (abrir `/health` de ambos). Grafana ya lo mantiene
  despierto cada 60 s, pero el KYC no.
- Los dos teléfonos con el APK nuevo (con «Mi QR»); los APK anteriores reciben
  `QR_UPDATE_REQUIRED` al pagar un QR estático.
- Pestaña abierta con el resumen del *Simulacro de alta disponibilidad*
  ([run 47754102469](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/47754102469)):
  HA-1 y HA-2 se muestran desde ahí, no en vivo (la laptop de la demo no tiene
  Docker y la HA en vivo ya la cubre la caída del KYC en producción).
- Video grabado de la demo y capturas, por si falla la red.
- Nunca demostrar desde `localhost` la parte de producción.

## Preguntas que cualquiera debe poder responder

1. ¿Cuánta carga aguanta producción y qué la limita?
2. ¿Qué es RTO y RPO, y cuánto midieron?
3. ¿Qué cambio hicieron por mantenibilidad, cómo lo encontraron y cuánto mejoró?
4. ¿Cómo saben que el dinero cuadra después de restaurar o conmutar?
   (`scripts/integridad.sql`: descuadres, saldos distintos y diferencia global en 0)
5. ¿Por qué la HA de réplicas está en un laboratorio? (plan Free con una
   instancia; misma imagen y misma app; costo de la HA real)
6. ¿Por qué el balanceador puede reintentar un POST de dinero sin cobrar dos
   veces? (la `idempotency_key`)
7. ¿Por qué el ingreso tarda al menos 350 ms? (respuesta uniforme anti-enumeración)

## Respuestas cortas con los números (2026-12-09, producción)

1. Estable hasta 50 usuarios con 0 % de errores, pero se satura en ~8
   (≈ 6 RPS). Lo limita la CPU de la API (0.1 vCPU, argon2 del PIN); la base
   va sobrada. Con CPU sin límite, el mismo código cumple el SLA.
2. RTO = cuánto tardamos en volver a operar; RPO = cuántos datos podemos
   perder. DR-1: 11 s automatizado (15–20 min con lo humano), RPO 151 s.
   DR-2 (Neon PITR): 7 min 11 s, 0 filas perdidas. DR-3: 36 s técnico, 6 min 12 s
   con la aprobación, RPO 0. HA-2: RPO 0.
3. La sesión se reescribía en cada lectura. Lo vimos en Neon (*Rows*
   actualizadas ≫ insertadas). Arreglo: renovarla como mucho una vez por hora.
   −91 % de filas actualizadas; en producción +11 % de throughput.
4. HA-3: con el KYC suspendido, 0 errores para clientes con cuenta; el
   registro responde 503 en 0.2 s tras 2 fallos y se recupera solo.
