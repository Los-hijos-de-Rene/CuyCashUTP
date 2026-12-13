# Manual de despliegue en la nube

**Actualización técnica propuesta en #79 (30/10/2026):** la imagen y los
workflows de backend/seguridad pasan a Python 3.12. La auditoría del PR #94
detectó CVE-2026-114605 en `dnspython 2.8.0`; la versión corregida requiere
Python >=3.11, por lo que `requirements.txt` exige `dnspython>=2.9.0,<3`.
Se comprobó el build y la importación de la API en la imagen local nueva.
Este cambio de configuración no significa que se haya desplegado: producción
conserva su versión hasta una ejecución aprobada del CD.

**APF2 · criterio 3.2 (Manual de despliegue, CI/CD y rollback) y 3.3
(Evidencia de pruebas de despliegue).** El monitoreo de la base (3.4) está en
[`administracion-bd.md`](administracion-bd.md#5-monitoreo-en-producción-criterio-34)
y el plan de pruebas (3.1) en [`plan-de-pruebas.md`](plan-de-pruebas.md).

---

## 1. Arquitectura cloud

![Arquitectura en la nube de CuyCash](arquitectura/arquitectura-nube.png)

(HTML autocontenido en [`arquitectura/arquitectura-nube.html`](arquitectura/arquitectura-nube.html), hecho con el skill *stack-diagram*; versión oscura en `arquitectura-nube-oscuro.png`.) La misma vista en texto:

```
                                      ┌──────────────────────┐  ┌────────────────────┐
                                      │ KYC facial           │  │ Grafana Cloud      │
                                      │ Render (cuycash-kyc) │  │ paneles y alertas  │
                                      └─────────────▲────────┘  └───▲────────────────┘
                                   proxy + breaker  │               │ lee /metrics · 60 s
┌──────────────┐        ┌────────────┐        ┌─────┴───────────────┴──┐        ┌─────────────────┐
│ App Flutter  │        │ Cloudflare │        │ API FastAPI            │        │ Neon            │
│ Android      │─HTTPS─▶│ borde TLS  │─HTTPS─▶│ Render · Docker 3.12   │──TLS─▶ │ Postgres 18     │
│ production   │        │            │        │ 0.1 vCPU · 512 MB      │        │ Free · PITR 6 h │
└──────────────┘        └────────────┘        └───────────┬────────────┘        └────────┬────────┘
                                                          ▲                              │ diario
                                                          │ despliegue + rollback        ▼
┌──────────────┐      ┌────────────────────┐              │                     ┌────────┴────────┐
│ GitHub       │─push▶│ GitHub Actions     │──────────────┘                     │ Respaldo        │
│ monorepo     │      │ CI · CD aprobado   │                                    │ pg_dump cifrado │
└──────────────┘      └────────────────────┘                                    └─────────────────┘

```

Versión con íconos, capas del código y el flujo de un envío: láminas 3 a 5 de
la [presentación final](https://claude.ai/artifact/61d8qX7yx7XQHDWrzEwngH).

| Pieza | Servicio | Plan | Configuración versionada |
|---|---|---|---|
| API | Render, Web Service con Docker | Free (512 MiB, región Oregón) | `render.yaml`, `services/api/Dockerfile` |
| Base de datos | Neon, Postgres gestionado | Free (0.5 GB, PITR 6 h) | Ninguna en el repo: la cadena es un secreto |
| Borde / TLS | Cloudflare (lo pone Render) | — | — |
| App | APK/IPA con el flavor `production` | — | `apps/mobile/config.production.json` (no versionado) |

Por qué esta combinación: los planes gratuitos alcanzan para un proyecto de
aula, Render despliega desde el repositorio sin servidores que administrar y
Neon separa cómputo y almacenamiento, lo que da restauración a un punto en el
tiempo sin configurar respaldos.

## 2. Requisitos previos

- Cuenta en GitHub con acceso al repositorio `Los-hijos-de-Rene/CuyCashUTP`.
- Cuenta en [Render](https://render.com) y en [Neon](https://neon.tech).
- Flutter estable y Android SDK (o Xcode) para compilar la app.

## 3. Paso a paso

### Paso 1 · Crear la base en Neon

1. Neon → *New project* → nombre `cuycash`, Postgres 18, la región más cercana
   a Render (US West, Oregón).
2. En *Connection details* copiar la cadena **con** `?sslmode=require`:
   `postgresql://<usuario>:<clave>@<host>.neon.tech/<base>?sslmode=require`.
   Se pega tal cual: `app/db/base.py` la convierte al driver asyncpg y traduce
   `sslmode` a TLS.
3. (Recomendado) *Branches* → crear una rama `cuycash_test` para correr las
   pruebas de concurrencia sin tocar producción.

### Paso 2 · Crear el servicio en Render

1. Render → *New* → *Blueprint* → conectar el repositorio. Render lee
   `render.yaml` de la raíz:
   - `rootDir: services/api` (despliega solo el backend del monorepo),
   - `runtime: docker` con `services/api/Dockerfile`,
   - `healthCheckPath: /health`.
2. Render pide las variables marcadas `sync: false`. Cargar:

   | Variable | Valor |
   |---|---|
   | `DATABASE_URL` | La cadena de Neon del paso 1 |
   | `OTP_NOTIFIER` | `log` (el código aparece en *Logs*) o `telegram` para demostrar en vivo |
   | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Solo si `OTP_NOTIFIER=telegram` |
   | `KYC_BASE_URL`, `KYC_API_KEY` | Solo si se usa el proxy del KYC |

3. *Apply*. Render construye la imagen y la arranca. Al arrancar, el servicio
   verifica que el esquema esté migrado. Antes de arrancar esta versión, aplicar
   el procedimiento de [migraciones](migraciones.md).
4. Render → servicio → *Settings* → **Deploy Hook**: copiar la URL y guardarla
   en GitHub como secreto `RENDER_DEPLOY_HOOK_URL` (*Settings → Secrets and
   variables → Actions*). Es como una contraseña: quien la tiene, despliega.
5. A partir de aquí **Render no despliega solo** (`autoDeployTrigger: "off"`
   en `render.yaml`): lo hace el pipeline de GitHub Actions (§4).

### Paso 3 · Migrar sin perder datos

Seguir [migraciones.md](migraciones.md): respaldo/restauración comprobados,
adopción verificada de bases anteriores y `python -m alembic upgrade head`.
El arranque verifica la revisión; no aplica migraciones automáticamente. La
primera adopción debe completarse antes del despliegue de esta versión.

### Paso 4 · Verificar el despliegue

```sh
services/api/scripts/smoke_prod.sh https://cuycashutp.onrender.com
```

Debe terminar con `== 0 fallo(s)`. La documentación interactiva queda en
`https://cuycashutp.onrender.com/docs`.

### Paso 5 · Compilar la app contra producción

```sh
cd apps/mobile
cp config.example.json config.production.json
# editar: "AUTH_BASE_URL": "https://cuycashutp.onrender.com"
#         KYC_BASE_URL / KYC_API_KEY vacíos (la clave no va en el binario)
flutter build apk --flavor production -t lib/main_production.dart \
  --dart-define-from-file=config.production.json
# APK en build/app/outputs/flutter-apk/app-production-release.apk
```

Instalar el APK en el teléfono y registrarse: el registro abre sesión y
vincula ese teléfono.

## 4. Pipeline CI/CD (GitHub Actions)

```
PR ──▶ CI: qué cambió ─▶ Backend (Postgres) ─┐
                     └─▶ App (Flutter) ──────┴─▶ CI listo (check requerido)

merge a main ──▶ CD backend: CI ─▶ aprobación ─▶ deploy hook ?ref=<sha> ─▶ esperar /health = <sha> ─▶ smoke
                                   (environment production)
tag v* ─────────▶ Build APK ─▶ firma con la clave propia ─▶ Release + Firebase App Distribution
a mano ─────────▶ Rollback backend: validar commit ─▶ aprobación ─▶ deploy hook ?ref=<estable> ─▶ esperar ─▶ smoke
```

| Workflow | Archivo | Se dispara | Qué hace |
|---|---|---|---|
| **CI** (puerta) | `.github/workflows/ci.yml` | **Todo** PR y cada push a `main` | Detecta qué cambió y corre lo necesario: **Backend** (toda la suite `pytest` contra PostgreSQL 18, el motor de producción, concurrencia incluida) y/o **App** (`flutter analyze` + tests de la app y los paquetes). Termina con **`CI listo`**, el único check que exige la regla de `main` |
| Pasos compartidos | `.github/actions/pruebas-backend`, `pruebas-app` | — | Acciones compuestas: el CI y el CD prueban exactamente igual. En local la misma suite del backend corre sobre SQLite |
| CD backend | `.github/workflows/cd-backend.yml` | Push a `main` que toca el backend o `render.yaml`; o a mano | CI → **aprobación** → despliega **el commit probado** → espera a que `/health` lo reporte → `smoke_prod.sh` |
| Rollback backend | `.github/workflows/rollback-backend.yml` | A mano, con el commit estable y el motivo | Valida que el commit estuvo en `main` → **aprobación** → lo despliega → espera → humo |
| Build APK | `.github/workflows/build-apk.yml` | Tag `v*` o a mano | APK `production` firmado con la clave propia; adjunto a un Release (solo con tag) y enviado al grupo `equipo` de Firebase App Distribution |

### Pago con QR

Render necesita un secreto; sin él, `/v1/qr` responde 503 y la app muestra
que el servicio no está disponible.

| Variable | Valor |
|---|---|
| `QR_SIGNING_SECRET` | Al menos 32 bytes aleatorios (`openssl rand -hex 32`). Rotarlo invalida **todos** los QR, incluidos los "Mi QR" impresos (no los pagos hechos): rotarlo solo si se filtra |

El PIN se exige siempre para pagar con QR; ya no hay umbral sin PIN
(`QR_MONTO_BASE_CENTIMOS` se retiró y puede borrarse de Render).

Requiere las migraciones `0003` (tabla `qr_codigos`) y `0004`
(`qr_consumo_diario`, límite diario de pagos QR; arranca vacía, así que el día
del despliegue el consumo previo no cuenta). Los cobros emitidos con el
token anterior (caducaban en minutos) dejan de aceptarse al desplegar.

### Distribución del APK (alta única)

Sin la clave, Build APK falla: la de depuración cambia en cada runner y el APK
nuevo no actualizaría al instalado. Sin Firebase, el paso se omite y el APK
queda en el Release o en los artefactos de la corrida.

**1. Clave de firma.** Se crea una sola vez, fuera del repo. Si se pierde, los
APK nuevos no actualizan a los instalados: hay que guardarla (y su contraseña)
en un gestor de contraseñas.

```sh
keytool -genkeypair -v -keystore cuycash-release.jks -alias cuycash \
  -keyalg RSA -keysize 2048 -validity 10000
base64 -i cuycash-release.jks | gh secret set ANDROID_KEYSTORE_BASE64
gh secret set ANDROID_KEYSTORE_PASSWORD
gh secret set ANDROID_KEY_ALIAS --body cuycash
gh secret set ANDROID_KEY_PASSWORD   # la misma, si keytool no pidió otra
```

**2. Firebase.** En la consola de Firebase:

1. Crear un proyecto y agregar una app Android con el paquete `pe.cuycash.cuycash`.
2. En *App Distribution*, crear el grupo con alias `equipo` y agregar los correos.
3. En Google Cloud, crear una cuenta de servicio con el rol
   *Firebase App Distribution Admin* y descargar su clave JSON.
4. Guardar los secretos; después, borrar el JSON local:

```sh
gh secret set FIREBASE_APP_ID            # 1:…:android:…, en Configuración del proyecto
gh secret set FIREBASE_SERVICE_ACCOUNT < clave-de-servicio.json
```

**Primera instalación:** los APK anteriores llevan otra firma, así que hay que
desinstalarlos antes; se pierde la sesión del teléfono, no los datos del servidor.

**App y backend en el mismo repositorio no chocan**: cada CI se filtra por
carpeta, y un PR que toca ambos corre los dos. La app no tiene rollback remoto
(un APK instalado no se retrocede); por eso el backend debe seguir aceptando lo
que envían las versiones anteriores de la app.

**Regla de `main`** (*Settings → Rules → Rulesets*): solo se fusiona por PR,
con el check **`CI listo`** en verde; sin borrar la rama ni `force push`.

**Aprobación**: el environment `production` (*Settings → Environments*) exige
que un colaborador apruebe antes de desplegar o retroceder, y solo admite la
rama `main`. Quien lanzó el workflow puede aprobarlo él mismo.

**Saber qué versión corre**: `GET /health` → `{"status":"ok","version":"<commit>"}`
(Render pone el commit en `RENDER_GIT_COMMIT`).

## 5. Rollback

Hay dos caminos, y conviene conocer los dos:

| | Rollback backend (Actions) | Botón *Rollback* de Render |
|---|---|---|
| Dónde | GitHub → *Actions* → *Rollback backend* → *Run workflow* | Render → servicio → *Deploys* → *Rollback* |
| A qué versión | Cualquier commit que haya estado en `main` | Solo los **2 despliegues previos** (plan gratuito) |
| Velocidad | Minutos (reconstruye la imagen) | Segundos (reutiliza la imagen) |
| Trazabilidad | Queda el motivo, quién aprobó y el resultado del humo | Queda en *Events* de Render |
| Verificación | Espera la versión y corre `smoke_prod.sh` | Manual |

Paso a paso con Actions:

1. Copiar el commit de la última versión estable: lo dice el **resumen** de su
   ejecución de *CD backend* ("Antes / Ahora"), o `GET /health` antes de
   desplegar lo nuevo.
2. *Actions → Rollback backend → Run workflow*: pegar el commit y el motivo.
3. Aprobar en el environment `production`.
4. Esperar el verde: el resumen muestra la versión retirada y la restaurada.
5. **En `main`, `git revert` del cambio malo** y PR: si no, el siguiente
   despliegue lo trae de vuelta.
6. **Los datos no vuelven atrás.** Lo que la versión mala escribió sigue en la
   base: revisarlo con `scripts/monitoreo.sql` y corregirlo con un asiento de
   ajuste o, si hace falta, con la restauración a un punto en el tiempo de
   Neon (`administracion-bd.md` §3).

## 6. Guion de la demostración de rollback

Un mismo error contado en tres actos: el CI protege, un error que el CI no ve
llega a producción y se retrocede, y el rollback no arregla los datos.

**Preparación** (antes de la clase): abrir `/health` para despertar el
servicio; anotar el commit estable que devuelve; tener la app `production`
instalada con una cuenta y saldo.

1. **El CI protege.** Rama con el depósito simulado al doble en
   `services/api/app/api/v1/routers/transfers.py` (`recargar`: acreditar
   `monto * 2`). PR → *CI* en rojo (job *Backend*)
   (`test_una_recarga_acredita_y_deja_el_libro_cuadrado` y otras) → no se puede
   desplegar.
2. **Un error que las pruebas no ven.** El desarrollador cree que el doble es
   una promoción y cambia también las pruebas para que esperen el doble. CI en
   verde → merge → *CD backend* → aprobar → producción. En la app: depositar
   S/ 10 y la constancia dice S/ 20. Las pruebas verifican lo que el equipo
   cree correcto, no lo que el negocio pide: para eso existe el rollback.
   *Rollback backend* con el commit estable → aprobar → verde. Depositar
   S/ 10: entran S/ 10. `/health` muestra el commit restaurado.
3. **El rollback no deshace los datos.** El saldo sigue inflado con los S/ 10
   de más: se muestra en el historial y con la consulta 7 de
   `monitoreo.sql`. Se corrige con un asiento de ajuste, y en `main` se hace
   `git revert` del cambio.

Tiempos aproximados: CI backend ~2 min, build de Render ~3 min, rollback por
Actions ~4 min (el botón de Render, segundos).

## 7. Operación

| Situación | Qué pasa | Qué hacer |
|---|---|---|
| El servicio duerme (plan Free de Render, 15 min sin tráfico) | La primera petición tarda ~1 min | Abrir `/health` antes de una demostración |
| El KYC (`cuycash-kyc`, plan Free) duerme tras 15 min | Arranca en frío (~1 min). La app avisa con `POST /v1/kyc/warmup` al abrir el registro (202 inmediato; el backend toca `{KYC_BASE_URL}/health`, como máximo una vez por minuto) y, si la espera pasa de 8 s, explica el motivo en pantalla. El proxy sigue reintentando hasta `KYC_WAKE_TIMEOUT_SECONDS` | Antes de una demostración, abrir el registro (o el `/health` del KYC) unos minutos antes; mantenerlo despierto exige un cron o un plan de pago |
| Neon suspende el cómputo (5 min sin uso) | La primera consulta lo despierta (~1 s) | Nada: `pool_pre_ping` descarta las conexiones muertas |
| Despliegue fallido | Render mantiene la versión anterior | Ver *Events* y *Logs* en Render |
| Volver a una versión anterior | — | §5 (Actions o botón de Render) |
| Datos dañados | — | Restauración PITR (ver `administracion-bd.md` §3) |

## 8. Evidencia de pruebas de despliegue

### Ejecución del 2026-10-07 15:40 UTC (antes de desplegar este avance)

```
== https://cuycashutp.onrender.com  2026-10-07T15:40:41Z
OK    API viva (/health) (200)
FALLO Base de datos responde (/health/db): esperaba ok, llegó {"detail":"Not Found"}
OK    HTTP redirige a HTTPS (301)
OK    Ruta protegida sin token (401)
FALLO Token inventado: esperaba 401, llegó 500
FALLO falta la cabecera strict-transport-security
FALLO falta la cabecera x-content-type-options
FALLO falta la cabecera x-frame-options
OK    sin CORS abierto
INFO  latencia de /health en caliente: 0.299190s
== 5 fallo(s)
```

Lectura de los fallos:

- `/health/db` y las tres cabeceras **todavía no estaban desplegados**: se
  añadieron en este avance (`app/main.py`).
- **El 500 con un token inventado fue un hallazgo real.** Repetida la
  petición segundos después, todas las rutas respondieron 401. Causa probable:
  Neon había suspendido el cómputo y el pool de la API entregó una conexión
  cerrada. Se corrigió con `pool_pre_ping=True` en `app/db/base.py`.
  **Pendiente de confirmar en producción**: desplegar, dejar el servicio 5 min
  sin tráfico y volver a correr el script.

Otras comprobaciones del mismo día: `GET /openapi.json` lista 29 rutas, entre
ellas `/v1/movements` y `/v1/me/alias` (lo último fusionado está en
producción); `GET /health` respondió en 0,68 s en frío y 0,30 s en caliente.

### Ejecución del 2026-10-07 16:45 UTC (con #16 desplegado, commit `7afe54a`)

```
== https://cuycashutp.onrender.com  2026-10-07T16:45:43Z
OK    API viva (/health) (200)
      versión desplegada: 7afe54a4fd03fc16413571ebe2b8938595bf5f7c
OK    Base de datos responde (/health/db) (ok)
      {"status":"ok","database":"postgresql","latency_ms":1573.6}
OK    HTTP redirige a HTTPS (301)
OK    Ruta protegida sin token (401)
OK    Token inventado (401)
OK    cabecera strict-transport-security
OK    cabecera x-content-type-options
OK    cabecera x-frame-options
OK    sin CORS abierto
INFO  latencia de /health en caliente: 0.300833s
== 0 fallo(s)
```

Los 1 573 ms de `/health/db` son Neon despertando del reposo (scale to zero):
la consulta llegó a una base dormida y **respondió bien**, sin el 500 de la
corrida anterior. Es la confirmación práctica de `pool_pre_ping`.

### Ejecución por el pipeline

> Al fusionar el PR del pipeline, el job *Desplegar en Render* de *CD
> backend* corre este mismo script tras desplegar; su salida queda en el log
> de la ejecución en *Actions* (capturarla para el PDF).

### Capturas para el PDF

- [ ] Render → *Dashboard* del servicio en estado *Live*, con el último deploy.
- [ ] Render → *Events* (historial de despliegues).
- [ ] Render → *Logs* durante un ingreso.
- [ ] Navegador en `https://cuycashutp.onrender.com/docs` (candado HTTPS).
- [ ] Terminal con `scripts/smoke_prod.sh` en `0 fallo(s)`.
- [ ] Teléfono con la app `production`: registro, inicio con saldo, envío y su
      constancia.
- [ ] Neon → *Tables* mostrando los datos creados desde el teléfono.
