"""Seed-level statistics of the fresh campaign (design section 8; SPEC-015 D-M3-28).

The replication unit is one independent training per seed: hours, buildings,
episodes or different KPI never add replicas. Endpoints are the axis gains of
their own scenario (flexibility in E1, CO2 in E2, cost in E3). Families are
fixed in advance for the k algorithms of the campaign
(``FrozenProtocol.for_algorithms``), each with its own Holm correction:
3 Friedman omnibus tests (p by within-block permutation), C(k,2) x 3 paired
Wilcoxon post hoc comparisons, k x 3 one-sample contrasts of the gain against
the fresh RBC of the same episode (reference ``rbc``) and k x 3 one-sample
contrasts of the gain against the no-control reference of the same episode
(reference ``no_storage_reference``: same EV services and machines as the RBC,
battery never dispatched). With k = 3 (factura_v21: HAPPO, MATD3 and MAAC,
SPEC-015 D-M3-26) they are 3, 9, 9 and 9. Effect sizes are positive when the
first group of a pair (or the algorithm against its reference) is better; the
paired rank-biserial decides the direction, Cliff's delta is descriptive only.
A complete study with no detected difference is scientifically complete.
"""
from __future__ import annotations

import itertools
import math
import dataclasses
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import numpy as np

ROW_KEYS = {'campaign_id', 'algorithm', 'scenario', 'seed', 'split', 'endpoint', 'value', 'kpi_report_sha256'}
HV_REFERENCE = (-1.0, -1.0, -1.0)
AXES = ('flexibility', 'co2_emissions', 'energy_cost')
# SPEC-015 D-M3-28 (I5): the second confirmatory reference, the no-control trace of the same episode.
NO_CONTROL_REFERENCE = 'no_storage_reference'
REFERENCE_SUFFIX = '_vs_' + NO_CONTROL_REFERENCE


OBJECTIVE_OF_AXIS = {'flexibility': 'OE1', 'co2_emissions': 'OE2', 'energy_cost': 'OE3'}
# SPEC-015 D-M3-49: the 3x3 factorial (algorithm x scenario) observes the three axis gains in every scenario.
FACTORIAL_PREFIX = 'factorial_'
SCENARIOS = ('E1', 'E2', 'E3')
FACTORIAL_ENDPOINTS = tuple((scenario, FACTORIAL_PREFIX + axis) for scenario in SCENARIOS for axis in AXES)


def comparable_kpis() -> Dict[str, Tuple[str, Tuple[str, ...]]]:
    """axis -> (scenario, KPI names with a comparable baseline): 12/5/9 = 26 for CityLearn v3 (owner 2026-12-04).

    The single derivation is kpi_contract.comparable_kpi_names (catalog copy of
    citylearn/v3/objectives.py, fixed against CityLearn by test_kpi_catalog_complete).
    """
    from uc3m.application.evaluation.kpi_contract import comparable_kpi_names
    return comparable_kpi_names()


def rows_from_kpi_report(report: Mapping[str, object], *, report_sha256: str) -> List[Dict[str, object]]:
    """Seed rows of one fresh KPI report: the axis gain against the RBC, the axis gain against the
    no-control reference (``<axis>_vs_no_storage_reference``) and every comparable KPI gain of the
    objective formulated for the report's scenario (OE1/E1, OE2/E2, OE3/E3)."""
    context = report['context']
    base = {'campaign_id': context['campaign_id'], 'algorithm': context['algorithm'],
            'scenario': context['scenario'], 'seed': int(context['seed']), 'split': context['split'],
            'kpi_report_sha256': report_sha256}
    gains = {row['name']: row for row in report.get('comparable_kpi_gains') or []}
    rows = []
    for axis, (scenario, kpis) in comparable_kpis().items():
        if scenario != context['scenario']:
            continue
        rows.append(dict(base, endpoint=axis, value=(report.get('axis_gains') or {}).get(axis)))
        reference = ((report.get('axis_gains_by_reference') or {}).get(NO_CONTROL_REFERENCE) or {})
        rows.append(dict(base, endpoint=axis + REFERENCE_SUFFIX, value=reference.get(axis)))
        for kpi in kpis:
            item = gains.get(kpi) or {}
            rows.append(dict(base, endpoint=kpi, value=item.get('gain') if item.get('available') else None))
    for axis in AXES:      # D-M3-49: every axis in every scenario, for the 3x3 factorial
        rows.append(dict(base, endpoint=FACTORIAL_PREFIX + axis, value=(report.get('axis_gains') or {}).get(axis)))
    return rows


@dataclass(frozen=True)
class SeedTable:
    rows: Tuple[Mapping[str, object], ...]

    @classmethod
    def from_rows(cls, rows: Iterable[Mapping[str, object]]) -> 'SeedTable':
        rows = [dict(r) for r in rows]
        seen = set()
        for row in rows:
            if set(row) != ROW_KEYS:
                raise ValueError(f'a seed row has exactly {sorted(ROW_KEYS)}; got {sorted(row)}')
            value = row['value']
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))
                                      or not math.isfinite(float(value))):
                raise ValueError(f'seed row value must be a finite real or None (missing); got {value!r}')
            seed = row['seed']
            if isinstance(seed, bool) or not isinstance(seed, int) or seed <= 0:
                raise ValueError(f'seed must be a positive integer; got {seed!r}')
            digest = row['kpi_report_sha256']
            if not (isinstance(digest, str) and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest)):
                raise ValueError(f'kpi_report_sha256 must be a lowercase SHA-256 digest; got {digest!r}')
            key = (row['campaign_id'], row['algorithm'], row['scenario'], row['seed'], row['split'], row['endpoint'])
            if key in seen:
                raise ValueError(f'duplicate seed row {key}')
            seen.add(key)
        if len({r['campaign_id'] for r in rows}) > 1:
            raise ValueError('a seed table never mixes campaigns')
        return cls(tuple(rows))

    def values(self, algorithm, scenario, endpoint, split='validation_2024') -> Dict[int, Optional[float]]:
        return {int(r['seed']): r['value'] for r in self.rows if r['algorithm'] == algorithm
                and r['scenario'] == scenario and r['endpoint'] == endpoint and r['split'] == split}

    def n_seeds(self, algorithm, scenario, endpoint, split='validation_2024') -> int:
        return sum(1 for v in self.values(algorithm, scenario, endpoint, split).values() if v is not None)


