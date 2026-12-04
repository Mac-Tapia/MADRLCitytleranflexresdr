"""Mechanics of training phases bounded by measured resources.

The tests split the thesis's three backends into two synthetic phases, {HAPPO, MATD3}
then {MAAC}, to exercise the order between phases; where a test needs a heavy attempt,
MATD3 is given synthetic requirements (HEAVY, V6) that are not its measured figures.
Concurrency never exceeds the worker limit computed from the requirements and the
measurement. The campaign itself uses one phase, [[HAPPO, MATD3, MAAC]] (SPEC-015
D-M3-26/D-M3-27, configs/experiments/iquitos.yaml).
"""
import threading
import time

import pytest

from uc3m.application.training.phases import (
    CUDA_CONTEXT_GIB, group_by_phase, phase_budget, run_phases, validate_phases, worker_limit)

CTX = CUDA_CONTEXT_GIB   # factura_v16: each CUDA attempt also holds its context on the device

ALGORITHMS = ['HAPPO', 'MATD3', 'MAAC']
PHASES = [['HAPPO', 'MATD3'], ['MAAC']]


def _treatments():
    return [{'treatment_id': f'confirm/{a.lower()}/{s}/seed_{seed}', 'algorithm': a}
            for a in ALGORITHMS for s in ('e1', 'e2', 'e3') for seed in (1001, 1002)]


def test_validate_phases_accepts_the_two_phase_split():
    assert validate_phases(PHASES, ALGORITHMS) == (('HAPPO', 'MATD3'), ('MAAC',))


@pytest.mark.parametrize('phases', [
    [['HAPPO', 'MATD3']],                   # MAAC missing
    [['HAPPO', 'MATD3'], ['MAAC', 'HAPPO']],  # HAPPO twice
    [['HAPPO', 'MATD3'], ['MAAC', 'QMIX']],   # unknown algorithm
    [['HAPPO', 'MATD3', 'MAAC'], []],       # empty phase
    [],
])
def test_validate_phases_rejects_incomplete_or_repeated_phases(phases):
    with pytest.raises(ValueError):
        validate_phases(phases, ALGORITHMS)


def test_group_by_phase_keeps_stage_order_inside_each_phase():
    groups = group_by_phase(_treatments(), PHASES)
    assert [g['algorithms'] for g in groups] == [('HAPPO', 'MATD3'), ('MAAC',)]
    assert [len(g['treatments']) for g in groups] == [12, 6]
    assert {t['algorithm'] for t in groups[0]['treatments']} == {'HAPPO', 'MATD3'}
    assert groups[1]['treatments'][0]['treatment_id'] == 'confirm/maac/e1/seed_1001'


def test_group_by_phase_rejects_a_treatment_outside_every_phase():
    with pytest.raises(ValueError):
        group_by_phase(_treatments() + [{'treatment_id': 'x', 'algorithm': 'QMIX'}], PHASES)


REQUIREMENTS = {
    'HAPPO': {'min_ram_gib': 8, 'min_vram_gib': 4, 'applies_from_episode_time_steps': 1000},
    'MATD3': {'min_ram_gib': 40, 'min_vram_gib': 4, 'applies_from_episode_time_steps': 1000},
    'MAAC': {'min_ram_gib': 8, 'min_vram_gib': 4, 'applies_from_episode_time_steps': 1000},
}
# A synthetic heavy MATD3 (72 GiB RAM, 82 GiB VRAM) for the refusal and buffer mechanics; not its measured figures.
HEAVY = dict(REQUIREMENTS, MATD3={'min_ram_gib': 72, 'min_vram_gib': 82, 'applies_from_episode_time_steps': 1000})


