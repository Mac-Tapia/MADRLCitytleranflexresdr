"""SPEC-015 D-M3-14: an interrupted MATD3 attempt resumed with --resume-exact ends in the uninterrupted state.

Run A trains 3 episodes without interruption. Run B is cut right after the checkpoint of episode 2 (the
contract's test hook, exit 75), its artifacts are rewound to that boundary as the uc3m entrypoint does, and it
continues with --resume-exact. Networks, targets, optimizers, counters, generators and every policy's ring
buffer (contents and indices; the ring wraps before the cut and the warm-up chunk is pruned after it) must be
identical. CPU, tiny horizon; the three launcher processes run one after another.
"""
import csv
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

LAUNCHER = REPO/'CityLearn/scripts/train_citylearn_v3_matd3.py'
# The dataset of the configured campaign (iquitos_v6_trial14 in factura_v21, SPEC-016 D-V6-62).
SCHEMA = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root'] \
    /'splits/train_2023/schema.json'
STEPS, EPISODES, BUFFER = 24, 3, 60
# Test scale: --train-interval 10, --batch-size 16 and --num-random-episodes 1 keep the 3 short episodes cheap; the
# campaign uses train_interval 1 (configs/algorithms/native.yaml, SPEC-015 D-M3-24). The resume contract (state
# equality at the cut) does not depend on the update interval.
ARGS = ['--schema-path', str(SCHEMA), '--scenario', 'E1', '--seed', '901', '--episode-time-steps', str(STEPS),
        '--episodes', str(EPISODES), '--buffer-size', str(BUFFER), '--batch-size', '16', '--train-interval', '10',
        '--num-random-episodes', '1', '--action-grid-levels', '5', '--hidden-size', '32',
        '--live-heartbeat-seconds', '3600']


# The launcher runs as the uc3m entrypoint runs it (runpy, in-process) with its CSV cache inside the test
# folder: the retired shared cache (the shared CSV cache) is never written by this test.
BOOT = (
    'import runpy, sys; from pathlib import Path; '
    'sys.path.insert(0, sys.argv[1]); import citylearn_v3_training_common as c; '
    'c._CSV_CACHE_DIR = Path(sys.argv[2]); script = sys.argv[3]; sys.argv = [script] + sys.argv[4:]; '
    "runpy.run_path(script, run_name='__main__')"
)


def _run(output, extra, **env):
    environment = {**os.environ, 'MADRL_MATD3_TEST_BUFFER_FLOOR': '1', 'WANDB_MODE': 'disabled',
                   'PYTHONHASHSEED': '0'}
    environment.pop(er.STOP_AFTER_ENV, None)
    environment.pop('MADRL_MATD3_DUMP_REPLAY', None)
    environment.update(env)
    command = [sys.executable, '-c', BOOT, str(REPO/'CityLearn/scripts'), str(Path(output).parent/'csv_cache'),
               str(LAUNCHER), *ARGS, '--output-dir', str(output), *extra]
    return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=900)


def _equal(a, b, path='state'):
    if isinstance(a, torch.Tensor):
        assert isinstance(b, torch.Tensor) and a.dtype == b.dtype and torch.equal(a, b), path
    elif isinstance(a, np.ndarray):
        assert isinstance(b, np.ndarray) and a.dtype == b.dtype and np.array_equal(a, b), path
    elif isinstance(a, dict):
        assert set(a) == set(b), (path, sorted(set(a) ^ set(b)))
        for key in a:
            _equal(a[key], b[key], f'{path}.{key}')
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), path
        for i, (x, y) in enumerate(zip(a, b)):
            _equal(x, y, f'{path}[{i}]')
    elif isinstance(a, float) and isinstance(b, float) and a != a and b != b:
        pass  # NaN KPI cells of both runs
    else:
        assert a == b, (path, a, b)


