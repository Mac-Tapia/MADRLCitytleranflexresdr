"""T8: hyperparameters are selected on fresh validation only, with the same budget for every algorithm.

The protocol comes from the real campaign DAG; validation rows are synthetic,
with known answers, because selection is a pure decision over them.
"""
import hashlib
import itertools
import json
from pathlib import Path

import pytest

from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training.fresh_tuning import (SelectionBlocked, build_weight_sensitivity, protocol_from_dag,
                                                    select_hyperparameters, validation_row)

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN_ID = 'fresh_iquitos_20261105_v5'


@pytest.fixture(scope='module')
def dag():
    return fc.build_dag(fc.load_campaign_config(REPO/'configs/experiments/iquitos.yaml', REPO), REPO)


@pytest.fixture(scope='module')
def protocol(dag):
    return protocol_from_dag(dag, CAMPAIGN_ID)


def _labels(protocol, algorithm):
    """The algorithm's candidate labels of the shared grid, by grid order (SPEC-015 D-M3-24: each algorithm searches
    its own subset, e.g. c5..c12, so the labels come from the protocol, never c1..c8 by name)."""
    return sorted({c for c, _, _ in protocol.expected[algorithm]}, key=lambda c: int(c[1:]))


def _report(gains, balanced=True, service=True):
    return {'trace_hash': 'a'*64, 'baseline_trace_hash': 'b'*64, 'axis_gains': dict(gains),
            'balance_checks': {'energy': {'passed': balanced}}, 'service_gate': {'passed': service}}


def test_a_candidate_worse_than_the_rbc_on_comfort_or_ev_service_is_infeasible():
    # SPEC-015 D-M3-23 (owner 2026-12-02): with the air conditioning an action, a policy that leaves buildings hot or
    # vehicles uncharged gains CO2 and cost; it is never selected.
    from uc3m.application.evaluation.frozen_evaluation import service_gate
    from uc3m.application.training.fresh_tuning import _feasible
    rbc = {'service': {'discomfort_hot_proportion': 0.01, 'ev_departure_success_rate': 0.95}}
    assert service_gate({'service': {'discomfort_hot_proportion': 0.01, 'ev_departure_success_rate': 0.97}},
                        rbc)['passed']
    hot = service_gate({'service': {'discomfort_hot_proportion': 0.30, 'ev_departure_success_rate': 0.97}}, rbc)
    unserved = service_gate({'service': {'discomfort_hot_proportion': 0.0, 'ev_departure_success_rate': 0.50}}, rbc)
    assert not hot['passed'] and not unserved['passed']
    assert service_gate({'service': {}}, {'service': {}})['passed']      # not applicable in either run
    row = {'training_complete': True, 'energy_balance_passed': True, 'service_feasible': False,
           'axis_gains': {'flexibility': 0.5, 'co2_emissions': 0.5, 'energy_cost': 0.5}}
    assert not _feasible(row) and _feasible(dict(row, service_feasible=True))


def _rows(protocol, algorithm, score_of, *, feasible=lambda c: True, split='validation_2024'):
    rows = []
    for candidate, scenario, seed in sorted(protocol.expected[algorithm]):
        gain = score_of(candidate, seed)
        treatment = protocol.treatments[(algorithm, candidate, scenario, seed)]
        rows.append(validation_row(treatment, {'training_complete': feasible(candidate), 'reasons': []},
                                   _report({'flexibility': gain, 'co2_emissions': gain, 'energy_cost': gain}),
                                   evaluation_manifest_sha256=hashlib.sha256(f'{candidate}{scenario}{seed}'.encode()).hexdigest(),
                                   split=split, campaign_id=CAMPAIGN_ID))
    return rows


