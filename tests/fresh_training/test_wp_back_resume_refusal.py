"""WP-BACK, interface with WP-ALG D-M3-35 (2026-12-04): a refused exact resume is a non-resumable attempt.

The run and code fingerprints of a checkpoint (D-M3-35) make the trainer raise ``EpisodeResumeError`` when the code,
the environment or the dataset changed since it was written. Under SPEC-015 D-M3-43:

* the entrypoint records the cause in ``learning_evidence.json`` (``reasons`` ``resume_refused`` and
  ``resume_refusal``), never an anonymous ``native_exit_code``;
* ``run_stage`` writes a ``completion.json`` with that cause and stops the treatment in this launch: no second
  attempt and no new resume (no retry loop);
* the refused attempt is never resumed again; a relaunch starts a new attempt from episode 0.
"""
import json
from pathlib import Path

from uc3m.application.training import fresh_campaign as fc

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
REFUSAL = 'the code or the dataset changed since the checkpoint: [code]; an exact resume would mix two runs'


def _checkpoint(output: Path, episode: int) -> None:
    import hashlib
    resume = output/'resume'
    resume.mkdir(parents=True, exist_ok=True)
    state = resume/f'state_ep_{episode}.pt'
    state.write_bytes(b'state %d' % episode)
    (resume/'manifest.json').write_text(json.dumps({
        'schema': 'madrl_episode_resume_v1', 'episode': episode, 'replay_chunks': [],
        'state': {'path': state.name, 'sha256': hashlib.sha256(state.read_bytes()).hexdigest()}}), encoding='utf-8')


def test_a_refused_resume_is_recorded_and_never_retried(tmp_path):
    from uc3m.adapters.process_tree import ChildCancelled, reset_cancellation
    fc.prepare_campaign(CONFIG, REPO, artifact_root=tmp_path/'campaign')
    manifest = tmp_path/'campaign/campaign_manifest.json'

    def cut(treatment, attempt_root):           # a Colab session ends after episode 1 of every attempt
        _checkpoint(attempt_root/'native/E1_s901', 1)
        raise ChildCancelled('session ended')
    fc.run_stage(manifest, 'pilot', cut, REPO, authorized=True)
    reset_cancellation()
    calls = []

    def refused(treatment, attempt_root):        # the code changed: the child refuses the exact resume
        calls.append((treatment['treatment_id'], attempt_root, any(attempt_root.glob('native/**/resume/manifest.json'))))
        (attempt_root/'learning_evidence.json').write_text(json.dumps({
            'verified': False, 'exit_code': 1, 'reasons': ['native_exit_code:1', 'resume_refused'],
            'resume_refusal': REFUSAL}), encoding='utf-8')
        return None                              # the CLI learner returns nothing for a failed child
    result = fc.run_stage(manifest, 'pilot', refused, REPO, authorized=True, max_attempts=2)
    treatments = {t['treatment_id'] for t in result['treatments']}
    assert sorted(c[0] for c in calls) == sorted(treatments)          # once per treatment: no retry loop
    assert all(resumed for _, _, resumed in calls)                    # each call was the resume itself
    for treatment in result['treatments']:
        assert len(treatment['attempts']) == 1                        # no new attempt in this launch
        assert treatment['resume_refused'] == {'reason': 'resume_refused', 'detail': REFUSAL}
    for _, attempt_root, _ in calls:
        decision = json.loads((attempt_root/'completion.json').read_text(encoding='utf-8'))
        assert decision == {'training_complete': False, 'reasons': ['resume_refused'],
                            'resume_refusal': {'reason': 'resume_refused', 'detail': REFUSAL}}
    assert result['status'] == 'incomplete'

    fresh = []

    def from_zero(treatment, attempt_root):      # the relaunch: a new attempt, never the refused one
        fresh.append(attempt_root)
        assert not any(attempt_root.glob('native/**/resume/manifest.json'))
        return None
    fc.run_stage(manifest, 'pilot', from_zero, REPO, authorized=True)
    refused_roots = {root for _, root, _ in calls}
    assert fresh and not refused_roots & set(fresh)


def test_the_entrypoint_names_a_refused_resume():
    from uc3m.adapters.algorithms.native_entrypoint import resume_refusal

    class EpisodeResumeError(RuntimeError):
        """Same name as CityLearn/scripts/episode_resume.EpisodeResumeError (matched by name, any module copy)."""
    assert resume_refusal(EpisodeResumeError(REFUSAL)) == REFUSAL
    try:
        try:
            raise EpisodeResumeError(REFUSAL)
        except EpisodeResumeError as inner:
            raise RuntimeError('trainer failed') from inner
    except RuntimeError as outer:
        assert resume_refusal(outer) == REFUSAL                      # found through the chain
    assert resume_refusal(RuntimeError('out of memory')) is None


def test_the_entrypoint_uses_the_real_resume_error_class():
    import importlib
    import sys
    scripts = str(REPO/'CityLearn/scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    from uc3m.adapters.algorithms.native_entrypoint import resume_refusal
    real = importlib.import_module('episode_resume').EpisodeResumeError
    assert resume_refusal(real('changed')) == 'changed'
