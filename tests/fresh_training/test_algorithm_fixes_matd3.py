"""WP-ALG (owner authorization 2026-12-04): MATD3 is TD3 (Fujimoto et al. 2018, ICML) in the off-policy backend.

Author code: external/off-policy (marlbenchmark). Each departure is declared in configs/algorithms/native.yaml.

1. Delayed policy updates: ``num_updates`` advances with every critic update, the actor (and the targets,
   by Polyak averaging) update every ``actor_update_interval`` (2) critic updates.
2. Bounded actor and target policy smoothing: the deterministic action is tanh-squashed to the Box bounds,
   the target noise N(0, 0.2) is clipped to +-0.5 and every action (target, exploration) is clipped to the
   bounds (TD3 eq. 14 and Algorithm 1).
6. Padded action dimensions (D03, no equipment) are 0 in every action the policy emits: replay, target and
   actor update never see noise on them.
3. Time-limit truncation (Pardo et al. 2018, ICML): the end of the data split is not a terminal state; the
   replay stores the real final observation and ``dones_env`` 0 (bootstrap), the runner then resets.
9. Per-episode diagnostics: actor pre-activation norm, tanh saturation and the fraction of exploration
   actions that fell outside the bounds before clipping.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch
from gym import spaces  # the off-policy backend checks gym.spaces.Box

REPO = Path(__file__).resolve().parents[2]
OFFPOLICY = REPO/'external/off-policy'
if str(OFFPOLICY) not in sys.path:
    sys.path.insert(0, str(OFFPOLICY))
if 'wandb' not in sys.modules:   # the off-policy runner imports it unconditionally (as install_noop_wandb does)
    import types
    sys.modules['wandb'] = types.ModuleType('wandb')

from offpolicy.config import get_config  # noqa: E402
from offpolicy.algorithms.matd3.algorithm.MATD3Policy import MATD3Policy  # noqa: E402
from offpolicy.algorithms.matd3.matd3 import MATD3  # noqa: E402
from offpolicy.runner.mlp.base_runner import MlpRunner  # noqa: E402
from offpolicy.runner.mlp.mpe_runner import MPERunner  # noqa: E402
from offpolicy.utils.mlp_buffer import MlpReplayBuffer  # noqa: E402

OBS, ACT, AGENTS, BATCH = 5, 3, 2, 16


def _args(**overrides):
    args = get_config().parse_args([])
    args.hidden_size = 16
    args.layer_N = 1
    args.batch_size = BATCH
    args.use_same_share_obs = True
    for key, value in overrides.items():
        setattr(args, key, value)
    return args


def _policy_info(mask=None):
    info = {}
    for agent in range(AGENTS):
        row = {'cent_obs_dim': OBS*AGENTS, 'cent_act_dim': ACT*AGENTS,
               'obs_space': spaces.Box(-1, 1, (OBS,), dtype=np.float32),
               'share_obs_space': spaces.Box(-1, 1, (OBS*AGENTS,), dtype=np.float32),
               'act_space': spaces.Box(-1, 1, (ACT,), dtype=np.float32)}
        if mask is not None:
            row['real_action_mask'] = list(mask)
        info[f'policy_{agent}'] = row
    return info


def _policies(args, mask=None):
    config = {'args': args, 'device': torch.device('cpu')}
    return {p_id: MATD3Policy(config, row) for p_id, row in _policy_info(mask).items()}


def _buffer(policies, args, steps=64):
    info = _policy_info()
    agents = {p_id: [i] for i, p_id in enumerate(sorted(policies))}
    buffer = MlpReplayBuffer(info, agents, steps, True, False, False)
    rng = np.random.default_rng(0)
    for _ in range(steps):
        data = {}
        for name in ('obs', 'next_obs'):
            data[name] = {p: rng.normal(size=(1, 1, OBS)).astype(np.float32) for p in policies}
        share = rng.normal(size=(1, OBS*AGENTS)).astype(np.float32)
        nshare = rng.normal(size=(1, OBS*AGENTS)).astype(np.float32)
        buffer.insert(1, data['obs'], {p: share for p in policies},
                      {p: rng.uniform(-1, 1, size=(1, 1, ACT)).astype(np.float32) for p in policies},
                      {p: rng.normal(size=(1, 1)).astype(np.float32) for p in policies},
                      data['next_obs'], {p: nshare for p in policies},
                      {p: np.zeros((1, 1)) for p in policies}, {p: np.zeros(1) for p in policies},
                      {p: np.ones((1, 1)) for p in policies}, {p: None for p in policies},
                      {p: None for p in policies})
    return buffer


def _count_steps(optimizer):
    counter = {'n': 0}
    original = optimizer.step

    def step(*a, **k):
        counter['n'] += 1
        return original(*a, **k)

    optimizer.step = step
    return counter


# ---- 1. delayed policy updates -------------------------------------------------------------------------------

def test_matd3_updates_the_actor_every_second_critic_update():
    torch.manual_seed(0)
    args = _args()
    policies = _policies(args)
    trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    assert trainer.actor_update_interval == 2
    buffer = _buffer(policies, args)
    critic = _count_steps(policies['policy_0'].critic_optimizer)
    actor = _count_steps(policies['policy_0'].actor_optimizer)
    flags = []
    for _ in range(10):
        info, _, _ = trainer.shared_train_policy_on_batch('policy_0', buffer.sample(BATCH))
        flags.append(bool(info['update_actor']))
    assert critic['n'] == 10
    assert actor['n'] == 5
    assert flags == [True, False]*5
    assert trainer.num_updates['policy_0'] == 10


def test_the_unsupported_author_branches_refuse_explicitly():
    """WP-ALG audit B3: the centralized branch (use_same_share_obs False) and PopArt raise instead of failing on a list
    ``.reshape`` or on an undefined ``p_id`` in the middle of an update."""
    torch.manual_seed(1)
    args = _args()
    policies = _policies(args)
    trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    batch = _buffer(policies, args).sample(BATCH)
    with pytest.raises(NotImplementedError, match='cent_train_policy_on_batch'):
        trainer.cent_train_policy_on_batch('policy_0', batch)
    trainer.use_same_share_obs = False
    with pytest.raises(NotImplementedError, match='cent_train_policy_on_batch'):
        trainer.train_policy_on_batch('policy_0', batch)
    with pytest.raises(NotImplementedError, match='use_popart'):
        MATD3(_args(use_popart=True), AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))


class _TwinCritic(torch.nn.Module):
    """Two Q heads with known values: Q1 = q1 + sum(actions), Q2 = q2 - sum(actions); records its last outputs."""

    def __init__(self, q1, q2):
        super().__init__()
        self.q1, self.q2 = q1, q2
        self.bias = torch.nn.Parameter(torch.zeros(1))
        self.outputs = None

    def forward(self, cent_obs, cent_act):
        act = torch.as_tensor(np.asarray(cent_act) if not torch.is_tensor(cent_act) else cent_act, dtype=torch.float32)
        total = act.sum(dim=-1, keepdim=True)
        self.outputs = [self.q1 + total + self.bias, self.q2 - total + self.bias]
        return self.outputs


def test_the_target_takes_the_minimum_of_the_twin_target_critics():
    """TD3 clipped double Q (Fujimoto et al. 2018, eq. 10): y = r + gamma (1 - d) min(Q1', Q2')."""
    torch.manual_seed(8)
    args = _args(gamma=0.9)
    policies = _policies(args)
    trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    trainer.num_updates['policy_0'] = 1                                    # critic-only update
    policy = policies['policy_0']
    policy.target_critic = lambda obs, act: [torch.full((BATCH, 1), 5.0), torch.full((BATCH, 1), 3.0)]
    policy.critic = _TwinCritic(0.0, 0.0)
    policy.critic.forward = lambda obs, act: [policy.critic.bias.expand(BATCH, 1)]*2   # both heads predict 0
    policy.critic_optimizer = torch.optim.SGD(policy.critic.parameters(), lr=0.0)
    batch = _buffer(policies, args).sample(BATCH)
    info, _, _ = trainer.shared_train_policy_on_batch('policy_0', batch)
    rewards = torch.as_tensor(batch[3]['policy_0'][0], dtype=torch.float32).view(-1, 1)
    dones = torch.as_tensor(batch[7]['policy_0'], dtype=torch.float32).view(-1, 1)
    from offpolicy.utils.util import mse_loss
    for q, expected_match in ((3.0, True), (5.0, False)):
        target = rewards + 0.9*(1 - dones)*q
        expected = 2*mse_loss(target).mean()                               # both heads predict 0
        assert bool(torch.isclose(info['critic_loss'], expected, atol=1e-5)) is expected_match, q


def test_the_actor_maximizes_the_first_critic_head():
    """TD3 updates the actor on Q1 only (Fujimoto et al. 2018, Algorithm 1); Q2 has the opposite sign here."""
    torch.manual_seed(9)
    args = _args()
    policies = _policies(args)
    trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    policy = policies['policy_0']
    policy.critic = _TwinCritic(1.0, -1.0)
    policy.critic_optimizer = torch.optim.SGD(policy.critic.parameters(), lr=0.0)
    policy.target_critic = _TwinCritic(0.0, 0.0)
    info, _, _ = trainer.shared_train_policy_on_batch('policy_0', _buffer(policies, args).sample(BATCH))
    assert info['update_actor']
    q1, q2 = policy.critic.outputs                                         # the actor-update call
    assert torch.isclose(info['actor_loss'], -q1.mean(), atol=1e-6)
    assert not torch.isclose(info['actor_loss'], -q2.mean(), atol=1e-3)


def test_restore_starts_the_targets_from_the_loaded_networks(tmp_path):
    """WP-ALG audit M4: the heuristic resume (MlpRunner.restore) used to leave the target networks random."""
    torch.manual_seed(10)
    args = _args()
    saved = _policies(args)
    for p_id, policy in saved.items():
        (tmp_path/p_id).mkdir()
        torch.save(policy.actor.state_dict(), tmp_path/p_id/'actor.pt')
        torch.save(policy.critic.state_dict(), tmp_path/p_id/'critic.pt')
    torch.manual_seed(11)
    runner = object.__new__(MlpRunner)
    runner.policies = _policies(args)
    runner.policy_ids = sorted(runner.policies)
    runner.model_dir = str(tmp_path) + '/'
    runner.restore()
    for p_id, policy in runner.policies.items():
        for live, target, source in ((policy.actor, policy.target_actor, saved[p_id].actor),
                                     (policy.critic, policy.target_critic, saved[p_id].critic)):
            for name, value in source.state_dict().items():
                assert torch.equal(live.state_dict()[name], value)
                assert torch.equal(target.state_dict()[name], value), (p_id, name)


def test_the_noise_scales_with_the_half_range_of_each_output():
    """WP-ALG audit B1: on a [0, 2] x [-1, 1] x [0, 0.5] Box the exploration std is act_noise_std x (1, 1, 0.25) and the
    target clip c x (1, 1, 0.25), as the TD3 code scales them by max_action."""
    torch.manual_seed(12)
    args = _args(act_noise_std=0.2)
    box = spaces.Box(np.array([0.0, -1.0, 0.0]), np.array([2.0, 1.0, 0.5]), dtype=np.float32)
    info = dict(_policy_info()['policy_0'], act_space=box)
    policy = MATD3Policy({'args': args, 'device': torch.device('cpu')}, info)
    with torch.no_grad():
        for parameter in policy.actor.parameters():
            parameter.zero_()                                              # tanh(0): the middle of every output
        policy.target_actor.load_state_dict(policy.actor.state_dict())
    obs = np.zeros((20000, OBS), dtype=np.float32)
    middle = torch.tensor([1.0, 0.0, 0.25])
    explored, _ = policy.get_actions(obs, explore=True)
    std = (explored - middle).std(dim=0)
    assert torch.allclose(std, torch.tensor([0.2, 0.2, 0.05]), rtol=0.05)
    policy.target_noise = 5.0
    target, _ = policy.get_actions(obs, use_target=True)
    spread = (target - middle).abs().max(dim=0).values
    assert torch.allclose(spread, torch.tensor([0.5, 0.5, 0.125]), atol=1e-5)


def test_the_target_noise_flag_is_a_float():
    """WP-ALG audit B2: --target_action_noise_std from a command line reached MATD3Policy as a string."""
    args = get_config().parse_args(['--target_action_noise_std', '0.3'])
    assert args.target_action_noise_std == 0.3
    policy = MATD3Policy({'args': args, 'device': torch.device('cpu')}, _policy_info()['policy_0'])
    policy.get_actions(np.zeros((2, OBS), dtype=np.float32), use_target=True)   # isinstance(target_noise, float)


def test_targets_move_only_with_the_actor_update():
    """TD3 Algorithm 1: the target networks are updated inside the delayed branch, not after every critic step."""
    torch.manual_seed(2)
    args = _args()
    policies = _policies(args)
    runner = object.__new__(MlpRunner)
    runner.trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    runner.policies, runner.policy_ids = policies, sorted(policies)
    runner.use_per, runner.use_same_share_obs, runner.batch_size = False, True, BATCH
    runner.use_soft_update, runner.hard_update_interval = True, 200
    runner.total_env_steps, runner.last_hard_update_T, runner.total_train_steps = 0, 0, 0
    runner.buffer = _buffer(policies, args)
    soft = {'n': 0}
    for policy in policies.values():
        original = policy.soft_target_updates
        policy.soft_target_updates = (lambda o=original: (soft.__setitem__('n', soft['n'] + 1), o()))
        policy.hard_target_updates = lambda: pytest.fail('hard update with soft updates enabled')
    for step in range(6):
        runner.total_env_steps = 1000*(step + 1)     # far beyond hard_update_interval: must still not hard-update
        runner.batch_train()
    assert soft['n'] == 3*AGENTS


# ---- D-M3-52: same update with less copying ------------------------------------------------------------------

def _update_runner(seed, full_sample):
    """A runner of two MATD3 policies on the shared buffer; full_sample=True samples every field of every policy."""
    torch.manual_seed(seed)
    args = _args()
    policies = _policies(args)
    runner = object.__new__(MlpRunner)
    runner.trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    runner.policies, runner.policy_ids = policies, sorted(policies)
    runner.use_per, runner.use_same_share_obs, runner.batch_size = False, True, BATCH
    runner.use_soft_update, runner.hard_update_interval = True, 200
    runner.total_env_steps, runner.last_hard_update_T, runner.total_train_steps = 0, 0, 0
    runner.buffer = _buffer(policies, args)
    if full_sample:
        original = runner.buffer.sample
        runner.buffer.sample = lambda batch_size, update_policy_id=None: original(batch_size)
    return runner


def _state(runner):
    out = {}
    for p_id, policy in runner.policies.items():
        for name in ('actor', 'critic', 'target_actor', 'target_critic'):
            for key, value in getattr(policy, name).state_dict().items():
                out[f'{p_id}/{name}/{key}'] = value.clone()
        for name in ('actor_optimizer', 'critic_optimizer'):
            for index, slot in getattr(policy, name).state_dict()['state'].items():
                for key, value in slot.items():
                    out[f'{p_id}/{name}/{index}/{key}'] = torch.as_tensor(value).clone()
    return out


def test_the_partial_sample_returns_the_same_values_for_every_field_the_update_reads():
    """SPEC-015 D-M3-52: one draw of indices; the updated policy gets every field, the others only their actions,
    next observations and next available actions (what get_update_info reads), the same arrays."""
    args = _args()
    buffer = _buffer(_policies(args), args)
    np.random.seed(21)
    full = buffer.sample(BATCH)
    np.random.seed(21)
    partial = buffer.sample(BATCH, update_policy_id='policy_0')
    for field, (a, b) in enumerate(zip(full, partial)):
        if a is None:
            assert b is None
            continue
        assert np.array_equal(a['policy_0'], b['policy_0']) if a['policy_0'] is not None else b['policy_0'] is None
        if field in (2, 4, 10):                                  # acts, next_obs, next_avail_acts
            assert (a['policy_1'] is None and b['policy_1'] is None) or np.array_equal(a['policy_1'], b['policy_1'])
        else:
            assert b['policy_1'] is None, field
    with pytest.raises(KeyError, match='policy_9'):
        buffer.sample(BATCH, update_policy_id='policy_9')


def test_training_with_the_partial_sample_is_bitwise_identical_to_the_full_sample():
    """D-M3-52: six steps of batch_train (critic, delayed actor and Polyak targets of both policies) leave every
    weight, target and Adam moment equal, bit for bit, with the partial and with the full sample."""
    states = []
    for full_sample in (True, False):
        runner = _update_runner(31, full_sample)
        np.random.seed(32)
        for step in range(6):
            runner.total_env_steps = step + 1
            runner.batch_train()
        states.append(_state(runner))
    reference, fast = states
    assert reference.keys() == fast.keys() and len(reference) > 20
    for key in reference:
        assert torch.equal(reference[key], fast[key]), key


def test_the_target_actions_stay_on_the_training_device_with_the_same_values():
    """D-M3-52: get_update_info returns the centralized next actions as one tensor (no .cpu() round trip), the
    concatenation of each policy's target actions with the same target noise."""
    torch.manual_seed(41)
    args = _args()
    policies = _policies(args)
    trainer = MATD3(args, AGENTS, policies, lambda a: f'policy_{a}', device=torch.device('cpu'))
    batch = _buffer(policies, args).sample(BATCH)
    obs, act, nobs, navail = batch[0], batch[2], batch[4], batch[10]
    torch.manual_seed(42)
    _, start, cent_nact = trainer.get_update_info('policy_1', obs, act, nobs, navail)
    torch.manual_seed(42)
    expected = torch.cat([policies[p].get_actions(np.concatenate(nobs[p], axis=0), use_target=True)[0]
                          for p in sorted(policies)], dim=-1)
    assert torch.is_tensor(cent_nact) and start == 1
    assert torch.equal(cent_nact, expected)


