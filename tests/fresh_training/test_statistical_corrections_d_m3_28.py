"""SPEC-015 D-M3-28: corrections of the independent statistical audit of 2026-12-03 (I1-I8, m1-m16).

SYNTHETIC VALUES ONLY: every number below is invented to exercise one rule; none may be cited in the thesis.
Each test fixes the corrected behaviour of the production path
pipeline analyze -> fresh_analysis.analyze_campaign -> pipeline.selection_evaluation/selection_inference
-> model_selection.select_best_model, or of the statistics helpers it uses.
"""
import dataclasses
import functools
import itertools
import json
from pathlib import Path

import numpy as np
import pytest
import yaml
from scipy import stats

from tools.eval import build_campaign_statistical_report as report_tool
from uc3m.application import pipeline
from uc3m.application.evaluation import fresh_analysis as fa
from uc3m.application.evaluation import kpi_contract as kc
from uc3m.application.evaluation.model_selection import select_best_model
from uc3m.multicriteria import stats_tests as st

REPO = Path(__file__).resolve().parents[2]
ALGORITHMS = ('HAPPO', 'MATD3', 'MAAC')   # SPEC-015 D-M3-26
SEEDS = tuple(range(1001, 1013))
AXES = (('E1', 'flexibility'), ('E2', 'co2_emissions'), ('E3', 'energy_cost'))
SUFFIX = '_vs_no_storage_reference'
REFERENCE = tuple((scenario, axis + SUFFIX) for scenario, axis in AXES)


@functools.lru_cache(maxsize=None)
def _protocol():
    """The frozen protocol of these tests (fewer resamples, same rules), built on first use."""
    return dataclasses.replace(fa.FrozenProtocol.default(), algorithms=ALGORITHMS, seeds=SEEDS,
                               endpoints=AXES + REFERENCE, confirmatory_endpoints=AXES, reference_endpoints=REFERENCE,
                               not_applicable_endpoints=(), resamples=2000, permutations=2000)
NOISE = np.linspace(-0.02, 0.02, len(SEEDS))


def _table(values):
    """values[(algorithm, endpoint)] -> 12 seed values; missing keys get a level + noise default."""
    rows = []
    for algorithm in ALGORITHMS:
        for scenario, endpoint in AXES + REFERENCE:
            vector = values.get((algorithm, endpoint))
            if vector is None:
                vector = 0.1*(ALGORITHMS.index(algorithm) + 1) + NOISE
            for seed, value in zip(SEEDS, vector):
                rows.append({'campaign_id': 'fresh_x_v1', 'algorithm': algorithm, 'scenario': scenario, 'seed': seed,
                             'split': _protocol().split, 'endpoint': endpoint, 'value': float(value),
                             'kpi_report_sha256': '0'*64})
    return fa.SeedTable.from_rows(rows)


def _analysis(values=None):
    table = _table(values or {})
    return table, fa.analyze_campaign(table, _protocol()).as_dict()


# --- I1: descriptive winner on the hypervolume of the axis means ----------------------------------------------------

def test_i1_selection_uses_the_hypervolume_of_the_per_axis_means():
    rng = np.random.default_rng(3)
    vectors = {(a, axis): rng.normal(0.05*(i + 1), 0.1, len(SEEDS))
               for i, a in enumerate(ALGORITHMS) for _, axis in AXES}
    table, report = _analysis(vectors)
    evaluation = pipeline.selection_evaluation(table, report, _protocol())
    for algorithm in ALGORITHMS:
        row = evaluation['algorithms'][algorithm]
        means = [float(np.mean(vectors[(algorithm, axis)])) for _, axis in AXES]
        assert row['axis_means'] == pytest.approx(dict(zip(fa.AXES, means)))
        assert row['hypervolume_of_means'] == pytest.approx(fa.hypervolume([means]))
        low, high = row['hypervolume_ci95']
        assert low <= row['hypervolume_of_means'] <= high and row['hypervolume_ci95_method'] == 'BCa'
        assert row['hypervolume_bootstrap_se'] > 0 and row['n_seeds'] == len(SEEDS)
        assert 'hypervolume_by_seed' not in row and 'mean_hypervolume' not in row
    # No cross-scenario seed pairing: re-pairing the independent E2 trainings leaves the estimate unchanged.
    shuffled = dict(vectors)
    shuffled[('HAPPO', 'co2_emissions')] = vectors[('HAPPO', 'co2_emissions')][::-1]
    table2, report2 = _analysis(shuffled)
    again = pipeline.selection_evaluation(table2, report2, _protocol())
    assert again['algorithms']['HAPPO']['hypervolume_of_means'] == pytest.approx(
        evaluation['algorithms']['HAPPO']['hypervolume_of_means'])


