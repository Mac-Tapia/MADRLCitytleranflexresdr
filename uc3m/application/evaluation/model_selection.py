"""Best model selection: one winner, its basis and whether it carries a superiority claim.

Descriptive rule (fixed on validation, SPEC-015 D-M3-28 I1): highest hypervolume of the point of
per-axis seed means (oriented gains of E1, E2 and E3, common reference), ties broken by the lower
bootstrap standard error (each axis resampled independently) and then by algorithm id. It runs
only over a complete campaign whose eligible algorithms all report finite statistics over the
same positive number of verified seeds; algorithms that failed the service gate were removed
before (``excluded_by_service_gate``, I7). ``inferential_winner`` is set only when the evaluation
carries an omnibus test significant after Holm and a significant post hoc comparison of that
algorithm against every other on the three axes.

SPEC-015 D-M3-24 (owner 2026-12-03): ``winner`` always names one algorithm, the inferential
winner or else the descriptive candidate, and ``winner_basis`` says which evidence supports it.
D-M3-28 (I6): ``superiority_claim`` is true only with the inferential basis; a descriptive winner
is "seleccionado para despliegue, sin superioridad estadística" (SPEC-005 criterion 2).

D-M3-50 (owner 2026-12-05): the descriptive choice is "performance first". The algorithms whose
hypervolume of means falls inside the best one's 95 % interval are tied; when each carries the four
criteria of ``selection_criteria`` (convergence, stability, compute cost, service), TOPSIS with equal
weights picks among them (``winner_basis: descriptive_multicriteria``). Without a tie or without the
criteria the rule above stands, and the record says why (``multicriteria.status``).
"""
import math

ALPHA = 0.05
DESCRIPTIVE_CLAIM = 'seleccionado para despliegue, sin superioridad estadística'
INFERENTIAL_CLAIM = ('superioridad estadística: domina a cada otro algoritmo en los tres ejes '
                     '(Friedman-Holm y Wilcoxon-Holm confirmatorios)')


def _finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _inferential(evaluation: dict, candidates) -> tuple:
    inference = evaluation.get('inference')
    if not inference:
        return None, 'not_evaluated'
    p = inference.get('omnibus_p_holm')
    if not _finite_number(p) or not 0.0 <= p <= 1.0:
        raise ValueError('inference.omnibus_p_holm must be a finite p-value')
    winner = inference.get('winner')
    if p < ALPHA and inference.get('posthoc_significant') is True and winner in candidates:
        return winner, 'detected'
    return None, 'no_inferential_winner'


def performance_tied(ranked) -> list:
    """Algorithms whose hypervolume of means lies inside the best one's 95 % interval (D-M3-50, step 1)."""
    best_name, best_stats = ranked[0]
    interval = best_stats.get('hypervolume_ci95')
    if not (isinstance(interval, (list, tuple)) and len(interval) == 2 and all(_finite_number(v) for v in interval)):
        return [best_name]
    if float(interval[0]) > float(interval[1]):
        raise ValueError(f'{best_name}: inverted hypervolume interval {interval}')
    # The best one is always tied with itself, even when its bootstrap interval does not contain its point estimate.
    low = min(float(interval[0]), best_stats['hypervolume_of_means'])
    return [name for name, stats in ranked if stats['hypervolume_of_means'] >= low]


def _multicriteria(ranked) -> dict:
    """TOPSIS among the performance-tied algorithms (D-M3-50, step 2); never reorders the untied."""
    from uc3m.application.evaluation.selection_criteria import CRITERIA, topsis
    tied = performance_tied(ranked)
    stats = dict(ranked)
    base = {'rule': 'performance first: hypervolume inside the best 95 % interval, then TOPSIS (equal weights)',
            'criteria': list(CRITERIA), 'weights': [1.0/len(CRITERIA)]*len(CRITERIA), 'performance_tied': tied,
            'values': {n: stats[n].get('criteria') for n in tied}, 'closeness': None, 'winner': None}
    if len(tied) < 2:
        return {**base, 'status': 'no_tie'}
    missing = sorted(n for n in tied if not all(_finite_number((stats[n].get('criteria') or {}).get(c))
                                                 for c in CRITERIA))
    if missing:
        return {**base, 'status': f'criteria_missing:{",".join(missing)}'}
    closeness = topsis({n: stats[n]['criteria'] for n in tied})
    order = sorted(tied, key=lambda n: (-closeness[n], -stats[n]['hypervolume_of_means'],
                                        stats[n]['hypervolume_bootstrap_se'], n))
    return {**base, 'status': 'decided', 'closeness': closeness, 'winner': order[0]}