def test_the_kept_actor_update_mask_is_the_author_mask():
    """D-M3-52: 1 on the updated policy's action columns, 0 elsewhere, tiled over the batch; built once."""
    args = _args()
    trainer = MATD3(args, AGENTS, _policies(args), lambda a: f'policy_{a}', device=torch.device('cpu'))
    mask = trainer.actor_update_mask('policy_1', 1, BATCH)
    expected = np.tile(np.concatenate([np.zeros(ACT), np.ones(ACT)]).astype(np.float32), (BATCH, 1))
    assert torch.equal(mask, torch.as_tensor(expected))
    assert trainer.actor_update_mask('policy_1', 1, BATCH) is mask
    assert torch.equal(trainer.actor_update_mask('policy_0', 0, BATCH), torch.as_tensor(expected[:, ::-1].copy()))


# ---- 2. bounded actor and clipped target smoothing -----------------------------------------------------------

def _loud_policy(args, mask=None):
    policy = _policies(args, mask)['policy_0']
    with torch.no_grad():
        for parameter in policy.actor.parameters():
            parameter.mul_(50.0)
        policy.target_actor.load_state_dict(policy.actor.state_dict())
    return policy


def test_the_actor_output_is_squashed_into_the_box():
    torch.manual_seed(3)
    policy = _loud_policy(_args())
    obs = np.random.default_rng(0).normal(size=(64, OBS)).astype(np.float32)*10
    raw = policy.actor(obs)
    assert float(raw.abs().max()) > 1.5                     # the linear head leaves the box
    actions, _ = policy.get_actions(obs)
    assert float(actions.abs().max()) <= 1.0
    assert torch.allclose(actions, torch.tanh(raw), atol=1e-6)


