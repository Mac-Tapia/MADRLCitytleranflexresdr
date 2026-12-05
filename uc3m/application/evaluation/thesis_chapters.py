"""Link the thesis chapters to the campaign results pulled from Drive (SPEC-018 D-18.18).

``tools/thesis/campaign_results.py chapters`` reads ``thesis_results.json`` and ``resultados_cap5.md`` written by
``interpret`` (which reads only the read-only Drive mirror) and replaces, in each chapter of ``docs/chapters/``,
only the text between its markers::

    <!-- campana:resultados:inicio -->
    ...generated...
    <!-- campana:resultados:fin -->

Nothing outside the markers changes; nothing is computed here. A chapter without its markers is reported, never
edited. Incomplete results are written only with ``allow_incomplete`` and labelled as not confirmatory.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Dict, List, Mapping, Optional

DECISION = 'D-18.18'
START = '<!-- campana:resultados:inicio -->'
END = '<!-- campana:resultados:fin -->'
RESULTS_JSON = 'thesis_results.json'
RESULTS_MD = 'resultados_cap5.md'
# chapter -> what it receives: the full chapter-5 text or the summary of decisions and selection
TARGETS = {'cap5.md': 'full', 'cap1.md': 'summary', 'cap6.md': 'summary', 'cap7.md': 'summary'}
ES_DECISION = {'alternative_supported': 'se respalda la alternativa', 'null_not_rejected': 'no se rechaza la nula',
               None: 'INCOMPLETO'}


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _demote(markdown: str) -> str:
    """Embed the chapter-5 text one heading level down so it nests under the chapter's own headings.

    Lines inside fenced code blocks (``` or ~~~) are left as they are: a '#' there is code, not a heading.
    """
    out, fence = [], None
    for line in markdown.split('\n'):
        marker = line.lstrip()[:3]
        if marker in ('```', '~~~'):
            fence = None if fence == marker else (fence or marker)
            out.append(line)
            continue
        out.append(line if fence else re.sub(r'^(#{1,5}) ', lambda m: '#' + m.group(1) + ' ', line))
    return '\n'.join(out)


def _header(results: Mapping, digest: str) -> List[str]:
    prov = results.get('provenance') or {}
    complete = results.get('status') == 'complete'
    lines = [f"> Bloque generado por `tools/thesis/campaign_results.py chapters` ({DECISION}); no editar a mano. "
             f"Campaña `{prov.get('campaign_id')}` (alias `{prov.get('storage_alias')}`), dataset "
             f"`{prov.get('dataset_hash')}`, `thesis_results.json` sha256 `{digest}`."]
    if not complete:
        lines.append('> **INCOMPLETO: no es un resultado confirmatorio.** Falta: '
                     + '; '.join(str(m) for m in (results.get('missing') or [])[:10]))
    return lines + ['']


def summary(results: Mapping) -> List[str]:
    hyp = results.get('hypotheses') or {}
    general = hyp.get('general') or {}
    selection = results.get('selection') or {}
    lines = ['| Hipótesis | Escenario | Eje | Decisión |', '|---|---|---|---|']
    for item in hyp.get('specific') or []:
        lines.append(f"| {item.get('null')} / {item.get('alternative')} | {item.get('scenario')} | "
                     f"{item.get('axis')} | {ES_DECISION.get(item.get('decision'), item.get('decision'))} |")
    lines.append(f"| {general.get('null')} / {general.get('alternative')} | E1–E3 | 3 ejes | "
                 f"{ES_DECISION.get(general.get('decision'), general.get('decision'))} |")
    lines.append('')
    if selection:
        lines.append(f"Algoritmo seleccionado en validación (`model_selection.json`): `{selection.get('winner', '—')}` "
                     f"(base `{selection.get('winner_basis', '—')}`; superioridad estadística "
                     f"`{selection.get('superiority_claim', '—')}`).")
    else:
        lines.append('Algoritmo seleccionado: pendiente (no hay `model_selection.json` verificado).')
    return lines + ['']


def replace_block(text: str, body: str) -> Optional[str]:
    """Return ``text`` with the marked block replaced by ``body``; None when the markers are absent or broken."""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        return None
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    return f'{head}{START}\n{body.rstrip()}\n{END}{tail}'


def link_chapters(results_dir: Path, chapters_dir: Path, *, allow_incomplete: bool = False) -> Dict[str, object]:
    results_dir, chapters_dir = Path(results_dir), Path(chapters_dir)
    path = results_dir/RESULTS_JSON
    if not path.is_file() or not (results_dir/RESULTS_MD).is_file():
        return {'status': 'incomplete', 'reason': f'run interpret first: no {RESULTS_JSON}/{RESULTS_MD} in '
                                                  f'{results_dir}', 'written': [], 'skipped': {}}
    results = json.loads(path.read_text(encoding='utf-8'))
    if results.get('status') != 'complete' and not allow_incomplete:
        return {'status': 'incomplete', 'reason': 'results are incomplete; chapters left unchanged',
                'missing': (results.get('missing') or [])[:20], 'written': [], 'skipped': {}}
    recorded = results.get('markdown_sha256')
    if recorded is None or recorded != _sha256(results_dir/RESULTS_MD):
        return {'status': 'incomplete', 'written': [], 'skipped': {},
                'reason': f'{RESULTS_MD} is not the text of this {RESULTS_JSON} (markdown_sha256 '
                          f'{"missing" if recorded is None else "differs"}); run interpret again'}
    header = _header(results, _sha256(path))
    full = _demote((results_dir/RESULTS_MD).read_bytes().decode('utf-8').replace('\r\n', '\n'))
    written, skipped = [], {}
    for name, kind in TARGETS.items():
        chapter = chapters_dir/name
        if not chapter.is_file():
            skipped[name] = 'missing chapter'
            continue
        raw = chapter.read_bytes().decode('utf-8')
        eol = '\r\n' if '\r\n' in raw else '\n'
        text = raw.replace('\r\n', '\n')
        body = '\n'.join(header + (full.splitlines() if kind == 'full' else summary(results)))
        if START in body or END in body:    # a marker inside the results would break the chapter on the next run
            raise ValueError(f'{name}: the generated block contains a chapter marker')
        new = replace_block(text, body)
        if new is None:
            skipped[name] = 'markers absent or broken'
            continue
        if new != text:
            staging = chapter.with_name(chapter.name + '.tmp')
            staging.write_bytes(new.replace('\n', eol).encode('utf-8'))
            os.replace(staging, chapter)
            written.append(name)
    status = 'complete' if results.get('status') == 'complete' and not skipped else 'incomplete'
    return {'status': status, 'written': written, 'skipped': skipped,
            'campaign_id': (results.get('provenance') or {}).get('campaign_id')}
