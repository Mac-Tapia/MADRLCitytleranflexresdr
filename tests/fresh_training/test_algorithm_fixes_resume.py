"""WP-ALG audit A1 and M4 (2026-12-04): an exact resume continues the SAME run, and the legacy heuristic resume never
continues a run it cannot restore.

A1. The three launchers store ``episode_resume.run_fingerprint(args)`` (every trajectory argument) and
    ``episode_resume.code_fingerprint(algorithm, schema)`` (learner code, launcher glue, environment code and the
    dataset folder) with every episode checkpoint; ``load_checkpoint`` of each backend refuses a resume whose arguments,
    code or dataset differ, before anything is built. The launcher wiring itself is exercised by the exact-resume
    contracts (tests/contract/test_exact_resume_{happo,matd3,maac}.py).
M4. The heuristic resume restores weights only: under the campaign's registered state providers it fails explicitly;
    MAAC's ``init_from_save`` keeps the saved gamma/tau/reward scale/rates, so other requested values are refused.
"""
import argparse
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import episode_resume as er  # noqa: E402
import happo_exact_resume as hx  # noqa: E402
import maac_exact_resume as mx  # noqa: E402
import matd3_exact_resume as tx  # noqa: E402


def _fake_tree(root: Path, algorithm: str) -> Path:
    """One file for every code glob of the algorithm and a 2-file dataset folder (code_fingerprint reads them)."""
    groups = {**er.CODE_GROUPS['common'], **er.CODE_GROUPS[algorithm]}
    for patterns in groups.values():
        for pattern in patterns:
            path = root/pattern.replace('**/', '').replace('*', 'module')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# {pattern}\n', encoding='utf-8')
    schema = root/'data/split/schema.json'
    schema.parent.mkdir(parents=True, exist_ok=True)
    schema.write_text('{"buildings": {}}', encoding='utf-8')
    (schema.parent/'Building_1.csv').write_text('a,b\n1,2\n', encoding='utf-8')
    return schema


def _args(**overrides):
    values = dict(gamma=0.99, seed=901, scenario='E1', episodes=3, schema_path='x/schema.json', resume=False,
                  resume_exact=False, output_dir='out', torch_threads=1)
    values.update(overrides)
    return argparse.Namespace(**values)


def _checkpoint(output: Path, algorithm: str, run, code, **counters):
    er.save_episode_checkpoint(output, algorithm=algorithm, episode=1, modules={},
                               counters={**counters, **er.fingerprint_counters(run, code)})


LOADERS = {
    'MATD3': lambda output, args, code: tx.load_checkpoint(output, run=er.run_fingerprint(args), code=code),
    'MAAC': lambda output, args, code: mx.load_checkpoint(output, run=er.run_fingerprint(args), code=code),
    'HAPPO': lambda output, args, code: hx.load_checkpoint(output, args, code=code),
}


def _inputs(root: Path):
    """The run's input files outside the split folder: the scenario catalog and the frozen normalizer."""
    catalog, normalizer = root/'inputs/scenarios.yaml', root/'inputs/normalizer.json'
    catalog.parent.mkdir(parents=True, exist_ok=True)
    catalog.write_text('E1: {weights: [0.5, 0.3, 0.2]}\n', encoding='utf-8')
    normalizer.write_text('{"bounds": {"Building_1": {"x": [0, 1]}}}', encoding='utf-8')
    return catalog, normalizer


@pytest.fixture(params=sorted(LOADERS))
def stored(request, tmp_path, monkeypatch):
    algorithm = request.param
    schema = _fake_tree(tmp_path/'repo', algorithm)
    catalog, normalizer = _inputs(tmp_path)
    monkeypatch.setenv(er.SCENARIO_CATALOG_ENV, str(catalog))
    code = er.code_fingerprint(algorithm, schema, root=tmp_path/'repo', normalizer=normalizer)
    output = tmp_path/'run'
    _checkpoint(output, algorithm, er.run_fingerprint(_args()), code, target_episodes=3)
    return {'algorithm': algorithm, 'output': output, 'root': tmp_path/'repo', 'schema': schema, 'code': code,
            'catalog': catalog, 'normalizer': normalizer}


def test_the_same_run_resumes(stored):
    checkpoint = LOADERS[stored['algorithm']](stored['output'], _args(), stored['code'])
    assert checkpoint['episode'] == 1


