# Diagramas de arquitectura

Hechos con el skill [stack-diagram](https://github.com/caru-ini/stack-diagram):
cada `.html` es autocontenido (logos y fuentes embebidos) y es la fuente; los
`.png` se sacan de él. Cada diagrama tiene versión clara y `-oscuro`.

## En la nube

Qué corre dónde: app → Cloudflare → API en Render → Postgres en Neon, el KYC
detrás del proxy con circuit breaker, Grafana leyendo `/metrics`, y GitHub
Actions desplegando con aprobación y respaldando la base cada día.

![Arquitectura en la nube](arquitectura-nube.png)

## App Flutter (`apps/mobile`)

Features por capas: la pantalla habla con su Bloc, el Bloc con casos de uso
(`application/`), que usan el dominio (`domain/`, con `Either` y `Money` de
`core_kernel`) y los repos de `infrastructure/` (HTTP con dio; `Memory*` en el
flavor `mock`). La inyección por flavor arma el grafo; los adaptadores usan los
plugins del teléfono.

![Arquitectura de la app Flutter](arquitectura-app.png)

## Backend Python (`services/api`)

`api/v1` (rutas y esquemas Pydantic con `StrictInt` en céntimos) → `core`
(sesión, dispositivo, PIN con argon2id, métricas) → `services` (libro mayor,
QR firmado con límite diario, circuit breaker del KYC) → `db` (SQLAlchemy async
y Alembic) → Postgres 18.

![Arquitectura del backend Python](arquitectura-backend.png)