def test_i1_the_bootstrap_resamples_each_axis_independently_with_a_fixed_seed():
    table, report = _analysis()
    first = pipeline.selection_evaluation(table, report, _protocol())
    second = pipeline.selection_evaluation(table, report, _protocol())
    assert first['algorithms'] == second['algorithms']
    row = first['algorithms']['MATD3']
    data = [np.asarray([table.values('MATD3', s, a, _protocol().split)[seed] for seed in SEEDS]) for s, a in AXES]

    def statistic(e1, e2, e3, axis=-1):
        means = [np.clip(np.mean(x, axis=axis), -1.0, 1.0) for x in (e1, e2, e3)]
        return (means[0] + 1.0)*(means[1] + 1.0)*(means[2] + 1.0)

    expected = stats.bootstrap(tuple(data), statistic, paired=False, vectorized=True, method='BCa',
                               n_resamples=_protocol().resamples, random_state=_protocol().bootstrap_seed)
    assert row['hypervolume_ci95'] == pytest.approx([expected.confidence_interval.low,
                                                     expected.confidence_interval.high])
    assert row['hypervolume_bootstrap_se'] == pytest.approx(expected.standard_error)


def test_i1_model_selection_carries_the_hypervolume_of_means_and_its_interval():
    table, report = _analysis()
    selection = select_best_model(pipeline.selection_evaluation(table, report, _protocol()))
    assert selection['descriptive_candidate'] == 'MAAC'
    assert {'hypervolume_of_means', 'hypervolume_ci95', 'hypervolume_bootstrap_se'} <= set(selection)
    assert 'mean_hypervolume' not in selection and 'variance_hypervolume' not in selection
    assert [row['algorithm'] for row in selection['ranking']] == ['MAAC', 'MATD3', 'HAPPO']


# --- I2: dominance follows the paired direction ---------------------------------------------------------------------

def test_i2_pairwise_rows_store_the_paired_effect_and_median_difference():
    better = 0.3 + NOISE
    _, report = _analysis({('MAAC', 'flexibility'): better, ('HAPPO', 'flexibility'): better - 0.2})
    row = next(r for r in report['test_families']['pairwise']
               if r['endpoint'] == 'flexibility' and r['pair'] == 'HAPPO-MAAC')
    assert row['rank_biserial'] == pytest.approx(-1.0) and row['median_difference'] == pytest.approx(-0.2)
    assert row['effect_direction'].startswith('positive favours HAPPO')
    assert 'cliffs_delta' in row     # descriptive only


def test_i2_dominates_uses_the_paired_rank_biserial_not_cliffs_delta():
    family = {'pairwise': [{'pair': 'MATD3-MAAC', 'scenario': 'E1', 'endpoint': 'flexibility', 'confirmatory': True,
                            'rank_biserial': 0.8, 'median_difference': 0.05, 'cliffs_delta': -0.2}]}
    assert pipeline.dominates(family, 'E1', 'flexibility', 'MATD3', ['MAAC']) is True
    assert pipeline.dominates(family, 'E1', 'flexibility', 'MAAC', ['MATD3']) is False


