## Verificación en la nube · 2026-12-11T14:51:27+00:00

Destino `https://cuycashutp.onrender.com` · commit `ed2b6eccbd6149518f0ee589827dc1fdb53e7280`

**26 de 26 casos OK (100.0 %)** · tiempos dentro del umbral: 0 de 9

| ID | Tipo | Caso | Resultado | s | Umbral s | Detalle |
|---|---|---|---|---|---|---|
| I1 | Integración | Render sirve la API desplegada (/health) | OK | 0.078 |  | commit ed2b6eccbd6149518f0ee589827dc1fdb53e7280 |
| I2 | Integración | La API alcanza la base Neon (/health/db) | OK | 1.623 |  | HTTP 200 |
| I3 | Integración | Render fuerza HTTPS (HTTP → 301) | OK |  |  | HTTP 301 |
| I4 | Integración | Cabeceras de seguridad en el borde (HSTS, nosniff) | OK |  |  |  |
| I0 | Integración | Alta sin verificación KYC aprobada: rechazada (403 KYC_REQUIRED) | OK | 0.574 |  | «Verifica tu identidad antes de crear la cuenta.» |
| F1a | Funcional | Ingreso con PIN del usuario sintético 1 | OK | 2.477 | 1.5 | HTTP 200 |
| F1b | Funcional | Ingreso con PIN del usuario sintético 2 | OK | 2.375 | 1.5 | HTTP 200 |
| F2 | Funcional | Cada titular ve su cuenta en soles | OK | 0.59 | 0.3 |  |
| F3 | Funcional | Perfil: DNI y alias del titular | OK | 0.35 | 0.3 |  |
| F4 | Funcional | Recarga de S/ 10.00 suma al saldo | OK | 1.501 |  | 100100 → 101100 céntimos |
| F5 | Funcional | Buscar destinatario por DNI: nombre enmascarado y su cuenta | OK | 0.474 | 0.3 |  |
| F6 | Funcional | Envío de S/ 1.00 con PIN: débito y crédito exactos | OK | 2.715 | 1.0 | A 101100 → 101000 · B 99700 → 99800 |
| F7 | Funcional | Reintento con la misma clave: mismo envío, sin cobrar dos veces | OK | 2.337 |  | HTTP 200 |
| F8 | Funcional | Envío mayor al saldo: rechazado y saldos intactos | OK | 2.274 |  | HTTP 400 INSUFFICIENT_FUNDS |
| U1 | Usabilidad | El rechazo por saldo explica qué pasó, en español | OK |  |  | «No te alcanza el saldo disponible.» |
| F9 | Funcional | Emitir un cobro QR de S/ 2.00 | OK | 0.547 |  |  |
| F10 | Funcional | El pagador ve monto y destinatario antes de confirmar | OK | 0.791 |  |  |
| F11 | Funcional | Pagar el cobro QR con PIN descuenta S/ 2.00 | OK | 2.995 | 1.0 | HTTP 201 |
| F12 | Funcional | Un cobro QR no se puede pagar dos veces | OK | 2.38 |  | HTTP 409 QR_ALREADY_PAID |
| U2 | Usabilidad | El segundo pago rechazado lo explica a la persona | OK |  |  | «Este QR ya fue pagado.» |
| F13 | Funcional | Obtener «Mi QR» de la cuenta | OK | 0.674 |  |  |
| F14 | Funcional | Pagar «Mi QR» con monto libre (S/ 1.50) | OK | 3.302 | 1.0 | HTTP 201 |
| F15 | Funcional | Los movimientos recientes del titular incluyen el envío | OK | 0.452 | 0.3 |  |
| I5 | Integración | Precalentar el servicio externo de KYC | OK | 0.053 |  | HTTP 202 |
| I6 | Integración | Desafío de liveness desde el KYC externo, vía el proxy | OK | 26.202 |  | HTTP 200 |
| I7 | Integración | Libro mayor íntegro en Neon tras las pruebas (0,0,0) | OK |  |  | 0,0,0 |
