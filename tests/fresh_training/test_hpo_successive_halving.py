"""factura_v16: the HPO runs by successive halving and each attempt reserves what its own run needs.

hpo_screen trains every grid candidate 3 episodes; the selection score on validation_2024 promotes the best
ceil(n/3) of each algorithm (Jamieson and Talwalkar 2016; Li et al. 2018, Hyperband; Li et al. 2020, ASHA),
which train the hpo stage from zero, where the configuration is frozen as before. The promotion is
published once with its hash and only its candidates train, are evaluated and are selected.
"""
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training.fresh_tuning import (SelectionBlocked, promote_candidates, protocol_from_dag,
                                                    validation_row)
from uc3m.application.training.phases import (CUDA_CONTEXT_GIB, device_vram, pool_execution, requirement_for_run,
                                              run_phases, group_by_phase, worker_limit)

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
CAMPAIGN_ID = 'fresh_iquitos_20261129_test_v16'


@pytest.fixture(scope='module')
def dag():
    return fc.build_dag(fc.load_campaign_config(CONFIG, REPO), REPO)


def _rows(protocol, algorithm, score_of, *, feasible=lambda c: True):
    rows = []
    for candidate, scenario, seed in sorted(protocol.expected[algorithm]):
        gain = score_of(candidate)
        treatment = protocol.treatments[(algorithm, candidate, scenario, seed)]
        rows.append(validation_row(treatment, {'training_complete': feasible(candidate), 'reasons': []},
                                   {'trace_hash': 'a'*64, 'baseline_trace_hash': 'b'*64,
                                    'axis_gains': {'flexibility': gain, 'co2_emissions': gain, 'energy_cost': gain},
                                    'balance_checks': {'energy': {'passed': True}},
                                    'service_gate': {'passed': True}},
                                   evaluation_manifest_sha256=hashlib.sha256(
                                       f'{candidate}{scenario}{seed}'.encode()).hexdigest(),
                                   split='validation_2024', campaign_id=CAMPAIGN_ID))
    return rows


# --- the plan -------------------------------------------------------------------------------------

def test_the_screen_trains_every_candidate_and_the_hpo_only_the_promoted_third(dag):
    config = fc.load_campaign_config(CONFIG, REPO)
    assert list(config['stages']) == ['pilot', 'hpo_screen', 'hpo', 'confirm', 'sensitivity']
    assert config['stages']['hpo']['promotion'] == {'from': 'hpo_screen', 'eta': 3}
    screen = [t for t in dag.treatments if t.stage == 'hpo_screen']
    hpo = [t for t in dag.treatments if t.stage == 'hpo']
    # 8 configurations per MADRL (D-M3-8 retired); SPEC-018 D-18.3: the screen on E1 with the 3 development seeds;
    # D-M3-26: the thesis's 3 MADRL (HAPPO, MATD3, MAAC)
    assert len(screen) == 3*8*3 and len(hpo) == 3*8*9
    # factura_v18 (D-M3-17): R = 20 and the screen ceil(R/eta) = 7.
    assert {t.episodes for t in screen} == {7} and {t.episodes for t in hpo} == {20}
    assert all(t.requires == () for t in screen) and all(t.requires == ('hpo_promotion',) for t in hpo)
    budget = dag.budget()
    assert budget['hpo']['grid_treatments'] == 216 and budget['hpo']['treatments'] == 3*3*9   # ceil(8/3) = 3
    assert budget['hpo']['episodes'] == 3*3*9*20 and budget['hpo_screen']['episodes'] == 72*7   # D-18.3
    assert budget['hpo']['promotion'] == {'from': 'hpo_screen', 'eta': 3}


@pytest.mark.parametrize('promotion, message', [
    ({'from': 'pilot', 'eta': 3}, 'grid stages'),
    ({'from': 'hpo_screen', 'eta': 1}, 'eta'),
    ({'from': 'hpo_screen', 'eta': True}, 'eta'),
    ({'from': 'hpo_screen', 'eta': 3, 'rungs': 2}, 'promotion'),
])
def test_an_incoherent_promotion_is_refused(tmp_path, promotion, message):
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['hpo']['promotion'] = promotion
    path = tmp_path/'iquitos.yaml'
    path.write_text(yaml.safe_dump(payload), encoding='utf-8')
    with pytest.raises(ValueError, match=message):
        fc.load_campaign_config(path, REPO)


def test_a_screen_must_be_shorter_on_a_subset_of_the_seeds(tmp_path):
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['hpo_screen']['episodes'] = payload['stages']['hpo']['episodes']
    path = tmp_path/'iquitos.yaml'
    path.write_text(yaml.safe_dump(payload), encoding='utf-8')
    with pytest.raises(ValueError, match='fewer episodes'):
        fc.load_campaign_config(path, REPO)


# --- the promotion --------------------------------------------------------------------------------