# --- m14: the statistical report checks every algorithm for dominance -----------------------------------------------

def test_m14_inferential_decision_is_not_limited_to_the_iqm_leader():
    pairs = [{'pair': pair, 'scenario': 'E1', 'endpoint': 'flexibility', 'confirmatory': True, 'rank_biserial': rb,
              'median_difference': rb/10, 'cliffs_delta': -rb, 'p_value': 0.001, 'p_holm': 0.004}
             for pair, rb in (('HAPPO-MATD3', -0.9), ('MATD3-MAAC', 0.9), ('HAPPO-MAAC', 0.1))]
    family = {'pairwise': pairs}
    omnibus = {'scenario': 'E1', 'endpoint': 'flexibility', 'p_value': 0.001, 'p_holm': 0.003, 'kendall_w': 0.6}
    decision = report_tool._inferential_decision(family, omnibus, 'MAAC', ALGORITHMS, 0.05)
    assert decision['status'] == 'superior' and decision['superior_algorithm'] == 'MATD3'


# --- I3 / I4: comparable KPI set and oriented gain -------------------------------------------------------------------

def test_i3_the_26_comparable_kpis_stay_and_a_delta_takes_the_gain_of_its_totals():
    # Owner 2026-12-04: the 26 comparable KPIs (official CityLearn and v3) stay. A *_delta has baseline 0, so its
    # gain is the oriented gain of its own control and baseline totals, never a substitute scale.
    groups = kc.comparable_kpi_names()
    assert {axis: len(kpis) for axis, (_, kpis) in groups.items()} == {
        'flexibility': 12, 'co2_emissions': 5, 'energy_cost': 9}
    catalog = {r['name'] for r in kc.load_citylearn_v3_kpis(kc.DEFAULT_CATALOG)}
    for _, kpis in groups.values():
        for name in kpis:
            if name.endswith('_delta'):
                stem = name[:-len('_delta')]
                assert kc.gain_source(name, catalog) == (stem + '_control', stem + '_baseline')
    report = {'axes': {'OE2': {'kpis': {
        'carbon_emissions_delta': {'value': -10.0, 'comparison': {'available': True, 'baseline': 0.0}},
        'carbon_emissions_control': {'value': 90.0, 'comparison': {'available': True, 'baseline': 100.0}},
        'carbon_emissions_baseline': {'value': 100.0, 'comparison': {'available': False}}}}}}
    rows = {r['name']: r for r in kc.comparable_kpi_gain_rows(report)}
    assert rows['carbon_emissions_delta']['gain'] == pytest.approx(0.1) == rows['carbon_emissions_control']['gain']


def test_i4_a_ratio_kpi_keeps_its_orientation_with_a_negative_baseline():
    # The ratio control/baseline flips with a negative baseline; its gain comes from its twin's totals.
    catalog = {r['name'] for r in kc.load_citylearn_v3_kpis(kc.DEFAULT_CATALOG)}
    assert kc.gain_source('zero_net_energy', catalog) == ('net_exchange_control', 'net_exchange_baseline')
    report = {'axes': {'OE1': {'kpis': {
        'zero_net_energy': {'value': 1.5, 'comparison': {'available': True, 'baseline': 1.0}},
        'net_exchange_control': {'value': -150.0, 'comparison': {'available': True, 'baseline': -100.0}},
        'net_exchange_baseline': {'value': -100.0, 'comparison': {'available': False}}}}}}
    rows = {r['name']: r for r in kc.comparable_kpi_gain_rows(report)}
    assert rows['zero_net_energy']['gain'] == pytest.approx(0.5)     # the naive 1 - ratio would give -0.5


