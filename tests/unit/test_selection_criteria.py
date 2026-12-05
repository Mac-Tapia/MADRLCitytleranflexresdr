"""SPEC-015 D-M3-50 and P-M3-50: performance first, then TOPSIS over convergence, stability, compute and service."""
import json

import pytest

from uc3m.application.evaluation import selection_criteria as sc
from uc3m.application.evaluation.model_selection import select_best_model


def test_convergence_counts_episodes_to_95_percent_of_the_progress():
    assert sc.convergence_episode([0, 5, 9, 10, 10, 10, 10, 10, 10, 10]) == 4
    assert sc.convergence_episode([-10, -2, -1, -1, -1, -1, -1, -1, -1, -1]) == 3
    assert sc.convergence_episode([5, 4, 3, 2]) == 4                     # never improves: whole budget
    assert sc.convergence_episode([0, float('nan'), 1]) is None


def test_stability_iqr_and_service_shortfall():
    assert sc.interquartile_range([1, 2, 3, 4, 5]) == pytest.approx(2.0)
    assert sc.interquartile_range([7.0]) == 0.0
    assert sc.service_shortfall({'discomfort_hot_proportion': 0.1, 'ev_departure_success_rate': 0.9}) == \
        pytest.approx(0.1)
    assert sc.service_shortfall({'discomfort_hot_proportion': None, 'ev_departure_success_rate': 0.8}) == \
        pytest.approx(0.2)
    assert sc.service_shortfall({}) is None
    report = {'service_gate': {'checks': {'discomfort_hot_proportion': {'value': 0.05},
                                          'ev_departure_success_rate': {'value': 1.0}}}}
    assert sc.service_of_report(report) == {'discomfort_hot_proportion': 0.05, 'ev_departure_success_rate': 1.0}


def test_train_rewards_keep_only_training_episodes():
    evidence = {'supervision': {'episode_kpis': [
        {'training_phase': 'warmup', 'reward_terms_mean': {'total': -9.0}},
        {'training_phase': 'train', 'reward_terms_mean': {'total': -3.0}},
        {'training_phase': 'train', 'evaluation': True, 'reward_terms_mean': {'total': 0.0}},
        {'training_phase': 'train', 'reward_terms_mean': {'total': -1.0}}]}}
    assert sc.train_rewards(evidence) == [-3.0, -1.0]


def test_topsis_prefers_the_alternative_closest_to_the_ideal():
    matrix = {'A': {c: 1.0 for c in sc.CRITERIA}, 'B': {c: 2.0 for c in sc.CRITERIA},
              'C': {'convergence_episodes': 1.0, 'stability_dispersion': 2.0, 'compute_hours': 1.0,
                    'service_violation': 2.0}}
    closeness = sc.topsis(matrix)
    assert closeness['A'] == pytest.approx(1.0) and closeness['B'] == pytest.approx(0.0)
    assert 0.0 < closeness['C'] < 1.0
    assert sc.topsis({'A': {c: 1.0 for c in sc.CRITERIA}, 'B': {c: 1.0 for c in sc.CRITERIA}}) == {'A': 0.5, 'B': 0.5}


def _evaluation(criteria=None, ci_low=0.70):
    algorithms = {
        'HAPPO': {'hypervolume_of_means': 0.80, 'hypervolume_bootstrap_se': 0.02, 'hypervolume_ci95': [ci_low, 0.9],
                  'n_seeds': 12},
        'MATD3': {'hypervolume_of_means': 0.75, 'hypervolume_bootstrap_se': 0.03, 'hypervolume_ci95': [0.6, 0.85],
                  'n_seeds': 12},
        'MAAC': {'hypervolume_of_means': 0.50, 'hypervolume_bootstrap_se': 0.03, 'hypervolume_ci95': [0.4, 0.6],
                 'n_seeds': 12}}
    for name, values in (criteria or {}).items():
        algorithms[name]['criteria'] = values
    return {'campaign_complete': True, 'algorithms': algorithms,
            'inference': {'omnibus_p_holm': 0.4, 'posthoc_significant': False, 'winner': None}}


FAST = {'convergence_episodes': 20.0, 'stability_dispersion': 0.01, 'compute_hours': 2.0, 'service_violation': 0.0}
SLOW = {'convergence_episodes': 80.0, 'stability_dispersion': 0.05, 'compute_hours': 6.0, 'service_violation': 0.02}


def test_topsis_decides_only_among_the_performance_tied():
    result = select_best_model(_evaluation({'HAPPO': SLOW, 'MATD3': FAST, 'MAAC': FAST}))
    assert result['multicriteria']['performance_tied'] == ['HAPPO', 'MATD3']      # MAAC is outside the interval
    assert result['winner'] == 'MATD3' and result['winner_basis'] == 'descriptive_multicriteria'
    assert result['best_algorithm'] == 'HAPPO' and result['superiority_claim'] is False


