"""SPEC-015 D-M3-50 (owner 2026-12-05): criteria beyond the KPI to choose among tied algorithms.

The owner's rule is "performance first": the algorithms whose hypervolume of axis means falls inside
the 95 % interval of the best one are tied on performance; among them, TOPSIS with equal weights over
four criteria decides. Every criterion is "lower is better" and is measured per algorithm:

* ``convergence_episodes`` - training episodes until the smoothed mean training reward
  (``reward_terms_mean.total`` of the ``train`` episodes) first reaches 95 % of its progress from the
  first episode to the final level (mean of the last 10 %); median over seeds, mean over scenarios. A
  run that never improves counts its whole budget.
* ``stability_dispersion`` - interquartile range across seeds of the validation gain of each axis in its
  scenario (the selection table itself), mean over the three axes.
* ``compute_hours`` - training wall-clock hours of the attempt (``train_wall_clock_s`` of
  learning_evidence.json, summed over resumes); median over the seeds whose every segment was timed,
  mean over scenarios.
* ``service_violation`` - validation shortfall of service: mean of the hot discomfort proportion and
  of one minus the EV departure success rate (kpi_report ``service``), over the measures that apply;
  mean over seeds and scenarios.
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence

DECISION = 'D-M3-50'
CRITERIA = ('convergence_episodes', 'stability_dispersion', 'compute_hours', 'service_violation')
# P-M3-50 (implementation rules pending the owner's confirmation): 95 % of the progress, the last 10 % of
# the training episodes as the final level, and the plain mean over scenarios.
CONVERGENCE_FRACTION = 0.95
FINAL_FRACTION = 0.10


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def convergence_episode(returns: Sequence[float], *, fraction: float = CONVERGENCE_FRACTION,
                        final_fraction: float = FINAL_FRACTION) -> Optional[int]:
    """Episodes until the trailing mean reaches ``fraction`` of the progress to the final level."""
    values = [float(r) for r in returns if _finite(r)]
    if len(values) != len(returns) or not values:
        return None
    window = max(1, math.ceil(final_fraction*len(values)))
    final = statistics.fmean(values[-window:])
    start = values[0]
    if final <= start:
        return len(values)
    target = start + fraction*(final - start)
    for index in range(len(values)):
        if statistics.fmean(values[max(0, index - window + 1):index + 1]) >= target:
            return index + 1
    return len(values)


def interquartile_range(values: Sequence[float]) -> float:
    ordered = sorted(float(v) for v in values)
    if len(ordered) < 2:
        return 0.0
    quartiles = statistics.quantiles(ordered, n=4, method='inclusive')
    return quartiles[2] - quartiles[0]


def service_shortfall(service: Mapping) -> Optional[float]:
    """Mean shortfall of the service measures that apply; None when none applies."""
    parts = []
    hot = (service or {}).get('discomfort_hot_proportion')
    if _finite(hot):
        parts.append(float(hot))
    ev = (service or {}).get('ev_departure_success_rate')
    if _finite(ev):
        parts.append(1.0 - float(ev))
    return statistics.fmean(parts) if parts else None


def service_of_report(kpi_report: Mapping) -> Dict[str, Optional[float]]:
    """The policy's own service measures, as kpi_report.json records them in ``service_gate.checks``."""
    checks = ((kpi_report or {}).get('service_gate') or {}).get('checks') or {}
    return {name: check.get('value') for name, check in checks.items() if isinstance(check, Mapping)}


def train_rewards(evidence: Mapping) -> List[float]:
    """Mean reward of each training episode (internal evaluations and warm-up excluded)."""
    rows = (evidence.get('supervision') or {}).get('episode_kpis') or []
    return [float((r.get('reward_terms_mean') or {}).get('total'))
            for r in rows if isinstance(r, dict) and r.get('evaluation') is not True
            and r.get('training_phase') == 'train' and _finite((r.get('reward_terms_mean') or {}).get('total'))]


def aggregate(per_scenario: Mapping[str, Sequence[float]], reducer) -> Optional[float]:
    """Reduce each scenario's seed values, then average the scenarios; None if any scenario is empty."""
    if not per_scenario or any(not values for values in per_scenario.values()):
        return None
    return statistics.fmean(reducer(list(values)) for values in per_scenario.values())


