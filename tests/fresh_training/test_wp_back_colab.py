"""WP-BACK hallazgos 6, 12 y 13 (2026-12-04): the Colab side of a stage.

* 6: a stop waits a bounded time for a periodic copy and the final copy survives a first interrupt;
* 12: a corrupt GPU-peak record is reported and the watch goes on;
* 13: the stage result lines read the stage result by themselves, and publishing a new campaign ZIP moves the
  previous ZIPs of the alias to ``MADRL_campaigns/_retired/`` (never deletes them).
"""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

from tools.colab import colab_session as cs
from tools.colab import publish_bundle_to_drive as pub


def test_a_stop_ends_a_hung_periodic_copy_after_a_bounded_wait(tmp_path):
    marker = tmp_path/'calls'
    # The first copy (periodic) hangs; the final one is quick. The stage ends right away.
    sync = [sys.executable, '-c', ("import pathlib, time, sys; p = pathlib.Path(sys.argv[1]); n = len(p.read_text()) "
                                   "if p.exists() else 0; p.write_text('x'*(n+1)); time.sleep(120 if n == 0 else 0)"),
            str(marker)]
    stage = [sys.executable, '-c', 'import time; time.sleep(1.5)']
    seen = []
    started = time.monotonic()
    result = cs.run_stage_with_sync(stage, sync, cwd=tmp_path, interval_seconds=0.2, on_line=seen.append,
                                    sync_timeout_seconds=3600, stop_sync_wait_seconds=1)
    assert time.monotonic() - started < 60                     # not the hour of the copy timeout
    assert result.final_sync_failed is False
    assert any('se detuvo para la copia final' in line for line in seen)


def test_the_final_copy_survives_a_first_interrupt(tmp_path, monkeypatch):
    stage = [sys.executable, '-c', "print('{}')"]
    sync = [sys.executable, '-c', 'import time; time.sleep(1)']
    real = cs.subprocess.Popen.communicate
    interrupted = []

    def communicate(self, *args, **kwargs):
        if self.args == sync and not interrupted:
            interrupted.append(True)
            raise KeyboardInterrupt
        return real(self, *args, **kwargs)
    monkeypatch.setattr(cs.subprocess.Popen, 'communicate', communicate)
    seen = []
    result = cs.run_stage_with_sync(stage, sync, cwd=tmp_path, interval_seconds=3600, on_line=seen.append)
    assert interrupted and result.final_sync_failed is False
    assert any('sigue en curso' in line for line in seen)


def test_a_corrupt_gpu_peak_record_is_reported_and_the_watch_goes_on(tmp_path):
    path = tmp_path/'stages'/'pilot_gpu_memory.json'
    path.parent.mkdir()
    path.write_text('{"peak_used_mib": 5', encoding='utf-8')          # torn by an earlier session
    stop, warnings = threading.Event(), []
    samples = iter([(300, 81920), (700, 81920)])
    watcher = threading.Thread(target=cs._watch_gpu_peak,
                               args=(stop, path, lambda: next(samples, None), 0.02, warnings.append))
    watcher.start()
    time.sleep(0.3)
    stop.set()
    watcher.join(timeout=5)
    assert not watcher.is_alive() and warnings and 'no se pudo leer' in warnings[0]
    assert json.loads(path.read_text(encoding='utf-8'))['peak_used_mib'] == 700


def test_stage_result_lines_read_the_stage_result_named_by_the_report(tmp_path):
    (tmp_path/'stages').mkdir()
    (tmp_path/'stages/hpo_screen_result.json').write_text(json.dumps({'treatments': [
        {'treatment_id': 'hpo_screen/maac/e1/c01/seed_901', 'error': 'BrokenProcessPool: worker died'}]}),
        encoding='utf-8')
    report = {'stage': 'hpo_screen', 'status': 'incomplete', 'artifacts': str(tmp_path), 'phases': []}
    text = '\n'.join(cs.stage_result_lines(report))
    assert 'hpo_screen/maac/e1/c01/seed_901' in text and 'BrokenProcessPool' in text
    assert cs.stage_result_lines({'stage': 'pilot', 'status': 'x', 'artifacts': str(tmp_path/'none')})


