"""SPEC-015 D-M3-15 (factura_v18, owner 2026-11-30): MASAC's replay is stored compact and trains bit-identically.

The author's ReplayBuffer stores every field as float64 (np.empty) and the learner casts each sampled batch to
float32 (``u`` to int64) before any network sees it. Storing the real fields as float32 does that same cast at
storage; masks, one-hots, flags and action levels are exact in uint8. These tests store the same episodes in the
author's buffer and in the compact one and compare, bit for bit, the tensors the learner receives.
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch

REPO = Path(__file__).resolve().parents[2]
for path in (REPO/'CityLearn/scripts', REPO/'external/MARL/src'):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import masac_runtime_optimizations as mro  # noqa: E402
from common.replay_buffer import ReplayBuffer  # noqa: E402

AGENTS, OBS, STATE, BRANCHES, LEVELS, T = 3, 7, 11, 4, 5, 30
N_ACTIONS = BRANCHES*LEVELS


def _args():
    return SimpleNamespace(n_actions=N_ACTIONS, n_agents=AGENTS, state_shape=STATE, obs_shape=OBS,
                           episode_limit=T, action_branches=(BRANCHES, LEVELS), alg='msac', cuda=False,
                           citylearn_preload_batch_device='cpu')


def _episode(rng):
    """One episode as external/MARL/src/common/rollout.py builds it (float64 arrays, batch dim 1)."""
    u = rng.randint(0, LEVELS, size=(1, T, AGENTS, BRANCHES)).astype(float)
    onehot = mro._onehot_from_u(u[0], N_ACTIONS, (BRANCHES, LEVELS))[None]
    avail = (rng.rand(1, T, AGENTS, N_ACTIONS) > 0.2).astype(float)
    terminated = np.zeros((1, T, 1))
    terminated[0, -1] = 1.0
    o = rng.randn(1, T, AGENTS, OBS)*3.7
    s = rng.randn(1, T, STATE)*11.3
    return {'o': o, 'o_next': np.concatenate([o[:, 1:], o[:, -1:]], axis=1), 's': s,
            's_next': np.concatenate([s[:, 1:], s[:, -1:]], axis=1), 'r': rng.randn(1, T, 1)*123.456,
            'u': u, 'avail_u': avail, 'avail_u_next': np.concatenate([avail[:, 1:], avail[:, -1:]], axis=1),
            'u_onehot': onehot, 'padded': np.zeros((1, T, 1)), 'terminated': terminated}


def _buffers(episodes=4, size=3):
    author, compact = ReplayBuffer(_args(), size), ReplayBuffer(_args(), size)
    info = mro.install_compact_replay(compact)
    rng = np.random.RandomState(7)
    for _ in range(episodes):          # more episodes than slots: the ring overwrites like the author's
        episode = _episode(rng)
        author.store_episode({k: v.copy() for k, v in episode.items()})
        compact.store_episode({k: v.copy() for k, v in episode.items()})
    return author, compact, info


def _prepared(batch):
    return mro._prepare_batch(SimpleNamespace(args=_args()), batch)


def _assert_identical(a, b):
    assert set(a) == set(b)
    for key in a:
        assert a[key].dtype == b[key].dtype, key
        assert torch.equal(a[key], b[key]), key


def test_the_compact_buffer_stores_float32_and_uint8_and_takes_a_fraction_of_the_ram():
    author, compact, info = _buffers()
    assert all(v.dtype == np.float64 for v in author.buffers.values())
    for key in mro.COMPACT_FLOAT_FIELDS:
        assert compact.buffers[key].dtype == np.float32, key
    for key in mro.COMPACT_UINT8_FIELDS:
        assert compact.buffers[key].dtype == np.uint8, key
    assert (compact.current_idx, compact.current_size) == (author.current_idx, author.current_size)
    assert info['allocated_gib'] < 0.3*info['allocated_gib_author_float64']


def test_the_author_sampler_gives_the_learner_bit_identical_batches():
    author, compact, _ = _buffers()
    np.random.seed(11)
    a = author.sample(5)
    np.random.seed(11)
    b = compact.sample(5)
    _assert_identical(_prepared(a), _prepared(b))


def test_the_sequence_windows_give_the_learner_bit_identical_batches():
    author, compact, _ = _buffers()
    batches = []
    for buffer in (author, compact):
        rng = np.random.RandomState(3)
        batches.append(mro.sequence_windows(buffer.buffers, buffer.current_size, 6, length=8, burn_in=4,
                                            episode_limit=T, rng=rng))
    _assert_identical(_prepared(batches[0]), _prepared(batches[1]))


def test_a_value_uint8_cannot_hold_is_refused_not_truncated():
    _, compact, _ = _buffers(episodes=0)
    episode = _episode(np.random.RandomState(1))
    episode['u'] = episode['u'] + 0.5
    with pytest.raises(ValueError, match="'u'"):
        compact.store_episode(episode)
    assert compact.current_size == 0


def test_the_compact_replay_is_installed_only_on_an_empty_buffer():
    author, _, _ = _buffers(episodes=1)
    with pytest.raises(ValueError, match='empty'):
        mro.install_compact_replay(author)


def test_the_exact_resume_chunk_rebuilds_the_compact_buffer():
    # D-M3-14 checkpoints the replay delta; it must rebuild the compact storage exactly.
    _, compact, _ = _buffers(episodes=0, size=3)
    rng = np.random.RandomState(5)
    chunks = []
    for episode_number in range(1, 5):
        episode = _episode(rng)
        compact.store_episode(episode)
        chunks.append({'episode': episode_number, 'arrays': mro.replay_chunk(compact, episode)})
    digest = mro.replay_digest(compact)
    fresh = ReplayBuffer(_args(), 3)
    mro.install_compact_replay(fresh)
    mro.rebuild_replay_buffer(fresh, chunks[-3:], 4)
    assert mro.replay_digest(fresh) == digest


def test_the_launcher_sizes_the_compact_storage():
    import train_citylearn_v3_masac as masac
    compact_gib = masac.estimate_compact_replay_buffer_gib(
        buffer_size=3, episode_limit=T, n_agents=AGENTS, n_actions=N_ACTIONS, obs_shape=OBS, state_shape=STATE,
        action_branches=BRANCHES)
    _, compact, _ = _buffers()
    assert compact_gib*1024**3 == sum(v.nbytes for v in compact.buffers.values())
