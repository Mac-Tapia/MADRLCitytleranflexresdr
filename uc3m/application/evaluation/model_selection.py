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


def select_best_model(evaluation: dict) -> dict:
    if not evaluation.get('campaign_complete'):
        raise ValueError("Cannot select best model from incomplete campaign")
    algorithms = evaluation['algorithms']
    excluded = evaluation.get('excluded_by_service_gate') or {}
    if not algorithms:
        raise ValueError(f"no candidate passes the service gate (excluded: {sorted(excluded)})")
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
    # SPEC-015 D-M3-24 (owner 2026-12-03): the campaign always ends with one winner. It is the inferential winner
    # when the tests detect one (it dominates the others on the three axes); otherwise the highest hypervolume of
    # the axis means on validation, ties by lower bootstrap standard error and then algorithm id (D-M3-28).
    winner = inferential_winner or best_name
    inferential = inferential_winner is not None
    return {
        'winner': winner,
        'winner_basis': 'inferential' if inferential else 'descriptive_hypervolume',
        'superiority_claim': inferential,
        'claim': INFERENTIAL_CLAIM if inferential else DESCRIPTIVE_CLAIM,
        'best_algorithm': best_name,
        'descriptive_candidate': best_name,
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
            f"{best_stats['hypervolume_bootstrap_se']:.4f}); descriptive candidate, "
            f"inferential status: {inferential_status}"
        ),
        'ranking': [{'algorithm': name, **stats} for name, stats in ranked],
    }