def test_no_tie_or_missing_criteria_keep_the_hypervolume_rule():
    no_tie = select_best_model(_evaluation({'HAPPO': SLOW, 'MATD3': FAST}, ci_low=0.78))
    assert no_tie['winner'] == 'HAPPO' and no_tie['multicriteria']['status'] == 'no_tie'
    missing = select_best_model(_evaluation({'HAPPO': SLOW}))
    assert missing['winner'] == 'HAPPO' and missing['multicriteria']['status'] == 'criteria_missing:MATD3'
    assert missing['winner_basis'] == 'descriptive_hypervolume'


def test_inferential_winner_is_never_overridden_by_the_criteria():
    evaluation = _evaluation({'HAPPO': SLOW, 'MATD3': FAST})
    evaluation['inference'] = {'omnibus_p_holm': 0.01, 'posthoc_significant': True, 'winner': 'HAPPO'}
    result = select_best_model(evaluation)
    assert result['winner'] == 'HAPPO' and result['winner_basis'] == 'inferential'
    assert result['multicriteria']['winner'] == 'MATD3'                      # recorded, not applied


def test_wall_clock_sums_over_resumes_and_flags_a_cut_segment(tmp_path):
    from uc3m.adapters.algorithms.native_entrypoint import record_segment_duration
    starts = tmp_path/'segments.jsonl'
    starts.write_text(json.dumps({'started_at': 'a', 'resumed_from_episode': None}) + '\n', encoding='utf-8')
    first = record_segment_duration(tmp_path, 'a', 3600.0, 0)
    assert first == {'train_wall_clock_s': 3600.0, 'train_segments_started': 1, 'train_segments_timed': 1,
                     'train_segments_unreadable': 0, 'train_wall_clock_complete': True}
    with open(starts, 'a', encoding='utf-8') as handle:                       # a segment cut by the host ...
        handle.write(json.dumps({'started_at': 'b', 'resumed_from_episode': 4}) + '\n')
        handle.write(json.dumps({'started_at': 'c', 'resumed_from_episode': 4}) + '\n')
    last = record_segment_duration(tmp_path, 'c', 1800.0, 0)                  # ... and its relaunch
    assert last['train_wall_clock_s'] == pytest.approx(5400.0)
    assert last['train_wall_clock_complete'] is False and last['train_segments_started'] == 3


# --- audit 2026-12-05 ----------------------------------------------------------------------------------------------

def test_a_cut_duration_line_is_an_untimed_segment_not_a_crash(tmp_path):
    from uc3m.adapters.algorithms.native_entrypoint import SEGMENT_DURATIONS, record_segment_duration
    (tmp_path/'segments.jsonl').write_text('{"started_at": "a"}\n{"started_at": "b"}\n', encoding='utf-8')
    (tmp_path/SEGMENT_DURATIONS).write_text('{"started_at": "a", "wall_cl', encoding='utf-8')   # cut mid-write
    result = record_segment_duration(tmp_path, 'b', 60.0, 0)
    assert result['train_wall_clock_s'] == pytest.approx(60.0) and result['train_segments_unreadable'] == 1
    assert result['train_wall_clock_complete'] is False


def test_the_best_is_always_tied_even_outside_its_own_interval():
    from uc3m.application.evaluation.model_selection import performance_tied
    ranked = [('A', {'hypervolume_of_means': 0.5, 'hypervolume_ci95': [0.55, 0.7]}),
              ('B', {'hypervolume_of_means': 0.4, 'hypervolume_ci95': [0.3, 0.5]})]
    assert performance_tied(ranked) == ['A']
    with pytest.raises(ValueError):
        performance_tied([('A', {'hypervolume_of_means': 0.5, 'hypervolume_ci95': [0.7, 0.4]})])


def test_service_without_any_measure_is_missing_not_the_best_value(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from uc3m.application.evaluation import results_catalog
    attempts = [SimpleNamespace(attempt_root=tmp_path, algorithm='HAPPO', scenario=s) for s in ('E1', 'E2')]
    (tmp_path/'learning_evidence.json').write_text('{not json', encoding='utf-8')      # corrupt: no criterion
    report = {'service_gate': {'checks': {'discomfort_hot_proportion': {'value': None},
                                          'ev_departure_success_rate': {'value': None}}}}
    monkeypatch.setattr(results_catalog, 'read_evaluation_report', lambda *a, **k: (report,))
    criteria = sc.attempt_criteria(attempts, 'validation_2024')['HAPPO']
    assert criteria['service_violation'] is None and criteria['convergence_episodes'] is None