def iqm(values: Sequence[float]) -> float:
    """Interquartile mean with fractional weights at the 25 % and 75 % cuts."""
    data = sorted(float(v) for v in values)
    n = len(data)
    cut = 0.25*n
    weights = []
    for i in range(n):
        lo, hi = max(i, cut), min(i + 1, n - cut)
        weights.append(max(0.0, hi - lo))
    return sum(w*x for w, x in zip(weights, data))/sum(weights)


def _vectorized_statistic(name):
    """Seed statistic along an axis, as scipy.stats.bootstrap(vectorized=True) calls it."""
    if name == 'mean':
        return lambda x, axis=-1: np.mean(x, axis=axis)
    if name == 'median':
        return lambda x, axis=-1: np.median(x, axis=axis)

    def interquartile_mean(x, axis=-1):
        data = np.sort(np.moveaxis(np.asarray(x, dtype=float), axis, -1), axis=-1)
        n = data.shape[-1]
        indices = np.arange(n, dtype=float)
        weights = np.maximum(0.0, np.minimum(indices + 1, n - 0.25*n) - np.maximum(indices, 0.25*n))
        return np.sum(data*weights, axis=-1)/weights.sum()
    return interquartile_mean


def bootstrap_interval(values: Sequence[float], *, statistic='mean', resamples=10000, seed=7001,
                       level=0.95) -> Dict[str, object]:
    """BCa bootstrap interval of a seed statistic, resampling whole seeds (SPEC-015 D-M3-28, m1).

    scipy.stats.bootstrap(method='BCa') with a fixed seed; a constant vector has the degenerate
    interval [v, v]. Should BCa be undefined (NaN acceleration on near-constant data) the
    percentile interval of the same resamples is returned and named in ``method``.
    """
    from scipy import stats
    data = np.asarray(values, dtype=float)
    if (data.ndim != 1 or not data.size or not np.all(np.isfinite(data))
            or type(resamples) is not int or resamples <= 0
            or isinstance(level, bool) or not isinstance(level, (int, float)) or not 0 < level < 1
            or statistic not in ('mean', 'median', 'iqm')):
        raise ValueError('invalid finite seed vector or confidence protocol')
    if np.all(data == data[0]):     # includes a single seed: no spread to resample
        return {'low': float(data[0]), 'high': float(data[0]), 'method': 'degenerate_constant'}
    import warnings
    function = _vectorized_statistic(statistic)
    for method in ('BCa', 'percentile'):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            result = stats.bootstrap((data,), function, vectorized=True, method=method, n_resamples=resamples,
                                     confidence_level=level, random_state=seed)
        low, high = float(result.confidence_interval.low), float(result.confidence_interval.high)
        if math.isfinite(low) and math.isfinite(high):
            return {'low': low, 'high': high, 'method': method}
    raise ValueError('bootstrap interval undefined for this seed vector')


def bootstrap_ci(values: Sequence[float], *, statistic='mean', resamples=10000, seed=7001, level=0.95):
    """(low, high) of ``bootstrap_interval``: BCa over whole seeds, never hours or episodes."""
    interval = bootstrap_interval(values, statistic=statistic, resamples=resamples, seed=seed, level=level)
    return interval['low'], interval['high']


def t_interval(values: Sequence[float], level=0.95) -> Tuple[float, float]:
    """Student t interval of the seed mean, reported next to the bootstrap one (SPEC-015 D-M3-28, m1)."""
    from scipy import stats
    data = np.asarray(values, dtype=float)
    if data.ndim != 1 or data.size < 2 or not np.all(np.isfinite(data)):
        raise ValueError('a t interval needs at least two finite seed values')
    mean = float(np.mean(data))
    if np.all(data == data[0]):
        return mean, mean
    low, high = stats.t.interval(level, data.size - 1, loc=mean, scale=stats.sem(data))
    return float(low), float(high)


def holm(p_values: Sequence[Optional[float]]) -> List[Optional[float]]:
    indexed = [(p, i) for i, p in enumerate(p_values) if p is not None]
    adjusted: List[Optional[float]] = [None]*len(p_values)
    running = 0.0
    m = len(indexed)
    for rank, (p, i) in enumerate(sorted(indexed)):
        running = max(running, min(1.0, (m - rank)*p))
        adjusted[i] = running
    return adjusted


def clip_gains(gains: Sequence[float]):
    clipped = tuple(min(1.0, max(-1.0, float(g))) for g in gains)
    saturated = tuple(AXES[i] for i, (a, b) in enumerate(zip(gains, clipped)) if a != b)
    return clipped, saturated


