"""SPEC-015 D-M3-14: an episode checkpoint restores the exact state, verifies every file and prunes what it no longer needs."""
import json
import random
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'CityLearn/scripts'))

import episode_resume as er  # noqa: E402


def _learner():
    torch.manual_seed(0)
    net = torch.nn.Linear(3, 2)
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    net(torch.ones(4, 3)).sum().backward()
    opt.step()
    return net, opt


@pytest.fixture(autouse=True)
def _no_providers():
    er.clear_state_providers()
    yield
    er.clear_state_providers()


def test_a_checkpoint_restores_weights_optimizers_rng_counters_and_providers(tmp_path):
    net, opt = _learner()
    seen = {'steps': 17}
    er.register_state_provider('observer', lambda: dict(seen), lambda state: seen.update(state))
    np.random.seed(5)
    random.seed(5)
    torch.manual_seed(5)
    er.save_episode_checkpoint(tmp_path, algorithm='maac', episode=2, modules={'net': net},
                               optimizer_specs=[{'owner': 'critic', 'optimizer': opt}], counters={'train_steps': 2},
                               replay_chunk={'o': np.arange(6.0).reshape(2, 3)})
    expected = (np.random.rand(), random.random(), torch.rand(1).item())
    weights = {k: v.clone() for k, v in net.state_dict().items()}
    # Change everything, then restore.
    np.random.seed(99)
    random.seed(99)
    torch.manual_seed(99)
    seen['steps'] = 0
    with torch.no_grad():
        for p in net.parameters():
            p.add_(1.0)
    other = torch.optim.Adam(net.parameters(), lr=1e-3)
    checkpoint = er.load_episode_checkpoint(tmp_path, algorithm='MAAC')
    net.load_state_dict(checkpoint['modules']['net'])
    info = er.restore_common(checkpoint, [{'owner': 'critic', 'optimizer': other}])
    assert info['episode'] == 2 and checkpoint['counters'] == {'train_steps': 2} and seen['steps'] == 17
    assert all(torch.equal(net.state_dict()[k], weights[k]) for k in weights)
    assert other.state_dict()['state'][0]['step'] == opt.state_dict()['state'][0]['step']
    assert (np.random.rand(), random.random(), torch.rand(1).item()) == expected
    np.testing.assert_array_equal(checkpoint['replay_chunks'][0]['arrays']['o'], np.arange(6.0).reshape(2, 3))


def test_old_states_and_chunks_beyond_the_buffer_are_pruned(tmp_path):
    net, opt = _learner()
    for episode in range(1, 5):
        er.save_episode_checkpoint(tmp_path, algorithm='MATD3', episode=episode, modules={'net': net},
                                   replay_chunk={'x': np.full(3, episode)}, replay_keep_last=2)
    root = er.resume_root(tmp_path)
    assert sorted(p.name for p in root.glob('state_ep_*.pt')) == ['state_ep_00004.pt']
    assert sorted(p.name for p in (root/'replay').glob('*.npz')) == ['ep_00003.npz', 'ep_00004.npz']
    checkpoint = er.load_episode_checkpoint(tmp_path, algorithm='MATD3')
    assert [c['episode'] for c in checkpoint['replay_chunks']] == [3, 4]
    assert er.checkpoint_episode(tmp_path) == 4


def test_a_missing_or_changed_file_and_another_algorithm_are_refused(tmp_path):
    net, opt = _learner()
    er.save_episode_checkpoint(tmp_path, algorithm='MAAC', episode=1, modules={'net': net},
                               replay_chunk={'x': np.zeros(2)})
    with pytest.raises(er.EpisodeResumeError):
        er.load_episode_checkpoint(tmp_path, algorithm='HAPPO')
    chunk = next((er.resume_root(tmp_path)/'replay').glob('*.npz'))
    chunk.write_bytes(b'changed')
    with pytest.raises(er.EpisodeResumeError, match='changed'):
        er.load_episode_checkpoint(tmp_path, algorithm='MAAC')


def test_owners_and_providers_must_match(tmp_path):
    net, opt = _learner()
    er.register_state_provider('supervisor', lambda: {'steps': 1}, lambda state: None)
    er.save_episode_checkpoint(tmp_path, algorithm='HAPPO', episode=1, modules={'net': net},
                               optimizer_specs=[{'owner': 'actor', 'optimizer': opt}])
    checkpoint = er.load_episode_checkpoint(tmp_path, algorithm='HAPPO')
    with pytest.raises(er.EpisodeResumeError, match='owners'):
        er.restore_common(checkpoint, [{'owner': 'critic', 'optimizer': opt}])
    er.register_state_provider('observer', lambda: {}, lambda state: None)
    with pytest.raises(er.EpisodeResumeError, match='providers'):
        er.restore_common(checkpoint, [{'owner': 'actor', 'optimizer': opt}])


def test_no_checkpoint_is_none_and_a_finished_attempt_clears_its_files(tmp_path):
    assert er.load_episode_checkpoint(tmp_path, algorithm='HAPPO') is None
    net, _ = _learner()
    er.save_episode_checkpoint(tmp_path, algorithm='HAPPO', episode=1, modules={'net': net})
    assert json.loads((er.resume_root(tmp_path)/er.MANIFEST).read_text(encoding='utf-8'))['episode'] == 1
    er.clear_episode_checkpoints(tmp_path)
    assert not er.resume_root(tmp_path).exists()


def test_a_resume_rewinds_appended_logs_and_removes_later_files(tmp_path):
    net, _ = _learner()
    (tmp_path/'data').mkdir()
    log, state = tmp_path/'data/timeseries.csv', tmp_path/'live_progress.json'
    log.write_text('ep1\n', encoding='utf-8')
    state.write_text('{"episode": 1}', encoding='utf-8')
    er.save_episode_checkpoint(tmp_path, algorithm='HAPPO', episode=1, modules={'net': net})
    # The cut happens in the middle of episode 2.
    log.write_text('ep1\nep2-partial\n', encoding='utf-8')
    state.write_text('{"episode": 2}', encoding='utf-8')
    (tmp_path/'data/episode_2.json').write_text('{}', encoding='utf-8')
    report = er.rewind_artifacts_to_checkpoint(tmp_path)
    assert log.read_text(encoding='utf-8') == 'ep1\n'
    assert report['truncated'] == ['data/timeseries.csv'] and report['removed'] == ['data/episode_2.json']
    assert report['rewritten'] == ['live_progress.json']           # rewritten by the launcher on resume
    log.unlink()
    with pytest.raises(er.EpisodeResumeError, match='missing'):
        er.rewind_artifacts_to_checkpoint(tmp_path)