def _labels(protocol, algorithm):
    """The algorithm's 8 candidate labels of the shared grid (D-M3-24 overrides), by grid order."""
    return sorted({c for c, _, _ in protocol.expected[algorithm]}, key=lambda c: int(c[1:]))


def test_the_best_third_of_the_feasible_candidates_is_promoted(dag):
    protocol = protocol_from_dag(dag, CAMPAIGN_ID, stage='hpo_screen')
    labels = _labels(protocol, 'HAPPO')
    assert len(labels) == 8
    score = lambda c: int(c[1:])/100   # noqa: E731 - higher grid label, higher score
    entry = promote_candidates(_rows(protocol, 'HAPPO', score), protocol, 3)
    assert sorted(entry['promoted']) == sorted(labels[-3:]) and entry['planned_candidates'] == sorted(labels)
    assert [r['candidate'] for r in entry['ranking']][:3] == labels[::-1][:3]
    # An infeasible candidate is never promoted, even when it scores best.
    entry = promote_candidates(_rows(protocol, 'HAPPO', score, feasible=lambda c: c != labels[-1]), protocol, 3)
    assert sorted(entry['promoted']) == sorted(labels[-4:-1]) and entry['infeasible'] == [labels[-1]]
    # Fewer feasible candidates than ceil(n/eta) promotes only those.
    first = _labels(protocol, 'MATD3')[:2]
    entry = promote_candidates(_rows(protocol, 'MATD3', score, feasible=lambda c: c in first), protocol, 3)
    assert sorted(entry['promoted']) == sorted(first)
    with pytest.raises(SelectionBlocked):
        promote_candidates(_rows(protocol, 'MAAC', score, feasible=lambda c: False), protocol, 3)


def test_only_screening_rows_promote(dag):
    screen = protocol_from_dag(dag, CAMPAIGN_ID, stage='hpo_screen')
    hpo = protocol_from_dag(dag, CAMPAIGN_ID)
    with pytest.raises(PermissionError):
        promote_candidates(_rows(hpo, 'HAPPO', lambda c: 0.1), screen, 3)
    with pytest.raises(ValueError, match='hpo_screen'):
        promote_candidates(_rows(hpo, 'HAPPO', lambda c: 0.1), hpo, 3)


def test_the_selection_protocol_holds_only_the_promoted_candidates(dag):
    full = protocol_from_dag(dag, CAMPAIGN_ID)
    assert set(full.expected) == {'HAPPO', 'MATD3', 'MAAC'}   # SPEC-015 D-M3-26
    happo, matd3, maac = (_labels(full, a) for a in ('HAPPO', 'MATD3', 'MAAC'))
    promoted = {'HAPPO': sorted([happo[1], happo[4], happo[6]]), 'MATD3': sorted([matd3[2], matd3[3], matd3[7]]),
                'MAAC': [maac[5]]}
    protocol = protocol_from_dag(dag, CAMPAIGN_ID, promoted=promoted)
    assert {a: sorted({c for c, _, _ in keys}) for a, keys in protocol.expected.items()} == promoted
    assert {len(keys) for keys in protocol.expected.values()} == {9, 27}


def _manifest(tmp_path):
    manifest = {'campaign_id': CAMPAIGN_ID, 'optimizer_owners': {a: [] for a in ('HAPPO', 'MATD3', 'MAAC')},
                'promotion': {'stage': 'hpo', 'from': 'hpo_screen', 'eta': 3}}
    path = tmp_path/'campaign_manifest.json'
    path.write_text(json.dumps(manifest), encoding='utf-8')
    return path


def _entry(algorithm, promoted):
    return {'algorithm': algorithm, 'eta': 3, 'planned_candidates': [f'c{i}' for i in range(1, 9)],
            'promoted': promoted, 'ranking': [], 'infeasible': [], 'evaluation_manifest_sha256': ['e'*64]}


def test_a_promotion_is_published_once_with_its_hash_and_verified(tmp_path):
    path = _manifest(tmp_path)
    entries = [_entry(a, ['c1', 'c2', 'c3']) for a in ('HAPPO', 'MATD3', 'MAAC')]
    record = fc.write_hpo_promotion(path, entries)
    manifest = json.loads(path.read_text(encoding='utf-8'))
    assert manifest['hpo_promotion'] == record
    assert fc.load_hpo_promotion(tmp_path, manifest)['MAAC'] == ['c1', 'c2', 'c3']
    assert fc.write_hpo_promotion(path, entries) == record                       # the identical retry is accepted
    with pytest.raises(FileExistsError):
        fc.write_hpo_promotion(path, [_entry('HAPPO', ['c4'])] + entries[1:])   # a different one never replaces it
    rows = [{'algorithm': 'MAAC', 'candidate': c} for c in ('c1', 'c4')]
    assert fc.promoted_rows(rows, fc.load_hpo_promotion(tmp_path, manifest)) == [rows[0]]
    (tmp_path/fc.PROMOTION_FILE).write_text('{}', encoding='utf-8')
    with pytest.raises(PermissionError, match='modified'):
        fc.load_hpo_promotion(tmp_path, manifest)


