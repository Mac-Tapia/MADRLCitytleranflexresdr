"""SPEC-016 D-V6-115 (owner 2026-12-06): the project simulates only CityLearn v3, through one constructor.

A bare ``CityLearnEnv(...)`` is the CityLearn v2 simulator: it skips the v3 adjustments (datasheet battery curves,
D-V6-114; scenario limits, D-V6-100), so a dataset gate, a baseline or a tutorial built on it checks a different
environment from the one HAPPO, MATD3 and MAAC train on. iquitos_v6_trial27 was first built with its BESS gate and
balance simulated on a bare CityLearnEnv (stopped on 2026-12-06). This harness keeps it from coming back: no code or
notebook of the project may call CityLearnEnv; it goes through citylearn.dec_pomdp.make_citylearn_v3_simulator (or
make_citylearn_dec_pomdp / make_citylearn_v3_env, which are built on it). Only the CityLearn fork itself may.
"""
import ast
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CODE_ROOTS = ('uc3m', 'tools', 'scripts', 'backend')
NOTEBOOK_ROOTS = ('examples_madrl_v3', 'notebooks')
SKIP_PARTS = {'__pycache__', '.venv39-citylearn-v3', 'node_modules'}


def _calls_citylearn_env(source: str) -> list:
    tree = ast.parse(source)
    lines = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
            if name == 'CityLearnEnv':
                lines.append(node.lineno)
    return lines


def _code_files():
    for root in CODE_ROOTS:
        base = REPO/root
        if base.exists():
            yield from (p for p in base.rglob('*.py') if not SKIP_PARTS & set(p.parts))


def _notebook_cells():
    for root in NOTEBOOK_ROOTS:
        base = REPO/root
        if not base.exists():
            continue
        for path in base.rglob('*.ipynb'):
            if SKIP_PARTS & set(path.parts) or '.ipynb_checkpoints' in path.parts:
                continue
            cells = json.loads(path.read_text(encoding='utf-8')).get('cells', [])
            for index, cell in enumerate(cells):
                if cell.get('cell_type') == 'code':
                    source = ''.join(cell.get('source', []))
                    # IPython magics and shell lines are not Python
                    yield path, index, '\n'.join('' if line.lstrip().startswith(('%', '!')) else line
                                                 for line in source.splitlines())


def test_no_project_code_builds_a_bare_citylearn_v2_simulator():
    offenders = [f'{p.relative_to(REPO).as_posix()}:{line}' for p in _code_files()
                 for line in _calls_citylearn_env(p.read_text(encoding='utf-8'))]
    assert not offenders, f'use citylearn.dec_pomdp.make_citylearn_v3_simulator (D-V6-115): {offenders}'


def test_no_notebook_builds_a_bare_citylearn_v2_simulator():
    offenders = [f'{p.relative_to(REPO).as_posix()} cell {i}' for p, i, source in _notebook_cells()
                 if _calls_citylearn_env(source)]
    assert not offenders, f'use citylearn.dec_pomdp.make_citylearn_v3_simulator (D-V6-115): {offenders}'


def test_the_harness_detects_a_bare_simulator():
    assert _calls_citylearn_env('from citylearn.citylearn import CityLearnEnv\nenv = CityLearnEnv("s.json")\n') == [2]
    assert _calls_citylearn_env('import citylearn.citylearn as c\nenv = c.CityLearnEnv("s.json")\n') == [2]
    assert _calls_citylearn_env('env = make_citylearn_v3_simulator("s.json")\n') == []


def test_every_dataset_check_and_baseline_uses_the_single_v3_simulator():
    for rel in ('tools/dataset/build_fresh_campaign_dataset.py', 'uc3m/adapters/citylearn/fresh_observations.py',
                'uc3m/adapters/citylearn/rbc_baseline.py'):
        assert 'make_citylearn_v3_simulator(' in (REPO/rel).read_text(encoding='utf-8'), rel
    source = (REPO/'CityLearn/citylearn/dec_pomdp.py').read_text(encoding='utf-8')
    factory = source[source.index('def make_citylearn_dec_pomdp('):]
    factory = factory[:factory.index('\ndef ', 1)]
    assert 'make_citylearn_v3_simulator(' in factory and 'CityLearnEnv(' not in factory