def test_worker_limit_is_the_concurrency_of_the_lightest_algorithm():
    # Owner 2026-11-29: each attempt reserves its own requirement. Phase 2 on 167 GiB RAM / 79 GiB VRAM:
    # MAAC (8 GiB RAM) fits 20 by RAM and 17 by VRAM (4 GiB + its CUDA context each), so the 12 CPUs bind;
    # the packing keeps MATD3's 40 GiB.
    limit = worker_limit(['MATD3', 'MAAC'], REQUIREMENTS,
                         {'ram_gib': 167.0, 'vram_gib': 79.0, 'cpu_count': 12}, episode_time_steps=8760)
    assert limit['bounds'] == {'cpu': 12, 'ram': 20, 'vram': int(79.0//(4 + CTX))} == {'cpu': 12, 'ram': 20, 'vram': 17}
    assert limit['workers'] == 12 and limit['reasons'] == []
    # Same measurement, 3 CPUs: the CPU count binds.
    limit = worker_limit(['MATD3', 'MAAC'], REQUIREMENTS,
                         {'ram_gib': 167.0, 'vram_gib': 79.0, 'cpu_count': 3}, episode_time_steps=8760)
    assert limit['workers'] == 3


def test_worker_limit_is_zero_with_reason_when_not_even_one_fits():
    # The heavy MATD3 needs 82 GiB VRAM; an 80 GB GPU (74.5 GiB) cannot hold one worker.
    limit = worker_limit(['HAPPO', 'MATD3'], HEAVY,
                         {'ram_gib': 167.0, 'vram_gib': 74.5, 'cpu_count': 12}, episode_time_steps=8760)
    assert limit['workers'] == 0
    assert limit['reasons'] == ['insufficient_resources:MATD3:vram']
    unmeasured = worker_limit(['MATD3', 'MAAC'], REQUIREMENTS,
                              {'ram_gib': 167.0, 'vram_gib': None, 'cpu_count': 12}, episode_time_steps=8760)
    assert unmeasured['workers'] == 0 and 'insufficient_resources:MATD3:vram' in unmeasured['reasons']


def test_worker_limit_below_the_binding_horizon_is_bounded_by_cpus_only():
    # Requirements bind from applies_from_episode_time_steps, as in check_runtime_resources.
    limit = worker_limit(['HAPPO', 'MATD3'], HEAVY,
                         {'ram_gib': 16.0, 'vram_gib': None, 'cpu_count': 4}, episode_time_steps=24)
    assert limit['workers'] == 4 and limit['reasons'] == []


# Owner decision 2026-11-01 ("Ejecución + buffers"): inside a phase the runtime flags
# and the replay buffers are sized to each worker's share, and every reduction is
# recorded. Rule numbers are derived from the estimates in configs/algorithms/native.yaml.
BUFFER_RULES = {
    'MATD3': {'key': 'buffer_size', 'flag': '--buffer-size', 'native': 50,
              'ram_gib_per_unit': 1.306, 'base_ram_gib': 6.7, 'min_value': 32},
    'MAAC': {'key': 'buffer_length', 'flag': '--buffer-length', 'native': 43800,
             'ram_gib_per_unit': 2.2/43800, 'base_ram_gib': 5.8, 'min_value': 8760},
}
LOOSE_VRAM = {a: dict(r, min_vram_gib=4) for a, r in HEAVY.items()}


def test_phase_budget_shrinks_buffers_to_each_worker_share_and_records_it():
    # 180 GiB RAM: at the heavy MATD3 floor (6.7 + 32 x 1.306 = 48.5 GiB) 3 equal shares fit; the buffer takes
    # what one share holds, (60 - 6.7) // 1.306 = 40 units, and MATD3 then reserves that buffer's RAM.
    budget = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 180.0, 'vram_gib': 79.0, 'cpu_count': 12},
                          LOOSE_VRAM, BUFFER_RULES, episode_time_steps=8760, treatments=6)
    assert budget['workers'] == 6 and budget['reasons'] == []  # HAPPO's 8 GiB: the 6 treatments bind
    assert budget['share'] == {'ram_gib': 60.0, 'vram_gib': pytest.approx(79.0/3), 'cpu_count': 4}
    heavy = budget['algorithms']['MATD3']
    assert heavy['buffer'] == {'key': 'buffer_size', 'flag': '--buffer-size', 'native': 50,
                               'effective': 40, 'reduced': True}
    assert budget['reservations']['MATD3']['ram_gib'] == pytest.approx(6.7 + 40*1.306)
    assert heavy['arguments'] == ['--buffer-size', '40', '--torch-threads', str(heavy['torch_threads'])]
    happo = budget['algorithms']['HAPPO']
    assert happo['buffer'] is None and happo['arguments'] == ['--torch-threads', str(happo['torch_threads'])]
    # 6 attempts may run at once, so each gets 12 // 6 CPUs.
    assert heavy['torch_threads'] == happo['torch_threads'] == 2
    assert budget['adjustments'] == [{'algorithm': 'MATD3', 'key': 'buffer_size', 'native': 50, 'effective': 40}]