def test_equal_hpo_budget_across_algorithms(dag, protocol):
    hpo = [t for t in dag.treatments if t.stage == 'hpo']
    grid = set(dag.candidates)                         # the shared grid
    algorithms = tuple(dag.config['algorithms'])
    assert algorithms == ('HAPPO', 'MATD3', 'MAAC')     # SPEC-015 D-M3-26
    for algorithm in algorithms:
        rows = [t for t in hpo if t.algorithm == algorithm]
        # Every distinct configuration gets the same 3 scenarios x 3 development seeds x 20 x 8760 steps (D-M3-17).
        per_candidate = {}
        for t in rows:
            per_candidate.setdefault(t.candidate, []).append(t.episodes*t.episode_time_steps)
        assert {len(v) for v in per_candidate.values()} == {9}
        assert {sum(v) for v in per_candidate.values()} == {9*20*8760}
        # Every grid point the algorithm searches is covered; a collapsed point is a native clamp, not a skip.
        # SPEC-015 D-M3-24: each algorithm searches the 8 points of the shared grid with its own learning rates.
        from uc3m.application.training.fresh_campaign import algorithm_candidates
        searched = set(algorithm_candidates(algorithm, {c: dag.candidates[c] for c in grid},
                                            dag.config['_algorithm_config']))
        collapsed = dag.collapsed_candidates['hpo'][algorithm]
        assert set(itertools.chain.from_iterable(collapsed.values())) == searched
        assert len(searched) == 8 and searched <= grid and searched == set(_labels(protocol, algorithm))
        assert protocol.equivalents[algorithm] == collapsed
    # Native capacity (no rnn_hidden_dim clamp): no configuration collapses. The 3 MADRL keep 8 distinct
    # configurations: 216 treatments in total, planned for hpo (only the promoted ones train, factura_v16).
    for algorithm in algorithms:
        assert all(len(group) == 1 for group in dag.collapsed_candidates['hpo'][algorithm].values()), algorithm
    assert len(hpo) == len(algorithms)*8*9 == dag.budget()['hpo']['grid_treatments'] == 216


def test_only_new_validation_can_select(protocol):
    good = _rows(protocol, 'MATD3', lambda c, s: 0.1)
    freeze = select_hyperparameters(good, protocol)
    assert freeze.campaign_id == CAMPAIGN_ID and freeze.algorithm == 'MATD3'
    for split in ('train_2023', 'test_2025'):
        with pytest.raises(PermissionError):
            select_hyperparameters(_rows(protocol, 'MATD3', lambda c, s: 0.1, split=split), protocol)
    foreign = [dict(row, campaign_id='iquitos_v4_multiseed') for row in good]
    with pytest.raises(PermissionError):
        select_hyperparameters(foreign, protocol)


def test_no_test_or_historical_score_in_selection(protocol):
    rows = _rows(protocol, 'HAPPO', lambda c, s: 0.1)
    with pytest.raises(ValueError):           # rows are strict: no extra score can steer the choice
        select_hyperparameters([dict(rows[0], test_score=9.0)] + rows[1:], protocol)
    with pytest.raises(ValueError):
        select_hyperparameters([dict(rows[0], historical_rank=1)] + rows[1:], protocol)
    # The choice depends only on validation gains, with equal 1/3 weights and the declared tie-breaks.
    labels = _labels(protocol, 'HAPPO')
    sixth = labels[5]
    best = select_hyperparameters(_rows(protocol, 'HAPPO', lambda c, s: 0.5 if c == sixth else 0.1), protocol)
    assert best.hyperparameters == protocol.hyperparameters[('HAPPO', sixth)]
    # The last resort is the lexicographic candidate id (fresh_tuning), not the grid order: with HAPPO's labels
    # c5..c12 (D-M3-24) it is 'c10'.
    noisy = {901: 0.0, 902: 0.4, 903: 0.2}
    smallest = min(labels)
    assert smallest == 'c10'
    tied = select_hyperparameters(_rows(protocol, 'HAPPO', lambda c, s: noisy[s] if c == smallest else 0.2), protocol)
    assert tied.hyperparameters == protocol.hyperparameters[('HAPPO', min(set(labels) - {smallest}))]  # lower variance
    flat = select_hyperparameters(_rows(protocol, 'HAPPO', lambda c, s: 0.2), protocol)
    assert flat.hyperparameters == protocol.hyperparameters[('HAPPO', smallest)]   # lexicographic last resort
    assert json.loads(flat.reason)['rule_weights'] == [1/3, 1/3, 1/3]