@pytest.mark.parametrize('value, baseline, lower, expected', [
    (-150.0, -100.0, True, 0.5),    # a minimized quantity fell further below a negative baseline: improvement
    (-150.0, -100.0, False, -0.5),  # a maximized quantity fell: worsening
    (-50.0, -100.0, True, -0.5),
    (-50.0, -100.0, False, 0.5),
    (80.0, 100.0, True, 0.2),
])
def test_i4_oriented_gain_is_positive_when_improving_for_any_baseline_sign(value, baseline, lower, expected):
    assert kc.oriented_gain(value, baseline, lower) == pytest.approx(expected)


def test_i4_a_zero_baseline_has_no_gain():
    assert kc.oriented_gain(0.3, 0.0, True) is None and kc.oriented_gain(0.3, 1e-13, True) is None
    report = {'axes': {'OE3': {'kpis': {'price_signal_deviation': {
        'value': 0.3, 'comparison': {'available': True, 'baseline': 0.0}}}}}}
    row = next(r for r in kc.comparable_kpi_gain_rows(report) if r['name'] == 'price_signal_deviation')
    assert row['available'] is False and row['gain'] is None


# --- I5: every contrast declares its reference; a second family against no control ----------------------------------

def test_i5_versus_reference_families_are_separate_and_labelled():
    _, report = _analysis()
    family = report['test_families']
    assert {r['reference'] for r in family['versus_baseline']} == {'rbc'}
    rows = family['versus_no_storage_reference']
    assert len(rows) == 9 and {r['reference'] for r in rows} == {'no_storage_reference'}
    assert {r['axis'] for r in rows} == set(fa.AXES)
    expected = fa.holm([r['p_value'] for r in rows])
    assert [r['p_holm'] for r in rows] == pytest.approx(expected)
    assert not any(r['endpoint'].endswith(fa.REFERENCE_SUFFIX) for r in family['omnibus'] + family['pairwise'])


def test_i5_seed_rows_read_the_no_control_axis_gain_of_the_report():
    report = {'context': {'campaign_id': 'fresh_x_v1', 'algorithm': 'MATD3', 'scenario': 'E2', 'seed': 1001,
                          'split': 'validation_2024'},
              'axis_gains': {'flexibility': 0.1, 'co2_emissions': 0.2, 'energy_cost': 0.3},
              'axis_gains_by_reference': {'rbc': {'co2_emissions': 0.2},
                                          'no_storage_reference': {'co2_emissions': 0.25}},
              'comparable_kpi_gains': []}
    rows = {r['endpoint']: r['value'] for r in fa.rows_from_kpi_report(report, report_sha256='c'*64)}
    assert rows['co2_emissions'] == 0.2 and rows['co2_emissions' + fa.REFERENCE_SUFFIX] == 0.25


def test_i5_the_default_protocol_declares_the_reference_endpoints():
    protocol = fa.FrozenProtocol.default()
    assert protocol.reference_endpoints == REFERENCE
    assert set(REFERENCE) <= set(protocol.endpoints)


# --- I6: one winner, superiority only with an inferential basis ----------------------------------------------------

def test_i6_a_descriptive_winner_makes_no_superiority_claim():
    reversed_levels = {('HAPPO', 'energy_cost'): 0.4 + NOISE, ('MAAC', 'energy_cost'): 0.1 + NOISE}
    table, report = _analysis(reversed_levels)
    selection = select_best_model(pipeline.selection_evaluation(table, report, _protocol()))
    assert selection['winner'] and selection['winner_basis'] == 'descriptive_hypervolume'
    assert selection['superiority_claim'] is False
    assert selection['claim'] == 'seleccionado para despliegue, sin superioridad estadística'


def test_i6_an_inferential_winner_claims_superiority():
    separated = {(a, axis): level + NOISE for a, level in (('HAPPO', 0.1), ('MATD3', 0.3), ('MAAC', 0.5))
                 for _, axis in AXES}
    table, report = _analysis(separated)
    selection = select_best_model(pipeline.selection_evaluation(table, report, _protocol()))
    assert selection['winner'] == 'MAAC' and selection['winner_basis'] == 'inferential'
    assert selection['superiority_claim'] is True


