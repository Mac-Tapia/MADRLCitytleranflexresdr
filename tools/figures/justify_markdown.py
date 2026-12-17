"""Justify the prose of the notebooks and of the architecture documents (SPEC-018 D-18.34, owner 2026-12-17).

Markdown has no alignment of its own: every run of paragraphs and lists goes inside <div align="justify">, which Jupyter,
Colab and GitHub render. Headings, tables, code, formulas and raw HTML stay outside, so each cell still starts with its
heading.

    python tools/figures/justify_markdown.py            rewrite the files that differ
    python tools/figures/justify_markdown.py --check    exit 1 and name them (tests/fresh_training/test_diagram_style.py)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTEBOOKS = sorted((ROOT/'examples_madrl_v3').glob('*.ipynb'))
DOCUMENTS = [ROOT/'README.md', *sorted((ROOT/'docs/architecture').glob('*.md'))]
OPEN, CLOSE = '<div align="justify">', '</div>'
WRAPPED = re.compile(rf'^{re.escape(OPEN)}\n\n(.*?)\n\n{CLOSE}$', re.S | re.M)
OUTSIDE = re.compile(r'#{1,6} |\||<|\$\$|(?:-{3,}|\*{3,}|_{3,})$|\[[^\]]+\]: ')


def blocks(text: str):
    """[(is prose, text)]: the blocks between blank lines, with a heading line and a fenced code block on their own."""
    out, current, fence = [], [], None

    def close():
        if current:
            lines = [line for line in current]
            prose = not (OUTSIDE.match(lines[0]) or any(line.startswith('|') for line in lines))
            out.append((prose, '\n'.join(lines)))
            current.clear()
    for line in text.split('\n'):
        mark = re.match(r'(`{3,}|~{3,})', line)
        if fence:
            current.append(line)
            if mark and mark.group(1).startswith(fence):
                out.append((False, '\n'.join(current)))
                current.clear()
                fence = None
        elif mark:
            close()
            current.append(line)
            fence = mark.group(1)
        elif not line.strip():
            close()
        elif re.match(r'#{1,6} ', line):
            close()
            out.append((False, line))
        else:
            current.append(line)
    if fence:
        raise ValueError('a code block is not closed')
    close()
    return out


def justify(text: str) -> str:
    """``text`` with every run of prose inside one justified block; applying it twice changes nothing."""
    plain = WRAPPED.sub(lambda m: m.group(1), text)
    out, run = [], []

    def flush():
        if run:
            out.append(f'{OPEN}\n\n' + '\n\n'.join(run) + f'\n\n{CLOSE}')
            run.clear()
    for prose, block in blocks(plain):
        if prose:
            run.append(block)
        else:
            flush()
            out.append(block)
    flush()
    return '\n\n'.join(out) + ('\n' if text.endswith('\n') else '')


def rewritten(path: Path) -> bytes:
    raw = path.read_bytes()
    text = raw.decode('utf-8').replace('\r\n', '\n')
    if path.suffix == '.ipynb':
        notebook, changed = json.loads(text), False
        for cell in notebook['cells']:
            source = ''.join(cell['source'])
            new = justify(source) if cell['cell_type'] == 'markdown' else source
            if new != source:
                cell['source'], changed = new.splitlines(keepends=True), True
        if not changed:
            return raw
        indent = len(re.match(r'\{\n( *)', text).group(1))
        new = json.dumps(notebook, indent=indent, ensure_ascii=False) + ('\n' if text.endswith('\n') else '')
    else:
        new = justify(text)
    return (new.replace('\n', '\r\n') if b'\r\n' in raw else new).encode('utf-8')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    stale = {path: new for path in (*NOTEBOOKS, *DOCUMENTS) for new in [rewritten(path)] if new != path.read_bytes()}
    for path, new in stale.items():
        print(path.relative_to(ROOT).as_posix())
        if not args.check:
            path.write_bytes(new)
    return 1 if args.check and stale else 0


if __name__ == '__main__':
    sys.exit(main())