def test_phase_budget_keeps_native_buffers_when_the_share_holds_them():
    budget = phase_budget(['MATD3', 'MAAC'], {'ram_gib': 167.0, 'vram_gib': 79.0, 'cpu_count': 12},
                          REQUIREMENTS, {'MAAC': BUFFER_RULES['MAAC']}, episode_time_steps=8760, treatments=12)
    assert budget['workers'] == 12  # MAAC's own 8 GiB: the 12 CPUs bind; MATD3 keeps its 40 GiB in the packing
    assert budget['algorithms']['MAAC']['buffer']['effective'] == 43800
    assert budget['algorithms']['MAAC']['buffer']['reduced'] is False
    assert budget['adjustments'] == []


def test_phase_budget_never_runs_more_workers_than_treatments():
    budget = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 500.0, 'vram_gib': 79.0, 'cpu_count': 12},
                          LOOSE_VRAM, BUFFER_RULES, episode_time_steps=8760, treatments=2)
    assert budget['workers'] == 2 and budget['algorithms']['MATD3']['buffer']['reduced'] is False


def test_phase_budget_refuses_below_the_buffer_floor_and_keeps_vram_refusals():
    # 40 GiB cannot hold the heavy MATD3 at its floor (48.5 GiB): refused, not shrunk further.
    low_ram = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 40.0, 'vram_gib': 79.0, 'cpu_count': 12},
                           LOOSE_VRAM, BUFFER_RULES, episode_time_steps=8760, treatments=6)
    assert low_ram['workers'] == 0 and low_ram['reasons'] == ['insufficient_resources:MATD3:ram']
    # The heavy MATD3's 82 GiB is not its buffer: buffers cannot fix it.
    a100 = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 167.0, 'vram_gib': 74.5, 'cpu_count': 12},
                        HEAVY, BUFFER_RULES, episode_time_steps=8760, treatments=6)
    assert a100['workers'] == 0 and a100['reasons'] == ['insufficient_resources:MATD3:vram']


def test_phase_budget_below_the_binding_horizon_keeps_native_buffers():
    budget = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 16.0, 'vram_gib': None, 'cpu_count': 4},
                          HEAVY, BUFFER_RULES, episode_time_steps=24, treatments=6)
    assert budget['workers'] == 4 and budget['adjustments'] == []
    assert budget['algorithms']['MATD3']['buffer']['effective'] == 50


def test_phase_budget_rejects_an_incoherent_buffer_rule():
    rules = {'MATD3': dict(BUFFER_RULES['MATD3'], min_value=60)}  # floor above native
    with pytest.raises(ValueError):
        phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 180.0, 'vram_gib': 79.0, 'cpu_count': 12},
                     LOOSE_VRAM, rules, episode_time_steps=8760, treatments=6)


# Owner decision 2026-11-01 ("Congelar por etapa"): a relaunch passes the frozen buffer
# as native and floor, so only the worker count is refit and a smaller runtime refuses.
def test_a_frozen_buffer_is_reused_or_refused_never_resized():
    frozen = {'MATD3': dict(BUFFER_RULES['MATD3'], native=40, min_value=40)}
    fits = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 177.0, 'vram_gib': 79.0, 'cpu_count': 12},
                        LOOSE_VRAM, frozen, episode_time_steps=8760, treatments=6)
    assert fits['workers'] == 6 and fits['algorithms']['MATD3']['buffer']['effective'] == 40
    smaller = phase_budget(['HAPPO', 'MATD3'], {'ram_gib': 58.0, 'vram_gib': 79.0, 'cpu_count': 12},
                           LOOSE_VRAM, frozen, episode_time_steps=8760, treatments=6)
    assert smaller['workers'] == 0 and smaller['reasons'] == ['insufficient_resources:MATD3:ram']


def _complete(treatment):
    return {'treatment_id': treatment['treatment_id'], 'training_complete': True}