def _rows(path):
    with open(path, newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


@pytest.fixture(scope='module')
def runs(tmp_path_factory):
    if not SCHEMA.is_file():
        pytest.fail(f'missing campaign schema {SCHEMA}')
    root = tmp_path_factory.mktemp('exact_resume_matd3')
    a, b = root/'A', root/'B'
    done = _run(a, ['--no-resume'], MADRL_MATD3_DUMP_REPLAY=str(root/'replay_A.npz'))
    assert done.returncode == 0, done.stdout[-3000:] + done.stderr[-3000:]
    cut = _run(b, ['--no-resume'], **{er.STOP_AFTER_ENV: '2'})
    assert cut.returncode == er.INTERRUPTED_EXIT_CODE, cut.stdout[-3000:] + cut.stderr[-3000:]
    out_b = b/'E1_s901'
    assert er.checkpoint_episode(out_b) == 2
    rewind = er.rewind_artifacts_to_checkpoint(out_b)
    resumed = _run(b, [er.RESUME_FLAG], MADRL_MATD3_DUMP_REPLAY=str(root/'replay_B.npz'))
    assert resumed.returncode == 0, resumed.stdout[-3000:] + resumed.stderr[-3000:]
    assert 'exact resume: state of episode 2 restored' in resumed.stdout
    assert 'warm up...' not in resumed.stdout
    assert any((root/'csv_cache').glob('citylearn_csv_*.pkl')), 'the launcher did not use the test cache'
    return {'A': a/'E1_s901', 'B': out_b, 'root': root, 'rewind': rewind}


def _final_state(output):
    manifest = json.loads((output/'resume/manifest.json').read_text(encoding='utf-8'))
    assert manifest['episode'] == EPISODES
    return torch.load(output/'resume'/manifest['state']['path'], map_location='cpu', weights_only=False), manifest


def test_networks_targets_optimizers_counters_and_generators_are_identical(runs):
    state_a, manifest_a = _final_state(runs['A'])
    state_b, manifest_b = _final_state(runs['B'])
    assert any(name.endswith('/target_critic') for name in state_a['modules'])
    for key in ('modules', 'optimizer_states', 'counters', 'providers'):
        _equal(state_a[key], state_b[key], key)
    # The launcher seeds torch and numpy (train_citylearn_v3_matd3.py, torch.manual_seed/np.random.seed);
    # Python's `random` is never seeded, so two processes start it from OS entropy whatever the resume does.
    # B's own python state is still carried through its cut by restore_common.
    for key in ('torch', 'numpy'):
        _equal(state_a['rng_states'][key], state_b['rng_states'][key], f'rng_states.{key}')
    assert state_a['counters']['runner']['total_env_steps'] == EPISODES*STEPS
    # The ring wrapped (2 warm-up + 1 episode > 60) and the warm-up chunk is no longer needed.
    assert [c['episode'] for c in manifest_a['replay_chunks']] == [1, 2, 3]
    assert [c['sha256'] for c in manifest_a['replay_chunks']] == [c['sha256'] for c in manifest_b['replay_chunks']]


def test_every_policy_buffer_has_the_same_rows_and_indices(runs):
    with np.load(runs['root']/'replay_A.npz') as a, np.load(runs['root']/'replay_B.npz') as b:
        assert sorted(a.files) == sorted(b.files) and any(k.endswith('__current_i') for k in a.files)
        for key in a.files:
            assert a[key].dtype == b[key].dtype and np.array_equal(a[key], b[key]), key
        filled = [int(a[k]) for k in a.files if k.endswith('__filled_i')]
        assert set(filled) == {BUFFER}
        # mlp_buffer.MlpPolicyBuffer.insert keeps current_i in 1..buffer_size (idx_range[-1] + 1).
        written = 2*STEPS + EPISODES*STEPS
        assert written > BUFFER
        assert {int(a[k]) for k in a.files if k.endswith('__current_i')} == {(written - 1) % BUFFER + 1}


def test_both_attempts_report_the_same_episodes_and_series(runs):
    results = {name: json.loads((runs[name]/'results.json').read_text(encoding='utf-8')) for name in ('A', 'B')}
    for name in ('A', 'B'):
        assert results[name]['hyperparameters']['episodes'] == EPISODES
        assert results[name]['total_num_steps'] == EPISODES*STEPS
    assert results['B']['hyperparameters']['exact_resume']['episode'] == 2
    live = {name: json.loads((runs[name]/'live_progress.json').read_text(encoding='utf-8')) for name in ('A', 'B')}
    assert live['A']['completed_episode_count'] == live['B']['completed_episode_count']
    assert live['A']['global_step'] == live['B']['global_step']
    series = {name: _rows(runs[name]/'data/timeseries.csv') for name in ('A', 'B')}
    assert len(series['A']) == len(series['B'])
    for key in ('episode', 'episode_step', 'global_step', 'reward_sum'):
        assert [r.get(key) for r in series['A']] == [r.get(key) for r in series['B']], key


def _normalised(value, root):
    if isinstance(value, dict):
        return {k: _normalised(v, root) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalised(v, root) for v in value]
    if isinstance(value, str):
        return value.replace(str(root), '<OUT>').replace(root.as_posix(), '<OUT>')
    return value


def test_results_json_describes_the_whole_attempt_as_one_run(runs):
    # Rows the resume re-reads from data/*.csv keep their types (matd3_exact_resume.decode_cell): a 'False'
    # string would be truthy and the audit would count every restored row as a finished episode.
    a = _normalised(json.loads((runs['A']/'results.json').read_text(encoding='utf-8')), runs['A'])
    b = _normalised(json.loads((runs['B']/'results.json').read_text(encoding='utf-8')), runs['B'])
    assert b['hyperparameters'].pop('exact_resume')['episode'] == 2
    assert 'exact_resume' not in a['hyperparameters']
    assert a['artifact_audit']['completed_episode_count_from_timeseries'] == EPISODES
    _equal(a, b, 'results')