def test_a_different_gamma_is_refused(stored):
    with pytest.raises(er.EpisodeResumeError, match=r"run arguments \['gamma'\].*0\.99 -> 0\.999"):
        LOADERS[stored['algorithm']](stored['output'], _args(gamma=0.999), stored['code'])


def test_arguments_that_do_not_change_the_trajectory_are_ignored(stored):
    args = _args(output_dir='elsewhere', resume_exact=True, torch_threads=4)
    assert LOADERS[stored['algorithm']](stored['output'], args, stored['code'])['episode'] == 1


def _edit(path: Path) -> None:
    path.write_text(path.read_text(encoding='utf-8') + '# edited\n', encoding='utf-8')


def _assert_refused_for(stored, changed, group):
    assert [k for k in changed if changed[k] != stored['code'][k]] == [group]
    with pytest.raises(er.EpisodeResumeError, match=rf"code or the dataset changed since the checkpoint: \['{group}'\]"):
        LOADERS[stored['algorithm']](stored['output'], _args(), changed)


@pytest.mark.parametrize('group', ['backend', 'launcher', 'glue', 'environment', 'uc3m_env', 'dataset'])
def test_changed_code_or_dataset_is_refused(stored, group):
    algorithm, root = stored['algorithm'], stored['root']
    if group == 'dataset':
        target = stored['schema'].parent/'Building_1.csv'
    else:
        patterns = {**er.CODE_GROUPS['common'], **er.CODE_GROUPS[algorithm]}[group]
        target = root/patterns[0].replace('**/', '').replace('*', 'module')
    _edit(target)
    changed = er.code_fingerprint(algorithm, stored['schema'], root=root, normalizer=stored['normalizer'])
    _assert_refused_for(stored, changed, group)


# Audit M-1: every file that changes the trajectory and was outside the fingerprint.
@pytest.mark.parametrize('group,relative', [
    ('environment', 'CityLearn/citylearn/misc/settings.yaml'),
    ('uc3m_env', 'uc3m/adapters/citylearn/fresh_observations.py'),
    ('uc3m_env', 'uc3m/adapters/citylearn/tariff.py'),
    ('uc3m_env', 'uc3m/application/configuration.py'),
    ('uc3m_env', 'uc3m/application/dataset/splits.py'),
    ('uc3m_env', 'uc3m/domain/scenarios.py'),
    ('uc3m_env', 'uc3m/domain/objectives.py'),
])
def test_each_trajectory_file_outside_the_learner_is_fingerprinted(stored, group, relative):
    algorithm, root = stored['algorithm'], stored['root']
    target = root/relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('# original\n', encoding='utf-8')
    before = er.code_fingerprint(algorithm, stored['schema'], root=root, normalizer=stored['normalizer'])
    _edit(target)
    after = er.code_fingerprint(algorithm, stored['schema'], root=root, normalizer=stored['normalizer'])
    assert [k for k in after if after[k] != before[k]] == [group]


@pytest.mark.parametrize('relative', ['external/HARL/harl/envs/env_wrappers.py', 'external/HARL/harl/__init__.py'])
def test_happo_fingerprints_the_harl_env_wrappers_and_package_init(tmp_path, monkeypatch, relative):
    """M-1: HARL's ShareSubprocVecEnv/ShareDummyVecEnv and the package __init__ shape the HAPPO rollout."""
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV, raising=False)
    root = tmp_path/'repo'
    schema = _fake_tree(root, 'HAPPO')
    assert (root/relative).is_file()
    before = er.code_fingerprint('HAPPO', schema, root=root)
    _edit(root/relative)
    after = er.code_fingerprint('HAPPO', schema, root=root)
    assert [k for k in after if after[k] != before[k]] == ['backend']


@pytest.mark.parametrize('which', ['catalog', 'normalizer'])
def test_another_scenario_catalog_or_normalizer_is_refused(stored, which):
    """M-1 inputs group: the UC3M_SCENARIO_CATALOG file (reward weights, tariff) and the --normalizer file (frozen
    observation bounds) live outside the split folder; a different content refuses the resume."""
    _edit(stored[which])
    changed = er.code_fingerprint(stored['algorithm'], stored['schema'], root=stored['root'],
                                  normalizer=stored['normalizer'])
    _assert_refused_for(stored, changed, 'inputs')