def test_without_a_feasible_candidate_the_best_continues_marked_infeasible(protocol):
    """SPEC-015 D-M3-73: factura_v30 stopped two chains because no candidate passed the service gate."""
    labels = _labels(protocol, 'MAAC')
    rows = _rows(protocol, 'MAAC', lambda c, s: 0.9 if c == labels[3] else 0.1, feasible=lambda c: False)
    for row in rows:
        row['service_feasible'] = False
        row['training_complete'] = row['energy_balance_passed'] = True
    reason = json.loads(select_hyperparameters(rows, protocol).reason)
    assert reason['chosen'] == labels[3] and reason['infeasible'] == sorted(labels)
    # A candidate with a run inside the gate goes before a better score with none.
    next(r for r in rows if r['candidate'] == labels[0])['service_feasible'] = True
    assert json.loads(select_hyperparameters(rows, protocol).reason)['chosen'] == labels[0]


def test_no_valid_candidate_blocks_selection(protocol):
    last = _labels(protocol, 'MAAC')[-1]
    only_one = _rows(protocol, 'MAAC', lambda c, s: 0.9 if c == last else 0.1, feasible=lambda c: c != last)
    assert select_hyperparameters(only_one, protocol).hyperparameters != protocol.hyperparameters[('MAAC', last)]
    with pytest.raises(SelectionBlocked):     # a missing treatment is not a smaller grid
        select_hyperparameters(_rows(protocol, 'MAAC', lambda c, s: 0.1)[1:], protocol)
    unbalanced = _rows(protocol, 'MAAC', lambda c, s: 0.1)
    unbalanced = [dict(r, energy_balance_passed=False) for r in unbalanced]
    with pytest.raises(SelectionBlocked):
        select_hyperparameters(unbalanced, protocol)


def test_weight_extremes_preserve_cyclic_order(dag):
    rows = build_weight_sensitivity(dag)
    # 3 algorithms (D-M3-26) x 3 scenarios x 3 seeds x 2 dominance extremes.
    assert len(rows) == len(dag.config['algorithms'])*3*3*2 == dag.budget()['sensitivity']['treatments'] == 54
    assert {r['seed'] for r in rows} == {1001, 1002, 1003}
    assert {r['episodes'] for r in rows} == {20} and {r['requires'][0] for r in rows} == {'configuration_freeze'}   # D-M3-17
    base = {'E1': (0.60, 0.15, 0.25), 'E2': (0.25, 0.60, 0.15), 'E3': (0.15, 0.25, 0.60)}
    expected = {0.55: (0.55, 0.28125, 0.16875), 0.65: (0.65, 0.21875, 0.13125)}
    for row in rows:
        b, w = base[row['scenario']], row['weights']
        order = sorted(range(3), key=lambda i: -b[i])          # dominant, secondary, residual
        assert sorted(range(3), key=lambda i: -w[i]) == order
        p = round(w[order[0]], 2)
        assert tuple(round(w[i], 5) for i in order) == expected[p] and abs(sum(w) - 1) < 1e-12


def test_pilot_not_counted_as_confirmation(dag, protocol):
    pilot = [t for t in dag.treatments if t.stage == 'pilot']
    confirm = [t for t in dag.treatments if t.stage == 'confirm']
    assert pilot and confirm and not {t.treatment_id for t in pilot} & {t.treatment_id for t in confirm}
    assert max(t.episodes for t in pilot) < min(t.episodes for t in confirm)
    rows = _rows(protocol, 'MATD3', lambda c, s: 0.1)
    with pytest.raises(PermissionError):       # pilot rows never enter HPO selection
        select_hyperparameters([dict(r, stage='pilot') for r in rows], protocol)


def test_the_service_gate_compares_with_the_no_control_run_and_checks_served_sessions():
    """SPEC-015 D-M3-64 (owner 2026-12-08): reference no_storage_reference and the served share of EV sessions."""
    from uc3m.application.evaluation.frozen_evaluation import service_gate
    reference = {'service': {'discomfort_hot_proportion': 0.10, 'ev_departure_success_rate': 0.9,
                             'ev_served_ratio': 0.95}}
    good = {'service': {'discomfort_hot_proportion': 0.10, 'ev_departure_success_rate': 0.9, 'ev_served_ratio': 0.95}}
    starved = {'service': {'discomfort_hot_proportion': 0.10, 'ev_departure_success_rate': 0.9,
                           'ev_served_ratio': 0.60}}
    assert service_gate(good, reference)['passed'] is True
    gate = service_gate(starved, reference)
    assert gate['passed'] is False and gate['checks']['ev_served_ratio']['passed'] is False
    assert gate['reference'] == 'no_storage_reference'
