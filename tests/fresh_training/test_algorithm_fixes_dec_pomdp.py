"""WP-ALG, Dec-POMDP formulation audit (coordinator, 2026-12-04): the launchers' side of the mathematical model.

1. A [-1, 1] policy output is mapped onto each channel's real bounds before the 5-level grid
   (a' = low + (a + 1) / 2 (high - low)); a [0, 1] channel no longer puts half the range on level 0.
2. The trace keeps the requested action (``requested__*``) beside the one sent to the simulator (``action__*``).
3. Observation names are CityLearnDecPOMDPEnv.observation_names(agent): aggregated chargers and bill fields named.
4. Launchers default to gamma 0.99 (the authors' value, the lowest of the campaign grid), never 0.9999.
5. HAPPO (EP) and MATD3 critics read state(), with its critic-only day accumulators and their own bounds.
Audit 2026-12-04: B7 BESS levels after the rescale (and no silent fallback), B8 / parity of the actions a frozen MATD3
policy (uc3m policy_inference, read only) and the training policy send to the simulator, M5 action semantics.
"""
import importlib.util
import re
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml
from gymnasium import spaces

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import citylearn_v3_training_common as common  # noqa: E402

NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
SCHEMA = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root'] \
    /'splits/train_2023/schema.json'


def _bare_adapter():
    adapter = object.__new__(common.CityLearnV3BackendAdapter)
    adapter.action_dims = {'B': 3}
    adapter._act_spaces = {'B': spaces.Box(np.array([-1.0, 0.0, 0.0]), np.array([1.0, 1.0, 2.0]), dtype=np.float32)}
    return adapter


def test_policy_output_is_mapped_onto_each_channel_range():
    adapter = _bare_adapter()
    np.testing.assert_allclose(adapter.policy_action_to_env('B', [-1, -1, -1, 0.7]), [-1.0, 0.0, 0.0])
    np.testing.assert_allclose(adapter.policy_action_to_env('B', [0, 0, 0]), [0.0, 0.5, 1.0])
    np.testing.assert_allclose(adapter.policy_action_to_env('B', [1, 1, 1]), [1.0, 1.0, 2.0])
    np.testing.assert_allclose(adapter.policy_action_to_env('B', [5, -5, 0.5]), [1.0, 0.0, 1.5])


def test_uniform_policy_outputs_reach_the_five_levels_of_a_unit_channel_uniformly():
    from citylearn.v3.action_grid import ActionGrid
    adapter = _bare_adapter()
    grid = ActionGrid([adapter._act_spaces['B']])
    outputs = np.linspace(-1, 1, 10001)
    levels = [grid.round(0, adapter.policy_action_to_env('B', [0.0, a, 0.0]))[1] for a in outputs]
    counts = np.unique(np.round(levels, 3), return_counts=True)[1]
    assert len(counts) == 5
    # Nearest-level rounding: inner levels cover a quarter of the range, the two ends an eighth each.
    assert counts[0] < 0.2*len(outputs)              # level 0 used to receive half of the range


