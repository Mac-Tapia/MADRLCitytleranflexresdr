"""SPEC-015 D-M3-14: an interrupted MAAC attempt resumed with --resume-exact equals the uninterrupted one.

Run A trains 3 short episodes in one go. Run B is cut right after the checkpoint of episode 2 (test hook,
exit 75, as a Colab cut), its artifacts are rewound to that boundary as the uc3m entrypoint does, and it is
continued with --resume-exact. Their final networks, optimizers, RNG, counters, providers and replay buffers
must be bit-identical (CPU, one environment).
"""
import csv
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
sys.path.insert(0, str(SCRIPTS))

import episode_resume as er  # noqa: E402
import maac_exact_resume as mer  # noqa: E402

sys.path.insert(0, str(REPO))
from tests.contract import resume_refusals as refusals  # noqa: E402

LAUNCHER = SCRIPTS/'train_citylearn_v3_maac.py'
# The dataset of the configured campaign (iquitos_v6_trial27 in factura_v24, SPEC-016 D-V6-62).
SCHEMA = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root'] \
    /'splits/train_2023/schema.json'
EPISODES = 3
ARGS = ['--schema-path', str(SCHEMA), '--scenario', 'E1', '--seed', '901', '--episodes', str(EPISODES),
        '--episode-time-steps', '40', '--batch-size', '16', '--steps-per-update', '10', '--num-updates', '2',
        '--discrete-action-mode', 'grid', '--action-grid-levels', '5', '--reward-scale', '100.0',
        '--norm-rews', 'true', '--hidden-size', '32', '--attend-heads', '2', '--torch-threads', '1',
        '--live-heartbeat-seconds', '3600', '--checkpoint-interval-seconds', '0', '--artifact-profile', 'minimal',
        '--trace-detail', 'compact']