def test_another_catalog_path_with_the_same_bytes_resumes(stored, tmp_path, monkeypatch):
    """The inputs are hashed by content: the catalog copied to another session's path is the same input."""
    copy = tmp_path/'elsewhere/scenarios.yaml'
    copy.parent.mkdir()
    copy.write_bytes(stored['catalog'].read_bytes())
    monkeypatch.setenv(er.SCENARIO_CATALOG_ENV, str(copy))
    same = er.code_fingerprint(stored['algorithm'], stored['schema'], root=stored['root'],
                               normalizer=stored['normalizer'])
    assert same == stored['code']


def test_dropping_the_catalog_or_the_normalizer_is_refused(stored, monkeypatch):
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV)
    changed = er.code_fingerprint(stored['algorithm'], stored['schema'], root=stored['root'],
                                  normalizer=stored['normalizer'])
    _assert_refused_for(stored, changed, 'inputs')
    monkeypatch.setenv(er.SCENARIO_CATALOG_ENV, str(stored['catalog']))
    changed = er.code_fingerprint(stored['algorithm'], stored['schema'], root=stored['root'])
    _assert_refused_for(stored, changed, 'inputs')


def test_a_missing_input_file_fails_instead_of_hashing_nothing(stored, monkeypatch, tmp_path):
    monkeypatch.setenv(er.SCENARIO_CATALOG_ENV, str(tmp_path/'absent.yaml'))
    with pytest.raises(er.EpisodeResumeError, match='scenario_catalog'):
        er.code_fingerprint(stored['algorithm'], stored['schema'], root=stored['root'])


def test_the_frozen_normalizer_active_in_the_process_is_fingerprinted(tmp_path, monkeypatch):
    """The campaign passes --normalizer to native_entrypoint, which installs frozen_observation_limits before running
    the launcher in-process; the launcher has no --normalizer, so the fingerprint reads the active frozen bounds."""
    sys.path.insert(0, str(REPO))
    from uc3m.adapters.citylearn.fresh_observations import frozen_observation_limits
    from uc3m.application.dataset.splits import NormalizerSpec

    class Building:                       # stands for citylearn.building.Building (the hook's target)
        def estimate_observation_space_limits(self, include_all=None, periodic_normalization=None):
            return {}, {}

    module = type(sys)('citylearn.building')
    module.Building = Building
    monkeypatch.setitem(sys.modules, 'citylearn.building', module)
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV, raising=False)
    root = tmp_path/'repo'
    schema = _fake_tree(root, 'MAAC')

    def spec(high):
        return NormalizerSpec('train', 'a'*64, {'Building_1': {'x': (0.0, high)}}, {}, 'clip', 'b'*64)

    plain = er.code_fingerprint('MAAC', schema, root=root)
    with frozen_observation_limits(spec(1.0), building_class=Building):
        first = er.code_fingerprint('MAAC', schema, root=root)
    with frozen_observation_limits(spec(1.0), building_class=Building):
        assert er.code_fingerprint('MAAC', schema, root=root) == first
    with frozen_observation_limits(spec(2.0), building_class=Building):
        other = er.code_fingerprint('MAAC', schema, root=root)
    assert first['inputs'] != plain['inputs'] and other['inputs'] != first['inputs']
    assert {k for k in first if first[k] != plain[k]} == {'inputs'}


def test_line_endings_alone_are_not_a_code_change(stored):
    algorithm, root = stored['algorithm'], stored['root']
    target = root/er.CODE_GROUPS[algorithm]['launcher'][0]
    lf = target.read_bytes().replace(b'\r\n', b'\n')
    for content in (lf, lf.replace(b'\n', b'\r\n')):          # a Linux (Colab) and a Windows checkout
        target.write_bytes(content)
        assert er.code_fingerprint(algorithm, stored['schema'], root=root, normalizer=stored['normalizer']) \
            == stored['code']


# Audit L-6: compiled caches never count, and the digest does not depend on the filesystem's listing order.
def test_pycache_is_excluded_from_the_code_fingerprint(stored):
    algorithm, root = stored['algorithm'], stored['root']
    for patterns in {**er.CODE_GROUPS['common'], **er.CODE_GROUPS[algorithm]}.values():
        folder = (root/patterns[0].replace('**/', '').replace('*', 'module')).parent
        cache = folder/'__pycache__'
        cache.mkdir(exist_ok=True)
        (cache/'module.py').write_text('# compiled leftover\n', encoding='utf-8')
        (cache/'module.cpython-39.pyc').write_bytes(b'\x00\x01')
    assert er.code_fingerprint(algorithm, stored['schema'], root=root, normalizer=stored['normalizer']) \
        == stored['code']