# --- I7: service gate before ranking --------------------------------------------------------------------------------

def test_i7_candidates_failing_the_service_gate_are_excluded_and_recorded():
    table, report = _analysis()
    gates = {(a, s, seed): not (a == 'MAAC' and s == 'E2' and seed == 1003)
             for a in ALGORITHMS for s, _ in AXES for seed in SEEDS}
    evaluation = pipeline.selection_evaluation(table, report, _protocol(), service_gates=gates)
    assert set(evaluation['algorithms']) == {'HAPPO', 'MATD3'}
    assert evaluation['excluded_by_service_gate'] == {'MAAC': [{'scenario': 'E2', 'seed': 1003}]}
    selection = select_best_model(evaluation)
    assert selection['winner'] == 'MATD3' and selection['excluded_by_service_gate'] == {
        'MAAC': [{'scenario': 'E2', 'seed': 1003}]}
    missing = dict(gates)
    missing.pop(('HAPPO', 'E1', 1001))
    excluded = pipeline.selection_evaluation(table, report, _protocol(), service_gates=missing)
    assert 'HAPPO' in excluded['excluded_by_service_gate'] and 'HAPPO' not in excluded['algorithms']


def test_i7_no_candidate_passing_the_service_gate_refuses_the_selection():
    table, report = _analysis()
    gates = {(a, s, seed): False for a in ALGORITHMS for s, _ in AXES for seed in SEEDS}
    # SPEC-015 D-M3-64 (owner 2026-12-08): no candidate passing the gate is an explicit record without a winner
    selection = select_best_model(pipeline.selection_evaluation(table, report, _protocol(), service_gates=gates))
    assert selection['winner'] is None and selection['reason'] == 'all_excluded_by_service_gate'


# --- m1: BCa bootstrap with a fixed seed and the t-interval ---------------------------------------------------------

def test_m1_seed_intervals_are_bca_with_a_t_interval_next_to_them():
    values = [0.1, 0.2, 0.15, 0.3, 0.25, 0.05, 0.12, 0.18, 0.22, 0.28, 0.09, 0.14]
    interval = fa.bootstrap_interval(values, resamples=2000, seed=7001)
    expected = stats.bootstrap((np.asarray(values),), np.mean, method='BCa', n_resamples=2000, random_state=7001)
    assert interval['method'] == 'BCa'
    assert (interval['low'], interval['high']) == pytest.approx((expected.confidence_interval.low,
                                                                 expected.confidence_interval.high))
    assert fa.t_interval(values) == pytest.approx(stats.t.interval(0.95, 11, loc=np.mean(values),
                                                                   scale=stats.sem(values)))
    _, report = _analysis()
    row = report['seed_statistics'][0]
    assert row['ci95_mean_method'] == 'BCa' and len(row['ci95_mean_t']) == 2


# --- m2: Wilcoxon with ties or zeros uses the exact sign-flip distribution -----------------------------------------

def _sign_flip_p(d):
    d = np.asarray(d, dtype=float)
    d = d[d != 0]
    ranks = stats.rankdata(np.abs(d))
    observed, total, hits = ranks[d > 0].sum(), ranks.sum(), 0
    for signs in itertools.product((0, 1), repeat=len(d)):
        hits += abs(ranks[np.array(signs, bool)].sum() - total/2) >= abs(observed - total/2) - 1e-12
    return hits/2**len(d)


def test_m2_ties_and_zeros_use_the_exact_sign_flip_p_value():
    ties = np.array([0.2, 0.2, 0.2, 0.1, 0.1, 0.3, 0.3, -0.1, 0.4, 0.4, -0.2, 0.5])
    result = st.wilcoxon_signed_rank(ties, np.zeros(12))
    assert result['p_method'] == 'exact_sign_flip' and result['p_value'] == pytest.approx(_sign_flip_p(ties))
    zeros = ties.copy()
    zeros[0] = 0.0
    assert st.wilcoxon_signed_rank(zeros, np.zeros(12))['p_value'] == pytest.approx(_sign_flip_p(zeros))
    clean = np.array([0.31, -0.12, 0.45, 0.22, 0.05, 0.61, 0.18, -0.07, 0.39, 0.27, 0.11, 0.52])
    plain = st.wilcoxon_signed_rank(clean, np.zeros(12))
    assert plain['p_method'] == 'exact' and plain['p_value'] == pytest.approx(stats.wilcoxon(clean,
                                                                                              method='exact').pvalue)


