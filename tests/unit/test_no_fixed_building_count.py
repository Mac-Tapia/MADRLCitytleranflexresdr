"""SPEC-019 FR-019.6 / D-19.5a: no building count is fixed in code or configuration.

The number of buildings comes from each campaign's schema; 14 is the Iquitos example (D-19.3) and may
appear in comments and descriptions, never as a rule. The scan reads the executable code (AST: a
comparison of a count with a literal, ``range(<literal>)`` over buildings, or a building-count name
assigned a literal) and the YAML keys that name a building count.
"""
import ast
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CODE = ('uc3m', 'tools/dataset', 'tools/thesis', 'tools/eval', 'CityLearn/citylearn/v3')
CONFIGS = ('configs',)
# Validators of the retired CityLearn package dataset (citylearn_iquitos_2023_2025), whose 17 buildings are
# part of what they certify; each declares itself HISTÓRICO and is outside the current chain.
HISTORICAL = {
    'tools/dataset/check_training_dataset_ready.py': 'retired v2 package dataset, 17 buildings by definition',
    'tools/dataset/deep_dataset_analysis.py': 'retired v2 package dataset, 17 buildings by definition',
    'tools/eval/objective_analysis.py': 'v4 channel analysis of the inherited 17-building dataset',
    'tools/dataset/verify_solar.py': 'PV check of the retired v2 package dataset (buildings 2..17, fixed Iquitos site)',
}
COUNT_NAMES = ('n_buildings', 'num_buildings', 'building_count', 'buildings_count', 'n_agents', 'num_agents',
               'expected_buildings', 'number_of_buildings')


def _literal_int(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool) \
        and node.value > 1


def _mentions_building(node) -> bool:
    text = ast.unparse(node).lower()
    return 'building' in text or 'agent' in text or 'edificio' in text


BUILDING_WORD = re.compile(r'building|agent|edificio|(?<![a-z])bid(?![a-z])')


def _names_building(target) -> bool:
    return bool(BUILDING_WORD.search(ast.unparse(target).lower()))


def _count_name(text: str) -> bool:
    return text.lower().split('.')[-1] in COUNT_NAMES


def _range_literal(call) -> bool:
    """range(N) or range(a, N) with integer literals."""
    return isinstance(call, ast.Call) and getattr(call.func, 'id', '') == 'range' and 1 <= len(call.args) <= 2 \
        and all(isinstance(a, ast.Constant) and isinstance(a.value, int) for a in call.args) \
        and _literal_int(call.args[-1])


def findings_in_source(source: str, where: str):
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Compare) and all(isinstance(op, (ast.Eq, ast.NotEq)) for op in node.ops):
            sides = [node.left, *node.comparators]
            if any(_literal_int(s) for s in sides) and any(
                    (isinstance(s, ast.Call) and getattr(s.func, 'id', '') == 'len' and _mentions_building(s))
                    or (isinstance(s, (ast.Name, ast.Attribute)) and _count_name(ast.unparse(s)))
                    for s in sides):
                found.append(f'{where}:{node.lineno}: {ast.unparse(node)}')
        elif isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None and _literal_int(node.value):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(ast.unparse(t).lower().split('.')[-1] in COUNT_NAMES for t in targets):
                found.append(f'{where}:{node.lineno}: {ast.unparse(node)}')
        elif isinstance(node, (ast.For, ast.comprehension)) and _range_literal(node.iter) \
                and _names_building(node.target):
            found.append(f'{where}:{getattr(node, "lineno", getattr(node.iter, "lineno", 0))}: '
                         f'for {ast.unparse(node.target)} in {ast.unparse(node.iter)}')
        elif isinstance(node, ast.keyword) and node.arg and _count_name(node.arg) and _literal_int(node.value):
            found.append(f'{where}:{node.value.lineno}: {node.arg}={ast.unparse(node.value)}')
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and isinstance(key.value, str) and _count_name(key.value) \
                        and _literal_int(value):
                    found.append(f'{where}:{key.lineno}: {key.value!r}: {ast.unparse(value)}')
        elif isinstance(node, ast.arguments):
            positional = node.posonlyargs + node.args
            pairs = list(zip(positional[len(positional) - len(node.defaults):], node.defaults))
            pairs += [(a, d) for a, d in zip(node.kwonlyargs, node.kw_defaults) if d is not None]
            for arg, default in pairs:
                if _count_name(arg.arg) and _literal_int(default):
                    found.append(f'{where}:{default.lineno}: {arg.arg}={ast.unparse(default)}')
    return found


def _yaml_findings(data, where, path=''):
    found = []
    if isinstance(data, dict):
        for key, value in data.items():
            name = f'{path}.{key}' if path else str(key)
            if str(key).lower() in COUNT_NAMES + ('buildings',) and isinstance(value, int) and not isinstance(value, bool):
                found.append(f'{where}: {name} = {value}')
            found += _yaml_findings(value, where, name)
    elif isinstance(data, list):
        for index, item in enumerate(data):
            found += _yaml_findings(item, where, f'{path}[{index}]')
    return found


def test_the_scan_catches_a_fixed_count():
    bad = "if len(schema['buildings']) != 14:\n    raise ValueError\nn_buildings = 14\nfor bid in range(14): print(bid)\n" \
          "for _ in range(3): building = 1\n"
    assert len(findings_in_source(bad, 'x.py')) == 3
    more = ("def f(n_buildings=14): pass\nbuild(num_agents=14)\ncfg = {'n_buildings': 14}\n"
            "names = [b for building in range(1, 15)]\nif n_agents != 14: pass\n")
    assert len(findings_in_source(more, 'y.py')) == 5
    assert findings_in_source("bidirectional = 3\nfor forbidden in range(4): pass\n", 'z.py') == []
    assert findings_in_source("n = len(schema['buildings'])\n# 14 buildings in Iquitos\n", 'x.py') == []
    assert _yaml_findings({'rule': {'buildings': 14}}, 'x.yaml') == ['x.yaml: rule.buildings = 14']


def test_no_fixed_building_count_in_code():
    found = []
    for folder in CODE:
        for path in sorted((ROOT/folder).rglob('*.py')):
            if path.relative_to(ROOT).as_posix() in HISTORICAL:
                continue
            found += findings_in_source(path.read_text(encoding='utf-8'), str(path.relative_to(ROOT)))
    assert found == []


def test_no_fixed_building_count_in_configuration():
    found = []
    for folder in CONFIGS:
        for path in sorted((ROOT/folder).rglob('*.yaml')):
            found += _yaml_findings(yaml.safe_load(path.read_text(encoding='utf-8')), str(path.relative_to(ROOT)))
    assert found == []


def test_historical_exemptions_declare_themselves_historical():
    for relative in HISTORICAL:
        assert 'HISTÓRICO' in (ROOT/relative).read_text(encoding='utf-8')[:1500], relative
