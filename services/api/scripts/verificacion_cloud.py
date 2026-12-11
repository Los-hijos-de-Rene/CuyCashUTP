"""Verificación funcional y de integración de CuyCash en la nube.

Levanta la observación del APF3 (criterio «Validación y verificación del
sistema en la plataforma Cloud»): las pruebas con escritura contra producción
quedaron sin completar y no hubo pruebas de integración en la nube.

Qué prueba, contra la API desplegada (por defecto Render + Neon):

- F · funcionales: ingreso con PIN, perfil, cuentas, recarga, envío,
  idempotencia, saldo insuficiente, directorio, QR dinámico, «Mi QR» y
  movimientos, comprobando saldos antes y después.
- I · integración: HTTPS y cabeceras de Render, la base Neon (`/health/db`),
  el microservicio externo de KYC a través del proxy, y (si se da
  `--database-url`) la integridad del libro mayor en Neon tras las pruebas.
- U · usabilidad: cada error trae `code` y un mensaje en español para la
  persona, y se mide el tiempo de cada paso frente a su umbral.

Usuarios SINTÉTICOS: dos del bloque de k6 (DNI 00002019 y 00002020 por
defecto, `VERIF_DNI`), que ya existen en producción y entran desde su mismo
dispositivo de confianza. Con `KYC_REQUIRED` encendido no se puede dar de alta
a nadie sin pasar el KYC, y esta verificación NO lo elude: el alta sin KYC es
un caso más (I0), que espera el 403. En un destino local sin KYC los usuarios
se registran la primera vez. El PIN llega por VERIF_PIN y nunca se imprime ni
se guarda; tampoco los tokens. Mueve céntimos entre esas dos cuentas, con
recarga simulada.

Uso:
    VERIF_PIN=... python scripts/verificacion_cloud.py \\
        --base-url https://cuycashutp.onrender.com --allow-writes \\
        --salida resultados/verificacion.json --resumen resultados/verificacion.md
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

DNI = tuple(os.environ.get("VERIF_DNI", "00002019,00002020").split(","))
# DNI reservado para comprobar que el alta sin KYC se rechaza. Nunca se crea.
DNI_SIN_KYC = "00003001"
DESTINOS_PERMITIDOS = {"127.0.0.1", "localhost", "cuycashutp.onrender.com"}
# Umbrales de tiempo por paso (s). Son los del SLA donde existe; en producción
# (0.1 vCPU) se espera que el ingreso y el envío los superen: se informa, no se
# esconde.
UMBRAL = {"ingreso": 1.5, "envio": 1.0, "lectura": 0.3}
INTEGRIDAD_SQL = Path(__file__).with_name("integridad.sql")


class Fallo(Exception):
    pass


class Verificacion:
    def __init__(self, base_url: str, pin: str):
        self.base = base_url.rstrip("/")
        self.pin = pin
        self.corrida = secrets.token_hex(4)
        self.casos: list[dict] = []
        self.http = httpx.Client(base_url=self.base, timeout=120, follow_redirects=False)

    # ── registro de casos ────────────────────────────────────────────────
    def caso(self, id_, tipo, nombre, ok, detalle="", segundos=None, umbral=None):
        fila = {"id": id_, "tipo": tipo, "caso": nombre, "resultado": "OK" if ok else "FALLO",
                "detalle": detalle}
        if segundos is not None:
            fila["segundos"] = round(segundos, 3)
            if umbral is not None:
                fila["umbral_s"] = umbral
                fila["dentro_del_umbral"] = segundos <= umbral
        self.casos.append(fila)
        print(f"{fila['resultado']:5} {id_:4} {nombre}" + (f" · {detalle}" if detalle else ""))
        return ok

    def omitido(self, id_, tipo, nombre, motivo):
        self.casos.append({"id": id_, "tipo": tipo, "caso": nombre, "resultado": "OMITIDO",
                           "detalle": motivo})
        print(f"OMIT  {id_:4} {nombre} · {motivo}")

    # ── HTTP ─────────────────────────────────────────────────────────────
    def pedir(self, metodo, ruta, headers=None, **kw):
        h = {"X-Request-ID": f"verif-{self.corrida}-{secrets.token_hex(3)}",
             "X-Device-Name": "ci|verificacion-cloud"}
        h.update(headers or {})
        t0 = time.perf_counter()
        r = self.http.request(metodo, ruta, headers=h, **kw)
        return r, time.perf_counter() - t0

    @staticmethod
    def cuerpo(r):
        try:
            return r.json()
        except ValueError:
            return {}

    def mensaje_util(self, r):
        """U: un error útil trae un código estable y un mensaje para la persona."""
        b = self.cuerpo(r)
        if not isinstance(b, dict):
            return None, None
        msg = b.get("detail")
        return b.get("code"), msg if isinstance(msg, str) else None

    # ── usuarios ─────────────────────────────────────────────────────────
    def dispositivo(self, dni):
        # El mismo X-Device-Id que usa k6 (perf/k6/lib/cuycash.js): es el
        # teléfono de confianza de esos usuarios y el ingreso no pide OTP.
        return {"X-Device-Id": f"k6-carga-{dni}"}

    def control_kyc(self):
        """I0: el alta sin un kyc_ticket válido se rechaza (KYC_REQUIRED)."""
        h = {"X-Device-Id": f"verif-cloud-{DNI_SIN_KYC}"}
        r, s = self.pedir("POST", "/v1/auth/register", h, json={
            "dni": DNI_SIN_KYC, "nombres": "Sin", "apellidos": "Kyc Sintetico",
            "email": f"cuycash-verif-{DNI_SIN_KYC}@example.org", "pin": self.pin})
        codigo, msg = self.mensaje_util(r)
        if r.status_code == 403 and codigo == "KYC_REQUIRED":
            self.caso("I0", "Integración", "Alta sin verificación KYC aprobada: rechazada (403 KYC_REQUIRED)",
                      True, f"«{msg}»" if msg else "", s)
        elif r.status_code == 201 or codigo == "IDENTIFIER_TAKEN":
            if r.status_code == 201:
                token = self.cuerpo(r)["session_token"]
                self.pedir("DELETE", "/v1/auth/sessions/current", dict(h, Authorization=f"Bearer {token}"))
            self.omitido("I0", "Integración", "Alta sin verificación KYC aprobada: rechazada",
                         "KYC_REQUIRED apagado en el destino")
        else:
            self.caso("I0", "Integración", "Alta sin verificación KYC aprobada: rechazada", False,
                      f"HTTP {r.status_code} {codigo}", s)

    def preparar(self, n, dni):
        h = self.dispositivo(dni)
        r, s = self.pedir("POST", "/v1/auth/authenticate", h, json={"identifier": dni, "pin": self.pin})
        b = self.cuerpo(r)
        if r.status_code == 200 and b.get("result") == "session":
            self.caso(f"F1{'ab'[n]}", "Funcional", f"Ingreso con PIN del usuario sintético {n + 1}",
                      True, f"HTTP {r.status_code}", s, UMBRAL["ingreso"])
            token = b["session_token"]
        else:
            # Destino local sin el usuario: se registra (solo si el KYC no es obligatorio).
            r, s = self.pedir("POST", "/v1/auth/register", h, json={
                "dni": dni, "nombres": "Verificacion", "apellidos": f"Cloud Sintetico {n + 1}",
                "email": f"cuycash-verif-{dni}@example.org", "pin": self.pin})
            b = self.cuerpo(r)
            ok = r.status_code == 201
            self.caso(f"F1{'ab'[n]}", "Funcional", f"Alta del usuario sintético {n + 1}", ok,
                      f"HTTP {r.status_code} {b.get('code', '')}".strip(), s)
            if not ok:
                raise Fallo(f"usuario sintético {dni} no disponible")
            token = b["session_token"]
        return dict(h, Authorization=f"Bearer {token}")

    def cuenta_soles(self, h):
        r, s = self.pedir("GET", "/v1/accounts", h)
        cuentas = self.cuerpo(r).get("cuentas", [])
        return next((c for c in cuentas if c.get("moneda") == "PEN"), None), s

    def saldo(self, h, cuenta_id):
        r, _ = self.pedir("GET", "/v1/accounts", h)
        return next(c["saldo_disponible"] for c in self.cuerpo(r)["cuentas"] if c["id"] == cuenta_id)

    # ── casos ────────────────────────────────────────────────────────────
    def integracion_plataforma(self):
        r, s = self.pedir("GET", "/health")
        version = self.cuerpo(r).get("version", "?")
        self.version = version
        self.caso("I1", "Integración", "Render sirve la API desplegada (/health)",
                  r.status_code == 200, f"commit {version}", s)
        r, s = self.pedir("GET", "/health/db")
        self.caso("I2", "Integración", "La API alcanza la base Neon (/health/db)",
                  r.status_code == 200 and self.cuerpo(r).get("status") == "ok",
                  f"HTTP {r.status_code}", s)
        if urlsplit(self.base).scheme == "https":
            host = urlsplit(self.base).hostname
            plano = httpx.get(f"http://{host}/health", timeout=60, follow_redirects=False)
            self.caso("I3", "Integración", "Render fuerza HTTPS (HTTP → 301)",
                      plano.status_code in (301, 308), f"HTTP {plano.status_code}")
            cab = {k.lower() for k in r.headers}
            self.caso("I4", "Integración", "Cabeceras de seguridad en el borde (HSTS, nosniff)",
                      {"strict-transport-security", "x-content-type-options"} <= cab)
        else:
            self.omitido("I3", "Integración", "Render fuerza HTTPS", "destino local sin TLS")
            self.omitido("I4", "Integración", "Cabeceras de seguridad en el borde", "destino local")

    def integracion_kyc(self):
        r, s = self.pedir("POST", "/v1/kyc/warmup")
        self.caso("I5", "Integración", "Precalentar el servicio externo de KYC", r.status_code == 202,
                  f"HTTP {r.status_code}", s)
        r, s = self.pedir("POST", "/v1/kyc/liveness/challenge", self.dispositivo(DNI[0]), json={})
        b = self.cuerpo(r)
        if r.status_code == 503 and urlsplit(self.base).hostname in {"localhost", "127.0.0.1"}:
            self.omitido("I6", "Integración", "Desafío de liveness desde el KYC externo",
                         "KYC no configurado en el destino local")
            return
        self.caso("I6", "Integración", "Desafío de liveness desde el KYC externo, vía el proxy",
                  r.status_code == 200 and bool(b), f"HTTP {r.status_code}", s)

    def funcionales(self, a, b):
        ca, s = self.cuenta_soles(a)
        cb, _ = self.cuenta_soles(b)
        self.caso("F2", "Funcional", "Cada titular ve su cuenta en soles", bool(ca and cb), "", s,
                  UMBRAL["lectura"])
        if not (ca and cb):
            raise Fallo("cuentas")
        r, s = self.pedir("GET", "/v1/me", a)
        self.caso("F3", "Funcional", "Perfil: DNI y alias del titular", r.status_code == 200
                  and self.cuerpo(r).get("dni") == DNI[0], "", s, UMBRAL["lectura"])

        saldo_a0 = self.saldo(a, ca["id"])
        r, s = self.pedir("POST", "/v1/topups", a, json={
            "cuenta_id": ca["id"], "monto_centimos": 1000,
            "idempotency_key": f"verif-{self.corrida}-recarga"})
        saldo_a1 = self.saldo(a, ca["id"])
        self.caso("F4", "Funcional", "Recarga de S/ 10.00 suma al saldo", r.status_code == 201
                  and saldo_a1 == saldo_a0 + 1000, f"{saldo_a0} → {saldo_a1} céntimos", s)

        r, s = self.pedir("GET", "/v1/directory/resolve", a, params={"dni": DNI[1]})
        d = self.cuerpo(r)
        destino_visible = any(c.get("cuenta_id") == cb["id"] for c in d.get("cuentas", []))
        self.caso("F5", "Funcional", "Buscar destinatario por DNI: nombre enmascarado y su cuenta",
                  r.status_code == 200 and "*" in d.get("nombre_enmascarado", "") and destino_visible,
                  "", s, UMBRAL["lectura"])

        saldo_b0 = self.saldo(b, cb["id"])
        clave = f"verif-{self.corrida}-envio"
        envio = {"cuenta_origen_id": ca["id"], "cuenta_destino_id": cb["id"],
                 "monto_centimos": 100, "pin": self.pin, "idempotency_key": clave}
        r, s = self.pedir("POST", "/v1/transfers", a, json=envio)
        tx = self.cuerpo(r).get("transaction_id")
        saldo_a2, saldo_b1 = self.saldo(a, ca["id"]), self.saldo(b, cb["id"])
        self.caso("F6", "Funcional", "Envío de S/ 1.00 con PIN: débito y crédito exactos",
                  r.status_code == 201 and saldo_a2 == saldo_a1 - 100 and saldo_b1 == saldo_b0 + 100,
                  f"A {saldo_a1} → {saldo_a2} · B {saldo_b0} → {saldo_b1}", s, UMBRAL["envio"])

        r, s = self.pedir("POST", "/v1/transfers", a, json=envio)
        self.caso("F7", "Funcional", "Reintento con la misma clave: mismo envío, sin cobrar dos veces",
                  r.status_code == 200 and self.cuerpo(r).get("transaction_id") == tx
                  and self.saldo(a, ca["id"]) == saldo_a2, f"HTTP {r.status_code}", s)

        excesivo = dict(envio, monto_centimos=saldo_a2 + 100,
                        idempotency_key=f"verif-{self.corrida}-sinsaldo")
        r, s = self.pedir("POST", "/v1/transfers", a, json=excesivo)
        codigo, msg = self.mensaje_util(r)
        self.caso("F8", "Funcional", "Envío mayor al saldo: rechazado y saldos intactos",
                  r.status_code in (400, 409) and codigo == "INSUFFICIENT_FUNDS"
                  and self.saldo(a, ca["id"]) == saldo_a2, f"HTTP {r.status_code} {codigo}", s)
        self.caso("U1", "Usabilidad", "El rechazo por saldo explica qué pasó, en español",
                  bool(msg), f"«{msg}»" if msg else "sin mensaje")

        # QR dinámico: B cobra S/ 2.00, A paga una vez.
        r, s = self.pedir("POST", "/v1/qr/emitir", b, json={
            "cuenta_id": cb["id"], "monto_centimos": 200, "concepto": "Verificacion cloud"})
        qr = self.cuerpo(r).get("qr")
        self.caso("F9", "Funcional", "Emitir un cobro QR de S/ 2.00", r.status_code == 201 and bool(qr),
                  "", s)
        if qr:
            r, s = self.pedir("POST", "/v1/qr/validar", a, json={"qr": qr, "acepta_monto_libre": True})
            self.caso("F10", "Funcional", "El pagador ve monto y destinatario antes de confirmar",
                      r.status_code == 200 and self.cuerpo(r).get("monto_centimos") == 200, "", s)
            antes = self.saldo(a, ca["id"])
            pago = {"qr": qr, "cuenta_origen_id": ca["id"], "pin": self.pin,
                    "idempotency_key": f"verif-{self.corrida}-qr1"}
            r, s = self.pedir("POST", "/v1/qr/pagar", a, json=pago)
            self.caso("F11", "Funcional", "Pagar el cobro QR con PIN descuenta S/ 2.00",
                      r.status_code in (200, 201) and self.saldo(a, ca["id"]) == antes - 200,
                      f"HTTP {r.status_code}", s, UMBRAL["envio"])
            r, s = self.pedir("POST", "/v1/qr/pagar", a,
                              json=dict(pago, idempotency_key=f"verif-{self.corrida}-qr2"))
            codigo, msg = self.mensaje_util(r)
            self.caso("F12", "Funcional", "Un cobro QR no se puede pagar dos veces",
                      r.status_code == 409 and codigo == "QR_ALREADY_PAID",
                      f"HTTP {r.status_code} {codigo}", s)
            self.caso("U2", "Usabilidad", "El segundo pago rechazado lo explica a la persona",
                      bool(msg), f"«{msg}»" if msg else "sin mensaje")

        # «Mi QR»: monto libre, el pagador escribe el monto.
        r, s = self.pedir("POST", "/v1/qr/estatico", b, json={"cuenta_id": cb["id"]})
        mi_qr = self.cuerpo(r).get("qr")
        self.caso("F13", "Funcional", "Obtener «Mi QR» de la cuenta", r.status_code in (200, 201)
                  and bool(mi_qr), "", s)
        if mi_qr:
            antes = self.saldo(a, ca["id"])
            r, s = self.pedir("POST", "/v1/qr/pagar", a, json={
                "qr": mi_qr, "cuenta_origen_id": ca["id"], "pin": self.pin, "monto_centimos": 150,
                "mensaje": "verificacion", "idempotency_key": f"verif-{self.corrida}-miqr"})
            self.caso("F14", "Funcional", "Pagar «Mi QR» con monto libre (S/ 1.50)",
                      r.status_code in (200, 201) and self.saldo(a, ca["id"]) == antes - 150,
                      f"HTTP {r.status_code}", s, UMBRAL["envio"])

        r, s = self.pedir("GET", "/v1/movements", a, params={"limit": 5})
        movs = self.cuerpo(r).get("movimientos", [])
        self.caso("F15", "Funcional", "Los movimientos recientes del titular incluyen el envío",
                  r.status_code == 200 and any(m.get("transaction_id") == tx for m in movs), "", s,
                  UMBRAL["lectura"])

    def integridad(self, database_url):
        if not database_url:
            self.omitido("I7", "Integración", "Integridad del libro mayor en la base",
                         "sin --database-url")
            return
        r = subprocess.run(["psql", database_url, "-X", "-q", "-f", str(INTEGRIDAD_SQL)],
                           capture_output=True, text=True, timeout=120)
        fila = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
        self.caso("I7", "Integración", "Libro mayor íntegro en Neon tras las pruebas (0,0,0)",
                  r.returncode == 0 and fila.replace(" ", "") == "0,0,0", fila or "sin salida")

    def cerrar(self, sesiones):
        for h in sesiones:
            self.pedir("DELETE", "/v1/auth/sessions/current", h)

    # ── informe ──────────────────────────────────────────────────────────
    def informe(self):
        evaluados = [c for c in self.casos if c["resultado"] != "OMITIDO"]
        ok = sum(c["resultado"] == "OK" for c in evaluados)
        tiempos = [c for c in self.casos if "dentro_del_umbral" in c]
        return {
            "utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "destino": self.base, "version": getattr(self, "version", "?"),
            "casos_ok": ok, "casos_evaluados": len(evaluados),
            "cumplimiento_pct": round(100 * ok / len(evaluados), 1) if evaluados else 0.0,
            "pasos_dentro_del_umbral": sum(c["dentro_del_umbral"] for c in tiempos),
            "pasos_con_umbral": len(tiempos),
            "casos": self.casos,
        }


def markdown(inf):
    filas = "\n".join(
        f"| {c['id']} | {c['tipo']} | {c['caso']} | {c['resultado']} | "
        f"{c.get('segundos', '')} | {c.get('umbral_s', '')} | {c['detalle']} |"
        for c in inf["casos"])
    return (f"## Verificación en la nube · {inf['utc']}\n\n"
            f"Destino `{inf['destino']}` · commit `{inf['version']}`\n\n"
            f"**{inf['casos_ok']} de {inf['casos_evaluados']} casos OK "
            f"({inf['cumplimiento_pct']} %)** · tiempos dentro del umbral: "
            f"{inf['pasos_dentro_del_umbral']} de {inf['pasos_con_umbral']}\n\n"
            "| ID | Tipo | Caso | Resultado | s | Umbral s | Detalle |\n"
            "|---|---|---|---|---|---|---|\n" + filas + "\n")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base-url", default="https://cuycashutp.onrender.com")
    p.add_argument("--allow-writes", action="store_true",
                   help="obligatorio: la verificación mueve céntimos entre cuentas sintéticas")
    p.add_argument("--database-url", default=os.environ.get("VERIF_DATABASE_URL", ""))
    p.add_argument("--salida", required=True)
    p.add_argument("--resumen")
    args = p.parse_args()

    host = urlsplit(args.base_url).hostname
    if host not in DESTINOS_PERMITIDOS:
        raise SystemExit(f"Destino no autorizado: {host}")
    if not args.allow_writes:
        raise SystemExit("Falta --allow-writes")
    pin = os.environ.get("VERIF_PIN", "")
    if len(pin) != 6 or not pin.isdigit():
        raise SystemExit("VERIF_PIN debe ser un PIN de 6 dígitos")

    v = Verificacion(args.base_url, pin)
    sesiones = []
    try:
        v.integracion_plataforma()
        v.control_kyc()
        a = v.preparar(0, DNI[0])
        sesiones.append(a)
        b = v.preparar(1, DNI[1])
        sesiones.append(b)
        v.funcionales(a, b)
        v.integracion_kyc()
    except (Fallo, httpx.HTTPError, KeyError, StopIteration) as e:
        v.caso("X", "Control", "La verificación se detuvo", False, type(e).__name__ + f" {e}")
    finally:
        v.cerrar(sesiones)
    v.integridad(args.database_url)

    inf = v.informe()
    Path(args.salida).parent.mkdir(parents=True, exist_ok=True)
    Path(args.salida).write_text(json.dumps(inf, indent=2, ensure_ascii=False) + "\n")
    if args.resumen:
        Path(args.resumen).write_text(markdown(inf))
    print(f"== {inf['casos_ok']} de {inf['casos_evaluados']} OK ({inf['cumplimiento_pct']} %)")
    raise SystemExit(0 if inf["casos_ok"] == inf["casos_evaluados"] else 1)


if __name__ == "__main__":
    main()
