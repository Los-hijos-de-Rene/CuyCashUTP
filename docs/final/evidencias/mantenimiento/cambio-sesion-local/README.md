# Cambio: la sesión deja de escribirse en cada petición

Medido el 2026-12-06 en una laptop (Apple Silicon) con Postgres 18 local, la
misma base y la misma prueba antes y después: `k6 run carga.js` con 20 VUs y
2 min sostenidos (`USUARIOS=20`). Estadísticas de Postgres reiniciadas
(`pg_stat_reset()`) y `VACUUM FULL sessions` antes de cada corrida.

| Métrica | Antes | Después | Cambio |
|---|---:|---:|---:|
| Peticiones GET autenticadas | 4 891 | 4 885 | — |
| `UPDATE` en `sessions` (`n_tup_upd`) | 5 043 | 0 | −100 % |
| Tuplas muertas en `sessions` | 107 | 0 | −100 % |
| Filas actualizadas en toda la base (`tup_updated`) | 5 506 | 475 | −91 % |
| Lecturas p95 (k6) | 15 ms | 16 ms | igual (ruido) |
| Errores HTTP | 0 % | 0 % | — |

Archivos: `k6.txt` (resumen), `k6-carga-resumen.json` (todas las métricas de
k6), `sessions.txt` (`n_tup_upd|n_tup_hot_upd|n_dead_tup`), `db.txt`
(`xact_commit|xact_rollback|tup_updated`), `metrics-get.txt` (histograma del
servidor por ruta GET).

En local la latencia no cambia: el UPDATE es barato con disco y CPU locales.
El efecto en latencia se mide en producción (Render → Neon, donde cada UPDATE
es un viaje de red) antes y después del despliegue.