def test_stage_result_lines_show_the_robust_pilot_gate():
    gate = {'passed': False, 'rule': 'r', 'algorithms': {'MATD3': {
        'passed': False, 'mean_improvement': 0.01, 'mean_tolerance': 0.4, 'episode_noise': 0.2, 't_quantile': 2.13,
        'degrees_of_freedom': 4, 'learning_units': 1, 'mean_final_evaluation_reward': -1.1,
        'units': {'E1/seed_901': {'train_rewards': [-1.0, -0.99], 'final_evaluation_reward': -1.1,
                                  'no_control_reward': -1.2}},
        'mean_no_control_reward': -1.2, 'reasons': []}}}
    text = '\n'.join(cs.stage_result_lines({'pilot_learning_gate': gate}))
    # SPEC-015 D-M3-67: the gate is shown as informative
    assert 'informativa' in text and 'no superada' in text and 'tolerancia 0.4000' in text and 'E1/seed_901' in text and 'sin control' in text
    assert 'evaluación determinista' in text
    assert 'control informativo' not in text                    # a gate without control_decides: legacy display
    # SPEC-015 D-M3-55: the trend decides and the control is shown as recorded information.
    row = dict(gate['algorithms']['MATD3'], passed=True, control_decides=False, control_passed=False)
    text = '\n'.join(cs.stage_result_lines({'pilot_learning_gate': dict(gate, algorithms={'MATD3': row})}))
    assert 'MATD3: aprende (control informativo: aún no supera a la referencia sin control)' in text


def _zip(folder: Path, name: str, payload: bytes) -> Path:
    path = folder/name
    path.write_bytes(payload)
    return path


def test_publishing_retires_the_previous_zip_of_the_alias(tmp_path):
    drive = tmp_path/'drive'
    (drive/pub.DRIVE_FOLDER).mkdir(parents=True)
    old = _zip(drive/pub.DRIVE_FOLDER, 'iquitos_factura_v21_aaaa_colab_modular_overlay.zip', b'old')
    other = _zip(drive/pub.DRIVE_FOLDER, 'other_alias_bbbb_colab_modular_overlay.zip', b'other')
    bundle = _zip(tmp_path, 'iquitos_factura_v21_cccc_colab_modular_overlay.zip', b'new')
    report = pub.publish(bundle, drive)
    assert report['copied'] is True and old.exists()                   # nothing retired before the upload
    retired = pub.retire_previous(drive/pub.DRIVE_FOLDER, 'iquitos_factura_v21', bundle.name)
    assert [row['file'] for row in retired] == [old.name]
    assert not old.exists() and (drive/pub.DRIVE_FOLDER/'_retired'/old.name).read_bytes() == b'old'
    assert other.exists()
    log = (drive/pub.DRIVE_FOLDER/'_retired/retired.jsonl').read_text(encoding='utf-8').splitlines()
    assert json.loads(log[0])['replaced_by'] == bundle.name
    assert pub.retire_previous(drive/pub.DRIVE_FOLDER, 'iquitos_factura_v21', bundle.name) == []


@pytest.mark.parametrize('uploaded', [False, True])
def test_the_previous_zips_are_retired_only_after_the_upload_is_confirmed(tmp_path, monkeypatch, capsys, uploaded):
    # Audit 2026-12-04: retiring before Drive confirmed the new ZIP could leave the folder without a usable one.
    drive = tmp_path/'drive'
    (drive/pub.DRIVE_FOLDER).mkdir(parents=True)
    old = _zip(drive/pub.DRIVE_FOLDER, 'iquitos_factura_v21_aaaa_colab_modular_overlay.zip', b'old')
    bundle = _zip(tmp_path, 'iquitos_factura_v21_cccc_colab_modular_overlay.zip', b'new')
    monkeypatch.setattr(pub, 'campaign', lambda config: {'alias': 'iquitos_factura_v21'})
    monkeypatch.setattr(pub, 'campaign_bundle', lambda root, identity: bundle)
    monkeypatch.setattr(pub, 'metadata_databases', lambda: [])
    monkeypatch.setattr(pub, 'wait_uploaded', lambda name, size, **kw: {'uploaded': uploaded})
    code = pub.main(['--drive-root', str(drive), '--wait', '0'])
    report = json.loads(capsys.readouterr().out)
    assert old.exists() is (not uploaded) and code == (0 if uploaded else 1)
    assert [row['file'] for row in report['retired']] == ([old.name] if uploaded else [])
