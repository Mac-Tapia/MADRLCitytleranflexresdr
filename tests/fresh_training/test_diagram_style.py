"""SPEC-018 D-18.34 (owner 2026-12-17): every diagram has the same format, size, letters and style, and the Markdown is justified."""
import importlib.util
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


def _tool(name):
    spec = importlib.util.spec_from_file_location(name, REPO/f'tools/figures/{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


STYLE, JUSTIFY = _tool('diagram_style'), _tool('justify_markdown')


def test_every_diagram_carries_the_common_style_and_the_defence_copies_the_tutorial():
    assert [path.name for path, (old, new) in STYLE.expected().items() if new != old] == []
    tutorial = STYLE.TUTORIAL.read_bytes().decode('utf-8')
    _, diagrams = STYLE.tutorial_text(tutorial)
    assert len(diagrams) == 9
    defence = STYLE.FENCE.findall(STYLE.DEFENSE.read_bytes().decode('utf-8').replace('\r\n', '\n'))
    assert [code.rstrip('\n') for code in defence] == [code for _, code in diagrams]
    assert 'height=' not in ''.join(re.findall(r'render_mermaid\([^\n]*', tutorial))


def test_the_style_has_one_direction_one_line_break_and_no_free_colours():
    code = 'flowchart LR\n    A["uno\\ndos"] --> B\n    classDef x fill:#000\n    class A,B datos'
    styled = STYLE.normalise(code)
    assert styled.startswith(STYLE.INIT + '\nflowchart TD\n') and 'uno<br/>dos' in styled and '#000' not in styled
    assert STYLE.normalise(styled) == styled
    with pytest.raises(ValueError):
        STYLE.normalise('flowchart TD\n    A\n    class A rojo')
    # Mermaid drops a directive value with a hyphen, and the diagram would fall back to another letter
    assert all('-' not in value for value in re.findall(r"'(?:fontFamily|fontSize)': '([^']+)'", STYLE.INIT))


def test_the_markdown_of_the_notebooks_and_of_the_architecture_is_justified():
    assert [path.name for path in (*JUSTIFY.NOTEBOOKS, *JUSTIFY.DOCUMENTS)
            if JUSTIFY.rewritten(path) != path.read_bytes()] == []


def test_justifying_keeps_headings_tables_and_code_outside_and_is_stable():
    text = '## Título\nUn párrafo.\n\n- uno\n- dos\n\n| a |\n|---|\n\n```bash\nls\n\nls\n```\n\nFin.\n'
    out = JUSTIFY.justify(text)
    assert out.startswith('## Título\n\n<div align="justify">\n\nUn párrafo.\n\n- uno\n- dos\n\n</div>\n\n| a |\n|---|\n\n```bash')
    assert out.endswith('```\n\n<div align="justify">\n\nFin.\n\n</div>\n') and JUSTIFY.justify(out) == out


def test_letters_are_two_points_smaller_and_every_box_and_frame_fits_its_text():
    """SPEC-018 D-18.38 (owner 2026-12-21): 14px letters, tight boxes and a notebook frame without a fixed height."""
    assert "'fontSize': '14px'" in STYLE.INIT and "'padding': 8" in STYLE.INIT
    tutorial = STYLE.TUTORIAL.read_bytes().decode('utf-8')
    assert 'DIAGRAM_HEIGHT' not in tutorial and 'height:auto' in tutorial
    for path in (STYLE.DEFENSE, *STYLE.OWN):
        assert "'fontSize': '16px'" not in path.read_bytes().decode('utf-8'), path.name