def topsis(matrix: Mapping[str, Mapping[str, float]], criteria: Sequence[str] = CRITERIA,
           weights: Optional[Sequence[float]] = None) -> Dict[str, float]:
    """Closeness of each alternative to the ideal, every criterion a cost (lower is better).

    Hwang and Yoon (1981): vector normalization, weighted (equal weights unless given), distance to the
    best and worst of each column. A column equal for all alternatives does not discriminate.
    """
    names = list(matrix)
    weights = list(weights) if weights is not None else [1.0/len(criteria)]*len(criteria)
    if len(weights) != len(criteria):
        raise ValueError('one weight per criterion')
    columns = {}
    for criterion, weight in zip(criteria, weights):
        values = [float(matrix[n][criterion]) for n in names]
        if not all(math.isfinite(v) for v in values):
            raise ValueError(f'{criterion}: TOPSIS needs finite values')
        norm = math.sqrt(sum(v*v for v in values))
        columns[criterion] = [weight*(v/norm if norm > 0 else 0.0) for v in values]
    closeness = {}
    for i, name in enumerate(names):
        best = math.sqrt(sum((col[i] - min(col))**2 for col in columns.values()))
        worst = math.sqrt(sum((col[i] - max(col))**2 for col in columns.values()))
        closeness[name] = worst/(best + worst) if best + worst > 0 else 0.5
    return closeness


def stability_from_table(table, protocol) -> Dict[str, float]:
    """Mean over axes of the across-seed IQR of each axis's validation gain in its scenario."""
    from uc3m.application.evaluation.fresh_analysis import AXES
    axis_scenario = {endpoint: scenario for scenario, endpoint in protocol.confirmatory_endpoints}
    result = {}
    for algorithm in protocol.algorithms:
        values = table.values  # (algorithm, scenario, endpoint, split) -> {seed: value}
        ranges = [interquartile_range([values(algorithm, axis_scenario[axis], axis, protocol.split)[seed]
                                       for seed in protocol.seeds]) for axis in AXES]
        result[algorithm] = statistics.fmean(ranges)
    return result


def attempt_criteria(attempts: Iterable, split: str, *,
                     require_full_split: bool = False) -> Dict[str, Dict[str, Optional[float]]]:
    """Convergence, compute cost and service shortfall per algorithm from the stage's attempts."""
    from uc3m.application.evaluation.results_catalog import read_evaluation_report
    convergence: Dict[str, Dict[str, List[float]]] = {}
    hours: Dict[str, Dict[str, List[float]]] = {}
    service: Dict[str, Dict[str, List[float]]] = {}
    for attempt in attempts:
        evidence_path = Path(attempt.attempt_root)/'learning_evidence.json'
        try:      # a criterion only describes: an unreadable record leaves this attempt without it (audit 2026-12-05)
            evidence = json.loads(evidence_path.read_text(encoding='utf-8')) if evidence_path.is_file() else {}
        except (OSError, ValueError):
            evidence = {}
        if not isinstance(evidence, dict):
            evidence = {}
        rewards = train_rewards(evidence)
        episodes = convergence_episode(rewards) if rewards else None
        learned = convergence.setdefault(attempt.algorithm, {}).setdefault(attempt.scenario, [])
        if episodes is not None:
            learned.append(float(episodes))
        seconds = evidence.get('train_wall_clock_s')
        timed = hours.setdefault(attempt.algorithm, {}).setdefault(attempt.scenario, [])
        if evidence.get('train_wall_clock_complete') is True and _finite(seconds):
            timed.append(float(seconds)/3600.0)
        # The same reading as the service gate of the selection (pipeline.service_gates_of_stage).
        measurement = read_evaluation_report(attempt, split, require_full_split=require_full_split)
        shortfall = (service_shortfall(service_of_report(measurement[0]))
                     if measurement is not None else None)
        measured = service.setdefault(attempt.algorithm, {}).setdefault(attempt.scenario, [])
        if shortfall is not None:
            measured.append(shortfall)
    # A scenario without any measure leaves the criterion missing (None): never the best value by default.
    algorithms = set(convergence) | set(hours) | set(service)
    return {a: {'convergence_episodes': aggregate(convergence.get(a, {}), statistics.median),
                'compute_hours': aggregate(hours.get(a, {}), statistics.median),
                'service_violation': aggregate(service.get(a, {}), statistics.fmean)}
            for a in algorithms}
