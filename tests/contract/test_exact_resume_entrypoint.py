"""SPEC-015 D-M3-14 through the project entrypoint: a cut attempt resumes with the project's own evidence intact.

The launcher tests prove the trainer state; this one proves the uc3m side: the entrypoint detects the checkpoint,
rewinds the logs, passes --resume-exact, restores the learning observer and the reward supervisor, and the
resumed attempt's learning_evidence.json is verified with the same episode count, steps and supervision as an
uninterrupted attempt. CPU, a 40-step horizon (below the resource guard), MASAC with scaled windows.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
PYTHON = sys.executable
NATIVE = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['MASAC']


def _native_args():
    fixed = NATIVE['fixed']
    args = ['--schema-path', 'data/campaigns/iquitos_v6_trial13/splits/train_2023/schema.json', '--scenario', 'E1',
            '--seed', '901', '--episodes', '3', '--episode-time-steps', '40', '--artifact-profile', 'efficient',
            '--buffer-size', str(fixed['buffer_size']), '--critic-batch-size', str(fixed['critic_batch_size']),
            '--critic-train-steps', str(fixed['critic_train_steps']),
            '--discrete-action-mode', fixed['discrete_action_mode'], '--grad-norm-clip', str(fixed['grad_norm_clip']),
            '--sequence-length', '16', '--sequence-burn-in', '8', '--rnn-hidden-dim', '64']
    return args


def _run(attempt_root: Path, stop_after=None, own=()):
    env = dict(os.environ, PYTHONPATH=str(REPO))
    env.pop('MADRL_EXACT_RESUME_STOP_AFTER_EPISODE', None)
    if stop_after is not None:
        env['MADRL_EXACT_RESUME_STOP_AFTER_EPISODE'] = str(stop_after)
    attempt_root.mkdir(parents=True, exist_ok=True)
    return subprocess.run([PYTHON, '-m', 'uc3m.adapters.algorithms.native_entrypoint', '--algorithm', 'MASAC',
                           '--campaign-id', 'fresh_iquitos_20261129_resume_v17', '--attempt-id', 'a001',
                           '--attempt-root', str(attempt_root), *own, '--', *_native_args()],
                          cwd=REPO, env=env, capture_output=True, text=True, timeout=1800)


def _evidence(attempt_root: Path):
    return json.loads((attempt_root/'learning_evidence.json').read_text(encoding='utf-8'))


def test_a_cut_attempt_resumes_through_the_entrypoint_with_its_evidence_intact(tmp_path):
    whole, cut = tmp_path/'whole', tmp_path/'cut'
    assert _run(whole).returncode == 0, _evidence(whole).get('error')
    first = _run(cut, stop_after=2)
    assert first.returncode != 0 and _evidence(cut)['reasons'] == ['native_exit_code:75']
    assert list((cut/'native').glob('**/resume/manifest.json'))            # the checkpoint of episode 2
    second = _run(cut)
    resumed, reference = _evidence(cut), _evidence(whole)
    assert second.returncode == 0 and resumed['verified'] is True, resumed.get('reasons')
    assert resumed['resume']['resumed_from_episode'] == 2
    assert resumed['native_arguments'][-3] == '--resume-exact'
    # The project's own evidence is the one an uninterrupted attempt has.
    for key in ('completed_episodes', 'env_steps', 'trajectory_episode_steps', 'native_reported_training_steps',
                'successful_optimizer_updates_by_owner', 'attempted_optimizer_updates_by_owner',
                'initial_parameter_hash_by_owner', 'final_parameter_hash_by_owner'):
        assert resumed.get(key) == reference.get(key), key
    supervision = json.loads((cut/'supervision.json').read_text(encoding='utf-8'))['supervision']
    expected = json.loads((whole/'supervision.json').read_text(encoding='utf-8'))['supervision']
    assert supervision['steps'] == expected['steps'] and len(supervision['episodes_detail']) == 3
    assert [e['steps'] for e in supervision['episodes_detail']] == [e['steps'] for e in expected['episodes_detail']]
    segments = (cut/'segments.jsonl').read_text(encoding='utf-8').splitlines()
    assert [json.loads(line)['resumed_from_episode'] for line in segments] == [None, 2]
    # A verified attempt frees its checkpoints.
    assert not list((cut/'native').glob('**/resume/manifest.json'))


def test_a_retaining_stage_keeps_the_last_checkpoint_outside_the_attempt(tmp_path):
    # SPEC-015 D-M3-19: the verified attempt is the training snapshot; its episode-3 checkpoint is kept under
    # retained/ with the same relative path, so a later R continues it exactly.
    attempt, kept = tmp_path/'hpo/attempt', tmp_path/'retained/hpo/attempt'
    assert _run(attempt, own=('--retain-final-checkpoint', str(kept))).returncode == 0
    evidence = _evidence(attempt)
    assert evidence['verified'] is True
    assert [c['episode'] for c in evidence['retained_checkpoints']] == [3]
    assert not list((attempt/'native').glob('**/resume/manifest.json'))
    manifests = list(kept.glob('native/**/resume/manifest.json'))
    assert len(manifests) == 1 and json.loads(manifests[0].read_text(encoding='utf-8'))['episode'] == 3
    from uc3m.application.training.drive_sync import verified_retained
    assert verified_retained(kept)
