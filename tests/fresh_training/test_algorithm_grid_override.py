"""``hyperparameter_grid_override``: an algorithm narrows the shared grid (SPEC-015 D-M3-8).

Since SPEC-015 D-M3-24 (factura_v21) every algorithm restricts ``learning_rate`` with an override to its author's
rate and one neighbour: 8 candidates per algorithm (2 rates x 2 widths x 2 gammas). From D-M3-11 (factura_v16) to
factura_v20 the campaign searched the whole shared grid. The narrowing mechanism is also checked on a synthetic
configuration of the thesis's three MADRL (SPEC-015 D-M3-26)."""
import copy
import itertools
from pathlib import Path

from uc3m.application.training import fresh_campaign as fc

REPO = Path(__file__).resolve().parents[2]
CONFIG = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')
GRID = CONFIG['hyperparameter_grid']


def _all_candidates():
    return {f'c{i}': dict(zip(fc.HYPERPARAMETERS, v)) for i, v in
            enumerate(itertools.product(*(GRID[n] for n in fc.HYPERPARAMETERS)), 1)}


AUTHOR_LEARNING_RATE = {'HAPPO': 0.0005, 'MATD3': 0.0005, 'MAAC': 0.001}


def test_each_madrl_searches_its_author_rate_and_a_neighbour():
    """SPEC-015 D-M3-24 (factura_v21): 8 candidates per algorithm, its author's learning rate and one neighbour,
    both widths and the gammas 0.99 (every author) and 0.999 (the monthly bill)."""
    candidates = _all_candidates()
    assert GRID['gamma'] == [0.99, 0.999] and GRID['hidden_dimension'] == [128, 256]
    assert set(CONFIG['algorithms']) == set(AUTHOR_LEARNING_RATE)
    for name, author in AUTHOR_LEARNING_RATE.items():
        override = CONFIG['algorithms'][name]['hyperparameter_grid_override']
        assert set(override) == {'learning_rate'} and author in override['learning_rate'] and len(override['learning_rate']) == 2
        searched = fc.algorithm_candidates(name, candidates, CONFIG)
        assert len(searched) == 8, name
        assert {h['learning_rate'] for h in searched.values()} == set(override['learning_rate'])


def test_an_override_narrows_the_grid_and_keeps_the_labels():
    candidates = _all_candidates()
    narrowed = copy.deepcopy(CONFIG)
    narrowed['algorithms']['MAAC']['hyperparameter_grid_override'] = {'hidden_dimension': [128]}
    maac = fc.algorithm_candidates('MAAC', candidates, narrowed)
    assert maac and {h['hidden_dimension'] for h in maac.values()} == {128}
    assert all(candidates[label] == hyper for label, hyper in maac.items())        # labels c1.. unchanged
    assert len(maac) == len(candidates)//len(GRID['hidden_dimension'])
    # With a single width the pilot runs it (SPEC-015 D-M3-8); the campaign's own rows add no width.
    assert fc.single_candidate_arguments('MAAC', narrowed)[-1] == '128'
    assert all(fc.single_candidate_arguments(name, CONFIG) == [] for name in CONFIG['algorithms'])
