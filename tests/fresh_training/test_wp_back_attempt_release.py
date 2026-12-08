"""WP-BACK hallazgos 1 y 8 (2026-12-04): a verified attempt is never lost between its evidence and its completion.

The native entrypoint used to free (or move to ``retained/``) the episode checkpoints right after writing a verified
``learning_evidence.json`` and before the CLI wrote ``completion.json``. A session cut in between left an attempt
with verified evidence, no completion and no checkpoint: the relaunch could neither resume it nor reuse it and
trained it again from zero. Now:

* under the CLI the entrypoint defers the release; ``run_stage`` releases right after ``completion.json``;
* an attempt cut after its verified evidence is completed from that evidence on the relaunch, never resumed nor
  replaced, and the Drive sync never copies it as a finished attempt while its release is pending;
* the back-off after a kill wakes on cancellation and no empty ``try_NN`` is created after a cancellation.
"""
import hashlib
import json
from pathlib import Path

import pytest

from uc3m.application.training import checkpoint_release as cr
from uc3m.application.training import drive_sync as ds
from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training.interruption import ChildKilled

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
# The evidence of an attempt whose entrypoint deferred the release to run_stage (--defer-checkpoint-release).
DEFERRED_EVIDENCE = {'verified': True, cr.DEFERRED_KEY: cr.DEFERRED}


