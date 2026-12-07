# Pruebas de rendimiento (k6)

| Script | Qué simula | Uso |
|---|---|---|
| `humo.js` | 1 VU, 1 min | Confirmar que el entorno responde y preparar los usuarios |
| `carga.js` | (a) carga normal: 20 VUs sostenidos 5 min | Comparar contra el SLA |
| `estres.js` | (b) estrés: escalones 10 → 150 VUs hasta saturar | Encontrar el punto de quiebre y el cuello de botella |

Cada VU es una persona usando la app: ve sus cuentas y movimientos, a veces
envía S/ 1 a otro usuario sintético o vuelve a ingresar con su PIN. Las
peticiones van etiquetadas (`op:lectura`, `op:envio`, `op:ingreso`) y cada una
lleva un `X-Request-ID` que empieza con `k6-`, el mismo que queda en el log de
la API.

Usuarios **sintéticos**: DNI `00002001` en adelante (reservados para carga, no
son de RENIEC). El PIN llega por `K6_PIN` y no se guarda en ningún archivo.

## Correr

```sh
# Laptop (Perú → Render): latencia real de un usuario
cd perf/k6
BASE_URL=https://cuycashutp.onrender.com K6_PIN=****** \
K6_WEB_DASHBOARD=true K6_WEB_DASHBOARD_EXPORT=resultados/carga.html \
SALIDA=resultados k6 run carga.js

# GitHub Actions: Actions → "Rendimiento (k6)" → Run workflow
#   objetivo = laboratorio (misma imagen, 0.1 vCPU/512 MB, para el antes/después)
#   objetivo = produccion  (pide aprobación del environment production)
```

Variables: `VUS` (carga), `VUS_MAX` y `ESCALON` (estrés), `USUARIOS`,
`SOSTENIDO`, `DURACION` (humo), `SALIDA` (carpeta del resumen JSON).

## Notas para leer los resultados

- El **ingreso con PIN** nunca baja de ~350 ms: `UNIFORM_RESPONSE_SECONDS`
  iguala el tiempo de un DNI existente y uno inexistente (anti-enumeración).
  Es un piso intencional, no lentitud.
- El SLA de 200 ms del motor transaccional es **tiempo de servidor**. k6 mide
  de punta a punta (incluye la red hasta Oregón); el tiempo de servidor está
  en `cuycash_http_request_duration_seconds` (`/metrics`) y en `duration_ms` del log.
- Un 429 en envíos es el tope antienumeración (20 consultas de destinatario
  cada 10 min por titular), no saturación: sube `USUARIOS` si aparece.
- En local con SQLite la prueba de estrés da `database is locked`: SQLite
  admite un solo escritor. Las pruebas válidas son contra Postgres.
