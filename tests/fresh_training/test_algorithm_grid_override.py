"""SPEC-015 D-M3-8 (retired by D-M3-11 in factura_v16): an algorithm may narrow the shared grid with
``hyperparameter_grid_override``. With sequence replay MASAC's 256 candidate needs 11 GiB, so the campaign searches
the whole grid for the 4 MADRL; the override mechanism stays and is checked on a synthetic configuration."""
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


def test_the_campaign_searches_the_whole_grid_for_the_four_madrl():
    candidates = _all_candidates()
    for name in ('HAPPO', 'MASAC', 'MATD3', 'MAAC'):
        assert 'hyperparameter_grid_override' not in CONFIG['algorithms'][name], name
        assert fc.algorithm_candidates(name, candidates, CONFIG) == candidates, name


def test_an_override_narrows_the_grid_and_keeps_the_labels():
    candidates = _all_candidates()
    narrowed = copy.deepcopy(CONFIG)
    narrowed['algorithms']['MASAC']['hyperparameter_grid_override'] = {'hidden_dimension': [128]}
    masac = fc.algorithm_candidates('MASAC', candidates, narrowed)
    assert masac and {h['hidden_dimension'] for h in masac.values()} == {128}
    assert all(candidates[label] == hyper for label, hyper in masac.items())        # labels c1.. unchanged
    assert len(masac) == len(candidates)//len(GRID['hidden_dimension'])
    # With a single width the pilot runs it (SPEC-015 D-M3-8).
    assert fc.single_candidate_arguments('MASAC', narrowed)[-1] == '128'


def test_masac_reserves_every_candidate_of_the_grid():
    row = CONFIG['algorithms']['MASAC']
    assert set(row['runtime_requirements']['min_vram_gib_by_rnn_hidden_dim']) == set(GRID['hidden_dimension'])
    assert any('sequence replay' in text for text in row['declared_limitations'])