def _maac_buffer_class():
    """external/MAAC ReplayBuffer, loaded without leaving its top-level ``utils`` in sys.modules."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('maac_buffer_for_test', REPO/'external/MAAC/utils/buffer.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.ReplayBuffer


# The launcher runs with its CSV cache in the test's folder, as the uc3m entrypoint does: the repository's
# the shared CSV cache (a retired root, R-06) is never written.
BOOTSTRAP = ('import runpy, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '
             'import citylearn_v3_training_common as common; common._CSV_CACHE_DIR = Path(sys.argv[2]); '
             'sys.argv = sys.argv[3:]; runpy.run_path(sys.argv[0], run_name="__main__")')


def _run(output_dir, *extra, stop_after=None):
    env = {k: v for k, v in os.environ.items() if k != er.STOP_AFTER_ENV}
    env['CUDA_VISIBLE_DEVICES'] = ''
    if stop_after is not None:
        env[er.STOP_AFTER_ENV] = str(stop_after)
    return subprocess.run([sys.executable, '-c', BOOTSTRAP, str(LAUNCHER.parent), str(Path(output_dir).parent/'csv_cache'),
                           str(LAUNCHER), *ARGS, '--output-dir', str(output_dir), *extra],
                          cwd=str(REPO), env=env, capture_output=True, text=True, timeout=600)


def _assert_same(a, b, where='state'):
    if isinstance(a, torch.Tensor):
        assert isinstance(b, torch.Tensor) and a.dtype == b.dtype and torch.equal(a, b), where
    elif isinstance(a, np.ndarray):
        assert isinstance(b, np.ndarray) and a.dtype == b.dtype and np.array_equal(a, b), where
    elif isinstance(a, dict):
        assert set(a) == set(b), (where, sorted(a), sorted(b))
        for key in a:
            _assert_same(a[key], b[key], f'{where}.{key}')
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), where
        for i, (x, y) in enumerate(zip(a, b)):
            _assert_same(x, y, f'{where}[{i}]')
    elif isinstance(a, float) and np.isnan(a):
        assert isinstance(b, float) and np.isnan(b), where
    else:
        assert a == b, (where, a, b)


def _rebuilt_buffer(checkpoint):
    config = checkpoint['counters']['config']
    buffer = _maac_buffer_class()(config['buffer_max_steps'], config['nagents'], config['obs_dims'],
                                  config['action_sizes'])
    mer.rebuild_replay_buffer(buffer, checkpoint['replay_chunks'],
                              total_transitions=checkpoint['counters']['replay_total'])
    return buffer


def _series(output_dir):
    with open(output_dir/'data'/'timeseries.csv', newline='', encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    keys = [k for k in rows[0] if k.startswith('reward') or k in {'episode', 'episode_step', 'time_step'}]
    return [{k: row[k] for k in keys} for row in rows]


@pytest.fixture(scope='module')
def runs(tmp_path_factory):
    assert SCHEMA.is_file(), SCHEMA
    root = tmp_path_factory.mktemp('maac_exact')
    a, b = root/'A'/'E1_s901', root/'B'/'E1_s901'   # the launcher's own run folder name
    full = _run(a, '--no-resume')
    assert full.returncode == 0, full.stdout[-3000:] + full.stderr[-3000:]
    cut = _run(b, '--no-resume', stop_after=2)
    assert cut.returncode == er.INTERRUPTED_EXIT_CODE, cut.stdout[-3000:] + cut.stderr[-3000:]
    assert er.checkpoint_episode(b) == 2
    refusals.append_stale_diagnostics(b)              # WP-ALG audit: the rewind must cut it back
    rewind = er.rewind_artifacts_to_checkpoint(b)
    resumed = _run(b, er.RESUME_FLAG)
    assert resumed.returncode == 0, resumed.stdout[-3000:] + resumed.stderr[-3000:]
    return {'A': a, 'B': b, 'rewind': rewind, 'resumed_stdout': resumed.stdout, 'root': root}


def test_resumed_attempt_ends_in_the_state_of_the_uninterrupted_one(runs):
    full = er.load_episode_checkpoint(runs['A'], algorithm='MAAC')
    resumed = er.load_episode_checkpoint(runs['B'], algorithm='MAAC')
    assert full['episode'] == resumed['episode'] == EPISODES
    assert 'EXACT RESUME ep 2/3 -> 1 remaining' in runs['resumed_stdout']
    # Networks (including BatchNorm statistics), optimizers by owner, RNG, counters and providers.
    for key in ('modules', 'optimizer_states', 'counters', 'providers'):
        _assert_same(full[key], resumed[key], key)
    # The launcher seeds numpy and torch (and the env seeds its own generators); python's ``random`` is not
    # seeded, so two independent processes start it from OS entropy. Its state is still saved and restored
    # (episode_resume.capture_rng_states); nothing on the training path draws from it, or run A itself would
    # not be reproducible.
    _assert_same({k: v for k, v in full['rng_states'].items() if k != 'python'},
                 {k: v for k, v in resumed['rng_states'].items() if k != 'python'}, 'rng_states')
    assert full['counters']['t'] == full['counters']['replay_total'] == EPISODES*40
    assert full['counters']['niter'] > 0
    assert set(full['providers']) >= {'maac_citylearn_episode_tracker', 'maac_adapter_report'}
    # Replay: the same chunks, and the rebuilt buffers are identical slot by slot with the same indices.
    assert [c['episode'] for c in full['replay_chunks']] == [c['episode'] for c in resumed['replay_chunks']] == [1, 2, 3]
    for x, y in zip(full['replay_chunks'], resumed['replay_chunks']):
        _assert_same(x['arrays'], y['arrays'], f"chunk{x['episode']}")
    buf_a, buf_b = _rebuilt_buffer(full), _rebuilt_buffer(resumed)
    assert (buf_a.filled_i, buf_a.curr_i) == (buf_b.filled_i, buf_b.curr_i) == (
        full['counters']['filled_i'], full['counters']['curr_i'])
    for attr in ('obs_buffs', 'ac_buffs', 'rew_buffs', 'next_obs_buffs', 'done_buffs'):
        _assert_same(getattr(buf_a, attr), getattr(buf_b, attr), attr)
    # The final model file holds the same networks.
    model_a = torch.load(runs['A']/'checkpoints'/'model.pt', map_location='cpu', weights_only=False)
    model_b = torch.load(runs['B']/'checkpoints'/'model.pt', map_location='cpu', weights_only=False)
    _assert_same(model_a['agent_params'], model_b['agent_params'], 'model.pt agents')
    _assert_same(model_a['critic_params'], model_b['critic_params'], 'model.pt critic')


def test_the_resumed_series_continue_as_one_run(runs):
    series_a, series_b = _series(runs['A']), _series(runs['B'])
    assert len(series_a) == len(series_b) == EPISODES*40
    assert series_a == series_b
    # The resumed env continued the EpisodeTracker index (it seeds the EV drift generator, RandomState(seed +
    # episode), and selects the episode split) instead of restarting it at 0 as a fresh env would.
    tracker = er.load_episode_checkpoint(runs['B'], algorithm='MAAC')['providers']['maac_citylearn_episode_tracker']
    assert tracker == {'episode': EPISODES - 1}
    import json
    state = json.loads((runs['B']/'data'/'job_resume_state.json').read_text(encoding='utf-8'))
    assert state['mode'] == 'exact' and state['completed_episodes'] == 2 and state['target_episodes'] == EPISODES
    results = json.loads((runs['B']/'results.json').read_text(encoding='utf-8'))
    hyper = results['hyperparameters']
    assert hyper['exact_resume']['episode'] == 2 and hyper['exact_resume']['t'] == 2*40
    assert hyper['job_resume']['mode'] == 'exact' and hyper['target_episodes'] == EPISODES
    assert 'exact_resume_checkpoint_error' not in hyper


def test_resume_exact_without_a_checkpoint_fails_closed(tmp_path):
    failed = _run(tmp_path/'empty', er.RESUME_FLAG)
    assert failed.returncode != 0
    assert 'EpisodeResumeError' in failed.stderr and 'manifest.json' in failed.stderr
    assert not list((tmp_path/'empty').rglob('results.json'))


def test_compact_chunks_rebuild_a_wrapped_buffer_exactly():
    """Ring buffer smaller than the run (not reachable with the launcher's cap, kept exact anyway)."""
    ReplayBuffer = _maac_buffer_class()
    rng = np.random.default_rng(3)
    live = ReplayBuffer(7, 2, [3, 2], [4, 5])
    chunks, total, episode_steps = [], 0, 5
    for episode in range(1, 6):
        start = total
        obs = np.empty((1, 2), dtype=object)
        obs[0, 0], obs[0, 1] = rng.standard_normal(3), rng.standard_normal(2)
        for step in range(episode_steps):
            nxt = np.empty((1, 2), dtype=object)
            nxt[0, 0], nxt[0, 1] = rng.standard_normal(3), rng.standard_normal(2)
            onehot = np.eye(2, dtype=np.float32)[rng.integers(0, 2, size=2)].reshape(1, 4)   # 2 equipment x 2 levels
            acts = [onehot, rng.standard_normal((1, 5)).astype(np.float32)]
            live.push(obs, acts, rng.standard_normal((1, 2)), nxt, np.full((1, 2), step == episode_steps - 1))
            total += 1
            obs = nxt
        chunk = mer.replay_chunk(live, start, total, action_levels=2)
        assert 'next_obs_0' not in chunk and 'next_obs_last_0' in chunk   # stored compact
        assert 'acs_level_0' in chunk and 'acs_0' not in chunk and 'acs_1' in chunk   # non one-hot stays full
        chunks.append({'episode': episode, 'arrays': chunk})
        chunks = chunks[-mer.replay_keep_last(live.max_steps, episode_steps):]
    rebuilt = ReplayBuffer(7, 2, [3, 2], [4, 5])
    mer.rebuild_replay_buffer(rebuilt, chunks, total_transitions=total)
    assert (rebuilt.filled_i, rebuilt.curr_i) == (live.filled_i, live.curr_i) == (7, total % 7)
    for attr in ('obs_buffs', 'ac_buffs', 'rew_buffs', 'next_obs_buffs', 'done_buffs'):
        _assert_same(getattr(live, attr), getattr(rebuilt, attr), attr)
    with pytest.raises(mer.MAACExactResumeError):
        mer.rebuild_replay_buffer(ReplayBuffer(7, 2, [3, 2], [4, 5]), chunks[-1:], total_transitions=total)


def test_the_algorithm_diagnostics_are_rewound_and_continue_as_one_run(runs):
    """WP-ALG item 9 and audit: the stale row is cut by the rewind; one identical row per training episode."""
    assert refusals.DIAGNOSTICS in runs['rewind']['truncated']
    rows_a, rows_b = refusals.diagnostics_rows(runs['A']), refusals.diagnostics_rows(runs['B'])
    assert rows_a == rows_b
    assert [r['training_episode'] for r in rows_a] == [1, 2, 3] and {r['phase'] for r in rows_a} == {'train'}
    assert all(r['entropy_weight_per_branch_by_agent'] is not None for r in rows_a)


def test_the_launcher_refuses_a_resume_with_another_gamma_or_other_code(runs):
    """WP-ALG audit A1 through the real launcher (exact_config never held gamma, reward scale, tau or the rates)."""
    root = runs['root']
    other = refusals.copy_attempt(root/'B', root/'B_gamma')/'E1_s901'
    refused = _run(other, er.RESUME_FLAG, '--gamma', '0.95')
    assert refused.returncode != 0
    assert "run arguments ['gamma']" in refused.stdout + refused.stderr
    changed = refusals.with_changed_code(root/'B', root/'B_code')/'E1_s901'
    refused = _run(changed, er.RESUME_FLAG)
    assert refused.returncode != 0
    assert "the code or the dataset changed since the checkpoint: ['backend']" in refused.stdout + refused.stderr
