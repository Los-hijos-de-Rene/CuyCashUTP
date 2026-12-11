# 6 · Levantamiento de observaciones del APF3 (4 pts)

Expone: **Jair C.** En el APF3 el equipo obtuvo el puntaje máximo en todos los
criterios salvo **dos, calificados con 1 de 2 puntos** (*En proceso 1*):
«Validación y verificación del sistema en la plataforma Cloud» y
«Sustentación». Esas son las observaciones del APF3 (OBS-05 y OBS-06). La
matriz incluye además las del APF2 (OBS-01 a OBS-04), con su cierre verificable.

Evidencia de la calificación: `evidencias/apf3/rubrica-apf3-puntajes-parciales.png`
(captura de la rúbrica calificada en el aula virtual).

**Lectura honesta del run de OBS-05:** los 26 casos pasan, pero 0 de 9 pasos
con umbral de tiempo quedan dentro de él (ingreso ~2.4 s frente a 1.5 s, envío
~2.7 s frente a 1 s). Es el mismo límite de CPU del plan Free que explica
`rendimiento.md`: lo funcional y la integración cumplen; la latencia, no.

## Observaciones del APF3

| ID | Observación (criterio calificado) | Qué faltó para el estándar | Acción correctiva | Evidencia verificable | Estado |
|---|---|---|---|---|---|
| OBS-05 | Validación y verificación en la plataforma Cloud: 1 de 2 (*En proceso 1*: «pruebas funcionales en la plataforma cloud») | Pruebas **funcionales y de integración** en la nube, con usabilidad y automatización. En el APF3 la UAT con escritura contra Render quedó sin completar (capítulo E, «⏳ No completado») y no hubo pruebas de integración contra la nube | Verificación automatizada contra producción: `services/api/scripts/verificacion_cloud.py` + workflow *Verificación en la nube* (`verificacion-cloud.yml`, con aprobación). 16 casos funcionales (ingreso, recarga, envío, idempotencia, saldo insuficiente, directorio, QR dinámico, «Mi QR», movimientos), 8 de integración (Render, HTTPS, Neon, KYC externo vía proxy, rechazo del alta sin KYC aprobado, integridad del libro mayor en Neon) y 2 de usabilidad (mensajes de error para la persona), con tiempo por paso frente a su umbral | [Run 48806608484](https://github.com/Los-hijos-de-Rene/CuyCashUTP/actions/runs/48806608484) (2026-12-11, producción en `ed2b6ec`): **26 de 26 casos OK**, incluida la integridad del libro mayor en Neon (`0,0,0`) y el KYC externo respondiendo el desafío. Resumen y JSON en `evidencias/apf3/verificacion-cloud-48806608484.*`. Además, en producción: k6 (1 846 comprobaciones OK, `rendimiento.md`) y HA-3 con el KYC caído (`alta-disponibilidad.md`) | **100 %** (levantada el 2026-12-11) |
| OBS-06 | Sustentación: 1 de 2 (*En proceso 1*: 2 de 4 puntos) | Exponer los aportes de cada integrante, sostener los artefactos con dominio y mostrar el sistema funcionando en la nube | Cada integrante expone el criterio que trabajó, con su propio PR; lámina de aportes por integrante; notas del orador por lámina y lámina de respuestas con números; demo en vivo en producción con el APK actual y caída controlada del KYC; guion con orden fijo | Diapositivas: [CuyCash · Presentación final](https://claude.ai/artifact/61d8qX7yx7XQHDWrzEwngH) · `guion.md` · run de la verificación en la nube (OBS-05) | Preparada; se demuestra en la sustentación final |

## Observaciones heredadas del APF2

| ID | Observación registrada | Acción correctiva | Evidencia verificable | Estado |
|---|---|---|---|---|
| OBS-01 | Cada tarea con responsable en GitHub Projects | Un dueño por ítem, revisor distinto | 51 de 51 ítems comprometidos (todo lo que no está en *Backlog*) con responsable; 64 de 73 en total | 100 % (#104 asignado a Jair L. el 2026-12-10) |
| OBS-02 | Prioridad por niveles | Campo *Nivel de prioridad* P0/P1/P2 + número de orden | Vista agrupada por nivel (`docs/apf3/evidencias/capturas-manuales/projects-prioridad.png`) | 100 % (cerrada el 2026-11-02) |
| OBS-03 | Todos los integrantes avanzan y lo reflejan | PR propio de cada integrante, aprobado por otro | PR fusionados por integrante (2026-12-11): fardcrex (Jair C.) 74 · AnderssonEspinoza 4 · JheampierreRaPe (Jheampierre) 4 · jeremy16R (Jeremy) 3 · pierog30 (Gian Piero) 1 · JALC2004 (Jair L.) 1, #163 | 6 de 6 (100 %) |
| OBS-04 | Estado, tamaño y sprint al día | *Size*, estado y *Sprint* en todas las tarjetas | Estado: 73 de 73. Tamaño: 51 de 51 comprometidos (estimado al cierre en los 19 que no lo tenían). Sprint: 51 de 51. El 2026-12-11 se agregaron al campo *Sprint* las iteraciones que faltaban, con sus fechas reales (Sprint 1–4 desde el 2026-08-24 y Sprint 7–8 hasta el 2026-12-13); los 18 ítems sin sprint cerrados el 7–8/10 van al Sprint 4 por su fecha de cierre y los 3 abiertos (#2, #127, #129) al Sprint 8, el actual. Sprint 5 y 6 no cambiaron | 100 % |

Al corte del 2026-11-04 (capítulo A del APF3): OBS-02 cerrada; OBS-01, 03 y 04
en cierre (42 de 72 ítems asignados; 5 de 6 integrantes con PR). Al
2026-12-10 se asignó dueño a los 20 ítems comprometidos que no lo tenían (al
integrante que los registró) y tamaño a los 19 que faltaban. El 2026-12-10
Jair L. se unió como colaborador, se le asignó #104 y el 2026-12-11 fusionó su
PR #163 (`docs/final/usabilidad.md`).

## Aportes por integrante (para OBS-06)

| Integrante | Criterio final que expone | PR propios (selección) |
|---|---|---|
| Jair C. (SM) | Apertura y observaciones | Libro mayor, cuentas, envíos, KYC, CI/CD, QR estático y límite diario (74 PR) |
| Gian Piero | Rendimiento | #120 casos QR y pruebas funcionales del APF3 |
| Jeremy | Mantenimiento ISO 25010 | #138 pagos QR firmados · #132 pruebas de integración (Telegram, KYC, PostgreSQL) · #126 contrato OpenAPI |
| Andersson | Monitoreo y recuperación | #122 evidencias de nube y UAT · #121 Docker sin privilegios · #95 migraciones, desembolso y consultas admin · #94 cronograma de préstamos |
| Jair L. | Alta disponibilidad | #163 evaluación heurística de usabilidad |
| Jheampierre | Demo en vivo | #125 cobro y pago con QR en la app · #124 bloqueo por inactividad · #123 suite de usabilidad · #135 CI contra PostgreSQL 18 |

Comandos (en la raíz del repo):

```sh
gh pr list -R Los-hijos-de-Rene/CuyCashUTP --state merged --limit 300 --json author \
  -q 'group_by(.author.login)|map({autor:.[0].author.login,prs:length})'
gh project item-list 1 --owner Los-hijos-de-Rene --limit 300 --format json
gh workflow run verificacion-cloud.yml -R Los-hijos-de-Rene/CuyCashUTP
```