def _launcher(name):
    spec = importlib.util.spec_from_file_location(f'launcher_{name}_under_test', SCRIPTS/f'train_citylearn_v3_{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize('name', ['happo', 'matd3', 'maac'])   # MADDPG/MAPPO launchers deleted (D-V6-117)
def test_launchers_default_to_the_authors_gamma(name, monkeypatch):
    """Each launcher's own parser, run with no --gamma: 0.99 (authors), a value of the campaign grid, never 0.9999.
    The site schema is required (SPEC-016 D-V6-117), so the parse names one."""
    monkeypatch.setattr(sys, 'argv', [f'train_citylearn_v3_{name}.py', '--schema-path', 'site/schema.json'])
    args = _launcher(name).parse_args()
    assert args.gamma == 0.99 and args.gamma in NATIVE['hyperparameter_grid']['gamma']


def test_bess_levels_after_the_rescale_take_the_declared_shares():
    """B7: with a uniform policy output the uneven BESS levels (D-V6-66) take 18.75/25/12.5/25/18.75 % of the range."""
    from citylearn.v3.action_grid import ActionGrid, BESS_LEVELS
    adapter = _bare_adapter()
    adapter._act_spaces = {'B': spaces.Box(np.array([-1.0, 0.0]), np.array([1.0, 1.0]), dtype=np.float32)}
    adapter.action_dims = {'B': 2}
    grid = ActionGrid([adapter._act_spaces['B']], [['electrical_storage', 'cooling_device']])
    outputs = np.linspace(-1, 1, 160001)
    bess = np.array([grid.round(0, adapter.policy_action_to_env('B', [a, a]))[0] for a in outputs])
    shares = [float(np.mean(np.isclose(bess, level))) for level in BESS_LEVELS]
    np.testing.assert_allclose(shares, [0.1875, 0.25, 0.125, 0.25, 0.1875], atol=1e-3)
    cooling = np.array([grid.round(0, adapter.policy_action_to_env('B', [a, a]))[1] for a in outputs])
    shares = [float(np.mean(np.isclose(cooling, level))) for level in np.linspace(0, 1, 5)]
    np.testing.assert_allclose(shares, [0.125, 0.25, 0.25, 0.25, 0.125], atol=1e-3)


def test_a_bess_channel_outside_minus_one_one_fails_instead_of_falling_back():
    """B7: ActionGrid would give a [0, 1] BESS evenly spaced levels without a word; a grid adapter refuses it."""
    adapter = _bare_adapter()
    adapter.agents = ['B']
    adapter.action_grid_round, adapter.discrete_action_mode = True, 'axis'
    adapter.action_names_by_agent = {'B': ['cooling_device', 'electrical_storage', 'ev']}
    adapter._act_spaces = {'B': spaces.Box(np.array([0.0, 0.0, -1.0]), np.array([1.0, 1.0, 1.0]), dtype=np.float32)}
    with pytest.raises(ValueError, match='BESS channel spans'):
        adapter._check_bess_levels()
    adapter._act_spaces['B'] = spaces.Box(np.array([0.0, -1.0, -1.0]), np.array([1.0, 1.0, 1.0]), dtype=np.float32)
    adapter._check_bess_levels()
    adapter.action_grid_round = False
    adapter._act_spaces['B'] = spaces.Box(np.array([0.0, 0.0, -1.0]), np.array([1.0, 1.0, 1.0]), dtype=np.float32)
    adapter._check_bess_levels()                         # no grid: nothing is rounded, nothing to refuse


# ---- real adapter of the campaign split (one environment, a few resets) ---------------------------------------

@pytest.fixture(scope='module')
def offpolicy_env(tmp_path_factory):
    if not SCHEMA.is_file():
        pytest.skip('campaign split schema not present')
    common._CSV_CACHE_DIR = tmp_path_factory.mktemp('csv_cache')
    # A live-progress path enables the step records (the trace) as in a launcher's main environment.
    env = common.CityLearnOffPolicyVecEnv(schema_path=str(SCHEMA), scenario='E1', seed=901, episode_time_steps=24,
                                          algorithm='MATD3', action_grid=5, trace_detail='full',
                                          trace_record_interval=1,
                                          live_progress_path=str(tmp_path_factory.mktemp('live')/'live.json'))
    yield env
    env.close()


def test_observation_names_are_the_dec_pomdp_names(offpolicy_env):
    adapter = offpolicy_env.adapter
    for agent in adapter.agents:
        names = adapter.observation_names_by_agent[agent]
        assert names == list(adapter.env.observation_names(agent))[:len(names)]
        assert not any(re.fullmatch(r'observation_\d+', n) for n in names), agent
    if getattr(adapter.env, '_bill', None) is not None:
        from citylearn.v3.bill import FIELDS
        assert all(set(FIELDS) <= set(adapter.observation_names_by_agent[a]) for a in adapter.agents)


def test_matd3_critic_reads_the_dec_pomdp_state(offpolicy_env):
    offpolicy_env.reset()
    adapter = offpolicy_env.adapter
    share = offpolicy_env.share_observation()
    assert share.shape == (1, adapter.state_dim) == (1, offpolicy_env.share_observation_space[0].shape[0])
    np.testing.assert_array_equal(share[0], adapter.ctde_state())
    extra = adapter.critic_extra_dim
    assert extra == len(adapter.env.CRITIC_EXTRA_NAMES) == 3
    space = offpolicy_env.share_observation_space[0]
    np.testing.assert_array_equal(space.high[-extra:], np.asarray(adapter.env.state_space.high)[-extra:])
    assert np.all(space.high[:-extra] == 1.0)


def test_the_matd3_metadata_names_the_state_the_critic_reads(offpolicy_env):
    """M2: results.json says the critic reads state() with its extras, with the real dimensions."""
    adapter = offpolicy_env.adapter
    described = common.critic_input_description(adapter)
    assert described['ctde_share_observation'] == 'dec_pomdp_state_with_critic_extras'
    assert described['state_dim'] == offpolicy_env.share_observation().shape[1] == adapter.state_dim
    assert described['critic_extra_dim'] == 3 == len(described['critic_extra_names'])


def test_happo_critic_reads_the_same_state_with_unclipped_extras():
    if not SCHEMA.is_file():
        pytest.skip('campaign split schema not present')
    env = common.CityLearnHARLEnv(schema_path=str(SCHEMA), scenario='E1', seed=901, episode_time_steps=24,
                                  algorithm='HAPPO', action_grid=5)
    try:
        _, share, _ = env.reset()
        adapter = env.adapter
        assert env.share_observation_space[0] == adapter.ctde_share_observation_space[0]
        state = adapter.ctde_state()
        assert all(np.array_equal(row, state) for row in share) and len(share) == len(adapter.agents)
        extra = adapter.critic_extra_dim
        high = np.asarray(adapter.env.state_space.high)[-extra:]
        assert np.any(high > 1.0)                         # their own bounds, not the [0, 1] of the observations
        np.testing.assert_array_equal(env.share_observation_space[0].high[-extra:], high)
        for _ in range(23):                               # one day: the accumulators grow beyond 1 unclipped
            out = env.step(np.zeros((len(adapter.agents), adapter.max_action_dim), dtype=np.float32))
        np.testing.assert_array_equal(out[1][0], adapter.ctde_state())
    finally:
        env.close()


def test_unit_channels_reach_their_upper_levels_when_stepping(offpolicy_env):
    offpolicy_env.reset()
    adapter = offpolicy_env.adapter
    actions = [np.ones(adapter.max_action_dim, dtype=np.float32) for _ in adapter.agents]
    offpolicy_env.step([actions])
    for agent in adapter.agents:
        sent = adapter._last_requested_actions[agent]
        high = np.asarray(adapter._act_spaces[agent].high).reshape(-1)
        np.testing.assert_allclose(sent, high, atol=1e-6)


def test_the_trace_records_the_requested_and_the_sent_action(offpolicy_env):
    """Item 2: each trace row has requested__<equipment> (the rescaled output) beside action__<equipment> (the grid level
    sent to the simulator)."""
    offpolicy_env.reset()
    adapter = offpolicy_env.adapter
    adapter.trace_records = []
    rng = np.random.default_rng(5)
    actions = [rng.uniform(-1, 1, adapter.max_action_dim).astype(np.float32) for _ in adapter.agents]
    offpolicy_env.step([actions])
    rows = {row['agent']: row for row in adapter.trace_records if 'agent' in row}
    assert rows, 'the full trace recorded no row'
    for i, agent in enumerate(adapter.agents):
        names = adapter.action_names_by_agent[agent]
        requested = adapter.policy_action_to_env(agent, actions[i])
        sent = adapter.action_grid.round(adapter._agent_index_map[agent], requested)
        row = rows[agent]
        applied = adapter.env.applied_actions(agent)          # WP-ENV: after the SOC, charger and thermostat limits
        assert applied.shape == (len(names),)
        for k, name in enumerate(names):
            name = common._slug_name(name)
            assert row[f'requested__{name}'] == pytest.approx(float(requested[k]), abs=1e-6), (agent, name)
            assert row[f'action__{name}'] == pytest.approx(float(sent[k]), abs=1e-6), (agent, name)
            if np.isfinite(applied[k]):
                assert row[f'applied__{name}'] == pytest.approx(float(applied[k]), abs=1e-6), (agent, name)
                assert -1.0 <= row[f'applied__{name}'] <= 1.0
            else:                                              # equipment without a power scale: NaN -> empty cell
                assert row[f'applied__{name}'] is None, (agent, name)
    # The applied BESS action differs from the sent one when a limit binds (here: at least one channel somewhere).
    assert any(not np.isclose(rows[a].get(f'applied__{common._slug_name(n)}') or 0.0,
                              rows[a].get(f'action__{common._slug_name(n)}') or 0.0, atol=1e-3)
               for a in adapter.agents for n in adapter.action_names_by_agent[a])


def test_results_pin_the_action_semantics(offpolicy_env):
    """M5: the fields an evaluation checks before it accepts a policy."""
    from citylearn.v3.action_grid import BESS_LEVELS
    fields = common.action_semantics('MATD3', offpolicy_env.adapter)
    assert fields['action_semantics_version'] == 'madrl.action_semantics.v2' == common.ACTION_SEMANTICS_VERSION
    assert fields['action_semantics']['bess_levels'] == list(BESS_LEVELS) and fields['action_semantics']['grid_levels'] == 5
    assert 'tanh' in fields['action_semantics']['policy_output']
    assert common.action_semantics('MAAC', offpolicy_env.adapter)['action_semantics']['rescale'].startswith('level')


# ---- B8: the frozen evaluation sends the training policy's actions (uc3m policy_inference, read only) ---------------

def test_frozen_matd3_evaluation_sends_the_training_actions(tmp_path):
    if not SCHEMA.is_file():
        pytest.skip('campaign split schema not present')
    import argparse
    import torch
    sys.path.insert(0, str(REPO))
    common.install_noop_wandb()
    common.add_external_path('off-policy')
    from offpolicy.config import get_config
    from offpolicy.utils.util import get_cent_act_dim, get_dim_from_space
    from offpolicy.algorithms.matd3.algorithm.MATD3Policy import MATD3Policy
    from uc3m.adapters.citylearn.policy_inference import Matd3FrozenPolicy

    kwargs = dict(schema_path=str(SCHEMA), scenario='E1', seed=901, episode_time_steps=24, algorithm='MATD3',
                  action_grid=5)
    train_env, frozen = common.CityLearnOffPolicyVecEnv(**kwargs), None
    try:
        # Training side: the launcher's policy config (with the real-output mask) and its policies.
        all_args = get_config().parse_args([])
        all_args.hidden_size = 32
        info = _launcher('matd3').matd3_policy_info(train_env, get_dim_from_space, get_cent_act_dim)
        torch.manual_seed(13)
        trained = {p: MATD3Policy({'args': all_args, 'device': torch.device('cpu')}, info[p]) for p in sorted(info)}
        assert any(0.0 in row['real_action_mask'] for row in info.values())           # the split has padded outputs
        # The runner pairs agent i with the i-th policy name in string order (policy_10 acts for agent 2): each mask
        # must be the one of the building its policy acts for.
        for i, agent in enumerate(train_env.adapter.agents):
            mask = info[sorted(info)[i]]['real_action_mask']
            assert sum(mask) == train_env.adapter.action_dims[agent], agent
        model_dir = tmp_path/'job'/'checkpoints'/'offpolicy_run'/'models'
        files = []
        for p_id, policy in trained.items():
            with torch.no_grad():
                for parameter in policy.actor.parameters():
                    parameter.mul_(20.0)                                            # outputs reach the box edges
            (model_dir/p_id).mkdir(parents=True)
            for part in ('actor', 'critic'):
                torch.save(getattr(policy, part).state_dict(), model_dir/p_id/f'{part}.pt')
                files.append(model_dir/p_id/f'{part}.pt')
        frozen = Matd3FrozenPolicy(
            'MATD3', tmp_path, {'native_arguments': [], 'checkpoint_bundle_hash': 'test'}, files,
            argparse.Namespace(scenario='E1', seed=901, hidden_size=32, trace_detail='summary',
                               normalize_observations=True, action_grid_levels=5),
            {'hyperparameters': {'hidden_size': 32}}, tmp_path/'job', common)
        frozen.build_env(common, SCHEMA, 'E1', 901, 24)
        observations = frozen.reset(901)
        train_obs = train_env.reset()[0]
        np.testing.assert_array_equal(observations, train_obs)
        for _ in range(3):
            frozen_actions = frozen.act(observations)
            with torch.no_grad():
                train_actions = [trained[p].get_actions(train_obs[i][None], explore=False)[0].numpy()[0]
                                 for i, p in enumerate(sorted(trained))]
            for i, agent in enumerate(train_env.adapter.agents):
                dim = train_env.adapter.action_dims[agent]
                np.testing.assert_allclose(frozen_actions[i][:dim], train_actions[i][:dim], atol=1e-6)
                assert np.all(train_actions[i][dim:] == 0.0)                         # masked in training
            observations, _ = frozen.step(frozen_actions)
            train_obs = train_env.step([train_actions])[0][0]
            sent_frozen, sent_train = frozen.adapter._last_requested_actions, train_env.adapter._last_requested_actions
            assert set(sent_frozen) == set(sent_train)
            for agent in sent_train:
                np.testing.assert_allclose(sent_frozen[agent], sent_train[agent], atol=1e-6)
            np.testing.assert_allclose(observations, train_obs, atol=1e-6)
    finally:
        train_env.close()
        if getattr(frozen, 'env', None) is not None:
            frozen.env.close()


def test_the_trace_reads_the_applied_action_from_the_step_infos():
    """The adapter takes infos[agent]['applied_action'] first and falls back to the env's applied_actions."""
    adapter = _bare_adapter()
    adapter.env = type('Env', (), {'applied_actions': lambda self, agent: np.array([0.5, np.nan])})()
    np.testing.assert_array_equal(adapter._applied_action('B', {'B': {'applied_action': [0.25, -1.0]}}), [0.25, -1.0])
    np.testing.assert_array_equal(adapter._applied_action('B', {'B': {}}), [0.5, np.nan])
    adapter.env = object()
    assert adapter._applied_action('B', {}) is None


def test_the_critic_extras_keep_the_declared_bounds(offpolicy_env, monkeypatch):
    """WP-ENV 2026-12-04: CRITIC_EXTRA_NAMES with low 0 and high (10, 10, 1); the critic space and the clip use them."""
    adapter = offpolicy_env.adapter
    assert tuple(adapter.env.CRITIC_EXTRA_NAMES) == ('critic_day_max_abs_power', 'critic_day_mean_abs_power',
                                                     'critic_day_step_fraction')
    assert adapter.critic_extra_dim == 3
    space = offpolicy_env.share_observation_space[0]
    np.testing.assert_array_equal(space.low[-3:], [0.0, 0.0, 0.0])
    np.testing.assert_array_equal(space.high[-3:], [10.0, 10.0, 1.0])
    raw = np.concatenate([np.zeros(adapter.state_dim - 3), [7.5, 12.0, 0.5]]).astype(np.float32)
    monkeypatch.setattr(adapter.env, 'state', lambda: raw)
    state = adapter._state_array()
    np.testing.assert_allclose(state[-3:], [7.5, 10.0, 0.5])     # 7.5 kept (not clipped to 1), 12 at its bound


def test_the_adapter_has_no_default_scenario():
    """WP-ENV 2026-12-04: make_citylearn_v3_env requires the scenario; the adapter no longer defaults to E1."""
    with pytest.raises(ValueError, match='needs scenario'):
        common.CityLearnV3BackendAdapter(schema_path=str(SCHEMA), seed=0, episode_time_steps=4)
    with pytest.raises(ValueError, match='needs scenario'):
        common.CityLearnV3BackendAdapter(schema_path=str(SCHEMA), scenario=None, seed=0, episode_time_steps=4)


def test_every_script_passes_a_scenario_to_the_environment_factory():
    """Every call of make_citylearn_v3_env in CityLearn/scripts names scenario= and schema_path= (SPEC-016 D-V6-117: the
    retired project factory with its default inherited package dataset is gone), and no function that feeds it defaults the
    scenario to E1 or the schema to a dataset."""
    import ast
    import inspect
    calls = 0
    retired_factory = 'make_citylearn_v3_project_env'   # forbidden name (D-V6-117)
    for path in sorted(SCRIPTS.glob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            name = getattr(node, 'id', getattr(node, 'attr', getattr(node, 'name', None)))
            assert name != retired_factory, f'{path.name}:{getattr(node, "lineno", 0)}'
            if isinstance(node, ast.Call) and getattr(node.func, 'id', getattr(node.func, 'attr', None)) == \
                    'make_citylearn_v3_env':
                calls += 1
                keywords = {k.arg for k in node.keywords}
                assert 'scenario' in keywords, f'{path.name}:{node.lineno}'
                assert 'schema_path' in keywords or node.args, f'{path.name}:{node.lineno}'
    assert calls >= 6
    sys.path.insert(0, str(SCRIPTS))
    import check_citylearn_v3_training_ready as ready
    for function in (ready._citylearn_v3_smoke, ready._citylearn_v3_training_adapter_normalization_smoke,
                     ready._schema_dataset_integrity, ready._schema_ev_charger_counts):
        parameters = inspect.signature(function).parameters
        assert parameters['schema_path'].default is inspect.Parameter.empty, function.__name__
        if 'scenario' in parameters:
            assert parameters['scenario'].default is inspect.Parameter.empty


def test_scripts_have_no_default_schema():
    """SPEC-016 D-V6-117: every CityLearn/scripts CLI that builds an environment requires --schema-path."""
    import argparse
    import importlib
    sys.path.insert(0, str(SCRIPTS))
    for module_name in ('check_citylearn_v3_training_ready', 'run_citylearn_v3_env_smoke',
                        'validate_citylearn_v3_cooperative_ctde', 'validate_citylearn_v3_reward_profiles',
                        'regenerate_happo_kpis', 'colab_a100_official_launcher'):
        source = (SCRIPTS/f'{module_name}.py').read_text(encoding='utf-8')
        assert re.search(r'"--schema-path",\s*(type=Path,\s*)?required=True', source), module_name
        assert 'DEFAULT_SCHEMA' not in source, module_name
    launcher = importlib.import_module('colab_a100_official_launcher')
    with pytest.raises(SystemExit):
        launcher.parse_args([])
    assert isinstance(launcher.parse_args(['--schema-path', 'site/schema.json']), argparse.Namespace)
