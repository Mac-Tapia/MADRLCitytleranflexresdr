"""SPEC-015 D-M3-19 (factura_v18, owner 2026-11-30): a verified HPO attempt keeps its last episode checkpoint.

If the HPO curves do not settle at R, a later, larger R continues the same attempts exactly (D-M3-14) instead of
training them again. The checkpoint leaves the attempt folder (whose Drive digest stays the training snapshot), is
copied to Drive once under retained/, verified by sha256, and then freed from the Colab disk.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
import torch
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'CityLearn/scripts'))

import episode_resume as er  # noqa: E402
from uc3m.application.training import checkpoint_release as cr  # noqa: E402
from uc3m.application.training import drive_sync as ds  # noqa: E402
from uc3m.application.training import fresh_campaign as fc  # noqa: E402

CONFIG = REPO/'configs/experiments/iquitos.yaml'
ATTEMPT = 'hpo/matd3/e1/c01/seed_901/try_01'


def _checkpoint(output: Path, episodes=3):
    torch.manual_seed(0)
    net = torch.nn.Linear(3, 2)
    opt = torch.optim.Adam(net.parameters(), lr=1e-3)
    for episode in range(1, episodes + 1):
        er.save_episode_checkpoint(output, algorithm='matd3', episode=episode, modules={'net': net},
                                   optimizer_specs=[{'owner': 'critic', 'optimizer': opt}],
                                   counters={'train_steps': episode},
                                   replay_chunk={'o': np.full((2, 3), float(episode))})


def _retained(tmp_path):
    artifacts = tmp_path/'artifacts'
    attempt = artifacts/ATTEMPT
    _checkpoint(attempt/'native/E1_s901')
    # The release of checkpoint_release (the entrypoint's retain_final_checkpoints was dead code, removed after
    # the audit of 2026-12-04).
    kept = cr.release_checkpoints(attempt, artifacts/'retained'/ATTEMPT)['checkpoints']
    return artifacts, attempt, kept


def test_the_campaign_retains_only_the_hpo_checkpoints():
    config = fc.load_campaign_config(CONFIG, REPO)
    retaining = [name for name, stage in config['stages'].items() if stage.get('retain_final_checkpoint')]
    assert retaining == ['hpo']


def test_a_non_boolean_retention_is_refused(tmp_path):
    payload = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    payload['stages']['hpo']['retain_final_checkpoint'] = 'yes'
    path = tmp_path/'iquitos.yaml'
    path.write_text(yaml.safe_dump(payload), encoding='utf-8')
    with pytest.raises(ValueError, match='retain_final_checkpoint'):
        fc.load_campaign_config(path, REPO)


def test_a_verified_attempt_moves_its_last_checkpoint_out_of_the_attempt(tmp_path):
    artifacts, attempt, kept = _retained(tmp_path)
    assert kept == [{'path': 'native/E1_s901/resume', 'episode': 3}]
    assert not list(attempt.glob('native/**/resume/manifest.json'))          # the attempt is its training snapshot
    folder = artifacts/'retained'/ATTEMPT
    # Audit A3 (2026-12-04): written as 'planned' before the move, 'retained' once every checkpoint is in place.
    assert json.loads((folder/'retained.json').read_text(encoding='utf-8')) == {'status': 'retained', 'checkpoints': kept}
    # The same files, at the same path relative to the attempt: a later R continues from them exactly.
    checkpoint = er.load_episode_checkpoint(folder/'native/E1_s901', algorithm='MATD3')
    assert checkpoint['episode'] == 3 and checkpoint['counters'] == {'train_steps': 3}
    assert ds.verified_retained(folder)


def test_the_cli_retains_the_attempts_of_a_retaining_stage_only(tmp_path, monkeypatch):
    from uc3m.application.training import cli, fresh_policy
    import uc3m.adapters.process_tree as process_tree
    commands = []
    monkeypatch.setattr(process_tree, 'run_child', lambda command, **kwargs: commands.append(command))
    monkeypatch.setattr(fresh_policy, 'read_attempt', lambda root: {'attempt_id': 'a001'})
    catalog = tmp_path/'catalog.yaml'
    catalog.write_text('{}', encoding='utf-8')
    artifacts = tmp_path/'artifacts'
    learn = cli.native_learner(REPO, 'c', tmp_path, artifacts=artifacts, retaining_stages=['hpo'])
    for stage in ('hpo', 'confirm'):
        attempt = artifacts/stage/'matd3/e1/c01/seed_901/try_01'
        attempt.mkdir(parents=True)
        learn({'treatment_id': stage, 'stage': stage, 'algorithm': 'MATD3', 'scenario_catalog_path': str(catalog),
               'native_arguments': ['--seed', '901']}, attempt)
    hpo, confirm = commands
    flag = hpo.index('--retain-final-checkpoint')
    assert Path(hpo[flag + 1]) == artifacts/'retained'/'hpo/matd3/e1/c01/seed_901/try_01'
    assert hpo.index('--') > flag and '--retain-final-checkpoint' not in confirm


def test_drive_receives_a_verified_copy_once_and_the_colab_disk_is_freed(tmp_path):
    artifacts, _, _ = _retained(tmp_path)
    drive = tmp_path/'drive'
    drive.mkdir()
    manifest = ds._read_manifest(drive)
    report = {}
    ds._sync_retained(artifacts, drive, manifest, report)
    relative = f'retained/{ATTEMPT}'
    assert report['retained_copied'] == [relative] and report['retained_freed'] == [relative]
    assert ds.verified_retained(drive/relative) and not (artifacts/relative).exists()
    assert ds._read_manifest(drive)['retained'][relative] == manifest['retained'][relative]
    again = {}
    ds._sync_retained(artifacts, drive, manifest, again)
    assert again == {'retained_copied': [], 'retained_freed': [], 'retained_retry': []}


def test_a_damaged_local_checkpoint_is_never_copied_nor_freed(tmp_path):
    artifacts, _, _ = _retained(tmp_path)
    folder = artifacts/'retained'/ATTEMPT
    state = next(folder.glob('native/E1_s901/resume/state_ep_*.pt'))
    state.write_bytes(state.read_bytes() + b'x')
    drive = tmp_path/'drive'
    drive.mkdir()
    report = {}
    ds._sync_retained(artifacts, drive, ds._read_manifest(drive), report)
    assert report['retained_retry'] == [f'retained/{ATTEMPT}'] and folder.is_dir()
    assert not (drive/'retained').exists()


def test_the_attempt_digest_does_not_read_the_retained_checkpoint(tmp_path):
    artifacts, attempt, _ = _retained(tmp_path)
    before = ds.directory_digest(attempt, training_only=True)
    (artifacts/'retained'/ATTEMPT/'extra.bin').write_bytes(b'0'*1024)
    assert ds.directory_digest(attempt, training_only=True) == before
    assert ds.finished_attempts(artifacts) == []          # retained/ holds no attempt
