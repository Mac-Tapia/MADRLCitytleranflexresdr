"""tools/thesis/build_thesis_docx.py: marker resolution, pending results and the --check gate.

Runs the validation only (no pandoc). The chapters and the consistency matrix are copied to a temporary folder
and altered there to reproduce each failure that --check must report.
"""
from __future__ import annotations

import importlib.util
import json
import shutil
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('build_thesis_docx', REPO/'tools/thesis/build_thesis_docx.py')
bt = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bt)


@pytest.fixture
def chapters(tmp_path, monkeypatch):
    folder = tmp_path/'chapters'
    shutil.copytree(REPO/'docs/chapters', folder)
    monkeypatch.setattr(bt, 'CHAPTERS', folder)
    monkeypatch.setattr(bt, 'MATRIX', folder/'matriz_consistencia.yaml')
    return folder


def run(tmp_path, results=None):
    empty = tmp_path/'no_results'
    empty.mkdir(exist_ok=True)
    return bt.build(results or empty, results or empty, check=True, article=False)


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding='utf-8')
    assert old in text, old
    path.write_text(text.replace(old, new, 1), encoding='utf-8')


def edit_matrix(folder: Path, change) -> None:
    path = folder/'matriz_consistencia.yaml'
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    change(data)
    path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding='utf-8')


def problems(build) -> str:
    return '\n'.join(build.problems)


def test_repository_chapters_pass_the_check(chapters, tmp_path):
    build = run(tmp_path)
    assert build.problems == []


def test_absent_results_write_the_pending_note_with_the_expected_path(chapters, tmp_path):
    build = run(tmp_path)
    build.chapter, build.chapter_number = 'cap5.md', 5
    result = next(r for r in build.matrix['results'] if r['id'] == 'R1')
    text = bt.render_result(build, result)
    assert 'Pendiente: la campaña' in text and 'seed_table.json' in text


def test_descriptive_results_are_computed_from_the_seed_table(chapters, tmp_path):
    root = tmp_path/'results'
    table = root/'analysis/confirm_test_2025/seed_table.json'
    table.parent.mkdir(parents=True)
    rows = [{'algorithm': a, 'scenario': 'E1', 'seed': s, 'endpoint': 'flexibility', 'value': v}
            for a in ('HAPPO', 'MATD3', 'MAAC') for s, v in zip(range(1001, 1013), [0.01*i for i in range(12)])]
    table.write_text(json.dumps({'rows': rows}), encoding='utf-8')   # synthetic values, never cited
    build = bt.Build(root, root)
    build.chapter, build.chapter_number = 'cap5.md', 5
    text = bt.render_result(build, next(r for r in build.matrix['results'] if r['id'] == 'R1'))
    assert 'Tabla 5.1' in text and 'sha256' in text and 'seed_table.json' in text
    assert '0.0550' in text                                           # mean of 0.00..0.11


def test_objective_without_hypothesis_fails(chapters, tmp_path):
    edit_matrix(chapters, lambda m: m['specific'][0].update(h1='HE99'))
    assert 'HE99' in problems(run(tmp_path))


def test_hypothesis_without_kpi_axis_fails(chapters, tmp_path):
    edit_matrix(chapters, lambda m: m['specific'][1].update(axis='comfort'))
    assert 'sin KPI' in problems(run(tmp_path))


def test_result_section_without_conclusion_fails(chapters, tmp_path):
    edit_matrix(chapters, lambda m: m.update(conclusions=[c for c in m['conclusions'] if c['id'] != 'CF']))
    assert 'R7' in problems(run(tmp_path))


def test_conclusions_out_of_objective_order_fail(chapters, tmp_path):
    def swap(m):
        m['conclusions'][0], m['conclusions'][1] = m['conclusions'][1], m['conclusions'][0]
    edit_matrix(chapters, swap)
    assert 'orden' in problems(run(tmp_path))


def test_chapter_mentioning_an_id_outside_the_matrix_fails(chapters, tmp_path):
    edit(chapters/'cap3.md', '## 3.2 Variables', 'Véase OE.4.\n\n## 3.2 Variables')
    assert 'OE.4 no está en la matriz' in problems(run(tmp_path))


def test_unresolved_marker_fails(chapters, tmp_path):
    edit(chapters/'cap4.md', '<!-- tesis:kpis -->', '<!-- tesis:inexistente -->')
    assert 'marcador desconocido' in problems(run(tmp_path))


def test_hand_written_result_number_fails(chapters, tmp_path):
    edit(chapters/'cap5.md', '<!-- tesis:resultado id=R3 -->', 'HAPPO mejora un 12,5 %.\n\n<!-- tesis:resultado id=R3 -->')
    assert 'cifra escrita a mano' in problems(run(tmp_path))


def test_results_out_of_matrix_order_fail(chapters, tmp_path):
    text = (chapters/'cap5.md').read_text(encoding='utf-8')
    text = text.replace('id=R3 -->', 'id=TMP -->').replace('id=R4 -->', 'id=R3 -->').replace('id=TMP -->', 'id=R4 -->')
    (chapters/'cap5.md').write_text(text, encoding='utf-8')
    assert 'distinto de la matriz' in problems(run(tmp_path))


def test_figure_in_the_wrong_chapter_fails(chapters, tmp_path):
    edit(chapters/'cap4.md', '## 4.8', '<!-- tesis:figura id=control -->\n\n## 4.8')
    assert 'figura control mapeada a cap2.md aparece en cap4.md' in problems(run(tmp_path))


def test_missing_static_figure_fails(chapters, tmp_path):
    edit_matrix(chapters, lambda m: m['figures'][0].update(static='docs/architecture/no_existe.png'))
    assert 'no_existe.png' in problems(run(tmp_path))


