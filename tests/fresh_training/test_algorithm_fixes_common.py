"""WP-ALG (owner authorization 2026-12-04): environment-side fixes shared by the 3 MADRL launchers.

3. The end of the split is a time limit (Pardo et al. 2018, ICML "Time Limits in RL"): CityLearn has no absorbing
   state, its ``terminated`` only says the data ran out (citylearn.py ``terminated``: time_step >= time_steps).
   Every wrapper marks that end ``bad_transition`` (HARL's key, read by use_proper_time_limits; the MATD3 runner and
   the MAAC launcher read the same key).
7. ``clear_episode_checkpoints`` removes the manifest FIRST: a cut in the middle never leaves a manifest that names
   state files already deleted.
8. Each episode is tagged with its phase (``warmup`` or ``train``) on the environment the reward supervisor
   observes, and in ``data/algorithm_diagnostics.jsonl``.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import citylearn_v3_training_common as common  # noqa: E402
import episode_resume as er  # noqa: E402

AGENTS = ['Building_1', 'Building_2']


class _Adapter:
    agents = AGENTS
    n_agents = 2

    def __init__(self, done):
        self.done = done

    def _result(self):
        observations = {a: np.zeros(3, dtype=np.float32) for a in AGENTS}
        return observations, {a: 1.0 for a in AGENTS}, {a: self.done for a in AGENTS}, {a: {} for a in AGENTS}

    def step_continuous(self, actions):
        return self._result()

    def step_discrete(self, actions):
        return self._result()

    def padded_observations(self, observations):
        return [observations[a] for a in AGENTS]

    def repeated_ctde_state(self):
        return [np.zeros(6, dtype=np.float32) for _ in AGENTS]


def _wrapper(cls, done):
    env = object.__new__(cls)
    env.adapter = _Adapter(done)
    return env


@pytest.mark.parametrize('done', [False, True])
def test_harl_env_marks_the_end_of_the_split_as_bad_transition(done):
    env = _wrapper(common.CityLearnHARLEnv, done)
    infos = env.step(np.zeros((2, 3)))[4]
    assert [info.get('bad_transition') for info in infos] == [done, done]


@pytest.mark.parametrize('done', [False, True])
def test_offpolicy_env_marks_the_end_of_the_split_as_bad_transition(done):
    env = _wrapper(common.CityLearnOffPolicyVecEnv, done)
    infos = env.step([np.zeros((2, 3))])[3]
    assert infos[0]['bad_transition'] is done


@pytest.mark.parametrize('done', [False, True])
def test_maac_env_marks_the_end_of_the_split_as_bad_transition(done):
    env = _wrapper(common.CityLearnMAACVecEnv, done)
    env.adapter.discrete_action_mode = 'axis'
    env.adapter.discrete_action_rows_by_agent = {a: [0, 1] for a in AGENTS}
    env.adapter._discrete_index = lambda action: 0
    infos = env.step([[np.array([1, 0]), np.array([1, 0])]])[3]
    assert infos[0]['bad_transition'] is done


def test_terminal_flags_keep_only_genuine_terminal_states():
    dones = np.array([[True, True]])
    assert not common.terminal_flags(dones, [{'bad_transition': True}]).any()
    assert common.terminal_flags(dones, [{'bad_transition': False}]).all()
    assert common.terminal_flags(dones, [{}]).all()                      # without the key: author behaviour


def _harl_buffer(bad_mask_at_end: float):
    """The author's HARL EP critic buffer with the happo.yaml configuration the launcher loads (3-step rollout)."""
    sys.path.insert(0, str(REPO/'external/HARL'))
    from gym import spaces as gym_spaces
    from harl.common.buffers.on_policy_critic_buffer_ep import OnPolicyCriticBufferEP
    from harl.utils.configs_tools import get_defaults_yaml_args
    algo_args, _ = get_defaults_yaml_args('happo', 'gym')
    args = {**algo_args['train'], **algo_args['model'], **algo_args['algo'], 'episode_length': 3,
            'n_rollout_threads': 1, 'gamma': 0.9}
    buffer = OnPolicyCriticBufferEP(args, gym_spaces.Box(-1, 1, (2,)))
    for step in range(3):
        last = step == 2
        buffer.insert(np.zeros((1, 2)), np.zeros_like(buffer.rnn_states_critic[0]), np.full((1, 1), 10.0 + step),
                      np.full((1, 1), 1.0), np.full((1, 1), 0.0 if last else 1.0),
                      np.full((1, 1), bad_mask_at_end if last else 1.0))
    buffer.compute_returns(np.full((1, 1), 50.0))
    return algo_args, buffer


