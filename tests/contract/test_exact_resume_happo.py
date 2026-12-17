"""SPEC-015 D-M3-14: an interrupted HAPPO attempt resumed with --resume-exact ends in the same state as an uninterrupted one.

Run A trains 3 episodes without interruption. Run B is cut right after the checkpoint of episode 2 (the
test hook of episode_resume exits with code 75, as a Colab cut would), its artifacts are rewound to that
boundary exactly as the uc3m entrypoint does, and it is relaunched with --resume-exact to finish episode 3.
Every tensor of the final weights, optimizers and value normalizer, the RNG states and the carried
rollout slot must be identical (torch.equal / exact equality), and the result artifacts must describe one
3-episode run. CPU only, 160-step episodes, single process.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'CityLearn/scripts'))

import episode_resume as er  # noqa: E402

sys.path.insert(0, str(REPO))
from tests.contract import resume_refusals as refusals  # noqa: E402

SCRIPT = REPO/'CityLearn/scripts/train_citylearn_v3_happo.py'
# The dataset of the configured campaign (iquitos_v6_trial27 in factura_v24, SPEC-016 D-V6-62).
SCHEMA = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root'] \
    /'splits/train_2023/schema.json'
# 160 steps: the 40 fragments of the campaign (D-M3-74) make rollouts of 4 steps, one per minibatch
EPISODES, STEPS, CUT = 3, 160, 2
# Campaign HAPPO fixed flags read from configs/algorithms/native.yaml (algorithms.HAPPO fixed and fixed_flags),
# num_mini_batch 4 included (SPEC-015 D-M3-24).
_HAPPO = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['HAPPO']
NATIVE = [item for name, flag in _HAPPO['fixed_flags'].items() for item in (flag, str(_HAPPO['fixed'][name]))]
# Wall-clock stamps of a saved file (checkpoint_state.save_owner_training_state), not training state.
WALL_CLOCK_KEYS = ('saved_at',)


def _launch(output, *extra, stop_after=None):
    env = {k: v for k, v in os.environ.items()
           if k not in (er.STOP_AFTER_ENV, 'CITYLEARN_LIVE_PROGRESS_PATH', 'CITYLEARN_LIVE_PROGRESS_MIRROR')}
    if stop_after is not None:
        env[er.STOP_AFTER_ENV] = str(stop_after)
    # The launcher runs under a bootstrap that points its CSV cache at the test's own directory, as the uc3m
    # entrypoint does (REDIRECTED_DEPENDENCY_CACHES): the repository's shared CSV cache is never written.
    bootstrap = ('import runpy, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '
                 'import citylearn_v3_training_common as common; common._CSV_CACHE_DIR = Path(sys.argv[2]); '
                 'sys.argv = sys.argv[3:]; runpy.run_path(sys.argv[0], run_name="__main__")')
    command = [sys.executable, '-c', bootstrap, str(SCRIPT.parent), str(Path(output).parent/'csv_cache'),
               str(SCRIPT), '--schema-path', str(SCHEMA), '--scenario', 'E1', '--seed', '901',
               '--episodes', str(EPISODES), '--episode-time-steps', str(STEPS), '--live-heartbeat-seconds', '0',
               *NATIVE, '--output-dir', str(output), *extra]
    return subprocess.run(command, cwd=REPO, env=env, capture_output=True, text=True, timeout=900)


def _job(output):
    manifests = sorted(Path(output).glob('**/resume/manifest.json'))
    assert len(manifests) == 1, manifests
    return manifests[0].parent.parent


def _state(job, episode):
    return torch.load(er.resume_root(job)/f'state_ep_{episode:05d}.pt', map_location='cpu', weights_only=False)


def _assert_identical(a, b, where=''):
    if torch.is_tensor(a):
        assert torch.is_tensor(b) and a.dtype == b.dtype and a.shape == b.shape, where
        assert torch.equal(a, b), f'{where}: max abs diff {(a.double() - b.double()).abs().max().item()}'
    elif isinstance(a, np.ndarray):
        assert isinstance(b, np.ndarray) and a.dtype == b.dtype, where
        np.testing.assert_array_equal(a, b, err_msg=where)
    elif isinstance(a, dict):
        assert set(a) == set(b), f'{where}: keys {sorted(set(a) ^ set(b))}'
        for key in a:
            if key in WALL_CLOCK_KEYS:
                continue
            _assert_identical(a[key], b[key], f'{where}/{key}')
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), where
        for index, (x, y) in enumerate(zip(a, b)):
            _assert_identical(x, y, f'{where}[{index}]')
    elif isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b):
        pass
    else:
        assert a == b, f'{where}: {a!r} != {b!r}'


@pytest.mark.skipif(not SCHEMA.is_file(), reason='campaign split schema not present')
def test_happo_resumed_attempt_equals_the_uninterrupted_one(tmp_path):
    run_a = _launch(tmp_path/'a', '--no-resume')
    assert run_a.returncode == 0, run_a.stdout[-4000:] + run_a.stderr[-4000:]
    assert list((tmp_path/'csv_cache').glob('citylearn_csv_*.pkl')), 'the CSV cache was not redirected'
    job_a = _job(tmp_path/'a')
    assert er.checkpoint_episode(job_a) == EPISODES

    cut = _launch(tmp_path/'b', '--no-resume', stop_after=CUT)
    assert cut.returncode == er.INTERRUPTED_EXIT_CODE, cut.stdout[-4000:] + cut.stderr[-4000:]
    job_b = _job(tmp_path/'b')
    assert er.checkpoint_episode(job_b) == CUT
    assert not (job_b/'results.json').exists()
    # The episode-2 boundary of the cut run is the same as the uninterrupted run's.
    a2_missing = not (er.resume_root(job_a)/f'state_ep_{CUT:05d}.pt').exists()  # pruned: only the last is kept
    assert a2_missing
    er.rewind_artifacts_to_checkpoint(job_b)

    resumed = _launch(tmp_path/'b', '--resume-exact')
    assert resumed.returncode == 0, resumed.stdout[-4000:] + resumed.stderr[-4000:]
    assert '[happo] EXACT RESUME' in resumed.stdout
    assert er.checkpoint_episode(job_b) == EPISODES

    state_a, state_b = _state(job_a, EPISODES), _state(job_b, EPISODES)
    for key in ('modules', 'optimizer_states', 'rng_states'):
        _assert_identical(state_a[key], state_b[key], key)
    counters_a, counters_b = state_a['counters'], state_b['counters']
    for key in ('episode', 'target_episodes', 'tracker', 'rollout_carry', 'adapter'):
        _assert_identical(counters_a[key], counters_b[key], f'counters/{key}')

    # The final weight bundle the project reads (HARL save dir) is identical too.
    models_a = sorted((job_a/'checkpoints'/'models').glob('*.pt'))
    assert models_a, 'no final HARL weight bundle'
    for path in models_a:
        _assert_identical(torch.load(path, map_location='cpu', weights_only=False),
                          torch.load(job_b/'checkpoints'/'models'/path.name, map_location='cpu', weights_only=False),
                          path.name)

    results_a = json.loads((job_a/'results.json').read_text(encoding='utf-8'))
    results_b = json.loads((job_b/'results.json').read_text(encoding='utf-8'))
    assert results_a['hyperparameters']['episodes'] == results_b['hyperparameters']['episodes'] == EPISODES
    assert results_b['hyperparameters']['exact_resume']['resumed_from_episode'] == CUT
    live_a = json.loads((job_a/'live_progress.json').read_text(encoding='utf-8'))
    live_b = json.loads((job_b/'live_progress.json').read_text(encoding='utf-8'))
    for key in ('completed_episode_count', 'global_step', 'episode'):
        assert live_a[key] == live_b[key], key
    assert live_b['completed_episode_count'] == EPISODES
    # WP-ALG audit A1 through the real launcher: another --gamma, other fragments or other code are refused.
    for extra, expected in ((('--gamma', '0.95'), "run arguments ['gamma']"),
                            (('--rollout-fragments-per-episode', '20'), "run arguments ['rollout_fragments_per_episode']")):
        other = refusals.copy_attempt(tmp_path/'b', tmp_path/f'b_{extra[0][2:]}')
        refused = _launch(other, '--resume-exact', *extra)
        assert refused.returncode != 0 and expected in refused.stdout + refused.stderr, refused.stderr[-2000:]
    changed = refusals.with_changed_code(tmp_path/'b', tmp_path/'b_code')
    refused = _launch(changed, '--resume-exact')
    assert refused.returncode != 0
    assert "the code or the dataset changed since the checkpoint: ['backend']" in refused.stdout + refused.stderr
    # The appended series describe one run: same episodes and steps, same rewards.
    import csv
    rows_a = list(csv.DictReader(open(job_a/'data'/'timeseries.csv', encoding='utf-8')))
    rows_b = list(csv.DictReader(open(job_b/'data'/'timeseries.csv', encoding='utf-8')))
    assert len(rows_a) == len(rows_b) == EPISODES*STEPS
    assert [(r['global_step'], r['episode'], r['reward_sum']) for r in rows_a] == \
        [(r['global_step'], r['episode'], r['reward_sum']) for r in rows_b]


def test_resume_exact_without_a_checkpoint_fails_closed(tmp_path):
    if not SCHEMA.is_file():
        pytest.skip('campaign split schema not present')
    run = _launch(tmp_path/'none', '--resume-exact')
    assert run.returncode != 0
    assert 'EpisodeResumeError' in run.stderr + run.stdout
    assert not list((tmp_path/'none').glob('**/results.json'))