def test_the_fingerprint_does_not_depend_on_file_creation_or_pattern_order(tmp_path, monkeypatch):
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV, raising=False)
    names = ['b.py', 'a.py', 'sub/c.py', 'Z.py', 'sub/__init__.py']
    for label, order in (('one', names), ('two', list(reversed(names)))):
        for name in order:
            path = tmp_path/label/'pkg'/name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'# {name}\n', encoding='utf-8')
    one = er._expand(('pkg/**/*.py', 'pkg/*.py'), tmp_path/'one')
    two = er._expand(('pkg/*.py', 'pkg/**/*.py'), tmp_path/'two')
    relative = [p.relative_to(tmp_path/'one').as_posix() for p in one]
    assert relative == sorted(relative) == [p.relative_to(tmp_path/'two').as_posix() for p in two]
    assert len(relative) == len(names)                      # a file matched by both patterns is read once
    assert er._digest_files(one, tmp_path/'one') == er._digest_files(two, tmp_path/'two')


# Audit M-2: the launchers' --schema-path defaults to None (the adapter then loads DEFAULT_17_BUILDING_EV_SCHEMA).
def test_the_fingerprint_hashes_the_default_schema_when_no_schema_path_is_given(tmp_path, monkeypatch):
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV, raising=False)
    root = tmp_path/'repo'
    schema = _fake_tree(root, 'MATD3')
    monkeypatch.setattr(er, 'default_schema_path', lambda: schema)
    before = er.code_fingerprint('MATD3', None, root=root)
    assert before == er.code_fingerprint('MATD3', schema, root=root)
    _edit(schema.parent/'Building_1.csv')              # the default dataset changed: the resume must see it
    assert er.code_fingerprint('MATD3', None, root=root)['dataset'] != before['dataset']


def test_the_default_schema_is_the_one_the_adapter_loads():
    from citylearn.dec_pomdp import DEFAULT_17_BUILDING_EV_SCHEMA
    assert er.default_schema_path() == Path(DEFAULT_17_BUILDING_EV_SCHEMA).resolve()
    assert er.default_schema_path().is_file()


