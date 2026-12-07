# 5 · Guion de la sustentación (20 min)

Pilares: 1) aportes · 2) orden y síntesis · 3) dominio de los artefactos ·
4) sistema funcionando con alta disponibilidad. Cada integrante muestra **su**
PR cuando le pregunten qué aportó.

| Min | Quién | Qué | Pantalla |
|---|---|---|---|
| 0:00–2:30 | Jair C. | Problema, arquitectura en la nube (app → Render → Neon; KYC aparte), aportes por fase: libro mayor con partida doble e idempotencia, KYC facial, QR firmado, CI/CD con aprobación y rollback | Diagrama de `docs/despliegue.md` |
| 2:30–6:00 | Gian Piero | Rendimiento: entorno, métricas, k6, carga vs. estrés, tabla SLA, cuello de botella (argon2 en 0.1 vCPU), mejoras | Reporte HTML de k6 + Render *Metrics* |
| 6:00–9:30 | Jeremy | Mantenimiento: monitoreo continuo, radon y perfil, el UPDATE de la sesión, pruebas antes/después, −91 % de escrituras | Grafana + `mantenimiento.md` §7 |
| 9:30–12:00 | Andersson | Monitoreo en vivo (CPU, memoria, disco, red, logs con `request_id`) y DR-1/DR-2/DR-3 | Render, Neon, resumen del simulacro |
| 12:00–15:00 | Jair L. | HA: escenarios, RTO/RPO/failover/disponibilidad, HA-1 y HA-2 del laboratorio, conclusiones | Resumen del job de HA |
| 15:00–18:00 | Jheampierre | **Demo en vivo**: ingreso → envío → pago QR; Andersson suspende el KYC; otro envío funciona; el registro informa que la verificación no está disponible sin romperse | Teléfono espejado + Render |
| 18:00–19:00 | Jair C. | Observaciones del APF3 (matriz) y cierre | `observaciones-apf3.md` |
| 19:00–20:00 | — | Margen | |

## Antes de empezar (T−10 min)

- Despertar Render y el KYC (abrir `/health` de ambos).
- Laptop con el laboratorio de HA arriba (`CONSERVAR=1 infra/ha/simulacro.sh`)
  como respaldo de la demo de HA.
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
