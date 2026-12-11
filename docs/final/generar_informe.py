"""Arma el informe técnico de la entrega final (PDF) desde docs/final/*.md.

Uso (desde la raíz del repo; necesita `pip install markdown` y Google Chrome):

    python docs/final/generar_informe.py

Deja docs/final/informe-final.html y docs/final/informe-final.pdf. Los
capítulos son los mismos documentos del repo, sin reescribir: el informe y la
evidencia no pueden contradecirse.
"""

from __future__ import annotations

import base64
import datetime as dt
import pathlib
import re
import subprocess
import sys

import markdown

AQUI = pathlib.Path(__file__).resolve().parent
REPO = "https://github.com/Los-hijos-de-Rene/CuyCashUTP"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

CAPITULOS = [
    ("rendimiento.md", ["monitoreo/grafana-carga-y-estres-antes.png"]),
    ("mantenimiento.md", [
        "monitoreo/neon-monitoring-antes.png",
        "monitoreo/neon-rows-despues.png",
        "monitoreo/grafana-carga-despues.png",
    ]),
    ("monitoreo.md", [
        "monitoreo/render-red-antes.png",
        "monitoreo/render-logs.png",
        "monitoreo/neon-tamano-base.png",
    ]),
    ("alta-disponibilidad.md", [
        "ha/dr2-1-antes.png",
        "ha/dr2-2-dano-detectado.png",
        "ha/dr2-3-vista-previa-0740.png",
        "ha/dr2-4-integridad-restaurada.png",
    ]),
    ("observaciones-apf3.md", ["apf3/rubrica-apf3-puntajes-parciales.png"]),
    ("usabilidad.md", []),
    ("guion.md", []),
]

CSS = """
@page { size: A4; margin: 18mm 16mm; }
body { font-family: -apple-system, 'Helvetica Neue', Arial, sans-serif;
       font-size: 10.5pt; line-height: 1.45; color: #1d1d1d; }
h1 { font-size: 18pt; border-bottom: 2px solid #2f6b4f; padding-bottom: 4px;
     page-break-before: always; }
h1.portada { page-break-before: avoid; border: none; font-size: 26pt; margin-top: 30%; }
h2 { font-size: 13.5pt; color: #2f6b4f; margin-top: 18px; }
h3 { font-size: 11.5pt; }
table { border-collapse: collapse; width: 100%; margin: 8px 0; font-size: 9pt;
        page-break-inside: auto; }
th, td { border: 1px solid #c9c9c9; padding: 4px 6px; vertical-align: top; text-align: left; }
th { background: #eef3ef; }
tr { page-break-inside: avoid; }
code { font-family: Menlo, monospace; font-size: 8.5pt; background: #f3f3f3;
       padding: 0 2px; }
pre { background: #f3f3f3; padding: 8px; font-size: 8pt; white-space: pre-wrap; }
figure { margin: 10px 0; page-break-inside: avoid; text-align: center; }
figure img { max-width: 100%; max-height: 120mm; border: 1px solid #ddd; }
figcaption { font-size: 8.5pt; color: #555; }
.datos td { border: none; padding: 2px 8px 2px 0; font-size: 11pt; }
"""


def _figura(rel: str) -> str:
    ruta = AQUI / "evidencias" / rel
    b64 = base64.b64encode(ruta.read_bytes()).decode()
    return (f'<figure><img src="data:image/png;base64,{b64}">'
            f"<figcaption>evidencias/{rel}</figcaption></figure>")


def _md(texto: str) -> str:
    # Los enlaces relativos entre documentos apuntan al repo publicado.
    texto = re.sub(r"\]\((?!https?://|#)([^)]+)\)",
                   lambda m: f"]({REPO}/blob/main/docs/final/{m.group(1)})", texto)
    return markdown.markdown(texto, extensions=["tables", "fenced_code"])


def main() -> None:
    commit = (sys.argv[1] if len(sys.argv) > 1 else
              subprocess.run(["git", "rev-parse", "--short", "origin/main"],
                             capture_output=True, text=True).stdout.strip())
    hoy = dt.date.today().isoformat()
    partes = [f"""
<h1 class="portada">CuyCash · Banca Online Integral<br>Informe técnico del proyecto final</h1>
<p>Integrador II · UTP · 2026</p>
<table class="datos">
<tr><td>Equipo</td><td>Jair Pool Conislla Bocangel (SM) · Gian Piero Wiliam Gonzales Flores · Jeremy Piero Rojas Egusquiza · Andersson Junior Espinoza Medina · Jair Abdel Linares Carbajal · Jheampierre Johayro Ralli Peralta</td></tr>
<tr><td>Producción</td><td>https://cuycashutp.onrender.com (Render + Neon)</td></tr>
<tr><td>Repositorio</td><td>{REPO}</td></tr>
<tr><td>Commit de main</td><td><code>{commit}</code></td></tr>
<tr><td>Fecha</td><td>{hoy}</td></tr>
</table>
"""]
    partes.append(_md((AQUI / "README.md").read_text().split("## Orden de ejecución")[0]
                      .replace("# Proyecto final · evidencias por criterio",
                               "# Índice: criterios y evidencias")))
    for archivo, figuras in CAPITULOS:
        partes.append(_md((AQUI / archivo).read_text()))
        if figuras:
            partes.append("<h2>Capturas</h2>" + "".join(_figura(f) for f in figuras))

    html = (f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
            f"<title>CuyCash · Informe final</title><style>{CSS}</style></head>"
            f"<body>{''.join(partes)}</body></html>")
    salida_html = AQUI / "informe-final.html"
    salida_html.write_text(html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={AQUI / 'informe-final.pdf'}", salida_html.as_uri()],
                   check=True, capture_output=True)
    print(AQUI / "informe-final.pdf")


if __name__ == "__main__":
    main()
