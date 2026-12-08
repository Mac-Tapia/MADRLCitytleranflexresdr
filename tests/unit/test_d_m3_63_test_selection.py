"""SPEC-015 D-M3-63 (owner 2026-12-08: «primero las pruebas de normalidad; si no se cumplen, las no paramétricas»).

Each comparison checks its assumptions first: Shapiro-Wilk on the residuals of the seeds x algorithms model and on
every paired difference, and Mauchly's sphericity. Normal data take the repeated-measures ANOVA (Greenhouse-Geisser)
and the paired / one-sample t test; otherwise Friedman and Wilcoxon. Holm applies within each family either way.
"""
import numpy as np

from uc3m.application.evaluation import fresh_analysis as fa


def _normal_matrix(seed=1, n=12):
    rng = np.random.default_rng(seed)
    base = rng.normal(0.0, 1.0, size=(n, 1))
    return base + np.array([0.0, 0.4, 0.9]) + rng.normal(0.0, 0.2, size=(n, 3))


def _skewed_matrix(seed=2, n=12):
    rng = np.random.default_rng(seed)
    x = rng.normal(0.0, 0.05, size=(n, 3))
    x[0, 2] += 8.0          # one extreme seed: the paired differences are far from normal
    x[1, 1] -= 6.0
    return x


def test_normal_data_take_the_parametric_path():
    matrix = _normal_matrix()
    checks = fa.assumptions(matrix, 0.05)
    assert checks['parametric'] is True and checks['residuals']['normal'] is True
    anova = fa._rm_anova(matrix, checks['sphericity'])
    assert anova['p_value'] < 0.05 and 0 < anova['epsilon_gg'] <= 1.0 and 0 < anova['partial_eta_squared'] < 1
    paired = fa._paired_by_assumption(matrix[:, 2], matrix[:, 0], 0.05)
    assert paired['test'] == 'paired_t' and paired['favourable'] is True and paired['cohen_dz'] > 0
    assert paired['rank_biserial'] is not None and paired['wilcoxon_p_value'] is not None   # always reported


def test_non_normal_data_take_the_nonparametric_path():
    matrix = _skewed_matrix()
    checks = fa.assumptions(matrix, 0.05)
    assert checks['parametric'] is False
    paired = fa._paired_by_assumption(matrix[:, 2], matrix[:, 0], 0.05)
    assert paired['test'] == 'wilcoxon_signed_rank' and paired['normality_of_difference']['normal'] is False


def test_mauchly_is_defined_for_three_algorithms():
    result = fa.mauchly(_normal_matrix(seed=5))
    assert result['testable'] is True and 0.0 <= result['p_value'] <= 1.0 and 0.5 <= result['epsilon_gg'] <= 1.0


def test_c1_direction_follows_the_test_used():
    from uc3m.application.evaluation.thesis_results import _c1
    rows = [{'algorithm': 'MAAC', 'test': 'paired_t', 'p_value': 0.001, 'p_holm': 0.003, 'favourable': True,
             'rank_biserial': -0.1, 'mean_difference': 0.2},
            {'algorithm': 'HAPPO', 'test': 'wilcoxon_signed_rank', 'p_value': 0.001, 'p_holm': 0.003,
             'favourable': False, 'rank_biserial': -0.8}]
    result = _c1(rows, 0.05)
    assert result['met'] is True and result['algorithms'] == ['MAAC']
    assert result['significant_unfavourable'] == ['HAPPO']


def test_a_service_gate_that_excludes_every_madrl_gives_an_explicit_record():
    """SPEC-015 D-M3-64 (owner 2026-12-08): no winner, recorded with its reason, instead of a ValueError."""
    from uc3m.application.evaluation.model_selection import select_best_model
    excluded = {'HAPPO': 'discomfort', 'MATD3': 'ev departures', 'MAAC': 'discomfort'}
    result = select_best_model({'campaign_complete': True, 'algorithms': {}, 'excluded_by_service_gate': excluded,
                                'service_gate_status': 'checked'})
    assert result['winner'] is None and result['reason'] == 'all_excluded_by_service_gate'
    assert result['excluded_by_service_gate'] == excluded and result['superiority_claim'] is False
