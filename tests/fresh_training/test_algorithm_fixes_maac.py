"""WP-ALG (owner authorization 2026-12-04): MAAC with the multi-discrete head (D-M3-9) weighs the entropy per branch.

Q(s, a) is the mean over the K branches of Q_k(s, a_k) (critics.py), while log pi is the sum over the K branches
(policies.py). In the soft target  r + gamma (Q' - log pi'/reward_scale)  and in the policy loss the entropy then
weighed K times the scale of Q. Item 5 divides log pi by K in both, i.e. it uses the mean entropy per branch, the
scale of the mean-Q critic. Item 9 records that per-branch entropy for every update (the launcher writes its mean
per episode). A single-categorical agent (no branches) keeps the author's terms (K = 1).
"""
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
from gymnasium import spaces

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(scope='module')
def maac():
    sys.path.insert(0, str(REPO/'external/MAAC'))
    for name in [m for m in list(sys.modules) if m == 'utils' or m.startswith(('utils.', 'algorithms'))]:
        del sys.modules[name]
    import algorithms.attention_sac as module
    yield module
    sys.path.remove(str(REPO/'external/MAAC'))
    for name in [m for m in list(sys.modules) if m == 'utils' or m.startswith(('utils.', 'algorithms'))]:
        del sys.modules[name]


class _Env:
    def __init__(self, action_space, obs=6):
        self.action_space = action_space
        self.observation_space = [spaces.Box(-1, 1, shape=(obs,)) for _ in action_space]


class _Log:
    def __init__(self):
        self.scalars = {}

    def add_scalar(self, key, value, *a, **k):
        self.scalars.setdefault(key, []).append(float(value))

    def add_scalars(self, *a, **k):
        pass


BATCH, OBS = 8, 6
SPACES = [spaces.MultiDiscrete([5, 5, 5]), spaces.MultiDiscrete([5]), spaces.Discrete(4)]


def _model(maac, reward_scale=10.0):
    torch.manual_seed(0)
    spaces_ = [spaces.MultiDiscrete([5, 5, 5]), spaces.MultiDiscrete([5]), spaces.MultiDiscrete([5, 5])]
    model = maac.AttentionSAC.init_from_env(_Env(spaces_), attend_heads=1, critic_hidden_dim=16,
                                            pol_hidden_dim=16, reward_scale=reward_scale, gamma=0.9)
    model.prep_training(device='cpu')
    return model


def _sample(model):
    sizes = [a.policy.fc3.out_features for a in model.agents]
    obs = [torch.randn(BATCH, OBS) for _ in sizes]
    acs = [agent.policy(o, sample=True).detach() for agent, o in zip(model.agents, obs)]
    return obs, acs, [torch.randn(BATCH) for _ in sizes], [torch.randn(BATCH, OBS) for _ in sizes], \
        [torch.zeros(BATCH) for _ in sizes]


class _ConstLogPi(torch.nn.Module):
    """A target policy whose log pi is a constant c (sum over its branches) and whose action is a fixed one-hot."""

    def __init__(self, width, c):
        super().__init__()
        self.width, self.c = width, c

    def forward(self, obs, return_log_pi=False, **kwargs):
        act = torch.zeros(obs.shape[0], self.width)
        act[:, 0] = 1.0
        return act, torch.full((obs.shape[0], 1), self.c)


def test_the_soft_target_uses_the_mean_log_pi_per_branch(maac, monkeypatch):
    model = _model(maac, reward_scale=10.0)
    c = -3.0
    for agent in model.agents:
        agent.target_policy = _ConstLogPi(agent.policy.fc3.out_features, c)
    model.target_critic = lambda inputs, **k: [torch.zeros(BATCH, 1) for _ in inputs]
    targets = []

    def spy(prediction, target):
        targets.append(target.detach().clone())
        return ((prediction - target)**2).mean()

    monkeypatch.setattr(maac, 'MSELoss', spy)
    obs, acs, rews, next_obs, dones = _sample(model)
    model.update_critic((obs, acs, rews, next_obs, dones), logger=None)
    for a_i, k in enumerate([3, 1, 2]):
        expected = rews[a_i].view(-1, 1) - c/k/10.0
        assert torch.allclose(targets[a_i], expected, atol=1e-6), a_i