def test_target_noise_is_clipped_and_the_target_action_stays_in_the_box():
    torch.manual_seed(4)
    args = _args(target_action_noise_std=5.0)
    policy = _loud_policy(args)
    policy.target_noise = 5.0
    obs = np.random.default_rng(1).normal(size=(256, OBS)).astype(np.float32)
    clean = torch.tanh(policy.target_actor(obs))
    target, _ = policy.get_actions(obs, use_target=True)
    assert float(target.abs().max()) <= 1.0
    assert float((target - clean).abs().max()) <= 0.5 + 1e-6
    assert policy.target_noise_clip == 0.5


def test_exploration_actions_are_clipped_to_the_box():
    torch.manual_seed(5)
    policy = _loud_policy(_args(act_noise_std=3.0))
    obs = np.random.default_rng(2).normal(size=(256, OBS)).astype(np.float32)
    actions, _ = policy.get_actions(obs, explore=True)
    assert float(actions.abs().max()) <= 1.0


# ---- 6. padded action dimensions -------------------------------------------------------------------------------

def test_padded_dimensions_are_zero_in_every_action():
    torch.manual_seed(6)
    policy = _loud_policy(_args(act_noise_std=0.5), mask=[1.0, 1.0, 0.0])
    obs = np.random.default_rng(3).normal(size=(32, OBS)).astype(np.float32)
    for kwargs in ({}, {'explore': True}, {'use_target': True}, {'use_gumbel': True}):
        actions, _ = policy.get_actions(obs, **kwargs)
        assert torch.all(actions[:, 2] == 0), kwargs
        assert torch.any(actions[:, :2] != 0), kwargs
    random_actions = policy.get_random_actions(obs)
    assert np.all(random_actions[:, 2] == 0) and np.any(random_actions[:, :2] != 0)


