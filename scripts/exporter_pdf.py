"""Exporte les livrables Markdown (docs/01..08 et README) en PDF lisibles.

Chaque document est converti en HTML mis en page (tableaux, code, diagrammes Mermaid),
puis imprimé en PDF par Chrome / Chromium en mode headless. Un PDF unique qui réunit
tous les documents, avec une page de garde et un sommaire, est aussi produit.

Usage : python -m scripts.exporter_pdf          -> docs/pdf/*.pdf
        CHROME=/chemin/vers/chrome python -m scripts.exporter_pdf
Prérequis : paquet « markdown » (requirements-dev.txt) et Chrome ou Chromium.
Les diagrammes Mermaid sont rendus par mermaid.js (CDN) : une connexion réseau est nécessaire.
"""

import html
import os
import re
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import markdown

RACINE = Path(__file__).resolve().parent.parent
DOCS = RACINE / "docs"
SORTIE = DOCS / "pdf"
MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.1/dist/mermaid.min.js"
CHROMES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "google-chrome", "chromium", "chromium-browser", "chrome",
]

CSS = """
@page { size: A4; margin: 16mm 14mm 16mm 14mm; }
body { font-family: -apple-system, "Segoe UI", Helvetica, Arial, sans-serif; font-size: 10pt;
       line-height: 1.45; color: #1f2328; }
h1 { font-size: 20pt; color: #0b3d6b; border-bottom: 3px solid #0b3d6b; padding-bottom: 4px;
     margin-top: 0; }
h2 { font-size: 14pt; color: #0b3d6b; border-bottom: 1px solid #c8d3df; padding-bottom: 2px;
     margin-top: 22px; break-after: avoid; }
h3 { font-size: 11.5pt; color: #24496e; margin-top: 16px; break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px; font-size: 8.6pt; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { background: #0b3d6b; color: #fff; text-align: left; padding: 5px 6px; }
td { border: 1px solid #d0d7de; padding: 4px 6px; vertical-align: top; }
tbody tr:nth-child(even) td { background: #f4f7fa; }
code { font-family: Menlo, Consolas, monospace; font-size: 8.4pt; background: #eef1f4;
       padding: 1px 3px; border-radius: 3px; }
pre { background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 4px; padding: 8px;
      white-space: pre-wrap; word-break: break-word; break-inside: avoid; }
pre code { background: none; padding: 0; }
pre.mermaid { background: #fff; border: none; text-align: center; }
blockquote { border-left: 4px solid #8fb3d9; margin: 8px 0; padding: 2px 12px; color: #444;
             background: #f4f8fc; }
a { color: #0b5cad; text-decoration: none; }
.document + .document { break-before: page; }
.garde { height: 250mm; display: flex; flex-direction: column; justify-content: center;
         text-align: center; break-after: page; }
.garde h1 { border: none; font-size: 30pt; }
.garde .sous-titre { font-size: 14pt; color: #24496e; }
.garde .infos { margin-top: 40px; font-size: 11pt; line-height: 1.9; }
.sommaire { break-after: page; }
.sommaire li { font-size: 12pt; margin: 6px 0; }
"""

GABARIT = """<!doctype html><html lang="fr"><head><meta charset="utf-8">
<title>{titre}</title><style>{css}</style></head><body>{corps}
<script src="{mermaid}"></script>
<script>
  if (window.mermaid) {{
    mermaid.initialize({{ startOnLoad: false, theme: "neutral", securityLevel: "strict" }});
    mermaid.run();
  }}
</script></body></html>"""


class _SansHtmlBrut(markdown.Extension):
    """Affiche le HTML brut comme du texte : les documents citent des charges utiles
    (<script>alert(1)</script>, <img onerror=…>) qui ne doivent jamais être interprétées."""

    def extendMarkdown(self, md: markdown.Markdown) -> None:  # noqa: N802 (API de markdown)
        md.preprocessors.deregister("html_block")
        md.inlinePatterns.deregister("html")


def _extraire_mermaid(texte: str) -> tuple[str, list[str]]:
    """Remplace chaque bloc ```mermaid par un repère ; renvoie le texte et les diagrammes."""
    diagrammes: list[str] = []

    def remplacer(m: re.Match) -> str:
        diagrammes.append(m.group(1))
        return f"\n\nDIAGRAMMEMERMAID{len(diagrammes) - 1}\n\n"
    return re.sub(r"```mermaid\n(.*?)```", remplacer, texte, flags=re.DOTALL), diagrammes