def test_phase_two_does_not_start_when_a_phase_one_run_fails():
    started = []

    def run(treatment):
        started.append(treatment['algorithm'])
        return {'treatment_id': treatment['treatment_id'],
                'training_complete': treatment['treatment_id'] != 'confirm/matd3/e2/seed_1001'}

    report = run_phases(group_by_phase(_treatments(), PHASES), run, workers=2)
    assert set(started) == {'HAPPO', 'MATD3'} and len(started) == 12
    assert report['status'] == 'incomplete' and report['stopped_at_phase'] == 0
    assert report['phases'][0]['failed'] == ['confirm/matd3/e2/seed_1001']
    assert len(report['phases']) == 1


def test_observed_parallelism_never_exceeds_the_worker_limit():
    lock, active, peak = threading.Lock(), [0], [0]

    def run(treatment):
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.01)
        with lock:
            active[0] -= 1
        return _complete(treatment)

    report = run_phases(group_by_phase(_treatments(), PHASES), run, workers=[3, 2])
    assert report['status'] == 'training_complete' and report['stopped_at_phase'] is None
    assert [p['workers'] for p in report['phases']] == [3, 2]
    assert 1 < peak[0] <= 3


def test_zero_workers_stops_before_running_the_phase():
    ran = []
    report = run_phases(group_by_phase(_treatments(), PHASES), lambda t: ran.append(t) or _complete(t),
                        workers=[0, 2])
    assert ran == [] and report['status'] == 'insufficient_resources' and report['stopped_at_phase'] == 0


def test_a_crashing_treatment_counts_as_failed_and_stops_the_campaign():
    def run(treatment):
        if treatment['algorithm'] == 'HAPPO':
            raise RuntimeError('backend exploded')
        return _complete(treatment)

    report = run_phases(group_by_phase(_treatments(), PHASES), run, workers=2)
    assert report['status'] == 'incomplete' and len(report['phases']) == 1
    assert len(report['phases'][0]['failed']) == 6
    assert 'backend exploded' in report['phases'][0]['results'][0]['error']


# Owner decision 2026-11-29: inside a phase each attempt reserves its own requirement, the heaviest
# enter first and the lighter fill what they leave. The capacity is the one Colab measured on an 80 GB GPU;
# V6 gives MATD3 synthetic heavy requirements (73 GiB: with its CUDA context and HAPPO's it just fits beside
# HAPPO), the case the pool mechanics must hold; V6_LIGHT keeps its 40 GiB RAM / 4 GiB VRAM floor. The campaign's
# own figures are in test_hpo_successive_halving.py.
COLAB = {'ram_gib': 163.96, 'vram_gib': 78.83, 'cpu_count': 12}
V6 = {'HAPPO': {'min_ram_gib': 8, 'min_vram_gib': 4, 'applies_from_episode_time_steps': 1000},
      'MATD3': {'min_ram_gib': 50, 'min_vram_gib': 73, 'applies_from_episode_time_steps': 1000},
      'MAAC': {'min_ram_gib': 8, 'min_vram_gib': 4, 'applies_from_episode_time_steps': 1000}}
V6_LIGHT = dict(V6, MATD3={'min_ram_gib': 40, 'min_vram_gib': 4, 'applies_from_episode_time_steps': 1000})


def test_happo_trains_beside_a_heavy_attempt_and_each_keeps_its_reservation():
    budget = phase_budget(['HAPPO', 'MATD3'], COLAB, V6, {}, episode_time_steps=8760, treatments=2)
    assert budget['workers'] == 2
    happo, heavy = budget['algorithms']['HAPPO'], budget['algorithms']['MATD3']
    # HAPPO's allocator may use what the heavy 73 GiB and both contexts leave; the heavy one what HAPPO's 4 GiB leave.
    assert happo['worker_vram_gib'] == pytest.approx(78.83 - (73 + CTX) - CTX)
    assert heavy['worker_vram_gib'] == pytest.approx(78.83 - (4 + CTX) - CTX)
    assert happo['cuda_memory_fraction'] == pytest.approx((78.83 - 73 - 2*CTX)/78.83)
    assert heavy['cuda_memory_fraction'] == pytest.approx((78.83 - 4 - 2*CTX)/78.83)
    assert happo['torch_threads'] == heavy['torch_threads'] == 6
    hpo = phase_budget(['HAPPO', 'MATD3'], COLAB, V6, {}, episode_time_steps=8760, treatments=108)
    # The heavy attempt fits beside one HAPPO at most (6 + 6 CPUs); HAPPO may run with 11 others (1 CPU each).
    assert hpo['workers'] == 12
    assert hpo['algorithms']['MATD3']['torch_threads'] == 6 and hpo['algorithms']['HAPPO']['torch_threads'] == 1