# ---- 9. diagnostics -----------------------------------------------------------------------------------------

def test_rollout_diagnostics_count_saturation_and_out_of_box_exploration():
    torch.manual_seed(7)
    policy = _loud_policy(_args(act_noise_std=3.0), mask=[1.0, 1.0, 0.0])
    obs = np.random.default_rng(4).normal(size=(64, OBS)).astype(np.float32)*10
    policy.get_actions(obs, explore=True)
    policy.get_actions(obs, use_target=True)                       # not a rollout action: not counted
    diag = policy.pop_rollout_diagnostics()
    assert diag['steps'] == 64
    assert diag['actor_preactivation_norm_mean'] > 1.0
    assert 0.0 < diag['actor_saturation_fraction'] <= 1.0
    assert 0.0 < diag['exploration_out_of_bounds_fraction'] <= 1.0
    assert policy.pop_rollout_diagnostics()['steps'] == 0         # reset per episode


def test_the_launcher_writes_the_mean_rollout_diagnostics_of_the_policies():
    """Item 9 through the launcher's own function: means over the policies, warm-up offset in env_episode."""
    import importlib.util
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    spec = importlib.util.spec_from_file_location('matd3_launcher_fixes', REPO/'CityLearn/scripts/train_citylearn_v3_matd3.py')
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    torch.manual_seed(14)
    policies = {'policy_0': _loud_policy(_args(act_noise_std=3.0)), 'policy_1': _policies(_args())['policy_1']}
    obs = np.random.default_rng(6).normal(size=(10, OBS)).astype(np.float32)*10
    policies['policy_0'].get_actions(obs, explore=True)
    policies['policy_1'].get_actions(obs[:4], explore=True)
    expected = {p: dict(policy._diag) for p, policy in policies.items()}
    runner = SimpleNamespace(policies=policies, trainer=SimpleNamespace(num_updates={'policy_0': 6, 'policy_1': 6}),
                             total_train_steps=6)
    row = launcher.matd3_episode_diagnostics(runner, training_episode=2, warmup_episodes=3)
    assert row['env_episode'] == 4 and row['phase'] == 'train' and row['trainer_num_updates'] == {'policy_0': 6,
                                                                                                    'policy_1': 6}
    means = [expected[p]['saturated']/expected[p]['entries'] for p in sorted(expected)]
    assert row['actor_saturation_fraction'] == pytest.approx(float(np.mean(means)))
    assert [row['per_policy'][p]['steps'] for p in sorted(policies)] == [10, 4]
    assert all(policy.pop_rollout_diagnostics()['steps'] == 0 for policy in policies.values())   # popped


