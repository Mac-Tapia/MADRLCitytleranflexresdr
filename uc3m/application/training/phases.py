"""Training phases inside a stage, bounded by measured resources.

The phases come from ``training_phases`` of the campaign configuration;
factura_v21 uses one phase, [[HAPPO, MATD3, MAAC]] (SPEC-015 D-M3-27,
configs/experiments/iquitos.yaml). Background: the owner instruction of
2026-11-01 kept two phases of the retired Colab launcher until factura_v20.
Owner decision 2026-11-29: every phase of
a stage shares one pool.
Each attempt reserves its own algorithm's requirement; the phases order who
enters (phase 1 first, heaviest first; then the lightest of phase 2 as soon as
an attempt ends), they are no longer a barrier. Every function is pure except
``run_phases``, which only calls the injected ``run_treatment``; nothing here
measures hardware or trains.
"""
from __future__ import annotations

import math
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from fractions import Fraction
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

Phases = Tuple[Tuple[str, ...], ...]

# SPEC-015 D-M3-3: the floors of a requirement (re-exported by the native entrypoint, which applies the same
# requirement in the child). SPEC-015 D-M3-16 (factura_v18, owner 2026-11-30): every requirement is now the
# measured peak x 1.10 (configs/algorithms/native.yaml measured_peaks); the VRAM floor is 1 GiB because HAPPO and
# MATD3 peak at 0.26 and 0.19 GiB, and the 4 GiB floor kept them out of the device beside a heavier attempt.
# SPEC-015 D-M3-27 (factura_v21): 4 GiB (8 until factura_v20). With the trace on disk (D-M3-20) the factura_v20 pilot
# measured HAPPO and MAAC at 2.7 GiB for the whole process tree; an 8 GiB floor kept a third of the screen out of a
# 172 GiB H100. After the pilot each algorithm reserves its own measured peak x 1.10 (D-M3-21).
RAM_FLOOR_GIB = 4
VRAM_FLOOR_GIB = 1
_FLOORS = {'ram': RAM_FLOOR_GIB, 'vram': VRAM_FLOOR_GIB}
# factura_v16: every CUDA process holds a context on the device that torch's allocator does not count, so
# set_per_process_memory_fraction does not bound it. Measured on the Colab H100 on 2026-11-29: 1.1 GiB of
# device memory with two attempts that had just started (factura_v15 pilot monitor, 19:22). The pool
# reserves it beside each attempt's VRAM requirement, so the device total, not only the allocators, fits.
CUDA_CONTEXT_GIB = 0.6
# SPEC-015 D-M3-22: failures in a row (no completed treatment between them) that stop new admissions.
# D-M3-23: a treatment settled as infeasible by a scientific criterion is done, not a failure, and any done
# treatment clears the count and lets admissions resume.
STOP_AFTER_CONSECUTIVE_FAILURES = 3


def treatment_done(result: Mapping[str, Any]) -> bool:
    """A treatment that needs no further attempt: complete, or settled as infeasible (D-M3-23)."""
    return result.get('training_complete') is True or result.get('settled_by_criterion') is True


def device_vram(vram_gib: float) -> float:
    """Device memory an attempt takes: its allocator requirement plus its CUDA context (0 without CUDA)."""
    return float(vram_gib) + CUDA_CONTEXT_GIB if float(vram_gib) > 0 else 0.0


def requirement_for_run(requirement: Optional[Mapping[str, Any]], run_episodes: Optional[int]) -> Dict[str, Any]:
    """The requirement of one attempt of ``run_episodes`` episodes.

    SPEC-015 D-M3-13, owner decision 2026-11-29 (factura_v16): a requirement may declare, in ``declared_for_episodes``,
    the episodes its RAM and VRAM numbers cover, for a backend whose memory is linear in the episodes it
    stores, so an attempt of E episodes needs max(floor, ceil(value * min(E, n) / n)). No current backend
    declares it (configs/algorithms/native.yaml). Without the declaration, or without a known episode
    count, the declared numbers stay whole.
    """
    resolved = dict(requirement or {})
    declared = resolved.pop('declared_for_episodes', None)
    if not declared or run_episodes is None:
        return resolved
    for what, covered in declared.items():
        covered = int(covered)
        if what not in _FLOORS or covered < 1:
            raise ValueError(f'declared_for_episodes needs ram/vram with a positive count, got {what}: {covered}')
        factor = Fraction(min(int(run_episodes), covered), covered)

        def scaled(value, floor=_FLOORS[what]):
            return max(floor, math.ceil(Fraction(str(value))*factor))
        if f'min_{what}_gib' in resolved:
            resolved[f'min_{what}_gib'] = scaled(resolved[f'min_{what}_gib'])
    return resolved


def validate_phases(phases: Sequence[Sequence[str]], algorithms: Sequence[str]) -> Phases:
    """Phases must be non-empty and cover every algorithm exactly once."""
    normalized = tuple(tuple(str(a) for a in phase) for phase in phases or ())
    if not normalized or any(not phase for phase in normalized):
        raise ValueError('training_phases must be non-empty phases')
    flat = [a for phase in normalized for a in phase]
    repeated = sorted({a for a in flat if flat.count(a) > 1})
    if repeated:
        raise ValueError(f'training_phases repeat algorithms: {repeated}')
    if set(flat) != set(algorithms):
        raise ValueError(f'training_phases must cover exactly {sorted(algorithms)}, got {sorted(flat)}')
    return normalized


def group_by_phase(treatments: Sequence[Mapping[str, Any]],
                   phases: Sequence[Sequence[str]]) -> List[Dict[str, Any]]:
    """Split a stage's treatments into phases, keeping the stage order inside each."""
    groups = [{'algorithms': tuple(phase), 'treatments': []} for phase in phases]
    owner = {a: index for index, phase in enumerate(phases) for a in phase}
    for treatment in treatments:
        index = owner.get(treatment['algorithm'])
        if index is None:
            raise ValueError(f"{treatment.get('treatment_id')}: algorithm {treatment['algorithm']} is in no phase")
        groups[index]['treatments'].append(treatment)
    return groups


def requirement_ceiling(requirement: Mapping[str, Any], what: str) -> float:
    """The most a worker of this algorithm may need: its declared requirement (SPEC-015 D-M3-16)."""
    return float(requirement.get(f'min_{what}_gib', 0) or 0)


def reservation(requirement: Mapping[str, Any], *, episode_time_steps: int) -> Dict[str, float]:
    """RAM and VRAM one attempt of an algorithm reserves: its declared ceiling from the binding horizon, else 0."""
    requirement = dict(requirement or {})
    if int(episode_time_steps) < int(requirement.get('applies_from_episode_time_steps', 0)):
        return {'ram_gib': 0.0, 'vram_gib': 0.0}
    return {'ram_gib': requirement_ceiling(requirement, 'ram'), 'vram_gib': requirement_ceiling(requirement, 'vram')}


