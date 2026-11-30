"""SPEC-015 D-M3-14 (factura_v17): an interrupted MASAC attempt resumed with --resume-exact ends in the state of
the uninterrupted attempt.

Run A trains 3 episodes without interruption. Run B stops right after the checkpoint of episode 2 (the test
hook of CityLearn/scripts/episode_resume.py exits 75, as a Colab cut would), its artifacts are rewound to that
checkpoint as the uc3m entrypoint does, and it continues with --resume-exact. The episode-3 checkpoints of A
and B hold every network, optimizer, RNG state, counter and replay chunk; all must be equal, and the live
replay buffer (sha256 recorded by MADRL_EXACT_RESUME_REPLAY_DIGEST, checked again after the rebuild) too.
CPU, campaign MASAC fixed flags (configs/algorithms/native.yaml) on a short horizon whose windows of 8 + 16
steps are shorter than the 40-step episode, so the sequence replay and its burn-in are exercised.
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

LAUNCHER = REPO/'CityLearn/scripts/train_citylearn_v3_masac.py'
SCHEMA = REPO/'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json'
EPISODES, STEPS, SEED = 3, 40, 901


def _campaign_flags():
    row = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['MASAC']
    fixed = dict(row['fixed'])
    # Scaled to the short horizon (the campaign uses 168 + 24 on 8760 steps).
    fixed.update(sequence_length=16, sequence_burn_in=8)
    flags = []
    for name, flag in row['fixed_flags'].items():
        flags += [flag, str(fixed[name])]
    return flags


# The launcher runs with its CSV cache in the test's folder, as the uc3m entrypoint does: the repository's
# the shared CSV cache (a retired root, R-06) is never written.
BOOTSTRAP = ('import runpy, sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); '
             'import citylearn_v3_training_common as common; common._CSV_CACHE_DIR = Path(sys.argv[2]); '
             'sys.argv = sys.argv[3:]; runpy.run_path(sys.argv[0], run_name="__main__")')


def _launch(output_root, *extra, stop_after=None):
    env = dict(os.environ, MADRL_EXACT_RESUME_REPLAY_DIGEST='1', PYTHONHASHSEED='0')
    env.pop(er.STOP_AFTER_ENV, None)
    if stop_after is not None:
        env[er.STOP_AFTER_ENV] = str(stop_after)
    command = [sys.executable, '-c', BOOTSTRAP, str(LAUNCHER.parent), str(Path(output_root).parent/'csv_cache'),
               str(LAUNCHER), '--schema-path', str(SCHEMA), '--scenario', 'E1',
               '--seed', str(SEED), '--episodes', str(EPISODES), '--episode-time-steps', str(STEPS),
               '--rnn-hidden-dim', '64', '--torch-threads', '1', '--trace-detail', 'compact',
               '--output-dir', str(output_root), *_campaign_flags(), *extra]
    return subprocess.run(command, cwd=str(REPO), env=env, capture_output=True, text=True, timeout=900)


@pytest.fixture(scope='module')
def runs(tmp_path_factory):
    if not SCHEMA.is_file():
        pytest.fail(f'campaign schema missing: {SCHEMA}')
    root = tmp_path_factory.mktemp('exact_resume_masac')
    a = _launch(root/'A', '--no-resume')
    assert a.returncode == 0, a.stdout[-3000:] + a.stderr[-3000:]
    first = _launch(root/'B', '--no-resume', stop_after=2)
    assert first.returncode == er.INTERRUPTED_EXIT_CODE, first.stdout[-3000:] + first.stderr[-3000:]
    b_dir = root/'B'/f'E1_s{SEED}'
    assert er.checkpoint_episode(b_dir) == 2 and not (b_dir/'results.json').exists()
    rewound = er.rewind_artifacts_to_checkpoint(b_dir)
    second = _launch(root/'B', er.RESUME_FLAG)
    assert second.returncode == 0, second.stdout[-3000:] + second.stderr[-3000:]
    return {'A': root/'A'/f'E1_s{SEED}', 'B': b_dir, 'resumed_stdout': second.stdout, 'rewound': rewound,
            'root': root}


def _equal(a, b, path='state'):
    if isinstance(a, dict):
        assert isinstance(b, dict) and set(a) == set(b), f'{path}: keys {sorted(a)} != {sorted(b)}'
        for key in a:
            _equal(a[key], b[key], f'{path}.{key}')
    elif isinstance(a, (list, tuple)):
        assert type(a) is type(b) and len(a) == len(b), f'{path}: length differs'
        for i, (x, y) in enumerate(zip(a, b)):
            _equal(x, y, f'{path}[{i}]')
    elif torch.is_tensor(a):
        assert torch.is_tensor(b) and a.dtype == b.dtype and torch.equal(a, b), f'{path}: tensor differs'
    elif isinstance(a, np.ndarray):
        assert isinstance(b, np.ndarray) and a.dtype == b.dtype and np.array_equal(a, b), f'{path}: array differs'
    elif isinstance(a, float) and np.isnan(a):
        assert isinstance(b, float) and np.isnan(b), f'{path}: nan != {b!r}'   # a KPI undefined in both runs
    else:
        assert a == b, f'{path}: {a!r} != {b!r}'


def test_the_resumed_attempt_ends_in_the_state_of_the_uninterrupted_one(runs):
    a = er.load_episode_checkpoint(runs['A'], algorithm='MASAC')
    b = er.load_episode_checkpoint(runs['B'], algorithm='MASAC')
    assert a['episode'] == b['episode'] == EPISODES
    expected_modules = {'policy', 'eval_rnn', 'target_rnn', 'eval_rnn_2', 'target_rnn_2', 'eval_qmix_net',
                        'target_qmix_net', 'eval_qmix_net_2', 'target_qmix_net_2', 'log_alpha'}
    assert set(a['modules']) == expected_modules
    _equal(a['modules'], b['modules'], 'modules')
    assert set(a['optimizer_states']) == {'masac_policy', 'masac_critic_q1', 'masac_critic_q2', 'masac_alpha'}
    _equal(a['optimizer_states'], b['optimizer_states'], 'optimizers')
    _equal(a['rng_states'], b['rng_states'], 'rng')
    # train_steps, epsilon, alpha, adapter reward accumulators and the sha256 of the live replay buffer.
    _equal(a['counters'], b['counters'], 'counters')
    updates = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))[
        'algorithms']['MASAC']['fixed']['critic_train_steps']                 # D-M3-18: 52 per episode
    assert a['counters']['train_steps'] == EPISODES*updates and a['counters']['replay_current_size'] == EPISODES
    assert set(a['counters']['replay_digest']) == {'o', 'u', 's', 'r', 'o_next', 's_next', 'avail_u',
                                                   'avail_u_next', 'u_onehot', 'padded', 'terminated'}
    assert [c['episode'] for c in a['replay_chunks']] == [c['episode'] for c in b['replay_chunks']] == [1, 2, 3]
    for chunk_a, chunk_b in zip(a['replay_chunks'], b['replay_chunks']):
        _equal(chunk_a['arrays'], chunk_b['arrays'], f'replay[{chunk_a["episode"]}]')


def test_the_resume_is_exact_and_never_the_heuristic_one(runs):
    assert 'EXACT RESUME after episode 2/3' in runs['resumed_stdout']
    assert '[masac] RESUME ep' not in runs['resumed_stdout']
    results = json.loads((runs['B']/'results.json').read_text(encoding='utf-8'))
    hyper = results['hyperparameters']
    assert hyper['exact_resume']['episode'] == 2 and hyper['exact_resume']['rebuilt_replay']['current_size'] == 2
    assert hyper['job_resume']['active'] is False
    assert hyper['job_resume']['note'] == 'exact_resume_from_episode_checkpoint'
    assert 'training_state_resume' not in hyper


def _rows(path):
    with open(path, newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def test_the_artifacts_describe_the_whole_attempt_as_one_run(runs):
    for name in ('A', 'B'):
        results = json.loads((runs[name]/'results.json').read_text(encoding='utf-8'))
        assert results['hyperparameters']['episodes'] == EPISODES
        source = results['citylearn_v3_report']['report_source']
        assert source['completed_episode_count'] == EPISODES
    rows_a, rows_b = _rows(runs['A']/'data'/'timeseries.csv'), _rows(runs['B']/'data'/'timeseries.csv')
    assert len(rows_a) == len(rows_b) == EPISODES*STEPS
    keys = [k for k in rows_a[0] if k in ('episode', 'episode_step', 'global_step', 'reward_sum', 'reward_mean')]
    assert {'episode', 'episode_step', 'reward_sum'} <= set(keys)
    assert [[r[k] for k in keys] for r in rows_a] == [[r[k] for k in keys] for r in rows_b]


def test_an_exact_resume_without_a_checkpoint_fails_closed(runs):
    run = _launch(runs['root']/'empty', er.RESUME_FLAG)
    assert run.returncode != 0 and 'holds no episode checkpoint' in (run.stdout + run.stderr)
