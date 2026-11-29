"""factura_v16: MASAC trains on R2D2 windows of its stored episodes, never on whole 8760-step episodes.

Measured on iquitos_v6_trial13, the author's update over 32 whole episodes needs ~258 GiB of GPU memory.
The windows (Kapturowski et al. 2019; Hausknecht and Stone 2015) train ``length`` steps after a GRU
burn-in that is out of the loss; at the start of an episode the zero state is the true one.
"""
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'CityLearn/scripts'))

from masac_runtime_optimizations import install_sequence_replay, sequence_windows  # noqa: E402

T = 40


def _buffers(episodes=3):
    """Episode e, step t holds the value 1000*e + t in every per-step field."""
    steps = np.arange(T, dtype=float)
    value = np.stack([1000*e + steps for e in range(episodes)])[:, :, None]
    terminated = np.zeros((episodes, T, 1))
    terminated[:, -1] = 1.0
    return {'o': value.copy(), 's': value.copy(), 'r': value.copy(), 'u': value.copy(),
            'avail_u': np.ones((episodes, T, 2)), 'padded': np.zeros((episodes, T, 1)), 'terminated': terminated}


class Fixed:
    """A random source that returns the given episodes and first trained steps."""

    def __init__(self, episodes, first):
        self.calls = [np.asarray(episodes), np.asarray(first)]

    def randint(self, low, high, size):
        out = self.calls.pop(0)
        assert out.shape == (size,) and out.min() >= low and out.max() < high
        return out


def test_a_window_trains_its_length_after_a_burn_in_out_of_the_loss():
    out = sequence_windows(_buffers(), 3, 2, length=8, burn_in=4, episode_limit=T, rng=Fixed([2, 0], [20, 31]))
    assert out['o'].shape == (2, 12, 1)
    np.testing.assert_array_equal(out['o'][0, :, 0], 2000 + np.arange(16, 28))   # 4 burn-in + 8 trained
    np.testing.assert_array_equal(out['padded'][0, :, 0], [1]*4 + [0]*8)
    np.testing.assert_array_equal(out['o'][1, :, 0], np.arange(27, 39))
    assert out['terminated'][1].sum() == 0                                          # step 39 is not inside


def test_at_the_start_of_an_episode_the_window_needs_no_burn_in_and_is_padded():
    out = sequence_windows(_buffers(), 3, 1, length=8, burn_in=4, episode_limit=T, rng=Fixed([1], [2]))
    # steps 0..9: 2 of burn-in, 8 trained; the last 2 places repeat step 9 and are padded
    np.testing.assert_array_equal(out['o'][0, :, 0], [1000, 1001] + list(1002 + np.arange(8)) + [1009, 1009])
    np.testing.assert_array_equal(out['padded'][0, :, 0], [1, 1] + [0]*8 + [1, 1])
    assert out['terminated'][0].sum() == 0
    np.testing.assert_array_equal(out['avail_u'][0], np.ones((12, 2)))              # padding stays a valid step


def test_a_window_ending_the_episode_keeps_its_termination():
    out = sequence_windows(_buffers(), 3, 1, length=8, burn_in=4, episode_limit=T, rng=Fixed([0], [T - 8]))
    np.testing.assert_array_equal(out['o'][0, :, 0], np.arange(T - 12, T))
    assert out['terminated'][0, -1, 0] == 1.0 and out['terminated'][0, :-1].sum() == 0


def test_every_trained_step_of_an_episode_can_be_drawn():
    rng = np.random.RandomState(0)
    trained = np.zeros(T)
    for _ in range(400):
        out = sequence_windows(_buffers(1), 1, 4, length=8, burn_in=4, episode_limit=T, rng=rng)
        for row in range(4):
            steps = out['o'][row, :, 0][out['padded'][row, :, 0] == 0].astype(int)
            trained[steps] += 1
    assert (trained > 0).all()


@pytest.mark.parametrize('length, burn_in, stored', [(0, 4, 3), (T + 1, 4, 3), (8, -1, 3), (8, 4, 0)])
def test_an_invalid_window_is_refused(length, burn_in, stored):
    with pytest.raises(ValueError):
        sequence_windows(_buffers(), stored, 1, length=length, burn_in=burn_in, episode_limit=T)


def test_the_runner_trains_on_windows_of_burn_in_plus_length():
    calls = []

    class Buffer:
        buffers, current_size = _buffers(), 3

        def sample(self, n):
            raise AssertionError('the author sampler must not be used')

    class Learner:
        def train_critic(self, batch, max_episode_len, train_step, epsilon=None):
            calls.append(('critic', batch['o'].shape, max_episode_len))

        def train_actor(self, batch, max_episode_len, actor_sample_times=None):
            calls.append(('actor', batch['o'].shape, max_episode_len))

    class Runner:
        actor_critic_buffer, qmix_pg_learner = Buffer(), Learner()

        class args:
            episode_limit = T

    runner = Runner()
    info = install_sequence_replay(runner, length=8, burn_in=4, batch_size=5)
    batch = runner.actor_critic_buffer.sample(3)        # the author asks for min(stored, 32) episodes
    runner.qmix_pg_learner.train_critic(batch, T, 0)
    runner.qmix_pg_learner.train_actor(batch, T, 5)
    assert calls == [('critic', (5, 12, 1), 12), ('actor', (5, 12, 1), 12)]
    assert info['trained_transitions_per_update'] == 40 and info['window'] == 12


def test_the_campaign_runs_masac_on_weekly_windows():
    row = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['MASAC']
    assert row['fixed']['sequence_length'] == 168 and row['fixed']['sequence_burn_in'] == 24
    assert row['fixed_flags']['sequence_length'] == '--sequence-length'
    assert row['fixed_flags']['sequence_burn_in'] == '--sequence-burn-in'
    assert 'hyperparameter_grid_override' not in row           # D-M3-8 retired: the whole shared grid