# --- m3: confirmatory Friedman p by within-block permutation -------------------------------------------------------

def test_m3_the_confirmatory_friedman_p_is_a_permutation_p():
    _, report = _analysis()
    row = next(r for r in report['test_families']['omnibus'] if r['endpoint'] == 'flexibility')
    assert row['p_method'] == 'within_block_permutation' and row['permutations'] == _protocol().permutations
    matrix = np.array([[0.1*(i + 1) + NOISE[k] for i in range(3)] for k in range(len(SEEDS))])
    assert row['p_value'] == pytest.approx(st.friedman_permutation_p(
        matrix, permutations=_protocol().permutations, seed=_protocol().permutation_seed))
    assert row['p_value_asymptotic'] == pytest.approx(stats.friedmanchisquare(*matrix.T).pvalue)
    assert fa.FrozenProtocol.default().permutations >= 20000


# --- m4 / m5 / m6 / m7: effect-size convention, dead code, seed alignment, exploratory leader ----------------------

def test_m4_mann_whitney_rank_biserial_has_the_cliffs_sign():
    a, b = np.array([3.0, 4, 5, 6]), np.array([1.0, 2, 3, 4])
    result = st.mann_whitney_u(a, b)
    assert result['rank_biserial'] == pytest.approx(st.cliffs_delta(a, b)) and result['rank_biserial'] > 0
    assert st.rank_biserial_from_mwu(16, 4, 4) == pytest.approx(1.0)


def test_m5_the_unused_rank_biserial_from_wilcoxon_is_removed():
    assert not hasattr(st, 'rank_biserial_from_wilcoxon')


def test_m6_pairwise_wilcoxon_aligns_by_seed_and_applies_holm():
    a = {1001: 0.5, 1002: 0.1, 1003: 0.3, 1004: 0.7, 1005: 0.2, 1006: 0.9}
    b = {1006: 0.8, 1005: 0.25, 1004: 0.6, 1003: 0.2, 1002: 0.15, 1001: 0.3}   # other order, same seeds
    c = {seed: value - 0.4 for seed, value in a.items()}
    rows = st.pairwise_wilcoxon({'A': a, 'B': b, 'C': c})
    aligned = st.wilcoxon_signed_rank([a[s] for s in sorted(a)], [b[s] for s in sorted(a)])
    first = rows[0]
    assert (first['algorithm_a'], first['algorithm_b']) == ('A', 'B')
    assert first['p_value'] == pytest.approx(aligned['p_value'])
    assert first['rank_biserial'] == pytest.approx(aligned['rank_biserial'])
    assert [r['p_holm'] for r in rows] == pytest.approx(st.holm_correction([r['p_value'] for r in rows]))
    with pytest.raises(TypeError):
        st.pairwise_wilcoxon({'A': [0.1, 0.2], 'B': [0.2, 0.3]})
    with pytest.raises(ValueError, match='seed'):
        st.pairwise_wilcoxon({'A': a, 'B': {1001: 0.1}})


def test_m6_the_complementary_battery_applies_holm_to_each_pairwise_test():
    groups = {'A': [0.1, 0.2, 0.3, 0.4], 'B': [0.5, 0.6, 0.7, 0.8], 'C': [0.2, 0.25, 0.35, 0.3]}
    battery = st.run_oe_battery(groups, complementary=True, expected_n_seeds=4)
    for test in ('mann_whitney', 'brunner_munzel'):
        rows = battery['complementary'][test]
        assert [r['p_holm'] for r in rows] == pytest.approx(st.holm_correction([r['p_value'] for r in rows]))