def hypervolume(points: Sequence[Sequence[float]], reference=HV_REFERENCE) -> float:
    """Exact 3-D hypervolume (maximization) of the union of boxes [reference, point]."""
    boxes = [tuple(max(r, p) for r, p in zip(reference, clip_gains(point)[0])) for point in points]
    grids = [sorted({reference[d]} | {b[d] for b in boxes}) for d in range(3)]
    volume = 0.0
    for i, j, k in itertools.product(*(range(len(g) - 1) for g in grids)):
        cell = (grids[0][i + 1], grids[1][j + 1], grids[2][k + 1])
        if any(all(cell[d] <= b[d] for d in range(3)) for b in boxes):
            volume += ((grids[0][i + 1] - grids[0][i])*(grids[1][j + 1] - grids[1][j])*(grids[2][k + 1] - grids[2][k]))
    return volume


@dataclass(frozen=True)
class FrozenProtocol:
    algorithms: Tuple[str, ...]
    seeds: Tuple[int, ...]
    endpoints: Tuple[Tuple[str, str], ...]   # (scenario, axis or KPI): every analysed endpoint
    split: str
    alpha: float
    resamples: int
    bootstrap_seed: int
    topsis_weights: Tuple[float, float, float]
    # The confirmatory families of the plan (3 omnibus, C(k,2) x 3 pairs, k x 3 versus RBC and k x 3 versus the
    # no-control reference for the k algorithms kept by for_algorithms; 9, 9 and 9 with k = 3) use the axis
    # endpoints; every comparable KPI is analysed in its own per-objective families.
    confirmatory_endpoints: Tuple[Tuple[str, str], ...] = (('E1', 'flexibility'), ('E2', 'co2_emissions'),
                                                           ('E3', 'energy_cost'))
    not_applicable_endpoints: Tuple[Tuple[str, str], ...] = ()
    # SPEC-015 D-M3-28 (I5): the axis gains against the no-control reference, one-sample family of their own.
    reference_endpoints: Tuple[Tuple[str, str], ...] = tuple(
        (scenario, axis + REFERENCE_SUFFIX) for scenario, axis in (('E1', 'flexibility'), ('E2', 'co2_emissions'),
                                                                   ('E3', 'energy_cost')))
    # SPEC-015 D-M3-28 (m3): within-block permutations of the confirmatory Friedman test.
    permutations: int = 20000
    permutation_seed: int = 7002

    @classmethod
    def default(cls) -> 'FrozenProtocol':
        kpi_endpoints = tuple((scenario, kpi) for scenario, kpis in comparable_kpis().values() for kpi in kpis)
        axes = (('E1', 'flexibility'), ('E2', 'co2_emissions'), ('E3', 'energy_cost'))
        references = tuple((scenario, axis + REFERENCE_SUFFIX) for scenario, axis in axes)
        # The three MADRL of the thesis in canonical order (SPEC-015 D-M3-26); a campaign restricts it with
        # for_algorithms.
        return cls(('HAPPO', 'MATD3', 'MAAC'), tuple(range(1001, 1013)),
                   axes + references + kpi_endpoints + FACTORIAL_ENDPOINTS,
                   'validation_2024', 0.05, 10000, 7001, (1/3, 1/3, 1/3), axes)

    @classmethod
    def for_algorithms(cls, algorithms: Iterable[str], **changes) -> 'FrozenProtocol':
        """The default protocol restricted to a campaign's algorithms, in the canonical order (SPEC-015 D-M3-26:
        the thesis compares HAPPO, MATD3 and MAAC)."""
        default = cls.default()
        chosen = set(algorithms)
        unknown = chosen - set(default.algorithms)
        if unknown or len(chosen) < 2:
            raise ValueError(f'a campaign compares at least two known algorithms, got {sorted(chosen)}')
        return dataclasses.replace(default, algorithms=tuple(a for a in default.algorithms if a in chosen), **changes)


@dataclass
class ScientificReport:
    coverage: Dict[str, object]
    seed_statistics: List[Dict[str, object]] = field(default_factory=list)
    test_families: Dict[str, List[Dict[str, object]]] = field(default_factory=dict)
    decisions: Dict[str, object] = field(default_factory=dict)
    limitations: List[str] = field(default_factory=list)
    kpi_families: Dict[str, Dict[str, List[Dict[str, object]]]] = field(default_factory=dict)
    battery: List[Dict[str, object]] = field(default_factory=list)
    factorial: Dict[str, object] = field(default_factory=dict)

    def as_dict(self):
        return {'schema_version': 1, 'coverage': self.coverage, 'seed_statistics': self.seed_statistics,
                'test_families': self.test_families, 'kpi_families': self.kpi_families, 'battery': self.battery,
                'factorial': self.factorial, 'decisions': self.decisions, 'limitations': self.limitations}


def kendall_w(matrix) -> Optional[float]:
    """Kendall's W of a seeds x algorithms matrix (concordance of the Friedman ranks)."""
    from scipy.stats import rankdata
    data = np.asarray(matrix, dtype=float)
    if data.ndim != 2 or not np.all(np.isfinite(data)):
        raise ValueError('Kendall W requires a finite seeds x algorithms matrix')
    n, k = data.shape
    if n < 2 or k < 2 or np.all(data == data.flat[0]):
        return 0.0
    ranks = np.apply_along_axis(rankdata, 1, data)
    spread = np.sum((ranks.sum(axis=0) - n*(k + 1)/2.0)**2)
    # Each tied group of size t reduces the available rank variation by t^3-t.
    # This gives W = corrected Friedman chi-square / (n*(k-1)).
    ties = 0
    for row in data:
        counts = np.unique(row, return_counts=True)[1]
        ties += int(np.sum(counts**3 - counts))
    denominator = n**2*(k**3 - k) - n*ties
    if denominator == 0:  # every seed ties all algorithms, even at different levels
        return 0.0
    return float(12.0*spread/denominator)