def test_phase_two_mixes_matd3_and_maac_within_the_measured_memory():
    budget = phase_budget(['MATD3', 'MAAC'], COLAB, V6_LIGHT, {}, episode_time_steps=8760, treatments=144)
    assert budget['workers'] == 12
    for name in ('MATD3', 'MAAC'):
        entry = budget['algorithms'][name]
        assert entry['torch_threads'] == 1
        # 11 others of 4 GiB beside it, each with its CUDA context, and its own context
        assert entry['worker_vram_gib'] == pytest.approx(78.83 - 11*(4 + CTX) - CTX)
        assert entry['worker_ram_gib'] >= V6_LIGHT[name]['min_ram_gib']


def _pool(counts):
    from uc3m.application.training.phases import pool_execution
    reservations = {name: {'ram_gib': float(V6[name]['min_ram_gib']), 'vram_gib': float(V6[name]['min_vram_gib'])}
                    for name in counts}
    workers = worker_limit(list(counts), V6, COLAB, episode_time_steps=8760)['workers']
    workers = min(workers, sum(counts.values()))
    execution = pool_execution(reservations, dict(COLAB), counts, workers=workers)
    return {'workers': workers, 'capacity': dict(COLAB),
            'reservations': {n: {**reservations[n], 'cpu_count': execution[n]['cpu_count']} for n in counts}}


def _recorder(seconds):
    lock, active, log = threading.Lock(), [], []

    def run(treatment):
        execution = treatment.get('execution') or {}
        with lock:
            active.append((treatment['algorithm'], execution.get('torch_threads'), execution.get('worker_vram_gib')))
            log.append(list(active))
        time.sleep(seconds[treatment['algorithm']])
        with lock:
            active.remove((treatment['algorithm'], execution.get('torch_threads'), execution.get('worker_vram_gib')))
        return _complete(treatment)
    return run, log


def _stage(counts):
    rows = [{'treatment_id': f'hpo/{name.lower()}/{i}', 'algorithm': name}
            for name, n in counts.items() for i in range(n)]
    return group_by_phase(rows, PHASES)


def test_pool_runs_happo_beside_the_heavy_never_two_heavy_and_never_above_capacity():
    counts = {'HAPPO': 6, 'MATD3': 3, 'MAAC': 4}
    pool = _pool(counts)
    run, log = _recorder({'HAPPO': 0.02, 'MATD3': 0.04, 'MAAC': 0.02})
    report = run_phases(_stage(counts), run, workers=[pool['workers'], pool['workers']], pool=pool)
    assert report['status'] == 'training_complete' and report['stopped_at_phase'] is None
    assert [len(entry['results']) for entry in report['phases']] == [9, 4]
    assert [a for a, _, _ in log[0]] == ['MATD3']        # the heaviest of phase 1 enters first
    assert max([a for a, _, _ in s].count('MATD3') for s in log) == 1   # 74 + 74 GiB never fit together
    assert any({'MATD3', 'HAPPO'} <= {a for a, _, _ in s} for s in log)
    for snapshot in log:
        vram = sum(pool['reservations'][a]['vram_gib'] for a, _, _ in snapshot)
        threads = sum(t for _, t, _ in snapshot)
        assert vram <= COLAB['vram_gib'] and threads <= COLAB['cpu_count']
        # Every running attempt keeps its reservation inside the ceilings the others were given.
        for algorithm, _, ceiling in snapshot:
            assert ceiling >= pool['reservations'][algorithm]['vram_gib'] - 1e-9
        # The pool holds the grants: the ceilings of the running attempts and their CUDA contexts never
        # exceed the device capacity.
        assert sum(ceiling + CTX for _, _, ceiling in snapshot) <= COLAB['vram_gib'] + 1e-9


