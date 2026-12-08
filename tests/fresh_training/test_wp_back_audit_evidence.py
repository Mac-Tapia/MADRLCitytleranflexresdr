"""WP-BACK, audit of 2026-12-04: A2 (episode phases in the evidence), A3 (retention record) and the model bundle.

* A2: the supervisor reads ``training_phase`` from the supervised environment (WP-ALG ``set_training_phase``) at the
  steps of each episode, so the last warm-up episode, closed by a reset after the phase switched to ``train``, is
  still ``warmup``; an episode on another environment is tagged ``evaluation``; a phase change inside an episode is
  ``mixed``. ``episode_kpis`` carries both tags.
* A3: ``retained.json`` is written atomically with the plan before any checkpoint moves; a relaunch after a cut
  between the move and the final write reconciles it with ``evidence.retained_checkpoints``.
* ``checkpoint_bundle`` never picks a file under ``resume/`` (a MAAC bundle is any ``*.pt``).
"""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from uc3m.application.training import checkpoint_release as cr
from uc3m.application.training import drive_sync as ds


# --- A2 --------------------------------------------------------------------------------------------------------------

class _Recorder:
    def __init__(self):
        self._steps, self.closed = 0, []

    def record_step(self, *args, **kwargs):
        self._steps += 1

    def close_episode(self, **kwargs):
        self.closed.append(kwargs)
        self._steps = 0
        return kwargs


class _Environment:
    """Stands for a CityLearnDecPOMDPEnv (a regular object: weak references allowed)."""


def _env(phase=None):
    reward = SimpleNamespace(axis_weights={'a': 1.0}, axis_weights_source={'s': 1}, _last_component_breakdown={})
    env = _Environment()
    env.reward_aggregation, env.env = 'team_mean', SimpleNamespace(reward_function=reward)
    if phase is not None:
        env.training_phase = phase
    return env


def test_the_supervisor_tags_each_episode_with_its_phase_and_evaluation():
    from uc3m.adapters.algorithms.native_entrypoint import RewardSupervisor
    supervisor = RewardSupervisor(citylearn_v3=False)
    supervisor.recorder = _Recorder()
    train = _env('warmup')
    for _ in range(2):
        supervisor._after_step(train, [0])
    train.training_phase = 'train'          # set_training_phase('train') before the reset that closes the warm-up
    supervisor.close_episode(train)
    supervisor._after_step(train, [0])
    supervisor.close_episode(train)
    other = _env()                          # a second environment (an internal evaluation)
    supervisor._after_step(other, [0])
    supervisor.close_episode(other)
    supervisor._after_step(train, [0])
    train.training_phase = 'warmup'
    supervisor._after_step(train, [0])
    supervisor.close_episode(train)
    tags = [(c['training_phase'], c['evaluation']) for c in supervisor.recorder.closed]
    assert tags == [('warmup', False), ('train', False), ('train', True), ('mixed', False)]


def test_episode_kpis_carry_the_phase_and_the_evaluation_tag():
    from uc3m.adapters.algorithms.native_entrypoint import episode_kpi_rows
    from uc3m.reward.term_telemetry import RewardTelemetryRecorder
    assert 'training_phase' in RewardTelemetryRecorder.close_episode.__code__.co_varnames
    rows = episode_kpi_rows([{'episode': 0, 'steps': 4, 'training_phase': 'warmup'},
                             {'episode': 1, 'steps': 4, 'training_phase': 'train', 'evaluation': True}])
    assert [(r['training_phase'], r['evaluation']) for r in rows] == [('warmup', False), ('train', True)]


# --- A3 --------------------------------------------------------------------------------------------------------------

def _checkpoint(output: Path, episode: int) -> None:
    resume = output/'resume'
    resume.mkdir(parents=True, exist_ok=True)
    state = resume/f'state_ep_{episode}.pt'
    state.write_bytes(b'state %d' % episode)
    (resume/'manifest.json').write_text(json.dumps({
        'schema': 'madrl_episode_resume_v1', 'episode': episode, 'replay_chunks': [],
        'state': {'path': state.name, 'sha256': hashlib.sha256(state.read_bytes()).hexdigest()}}), encoding='utf-8')