def describe(values) -> Dict[str, object]:
    """Descriptive statistics of one algorithm's seed values (seeds are the replicas)."""
    from scipy import stats
    x = np.asarray(values, dtype=float)
    if x.ndim != 1 or not x.size or not np.all(np.isfinite(x)):
        raise ValueError('descriptive statistics require a nonempty finite vector')
    q1, median, q3 = (float(v) for v in np.percentile(x, [25, 50, 75]))
    mean = float(np.mean(x))
    std = float(np.std(x, ddof=1)) if x.size > 1 else None
    constant = bool(np.all(x == x[0]))
    return {'n': int(x.size), 'mean': mean, 'median': median, 'std': std,
            'variance': float(np.var(x, ddof=1)) if x.size > 1 else None,
            'uncertainty_status': 'estimated' if x.size > 1 else 'insufficient_replicas',
            'min': float(np.min(x)), 'max': float(np.max(x)), 'q1': q1, 'q3': q3, 'iqr': q3 - q1,
            'cv': std/abs(mean) if std is not None and abs(mean) > 1e-12 else None,
            'skewness': None if constant else float(stats.skew(x, bias=False)),
            'kurtosis_excess': None if constant else float(stats.kurtosis(x, bias=False)),
            'iqm': iqm(x)}


def normality(values) -> Dict[str, object]:
    """Normality of one algorithm's seed values: Shapiro-Wilk (thesis), Anderson-Darling and
    D'Agostino-Pearson K2 (complementary). Descriptive; the inferential choice of each comparison is
    made by ``assumptions`` (SPEC-015 D-M3-63)."""
    from scipy import stats
    x = np.asarray(values, dtype=float)
    if x.size < 3 or np.all(x == x[0]):
        return {'status': 'not_testable', 'reason': 'fewer than 3 values or constant'}
    shapiro = stats.shapiro(x)
    anderson = stats.anderson(x, dist='norm')
    out = {'status': 'ok', 'shapiro_wilk': {'statistic': float(shapiro.statistic), 'p_value': float(shapiro.pvalue)},
           'anderson_darling': {'statistic': float(anderson.statistic),
                                'critical_values': [float(v) for v in anderson.critical_values],
                                'significance_levels_pct': [float(v) for v in anderson.significance_level]}}
    if x.size >= 8:
        k2 = stats.normaltest(x)
        out['dagostino_pearson'] = {'statistic': float(k2.statistic), 'p_value': float(k2.pvalue),
                                    'note': 'kurtosis test is approximate for n < 20'}
    return out


def nonparametric_battery(matrix, algorithms, seeds, *, alpha: float) -> Dict[str, object]:
    """The project's full non-parametric battery (uc3m.multicriteria.stats_tests), one canonical
    implementation: independent-sample view and paired seed-block view of the same values.

    Complementary and exploratory: decisions use the confirmatory families of ``analyze_campaign``.
    The Kruskal-Wallis/Dunn leader of the independent view is ``exploratory_leader`` (D-M3-28, m7);
    the paired Wilcoxon aligns by seed id and carries Holm (m6).
    """
    from uc3m.multicriteria import stats_tests as st
    groups = {a: [float(v) for v in matrix[:, i]] for i, a in enumerate(algorithms)}
    by_seed = {a: {int(s): float(matrix[r, i]) for r, s in enumerate(seeds)} for i, a in enumerate(algorithms)}
    blocks = {f'seed_{s}': {a: float(matrix[r, i]) for i, a in enumerate(algorithms)} for r, s in enumerate(seeds)}
    independent = st.run_oe_battery(groups, higher_is_better=True, alpha=alpha, complementary=True,
                                    expected_n_seeds=len(seeds), paired_by_seed=by_seed)
    independent['exploratory_leader'] = independent.pop('winner')
    paired = {'friedman': st.friedman_test(blocks, alpha=alpha, higher_is_better=True),
              'nemenyi': st.nemenyi_posthoc(blocks, alpha=alpha, higher_is_better=True),
              'quade': st.quade_test(blocks, alpha=alpha, higher_is_better=True),
              'wilcoxon_pairs': st.pairwise_wilcoxon(by_seed, alpha=alpha)}
    return {'independent_view': independent, 'paired_seed_blocks': paired,
            'note': 'gains are oriented (higher favours the MADRL); seeds are the replicas; exploratory: '
                    'decisions use the paired Friedman/Wilcoxon families with Holm'}


def _degenerate(test, *args) -> bool:
    """The one identified case where no test is defined: no variation at all in what is compared."""
    data = [np.asarray(a, dtype=float) for a in args]
    if test == 'friedmanchisquare':   # all algorithm columns identical: every seed block is a tie
        return all(np.array_equal(data[0], column) for column in data[1:])
    return False


def _significant(p_value: Optional[float], alpha: float) -> bool:
    """A p-value that is not estimable (None, one seed) never counts as a detection."""
    return p_value is not None and p_value < alpha


def _friedman(matrix, protocol) -> Dict[str, object]:
    """Confirmatory Friedman row: permutation p (the decision) and the asymptotic p (information)."""
    from scipy import stats
    from uc3m.multicriteria.stats_tests import friedman_permutation_p
    if matrix.shape[0] < 2:     # one seed (pilot): no within-block variation to permute; the report refuses later
        return {'p_value': None, 'p_value_asymptotic': None, 'p_method': 'not_estimable_single_seed',
                'permutations': 0}
    if _degenerate('friedmanchisquare', *matrix.T):
        return {'p_value': 1.0, 'p_value_asymptotic': 1.0, 'p_method': 'degenerate_all_equal',
                'permutations': protocol.permutations}
    asymptotic = float(stats.friedmanchisquare(*matrix.T).pvalue)
    if math.isnan(asymptotic):
        raise ValueError('friedmanchisquare returned a NaN p-value on data with real differences')
    return {'p_value': friedman_permutation_p(matrix, permutations=protocol.permutations,
                                              seed=protocol.permutation_seed),
            'p_value_asymptotic': asymptotic, 'p_method': 'within_block_permutation',
            'permutations': protocol.permutations}