@pytest.mark.parametrize('launcher,algorithm', [('happo', 'HAPPO'), ('matd3', 'MATD3'), ('maac', 'MAAC')])
def test_each_launcher_computes_its_fingerprint_without_schema_path(launcher, algorithm, tmp_path, monkeypatch):
    """M-2: parse_args() without --schema-path gives None; code_fingerprint(algorithm, None) used to raise TypeError."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f'{launcher}_launcher_m2', SCRIPTS/f'train_citylearn_v3_{launcher}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(sys, 'argv', [f'train_citylearn_v3_{launcher}.py'])
    args = module.parse_args()
    assert args.schema_path is None
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV, raising=False)
    root = tmp_path/'repo'
    schema = _fake_tree(root, algorithm)
    monkeypatch.setattr(er, 'default_schema_path', lambda: schema)
    code = er.code_fingerprint(algorithm, args.schema_path, root=root)
    assert code['dataset'] == er.code_fingerprint(algorithm, schema, root=root)['dataset']


def test_a_checkpoint_without_fingerprints_is_refused(tmp_path):
    er.save_episode_checkpoint(tmp_path, algorithm='MATD3', episode=1, modules={}, counters={'episode': 1})
    with pytest.raises(er.EpisodeResumeError, match='no run or code fingerprint'):
        tx.load_checkpoint(tmp_path, run=er.run_fingerprint(_args()), code={'backend': 'x'})


def test_the_real_code_fingerprint_covers_every_group_of_the_three_learners(monkeypatch):
    monkeypatch.delenv(er.SCENARIO_CATALOG_ENV, raising=False)
    schema = REPO/'configs/algorithms/native.yaml'       # any existing file: its folder stands for the dataset
    for algorithm in ('HAPPO', 'MATD3', 'MAAC'):
        code = er.code_fingerprint(algorithm, schema)
        assert set(code) == {'backend', 'launcher', 'glue', 'environment', 'uc3m_env', 'inputs', 'dataset'}
    for relative in ('external/HARL/harl/envs/env_wrappers.py', 'external/HARL/harl/__init__.py',
                     'uc3m/adapters/citylearn/fresh_observations.py', 'uc3m/adapters/citylearn/tariff.py',
                     'uc3m/application/configuration.py', 'CityLearn/citylearn/misc/settings.yaml'):
        assert (REPO/relative).is_file(), relative          # the real tree still has every M-1 file
    read = {p.relative_to(REPO).as_posix() for patterns in {**er.CODE_GROUPS['common'], **er.CODE_GROUPS['HAPPO']}.values()
            for p in er._expand(patterns, REPO)}
    assert {'external/HARL/harl/envs/env_wrappers.py', 'external/HARL/harl/__init__.py',
            'uc3m/adapters/citylearn/fresh_observations.py', 'uc3m/adapters/citylearn/tariff.py',
            'uc3m/application/configuration.py', 'CityLearn/citylearn/misc/settings.yaml'} <= read
    assert not any('__pycache__' in path for path in read)
    assert er.code_fingerprint('HAPPO', schema)['backend'] != er.code_fingerprint('MATD3', schema)['backend']


# ---- HAPPO: rollout fragments are a trajectory argument ---------------------------------------------------------

def test_happo_load_checkpoint_refuses_other_fragments(tmp_path):
    schema = _fake_tree(tmp_path/'repo', 'HAPPO')
    code = er.code_fingerprint('HAPPO', schema, root=tmp_path/'repo')
    _checkpoint(tmp_path/'run', 'HAPPO', er.run_fingerprint(_args(rollout_fragments_per_episode=12)), code,
                target_episodes=3)
    assert hx.load_checkpoint(tmp_path/'run', _args(rollout_fragments_per_episode=12), code=code)['episode'] == 1
    with pytest.raises(er.EpisodeResumeError, match=r"\['rollout_fragments_per_episode'\].*12 -> 6"):
        hx.load_checkpoint(tmp_path/'run', _args(rollout_fragments_per_episode=6), code=code)


# ---- M4: the heuristic resume ---------------------------------------------------------------------------------

def test_a_heuristic_resume_under_registered_providers_fails(monkeypatch):
    monkeypatch.setattr(er, '_PROVIDERS', {})
    er.refuse_heuristic_resume_with_providers({'active': True})            # standalone launcher: allowed
    er.register_state_provider('uc3m_reward_supervisor', lambda: {}, lambda state: None)
    er.refuse_heuristic_resume_with_providers({'active': False})           # fresh attempt: nothing to resume
    with pytest.raises(er.EpisodeResumeError, match='uc3m_reward_supervisor'):
        er.refuse_heuristic_resume_with_providers({'active': True})


def test_the_campaign_entrypoint_never_asks_for_a_heuristic_resume():
    """Read-only use of uc3m: the entrypoint gives the launcher --no-resume or --resume-exact, never neither."""
    sys.path.insert(0, str(REPO))
    from uc3m.adapters.algorithms.native_entrypoint import native_arguments
    assert native_arguments(['--seed', '1'])[-1] == '--no-resume'
    assert native_arguments(['--seed', '1', '--no-resume'], resume=True)[-1] == er.RESUME_FLAG
    with pytest.raises(ValueError):
        native_arguments(['--resume'])


@pytest.fixture(scope='module')
def maac_launcher():
    import importlib.util
    spec = importlib.util.spec_from_file_location('maac_launcher_under_test', SCRIPTS/'train_citylearn_v3_maac.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_maac_heuristic_resume_refuses_other_saved_hyperparameters(maac_launcher):
    class _Model:
        init_dict = {'gamma': 0.99, 'tau': 1e-3, 'reward_scale': 100.0, 'pi_lr': 1e-3, 'q_lr': 1e-3,
                     'pol_hidden_dim': 256, 'critic_hidden_dim': 256, 'attend_heads': 4}

    args = argparse.Namespace(gamma=0.99, tau=1e-3, reward_scale=100.0, pi_lr=1e-3, q_lr=1e-3, hidden_size=256,
                              attend_heads=4)
    maac_launcher.maac_require_loaded_hyperparameters(_Model(), args)
    args.gamma, args.reward_scale = 0.999, 10.0
    with pytest.raises(er.EpisodeResumeError, match="'gamma': \\(0.99, 0.999\\).*'reward_scale': \\(100.0, 10.0\\)"):
        maac_launcher.maac_require_loaded_hyperparameters(_Model(), args)
