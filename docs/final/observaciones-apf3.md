# 6 · Levantamiento de observaciones del APF3 (4 pts)

Expone: **Jair C.** En la sustentación del APF3 el docente **no registró
observaciones nuevas**. La matriz lo declara y, para mostrar el 100 %, incluye
la única observación heredada (APF2) con su cierre verificable a la fecha de
entrega.

| ID | Observación registrada | Acción correctiva | Evidencia verificable | Estado |
|---|---|---|---|---|
| OBS-00 | APF3: sin observaciones registradas por el docente | — | Rúbrica/acta del APF3 **[adjuntar]** | No aplica |
| OBS-01 | APF2: cada tarea con responsable en GitHub Projects | Un dueño por ítem, revisor distinto | Vista *Table* agrupada por responsable, fecha visible **[captura]** | [cerrar: 0 ítems comprometidos sin dueño] |
| OBS-02 | APF2: prioridad por niveles | Campo *Nivel de prioridad* P0/P1/P2 + número de orden | Vista agrupada por nivel (`docs/apf3/evidencias/capturas-manuales/projects-prioridad.png`) | 100 % (cerrada el 2026-11-02) |
| OBS-03 | APF2: todos los integrantes avanzan y lo reflejan | PR propio de cada integrante, aprobado por otro | `gh pr list --state merged --json author` + `git shortlog -sne` **[pegar con fecha]** | [cerrar: 6 de 6 con PR fusionado] |
| OBS-04 | APF2: estado, tamaño y sprint al día | *Size*, estado y *Sprint* en todas las tarjetas | Vista *Board* y *Roadmap* **[captura]** | [cerrar] |

Al corte del 2026-11-04 (capítulo A del APF3): OBS-02 cerrada; OBS-01, 03 y 04
en cierre (42 de 72 ítems asignados; 5 de 6 integrantes con PR). Las tareas de
la entrega final (un PR por integrante con su evidencia) cierran OBS-03; el
resto es ordenar el tablero.

Comandos (en la raíz del repo):

```sh
gh pr list -R Los-hijos-de-Rene/CuyCashUTP --state merged --limit 300 --json author \
  -q 'group_by(.author.login)|map({autor:.[0].author.login,prs:length})'
git shortlog -sne origin/main
gh project item-list 1 --owner Los-hijos-de-Rene --limit 300 --format json
```