# --- SPEC-015 D-M3-63 (owner 2026-12-08: «primero las pruebas de normalidad; si no se cumplen, las no paramétricas,
# con todas las que existan para MADRL»): the test of each comparison is chosen by its assumptions. ---------------

def _shapiro_normal(values, alpha: float) -> Dict[str, object]:
    """Shapiro-Wilk of ``values``; normal unless rejected at ``alpha`` (fewer than 3 or constant: not testable)."""
    from scipy import stats
    x = np.asarray(values, dtype=float)
    if x.size < 3 or np.allclose(x, x[0]):
        return {'testable': False, 'normal': False, 'p_value': None}
    p = float(stats.shapiro(x).pvalue)
    return {'testable': True, 'normal': p >= alpha, 'p_value': p}


def mauchly(matrix) -> Dict[str, object]:
    """Mauchly's sphericity test and the Greenhouse-Geisser epsilon of a seeds x algorithms matrix."""
    from scipy import stats
    x = np.asarray(matrix, dtype=float)
    n, k = x.shape
    p = k - 1
    if n <= p or k < 3:
        return {'testable': False, 'p_value': None, 'epsilon_gg': 1.0}
    contrasts = np.linalg.qr(np.vstack([np.ones(k), np.eye(k)[:-1]]).T)[0][:, 1:]     # orthonormal, sum to 0
    s = np.cov(x @ contrasts, rowvar=False)
    trace = float(np.trace(s))
    if trace <= 0:
        return {'testable': False, 'p_value': None, 'epsilon_gg': 1.0}
    w = float(np.linalg.det(s)/((trace/p)**p))
    epsilon = min(1.0, trace**2/(p*float(np.trace(s @ s))))
    if w <= 0:
        return {'testable': True, 'w': w, 'p_value': 0.0, 'epsilon_gg': epsilon}
    chi2 = -(n - 1 - (2*p*p + p + 2)/(6*p))*math.log(w)
    df = p*(p + 1)/2 - 1
    return {'testable': True, 'w': w, 'chi2': chi2, 'df': df, 'p_value': float(stats.chi2.sf(chi2, df)),
            'epsilon_gg': epsilon}


def assumptions(matrix, alpha: float) -> Dict[str, object]:
    """Normality of the residuals of the additive seeds x algorithms model and of every paired difference, and
    sphericity; ``parametric`` when every normality check holds (sphericity is handled by Greenhouse-Geisser)."""
    x = np.asarray(matrix, dtype=float)
    residuals = (x - x.mean(axis=1, keepdims=True) - x.mean(axis=0, keepdims=True) + x.mean()).ravel()
    pairs = {f'{i}-{j}': _shapiro_normal(x[:, i] - x[:, j], alpha)
             for i, j in itertools.combinations(range(x.shape[1]), 2)}
    residual = _shapiro_normal(residuals, alpha)
    checks = [residual] + list(pairs.values())
    return {'alpha': alpha, 'residuals': residual, 'paired_differences': pairs, 'sphericity': mauchly(x),
            'parametric': all(c['testable'] and c['normal'] for c in checks)}


def _rm_anova(matrix, sphericity: Mapping) -> Dict[str, object]:
    """One-way repeated-measures ANOVA (algorithms within seeds) with the Greenhouse-Geisser correction."""
    from scipy import stats
    x = np.asarray(matrix, dtype=float)
    n, k = x.shape
    grand = x.mean()
    ss_treat = n*float(((x.mean(axis=0) - grand)**2).sum())
    ss_subject = k*float(((x.mean(axis=1) - grand)**2).sum())
    ss_error = float(((x - grand)**2).sum()) - ss_treat - ss_subject
    df_treat, df_error = k - 1, (k - 1)*(n - 1)
    if ss_error <= 0:
        return {'p_value': 1.0 if ss_treat == 0 else 0.0, 'f': None, 'p_method': 'degenerate'}
    f = (ss_treat/df_treat)/(ss_error/df_error)
    epsilon = float(sphericity.get('epsilon_gg') or 1.0)
    return {'p_value': float(stats.f.sf(f, epsilon*df_treat, epsilon*df_error)), 'f': f,
            'df': [df_treat, df_error], 'epsilon_gg': epsilon, 'partial_eta_squared': ss_treat/(ss_treat + ss_error),
            'p_method': 'f_greenhouse_geisser'}


def _paired_by_assumption(first, second, alpha: float) -> Dict[str, object]:
    """Paired comparison of first - second: paired t when the difference is normal (Shapiro-Wilk), else Wilcoxon.
    The rank-biserial and the median difference are always reported; ``favourable`` is the direction of the test
    used (mean difference for t, rank-biserial for Wilcoxon)."""
    from scipy import stats
    wilcoxon = _paired(first, second)
    difference = np.asarray(first, dtype=float) - np.asarray(second, dtype=float)
    check = _shapiro_normal(difference, alpha)
    if check['testable'] and check['normal']:
        sd = float(difference.std(ddof=1))
        mean = float(difference.mean())
        return {**wilcoxon, 'test': 'paired_t', 'p_value': float(stats.ttest_1samp(difference, 0.0).pvalue),
                'p_method': 'student_t', 'mean_difference': mean, 'cohen_dz': mean/sd if sd > 0 else None,
                'normality_of_difference': check, 'favourable': mean > 0,
                'wilcoxon_p_value': wilcoxon['p_value']}
    rb = wilcoxon['rank_biserial']
    return {**wilcoxon, 'test': 'wilcoxon_signed_rank', 'normality_of_difference': check,
            'mean_difference': float(difference.mean()), 'favourable': rb is not None and rb > 0}