def test_harl_proper_time_limits_zero_the_advantage_of_the_time_limit_step():
    """Item 3 on the author's own code: happo.yaml (as the launcher loads it) keeps use_proper_time_limits True, and
    HARL's GAE then gives the truncated last step the advantage 0 (return = its value) instead of treating it as a
    terminal state (return = reward)."""
    algo_args, truncated = _harl_buffer(0.0)
    assert algo_args['train']['use_proper_time_limits'] is True and algo_args['algo']['use_gae'] is True
    assert truncated.returns[2, 0, 0] == pytest.approx(12.0)              # V(s_T-1): no terminal cut
    _, terminal = _harl_buffer(1.0)
    assert terminal.returns[2, 0, 0] == pytest.approx(1.0)                # r: a terminal state


def test_the_real_harl_wrapper_marks_the_end_of_a_short_split():
    schema = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root'] \
        /'splits/train_2023/schema.json'
    if not schema.is_file():
        pytest.skip('campaign split schema not present')
    env = common.CityLearnHARLEnv(schema_path=str(schema), scenario='E1', seed=901, episode_time_steps=3,
                                  algorithm='HAPPO', action_grid=5)
    try:
        env.reset()
        flags = []
        for _ in range(3):
            out = env.step(np.zeros((len(env.adapter.agents), env.adapter.max_action_dim), dtype=np.float32))
            flags.append({bool(info['bad_transition']) for info in out[4]})
        assert flags == [{False}, {False}, {True}] and bool(np.all(out[3]))
    finally:
        env.close()


# ---- 7. clear_episode_checkpoints --------------------------------------------------------------------------

def test_clear_removes_the_manifest_before_any_state_file(tmp_path, monkeypatch):
    root = er.resume_root(tmp_path)
    (root/'replay').mkdir(parents=True)
    for name in ('state_ep_00001.pt', 'replay/ep_00001.npz', er.MANIFEST):
        (root/name).write_bytes(b'x')
    order = []
    original = Path.unlink

    def unlink(self, *args, **kwargs):
        order.append(self.name)
        if self.name != er.MANIFEST:
            raise OSError('cut in the middle of the clean-up')
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, 'unlink', unlink)
    with pytest.raises(OSError):
        er.clear_episode_checkpoints(tmp_path)
    assert order[0] == er.MANIFEST
    assert not (root/er.MANIFEST).exists()
    assert er.checkpoint_episode(tmp_path) is None                         # nothing names the leftover files


def test_clear_still_removes_everything(tmp_path):
    root = er.resume_root(tmp_path)
    (root/'replay').mkdir(parents=True)
    for name in ('state_ep_00001.pt', 'replay/ep_00001.npz', er.MANIFEST):
        (root/name).write_bytes(b'x')
    er.clear_episode_checkpoints(tmp_path)
    assert not root.exists()


# ---- 8. phase of every episode ------------------------------------------------------------------------------

def test_the_adapter_publishes_its_phase_on_the_supervised_environment():
    adapter = object.__new__(common.CityLearnV3BackendAdapter)
    adapter.env = type('Env', (), {})()
    assert common.CityLearnV3BackendAdapter.training_phase.fget(adapter) == 'train'   # default
    adapter.set_training_phase('warmup')
    assert adapter.training_phase == 'warmup' and adapter.env.training_phase == 'warmup'
    with pytest.raises(ValueError):
        adapter.set_training_phase('eval')


def test_episode_diagnostics_are_appended_as_json_lines(tmp_path):
    common.append_algorithm_diagnostics(tmp_path, {'env_episode': 0, 'phase': 'warmup', 'algorithm': 'MATD3'})
    common.append_algorithm_diagnostics(tmp_path, {'env_episode': 1, 'phase': 'train', 'x': np.float32(0.5)})
    rows = [json.loads(line) for line in (tmp_path/'data'/common.ALGORITHM_DIAGNOSTICS).read_text().splitlines()]
    assert [r['phase'] for r in rows] == ['warmup', 'train'] and rows[1]['x'] == 0.5