@pytest.mark.parametrize('text, label', [
    ('El sitio tenía 17 edificios.', 'retirado'),
    ('Se compararon cuatro algoritmos.', 'cuatro algoritmos'),
    ('El edificio B05 tiene tanque.', 'Building_i'),
    ('La campaña factura_v23 se retiró.', 'campaña retirada'),
    ('Según la decisión D-V6-62.', 'identificador interno'),
    ('Nosotros implementamos el entorno.', 'primera persona'),
])
def test_retired_or_internal_content_fails(chapters, tmp_path, text, label):
    edit(chapters/'cap4.md', '## 4.2 Recursos controlables', text + '\n\n## 4.2 Recursos controlables')
    assert label in problems(run(tmp_path))


def test_the_retired_algorithm_named_in_the_text_fails(chapters, tmp_path, monkeypatch):
    # SPEC-015 D-M3-26: the guard compares word digests; a stand-in word with its digest proves it without the name.
    import hashlib
    from uc3m.domain import retired_algorithms as ra
    monkeypatch.setattr(ra, 'RETIRED_ALGORITHM_SHA256', frozenset({hashlib.sha256(b'zorblax').hexdigest()}))
    edit(chapters/'cap4.md', '## 4.2 Recursos controlables', 'Zorblax no aprendió.\n\n## 4.2 Recursos controlables')
    assert 'algoritmo retirado' in problems(run(tmp_path))


def test_citation_without_reference_fails(chapters, tmp_path):
    edit(chapters/'cap2.md', '## 2.2 Bases teóricas', 'Según Inventado et al. (2021).\n\n## 2.2 Bases teóricas')
    assert 'cita sin referencia' in problems(run(tmp_path))


def test_hypothesis_text_must_equal_the_decision_rule(chapters, tmp_path, monkeypatch):
    rule = yaml.safe_load((REPO/'configs/thesis/hypotheses.yaml').read_text(encoding='utf-8'))
    rule['hypotheses']['HE21'] += ' (cambiada)'
    path = tmp_path/'hypotheses.yaml'
    path.write_text(yaml.safe_dump(rule, allow_unicode=True), encoding='utf-8')
    edit_matrix(chapters, lambda m: m['sources'].update(hypotheses_rule=str(path)))
    assert 'HE21 difiere' in problems(run(tmp_path))


def test_the_thesis_and_the_article_in_docs_are_built_from_the_current_repository():
    # SPEC-016 D-V6-124 (owner, 2026-12-06: «esto se debe actualizar de forma automática»): the Word files match the
    # chapters, configuration, dataset and results; tools/thesis/build_thesis_docx.py --refresh rebuilds them
    b = bt.build(None, None, check=True, article=True)
    assert b.problems == []
    assert bt.stale_documents(b) == [], 'run tools/thesis/build_thesis_docx.py --refresh'


def test_a_changed_chapter_makes_the_word_files_stale(chapters, tmp_path, monkeypatch):
    stamp = tmp_path/'stamp.json'
    monkeypatch.setattr(bt, 'STAMP', stamp)
    b = run(tmp_path)
    stamp.write_text(json.dumps({'markdown_sha256': bt.markdown_digest(b),
                                 'docx_sha256': {bt.rel(p): bt.sha(p) for p in (bt.OUT_THESIS, bt.OUT_ARTICLE)}}),
                     encoding='utf-8')
    assert bt.stale_documents(run(tmp_path)) == []
    edit(chapters/'cap3.md', '## 3.4 Datos: conjunto de datos de Iquitos', '## 3.4 Datos: conjunto de datos de Iquitos\n\nFrase nueva.')
    stale = bt.stale_documents(run(tmp_path))
    assert 'tesis: el contenido cambió desde la última construcción' in stale
    assert 'articulo: el contenido cambió desde la última construcción' in stale    # cap3 is in the article


def test_every_dataset_construction_datum_is_tabulated_with_its_origin_and_source(tmp_path):
    # cap3 §3.4 shows every provenance quantity of the dataset (owner, 2026-12-06: «en la tesis deberían aparecer
    # todos los datos de construcción del dataset; debe estar justificado»)
    root = tmp_path/'dataset'
    root.mkdir()
    rows = [{'name': 'pv_capex', 'scope': 'district', 'value': 0.7025, 'unit': 'USD/Wp', 'origin': 'cited',
             'source': 'MINEM Milagros budget (SPEC-016 D-V6-122; owner, 2026-12-06)'},
            {'name': 'bess_kwh', 'scope': 'Building_0', 'value': 0, 'origin': 'derived', 'source': 'LP'},
            {'name': 'bess_kwh', 'scope': 'Building_1', 'value': 120.0, 'origin': 'derived', 'source': 'LP'},
            {'name': 'split', 'scope': 'district', 'value': {'measured': 504, 'modeled': 0}, 'origin': 'measured',
             'source': 'bills'},
            {'name': 'rate', 'scope': 'district', 'value': 0.08, 'origin': 'assumption', 'reason': 'no source'}]
    (root/'provenance.json').write_text(json.dumps({'quantities': rows}), encoding='utf-8')
    b = bt.Build(None, None)
    b.dataset_root, b.chapter = root, 'cap3.md'
    table = b.m_parametros_dataset()
    assert '| `pv_capex` | sitio | 0.7025 | USD/Wp | citado | MINEM Milagros budget |' in table
    assert '| `bess_kwh` | 2 ámbitos | 0 – 120 |  | derivado | LP |' in table
    assert 'measured: 504; modeled: 0' in table and '| supuesto | no source |' in table
    assert not bt.DECISION_ID.search(table) and 'owner' not in table
    assert '5 registros en 4 parámetros' in table
    (root/'provenance.json').unlink()
    assert 'Pendiente' in b.m_parametros_dataset()