def _paired(first, second) -> Dict[str, object]:
    """Wilcoxon of first - second (exact sign-flip with ties or zeros), paired rank-biserial and median."""
    from uc3m.multicriteria.stats_tests import wilcoxon_signed_rank
    result = wilcoxon_signed_rank(first, second)
    if result.get('status') not in ('ok', 'identical_samples'):
        raise ValueError(f"Wilcoxon failed on data with real differences: {result.get('status')}")
    return {'p_value': result['p_value'], 'p_method': result['p_method'], 'rank_biserial': result['rank_biserial'],
            'median_difference': result['median_difference']}


def _check_protocol(table: SeedTable, protocol: FrozenProtocol) -> None:
    endpoints = set(protocol.endpoints)
    structural_na = set(protocol.not_applicable_endpoints)
    if (not structural_na <= {('E3', 'price_signal_deviation')}
            or not structural_na <= endpoints or structural_na & set(protocol.confirmatory_endpoints)):
        raise ValueError('invalid structural endpoint inapplicability')
    if not set(protocol.reference_endpoints) <= endpoints or set(protocol.reference_endpoints) & structural_na:
        raise ValueError('the no-control reference endpoints must be analysed endpoints of the protocol')
    for row in table.rows:
        problems = []
        if row['algorithm'] not in protocol.algorithms:
            problems.append(f"algorithm {row['algorithm']}")
        if row['seed'] not in protocol.seeds:
            problems.append(f"seed {row['seed']}")
        if row['split'] != protocol.split:
            problems.append(f"split {row['split']}")
        if (row['scenario'], row['endpoint']) not in endpoints:
            problems.append(f"endpoint {row['scenario']}/{row['endpoint']}")
        if (row['scenario'], row['endpoint']) in structural_na and row['value'] is not None:
            problems.append('a structurally undefined endpoint cannot have a numeric value')
        if problems:
            raise ValueError(f"seed row outside the frozen protocol ({', '.join(problems)}): it is not an "
                             'extra replica')


RESIDUAL_TOLERANCE = 1e-12
ALIGN_DECIMALS = 12


def _two_way_anova(cube) -> Dict[str, Dict[str, object]]:
    """Balanced two-way ANOVA with interaction of a (a, b, n) array: SS, df, F, p and partial eta squared."""
    from scipy import stats
    a, b, n = cube.shape
    grand = cube.mean()
    cell = cube.mean(axis=2)
    first, second = cube.mean(axis=(1, 2)), cube.mean(axis=(0, 2))
    ss = {'algorithm': b*n*float(np.sum((first - grand)**2)), 'scenario': a*n*float(np.sum((second - grand)**2)),
          'interaction': n*float(np.sum((cell - first[:, None] - second[None, :] + grand)**2))}
    df = {'algorithm': a - 1, 'scenario': b - 1, 'interaction': (a - 1)*(b - 1)}
    ss_error, df_error = float(np.sum((cube - cell[:, :, None])**2)), a*b*(n - 1)
    # A residual that is only floating-point noise is no residual: it would give an enormous F and p ~ 0.
    ss_total = float(np.sum((cube - grand)**2))
    out = {}
    for effect in ss:
        if df_error <= 0 or ss_error <= RESIDUAL_TOLERANCE*max(ss_total, 1.0):
            out[effect] = {'ss': ss[effect], 'df': df[effect], 'df_error': df_error, 'f': None, 'p_value': None,
                           'partial_eta_squared': None, 'status': 'not_estimable_no_residual_variation'}
            continue
        f = (ss[effect]/df[effect])/(ss_error/df_error)
        out[effect] = {'ss': ss[effect], 'df': df[effect], 'df_error': df_error, 'f': float(f),
                       'p_value': float(stats.f.sf(f, df[effect], df_error)),
                       'partial_eta_squared': ss[effect]/(ss[effect] + ss_error), 'status': 'ok'}
    return out


def aligned_rank_transform(cube) -> Dict[str, Dict[str, object]]:
    """Aligned Rank Transform ANOVA (Wobbrock et al., 2011) of a balanced (algorithm, scenario, seed) array.

    For each effect the response is aligned (residual plus that effect's estimate), ranked with average ranks over
    every observation, and only that effect is read from the full-factorial ANOVA of the ranks.
    """
    from scipy.stats import rankdata
    cube = np.asarray(cube, dtype=float)
    grand = cube.mean()
    cell = cube.mean(axis=2, keepdims=True)
    first, second = cube.mean(axis=(1, 2), keepdims=True), cube.mean(axis=(0, 2), keepdims=True)
    residual = cube - cell
    estimates = {'algorithm': first - grand, 'scenario': second - grand,
                 'interaction': cell - first - second + grand}
    out = {}
    for effect, estimate in estimates.items():
        # Rounded so that floating-point residues never break a tie the data have (audit 2026-12-05).
        aligned = np.round(residual + np.broadcast_to(estimate, cube.shape), ALIGN_DECIMALS)
        ranks = rankdata(aligned, method='average').reshape(cube.shape)
        out[effect] = _two_way_anova(ranks)[effect]
    return out