def test_m7_the_independent_view_names_an_exploratory_leader():
    _, report = _analysis()
    independent = report['battery'][0]['independent_view']
    assert 'exploratory_leader' in independent and 'winner' not in independent


# --- m8: one statistical truth --------------------------------------------------------------------------------------

def test_m8_the_second_statistical_truth_is_retired():
    assert not (REPO/'scripts/run_madrl_nonparametric_battery.py').exists()


# --- m9: algorithm lists come from the campaign configuration -------------------------------------------------------

def test_m9_algorithm_lists_read_the_configured_campaign():
    configured = tuple(yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
                       ['algorithms'])
    from uc3m.multicriteria import criteria, scenarios
    assert tuple(scenarios.DEFAULT_PROTOCOL.algorithms) == configured
    assert tuple(criteria.ALGORITHMS) == configured
    # tools/eval/hypothesis.py and objective_analysis.py (v4 channel) were deleted on 2026-12-06.
    assert not (REPO/'tools/eval/hypothesis.py').exists() and not (REPO/'tools/eval/objective_analysis.py').exists()


# --- m10 / m11: AHP and TOPSIS --------------------------------------------------------------------------------------

def test_m10_the_ahp_matrix_reproduces_the_nominal_weights_and_refuses_inconsistency():
    from uc3m.multicriteria import ahp, criteria
    weights = ahp.ahp_priority_weights()['weights']
    nominal = {'C1': 0.25, 'C2': 0.25, 'C3': 0.15, 'C4': 0.10, 'C5': 0.10, 'C6': 0.15}
    assert weights == pytest.approx(nominal, abs=1e-9)
    assert ahp.default_weights_or_ahp() == pytest.approx(nominal, abs=1e-9)
    inconsistent = np.ones((6, 6))
    inconsistent[0, 1:] = 9.0
    inconsistent[1:, 0] = 1/9.0
    inconsistent[1, 2], inconsistent[2, 1] = 1/9.0, 9.0
    inconsistent[2, 3], inconsistent[3, 2] = 1/9.0, 9.0
    inconsistent[1, 3], inconsistent[3, 1] = 9.0, 1/9.0
    with pytest.raises(ValueError, match='CR'):
        ahp.default_weights_or_ahp(pairwise=inconsistent)
    assert all(spec.unit != 'EUR' for spec in criteria.CRITERION_SPECS.values())


def test_m11_topsis_shifts_columns_with_negative_values_before_vector_normalization():
    from uc3m.multicriteria.topsis import topsis_rank
    matrix = {'A': {'G': -0.3, 'H': 1.0}, 'B': {'G': 0.1, 'H': 2.0}, 'C': {'G': 0.2, 'H': 1.5}}
    result = topsis_rank(matrix, weights={'G': 0.5, 'H': 0.5}, criteria_kind={'G': 'benefit', 'H': 'benefit'})
    assert (result['normalized'].to_numpy() >= 0).all()
    shifted = {name: {'G': row['G'] + 0.3, 'H': row['H']} for name, row in matrix.items()}
    reference = topsis_rank(shifted, weights={'G': 0.5, 'H': 0.5}, criteria_kind={'G': 'benefit', 'H': 'benefit'})
    assert result['closeness'] == pytest.approx(reference['closeness'])


# --- m12: Figure 4 reads model_selection.json -----------------------------------------------------------------------

def test_m12_figure_4_reads_the_selection_instead_of_recomputing():
    notebook = json.loads((REPO/'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb').read_text(encoding='utf-8'))
    code = [''.join(c['source']) for c in notebook['cells'] if c['cell_type'] == 'code']
    figure = next(c for c in code if c.startswith('# ── 9b.2  Figura 4'))
    helper = next(c for c in code if 'def figure_hypervolume_topsis' in c)
    assert 'model_selection.json' in figure
    body = helper.split('def figure_hypervolume_topsis', 1)[1].split('\ndef ', 1)[0]
    assert 'hypervolume_of_means' in body and 'hypervolume_ci95' in body and 'hypervolume([' not in body