# ---- 3. time-limit truncation in the runner ----------------------------------------------------------------

class _TruncatingEnv:
    """Two agents, a 3-step split; the third step ends the data (a time limit, not a terminal state)."""
    num_envs = 1

    def __init__(self):
        self.t = 0
        self.resets = 0

    def reset(self):
        self.t = 0
        self.resets += 1
        return np.full((1, AGENTS, OBS), -100.0 - self.resets, dtype=np.float32)

    def step(self, actions):
        self.t += 1
        obs = np.full((1, AGENTS, OBS), float(self.t), dtype=np.float32)
        done = self.t >= 3
        return (obs, np.ones((1, AGENTS), dtype=np.float32), np.full((1, AGENTS), done),
                [{'bad_transition': done}])


def _stub_runner(env):
    args = _args()
    policies = _policies(args)
    runner = object.__new__(MPERunner)
    runner.env = runner.eval_env = env
    runner.num_envs = runner.num_eval_envs = 1
    runner.policies, runner.policy_ids = policies, sorted(policies)
    runner.policy_info = _policy_info()
    runner.policy_act_dim = {p: ACT for p in policies}
    runner.num_agents, runner.agent_ids = AGENTS, list(range(AGENTS))
    runner.episode_length = 3
    runner.finish_first_train_reset = False
    runner.total_env_steps = runner.last_train_T = 0
    runner.train_interval = 10**9
    runner.train = lambda: None
    runner.total_train_steps = 0
    stored = []
    import copy
    runner.buffer = SimpleNamespace(insert=lambda n, *data: stored.append(copy.deepcopy(data)))
    return runner, stored