def factorial_analysis(table: SeedTable, protocol: FrozenProtocol) -> Dict[str, object]:
    """3x3 factorial (algorithm x scenario) on each of the three axes and the relations between axes (D-M3-49).

    Cells are independent trainings (one per algorithm, scenario and seed), so the design is between-subjects with
    the seeds as replicas. Per axis: the 3x3 matrix of seed means with t intervals, and the ART ANOVA main effects
    and interaction, Holm over the 9 tests of the family. Between axes: Spearman correlation of the gains over every
    training, Holm over the 3 pairs. Complementary: the hypotheses are decided by the confirmatory families
    (SPEC-018 D-18.17), never by this family.
    """
    from scipy import stats
    algorithms, seeds = protocol.algorithms, protocol.seeds
    values = {}
    for axis in AXES:
        cube = [[[table.values(a, s, FACTORIAL_PREFIX + axis, protocol.split).get(seed) for seed in seeds]
                 for s in SCENARIOS] for a in algorithms]
        if any(v is None for plane in cube for row in plane for v in row):
            return {'status': 'not_evaluated', 'reason': f'missing factorial gains on {axis}'}
        values[axis] = np.asarray(cube, dtype=float)
    out = {'status': 'complete', 'design': f'{len(algorithms)}x{len(SCENARIOS)} between-subjects, '
                                           f'{len(seeds)} independent seeds per cell',
           'algorithms': list(algorithms), 'scenarios': list(SCENARIOS), 'role': 'complementary (does not decide HE)',
           'method': 'Aligned Rank Transform ANOVA (Wobbrock et al., 2011), Holm over 9 tests; Spearman between '
                     'axes, Holm over 3 pairs', 'axes': {}, 'tests': [], 'correlations': []}
    for axis, cube in values.items():
        cells = []
        for i, a in enumerate(algorithms):
            for j, s in enumerate(SCENARIOS):
                column = cube[i, j]
                cells.append({'algorithm': a, 'scenario': s, 'mean': float(np.mean(column)),
                              'median': float(np.median(column)),
                              'ci95_mean_t': list(t_interval(column)) if column.size >= 2 else None})
        out['axes'][axis] = {'cells': cells}
        for effect, row in aligned_rank_transform(cube).items():
            out['tests'].append({'axis': axis, 'effect': effect, **row})
    # Holm over the 9 tests of the family always: a test that cannot be estimated counts as p = 1 (never shrinks m).
    family = [1.0 if r['p_value'] is None else r['p_value'] for r in out['tests']]
    for row, adjusted in zip(out['tests'], holm(family)):
        adjusted = None if row['p_value'] is None else adjusted
        row['p_holm'] = adjusted
        row['significant'] = _significant(adjusted, protocol.alpha)
    flat = {axis: cube.reshape(-1) for axis, cube in values.items()}
    for x, y in itertools.combinations(AXES, 2):
        if np.all(flat[x] == flat[x][0]) or np.all(flat[y] == flat[y][0]):
            out['correlations'].append({'pair': f'{x}-{y}', 'spearman_rho': None, 'p_value': None,
                                        'n': int(flat[x].size), 'status': 'constant_axis'})
            continue
        rho, p = stats.spearmanr(flat[x], flat[y])
        out['correlations'].append({'pair': f'{x}-{y}', 'spearman_rho': float(rho), 'p_value': float(p),
                                    'n': int(flat[x].size), 'status': 'ok'})
    for row, adjusted in zip(out['correlations'], holm([r['p_value'] for r in out['correlations']])):
        row['p_holm'] = adjusted
    return out


