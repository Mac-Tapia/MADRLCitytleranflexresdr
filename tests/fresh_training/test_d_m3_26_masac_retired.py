"""SPEC-015 D-M3-26 (owner, 2026-12-03): the thesis compares exactly three MADRL, HAPPO, MATD3 and MAAC.

The retired algorithm is absent from everything active: the campaign, the native plan, the algorithm factory, the
built-in backends of the CityLearn v3 layer and the registered submodules. The layer stays universal: a new backend
still enters through ``register_backend``. The statistical protocol follows the campaign's algorithms.
"""
import configparser
import dataclasses
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
THESIS_ALGORITHMS = ['HAPPO', 'MATD3', 'MAAC']
RETIRED = 'MAS' + 'AC'   # spelled apart so a repository-wide search finds only the assertions of absence


def test_the_campaign_compares_happo_matd3_and_maac():
    assert CAMPAIGN['algorithms'] == THESIS_ALGORITHMS
    assert CAMPAIGN['training_phases'] == [THESIS_ALGORITHMS]   # D-M3-27: one phase


def test_the_domain_constant_is_the_three():
    from uc3m.domain.campaigns import ALGORITHMS
    assert tuple(ALGORITHMS) == tuple(THESIS_ALGORITHMS)


def test_the_native_plan_has_only_the_three():
    """The comparison still spans PPO (HAPPO), TD3 (MATD3) and a soft entropy actor-critic (MAAC)."""
    rows = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']
    assert RETIRED not in rows
    assert set(rows) == set(THESIS_ALGORITHMS)
    assert rows['MAAC']['fixed']['reward_scale'] == 100.0    # MAAC's inverse entropy temperature (Iqbal and Sha 2019)


def test_the_factory_does_not_offer_it():
    from uc3m.algorithms import factory
    assert not any(name.startswith(RETIRED) for name in factory._ALL_ALGOS)   # nor its MARLlib alias
    assert RETIRED not in factory._OFFPOLICY_ALGOS
    assert {'HAPPO', 'MATD3', 'MAAC'} <= factory._ALL_ALGOS
    with pytest.raises(ValueError):
        factory.AlgorithmFactory.create(RETIRED, env=None, cfg={})


def test_the_v3_layer_builds_in_exactly_the_three_and_stays_open():
    from citylearn.v3 import backend_contract as bc
    builtin = bc.registered_backends()
    assert RETIRED not in builtin
    assert set(THESIS_ALGORITHMS) <= set(builtin)
    assert {name: builtin[name].action_interface for name in THESIS_ALGORITHMS} == {
        'HAPPO': 'continuous', 'MATD3': 'continuous', 'MAAC': 'discrete_masked'}
    assert not (REPO/'CityLearn/scripts'/f'train_citylearn_v3_{RETIRED.lower()}.py').exists()
    assert not (REPO/'CityLearn/scripts'/f'{RETIRED.lower()}_runtime_optimizations.py').exists()
    extra = bc.MADRLBackend('EXTERNAL_TEST', 'discrete_masked', 'team', True, 'some.module:Adapter')
    try:
        bc.register_backend(extra)
        assert 'EXTERNAL_TEST' in bc.registered_backends()
    finally:
        bc.unregister_backend('EXTERNAL_TEST')


def test_external_marl_is_not_a_registered_submodule():
    parser = configparser.ConfigParser()
    parser.read(REPO/'.gitmodules', encoding='utf-8')
    paths = {parser[section].get('path') for section in parser.sections()}
    assert 'external/MARL' not in paths
    assert {'CityLearn', 'external/HARL', 'external/MAAC'} <= paths


def test_the_protocol_follows_the_campaign_algorithms():
    from uc3m.application.evaluation.fresh_analysis import FrozenProtocol
    protocol = FrozenProtocol.for_algorithms(['MAAC', 'HAPPO', 'MATD3'], split='test_2025')
    assert protocol.algorithms == ('HAPPO', 'MATD3', 'MAAC') and protocol.split == 'test_2025'
    assert dataclasses.replace(protocol, algorithms=FrozenProtocol.default().algorithms, split='validation_2024') \
        == FrozenProtocol.default()
    with pytest.raises(ValueError):
        FrozenProtocol.for_algorithms(['HAPPO'])
    with pytest.raises(ValueError):
        FrozenProtocol.for_algorithms(['HAPPO', 'QMIX'])


def test_no_check_compares_against_a_fixed_list():
    for path in ('uc3m/application/evaluation/analysis_acceptance.py', 'uc3m/application/evaluation/test_access.py',
                 'uc3m/application/evaluation/fresh_delivery.py'):
        source = (REPO/path).read_text(encoding='utf-8')
        assert 'FrozenProtocol.default()' not in source.replace('default = FrozenProtocol.default()', ''), path