def worker_limit(algorithms_in_phase: Sequence[str], runtime_requirements: Mapping[str, Mapping[str, Any]],
                 measured: Mapping[str, Any], *, episode_time_steps: int) -> Dict[str, Any]:
    """Most treatments of one phase that may run at once, each reserving its own RAM and VRAM.

    Owner decision 2026-11-29: inside a phase every attempt reserves its own algorithm's requirement
    (configs/algorithms/native.yaml), not the heaviest one of the phase, so algorithms train together
    and the lighter algorithm fills what the heavier leaves. ``run_phases`` packs the attempts against
    the measured capacity; this bound (the concurrency of the lightest algorithm, capped by the CPUs)
    sizes the executor. A phase is refused when its heaviest algorithm does not fit alone. Requirements
    bind from ``applies_from_episode_time_steps``, as in the native entrypoint's check; below it only
    the CPU count bounds the phase.
    """
    cpus = int(measured.get('cpu_count') or 0)
    reasons, bounds = [], {'cpu': cpus}
    needs = {a: reservation(runtime_requirements.get(a) or {}, episode_time_steps=episode_time_steps)
             for a in algorithms_in_phase}
    for what in ('ram', 'vram'):
        values = {a: (device_vram if what == 'vram' else float)(needs[a][f'{what}_gib'])
                  for a in algorithms_in_phase if needs[a][f'{what}_gib'] > 0}
        if not values:
            continue
        heaviest = max(values, key=lambda a: values[a])
        have = measured.get(f'{what}_gib')
        if have is None or float(have) < values[heaviest]:
            bounds[what] = 0
            reasons.append(f'insufficient_resources:{heaviest}:{what}')
        else:
            bounds[what] = max(int(float(have)//need) for need in values.values())
    if cpus < 1:
        reasons.append('insufficient_resources:cpu')
    workers = 0 if reasons else min(bounds.values())
    return {'workers': workers, 'reasons': reasons, 'bounds': bounds, 'measured': dict(measured)}


def _uniform_workers(algorithms_in_phase, runtime_requirements, measured, *, episode_time_steps) -> int:
    """Workers when each reserves the heaviest requirement of the phase: the equal share a buffer rule sizes to."""
    counts = [int(measured.get('cpu_count') or 0)]
    for what in ('ram', 'vram'):
        need = max([reservation(runtime_requirements.get(a) or {}, episode_time_steps=episode_time_steps)
                    [f'{what}_gib'] for a in algorithms_in_phase] or [0.0])
        have = measured.get(f'{what}_gib')
        if need > 0:
            counts.append(0 if have is None else int(float(have)//need))
    return max(0, min(counts))


def _check_rule(algorithm: str, rule: Mapping[str, Any]) -> None:
    for key in ('key', 'flag', 'native', 'ram_gib_per_unit', 'base_ram_gib', 'min_value'):
        if key not in rule:
            raise ValueError(f'{algorithm} buffer rule lacks {key}')
    if not (0 < int(rule['min_value']) <= int(rule['native'])) or float(rule['ram_gib_per_unit']) <= 0:
        raise ValueError(f'{algorithm} buffer rule needs 0 < min_value <= native and a positive cost')


def phase_budget(algorithms_in_phase: Sequence[str], measured: Mapping[str, Any],
                 runtime_requirements: Mapping[str, Mapping[str, Any]],
                 buffer_rules: Mapping[str, Mapping[str, Any]], *, episode_time_steps: int,
                 treatments: int) -> Dict[str, Any]:
    """Concurrency of one phase, each algorithm's reservation, runtime flags and buffers.

    Owner decision 2026-11-29: each attempt reserves its own requirement (``reservations``) against
    the measured ``capacity``, and ``run_phases`` admits an attempt only while the reservations of the
    running ones and its own fit. Its ceiling is what the most other attempts that fit beside it leave
    (``_co_runners``): RAM and VRAM ceilings (``worker_ram_gib``, ``worker_vram_gib``, and the CUDA
    memory fraction when several may run) and torch threads (the CPUs split among it and those others),
    so every running attempt keeps at least its reservation: a light attempt beside a heavy one uses what
    the heavy one leaves, and the heavy one keeps its reservation.

    Owner decision 2026-11-01 ("Ejecución + buffers"): an algorithm with a buffer rule reserves its
    floor (``base_ram_gib + min_value*ram_gib_per_unit``) to decide whether it fits; its buffer takes
    the largest value the equal share of the phase holds (``share``: one heaviest requirement per
    worker), never above native nor below the floor, and it then reserves the RAM of that buffer. Every
    reduction is listed in ``adjustments``. VRAM needs are not buffers and
    still refuse the phase.
    """
    for algorithm, rule in buffer_rules.items():
        _check_rule(algorithm, rule)
    binding = {}
    for algorithm in algorithms_in_phase:
        requirement = dict(runtime_requirements.get(algorithm) or {})
        if int(episode_time_steps) >= int(requirement.get('applies_from_episode_time_steps', 0)):
            rule = buffer_rules.get(algorithm)
            if rule is not None:
                requirement['min_ram_gib'] = (float(rule['base_ram_gib'])
                                              + int(rule['min_value'])*float(rule['ram_gib_per_unit']))
            binding[algorithm] = requirement
    limit = worker_limit(algorithms_in_phase, binding, measured, episode_time_steps=episode_time_steps)
    workers = min(limit['workers'], max(0, int(treatments)))
    ram, vram = measured.get('ram_gib'), measured.get('vram_gib')
    cpus = int(measured.get('cpu_count') or 0)
    total = measured.get('vram_total_gib')
    budget = {'workers': workers, 'reasons': limit['reasons'], 'bounds': limit['bounds'],
              'measured': dict(measured), 'share': None, 'algorithms': {}, 'adjustments': [],
              'reservations': {}, 'capacity': {'ram_gib': None if ram is None else float(ram),
                                               'vram_gib': None if vram is None else float(vram),
                                               'cpu_count': cpus}}
    if total is not None:
        budget['capacity']['vram_total_gib'] = float(total)
    if workers < 1:
        return budget
    uniform = max(1, min(workers, _uniform_workers(algorithms_in_phase, binding, measured,
                                                   episode_time_steps=episode_time_steps)))
    share = {'ram_gib': None if ram is None else float(ram)/uniform,
             'vram_gib': None if vram is None else float(vram)/uniform,
             'cpu_count': cpus//uniform}
    budget['share'] = share
    for algorithm in algorithms_in_phase:
        rule, arguments, buffer = buffer_rules.get(algorithm), [], None
        reserved = reservation(binding.get(algorithm) or {}, episode_time_steps=episode_time_steps)
        if rule is not None:
            effective = int(rule['native'])
            if algorithm in binding and share['ram_gib'] is not None:
                fits = int((share['ram_gib'] - float(rule['base_ram_gib']))//float(rule['ram_gib_per_unit']))
                effective = max(int(rule['min_value']), min(effective, fits))
                reserved['ram_gib'] = float(rule['base_ram_gib']) + effective*float(rule['ram_gib_per_unit'])
            buffer = {'key': rule['key'], 'flag': rule['flag'], 'native': int(rule['native']),
                      'effective': effective, 'reduced': effective < int(rule['native'])}
            arguments += [rule['flag'], str(effective)]
            if buffer['reduced']:
                budget['adjustments'].append({'algorithm': algorithm, 'key': rule['key'],
                                              'native': buffer['native'], 'effective': effective})
        budget['reservations'][algorithm] = reserved
        budget['algorithms'][algorithm] = {'buffer': buffer, 'arguments': arguments}
    # factura_v16: on the device every CUDA attempt takes its requirement plus its context.
    device = {name: {'ram_gib': float(res['ram_gib']), 'vram_gib': device_vram(res['vram_gib'])}
              for name, res in budget['reservations'].items()}
    for algorithm in algorithms_in_phase:
        reserved, entry = budget['reservations'][algorithm], budget['algorithms'][algorithm]
        others = _co_runners(algorithm, device, budget['capacity'], slots=workers - 1)
        # Threads: the CPUs split among the most attempts that can run beside this one.
        own_threads = max(1, cpus//(1 + others['count']))
        # Ceiling: what the co-runners' own reservations and contexts leave, minus this attempt's context.
        vram_cap = None if vram is None else (float(vram) - others['vram_gib']
                                              - (device_vram(reserved['vram_gib']) - float(reserved['vram_gib'])))
        ram_cap = None if ram is None else float(ram) - others['ram_gib']
        if workers == 1:
            fraction = 1.0
        elif vram and reserved['vram_gib'] > 0:
            fraction = cuda_fraction(vram_cap, budget['capacity'])
        else:
            fraction = 1/workers
        reserved['cpu_count'] = own_threads
        entry['arguments'] = entry['arguments'] + ['--torch-threads', str(own_threads)]
        entry.update({'torch_threads': own_threads, 'cuda_memory_fraction': fraction,
                      'worker_ram_gib': ram_cap if reserved['ram_gib'] > 0 else (None if ram is None else float(ram)/workers),
                      'worker_vram_gib': vram_cap if reserved['vram_gib'] > 0 else (None if vram is None else float(vram)/workers)})
    return budget


def _co_runners(algorithm, reservations, capacity, *, slots, counts=None):
    """The most VRAM, RAM and attempts the other running attempts may reserve beside one of ``algorithm``.

    Enumerates how many attempts of each algorithm fit (RAM and VRAM) next to this one, up to ``slots``
    others and, with ``counts``, no more attempts of an algorithm than the stage holds; keeps the largest
    VRAM, the largest RAM and the largest count.
    """
    names = list(reservations)
    most = {name: (None if counts is None else max(0, int(counts.get(name, 0)) - (name == algorithm)))
            for name in names}
    own = reservations[algorithm]
    room = {key: (float('inf') if capacity.get(key) is None else float(capacity[key]) - float(own[key]))
            for key in ('ram_gib', 'vram_gib')}
    best = {'vram_gib': 0.0, 'ram_gib': 0.0, 'count': 0}

    def walk(index, left, used, count):
        if index == len(names):
            for key in ('vram_gib', 'ram_gib'):
                best[key] = max(best[key], used[key])
            best['count'] = max(best['count'], count)
            return
        need = reservations[names[index]]
        n = 0
        while True:
            total = {key: used[key] + n*float(need[key]) for key in ('ram_gib', 'vram_gib')}
            if n > left or (most[names[index]] is not None and n > most[names[index]]) \
                    or any(total[key] > room[key] + 1e-9 for key in total):
                break
            walk(index + 1, left - n, total, count + n)
            if not any(float(need[key]) > 0 for key in total):
                free = left if most[names[index]] is None else min(left, most[names[index]])
                walk(index + 1, left - free, total, count + free)
                break
            n += 1

    walk(0, max(0, int(slots)), {'ram_gib': 0.0, 'vram_gib': 0.0}, 0)
    return best


_PACKED = ('ram_gib', 'vram_gib', 'cpu_count')


def cuda_fraction(grant_vram_gib: float, capacity: Mapping[str, Any]) -> float:
    """CUDA memory fraction that holds an attempt to ``grant_vram_gib``.

    torch.cuda.set_per_process_memory_fraction multiplies the fraction by the device TOTAL memory,
    while the pool capacity is the FREE memory measured (mem_get_info()[0]); dividing by the free
    memory let an attempt grow above its ceiling (measured 2026-11-29: 75.1 GiB against 74.83 GiB on an 80 GB GPU).
    The total is used when measured; the free memory remains the fallback of older measurements.
    """
    total = capacity.get('vram_total_gib') or capacity.get('vram_gib')
    return min(1.0, max(0.0, float(grant_vram_gib))/float(total))


def pool_execution(reservations: Mapping[str, Mapping[str, float]], capacity: Mapping[str, Any],
                   counts: Mapping[str, int], *, workers: int) -> Dict[str, Dict[str, Any]]:
    """Threads, CUDA fraction and RAM/VRAM ceilings of each algorithm in the stage pool.

    Owner decision 2026-11-29: the attempts of every phase share one pool, so an attempt may run beside
    attempts of its own or of the other phase. Its ceiling is what the most other attempts that fit beside
    it leave (``_co_runners`` over the stage counts), and its torch threads split the CPUs among it and
    those others; every running attempt keeps at least its reservation. The returned ``cpu_count`` is
    the CPU reservation the pool packs.
    """
    ram, vram = capacity.get('ram_gib'), capacity.get('vram_gib')
    cpus = int(capacity.get('cpu_count') or 0)
    device = {name: {'ram_gib': float(res['ram_gib']), 'vram_gib': device_vram(res['vram_gib'])}
              for name, res in reservations.items()}
    out = {}
    for algorithm, reserved in reservations.items():
        others = _co_runners(algorithm, device, capacity, slots=int(workers) - 1, counts=counts)
        threads = max(1, cpus//(1 + others['count']))
        # The allocator ceiling: what the co-runners leave on the device minus this attempt's own context.
        vram_cap = None if vram is None else (float(vram) - others['vram_gib']
                                              - (device_vram(reserved['vram_gib']) - float(reserved['vram_gib'])))
        ram_cap = None if ram is None else float(ram) - others['ram_gib']
        if int(workers) <= 1:
            fraction = 1.0
        elif vram and float(reserved['vram_gib']) > 0:
            fraction = cuda_fraction(vram_cap, capacity)
        else:
            fraction = 1/max(1, int(workers))
        out[algorithm] = {'torch_threads': threads, 'cuda_memory_fraction': fraction,
                          'worker_ram_gib': ram_cap if float(reserved['ram_gib']) > 0 else
                          (None if ram is None else float(ram)/max(1, int(workers))),
                          'worker_vram_gib': vram_cap if float(reserved['vram_gib']) > 0 else
                          (None if vram is None else float(vram)/max(1, int(workers))),
                          'cpu_count': threads}
    return out


def _run_pool(phases, guarded, limits, pool, executor_factory, report):
    """Run every admitted phase in one pool; a phase orders who enters, it is no longer a barrier.

    Owner decision 2026-11-29: phase 1 enters first, heaviest first (a heavy attempt is never starved by light ones);
    whenever an attempt ends, its reservation is released and the queue is walked again in order, so a
    phase-1 attempt that fits takes the place and otherwise the lightest phase-2 attempt that fits enters
    at once. A phase whose heaviest algorithm does not fit alone (limit < 1) and every later phase are not
    admitted. A failed treatment is recorded and the pool keeps admitting the others (SPEC-015 D-M3-22): on
    2026-12-02 one failed HAPPO treatment stopped every new admission of the factura_v19 screening and left
    the H100 idle with 279 treatments pending. Only ``STOP_AFTER_CONSECUTIVE_FAILURES`` failures in a row,
    with no completed treatment between them, stop new admissions (a systematic fault); the running ones
    finish.

    Each attempt gets its ceiling when it enters (``_admission``): the VRAM and RAM free at that moment
    minus what the pending attempts that could still enter beside it reserve, and the free CPUs split
    among it and those attempts (at least one each). The pool then holds that grant, not only the
    reservation, so the ceilings of the running attempts never exceed the capacity: a heavy attempt entering first
    holds its grant, a light one beside it the memory left, and an attempt entering later finds its grant
    free.
    """
    reservations = pool.get('reservations') or {}
    capacity = pool.get('capacity') or {}
    limit = int(pool.get('workers') or 0)
    cut = next((index for index, (phase, lim) in enumerate(zip(phases, limits))
                if phase['treatments'] and lim < 1), len(phases))
    items = [(index, position, treatment) for index, phase in enumerate(phases[:cut])
             for position, treatment in enumerate(phase['treatments'])]
    # Device memory each attempt takes: its VRAM requirement plus its CUDA context (factura_v16).
    needs = [{'ram_gib': float((reservations.get(t['algorithm']) or {}).get('ram_gib') or 0),
              'vram_gib': device_vram((reservations.get(t['algorithm']) or {}).get('vram_gib') or 0),
              'cpu_count': 1.0} for _, _, t in items]

    def order(k):
        index, position, _ = items[k]
        sign = -1 if index == 0 else 1   # phase 1 heaviest first, later phases lightest first
        return (index, sign*needs[k]['vram_gib'], sign*needs[k]['ram_gib'], position)

    free = {key: (float('inf') if capacity.get(key) is None else float(capacity[key])) for key in _PACKED}
    pending = sorted(range(len(items)), key=order)
    taken: Dict[int, Dict[str, float]] = {}
    results: Dict[int, Any] = {}

    def admission(k, running_count):
        """Ceiling and threads of attempt ``k`` entering now, so every later entrant keeps its reservation."""
        waiting: Dict[str, int] = {}
        for other in pending:
            name = items[other][2]['algorithm']
            waiting[name] = waiting.get(name, 0) + 1
        algorithm = items[k][2]['algorithm']
        waiting[algorithm] = waiting.get(algorithm, 0) + 1   # _co_runners counts the entering one out
        plain = {name: {'ram_gib': float((reservations.get(name) or {}).get('ram_gib') or 0),
                        'vram_gib': device_vram((reservations.get(name) or {}).get('vram_gib') or 0)}
                 for name in set(waiting) | {algorithm}}
        others = _co_runners(algorithm, plain, {key: free[key] for key in ('ram_gib', 'vram_gib')},
                             slots=limit - running_count - 1, counts=waiting)
        threads = max(1, int(free['cpu_count'])//(1 + others['count'])) if free['cpu_count'] != float('inf') else None
        grant = {'cpu_count': float(threads or 1),
                 'ram_gib': free['ram_gib'] - others['ram_gib'], 'vram_gib': free['vram_gib'] - others['vram_gib']}
        execution = dict(items[k][2].get('execution') or {})
        if threads is not None:
            execution['torch_threads'] = threads
        if capacity.get('ram_gib') is not None and plain[algorithm]['ram_gib'] > 0:
            execution['worker_ram_gib'] = grant['ram_gib']
        if capacity.get('vram_gib') is not None and plain[algorithm]['vram_gib'] > 0:
            # The allocator gets the device grant minus this attempt's own CUDA context.
            allocator = grant['vram_gib'] - CUDA_CONTEXT_GIB
            execution['worker_vram_gib'] = allocator
            execution['cuda_memory_fraction'] = 1.0 if limit <= 1 else cuda_fraction(allocator, capacity)
        # The pool holds what it granted, not only the reservation: the ceilings of the running attempts
        # never add up to more than the capacity, so a later entrant always finds its own grant free.
        held = {key: (max(needs[k][key], grant[key]) if capacity.get(key) is not None and plain[algorithm][key] > 0
                      else needs[k][key]) for key in ('ram_gib', 'vram_gib')}
        return grant, held, dict(items[k][2], execution=execution)

    consecutive_failures, halted = 0, False
    if limit >= 1 and items:
        with executor_factory(max_workers=limit) as executor:
            running: Dict[Any, int] = {}
            while (pending and not halted) or running:
                for k in (list(pending) if not halted else []):
                    if len(running) >= limit:
                        break
                    if all(needs[k][key] <= free[key] + 1e-9 for key in _PACKED):
                        pending.remove(k)
                        grant, held, treatment = admission(k, len(running))
                        # The pool holds each attempt's granted ceilings and the threads it was given.
                        taken[k] = {'ram_gib': held['ram_gib'], 'vram_gib': held['vram_gib'],
                                    'cpu_count': grant['cpu_count']}
                        for key in _PACKED:
                            free[key] -= taken[k][key]
                        running[executor.submit(guarded, treatment)] = k
                if not running:
                    for k in pending:
                        treatment = items[k][2]
                        results[k] = {'treatment_id': treatment.get('treatment_id'), 'training_complete': False,
                                      'error': f"insufficient_resources:{treatment['algorithm']}:reservation"}
                    pending = []
                    break
                done, _ = wait(list(running), return_when=FIRST_COMPLETED)
                for future in done:
                    k = running.pop(future)
                    results[k] = future.result()
                    for key in _PACKED:
                        free[key] += taken[k][key]
                    if treatment_done(results[k]):
                        consecutive_failures, halted = 0, False
                    else:
                        consecutive_failures += 1
                        halted = consecutive_failures >= STOP_AFTER_CONSECUTIVE_FAILURES
            for k in pending:   # never admitted: the reason is recorded, not left blank (D-M3-23)
                treatment = items[k][2]
                results[k] = {'treatment_id': treatment.get('treatment_id'), 'training_complete': False,
                              'error': f'not_admitted:{STOP_AFTER_CONSECUTIVE_FAILURES}_consecutive_failures'}
    shown = cut + 1 if cut < len(phases) else len(phases)
    for index in range(shown):
        phase = phases[index]
        entry = {'algorithms': list(phase['algorithms']), 'workers': limits[index] if index >= cut else limit,
                 'results': [results[k] for k in range(len(items)) if items[k][0] == index and k in results],
                 'failed': []}
        entry['failed'] = [r.get('treatment_id') for r in entry['results'] if not treatment_done(r)]
        report['phases'].append(entry)
    first_failed = next((index for index, entry in enumerate(report['phases']) if entry['failed']), None)
    if first_failed is not None:
        report.update(stopped_at_phase=first_failed, status='incomplete')
    elif cut < len(phases):
        report.update(stopped_at_phase=cut, status='insufficient_resources')
    return report


# SPEC-018 D-18.35 (factura_v31, 2026-12-18): the disk is a shared resource too. The pool admitted by RAM, VRAM and CPU
# until the Colab disk was full and the three chains stopped. Measured on that campaign (drive_sync manifest, 21:39 UTC):
# 0.21 GiB per episode in MAAC (3.94 GiB at episode 19) and 0.21-0.28 in MATD3, plain trace included.
DISK_GIB_PER_EPISODE = 0.25
DISK_GIB_BASE = 0.75
# SPEC-018 D-18.39 (owner 2026-12-22: «la resevra es mucho de 25»): 12 GiB. The running attempts' remaining writes are
# already counted one by one (_disk_left_to_write, measured on disk); the reserve covers only what is outside them:
# finished attempts compressing their trace (12 HAPPO attempts closed together on 2026-12-22), Drive uploads and
# evaluations. 5 GiB would not cover one such wave; 25 GiB held back slots with 88-94 GiB free.
DISK_RESERVE_GIB = 12.0          # left free: pending Drive uploads, evaluations, finished attempts being compressed
DISK_WAIT_SECONDS = 3600.0       # with nothing running, how long the pool waits for Drive to free space
DISK_USED_CACHE_SECONDS = 60.0


# SPEC-018 D-18.39 (owner 2026-12-22: «porque esat lento el MATD3 ... no se peude mejoarra sin perder nada»): the order
# of entry, never the training. factura_v31 measured MATD3 at ~2 steps/s per attempt, HAPPO at 3-4 and MAAC at 10-13,
# with the same stages; the fair turn of D-18.27 gave MATD3 one third of the slots, so its chain alone would set the
# end of the campaign days after HAPPO and MAAC were done. A chain below CHAIN_MIN_RUNNING attempts running enters
# first (no chain waits, D-18.27); above it, the chain with the most pending work (pending episodes x its measured
# seconds per episode) goes first, the longest-processing-time rule. The networks, seeds, hyperparameters and
# checkpoints of every attempt are unchanged; without a measured pace for every waiting chain the fair turn stays.
CHAIN_MIN_RUNNING = 3


def disk_need_gib(treatment: Mapping[str, Any]) -> float:
    """Local disk one attempt takes at its largest, just before it compresses its trace (D-M3-70)."""
    return DISK_GIB_BASE + DISK_GIB_PER_EPISODE*float(treatment.get('episodes') or 0)


class SharedPool:
    """One device shared by the independent chains of a campaign (SPEC-018 D-18.29).

    Owner 2026-12-13: «el entrenamiento de toda la campaña de cada MADRL ... no debe esperar ninguno». Each algorithm
    runs its own chain of stages in its own thread and every stage it launches submits its attempts here. The
    measured capacity is one ledger for all of them, the same packing as ``_run_pool``: an attempt enters when its
    reservation fits what the running ones hold, with its RAM/VRAM ceiling and torch threads computed against the
    attempts still waiting (of every chain), and the pool holds that grant until it ends. Who enters: a chain with
    fewer than ``CHAIN_MIN_RUNNING`` attempts running goes first (``factura_v28`` admitted the largest VRAM first and
    left HAPPO without a turn, D-18.27); above that minimum, the chain with the most pending work, measured in seconds
    (D-18.39), and inside a chain an attempt cut by a disconnect resumes before a new one starts. A chain at its
    minimum leaves room for the chains below theirs, also for one that has not asked yet (``expect``, D-18.42). When
    a chain ends its share passes to the others. Three failures in a row of one launch stop that launch's new
    admissions (SPEC-015 D-M3-22), never another chain's.
    """

    def __init__(self, capacity: Mapping[str, Any], *, limit: int,
                 executor_factory: Callable[..., Any] = ThreadPoolExecutor,
                 disk_free_gib: Optional[Callable[[], float]] = None):
        import threading
        # SPEC-018 D-18.35: measured free disk (None: the disk is not a criterion of admission).
        self._disk_free_gib = disk_free_gib
        self._disk_blocked_at: Optional[float] = None
        self._disk_notice = False
        self.capacity = dict(capacity)
        self.limit = max(0, int(limit))
        self.free = {key: (float('inf') if self.capacity.get(key) is None else float(self.capacity[key]))
                     for key in _PACKED}
        self._cond = threading.Condition()
        self._pending: List[Dict[str, Any]] = []
        self._running: Dict[int, Dict[str, Any]] = {}
        self._admitted_at: Dict[str, int] = {}
        self._sequence = 0
        self._executor = executor_factory(max_workers=max(1, self.limit))
        self._dispatcher = None
        self._closed = False
        self._holders_waiting = 0
        self._wait_note: Optional[str] = None
        self.admissions: List[Dict[str, Any]] = []   # (chain, group, treatment) in order, for the record and tests
        self._expected: Dict[str, Dict[str, Any]] = {}   # chains that will still submit attempts (D-18.42)

    # -- room for the chains that ask late (SPEC-018 D-18.42) -------------------------------------------------------
    def expect(self, chain: str, needs: Mapping[str, Any], *, last_stage: str) -> None:
        """Announce a chain that will submit attempts, with what one of them reserves, until its ``last_stage``."""
        with self._cond:
            self._expected[str(chain)] = {
                'last_stage': str(last_stage),
                'needs': {'ram_gib': float(needs.get('ram_gib') or 0), 'vram_gib': device_vram(needs.get('vram_gib') or 0),
                          'cpu_count': 1.0}}

    def forget(self, chain: str) -> None:
        """The chain ended or stopped: its room goes to the others."""
        with self._cond:
            self._expected.pop(str(chain), None)
            self._cond.notify_all()

    def _kept_room(self, chain: str, *, unsubmitted_only: bool = False) -> Tuple[Dict[str, float], List[str]]:
        """Room the chains other than ``chain`` still need to reach their minimum, and which chains they are.

        A waiting chain counts the attempts it has pending; an expected one (still checking its finished attempts, or
        between two stages) counts up to the minimum. ``unsubmitted_only`` leaves out the attempts already pending.
        """
        running, waiting = self._running_by_chain(), {}
        for entry in self._pending:
            if not entry['batch']['halted']:
                waiting.setdefault(entry['chain'], []).append(entry['needs'])
        room, names = {key: 0.0 for key in _PACKED}, []
        for other in sorted(set(waiting) | set(self._expected)):
            missing = CHAIN_MIN_RUNNING - running.get(other, 0)
            if other == chain or missing <= 0:
                continue
            asked = waiting.get(other, [])[:missing]
            coming = [self._expected[other]['needs']]*(missing - len(asked)) if other in self._expected else []
            kept = coming if unsubmitted_only else asked + coming
            for needs in kept:
                for key in _PACKED:
                    room[key] += needs[key]
            if kept:
                names.append(other)
        return room, names

    def _leaves_room(self, entry) -> bool:
        """A chain at its minimum enters only if the chains below theirs keep their room; below it, always."""
        if self._running_by_chain().get(entry['chain'], 0) < CHAIN_MIN_RUNNING:
            return True
        room, _ = self._kept_room(entry['chain'])
        slots = self.limit - len(self._running) - 1
        return room['cpu_count'] <= slots and all(
            entry['needs'][key] + room[key] <= self.free[key] + 1e-9 for key in _PACKED if room[key] > 0)

    # -- what a launch submits ------------------------------------------------------------------------------------
    def run(self, phases, guarded, pool: Mapping[str, Any], report: Dict[str, Any]) -> Dict[str, Any]:
        """Run every treatment of ``phases`` through the shared ledger; same report shape as ``_run_pool``."""
        import threading
        chain = str(pool.get('chain') or 'campaign')
        stage = str(pool.get('stage') or '')
        reservations = pool.get('reservations') or {}
        priority = pool.get('priority') or {}
        treatments = [t for phase in phases for t in phase['treatments']]
        batch = {'left': len(treatments), 'results': {}, 'done': threading.Event(), 'failures': 0, 'halted': False}
        if not treatments:
            batch['done'].set()
        with self._cond:
            for order, treatment in enumerate(treatments):
                name = treatment['algorithm']
                reserved = reservations.get(name) or {}
                plain = {'ram_gib': float(reserved.get('ram_gib') or 0),
                         'vram_gib': device_vram(reserved.get('vram_gib') or 0)}
                entry = {'chain': chain, 'group': f'{stage}:{name}', 'algorithm': name, 'order': order,
                         'treatment': treatment, 'guarded': guarded, 'batch': batch, 'plain': plain,
                         'needs': {'ram_gib': plain['ram_gib'], 'vram_gib': plain['vram_gib'], 'cpu_count': 1.0},
                         'disk_used': pool.get('disk_used'),
                         'pace': pool.get('pace'),
                         'resumed': bool(priority.get(treatment.get('treatment_id')))}
                if self._closed:
                    self._finish(entry, {'treatment_id': treatment.get('treatment_id'), 'training_complete': False,
                                         'error': 'not_admitted:pool_closed'}, release=False)
                    continue
                if self.limit < 1 or any(entry['needs'][key] > self.capacity_of(key) + 1e-9
                                         for key in ('ram_gib', 'vram_gib')):
                    self._finish(entry, {'treatment_id': treatment.get('treatment_id'), 'training_complete': False,
                                         'error': f'insufficient_resources:{name}:reservation'}, release=False)
                    continue
                self._pending.append(entry)
            if stage and self._expected.get(chain, {}).get('last_stage') == stage:
                self._expected.pop(chain)      # its last launch: only the attempts it has pending keep room
            self._start()
            self._cond.notify_all()
        batch['done'].wait()
        results = [batch['results'][k] for k in range(len(treatments))]
        entry = {'algorithms': [a for phase in phases for a in phase['algorithms']], 'workers': self.limit,
                 'results': results, 'failed': [r.get('treatment_id') for r in results if not treatment_done(r)]}
        report['phases'].append(entry)
        if entry['failed']:
            report.update(stopped_at_phase=0, status='incomplete')
        return report

    def capacity_of(self, key: str) -> float:
        value = self.capacity.get(key)
        return float('inf') if value is None else float(value)

    def held(self, chain: str, *, slots: int, ram_gib_each: float):
        """Hold RAM for ``slots`` evaluation workers of ``chain`` (promotion, pilot evaluations); yields the count.

        An evaluation of one chain runs while the other chains train: it takes what fits now (at least one worker)
        from the same ledger, so evaluations and training never oversubscribe the RAM. While it waits, no new
        training attempt enters, so the RAM freed by an ending attempt reaches it. CPUs are not held: the torch
        threads of the running attempts already share them (SPEC-018 D-18.29).
        """
        import contextlib

        @contextlib.contextmanager
        def holding():
            each = max(0.0, float(ram_gib_each))
            wanted = max(1, int(slots))
            with self._cond:
                self._holders_waiting += 1
                try:
                    while True:
                        if self._closed:
                            raise RuntimeError('shared pool closed: no evaluation starts after a cancellation')
                        # RAM not measured (inf): every worker fits, as promotion_workers sizes it without RAM.
                        fits = (wanted if each <= 0 or self.free['ram_gib'] == float('inf')
                                else int((self.free['ram_gib'] + 1e-9)//each))
                        if fits >= 1 or not self._running:
                            break
                        self._cond.wait(timeout=5.0)
                finally:
                    self._holders_waiting -= 1
                count = max(1, min(wanted, fits))
                taken = 0.0 if self.free['ram_gib'] == float('inf') else min(count*each, max(0.0, self.free['ram_gib']))
                self.free['ram_gib'] -= taken
                self.admissions.append({'chain': str(chain), 'group': 'evaluation', 'treatment_id': None,
                                        'resumed': False, 'workers': count})
                self._cond.notify_all()
            try:
                yield count
            finally:
                with self._cond:
                    self.free['ram_gib'] += taken
                    self._cond.notify_all()

        return holding()

    # -- the dispatcher -------------------------------------------------------------------------------------------
    def _start(self) -> None:
        import threading
        if self._dispatcher is None:
            self._dispatcher = threading.Thread(target=self._dispatch, name='uc3m-shared-pool', daemon=True)
            self._dispatcher.start()

    def _running_by_chain(self) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for entry in self._running.values():
            counts[entry['chain']] = counts.get(entry['chain'], 0) + 1
        return counts

    def _pending_work(self) -> Optional[Dict[str, float]]:
        """Seconds of training each chain still has waiting (D-18.39); None when a waiting chain has no measured pace."""
        work: Dict[str, float] = {}
        for entry in self._pending:
            pace = entry.get('pace')
            if pace is None or not float(pace) > 0:
                return None
            work[entry['chain']] = (work.get(entry['chain'], 0.0)
                                    + float(pace)*max(1.0, float(entry['treatment'].get('episodes') or 1)))
        return work

    def _turn_order(self) -> List[Dict[str, Any]]:
        running = self._running_by_chain()
        work = self._pending_work()

        def key(e):
            count = running.get(e['chain'], 0)
            # D-18.27: a chain with few attempts running enters first; D-18.39: above the minimum, the most work first.
            if work is None or count < CHAIN_MIN_RUNNING:
                rank = (0, count)
            else:
                rank = (1, -work.get(e['chain'], 0.0))
            return rank + (0 if e['resumed'] else 1, self._admitted_at.get(e['chain'], -1), e['chain'], e['order'])
        return sorted(self._pending, key=key)

    def _say_why_waiting(self) -> None:
        """Say once why the next attempt waits (D-18.39); a new reason, or the same after an admission, is said again.

        Only a notice: whatever fails while composing or printing it (an output without UTF-8, a closed stream) is
        dropped, so the dispatcher thread that admits the attempts never stops because of it.
        """
        try:
            text = self._why_waiting()
            if text is not None and text != self._wait_note:
                print(f'[espera] {text}; {len(self._running)} entrenando', flush=True)
            self._wait_note = text
        except Exception:  # noqa: BLE001 - a notice never stops the admissions
            pass

    def _why_waiting(self) -> Optional[str]:
        if not self._pending:
            return None
        if self._holders_waiting:
            return 'una evaluación espera RAM: ningún intento nuevo entra hasta que la tenga'
        if len(self._running) >= self.limit:
            return f'todas las plazas ocupadas ({self.limit}, una por CPU)'
        head = next((e for e in self._turn_order() if not e['batch']['halted']), None)
        if head is None:
            return None
        names = {'ram_gib': 'RAM', 'vram_gib': 'memoria de GPU', 'cpu_count': 'CPU'}
        short = [f"{names[key]} (necesita {head['needs'][key]:.1f}, quedan {max(0.0, self.free[key]):.1f})"
                 for key in _PACKED if head['needs'][key] > self.free[key] + 1e-9]
        if short:
            return f"{head['group']} espera {', '.join(short)}"
        if not self._leaves_room(head):
            return f"{head['group']} cede el turno: se guarda sitio para {', '.join(self._kept_room(head['chain'])[1])}"
        return None

    def _grant(self, entry) -> Tuple[Dict[str, float], Dict[str, Any]]:
        """Ceiling and threads of ``entry`` entering now, so every waiting attempt keeps its reservation.

        SPEC-018 D-18.32 (factura_v30 on the H100, 2026-12-16; owner: «no voy a gastar recursos para entrenar uno
        solo»): the chains ask at different moments, so the attempts waiting now are not all the attempts that will
        run beside this one. The grant was every free GiB minus the waiting reservations: HAPPO's chain asked first,
        its first attempt took 148 GiB of RAM and nearly all the VRAM, its three attempts all the CPUs, and MATD3 and
        MAAC waited for HAPPO to end on an almost idle device. Now the attempt keeps its reservation plus an equal
        share of the slack with the slots nobody has claimed yet, and the CPUs are split among every open slot.
        With every open slot claimed by waiting attempts (or a single slot) the grant is the one of before.
        """
        waiting: Dict[str, int] = {}
        plain: Dict[str, Dict[str, float]] = {}
        for other in self._pending:
            waiting[other['group']] = waiting.get(other['group'], 0) + 1
            plain[other['group']] = {'ram_gib': other['plain']['ram_gib'], 'vram_gib': other['plain']['vram_gib']}
        group = entry['group']
        waiting[group] = waiting.get(group, 0) + 1
        plain[group] = dict(entry['plain'])
        others = _co_runners(group, plain, {key: self.free[key] for key in ('ram_gib', 'vram_gib')},
                             slots=self.limit - len(self._running) - 1, counts=waiting)
        # This attempt and the open slots no waiting attempt claims share the slack (SPEC-018 D-18.32).
        unclaimed = max(1, self.limit - len(self._running) - others['count'])
        kept, _ = self._kept_room(entry['chain'], unsubmitted_only=True)   # never shared out as slack (D-18.42)
        cpus = self.free['cpu_count']
        threads = (None if cpus == float('inf')
                   else max(1, int(cpus)//max(1, self.limit - len(self._running))))

        def share(key):
            free = self.free[key]
            if free == float('inf'):
                return free
            need = entry['needs'][key]
            return need + max(0.0, free - others[key] - kept[key] - need)/unclaimed

        grant = {'cpu_count': float(threads or 1), 'ram_gib': share('ram_gib'), 'vram_gib': share('vram_gib')}
        execution = dict(entry['treatment'].get('execution') or {})
        if threads is not None:
            execution['torch_threads'] = threads
        if self.capacity.get('ram_gib') is not None and entry['plain']['ram_gib'] > 0:
            execution['worker_ram_gib'] = grant['ram_gib']
        if self.capacity.get('vram_gib') is not None and entry['plain']['vram_gib'] > 0:
            allocator = grant['vram_gib'] - CUDA_CONTEXT_GIB
            execution['worker_vram_gib'] = allocator
            execution['cuda_memory_fraction'] = 1.0 if self.limit <= 1 else cuda_fraction(allocator, self.capacity)
        held = {key: (max(entry['needs'][key], grant[key])
                      if self.capacity.get(key) is not None and entry['plain'][key] > 0 else entry['needs'][key])
                for key in ('ram_gib', 'vram_gib')}
        held['cpu_count'] = grant['cpu_count']
        return held, dict(entry['treatment'], execution=execution)

    def _disk_left_to_write(self, entry) -> float:
        """GiB ``entry`` may still write: its need minus what its unfinished attempt already holds on disk."""
        import time
        need, measure = disk_need_gib(entry['treatment']), entry.get('disk_used')
        if measure is None:
            return need
        now = time.monotonic()
        if now - entry.get('disk_at', float('-inf')) >= DISK_USED_CACHE_SECONDS:
            try:
                entry['disk_gib'] = float(measure(entry['treatment']))/2**30
            except (OSError, ValueError):
                entry.setdefault('disk_gib', 0.0)
            entry['disk_at'] = now
        return max(0.0, need - entry['disk_gib'])

    def _disk_room_gib(self) -> float:
        """Free disk minus the reserve and what the running attempts may still write (SPEC-018 D-18.35)."""
        if self._disk_free_gib is None:
            return float('inf')
        return (float(self._disk_free_gib()) - DISK_RESERVE_GIB
                - sum(self._disk_left_to_write(entry) for entry in self._running.values()))

    def _blocked_by_disk(self, room: float) -> None:
        """Say it once, wait for running attempts or Drive uploads to free space, and give up only when idle."""
        import time
        if not self._disk_notice:
            self._disk_notice = True
            print(f'[disco] sin espacio para otro intento ({room:.0f} GiB tras la reserva): espera a que se libere; '
                  f'{len(self._running)} siguen entrenando', flush=True)
        if self._running:
            self._disk_blocked_at = None
            return
        now = time.monotonic()
        self._disk_blocked_at = now if self._disk_blocked_at is None else self._disk_blocked_at
        if now - self._disk_blocked_at < DISK_WAIT_SECONDS:
            return
        for entry in list(self._pending):
            self._pending.remove(entry)
            self._finish(entry, {'treatment_id': entry['treatment'].get('treatment_id'), 'training_complete': False,
                                 'error': 'insufficient_resources:disk'}, release=False)

    def _admit_what_fits(self) -> None:
        while self._pending and len(self._running) < self.limit and not self._holders_waiting:
            chosen = next((e for e in self._turn_order() if not e['batch']['halted']
                           and all(e['needs'][key] <= self.free[key] + 1e-9 for key in _PACKED)
                           and self._leaves_room(e)), None)
            if chosen is None:
                self._say_why_waiting()
                return
            if self._disk_free_gib is not None:
                # The turn is kept: the attempt whose turn it is waits for the disk, no other chain jumps ahead.
                room = self._disk_room_gib()
                if self._disk_left_to_write(chosen) > room + 1e-9:
                    self._blocked_by_disk(room)
                    self._wait_note = None
                    return
                self._disk_blocked_at, self._disk_notice = None, False
            self._pending.remove(chosen)
            self._wait_note = None
            held, treatment = self._grant(chosen)
            chosen['held'] = held
            for key in _PACKED:
                self.free[key] -= held[key]
            self._sequence += 1
            self._admitted_at[chosen['chain']] = self._sequence
            self._running[id(chosen)] = chosen
            self.admissions.append({'chain': chosen['chain'], 'group': chosen['group'],
                                    'treatment_id': treatment.get('treatment_id'), 'resumed': chosen['resumed']})
            future = self._executor.submit(chosen['guarded'], treatment)
            future.add_done_callback(lambda done, entry=chosen: self._ended(entry, done))
        if self._pending and (len(self._running) >= self.limit or self._holders_waiting):
            self._say_why_waiting()

    def _ended(self, entry, future) -> None:
        try:
            result = future.result()
        except BaseException as exc:  # noqa: BLE001 - guarded already records failures; this is a last resort
            result = {'treatment_id': entry['treatment'].get('treatment_id'), 'training_complete': False,
                      'error': f'{type(exc).__name__}: {exc}'}
        with self._cond:
            self._finish(entry, result, release=True)
            self._cond.notify_all()

    def _finish(self, entry, result, *, release: bool) -> None:
        if release:
            self._running.pop(id(entry), None)
            for key in _PACKED:
                self.free[key] += entry['held'][key]
        batch = entry['batch']
        batch['results'][entry['order']] = result
        if treatment_done(result):
            batch['failures'], batch['halted'] = 0, False
        elif 'insufficient_resources' not in str(result.get('error') or ''):
            batch['failures'] += 1
            if batch['failures'] >= STOP_AFTER_CONSECUTIVE_FAILURES and not batch['halted']:
                batch['halted'] = True
                for other in [e for e in self._pending if e['batch'] is batch]:
                    self._pending.remove(other)
                    batch['results'][other['order']] = {
                        'treatment_id': other['treatment'].get('treatment_id'), 'training_complete': False,
                        'error': f'not_admitted:{STOP_AFTER_CONSECUTIVE_FAILURES}_consecutive_failures'}
                    batch['left'] -= 1
        batch['left'] -= 1
        if batch['left'] <= 0:
            batch['done'].set()

    def _dispatch(self) -> None:
        with self._cond:
            while not self._closed:
                self._admit_what_fits()
                self._cond.wait(timeout=5.0)

    def close(self) -> None:
        """Stop admitting: every pending attempt ends as not admitted (its launch returns), running ones finish."""
        with self._cond:
            self._closed = True
            for entry in list(self._pending):
                # D-18.39: a third not-admitted attempt halts its launch and _finish already removed the rest of it.
                if entry not in self._pending:
                    continue
                self._pending.remove(entry)
                self._finish(entry, {'treatment_id': entry['treatment'].get('treatment_id'),
                                     'training_complete': False, 'error': 'not_admitted:pool_closed'},
                             release=False)
            self._cond.notify_all()
        self._executor.shutdown(wait=False)


def run_phases(phases: Sequence[Mapping[str, Any]], run_treatment: Callable[[Mapping[str, Any]], Mapping[str, Any]],
               *, workers: Union[int, Sequence[int]],
               executor_factory: Callable[..., Any] = ThreadPoolExecutor,
               pool: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Run each phase in parallel up to its worker limit; stop at the first incomplete phase.

    ``phases`` comes from ``group_by_phase``; ``workers`` is one limit for every
    phase or one per phase (from ``worker_limit``). A treatment that raises counts
    as not training_complete. Without ``pool`` a phase starts only when the previous
    one is complete. With ``pool`` (``reservations``, ``capacity`` and ``workers`` of
    the stage, owner 2026-11-29) every phase shares one pool and the phases only
    order who enters (``_run_pool``).
    """
    limits = [int(workers)]*len(phases) if isinstance(workers, int) else [int(w) for w in workers]
    if len(limits) != len(phases):
        raise ValueError('one worker limit per phase is required')

    def guarded(treatment):
        try:
            return dict(run_treatment(treatment))
        except Exception as exc:  # noqa: BLE001 - recorded as a failed treatment
            return {'treatment_id': treatment.get('treatment_id'), 'training_complete': False,
                    'error': f'{type(exc).__name__}: {exc}'}

    report: Dict[str, Any] = {'phases': [], 'stopped_at_phase': None, 'status': 'training_complete'}
    if pool is not None and pool.get('shared') is not None:
        # SPEC-018 D-18.29: the launch of one chain, inside the pool every chain of the campaign shares.
        return pool['shared'].run(phases, guarded, pool, report)
    if pool is not None:
        return _run_pool(phases, guarded, limits, pool, executor_factory, report)
    for index, (phase, limit) in enumerate(zip(phases, limits)):
        entry = {'algorithms': list(phase['algorithms']), 'workers': limit, 'results': [], 'failed': []}
        report['phases'].append(entry)
        if limit < 1:
            report.update(stopped_at_phase=index, status='insufficient_resources')
            return report
        if phase['treatments']:
            with executor_factory(max_workers=limit) as executor:
                entry['results'] = list(executor.map(guarded, phase['treatments']))
        entry['failed'] = [r.get('treatment_id') for r in entry['results'] if not treatment_done(r)]
        if entry['failed']:
            report.update(stopped_at_phase=index, status='incomplete')
            return report
    return report