def test_a_phase_two_attempt_enters_as_soon_as_a_phase_one_attempt_ends():
    # Owner 2026-11-29: phase 1 enters first; when its HAPPO ends beside a long heavy attempt, the phase-2
    # attempt (MAAC, 8 GiB RAM) takes the freed place at once instead of waiting for the whole phase.
    counts = {'HAPPO': 1, 'MATD3': 1, 'MAAC': 1}
    pool = _pool(counts)
    run, log = _recorder({'HAPPO': 0.02, 'MATD3': 0.3, 'MAAC': 0.02})
    report = run_phases(_stage(counts), run, workers=[pool['workers'], pool['workers']], pool=pool)
    assert report['status'] == 'training_complete'
    entered = []
    for snapshot in log:
        newest = snapshot[-1][0]
        entered.append(newest)
    assert entered[:3] == ['MATD3', 'HAPPO', 'MAAC']
    beside = next(s for s in log if s[-1][0] == 'MAAC')
    assert 'MATD3' in [a for a, _, _ in beside]          # MAAC trains while the heavy MATD3 still runs
    maac_ceiling = beside[-1][2]
    # The heavy MATD3 entered first and holds its whole grant (78.83 - 4.6 GiB on the device, its allocator 0.6
    # less): MAAC entering beside it gets the 4.6 GiB left, 4.0 for its allocator, so both ceilings and both
    # contexts fit the capacity together (audit 2026-11-29, F1; factura_v16, CUDA contexts).
    heavy_ceiling = next(c for a, _, c in beside if a == 'MATD3')
    assert heavy_ceiling == pytest.approx(COLAB['vram_gib'] - (4.0 + CTX) - CTX)
    assert maac_ceiling == pytest.approx(4.0)
    assert maac_ceiling + heavy_ceiling + 2*CTX <= COLAB['vram_gib'] + 1e-9


def test_the_cuda_fraction_is_a_share_of_the_device_total():
    from uc3m.application.training.phases import cuda_fraction
    # torch multiplies the fraction by the device total (79.15 GiB on an 80 GB card), not by the free 78.83.
    assert cuda_fraction(74.83, {'vram_gib': 78.83, 'vram_total_gib': 79.15}) * 79.15 == pytest.approx(74.83)
    assert cuda_fraction(74.83, {'vram_gib': 78.83}) == pytest.approx(74.83/78.83)   # older measurement
    assert cuda_fraction(200.0, {'vram_gib': 78.83, 'vram_total_gib': 79.15}) == 1.0
    assert cuda_fraction(-1.0, {'vram_gib': 78.83, 'vram_total_gib': 79.15}) == 0.0


def test_the_pool_fraction_uses_the_measured_device_total():
    counts = {'HAPPO': 1, 'MATD3': 1, 'MAAC': 1}
    pool = _pool(counts)
    pool['capacity'] = dict(pool['capacity'], vram_total_gib=79.15)
    run, _ = _recorder({'HAPPO': 0.01, 'MATD3': 0.05, 'MAAC': 0.01})
    seen = {}

    def recording(treatment):
        seen[treatment['algorithm']] = dict(treatment['execution'])
        return run(treatment)
    report = run_phases(_stage(counts), recording, workers=[pool['workers'], pool['workers']], pool=pool)
    assert report['status'] == 'training_complete'
    for algorithm, execution in seen.items():
        assert execution['cuda_memory_fraction']*79.15 == pytest.approx(execution['worker_vram_gib']), algorithm


def test_one_failed_treatment_never_stops_the_pool():
    # SPEC-015 D-M3-22, factura_v19 screening of 2026-12-02: one failed HAPPO treatment stopped every new
    # admission and left the H100 idle with 279 treatments pending. A failure is recorded; the rest still run.
    counts = {'HAPPO': 4, 'MATD3': 1, 'MAAC': 4}
    pool = _pool(counts)
    started = []

    def run(treatment):
        started.append(treatment['treatment_id'])
        time.sleep(0.01)
        return {'treatment_id': treatment['treatment_id'],
                'training_complete': treatment['treatment_id'] != 'hpo/matd3/0'}

    report = run_phases(_stage(counts), run, workers=[pool['workers'], pool['workers']], pool=pool)
    assert report['status'] == 'incomplete' and report['stopped_at_phase'] == 0
    assert report['phases'][0]['failed'] == ['hpo/matd3/0']
    assert len(started) == sum(counts.values())