def test_the_policy_loss_weighs_the_mean_entropy_per_branch(maac):
    model = _model(maac, reward_scale=10.0)
    c = -2.0

    class _Policy(torch.nn.Module):
        def __init__(self, width):
            super().__init__()
            self.w = torch.nn.Parameter(torch.zeros(1))
            self.width = width

        def forward(self, obs, **kwargs):
            act = torch.zeros(obs.shape[0], self.width)
            act[:, 0] = 1.0
            probs = torch.full((obs.shape[0], self.width), 1.0/self.width)
            log_pi = torch.full((obs.shape[0], 1), c) + 0*self.w
            return act, probs, log_pi, [torch.zeros(())], torch.tensor(0.7)

    for agent in model.agents:
        agent.policy = _Policy(agent.policy.fc3.out_features)
        agent.policy_optimizer = torch.optim.SGD(agent.policy.parameters(), lr=0.0)
    class _Critic(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.w = torch.nn.Parameter(torch.zeros(1))

        def forward(self, inputs, **kwargs):
            return [(torch.zeros(BATCH, 1), torch.zeros(BATCH, inp[1].shape[1])) for inp in inputs]

    model.critic = _Critic()
    log = _Log()
    model.update_policies(_sample_from(model), logger=log)
    for a_i, k in enumerate([3, 1, 2]):
        loss = log.scalars[f'agent{a_i}/losses/pol_loss'][0]
        assert loss == pytest.approx(c*(c/k/10.0), rel=1e-5), a_i


def _sample_from(model):
    widths = [a.policy.width for a in model.agents]
    obs = [torch.randn(BATCH, OBS) for _ in widths]
    return obs, [torch.zeros(BATCH, w) for w in widths], [torch.zeros(BATCH) for _ in widths], obs, \
        [torch.zeros(BATCH) for _ in widths]


def test_every_update_records_the_entropy_per_branch(maac):
    """Item 9: each policy update records, per agent, the entropy of its K-branch policy divided by K."""
    model = _model(maac)
    for agent in model.agents:                       # no parameter change: the recorded and the recomputed agree
        agent.policy_optimizer = torch.optim.SGD(agent.policy.parameters(), lr=0.0)
    sample = _sample(model)
    model.update_policies(sample, logger=_Log())
    model.update_policies(sample, logger=_Log())
    rows = model.pop_branch_entropy()
    assert len(rows) == 2 and len(rows[0]) == 3
    with torch.no_grad():
        for a_i, k in enumerate([3, 1, 2]):
            torch.manual_seed(0)
            _, _, _, _, ent = model.agents[a_i].policy(sample[0][a_i], return_all_probs=True, return_log_pi=True,
                                                         regularize=True, return_entropy=True)
            assert rows[-1][a_i] == pytest.approx(float(ent)/k, rel=1e-5), a_i
            assert 0.0 < rows[-1][a_i] <= float(torch.log(torch.tensor(5.0))) + 1e-6
    assert model.pop_branch_entropy() == []


@pytest.fixture(scope='module')
def launcher(maac):
    import importlib.util
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    spec = importlib.util.spec_from_file_location('maac_launcher_fixes', REPO/'CityLearn/scripts/train_citylearn_v3_maac.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_launcher_stores_the_end_of_the_split_as_a_bootstrap_transition(maac, launcher):
    """Item 3 with the author's ReplayBuffer: a time-limit end (bad_transition) is stored with done 0, a genuine terminal
    state with done 1."""
    from utils.buffer import ReplayBuffer
    buffer = ReplayBuffer(10, 2, [OBS, OBS], [5, 5])
    obs = np.zeros((1, 2, OBS), dtype=np.float32)
    acts = [np.eye(5, dtype=np.float32)[[0]], np.eye(5, dtype=np.float32)[[1]]]
    rews, dones = np.ones((1, 2)), np.ones((1, 2), dtype=bool)
    launcher.maac_push_transition(buffer, obs, acts, rews, obs + 1, dones, [{'bad_transition': True}])
    launcher.maac_push_transition(buffer, obs, acts, rews, obs + 1, dones, [{'bad_transition': False}])
    assert [float(buffer.done_buffs[a][0]) for a in range(2)] == [0.0, 0.0]
    assert [float(buffer.done_buffs[a][1]) for a in range(2)] == [1.0, 1.0]
    assert np.all(buffer.next_obs_buffs[0][0] == 1.0)                        # the real final observation


def test_episode_diagnostics_name_the_per_branch_and_the_joint_temperature(maac, launcher):
    """Audit M3: alpha is per branch (std / reward_scale in reward units); the joint temperature is 1/(rs K)."""
    from utils.buffer import ReplayBuffer
    model = _model(maac, reward_scale=10.0)
    buffer = ReplayBuffer(8, 3, [OBS]*3, [15, 5, 10])
    rng = np.random.default_rng(0)
    for _ in range(4):
        rewards = rng.normal(size=(1, 3))
        buffer.push(np.zeros((1, 3, OBS), dtype=np.float32), [np.zeros((1, w), dtype=np.float32) for w in (15, 5, 10)],
                    rewards, np.zeros((1, 3, OBS), dtype=np.float32), np.zeros((1, 3)))
    row = launcher.maac_episode_diagnostics(model, training_episode=2, replay_buffer=buffer, reward_scale=10.0,
                                            norm_rews=True)
    stds = [float(np.std(buf[:4])) for buf in buffer.rew_buffs]
    assert row['entropy_weight_per_branch_by_agent'] == pytest.approx([sd/10.0 for sd in stds])
    assert row['joint_entropy_temperature_by_agent'] == pytest.approx([1/30, 1/10, 1/20])
    assert 'effective_entropy_weight_by_agent' not in row
    assert row['entropy_branches'] == [3, 1, 2] and row['env_episode'] == 1 and row['phase'] == 'train'


def test_a_single_categorical_agent_keeps_the_author_terms(maac):
    torch.manual_seed(3)
    model = maac.AttentionSAC.init_from_env(_Env([spaces.Discrete(7), spaces.Discrete(4), spaces.Discrete(3)]),
                                            attend_heads=1, critic_hidden_dim=16, pol_hidden_dim=16)
    assert model.entropy_branches == [1, 1, 1]
