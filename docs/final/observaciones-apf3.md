# 6 · Levantamiento de observaciones del APF3 (4 pts)

Expone: **Jair C.** En la sustentación del APF3 el docente **no registró
observaciones nuevas**. La matriz lo declara y, para mostrar el 100 %, incluye
la única observación heredada (APF2) con su cierre verificable a la fecha de
entrega.

| ID | Observación registrada | Acción correctiva | Evidencia verificable | Estado |
|---|---|---|---|---|
| OBS-00 | APF3: sin observaciones registradas por el docente | — | Rúbrica calificada del APF3 (captura del aula virtual) **[adjuntar: la sube Jair C.]** | No aplica |
| OBS-01 | APF2: cada tarea con responsable en GitHub Projects | Un dueño por ítem, revisor distinto | 50 de 51 ítems comprometidos (todo lo que no está en *Backlog*) con responsable; 63 de 73 en total | 98 % (falta #104, cuyo dueño Jair L. aún no es colaborador del repo) |
| OBS-02 | APF2: prioridad por niveles | Campo *Nivel de prioridad* P0/P1/P2 + número de orden | Vista agrupada por nivel (`docs/apf3/evidencias/capturas-manuales/projects-prioridad.png`) | 100 % (cerrada el 2026-11-02) |
| OBS-03 | APF2: todos los integrantes avanzan y lo reflejan | PR propio de cada integrante, aprobado por otro | PR fusionados por autor (2026-12-10): fardcrex 74 · AnderssonEspinoza 4 · JheampierreRaPe 4 · jeremy16R 3 · pierog30 1 | 5 de 6 (83 %): falta el PR de Jair L. |
| OBS-04 | APF2: estado, tamaño y sprint al día | *Size*, estado y *Sprint* en todas las tarjetas | Estado: 73 de 73. Tamaño: 51 de 51 comprometidos (estimado al cierre en los 19 que no lo tenían). Sprint: 30 de 51; los 21 restantes se cerraron antes de crear las iteraciones (Sprint 5 y 6) | Estado y tamaño 100 %; sprint 59 % (no se asigna un sprint que no existió) |

Al corte del 2026-11-04 (capítulo A del APF3): OBS-02 cerrada; OBS-01, 03 y 04
en cierre (42 de 72 ítems asignados; 5 de 6 integrantes con PR). Al
2026-12-10 se asignó dueño a los 20 ítems comprometidos que no lo tenían (al
integrante que los registró) y tamaño a los 19 que faltaban.

Lo único que no se puede cerrar desde el repositorio: Jair L. no es
colaborador. Para el 100 % de OBS-01 y OBS-03 hace falta invitarlo, que se
asigne #104 y que abra un PR propio aprobado por otro integrante.

Comandos (en la raíz del repo):

```sh
gh pr list -R Los-hijos-de-Rene/CuyCashUTP --state merged --limit 300 --json author \
  -q 'group_by(.author.login)|map({autor:.[0].author.login,prs:length})'
git shortlog -sne origin/main
gh project item-list 1 --owner Los-hijos-de-Rene --limit 300 --format json
```