@pytest.mark.parametrize('entries', [
    [_entry(a, ['c1']) for a in ('HAPPO', 'NOT_IN_CAMPAIGN')],   # an algorithm outside the campaign
    [_entry(a, ['c9']) for a in ('HAPPO', 'MATD3', 'MAAC')],            # not a planned candidate
    [_entry(a, []) for a in ('HAPPO', 'MATD3', 'MAAC')],                # nothing promoted
])
def test_an_invalid_promotion_is_refused(tmp_path, entries):
    with pytest.raises(ValueError):
        fc.write_hpo_promotion(_manifest(tmp_path), entries)


# --- reservations ---------------------------------------------------------------------------------

def test_every_algorithm_reserves_its_measured_peak_in_every_stage():
    # SPEC-015 D-M3-16 (factura_v18): the replay of the longest stage is inside the measured peak, so no
    # requirement scales with the stage's episodes (D-M3-13's declared_for_episodes is not used).
    assert set(NATIVE['algorithms']) == {'HAPPO', 'MATD3', 'MAAC'}   # SPEC-015 D-M3-26
    for name, row in NATIVE['algorithms'].items():
        declared = row['runtime_requirements']
        assert 'declared_for_episodes' not in declared, name
        assert all(requirement_for_run(declared, episodes) == declared for episodes in (3, 7, 20)), name


def test_a_requirement_without_declared_episodes_is_unchanged():
    happo = NATIVE['algorithms']['HAPPO']['runtime_requirements']
    assert requirement_for_run(happo, 3) == happo
    with pytest.raises(ValueError):
        requirement_for_run({'min_ram_gib': 8, 'declared_for_episodes': {'disk': 3}}, 3)


H100 = {'ram_gib': 163.92, 'vram_gib': 78.83, 'cpu_count': 12, 'vram_total_gib': 79.25}


def test_every_cuda_attempt_reserves_its_context_on_the_device():
    reservations = {name: {'ram_gib': 8.0, 'vram_gib': 4.0} for name in ('HAPPO', 'MAAC')}
    execution = pool_execution(reservations, H100, {'HAPPO': 6, 'MAAC': 6}, workers=12)
    # 12 attempts of 4 GiB each also hold 0.6 GiB of CUDA context: the allocator ceilings and the contexts fit.
    for entry in execution.values():
        assert entry['worker_vram_gib'] >= 4.0
    assert device_vram(4.0) == pytest.approx(4.0 + CUDA_CONTEXT_GIB) and device_vram(0) == 0
    requirements = {name: {'min_ram_gib': 8, 'min_vram_gib': 18, 'applies_from_episode_time_steps': 1000}
                    for name in ('HAPPO', 'MAAC')}
    # 78.83 // (18 + 0.6) = 4 attempts, not 78.83 // 18 = 4.38 -> 4; at 19.5 GiB, 3 instead of 4.
    assert worker_limit(['HAPPO'], {'HAPPO': dict(requirements['HAPPO'], min_vram_gib=19.5)}, H100,
                        episode_time_steps=8760)['bounds']['vram'] == 3


def test_the_pool_keeps_allocators_and_contexts_inside_the_device():
    import threading
    counts = {'HAPPO': 8, 'MATD3': 4, 'MAAC': 8}
    # factura_v16 reservations; MATD3 is given a synthetic 11 GiB of VRAM so the device, not the CPUs, is tight.
    v16 = {'HAPPO': {'ram_gib': 8.0, 'vram_gib': 4.0}, 'MATD3': {'ram_gib': 10.0, 'vram_gib': 11.0},
           'MAAC': {'ram_gib': 8.0, 'vram_gib': 4.0}}
    execution = pool_execution(v16, H100, counts, workers=12)
    pool = {'workers': 12, 'capacity': dict(H100),
            'reservations': {n: {**v16[n], 'cpu_count': execution[n]['cpu_count']} for n in counts}}
    lock, active, peaks = threading.Lock(), [], []

    def run(treatment):
        import time
        ceiling = treatment['execution']['worker_vram_gib']
        with lock:
            active.append(ceiling)
            peaks.append((len(active), sum(c + CUDA_CONTEXT_GIB for c in active)))
        time.sleep(0.01)
        with lock:
            active.remove(ceiling)
        return {'treatment_id': treatment['treatment_id'], 'training_complete': True, 'attempts': []}

    rows = [{'treatment_id': f'hpo/{n}/{i}', 'algorithm': n} for n, k in counts.items() for i in range(k)]
    report = run_phases(group_by_phase(rows, [['HAPPO', 'MATD3'], ['MAAC']]), run,
                        workers=[12, 12], pool=pool)
    assert report['status'] == 'training_complete'
    assert max(n for n, _ in peaks) >= 8                      # the heavy attempt still leaves room for the others
    assert all(device <= H100['vram_gib'] + 1e-9 for _, device in peaks)
