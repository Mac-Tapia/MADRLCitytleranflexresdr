"""Render docs/architecture/{flujo,coordinacion}.md to PDF (pandoc + Mermaid + MathJax + headless Chrome).

Usage: python tools/figures/render_architecture_pdfs.py [name ...]   (default: flujo coordinacion)
Needs pandoc and Google Chrome; Mermaid and MathJax load from the jsDelivr CDN, so it needs network.
Written 2026-12-03 to resynchronize flujo.pdf and coordinacion.pdf with their Markdown sources.
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCH = ROOT/'docs'/'architecture'
CHROME = r'C:\Program Files\Google\Chrome\Application\chrome.exe'


def render_html(md: Path, out_html: Path) -> None:
    body = subprocess.run(['pandoc', str(md), '-f', 'gfm+tex_math_dollars', '-t', 'html5', '--mathjax'],
                          capture_output=True, text=True, encoding='utf-8', check=True).stdout
    def mer(m):
        return '<div class="mermaid">' + m.group(1) + '</div>'
    body = re.sub(r'<pre class="mermaid"><code>(.*?)</code></pre>', mer, body, flags=re.S)
    doc = f'''<!DOCTYPE html><html lang="es"><head><meta charset="utf-8"><title>{md.stem}</title>
    <style>body{{font-family:'Segoe UI',Arial,sans-serif;font-size:10.5pt;max-width:1100px;margin:24px auto;color:#0f172a}}
    table{{border-collapse:collapse;margin:8px 0;font-size:9pt}}td,th{{border:1px solid #cbd5e1;padding:3px 6px;vertical-align:top}}
    pre{{background:#f1f5f9;padding:8px;white-space:pre-wrap;font-size:8.5pt}}code{{font-size:9pt}}blockquote{{border-left:4px solid #0f766e;margin:8px 0;padding:4px 10px;background:#f0fdfa}}
    .mermaid{{text-align:center;margin:10px 0}}.mermaid svg{{max-width:100%;height:auto}}[align=justify]{{text-align:justify}}h1,h2,h3{{color:#1e3a5f}}</style>
    <script>window.MathJax={{options:{{ignoreHtmlClass:"mermaid"}}}};</script>
    <script src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-chtml.js"></script>
    <script type="module">import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.esm.min.mjs";mermaid.initialize({{startOnLoad:true,securityLevel:"loose"}});</script>
    </head><body>{body}</body></html>'''
    out_html.write_text(doc, encoding='utf-8')


def main(names):
    for name in names or ['flujo', 'coordinacion']:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp)/f'{name}.html'
            render_html(ARCH/f'{name}.md', page)
            subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--no-pdf-header-footer',
                            '--virtual-time-budget=25000', '--run-all-compositor-stages-before-draw',
                            f'--print-to-pdf={ARCH/(name + ".pdf")}', page.as_uri()], check=True)


if __name__ == '__main__':
    main(sys.argv[1:])