def test_the_end_of_the_split_is_stored_as_a_truncation_with_the_real_final_observation():
    env = _TruncatingEnv()
    runner, stored = _stub_runner(env)
    runner.separated_collect_rollout(explore=True, training_episode=True, warmup=False)
    assert len(stored) == 3
    last = stored[-1]
    next_obs, dones_env = last[4], last[7]
    for p_id in runner.policy_ids:
        assert np.all(next_obs[p_id] == 3.0)                 # the real final observation, not the reset one
        assert not np.any(dones_env[p_id])                   # bootstrap: not a terminal state
    assert env.resets == 2                                   # first reset + the reset after the time limit
    assert np.all(runner.obs == -102.0)                      # the next episode starts from the reset observation


def test_a_genuine_terminal_state_still_cuts_the_bootstrap():
    class _Terminal(_TruncatingEnv):
        def step(self, actions):
            obs, rew, done, _ = super().step(actions)
            return obs, rew, done, [{'bad_transition': False}]

    runner, stored = _stub_runner(_Terminal())
    runner.separated_collect_rollout(explore=True, training_episode=True, warmup=False)
    assert all(np.all(stored[-1][7][p]) for p in runner.policy_ids)


def test_the_critic_state_comes_from_the_environment_before_the_reset():
    """WP-ALG item 5: with share_observation() the replay's share_obs is the env's critic state (CityLearn state()),
    the final one taken before the reset, and the carried one after it."""
    class _StateEnv(_TruncatingEnv):
        def share_observation(self):
            return np.full((1, 7), 1000.0*self.resets + self.t, dtype=np.float32)

    env = _StateEnv()
    runner, stored = _stub_runner(env)
    runner.separated_collect_rollout(explore=True, training_episode=True, warmup=False)
    first, last = stored[0], stored[-1]
    assert np.all(first[1]['policy_0'] == 1000.0)           # share_obs after the first reset
    assert np.all(last[5]['policy_0'] == 1003.0)            # final state, before the reset
    assert np.all(runner.share_obs == 2000.0)               # carried state of the next episode