def test_consecutive_failures_stop_new_admissions():
    # A systematic fault (every treatment fails) stops after STOP_AFTER_CONSECUTIVE_FAILURES in a row instead
    # of burning the whole stage; the running ones finish.
    from uc3m.application.training.phases import STOP_AFTER_CONSECUTIVE_FAILURES
    counts = {'HAPPO': 12}
    pool = dict(_pool(counts), workers=1)
    started = []

    def run(treatment):
        started.append(treatment['treatment_id'])
        return {'treatment_id': treatment['treatment_id'], 'training_complete': False}

    report = run_phases(_stage(counts), run, workers=[1, 1], pool=pool)
    assert report['status'] == 'incomplete'
    assert len(started) == STOP_AFTER_CONSECUTIVE_FAILURES


def test_settled_treatments_never_count_as_failures_and_the_stage_is_done():
    # SPEC-015 D-M3-23: the three seeds of one infeasible screening candidate finish together; they are results
    # of the tuning, not failures, so they never stop admissions and the phase reports nothing failed.
    counts = {'HAPPO': 12}
    pool = dict(_pool(counts), workers=1)
    started = []

    def run(treatment):
        started.append(treatment['treatment_id'])
        settled = len(started) <= 6
        return {'treatment_id': treatment['treatment_id'], 'training_complete': not settled,
                'settled_by_criterion': settled}

    report = run_phases(_stage(counts), run, workers=[1, 1], pool=pool)
    assert len(started) == 12
    assert report['status'] == 'training_complete' and report['phases'][0]['failed'] == []


def test_a_success_after_a_halt_resumes_admissions_and_unadmitted_have_a_reason():
    # D-M3-23: the halt waits for the running attempts; a success among them shows the fault was not systematic.
    from uc3m.application.training.phases import STOP_AFTER_CONSECUTIVE_FAILURES
    counts = {'HAPPO': 8}
    pool = dict(_pool(counts), workers=1)
    started = []

    def failing(treatment):
        started.append(treatment['treatment_id'])
        return {'treatment_id': treatment['treatment_id'], 'training_complete': False}

    report = run_phases(_stage(counts), failing, workers=[1, 1], pool=pool)
    errors = [r.get('error') for r in report['phases'][0]['results'] if r['treatment_id'] not in started]
    assert len(errors) == 8 - STOP_AFTER_CONSECUTIVE_FAILURES
    assert all(e == f'not_admitted:{STOP_AFTER_CONSECUTIVE_FAILURES}_consecutive_failures' for e in errors)

    counts = {'HAPPO': 6}
    pool = dict(_pool(counts), workers=2)
    started.clear()
    gate = threading.Event()

    def mixed(treatment):
        started.append(treatment['treatment_id'])
        if len(started) == 1:   # a long attempt that succeeds after the others failed
            gate.wait(5)
            return {'treatment_id': treatment['treatment_id'], 'training_complete': True}
        if len(started) == 1 + STOP_AFTER_CONSECUTIVE_FAILURES:
            threading.Timer(0.5, gate.set).start()   # the halt is recorded before the long attempt succeeds
        return {'treatment_id': treatment['treatment_id'], 'training_complete': len(started) > 1 + STOP_AFTER_CONSECUTIVE_FAILURES}

    report = run_phases(_stage(counts), mixed, workers=[2, 2], pool=pool)
    assert len(started) == 6


def test_a_phase_that_does_not_fit_is_not_admitted_and_earlier_phases_run():
    counts = {'HAPPO': 2, 'MATD3': 1, 'MAAC': 1}
    pool = _pool({'HAPPO': 2, 'MATD3': 1})
    ran = []
    report = run_phases(_stage(counts), lambda t: ran.append(t['algorithm']) or _complete(t),
                        workers=[pool['workers'], 0], pool=pool)
    assert sorted(ran) == ['HAPPO', 'HAPPO', 'MATD3']
    assert report['status'] == 'insufficient_resources' and report['stopped_at_phase'] == 1


def test_an_algorithm_that_does_not_fit_alone_refuses_the_phase():
    budget = phase_budget(['HAPPO', 'MATD3'], dict(COLAB, vram_gib=73.0), V6, {},
                          episode_time_steps=8760, treatments=2)
    assert budget['workers'] == 0 and budget['reasons'] == ['insufficient_resources:MATD3:vram']
