"""Seed-resampling parity against a transparent scalar reference (SPEC-015 D-M3-28, m1: BCa over whole seeds)."""
import numpy as np
import pytest
from scipy import stats

from uc3m.application.evaluation.fresh_analysis import bootstrap_ci, bootstrap_interval, iqm


@pytest.mark.parametrize('statistic', ['mean', 'median', 'iqm'])
@pytest.mark.parametrize('count', [3, 7, 12])
def test_seed_bootstrap_matches_the_scalar_resampling_rule(statistic, count):
    # Reference: scipy's BCa with a plain scalar statistic (vectorized=False), same seed and resamples.
    values = np.array([0.3*i-0.75 for i in range(count)])
    statistic_fn = {'mean': np.mean, 'median': np.median, 'iqm': iqm}[statistic]
    reference = stats.bootstrap((values,), statistic_fn, vectorized=False, method='BCa', n_resamples=211,
                                confidence_level=0.95, random_state=701).confidence_interval
    interval = bootstrap_interval(values, statistic=statistic, resamples=211, seed=701)
    if interval['method'] == 'BCa':
        expected = (float(reference.low), float(reference.high))
    else:   # BCa undefined (NaN acceleration): the percentile interval of the same resamples, named as such
        assert interval['method'] == 'percentile' and not np.all(np.isfinite([reference.low, reference.high]))
        percentile = stats.bootstrap((values,), statistic_fn, vectorized=False, method='percentile',
                                     n_resamples=211, confidence_level=0.95, random_state=701).confidence_interval
        expected = (float(percentile.low), float(percentile.high))
    assert bootstrap_ci(values, statistic=statistic, resamples=211, seed=701) == pytest.approx(expected, abs=1e-12)
    assert expected[0] <= statistic_fn(values) <= expected[1]


def test_a_constant_seed_vector_has_the_degenerate_interval():
    assert bootstrap_interval([0.4]*12) == {'low': 0.4, 'high': 0.4, 'method': 'degenerate_constant'}


@pytest.mark.parametrize('parameters', [{'resamples': 0}, {'resamples': False}, {'level': 0.0},
    {'level': 1.0}, {'level': float('nan')}, {'statistic': 'unregistered'}])
def test_invalid_confidence_protocol_is_refused(parameters):
    with pytest.raises(ValueError):
        bootstrap_ci([0.1, 0.2, 0.3], **parameters)
