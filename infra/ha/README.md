# Laboratorio de alta disponibilidad

Producción corre en una sola instancia del plan gratuito de Render. Este
laboratorio levanta la **misma imagen** de la API con la topología de HA para
medir qué pasa cuando algo cae (escenarios HA-1 y HA-2 de
`docs/final/alta-disponibilidad.md`).

| Componente | Papel | Configuración clave |
|---|---|---|
| `lb` (nginx) | Balanceador, puerto 8080 | `max_fails=1 fail_timeout=5s`; reintenta en otra réplica (`proxy_next_upstream`, también POST: es seguro por la `idempotency_key`) |
| `api1..3` | Réplicas de la API | `healthcheck` a `/health`; `DATABASE_URL` con los dos nodos y `target_session_attrs=primary` |
| `pg-primario` | Postgres 18 primario | replicación **síncrona** (RPO = 0) |
| `pg-replica` | Réplica en caliente | `pg_basebackup` + streaming |
| `vigilante` | Conmutación automática | 3 s sin respuesta del primario → `pg_promote()` en la réplica |

## Correr

```sh
infra/ha/simulacro.sh            # necesita Docker (OrbStack/Colima) y k6
CONSERVAR=1 infra/ha/simulacro.sh   # deja el laboratorio arriba para la demo
```

O en GitHub: Actions → *Simulacro de alta disponibilidad* → Run workflow.
Resultados en `infra/ha/resultados/`: `informe-ha.md`, reporte HTML de k6,
`recursos.csv` (CPU/memoria/red por contenedor) y los logs JSON.

## Demo en vivo (con el laboratorio arriba)

```sh
docker compose -f infra/ha/docker-compose.yml kill api2         # HA-1
docker compose -f infra/ha/docker-compose.yml kill pg-primario  # HA-2
docker compose -f infra/ha/docker-compose.yml logs -f vigilante lb
```

## Límites conocidos (decirlos en la exposición)

- El vigilante no hace *fencing*: si el primario viejo volviera, habría dos
  primarios. Patroni + etcd lo resuelven; aquí el primario caído no se reinicia.
- Estado en memoria de cada proceso: el `pending_token` del ingreso desde un
  teléfono nuevo (OTP) y el tope antienumeración viven en el proceso. Con
  varias réplicas, el ingreso con OTP necesitaría afinidad de sesión o Redis.
  El ingreso desde un teléfono de confianza (el de la prueba) no depende de eso.
