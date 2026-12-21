"""One style for every Mermaid diagram of the project (SPEC-018 D-18.34, owner 2026-12-17: same format, size, letters and style).

The nine architecture diagrams live in the tutorial (examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb, cells
0.1-0.9); docs/architecture/defensa.md holds the same nine, copied from it. The diagrams of flujo.md and
remediacion_integrada.md are their own. Each one starts with INIT, flows top-down, breaks its lines with <br/> and
colours its boxes only with the roles of PALETTE. Letters are 14px and every box and frame fits its text (D-18.38).

    python tools/figures/diagram_style.py            rewrite the diagrams that differ
    python tools/figures/diagram_style.py --check    exit 1 and name them (tests/fresh_training/test_diagram_style.py)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[2]
TUTORIAL = ROOT/'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb'
DEFENSE = ROOT/'docs/architecture/defensa.md'
OWN = (ROOT/'docs/architecture/flujo.md', ROOT/'docs/plans/remediacion_integrada.md')

# no hyphen in a value: Mermaid drops the directive values that carry one (sans-serif)
# SPEC-018 D-18.38 (owner 2026-12-21): letters 2 points smaller (16px -> 14px) and boxes that fit their text
# (padding 8); the notebook frame of render_mermaid has no fixed height, so it grows and shrinks with the diagram.
INIT = ("%%{init: {'theme': 'base', 'themeVariables': {'fontFamily': 'Arial, Helvetica', 'fontSize': '14px', "
        "'primaryColor': '#ffffff', 'primaryBorderColor': '#94a3b8', 'primaryTextColor': '#0f172a', 'lineColor': '#475569', 'edgeLabelBackground': '#ffffff'}, "
        "'flowchart': {'useMaxWidth': false, 'htmlLabels': true, 'curve': 'basis', 'nodeSpacing': 40, "
        "'rankSpacing': 50, 'padding': 8}}}%%")
# role -> (fill, stroke); the same role has the same colour in every diagram
PALETTE: Dict[str, Tuple[str, str]] = {
    'entrada': ('#fef3c7', '#b45309'), 'datos': ('#dbeafe', '#2563eb'), 'simulador': ('#ccfbf1', '#0f766e'),
    'agente': ('#ede9fe', '#7c3aed'), 'proceso': ('#e0e7ff', '#4f46e5'), 'evaluacion': ('#dcfce7', '#15803d'),
    'resultado': ('#ffedd5', '#c2410c'), 'neutro': ('#f1f5f9', '#475569')}
CELL = re.compile(r'render_mermaid\("(?P<title>[^"]+)", r"""\n(?P<code>.*?)\n"""(?:, height=\d+)?\)', re.S)
FENCE = re.compile(r'```mermaid\n(.*?)```', re.S)


def normalise(code: str) -> str:
    """``code`` with the common header, direction, line break and role colours; a class out of PALETTE is an error."""
    lines = [line.rstrip() for line in code.strip('\n').split('\n')]
    lines = [line for line in lines if not line.strip().startswith(('%%{init', 'classDef '))]
    lines[0] = re.sub(r'^flowchart \w+', 'flowchart TD', lines[0])
    text = '\n'.join(lines).rstrip().replace('\\n', '<br/>')
    used = [m.group(2) for m in re.finditer(r'^\s*class ([\w,]+) (\w+);?$', text, re.M)]
    unknown = sorted(set(used) - set(PALETTE))
    if unknown or not used:
        raise ValueError(f'classes out of the palette {sorted(PALETTE)}: {unknown or "none assigned"}')
    body, classes = re.split(r'(?=^\s*class [\w,]+ \w+;?$)', text, maxsplit=1, flags=re.M)
    defs = '\n'.join(f'    classDef {role} fill:{PALETTE[role][0]},stroke:{PALETTE[role][1]},color:#0f172a,stroke-width:2px'
                     for role in PALETTE if role in used)
    return f'{INIT}\n{body.rstrip()}\n\n{defs}\n' + classes.strip('\n').rstrip()


def tutorial_text(text: str) -> Tuple[str, List[Tuple[str, str]]]:
    """The notebook with its diagrams normalised, and [(title, diagram)] in order."""
    notebook, found = json.loads(text), []
    for cell in notebook['cells']:
        source = ''.join(cell['source'])
        match = CELL.search(source) if cell['cell_type'] == 'code' else None
        if not match:
            continue
        code = normalise(match.group('code'))
        found.append((match.group('title'), code))
        new = source[:match.start()] + f'render_mermaid("{match.group("title")}", r"""\n{code}\n""")' + source[match.end():]
        if new != source:
            cell['source'] = new.splitlines(keepends=True)
    return json.dumps(notebook, indent=1, ensure_ascii=False) + '\n', found


def defense_text(text: str, diagrams: List[Tuple[str, str]]) -> str:
    """defensa.md with the title and the diagram of every '## Diagrama N' section taken from the tutorial."""
    for number, (title, code) in enumerate(diagrams, 1):
        section = re.compile(rf'(^## ){re.escape(f"Diagrama {number} ")}[^\n]*\n(.*?)```mermaid\n.*?```', re.S | re.M)
        text, count = section.subn(lambda m: f'## {title}\n{m.group(2)}```mermaid\n{code}\n```', text, count=1)
        if count != 1:
            raise ValueError(f'defensa.md has no section for diagram {number}')
    return text


def expected() -> Dict[Path, Tuple[str, str]]:
    """{path: (current text, text with the common style)}."""
    def read(path):
        return path.read_bytes().decode('utf-8').replace('\r\n', '\n')
    current = read(TUTORIAL)
    styled, diagrams = tutorial_text(current)
    # the notebook file keeps its own indentation: compare and write it only when a diagram changed
    changed = json.loads(styled) != json.loads(current)
    indent = len(re.match(r'\{\n( *)', current).group(1))
    out = {TUTORIAL: (current, json.dumps(json.loads(styled), indent=indent, ensure_ascii=False) + '\n' if changed else current)}
    text = read(DEFENSE)
    out[DEFENSE] = (text, defense_text(text, diagrams))
    for path in OWN:
        text = read(path)
        out[path] = (text, FENCE.sub(lambda m: f'```mermaid\n{normalise(m.group(1))}\n```', text))
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    stale = {path: new for path, (old, new) in expected().items() if new != old}
    for path, new in stale.items():
        print(path.relative_to(ROOT).as_posix())
        if not args.check:
            crlf = b'\r\n' in path.read_bytes()
            path.write_bytes((new.replace('\n', '\r\n') if crlf else new).encode('utf-8'))
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    sys.exit(main())