def _fake_checkpoint(output: Path, episode: int) -> Path:
    """An episode checkpoint as episode_resume writes it (manifest naming a sha256-verified state file)."""
    resume = output/'resume'
    resume.mkdir(parents=True, exist_ok=True)
    state = resume/f'state_ep_{episode}.pt'
    state.write_bytes(b'state %d' % episode)
    manifest = {'schema': 'madrl_episode_resume_v1', 'episode': episode,
                'state': {'path': state.name, 'sha256': hashlib.sha256(state.read_bytes()).hexdigest()},
                'replay_chunks': []}
    (resume/'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
    return resume


def test_the_release_clears_the_checkpoints_of_a_verified_attempt(tmp_path):
    attempt = tmp_path/'try_01'
    _fake_checkpoint(attempt/'native/E1_s901', 3)
    (attempt/'learning_evidence.json').write_text(json.dumps(DEFERRED_EVIDENCE), encoding='utf-8')
    assert cr.pending_release(attempt)
    report = cr.release_checkpoints(attempt)
    assert report == {'action': 'cleared', 'checkpoints': [{'path': 'native/E1_s901/resume', 'episode': 3}]}
    assert not (attempt/'native/E1_s901/resume').exists()
    assert not cr.pending_release(attempt)
    assert cr.release_checkpoints(attempt)['action'] == 'none'          # idempotent


def test_the_release_moves_the_last_checkpoint_of_a_retaining_stage(tmp_path):
    artifacts = tmp_path/'artifacts'
    attempt = artifacts/'hpo/matd3/e1/c01/seed_901/try_01'
    _fake_checkpoint(attempt/'native/E1_s901', 7)
    (attempt/'learning_evidence.json').write_text(json.dumps(DEFERRED_EVIDENCE), encoding='utf-8')
    kept = artifacts/'retained/hpo/matd3/e1/c01/seed_901/try_01'
    report = cr.release_checkpoints(attempt, kept)
    assert report['action'] == 'retained' and [c['episode'] for c in report['checkpoints']] == [7]
    evidence = json.loads((attempt/'learning_evidence.json').read_text(encoding='utf-8'))
    assert evidence['retained_checkpoints'] == report['checkpoints']
    assert ds.verified_retained(kept) and not cr.pending_release(attempt)


def _verified_attempt_with_checkpoint(treatment, attempt_root):
    from tests.fresh_training.test_campaign_contract import _learned
    _fake_checkpoint(attempt_root/'native/E1_s901', int(treatment['episodes']))
    return _learned(treatment, attempt_root, **{cr.DEFERRED_KEY: cr.DEFERRED})


def test_run_stage_releases_the_checkpoints_only_after_the_completion(tmp_path):
    fc.prepare_campaign(CONFIG, REPO, artifact_root=tmp_path/'campaign')
    seen = []

    def learner(treatment, attempt_root):
        return _verified_attempt_with_checkpoint(treatment, attempt_root)

    def release(treatment, attempt_root):
        # The decision is already on disk when the checkpoints go.
        seen.append(json.loads((attempt_root/'completion.json').read_text(encoding='utf-8'))['training_complete'])
        return cr.release_checkpoints(attempt_root)
    learner.release = release
    result = fc.run_stage(tmp_path/'campaign/campaign_manifest.json', 'pilot', learner, REPO, authorized=True)
    assert result['status'] == 'training_complete'
    assert seen and all(seen)
    assert not list((tmp_path/'campaign').glob('pilot/**/resume/manifest.json'))


def test_an_attempt_cut_after_its_verified_evidence_is_completed_not_trained_again(tmp_path):
    from uc3m.adapters.process_tree import ChildCancelled
    fc.prepare_campaign(CONFIG, REPO, artifact_root=tmp_path/'campaign')
    manifest = tmp_path/'campaign/campaign_manifest.json'

    def cut(treatment, attempt_root):
        # The child wrote verified evidence and its last checkpoint; the session ended before completion.json.
        _verified_attempt_with_checkpoint(treatment, attempt_root)
        raise ChildCancelled('session ended')
    first = fc.run_stage(manifest, 'pilot', cut, REPO, authorized=True)
    assert first['completed_treatments'] == 0
    attempts = sorted((tmp_path/'campaign').glob('pilot/**/try_*/learning_evidence.json'))
    assert attempts and not any((a.parent/'completion.json').exists() for a in attempts)
    for evidence in attempts:
        # Neither resumed (it has verified evidence) nor copied to Drive as a finished attempt.
        attempt = evidence.parent
        assert fc.verified_evidence(attempt)
    calls = []

    def must_not_train(treatment, attempt_root):
        calls.append(attempt_root)
        raise AssertionError('a verified attempt was trained again')
    released = []
    must_not_train.release = lambda treatment, root: released.append(root) or cr.release_checkpoints(root)
    second = fc.run_stage(manifest, 'pilot', must_not_train, REPO, authorized=True)
    assert calls == []
    assert second['status'] == 'training_complete'
    for evidence in attempts:
        decision = json.loads((evidence.parent/'completion.json').read_text(encoding='utf-8'))
        assert decision['training_complete'] is True
        assert not list(evidence.parent.glob('native/**/resume/manifest.json'))
    assert sorted(released) == sorted(e.parent for e in attempts)
    for treatment in second['treatments']:
        assert len(treatment['attempts']) == 1


def test_a_resumable_attempt_never_has_verified_evidence(tmp_path):
    attempt = tmp_path/'pilot/happo/e1/seed_901/try_01'
    _fake_checkpoint(attempt/'native/E1_s901', 2)
    record = [{'attempt_id': 'a1', 'path': 'pilot/happo/e1/seed_901/try_01', 'training_complete': False,
               'reasons': ['interrupted_without_completion']}]
    assert fc.resumable_attempt(record, tmp_path) == record[0]
    (attempt/'learning_evidence.json').write_text(json.dumps(DEFERRED_EVIDENCE), encoding='utf-8')
    assert fc.resumable_attempt(record, tmp_path) is None


def test_the_drive_sync_waits_for_the_release_of_a_completed_attempt(tmp_path):
    artifacts = tmp_path/'artifacts'
    attempt = artifacts/'pilot/happo/e1/seed_901/try_01'
    _fake_checkpoint(attempt/'native/E1_s901', 3)
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    (attempt/'learning_evidence.json').write_text(json.dumps(DEFERRED_EVIDENCE), encoding='utf-8')
    (attempt/'completion.json').write_text(json.dumps({'training_complete': True}), encoding='utf-8')
    assert ds.finished_attempts(artifacts) == []            # its snapshot would change with the release
    cr.release_checkpoints(attempt)
    assert ds.finished_attempts(artifacts) == [attempt]
    # A release that failed is recorded and the attempt is then synced as it stands.
    other = artifacts/'pilot/maac/e1/seed_901/try_01'
    _fake_checkpoint(other/'native/E1_s901', 3)
    (other/'attempt.json').write_text('{}', encoding='utf-8')
    (other/'learning_evidence.json').write_text(json.dumps(dict(DEFERRED_EVIDENCE, checkpoint_release_error='x')),
                                                encoding='utf-8')
    (other/'completion.json').write_text(json.dumps({'training_complete': True}), encoding='utf-8')
    assert other in ds.finished_attempts(artifacts)


def test_the_restore_never_replaces_a_local_attempt_with_verified_evidence(tmp_path):
    drive, artifacts = tmp_path/'drive', tmp_path/'artifacts'
    relative = 'pilot/happo/e1/seed_901/try_01'
    source = drive/ds.INPROGRESS/relative
    _fake_checkpoint(source/'native/E1_s901', 3)
    (source/'attempt.json').write_text('{}', encoding='utf-8')
    local = artifacts/relative
    _fake_checkpoint(local/'native/E1_s901', 2)        # an older checkpoint ...
    (local/'attempt.json').write_text('{}', encoding='utf-8')
    (local/'learning_evidence.json').write_text(json.dumps(DEFERRED_EVIDENCE), encoding='utf-8')   # ... but final
    manifest = {'inprogress': {relative: {'native/E1_s901/resume/manifest.json': 3}}, 'attempts': {}}
    report = {'rejected': {}}
    ds._restore_inprogress(drive, artifacts, manifest, report)
    assert report['inprogress_kept_local'] == [relative] and report['restored_inprogress'] == []
    assert json.loads((local/'learning_evidence.json').read_text(encoding='utf-8'))['verified'] is True


def test_the_backoff_after_a_kill_wakes_on_cancellation(tmp_path):
    attempt = tmp_path/'try_01'
    _fake_checkpoint(attempt/'native/E1_s901', 2)
    calls = []

    def learner(row, attempt_root):
        calls.append(attempt_root)
        raise ChildKilled(-9, ['child ended by SIGKILL'])
    waited = []
    learner.wait_cancelled = lambda seconds: waited.append(seconds) or True     # cancelled during the pause
    with pytest.raises(ChildKilled):
        fc.learn_through_kills(learner, {}, attempt, backoff_seconds=60.0)
    assert calls == [attempt] and waited == [60.0]
    log = [json.loads(line) for line in (attempt/fc.INTERRUPTIONS).read_text(encoding='utf-8').splitlines()]
    assert log[-1]['action'] == 'cancelled_during_backoff'


def test_no_attempt_folder_is_created_after_a_cancellation(tmp_path):
    from uc3m.adapters.process_tree import ChildCancelled
    fc.prepare_campaign(CONFIG, REPO, artifact_root=tmp_path/'campaign')

    def learner(treatment, attempt_root):
        raise AssertionError('no learner call after a cancellation')

    def cancelled():
        raise ChildCancelled('launches are cancelled')
    learner.check_cancelled = cancelled
    result = fc.run_stage(tmp_path/'campaign/campaign_manifest.json', 'pilot', learner, REPO, authorized=True)
    assert result['completed_treatments'] == 0
    assert not list((tmp_path/'campaign').glob('pilot/**/try_*'))


def test_a_cleared_release_keeps_only_the_last_maac_episode_model_and_a_retaining_one_keeps_all(tmp_path):
    """SPEC-015 D-M3-51 (owner 2026-12-06): a finished MAAC attempt carries one per-episode model to Drive, not one per episode."""
    import json as _json
    from uc3m.application.training.checkpoint_release import release_checkpoints
    for name, retain in (('cleared', None), ('kept', tmp_path/'retained')):
        attempt = tmp_path/name/'try_01'
        checkpoints = attempt/'native/E1/checkpoints'
        checkpoints.mkdir(parents=True)
        for episode in (1, 2, 3, 10):
            (checkpoints/f'checkpoint_episode_{episode}.pt').write_bytes(b'm%d' % episode)
        (checkpoints/'model.pt').write_bytes(b'model')
        (checkpoints/'checkpoint_latest.pt').write_bytes(b'latest')
        resume = attempt/'native/E1/resume'
        resume.mkdir()
        (resume/'state_ep_00010.pt').write_bytes(b'state')
        (resume/'manifest.json').write_text(_json.dumps({'episode': 10}), encoding='utf-8')
        # the evidence names episode 2 as the model bundle: it is never removed
        (attempt/'learning_evidence.json').write_text(_json.dumps(
            {'verified': True, 'checkpoint_files': ['native/E1/checkpoints/checkpoint_episode_2.pt']}), encoding='utf-8')
        result = release_checkpoints(attempt, retain)
        left = sorted(p.name for p in checkpoints.iterdir())
        if retain is None:
            assert result['pruned_episode_models'] == ['native/E1/checkpoints/checkpoint_episode_1.pt',
                                                       'native/E1/checkpoints/checkpoint_episode_3.pt']
            assert left == ['checkpoint_episode_10.pt', 'checkpoint_episode_2.pt', 'checkpoint_latest.pt', 'model.pt']
            assert not resume.exists()
        else:
            assert 'pruned_episode_models' not in result and len(left) == 6      # the continuation rewinds to them


def test_a_cut_between_the_move_and_the_record_is_reconciled_on_relaunch(tmp_path):
    """Total audit 2026-12-08 (high, D-M3-38): every checkpoint moved but retained.json still 'planned'; the relaunch
    must see the release as pending, reconcile it and then stop treating it as pending."""
    import json as _json
    from uc3m.application.training import checkpoint_release as cr
    attempt, target = tmp_path/'attempt', tmp_path/'retained'
    planned = [{'path': 'native/E1_s901/checkpoints/resume', 'episode': 20}]
    attempt.mkdir()
    (attempt/cr.EVIDENCE).write_text(_json.dumps({'verified': True, cr.DEFERRED_KEY: cr.DEFERRED,
                                                  'retained_checkpoints': planned}), encoding='utf-8')
    moved = target/planned[0]['path']
    moved.mkdir(parents=True)
    (moved/cr.MANIFEST).write_text(_json.dumps({'episode': 20}), encoding='utf-8')
    (target/cr.RETAINED_RECORD).write_text(_json.dumps({'status': cr.RETAINED_PLANNED, 'checkpoints': planned}),
                                           encoding='utf-8')
    assert cr.resume_manifests(attempt) == [] and cr.pending_release(attempt) is True
    result = cr.release_checkpoints(attempt, target)
    assert result['action'] == 'retained'
    assert _json.loads((target/cr.RETAINED_RECORD).read_text(encoding='utf-8'))['status'] == cr.RETAINED_DONE
    assert cr.pending_release(attempt) is False