def analyze_campaign(table: SeedTable, protocol: FrozenProtocol) -> ScientificReport:
    _check_protocol(table, protocol)
    # D-M3-49: the factorial endpoints are complementary; a missing factorial gain leaves factorial_analysis
    # 'not_evaluated' but never blocks the coverage of the confirmatory endpoints (audit 2026-12-05).
    applicable = tuple(e for e in protocol.endpoints if e not in protocol.not_applicable_endpoints
                       and not str(e[1]).startswith(FACTORIAL_PREFIX))
    missing = [f'{a}/{s}/seed_{seed}' for a in protocol.algorithms for s in sorted({s for s, _ in applicable})
               for seed in protocol.seeds if any(table.values(a, s, axis, protocol.split).get(seed) is None
                                                 for scen, axis in applicable if scen == s)]
    coverage = {'complete': not missing, 'missing': missing, 'expected_seeds': len(protocol.seeds),
                'replication_unit': 'independent training seed',
                'not_applicable_endpoints': [list(e) for e in protocol.not_applicable_endpoints]}
    report = ScientificReport(coverage, limitations=[
        'n=12 seeds per cell: limited power (paired Wilcoxon, two-sided: power about 0.67 for dz = 0.8 at '
        'alpha = 0.05 and 0.28 at alpha/9); absence of significance is not evidence of equivalence.',
        'One district and modeled climate/loads: no external geographic validation.'])
    if missing:
        report.decisions = {'scientifically_complete': False, 'algorithm_difference': 'not_evaluated',
                            'reason': 'missing treatments block acceptance'}
        return report
    from uc3m.multicriteria.stats_tests import cliffs_delta
    empty = {'omnibus': [], 'pairwise': [], 'versus_baseline': [], 'versus_no_storage_reference': []}
    families = {}            # family -> {'omnibus': [...], 'pairwise': [...], 'versus_baseline': [...], ...}
    confirmatory = set(protocol.confirmatory_endpoints)
    references = {(scenario, endpoint): endpoint[:-len(REFERENCE_SUFFIX)]
                  for scenario, endpoint in protocol.reference_endpoints}
    kpi_family = {kpi: OBJECTIVE_OF_AXIS[axis] for axis, (_, kpis) in comparable_kpis().items() for kpi in kpis}
    batteries = []
    for scenario, endpoint in applicable:
        if endpoint.startswith(FACTORIAL_PREFIX):     # analysed apart by factorial_analysis (D-M3-49)
            continue
        reference_axis = references.get((scenario, endpoint))
        name = ('confirmatory' if (scenario, endpoint) in confirmatory or reference_axis
                else f'kpi_{kpi_family.get(endpoint, "other")}')
        family = families.setdefault(name, {key: [] for key in empty})
        matrix = np.array([[table.values(a, scenario, endpoint, protocol.split)[seed] for a in protocol.algorithms]
                           for seed in protocol.seeds], dtype=float)
        for index, algorithm in enumerate(protocol.algorithms):
            column = matrix[:, index]
            interval = bootstrap_interval(column, statistic='mean', resamples=protocol.resamples,
                                          seed=protocol.bootstrap_seed)
            report.seed_statistics.append({
                'family': name, 'algorithm': algorithm, 'scenario': scenario, 'endpoint': endpoint,
                **describe(column), 'normality': normality(column),
                'ci95_mean': [interval['low'], interval['high']], 'ci95_mean_method': interval['method'],
                'ci95_mean_t': list(t_interval(column)) if column.size >= 2 else None})   # undefined for one seed
            contrast = {'algorithm': algorithm, 'scenario': scenario, 'endpoint': endpoint,
                        **_paired_by_assumption(column, np.zeros_like(column), protocol.alpha)}
            if reference_axis:
                family['versus_no_storage_reference'].append(dict(contrast, axis=reference_axis,
                                                                  reference=NO_CONTROL_REFERENCE))
            else:
                family['versus_baseline'].append(dict(contrast, reference='rbc'))
        if reference_axis:     # one-sample family only: algorithms are compared on the RBC-gain endpoint
            continue
        # SPEC-015 D-M3-63: the assumptions choose the omnibus: repeated-measures ANOVA (Greenhouse-Geisser) when
        # the residuals and every paired difference pass Shapiro-Wilk, else Friedman; both are always reported.
        checks = assumptions(matrix, protocol.alpha) if matrix.shape[0] >= 3 else {'parametric': False}
        friedman = _friedman(matrix, protocol)
        if checks.get('parametric'):
            omnibus = {**_rm_anova(matrix, checks['sphericity']), 'test': 'rm_anova_greenhouse_geisser',
                       'friedman_p_value': friedman['p_value']}
        else:
            omnibus = {**friedman, 'test': 'friedman'}
        family['omnibus'].append({'scenario': scenario, 'endpoint': endpoint, 'kendall_w': kendall_w(matrix),
                                  'assumptions': checks, **omnibus})
        for (i, a), (j, b) in itertools.combinations(enumerate(protocol.algorithms), 2):
            family['pairwise'].append({'pair': f'{a}-{b}', 'scenario': scenario, 'endpoint': endpoint,
                                       **_paired_by_assumption(matrix[:, i], matrix[:, j], protocol.alpha),
                                       'effect_direction': f'positive favours {a} (paired {a} - {b})',
                                       'cliffs_delta': cliffs_delta(matrix[:, i], matrix[:, j])})
        if not np.all(matrix == matrix.flat[0]):
            batteries.append({'family': name, 'scenario': scenario, 'endpoint': endpoint,
                              **nonparametric_battery(matrix, protocol.algorithms, protocol.seeds,
                                                      alpha=protocol.alpha)})
    for family in families.values():          # Holm within each family and test type
        for rows in family.values():
            for row, adjusted in zip(rows, holm([r['p_value'] for r in rows])):
                row['p_holm'] = adjusted
        omnibus_by_endpoint = {(r['scenario'], r['endpoint']): r['p_holm'] for r in family['omnibus']}
        for row in family['pairwise']:      # confirmatory only when its omnibus is significant after Holm
            row['confirmatory'] = (_significant(row['p_holm'], protocol.alpha)
                                   and _significant(omnibus_by_endpoint[(row['scenario'], row['endpoint'])],
                                                    protocol.alpha))
    main = families.get('confirmatory', {key: [] for key in empty})
    report.test_families = main
    report.kpi_families = {k: {key: rows for key, rows in v.items() if key != 'versus_no_storage_reference'}
                           for k, v in families.items() if k != 'confirmatory'}
    report.battery = batteries
    # Total audit 2026-12-08 (high): ``applicable`` leaves the factorial endpoints out on purpose, so the condition
    # looks at the protocol's endpoints; before, report.factorial was always {} and D-M3-49 never ran.
    if any(str(endpoint).startswith(FACTORIAL_PREFIX) for scenario, endpoint in protocol.endpoints
           if (scenario, endpoint) not in protocol.not_applicable_endpoints):
        report.factorial = factorial_analysis(table, protocol)
    detected = any(_significant(r['p_holm'], protocol.alpha) for r in main['omnibus'])
    report.decisions = {'scientifically_complete': True,
                        'algorithm_difference': 'detected' if detected else 'not_detected',
                        'kpi_differences_detected': sorted(
                            f"{r['scenario']}/{r['endpoint']}" for name, fam in families.items()
                            if name != 'confirmatory' for r in fam['omnibus'] if _significant(r['p_holm'], protocol.alpha)),
                        'winner_forced': False}
    return report
