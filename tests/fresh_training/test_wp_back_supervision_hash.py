"""WP-BACK, second audit (2026-12-04): learning_evidence.json records ``supervision_sha256`` (SPEC-015 D-M3-45).

The step-trace panel (``step_trace._supervision_episodes``) verifies supervision.json against the sha256 of its bytes
recorded in learning_evidence.json; without it the file is only bound by the step counts (``not_verified_no_sha256``).
The entrypoint writes supervision.json and records the sha256 of exactly the bytes it wrote.
"""
import hashlib
import json

from uc3m.adapters.algorithms import native_entrypoint as ne


def test_the_supervision_file_and_its_recorded_hash_agree(tmp_path):
    runtime = {'supervision': {'episodes_detail': [{'episode': 0, 'steps': 8, 'training_phase': 'train',
                                                    'evaluation': False}]}, 'reward_aggregation': ['team_mean']}
    digest = ne.write_supervision(tmp_path, runtime)
    raw = (tmp_path/'supervision.json').read_bytes()
    assert digest == hashlib.sha256(raw).hexdigest()
    assert json.loads(raw.decode('utf-8')) == runtime


def test_the_step_trace_reads_the_recorded_hash_as_verified(tmp_path):
    from uc3m.application.evaluation import step_trace
    detail = [{'episode': 0, 'steps': 8, 'training_phase': 'train', 'evaluation': False,
               'reward_terms_mean': {'flex': 1.0}}]
    digest = ne.write_supervision(tmp_path, {'supervision': {'episodes_detail': detail}})
    (tmp_path/'learning_evidence.json').write_text(json.dumps({
        'verified': True, 'trajectory_episode_steps': [8], ne.SUPERVISION_SHA256: digest}), encoding='utf-8')
    assert ne.SUPERVISION_SHA256 == step_trace.SUPERVISION_SHA256_KEY
    episodes, _, _, integrity = step_trace._supervision_episodes(tmp_path)
    assert integrity == step_trace.SUPERVISION_VERIFIED and [e['episode'] for e in episodes] == [0]


def test_main_records_the_hash_in_the_evidence():
    """Static binding (main needs a native training run): the evidence result carries the recorded hash."""
    assert 'write_supervision' in ne.main.__code__.co_names
    assert 'SUPERVISION_SHA256' in ne.main.__code__.co_names