# --- m13: delivery statistics never use a default protocol ----------------------------------------------------------

def test_m13_delivery_seed_rows_without_a_registered_analysis_fail_closed(tmp_path):
    from tests.fresh_training.test_security_and_acceptance import CAMPAIGN_ID, _campaign, _passed_gate
    from uc3m.application.evaluation.fresh_delivery import build_fresh_delivery
    rows = [{'campaign_id': CAMPAIGN_ID, 'algorithm': 'HAPPO', 'scenario': 'E1', 'seed': 1001, 'split': 'validation_2024',
             'endpoint': 'flexibility', 'value': 0.1, 'kpi_report_sha256': 'c'*64}]
    with pytest.raises(ValueError, match='registered analysis'):
        build_fresh_delivery(_campaign(tmp_path), tmp_path/'delivery', gate_report=_passed_gate(tmp_path),
                             seed_rows=rows)


# --- m16: bill gain on the controllable part ------------------------------------------------------------------------

def test_m16_the_bill_gain_excludes_the_fixed_charge_from_its_denominator():
    from datetime import datetime, timedelta
    stamps = tuple((datetime(2024, 1, 1) + timedelta(hours=h)).isoformat() for h in range(24))

    def trace(level):
        return kc.PhysicalTrace(stamps, 3600, ('Building_1',), {'Building_1': {'net_power': (level,)*24}},
                                {'price': (0.1,)*24, 'carbon_intensity': (0.5,)*24},
                                {'net_power': 'kW', 'price': 'USD/kWh', 'carbon_intensity': 'kgCO2/kWh'},
                                'USD', 'fixture', 'a'*64)

    control, baseline = trace(1.0), trace(2.0)
    bills = {id(control): 150.0, id(baseline): 200.0}
    measures = {'bill_cost': lambda t: bills[id(t)], 'bill_energy_cost': lambda t: bills[id(t)] - 60.0,
                'bill_demand_charge': lambda t: 10.0, 'bill_fixed_charge': lambda t: 50.0,
                'price_signal_deviation': lambda t: None}
    catalog = kc.load_kpi_catalog(REPO/'configs/evaluation/kpis.yaml')
    report = kc.compute_fresh_kpis(control, baseline, catalog, extra_measures=measures)
    entry = report.values['bill_cost_total']
    assert entry['value'] == 150.0 and entry['fixed_charge'] == {'value': 50.0, 'baseline': 50.0}
    assert entry['gain'] == pytest.approx((200.0 - 150.0)/(200.0 - 50.0))
    assert entry['gain_basis'] == 'controllable_energy_plus_demand'
    assert report.axis_gains['energy_cost'] == pytest.approx(1/3)


def test_m16_the_bill_measures_report_the_fixed_charge_separately():
    from uc3m.application.evaluation.bill_cost import BillRate, bill_measures
    assert 'bill_fixed_charge' in bill_measures({(1, 2024, 1): BillRate('BT5B', 0.1, 5.0, 3.0)})


# --- I8 / m15: the methodology states the power and the role of normality -----------------------------------------

def test_i8_m15_chapter_3_states_power_and_non_parametric_by_design():
    text = (REPO/'docs/chapters/cap3.md').read_text(encoding='utf-8')
    section = text.split('## 3.5 Técnicas e instrumentos', 1)[1].split('## 3.6', 1)[0]
    for figure in ('0,67', '0,28', '0,95', '0,68', 'α/9', 'power_coverage_n12.py'):   # recomputed, 100 000 reps
        assert figure in section, figure
    assert 'Shapiro' in section and 'informativ' in section
    assert 'justificadas por rechazo de normalidad' not in section
