"""
Informe del simulacro de HA a partir de lo que vio el CLIENTE (k6).

Lee resultados/k6.csv (una fila por métrica y petición), eventos.csv (cuándo se
indujo cada fallo), integridad.csv y estado-bd.txt, y escribe en Markdown:

- disponibilidad = peticiones exitosas / totales, en toda la prueba y por
  ventana (antes del fallo, durante, después);
- tiempo de conmutación de cada incidente = del primer error al último error
  después de inducir el fallo (0 si el cliente nunca vio un error);
- latencia p95 por ventana;
- RPO: envíos que el cliente vio confirmados (201) frente a los que quedaron
  en la base que sobrevivió. Si faltara alguno, se perdió dinero confirmado.

Uso: python3 analizar.py infra/ha/resultados
"""

import csv
import statistics
import sys
from pathlib import Path


def _p95(valores):
    if not valores:
        return None
    if len(valores) < 20:
        return max(valores)
    return statistics.quantiles(valores, n=20)[18]


def cargar(carpeta: Path):
    """Una entrada por petición (fila `http_reqs`) y otra por su duración."""
    peticiones, duraciones = [], []
    with open(carpeta / "k6.csv", newline="") as f:
        for fila in csv.DictReader(f):
            nombre = fila["metric_name"]
            if nombre not in ("http_reqs", "http_req_duration"):
                continue
            # K6_CSV_TIME_FORMAT=unix_milli: milisegundos.
            item = {"t": int(fila["timestamp"]) / 1000, "status": int(fila["status"] or 0), "op": _op(fila)}
            if nombre == "http_reqs":
                peticiones.append(item)
            else:
                item["ms"] = float(fila["metric_value"])
                duraciones.append(item)
    eventos = {}
    with open(carpeta / "eventos.csv", newline="") as f:
        for fila in csv.DictReader(f):
            eventos[fila["evento"]] = int(fila["momento_ms"]) / 1000
    peticiones.sort(key=lambda p: p["t"])
    return peticiones, duraciones, eventos


def _op(fila):
    for par in (fila.get("extra_tags") or "").split("&"):
        if par.startswith("op="):
            return par[3:]
    return ""


def es_error(p):
    # Un 429 es el tope antienumeración, no una caída: se reporta aparte.
    return p["status"] == 0 or p["status"] >= 500


def ventana(peticiones, desde, hasta):
    return [p for p in peticiones if desde <= p["t"] < hasta and p["op"] != "preparacion"]


def resumen_ventana(nombre, ps, ds):
    if not ps:
        return f"| {nombre} | 0 | — | — | — |"
    errores = sum(es_error(p) for p in ps)
    disp = 100 * (len(ps) - errores) / len(ps)
    p95 = _p95([d["ms"] for d in ds])
    return f"| {nombre} | {len(ps)} | {errores} | {disp:.2f} % | {p95:.0f} ms |"


def conmutacion(peticiones, inicio, fin):
    errores = [p["t"] for p in ventana(peticiones, inicio, fin) if es_error(p)]
    if not errores:
        return 0.0, 0
    return errores[-1] - errores[0], len(errores)


def main(carpeta: Path):
    peticiones, duraciones, ev = cargar(carpeta)
    medidas = [p for p in peticiones if p["op"] != "preparacion"]
    t0, tf = medidas[0]["t"], medidas[-1]["t"] + 0.001
    ha1, ha2 = ev["HA-1_mata_api2"], ev["HA-2_mata_pg_primario"]

    total_err = sum(es_error(p) for p in medidas)
    limitadas = sum(p["status"] == 429 for p in medidas)
    c1, n1 = conmutacion(peticiones, ha1, ha2)
    c2, n2 = conmutacion(peticiones, ha2, tf)

    confirmados = sum(1 for p in peticiones if p["op"] == "envio" and p["status"] == 201)
    estado = (carpeta / "estado-bd.txt").read_text().strip().split("|")
    en_recuperacion, en_bd = estado[0], int(estado[1])
    integridad = (carpeta / "integridad.csv").read_text().strip()

    lineas = [
        "# Simulacro de alta disponibilidad — resultados",
        "",
        f"Peticiones medidas: **{len(medidas)}** en {tf - t0:.0f} s · errores (5xx o sin respuesta): "
        f"**{total_err}** · disponibilidad global: **{100 * (len(medidas) - total_err) / len(medidas):.2f} %**"
        + (f" · 429 por tope antienumeración: {limitadas}" if limitadas else ""),
        "",
        "| Ventana | Peticiones | Errores | Disponibilidad | p95 |",
        "|---|---:|---:|---:|---:|",
        resumen_ventana("Antes de los fallos", ventana(peticiones, t0, ha1), ventana(duraciones, t0, ha1)),
        resumen_ventana("HA-1: 1 de 3 réplicas de la API caída", ventana(peticiones, ha1, ha2), ventana(duraciones, ha1, ha2)),
        resumen_ventana("HA-2: primario de Postgres caído y conmutación", ventana(peticiones, ha2, ha2 + 15), ventana(duraciones, ha2, ha2 + 15)),
        resumen_ventana("Después de la conmutación", ventana(peticiones, ha2 + 15, tf), ventana(duraciones, ha2 + 15, tf)),
        "",
        "| Incidente | Errores vistos por el cliente | Tiempo de conmutación (1.er a último error) |",
        "|---|---:|---:|",
        f"| HA-1 · se mata api2 | {n1} | {c1:.2f} s |",
        f"| HA-2 · se mata pg-primario | {n2} | {c2:.2f} s |",
        "",
        "**RPO (pérdida de datos confirmados):** "
        f"envíos confirmados al cliente (201) = {confirmados}; en la base que sobrevivió = {en_bd}; "
        f"perdidos = **{max(0, confirmados - en_bd)}**. "
        f"Nodo final en recuperación: {'sí (¡no se promovió!)' if en_recuperacion == 't' else 'no: es el nuevo primario'}.",
        "",
        f"**Integridad del libro mayor** (descuadres · saldos distintos · diferencia global): `{integridad}`",
    ]
    print("\n".join(lineas))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "resultados"))
