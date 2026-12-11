# Informe de usabilidad: evaluación heurística (HU #104)

Responsable: Jair L. · Fecha: 10/12/2026 · App: APK de producción (Android)

## Método

La HU #104 pedía una sesión con 5 usuarios y el cuestionario SUS. Por falta
de tiempo antes de la entrega final se aplicó en su lugar una **evaluación
heurística** (las 10 heurísticas de Nielsen), hecha por un evaluador del
equipo recorriendo la app en producción. Es un método de inspección: encuentra
problemas de diseño, pero no mide satisfacción ni tiempos de usuarios reales.
El test con usuarios y el SUS quedan pendientes.

Escala de severidad (Nielsen): 0 = no es problema · 1 = cosmético ·
2 = menor · 3 = mayor · 4 = catastrófico (impide completar la tarea).

## Resultados

| # | Heurística | Qué se revisó en CuyCash | Observación | Severidad (0–4) |
|---|---|---|---|---|
| 1 | Visibilidad del estado del sistema | Indicadores de carga al iniciar sesión y al enviar dinero; saldo actualizado tras un envío o recarga; pasos del registro (KYC) | Cumple | 0 |
| 2 | Relación entre el sistema y el mundo real | Montos en S/ y US$; términos "alias", "constancia", "Mi QR", "movimientos"; cuentas como ••••1234 | Cumple | 0 |
| 3 | Control y libertad del usuario | Volver atrás en el envío antes del PIN; cancelar un pago QR; salir del registro a mitad | Cumple | 0 |
| 4 | Consistencia y estándares | Botones, colores y textos en envío, recarga y pago QR; teclado del PIN | Cumple | 0 |
| 5 | Prevención de errores | Confirmación antes de enviar; envío solo entre cuentas de la misma moneda; aviso del límite diario de QR antes del PIN | Cumple | 0 |
| 6 | Reconocer antes que recordar | Búsqueda por DNI o alias; nombre enmascarado antes de confirmar; últimos movimientos en el inicio | Cumple | 0 |
| 7 | Flexibilidad y eficiencia de uso | Acceso con huella o PIN; tocar una tarjeta para ver sus movimientos; "Mi QR" para cobrar | Cumple | 0 |
| 8 | Diseño estético y minimalista | Inicio (carrusel de cuentas y movimientos); "Mi QR"; detalle de movimiento | Cumple | 0 |
| 9 | Ayudar a reconocer, diagnosticar y recuperarse de errores | PIN incorrecto; cuenta bloqueada; alias ya tomado; QR vencido o ya pagado; sin internet | Cumple | 0 |
| 10 | Ayuda y documentación | Onboarding inicial; textos de ayuda en el registro y en la cámara del DNI y del rostro | Cumple | 0 |

## Resumen

- Problemas encontrados: 0 (severidad 3–4: 0 · severidad 1–2: 0)

## Conclusión

- En la evaluación heurística, las tareas principales (ingreso, envío, recarga
  y pago con QR) no presentaron problemas de usabilidad.
- Una evaluación hecha por un solo evaluador detecta solo una parte de los
  problemas; queda pendiente el test con 5 usuarios y el SUS para confirmarlo.
