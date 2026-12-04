"""Power and interval coverage with n = 12 seeds (SPEC-015 D-M3-28, findings I8 and m1).

Monte Carlo with fixed seeds, cited by docs/chapters/cap3.md (sections 3.5 and 3.6):

* power of the two-sided exact Wilcoxon signed-rank test for paired differences d ~ N(dz, 1),
  at alpha = 0.05 and at the Holm floor alpha/9 of a family of 9 comparisons;
* coverage of the 95 % percentile bootstrap, BCa bootstrap and t-interval of the mean, for normal
  and lognormal(0, 1) data.

Usage: python -B tools/eval/power_coverage_n12.py [--power-reps 100000] [--coverage-reps 1000]
"""
import argparse
import itertools

import numpy as np
from scipy import stats

N = 12
POWER_SEED = 20261203
COVERAGE_SEED = 7001


def exact_null(n: int = N) -> np.ndarray:
    """All 2^n values of W+ under H0 (continuous differences, no ties)."""
    signs = np.array(list(itertools.product([0, 1], repeat=n)))
    return signs @ np.arange(1, n + 1)


def wilcoxon_power(dz: float, alpha: float, reps: int, rng, null) -> float:
    differences = rng.normal(dz, 1.0, size=(reps, N))
    ranks = stats.rankdata(np.abs(differences), axis=1)
    w_plus = (ranks * (differences > 0)).sum(1)
    lower = (null[None, :] <= w_plus[:, None]).mean(1)
    upper = (null[None, :] >= w_plus[:, None]).mean(1)
    p = np.minimum(1.0, 2 * np.minimum(lower, upper))
    return float(np.mean(p < alpha))


def coverage(draw, true_mean: float, reps: int, resamples: int = 2000) -> dict:
    rng = np.random.default_rng(COVERAGE_SEED)
    hits = {'percentile': 0, 'BCa': 0, 't': 0}
    for _ in range(reps):
        x = draw(rng)
        for method in ('percentile', 'BCa'):
            ci = stats.bootstrap((x,), np.mean, n_resamples=resamples, method=method,
                                 random_state=rng, vectorized=True).confidence_interval
            hits[method] += ci.low <= true_mean <= ci.high
        half = stats.t.ppf(0.975, N - 1) * x.std(ddof=1) / np.sqrt(N)
        hits['t'] += x.mean() - half <= true_mean <= x.mean() + half
    return {k: v / reps for k, v in hits.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--power-reps', type=int, default=100000)
    parser.add_argument('--coverage-reps', type=int, default=1000)
    args = parser.parse_args()
    null = exact_null()
    print(f'n = {N}; minimum exact two-sided p = {2 / 2 ** N:.6f}')
    rng = np.random.default_rng(POWER_SEED)
    for dz in (0.5, 0.8, 1.2):
        print(f'dz = {dz}: power alpha = 0.05 {wilcoxon_power(dz, 0.05, args.power_reps, rng, null):.3f}; '
              f'alpha/9 {wilcoxon_power(dz, 0.05 / 9, args.power_reps, rng, null):.3f}')
    if args.coverage_reps:
        for name, draw, mean in (('normal', lambda g: g.normal(0, 1, N), 0.0),
                                 ('lognormal', lambda g: g.lognormal(0, 1, N), float(np.exp(0.5)))):
            result = coverage(draw, mean, args.coverage_reps)
            print(f'{name}: coverage ' + ', '.join(f'{k} {v:.3f}' for k, v in result.items()))


if __name__ == '__main__':
    main()
