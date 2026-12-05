"""SPEC-018 D-18.17: configs/thesis/hypotheses.yaml and the decision rule of thesis_results.

SYNTHETIC VALUES ONLY: the p-values of the reports built here are invented to exercise the rule; none may be
cited in the thesis. The text of every hypothesis must equal docs/chapters/cap1_objetivos.md literally.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import pytest
import yaml

from uc3m.application.evaluation import thesis_results as tr
from uc3m.application.evaluation.fresh_analysis import holm

REPO = Path(__file__).resolve().parents[2]
CAP1 = REPO/'docs/chapters/cap1_objetivos.md'
AXES = (('E1', 'flexibility'), ('E2', 'co2_emissions'), ('E3', 'energy_cost'))
ALGORITHMS = ('HAPPO', 'MATD3', 'MAAC')


def synthetic_report(p_values, *, complete=True, holm_applied=True, leader='MATD3', reference_p=None,
                     reference_sign=1.0, with_reference=True):
    """A minimal scientific_report.json: confirmatory omnibus, post hoc, contrasts and seed statistics.

    ``reference_p[axis]`` is the raw p of the leader against the no-control reference (C1; default 0.001, the
    other algorithms 0.5) and ``reference_sign`` the sign of its rank-biserial; Holm runs over the 9 rows.
    """
    reference_p = dict(reference_p or {})
    omnibus = [{'scenario': s, 'endpoint': e, 'p_value': p, 'p_value_asymptotic': p, 'kendall_w': 0.4,
                'p_method': 'within_block_permutation', 'permutations': 20000}
               for (s, e), p in zip(AXES, p_values)]
    for row, adjusted in zip(omnibus, holm([r['p_value'] for r in omnibus]) if holm_applied else p_values):
        row['p_holm'] = adjusted
    significant = {(r['scenario'], r['endpoint']): r['p_holm'] < 0.05 for r in omnibus}
    pairwise, versus, reference, stats = [], [], [], []
    for scenario, endpoint in AXES:
        for a, b in (('HAPPO', 'MATD3'), ('HAPPO', 'MAAC'), ('MATD3', 'MAAC')):
            sign = 1 if a == leader else (-1 if b == leader else 0.1)
            pairwise.append({'pair': f'{a}-{b}', 'scenario': scenario, 'endpoint': endpoint, 'p_value': 0.001,
                             'p_holm': 0.003, 'rank_biserial': 0.8*sign, 'cliffs_delta': 0.5*sign,
                             'median_difference': 0.01*sign,
                             'confirmatory': significant[(scenario, endpoint)]})
        for algorithm in ALGORITHMS:
            versus.append({'algorithm': algorithm, 'scenario': scenario, 'endpoint': endpoint, 'p_value': 0.01,
                           'p_holm': 0.03, 'rank_biserial': 0.6, 'median_difference': 0.02, 'reference': 'rbc'})
            best = algorithm == leader
            reference.append({'algorithm': algorithm, 'scenario': scenario,
                              'endpoint': endpoint + '_vs_no_storage_reference', 'axis': endpoint,
                              'p_value': reference_p.get(endpoint, 0.001) if best else 0.5,
                              'rank_biserial': (0.5*reference_sign) if best else 0.1,
                              'median_difference': 0.03, 'reference': 'no_storage_reference'})
            stats.append({'family': 'confirmatory', 'algorithm': algorithm, 'scenario': scenario,
                          'endpoint': endpoint, 'n': 12, 'mean': 0.02, 'median': 0.02, 'std': 0.01,
                          'iqm': 0.05 if algorithm == leader else 0.01, 'ci95_mean': [0.01, 0.03],
                          'normality': {'status': 'ok', 'shapiro_wilk': {'statistic': 0.95, 'p_value': 0.6}}})
    for row, adjusted in zip(reference, holm([r['p_value'] for r in reference])):
        row['p_holm'] = adjusted
    if not with_reference:
        reference = []
    kpi_families = {f'kpi_OE{i}': {'omnibus': [{'scenario': s, 'endpoint': f'k{j}', 'p_value': 0.5, 'p_holm': 0.9,
                                                'kendall_w': 0.1} for j in range(n)],
                                   'pairwise': [], 'versus_baseline': []}
                    for i, (s, n) in enumerate((('E1', 12), ('E2', 5), ('E3', 9)), start=1)}
    return {'schema_version': 1,
            'coverage': {'complete': complete, 'missing': [] if complete else ['MAAC/E3/seed_1012'],
                         'expected_seeds': 12, 'not_applicable_endpoints': []},
            'seed_statistics': stats,
            'test_families': {'omnibus': omnibus, 'pairwise': pairwise, 'versus_baseline': versus,
                              'versus_no_storage_reference': reference},
            'kpi_families': kpi_families, 'battery': [],
            'decisions': {'scientifically_complete': complete,
                          'algorithm_difference': 'detected' if any(significant.values()) else 'not_detected'},
            'limitations': ['n=12 seeds per cell: limited power']}


@pytest.fixture(scope='module')
def rule():
    return tr.load_rule()


def test_hypotheses_text_equals_cap1_literally(rule):
    found = {}
    for line in CAP1.read_text(encoding='utf-8').splitlines():
        match = re.match(r'^(H0G|H1G|HE[123][01])\. (.+)$', line)
        if match:
            found[match.group(1)] = match.group(2)
    assert set(found) == {'H0G', 'H1G', 'HE10', 'HE11', 'HE20', 'HE21', 'HE30', 'HE31'}
    assert rule['hypotheses'] == found


def test_hypotheses_rule_fixes_three_madrl_26_kpi_and_the_locked_test_year(rule):
    raw = yaml.safe_load((REPO/'configs/thesis/hypotheses.yaml').read_text(encoding='utf-8'))
    assert raw['decision'] == 'D-18.17'
    assert raw['algorithms'] == ['HAPPO', 'MATD3', 'MAAC'] and 'MASAC' not in str(raw['algorithms'])
    assert raw['kpis'] == {'OE1': 12, 'OE2': 5, 'OE3': 9, 'total': 26}
    assert raw['decision_analysis'] == {'stage': 'confirm', 'split': 'test_2025'}
    assert all(a['split'] != 'test_2025' for a in raw['robustness_analyses'])
    assert [(h['scenario'], h['axis']) for h in raw['specific']] == list(AXES)
    assert [(h['h0'], h['h1']) for h in raw['specific']] == [('HE10', 'HE11'), ('HE20', 'HE21'),
                                                                        ('HE30', 'HE31')]
    # SPEC-019 D-19.5, FR-019.6: N buildings; the count comes from the campaign's own dataset, never from the rule
    assert 'buildings' not in raw and len(raw['seeds']) == 12


def test_hypotheses_rule_supports_an_alternative_only_after_holm(rule):
    decided = tr.decide_hypotheses(synthetic_report([0.001, 0.2, 0.5]), rule)
    by_null = {d['null']: d for d in decided['specific']}
    assert decided['status'] == 'complete'
    assert by_null['HE10']['decision'] == 'alternative_supported' and by_null['HE10']['p_holm'] == pytest.approx(0.003)
    assert 'Se rechaza HE10' in by_null['HE10']['wording'] and 'se respalda HE11' in by_null['HE10']['wording']
    assert by_null['HE20']['decision'] == 'null_not_rejected' and by_null['HE30']['decision'] == 'null_not_rejected'
    assert decided['general']['decision'] == 'alternative_supported' and decided['general']['supported_by'] == ['HE11']
    assert by_null['HE10']['inferential_best'] == 'MATD3' and by_null['HE10']['descriptive_leader'] == 'MATD3'
    assert by_null['HE20']['inferential_best'] is None          # no confirmatory pair without its omnibus


def test_hypotheses_rule_does_not_reject_when_holm_removes_raw_significance(rule):
    # raw p 0.03 and 0.04 are below alpha, Holm (0.09, 0.09, 0.2) is not: no HE alternative, H0G not rejected.
    decided = tr.decide_hypotheses(synthetic_report([0.03, 0.04, 0.2]), rule)
    assert [d['decision'] for d in decided['specific']] == ['null_not_rejected']*3
    assert decided['general']['decision'] == 'null_not_rejected'
    assert 'No se rechaza H0G' in decided['general']['wording']
    assert 'no prueba equivalencia' in decided['specific'][0]['wording']


def test_hypotheses_rule_reports_incomplete_and_never_decides(rule):
    decided = tr.decide_hypotheses(synthetic_report([0.001, 0.001, 0.001], complete=False), rule)
    assert decided['status'] == 'incomplete'
    assert all(d['decision'] is None and d['status'] == 'incomplete' for d in decided['specific'])
    assert decided['general']['decision'] is None and 'MAAC/E3/seed_1012' in str(decided['missing'])
    report = synthetic_report([0.001, 0.2, 0.5])
    report['test_families']['omnibus'] = report['test_families']['omnibus'][:2]      # E3 omnibus missing
    partial = tr.decide_hypotheses(report, rule)
    assert partial['specific'][2]['status'] == 'incomplete' and partial['general']['decision'] is None


def test_hypotheses_rule_refuses_a_report_without_holm(rule):
    with pytest.raises(ValueError, match='Holm'):
        tr.decide_hypotheses(synthetic_report([0.01, 0.02, 0.5], holm_applied=False), rule)


def test_hypotheses_rule_refuses_a_rule_with_other_algorithms(tmp_path):
    raw = yaml.safe_load((REPO/'configs/thesis/hypotheses.yaml').read_text(encoding='utf-8'))
    bad = copy.deepcopy(raw)
    bad['algorithms'] = ['HAPPO', 'MATD3', 'MAAC', 'MASAC']
    path = tmp_path/'h.yaml'
    path.write_text(yaml.safe_dump(bad, allow_unicode=True), encoding='utf-8')
    with pytest.raises(ValueError):
        tr.load_rule(path)


def test_hypotheses_rule_c2_without_c1_does_not_support_the_alternative(rule):
    # the omnibus between algorithms is significant on E1, but no algorithm beats the no-control reference there
    decided = tr.decide_hypotheses(synthetic_report([0.001, 0.2, 0.5], reference_p={'flexibility': 0.5}), rule)
    he1 = decided['specific'][0]
    assert he1['c2']['met'] is True and he1['c1']['met'] is False
    assert he1['decision'] == 'null_not_rejected' and 'C1' in he1['wording']
    assert decided['general']['decision'] == 'null_not_rejected'


def test_hypotheses_rule_c1_and_c2_support_the_alternative(rule):
    decided = tr.decide_hypotheses(synthetic_report([0.001, 0.2, 0.5]), rule)
    he1 = decided['specific'][0]
    assert he1['c1']['met'] is True and he1['c2']['met'] is True and he1['decision'] == 'alternative_supported'
    assert he1['c1']['algorithms'] == ['MATD3']
    assert '(Holm, 1979; Marcus et al., 1976)' in decided['general']['wording']


def test_hypotheses_rule_an_unfavourable_c1_does_not_count(rule):
    decided = tr.decide_hypotheses(synthetic_report([0.001, 0.2, 0.5], reference_sign=-1.0), rule)
    he1 = decided['specific'][0]
    assert he1['c1']['met'] is False and he1['decision'] == 'null_not_rejected'
    assert he1['c1']['significant_unfavourable'] == ['MATD3']


def test_hypotheses_rule_without_the_c1_family_is_incomplete(rule):
    decided = tr.decide_hypotheses(synthetic_report([0.001, 0.2, 0.5], with_reference=False), rule)
    assert all(d['status'] == 'incomplete' for d in decided['specific'])
    assert decided['general']['decision'] is None and 'C1' in str(decided['missing'])