def _inserer_mermaid(corps: str, diagrammes: list[str]) -> str:
    for i, source in enumerate(diagrammes):
        corps = corps.replace(f"<p>DIAGRAMMEMERMAID{i}</p>",
                              f'<pre class="mermaid">{html.escape(source)}</pre>')
    return corps


def _liens_vers_pdf(texte: str) -> str:
    """Les liens vers un document Markdown pointent vers le PDF correspondant."""
    return re.sub(r"\((?:docs/)?(\d\d_[\w-]+)\.md\)", r"(\1.pdf)", texte)


def convertir(chemin: Path) -> tuple[str, str]:
    """Renvoie (titre, html) d'un fichier Markdown."""
    texte = chemin.read_text(encoding="utf-8")
    titre = next((ligne[2:].strip() for ligne in texte.splitlines() if ligne.startswith("# ")), chemin.stem)
    texte, diagrammes = _extraire_mermaid(_liens_vers_pdf(texte))
    corps = markdown.markdown(texte, extensions=["tables", "fenced_code", "sane_lists", _SansHtmlBrut()])
    return titre, _inserer_mermaid(corps, diagrammes)


def trouver_chrome() -> str:
    candidats = [os.environ.get("CHROME", "")] + CHROMES
    for candidat in filter(None, candidats):
        chemin = candidat if Path(candidat).is_file() else shutil.which(candidat)
        if chemin:
            return chemin
    raise SystemExit("Chrome ou Chromium introuvable : définir la variable CHROME.")


def imprimer(chrome: str, page_html: str, pdf: Path, dossier_tmp: Path) -> None:
    source = dossier_tmp / f"{pdf.stem}.html"
    source.write_text(page_html, encoding="utf-8")
    subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         "--virtual-time-budget=15000", f"--print-to-pdf={pdf}", source.as_uri()],
        check=True, capture_output=True, timeout=120,
    )
    print(f"  {pdf.relative_to(RACINE)}  ({pdf.stat().st_size // 1024} Ko)")


def page(titre: str, corps: str) -> str:
    return GABARIT.format(titre=html.escape(titre), css=CSS, corps=corps, mermaid=MERMAID)


def page_de_garde(titres: list[str]) -> str:
    sommaire = "".join(f"<li>{html.escape(t)}</li>" for t in titres)
    return f"""<section class="garde">
  <h1>BiblioTech</h1>
  <p class="sous-titre">Application de gestion de bibliothèque conforme à la norme ISO/IEC 25010</p>
  <p class="sous-titre">Qualité logicielle et automatisation des tests</p>
  <div class="infos">Enseignant : Dr BELDI Makrem<br>
  Versions : v1.0 vulnérable (avant) et v2.0 corrigée (après)<br>
  Document généré le {date.today():%d/%m/%Y}</div>
</section>
<section class="sommaire"><h1>Sommaire</h1><ol>{sommaire}</ol></section>"""


def main() -> None:
    chrome = trouver_chrome()
    SORTIE.mkdir(exist_ok=True)
    sources = sorted(DOCS.glob("[0-9][0-9]_*.md"))
    documents = [convertir(chemin) for chemin in sources]
    print("Export PDF :")
    with tempfile.TemporaryDirectory() as tmp:
        dossier_tmp = Path(tmp)
        for chemin, (titre, corps) in zip(sources, documents, strict=True):
            imprimer(chrome, page(titre, corps), SORTIE / f"{chemin.stem}.pdf", dossier_tmp)
        titre_readme, corps_readme = convertir(RACINE / "README.md")
        imprimer(chrome, page(titre_readme, corps_readme), SORTIE / "00_README.pdf", dossier_tmp)
        tout = page_de_garde([t for t, _ in documents]) + "".join(
            f'<section class="document">{corps}</section>' for _, corps in documents)
        imprimer(chrome, page("BiblioTech : dossier complet", tout),
                 SORTIE / "BiblioTech_dossier_complet.pdf", dossier_tmp)


if __name__ == "__main__":
    main()