def select_best_model(evaluation: dict) -> dict:
    if not evaluation.get('campaign_complete'):
        raise ValueError("Cannot select best model from incomplete campaign")
    algorithms = evaluation['algorithms']
    excluded = evaluation.get('excluded_by_service_gate') or {}
    if not algorithms:
        # SPEC-015 D-M3-64 (owner 2026-12-08, «sí, las tres»): when the service gate excludes every MADRL the
        # selection is an explicit record without a winner, not an error that left no model_selection.json and
        # chapter 5 pending.
        return {'winner': None, 'winner_basis': 'none', 'reason': 'all_excluded_by_service_gate',
                'superiority_claim': False, 'claim': 'ningún MADRL pasa la compuerta de servicio; no hay ganador',
                'best_algorithm': None, 'descriptive_candidate': None, 'selection_kind': 'none',
                'inferential_winner': None, 'inferential_status': 'not_evaluated',
                'excluded_by_service_gate': excluded,
                'service_gate_status': evaluation.get('service_gate_status', 'not_checked'), 'ranking': []}
    seeds = set()
    for name, stats in algorithms.items():
        if not (_finite_number(stats.get('hypervolume_of_means'))
                and _finite_number(stats.get('hypervolume_bootstrap_se'))):
            raise ValueError(f"{name}: hypervolume statistics must be finite numbers")
        n_seeds = stats.get('n_seeds')
        if not isinstance(n_seeds, int) or isinstance(n_seeds, bool) or n_seeds <= 0:
            raise ValueError(f"{name}: n_seeds must be a positive count of verified runs")
        seeds.add(n_seeds)
    if len(seeds) != 1:
        raise ValueError(f"algorithms report different numbers of verified seeds: {sorted(seeds)}")
    ranked = sorted(
        algorithms.items(),
        key=lambda item: (-item[1]['hypervolume_of_means'], item[1]['hypervolume_bootstrap_se'], item[0]),
    )
    best_name, best_stats = ranked[0]
    inferential_winner, inferential_status = _inferential(evaluation, algorithms)
    multicriteria = _multicriteria(ranked)
    descriptive = multicriteria['winner'] or best_name
    # SPEC-015 D-M3-24 (owner 2026-12-03): the campaign always ends with one winner. It is the inferential winner
    # when the tests detect one (it dominates the others on the three axes); otherwise the highest hypervolume of
    # the axis means on validation, ties by lower bootstrap standard error and then algorithm id (D-M3-28).
    # D-M3-50 (owner 2026-12-05): performance first; among the algorithms tied with the best one (hypervolume
    # inside its 95 % interval), TOPSIS with equal weights over convergence, stability, compute and service.
    winner = inferential_winner or descriptive
    inferential = inferential_winner is not None
    basis = ('inferential' if inferential else
             'descriptive_multicriteria' if multicriteria['winner'] else 'descriptive_hypervolume')
    return {
        'winner': winner,
        'winner_basis': basis,
        'superiority_claim': inferential,
        'claim': INFERENTIAL_CLAIM if inferential else DESCRIPTIVE_CLAIM,
        'best_algorithm': best_name,
        'descriptive_candidate': descriptive,
        'multicriteria': multicriteria,
        'selection_kind': 'descriptive',
        'inferential_winner': inferential_winner,
        'inferential_status': inferential_status,
        'hypervolume_of_means': best_stats['hypervolume_of_means'],
        'hypervolume_ci95': best_stats.get('hypervolume_ci95'),
        'hypervolume_bootstrap_se': best_stats['hypervolume_bootstrap_se'],
        'excluded_by_service_gate': excluded,
        'service_gate_status': evaluation.get('service_gate_status', 'not_checked'),
        'justification': (
            f"{best_name} has the highest hypervolume of the axis means "
            f"({best_stats['hypervolume_of_means']:.4f}, bootstrap SE "
            f"{best_stats['hypervolume_bootstrap_se']:.4f}); tied on performance: "
            f"{', '.join(multicriteria['performance_tied'])}; multicriteria: {multicriteria['status']}"
            f"{' -> ' + descriptive if multicriteria['winner'] else ''}; descriptive candidate {descriptive}, "
            f"inferential status: {inferential_status}"
        ),
        'ranking': [{'algorithm': name, **stats} for name, stats in ranked],
    }
