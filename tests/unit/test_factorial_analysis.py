"""3x3 factorial (algorithm x scenario) on the three axes and their relations (SPEC-015 D-M3-49)."""
import numpy as np
import pytest

from uc3m.application.evaluation import fresh_analysis as fa

DIGEST = 'a'*64


def _table(effect, rng_seed=3, drop=None):
    rng = np.random.default_rng(rng_seed)
    protocol = fa.FrozenProtocol.default()
    rows = []
    for i, algorithm in enumerate(protocol.algorithms):
        for j, scenario in enumerate(fa.SCENARIOS):
            for seed in protocol.seeds:
                for k, axis in enumerate(fa.AXES):
                    value = float(effect(i, j, k) + rng.normal(0, 0.01))
                    if drop == (algorithm, scenario, seed, axis):
                        value = None
                    rows.append({'campaign_id': 'c', 'algorithm': algorithm, 'scenario': scenario, 'seed': seed,
                                 'split': protocol.split, 'endpoint': fa.FACTORIAL_PREFIX + axis, 'value': value,
                                 'kpi_report_sha256': DIGEST})
    return fa.SeedTable.from_rows(rows), protocol


def _test(result, axis, effect):
    return next(t for t in result['tests'] if t['axis'] == axis and t['effect'] == effect)


def test_art_detects_the_algorithm_effect_and_no_spurious_interaction():
    table, protocol = _table(lambda i, j, k: 0.1*i if k == 0 else 0.0)
    result = fa.factorial_analysis(table, protocol)
    assert result['status'] == 'complete' and len(result['tests']) == 9
    algorithm = _test(result, 'flexibility', 'algorithm')
    assert algorithm['significant'] and algorithm['df'] == 2 and algorithm['df_error'] == 9*11
    assert not _test(result, 'flexibility', 'interaction')['significant']
    assert not _test(result, 'co2_emissions', 'algorithm')['significant']


def test_art_detects_an_interaction():
    table, protocol = _table(lambda i, j, k: 0.1 if (i == j and k == 2) else 0.0)
    result = fa.factorial_analysis(table, protocol)
    assert _test(result, 'energy_cost', 'interaction')['significant']


def test_holm_is_applied_over_the_nine_tests():
    table, protocol = _table(lambda i, j, k: 0.05*i + 0.02*j)
    result = fa.factorial_analysis(table, protocol)
    raw = [t['p_value'] for t in result['tests']]
    assert [t['p_holm'] for t in result['tests']] == fa.holm(raw)
    assert all(t['p_holm'] >= t['p_value'] for t in result['tests'])


def test_cell_means_cover_the_full_3x3_on_every_axis():
    table, protocol = _table(lambda i, j, k: 0.1*i + 0.01*j)
    result = fa.factorial_analysis(table, protocol)
    for axis in fa.AXES:
        cells = result['axes'][axis]['cells']
        assert {(c['algorithm'], c['scenario']) for c in cells} == {(a, s) for a in protocol.algorithms
                                                                    for s in fa.SCENARIOS}
    flexibility = {(c['algorithm'], c['scenario']): c['mean'] for c in result['axes']['flexibility']['cells']}
    assert flexibility[('MAAC', 'E1')] == pytest.approx(0.2, abs=0.01)


def test_correlations_between_axes_with_holm():
    table, protocol = _table(lambda i, j, k: 0.1*i*(1 if k < 2 else -1))
    result = fa.factorial_analysis(table, protocol)
    pairs = {c['pair']: c for c in result['correlations']}
    assert set(pairs) == {'flexibility-co2_emissions', 'flexibility-energy_cost', 'co2_emissions-energy_cost'}
    assert pairs['flexibility-co2_emissions']['spearman_rho'] > 0.8
    assert pairs['flexibility-energy_cost']['spearman_rho'] < -0.8
    assert all(c['n'] == 3*3*12 and c['p_holm'] is not None for c in result['correlations'])


def test_missing_gain_is_not_evaluated():
    table, protocol = _table(lambda i, j, k: 0.0, drop=('MATD3', 'E2', 1005, 'co2_emissions'))
    assert fa.factorial_analysis(table, protocol)['status'] == 'not_evaluated'


def test_factorial_endpoints_are_in_the_frozen_protocol_and_never_decide():
    protocol = fa.FrozenProtocol.default()
    assert set(fa.FACTORIAL_ENDPOINTS) <= set(protocol.endpoints)
    assert not set(fa.FACTORIAL_ENDPOINTS) & set(protocol.confirmatory_endpoints)


def test_rows_from_kpi_report_carry_every_axis_for_the_factorial():
    report = {'context': {'campaign_id': 'c', 'algorithm': 'HAPPO', 'scenario': 'E2', 'seed': 1001,
                          'split': 'validation_2024'},
              'axis_gains': {'flexibility': 0.1, 'co2_emissions': 0.2, 'energy_cost': 0.3},
              'axis_gains_by_reference': {}, 'comparable_kpi_gains': []}
    rows = fa.rows_from_kpi_report(report, report_sha256=DIGEST)
    factorial = {r['endpoint']: r['value'] for r in rows if r['endpoint'].startswith(fa.FACTORIAL_PREFIX)}
    assert factorial == {'factorial_flexibility': 0.1, 'factorial_co2_emissions': 0.2, 'factorial_energy_cost': 0.3}


def test_analyze_campaign_publishes_the_factorial():
    """Total audit 2026-12-08 (high): analyze_campaign filtered the factorial endpoints out of ``applicable`` and then
    looked for them there, so report.factorial was always {} and the 3x3 factorial (D-M3-49) never ran."""
    protocol = fa.FrozenProtocol.default()
    rng = np.random.default_rng(11)
    rows = []
    for i, algorithm in enumerate(protocol.algorithms):
        for scenario, endpoint in protocol.endpoints:
            if (scenario, endpoint) in protocol.not_applicable_endpoints:
                continue
            for seed in protocol.seeds:
                rows.append({'campaign_id': 'c', 'algorithm': algorithm, 'scenario': scenario, 'seed': seed,
                             'split': protocol.split, 'endpoint': endpoint, 'value': float(0.05*i + rng.normal(0, 0.01)),
                             'kpi_report_sha256': DIGEST})
    report = fa.analyze_campaign(fa.SeedTable.from_rows(rows), protocol)
    assert report.coverage['complete'] is True
    assert report.factorial and report.factorial['status'] == 'complete' and len(report.factorial['tests']) == 9