def test_a_cut_between_the_move_and_the_record_is_reconciled(tmp_path, monkeypatch):
    artifacts = tmp_path/'artifacts'
    attempt = artifacts/'hpo/matd3/e1/c01/seed_901/try_01'
    _checkpoint(attempt/'native/E1_s901', 7)
    (attempt/'learning_evidence.json').write_text(json.dumps({'verified': True, cr.DEFERRED_KEY: cr.DEFERRED}),
                                                  encoding='utf-8')
    target = artifacts/'retained/hpo/matd3/e1/c01/seed_901/try_01'
    real_move = cr.shutil.move

    def move_then_cut(source, destination):
        real_move(source, destination)
        raise KeyboardInterrupt('session ended right after the move')
    monkeypatch.setattr(cr.shutil, 'move', move_then_cut)
    with pytest.raises(KeyboardInterrupt):
        cr.release_checkpoints(attempt, target)
    monkeypatch.setattr(cr.shutil, 'move', real_move)
    record = json.loads((target/'retained.json').read_text(encoding='utf-8'))
    assert record['status'] == 'planned' and record['checkpoints'] == [{'path': 'native/E1_s901/resume',
                                                                        'episode': 7}]
    assert not ds.verified_retained(target)              # not yet complete: the Drive sync waits
    assert not cr.resume_manifests(attempt)               # everything already left the attempt
    report = cr.release_checkpoints(attempt, target)      # the relaunch
    assert report['action'] == 'retained' and [c['episode'] for c in report['checkpoints']] == [7]
    assert json.loads((target/'retained.json').read_text(encoding='utf-8'))['status'] == 'retained'
    assert ds.verified_retained(target)


def test_the_retained_record_is_written_atomically_before_the_move(tmp_path, monkeypatch):
    attempt = tmp_path/'try_01'
    _checkpoint(attempt/'native/E1_s901', 2)
    (attempt/'learning_evidence.json').write_text(json.dumps({'verified': True}), encoding='utf-8')
    order = []
    real_write, real_move = cr._write_json_atomic, cr.shutil.move
    monkeypatch.setattr(cr, '_write_json_atomic', lambda path, payload: order.append(
        ('write', Path(path).name, payload.get('status'))) or real_write(path, payload))
    monkeypatch.setattr(cr.shutil, 'move', lambda a, b: order.append(('move',)) or real_move(a, b))
    cr.release_checkpoints(attempt, tmp_path/'kept')
    # Total audit 2026-12-08: the evidence records the finished retention last (checkpoint_release._mark_retained)
    assert order == [('write', 'learning_evidence.json', None), ('write', 'retained.json', 'planned'), ('move',),
                     ('write', 'retained.json', 'retained'), ('write', 'learning_evidence.json', None)]
    evidence = json.loads((attempt/'learning_evidence.json').read_text(encoding='utf-8'))
    assert evidence[cr.RETAINED_STATUS_KEY] == cr.RETAINED_DONE


def test_a_planned_checkpoint_missing_from_the_target_is_an_error(tmp_path):
    attempt = tmp_path/'try_01'
    attempt.mkdir()
    (attempt/'learning_evidence.json').write_text(json.dumps({
        'verified': True, 'retained_checkpoints': [{'path': 'native/E1_s901/resume', 'episode': 3}]}),
        encoding='utf-8')
    with pytest.raises(FileNotFoundError):
        cr.release_checkpoints(attempt, tmp_path/'kept')


# --- the model bundle --------------------------------------------------------------------------------------------

def test_a_maac_bundle_never_picks_a_resume_state(tmp_path):
    import os
    import torch
    from uc3m.adapters.algorithms.evidence import checkpoint_bundle
    saved = {'agent_params': [{'w': torch.zeros(2)}]*2, 'init_dict': {'n': 2}, 'critic_params': {'w': torch.zeros(2)}}
    model = tmp_path/'models/run1/model.pt'
    model.parent.mkdir(parents=True)
    torch.save(saved, model)
    os.utime(model, (1_000_000, 1_000_000))
    state = tmp_path/'models/run1/resume/state_ep_00003.pt'      # newer, same keys (an exact-resume state)
    state.parent.mkdir(parents=True)
    torch.save(dict(saved, episode=3), state)
    assert checkpoint_bundle(tmp_path, 'MAAC', 2) == (model,)
    cached = tmp_path/'native_cache/x.pt'
    cached.parent.mkdir()
    torch.save(saved, cached)
    assert checkpoint_bundle(tmp_path, 'MAAC', 2) == (model,)
