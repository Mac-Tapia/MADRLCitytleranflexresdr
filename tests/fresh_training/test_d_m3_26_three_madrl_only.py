"""SPEC-015 D-M3-26 (owner, 2026-12-03): the thesis compares exactly three MADRL, HAPPO, MATD3 and MAAC.

The retired algorithm is absent from everything active: the campaign, the native plan, the algorithm factory, the
built-in backends of the CityLearn v3 layer, the registered submodules, and every active file of the repository
(owner, 2026-12-15: no file, test or check names it). Its name is compared by the SHA-256 of each word
(uc3m/domain/retired_algorithms.py), so it is written in no active file, this one included. The layer stays universal: a new backend
still enters through ``register_backend``. The statistical protocol follows the campaign's algorithms.
"""
import configparser
import dataclasses
import subprocess
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
THESIS_ALGORITHMS = ['HAPPO', 'MATD3', 'MAAC']
# Active files: code, configurations, tests, notebooks, skills, governance and the thesis chapters. Dated history
# (specs, audits, plans, decisions, contribution logs, frozen campaign evidence) keeps its records.
ACTIVE_ROOTS = ('uc3m', 'tools', 'configs', 'tests', 'scripts', 'examples_madrl_v3', 'governance', 'docs/chapters',
                'external/README.md', 'README.md', 'AGENTS.md', 'CLAUDE.md', 'CityLearn/citylearn', 'CityLearn/scripts',
                'CityLearn/tests', 'CityLearn/README.md', 'CityLearn/CITYLEARN_V3_MADRL.md')


def test_the_campaign_compares_happo_matd3_and_maac():
    assert CAMPAIGN['algorithms'] == THESIS_ALGORITHMS
    assert CAMPAIGN['training_phases'] == [THESIS_ALGORITHMS]   # D-M3-27: one phase


def test_the_domain_constant_is_the_three():
    from uc3m.domain.campaigns import ALGORITHMS
    assert tuple(ALGORITHMS) == tuple(THESIS_ALGORITHMS)


def test_the_native_plan_has_only_the_three():
    """The comparison still spans PPO (HAPPO), TD3 (MATD3) and a soft entropy actor-critic (MAAC)."""
    rows = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']
    assert set(rows) == set(THESIS_ALGORITHMS)
    assert rows['MAAC']['fixed']['reward_scale'] == 100.0    # MAAC's inverse entropy temperature (Iqbal and Sha 2019)


def test_the_v3_layer_builds_in_exactly_the_three_and_stays_open():
    from citylearn.v3 import backend_contract as bc
    from uc3m.domain.retired_algorithms import names_retired_algorithm
    builtin = bc.registered_backends()
    assert not names_retired_algorithm(builtin)
    assert set(THESIS_ALGORITHMS) <= set(builtin)
    assert {name: builtin[name].action_interface for name in THESIS_ALGORITHMS} == {
        'HAPPO': 'continuous', 'MATD3': 'continuous', 'MAAC': 'discrete_masked'}
    assert not names_retired_algorithm(path.name for path in (REPO/'CityLearn/scripts').iterdir())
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


def _tracked(root: Path, paths):
    out = subprocess.run(['git', '-C', str(root), 'ls-files', '-z', '--', *paths], capture_output=True, check=True)
    return [root/p for p in out.stdout.decode('utf-8').split('\0') if p]


def test_no_active_file_names_the_retired_algorithm():
    from uc3m.domain.retired_algorithms import retired_algorithm_mentions
    parent = [p for p in ACTIVE_ROOTS if not p.startswith('CityLearn/')]
    citylearn = [p[len('CityLearn/'):] for p in ACTIVE_ROOTS if p.startswith('CityLearn/')]
    files = _tracked(REPO, parent) + _tracked(REPO/'CityLearn', citylearn)
    assert len(files) > 500
    found = []
    for path in files:
        if not path.is_file():
            continue
        relative = path.relative_to(REPO).as_posix()
        text = relative + '\n' + path.read_bytes().decode('utf-8', errors='ignore')
        if retired_algorithm_mentions(text):
            found.append(relative)
    assert found == [], found
