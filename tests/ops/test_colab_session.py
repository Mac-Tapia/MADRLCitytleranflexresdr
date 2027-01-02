"""tools/colab/colab_session.py (docs/plans/cuaderno_colab.md, Tarea 1; plan under review)."""
import hashlib
import io
import json
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/colab'))

import colab_session as cs  # noqa: E402


def _zip(members, manifest):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as bundle:
        bundle.writestr(cs.MANIFEST_NAME, json.dumps(manifest))
        for name, data, mode in members:
            info = zipfile.ZipInfo(name)
            if mode is not None:
                info.external_attr = mode << 16
            bundle.writestr(info, data)
    buffer.seek(0)
    return zipfile.ZipFile(buffer)


@pytest.mark.parametrize('name', ['/x', '../x', 'C:/x'])
def test_overlay_refuses_absolute_parent_drive_and_symlink_members(tmp_path, name):
    with pytest.raises(ValueError):
        cs.apply_overlay(_zip([(name, b'x', None)], {}), tmp_path/'root')
    link = _zip([('uc3m/link', b'/etc/passwd', stat.S_IFLNK | 0o777)], {})
    with pytest.raises(ValueError):
        cs.apply_overlay(link, tmp_path/'root')
    assert not (tmp_path/'x').exists()


def test_overlay_removes_stale_files_in_scope(tmp_path):
    root = tmp_path/'root'
    (root/'uc3m').mkdir(parents=True)
    (root/'docs').mkdir()
    (root/'uc3m/viejo.py').write_text('old', encoding='utf-8')
    (root/'docs/keep.md').write_text('keep', encoding='utf-8')
    manifest = {'source_scope': ['uc3m'], 'files': {'uc3m/a.py': hashlib.sha256(b'new').hexdigest()}}
    result = cs.apply_overlay(_zip([('uc3m/a.py', b'new', None)], manifest), root)
    assert result['removed'] == ['uc3m/viejo.py'] and result['written'] == 1
    assert (root/'docs/keep.md').is_file() and (root/'uc3m/a.py').read_bytes() == b'new'


def test_verify_checkout_reports_each_mismatch(tmp_path):
    root = tmp_path/'repo'
    root.mkdir()
    git = lambda *a: subprocess.run(['git', *a], cwd=root, check=True, capture_output=True, text=True)  # noqa: E731
    git('init', '-q')
    git('config', 'user.email', 't@example.invalid')
    git('config', 'user.name', 't')
    git('remote', 'add', 'origin', 'https://example.invalid/repo.git')
    (root/'uc3m').mkdir()
    (root/'uc3m/a.py').write_text('a', encoding='utf-8')
    git('add', '.')
    git('commit', '-qm', 'init')
    manifest = {'commit': '0'*40, 'submodules': {'CityLearn': '1'*40}, 'source_scope': ['uc3m'],
                'files': {'uc3m/a.py': hashlib.sha256(b'other').hexdigest()}}
    reasons = cs.verify_checkout(root, manifest, origin='https://example.invalid/repo.git')
    assert reasons == ['head_mismatch', 'submodule_mismatch:CityLearn', 'file_mismatch:uc3m/a.py']



def test_secret_named_sources_are_out_of_scope_like_the_bundle_builder(tmp_path):
    # preflight.fresh_source_paths never ships a file whose name looks like a secret
    # (tools/ops/audit_closed_services_and_secrets.py); the checkout check must not call it extra.
    from uc3m.application.training import preflight
    assert set(cs.SECRET_MARKERS) == set(preflight._SECRET_MARKERS)
    assert set(cs.SECRET_SUFFIXES) == set(preflight._SECRET_SUFFIXES)
    manifest = {'source_scope': ['tools/ops'], 'source_suffixes': ['.py']}
    assert not cs._in_scope('tools/ops/audit_closed_services_and_secrets.py', manifest)
    assert not cs._in_scope('tools/ops/.env.py', manifest)
    assert cs._in_scope('tools/ops/audit_layout.py', manifest)
    root = tmp_path/'root'
    (root/'tools/ops').mkdir(parents=True)
    (root/'tools/ops/audit_closed_services_and_secrets.py').write_text('kept', encoding='utf-8')
    result = cs.apply_overlay(_zip([('tools/ops/a.py', b'a', None)], {
        **manifest, 'files': {'tools/ops/a.py': hashlib.sha256(b'a').hexdigest()}}), root)
    assert result['removed'] == [] and (root/'tools/ops/audit_closed_services_and_secrets.py').is_file()

def _script(tmp_path, body):
    path = tmp_path/'script.py'
    path.write_text(body, encoding='utf-8')
    return [sys.executable, str(path)]


def test_run_cli_surfaces_json_reason(tmp_path):
    argv = _script(tmp_path, 'import json, sys\nprint(json.dumps({"status": "campaign_inputs_changed", '
                             '"reasons": ["config_changed"]}))\nsys.exit(2)\n')
    with pytest.raises(cs.CliRefused) as refused:
        cs.run_cli(argv, cwd=tmp_path, on_line=lambda line: None)
    assert refused.value.returncode == 2 and refused.value.report['reasons'] == ['config_changed']


def test_run_cli_streams_lines(tmp_path):
    seen = []
    result = cs.run_cli(_script(tmp_path, 'for i in range(3):\n    print(i, flush=True)\n'), cwd=tmp_path,
                        on_line=seen.append)
    assert seen == ['0', '1', '2'] and result.returncode == 0


def test_c6_interrupt_terminates_child_and_syncs(tmp_path):
    marker = tmp_path/'synced.txt'
    stage = _script(tmp_path, 'import time\nprint("start", flush=True)\ntime.sleep(60)\n')
    sync_script = tmp_path/'sync.py'
    sync_script.write_text(f'open({str(marker)!r}, "a").write("x")\n', encoding='utf-8')

    def interrupt(line):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        cs.run_stage_with_sync(stage, [sys.executable, str(sync_script)], cwd=tmp_path, interval_seconds=3600,
                               on_line=interrupt)
    assert marker.read_text() == 'x'                     # one final sync even when interrupted


def test_an_evaluation_runs_with_one_thread_per_process_and_training_keeps_its_environment(tmp_path, monkeypatch):
    # factura_v31, 2027-01-01: 47 evaluation processes opened one thread per CPU each (load 690 on 48 CPUs). The 22
    # MAAC ones advanced 630 simulated hours per hour; training already fixes one thread, the evaluation did not.
    names = ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS')
    for name in names:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv('KEPT_BY_THE_CHILD', 'yes')
    code = f"import json, os; print(json.dumps({{n: os.environ.get(n) for n in {names + ('KEPT_BY_THE_CHILD',)!r}}}))"

    def environment_of(*arguments):
        return cs.run_stage_with_sync([sys.executable, '-c', code, *arguments], [sys.executable, '-c', ''], cwd=tmp_path,
                                      interval_seconds=3600, on_line=lambda line: None).report
    evaluation = environment_of('-m', 'uc3m.application.pipeline', 'evaluate', '--stage', 'confirm')
    assert evaluation == {**dict.fromkeys(names, '1'), 'KEPT_BY_THE_CHILD': 'yes'}
    training = environment_of('-m', 'uc3m.application.training.cli', '--stage', 'campaign')
    assert training == {**dict.fromkeys(names), 'KEPT_BY_THE_CHILD': 'yes'}


def test_a_failed_copy_is_shown_and_returned_without_stopping_the_stage(tmp_path):
    stage = [sys.executable, '-c', "print('{\"status\": \"complete\"}')"]
    failing = [sys.executable, '-c', "import sys; print('{\"conflicts\": [\"a\"]}'); sys.exit(2)"]
    seen = []
    result = cs.run_stage_with_sync(stage, failing, cwd=tmp_path, interval_seconds=3600, on_line=seen.append)
    assert result.returncode == 0 and result.report == {'status': 'complete'}
    assert len(result.sync_problems) == 1 and 'código 2' in result.sync_problems[0] and 'conflicts' in result.sync_problems[0]
    assert any(line.startswith('[sync] ') for line in seen)


def test_a_hung_copy_is_stopped_and_reported_and_the_cell_ends(tmp_path):
    hung = [sys.executable, '-c', 'import time; time.sleep(120)']
    stage = [sys.executable, '-c', "print('{}')"]
    result = cs.run_stage_with_sync(stage, hung, cwd=tmp_path, interval_seconds=3600, on_line=lambda line: None,
                                    sync_timeout_seconds=1)
    assert result.final_sync_failed is True and 'sin terminar' in result.sync_problems[-1]


def test_an_earlier_failure_that_recovered_is_not_a_failed_final_copy(tmp_path):
    counter = tmp_path/'count'
    recovers = [sys.executable, '-c', f"import sys,pathlib; p=pathlib.Path(r'{counter}'); n=p.exists(); p.write_text('x'); "
                                      "sys.exit(0 if n else 2)"]
    stage = [sys.executable, '-c', 'import time; time.sleep(4)']
    result = cs.run_stage_with_sync(stage, recovers, cwd=tmp_path, interval_seconds=1, on_line=lambda line: None)
    assert len(result.sync_problems) == 1 and result.final_sync_failed is False


def test_a_good_copy_reports_no_problem(tmp_path):
    stage = [sys.executable, '-c', "print('{}')"]
    result = cs.run_stage_with_sync(stage, [sys.executable, '-c', ''], cwd=tmp_path, interval_seconds=3600,
                                    on_line=lambda line: None)
    assert result.sync_problems == [] and result.final_sync_failed is False


def test_the_stage_keeps_its_gpu_memory_peak(tmp_path):
    samples = iter([(100, 81920), (900, 81920), (300, 81920)])
    stage = [sys.executable, '-c', 'import time; time.sleep(1.0)']
    path = tmp_path/'stages'/'pilot_gpu_memory.json'
    cs.run_stage_with_sync(stage, [sys.executable, '-c', ''], cwd=tmp_path, interval_seconds=3600,
                           on_line=lambda line: None, gpu_peak_path=path,
                           gpu_query=lambda: next(samples, None), gpu_interval_seconds=0.05)
    row = json.loads(path.read_text(encoding='utf-8'))
    assert row['peak_used_mib'] == 900 and row['total_mib'] == 81920
    assert [item.name for item in path.parent.iterdir()] == [path.name]


def test_a_relaunch_keeps_the_gpu_memory_peak_of_earlier_sessions(tmp_path):
    path = tmp_path/'stages'/'pilot_gpu_memory.json'
    path.parent.mkdir()
    path.write_text(json.dumps({'peak_used_mib': 5000, 'total_mib': 81920}), encoding='utf-8')
    stage = [sys.executable, '-c', '']
    cs.run_stage_with_sync(stage, [sys.executable, '-c', ''], cwd=tmp_path, interval_seconds=3600,
                           on_line=lambda line: None, gpu_peak_path=path, gpu_query=lambda: (100, 81920),
                           gpu_interval_seconds=0.05)
    assert json.loads(path.read_text(encoding='utf-8'))['peak_used_mib'] == 5000


def test_gpu_memory_is_absent_without_nvidia_smi(monkeypatch):
    def missing(*args, **kwargs):
        raise FileNotFoundError('nvidia-smi')
    monkeypatch.setattr(cs.subprocess, 'run', missing)
    assert cs.gpu_memory_mib() is None


def test_drive_root_includes_campaign_id():
    assert cs.drive_root(Path('/d'), 'iquitos_v2', 'fresh_x_v1') == Path('/d/iquitos_v2/fresh_x_v1/outputs')


# A synthetic two-phase plan of the thesis's three MADRL (the campaign itself has one phase, SPEC-015 D-M3-27).
PREPARE = {'status': 'prepared_not_executed', 'budget': {}, 'training_phases': [['MATD3'], ['HAPPO', 'MAAC']],
           'measured_resources': {'ram_gib': 83.5, 'vram_gib': 74.5, 'cpu_count': 12},
           'phase_plan': {'pilot': [
               {'algorithms': ['MATD3'], 'treatments': 1, 'episode_time_steps': 8760, 'workers': 0,
                'reasons': ['insufficient_resources:MATD3:vram'], 'bounds': {'cpu': 11, 'ram': 1, 'vram': 0}},
               {'algorithms': ['HAPPO', 'MAAC'], 'treatments': 2, 'episode_time_steps': 8760, 'workers': 2,
                'reasons': [], 'bounds': {'cpu': 11, 'ram': 2, 'vram': 18}}]}}


def test_phase_plan_lines_show_resources_table_and_zero_worker_reasons():
    lines = cs.phase_plan_lines(PREPARE, 'pilot')
    text = '\n'.join(lines)
    assert 'ram_gib=83.5' in text and 'vram_gib=74.5' in text and 'cpu_count=12' in text
    assert "[['MATD3'], ['HAPPO', 'MAAC']]" in text
    assert any('MATD3' in line and 'workers=0' in line and 'insufficient_resources:MATD3:vram' in line for line in lines)
    assert any('HAPPO' in line and 'treatments=2' in line and 'workers=2' in line for line in lines)
    assert any('NO correrá' in line for line in lines)
    assert cs.phase_plan_lines({'status': 'prepared_not_executed'}, 'pilot') == [
        'El JSON de prepare no trae phase_plan para pilot']


def test_stage_result_lines_show_phases_stop_and_errored_treatments():
    final = {'stage': 'pilot', 'status': 'insufficient_resources', 'stopped_at_phase': 0,
             'phases': [{'algorithms': ['MATD3'], 'workers': 0, 'failed': 0}], 'phase_plan': PREPARE['phase_plan']['pilot']}
    stage_result = {'treatments': [{'treatment_id': 'pilot/matd3/e1/seed_901', 'error': 'KeyError: x'},
                                   {'treatment_id': 'pilot/happo/e1/seed_901', 'training_complete': True}]}
    text = '\n'.join(cs.stage_result_lines(final, stage_result))
    assert "se detuvo en la fase ['MATD3']" in text and 'workers=0' in text
    assert 'pilot/matd3/e1/seed_901' in text and 'KeyError: x' in text
    assert 'pilot/happo/e1/seed_901' not in text


def test_phases_are_labelled_by_algorithms_when_the_first_phase_is_empty():
    # sensitivity has only MATD3: the synthetic phase 1 (HAPPO) is empty and run_stage skips it, so
    # stopped_at_phase=0 indexes the non-empty phases and must not read as "phase 1".
    plan = {'measured_resources': {'ram_gib': 30.0}, 'training_phases': [['HAPPO'], ['MATD3', 'MAAC']],
            'phase_plan': {'sensitivity': [
                {'algorithms': ['MATD3'], 'treatments': 6, 'episode_time_steps': 8760, 'workers': 0,
                 'reasons': ['insufficient_resources:MATD3:ram'], 'bounds': {'ram': 0}}]}}
    table = '\n'.join(cs.phase_plan_lines(plan, 'sensitivity'))
    assert "Fase ['MATD3']" in table and 'Fase 1' not in table
    final = {'status': 'insufficient_resources', 'stopped_at_phase': 0,
             'phases': [{'algorithms': ['MATD3'], 'workers': 0, 'failed': 0}]}
    lines = '\n'.join(cs.stage_result_lines(final))
    assert "se detuvo en la fase ['MATD3']" in lines
    assert 'stopped_at_phase=0' not in lines and 'Fase 1' not in lines
    assert cs.stopped_phase_label(final) == "['MATD3']"
    assert cs.stopped_phase_label({'stopped_at_phase': None, 'phases': []}) is None


def test_phase_plan_lines_show_the_stage_pool_and_each_reservation():
    # Owner 2026-11-29: one pool per stage; cell 7.2 shows how many attempts may run and what each reserves.
    plan = dict(PREPARE, pool_plan={'pilot': {'workers': 4, 'capacity': {'vram_gib': 78.8},
                                              'reservations': {'HAPPO': {'ram_gib': 8.0, 'vram_gib': 4.0},
                                                               'MATD3': {'ram_gib': 50.0, 'vram_gib': 74.0}}}})
    text = '\n'.join(cs.phase_plan_lines(plan, 'pilot'))
    assert 'hasta 4 intentos a la vez' in text and 'la más liviana primero' in text
    assert 'MATD3: RAM 50.0 GiB, VRAM 74.0 GiB' in text and 'HAPPO: RAM 8.0 GiB, VRAM 4.0 GiB' in text
    assert 'Pool' not in '\n'.join(cs.phase_plan_lines(PREPARE, 'pilot'))


def _prepared_project(root):
    """A minimal checkout with a prepared manifest (the inputs integrity.verify_campaign_inputs recomputes)."""
    import yaml
    from uc3m.application.training import integrity
    from uc3m.domain.campaigns import canonical_hash

    def write(relative, text):
        path = root/relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path
    write('configs/experiments/c.yaml', 'campaign_id: x\n')
    write('configs/algorithms/native.yaml', 'algorithms: {}\n')
    write('configs/scenarios.yaml', yaml.safe_dump({'objective_policies_file': 'policies.yaml'}))
    write('configs/policies.yaml', 'E1: [0.6, 0.15, 0.25]\n')
    write('configs/evaluation/kpis.yaml', 'kpis: []\n')
    write('data/campaigns/x/dataset/Building_1.csv', 'a,b\n1,2\n')
    write('data/campaigns/x/dataset_acceptance.json', '{}')
    write('data/campaigns/x/splits/train_2023/Building_1.csv', 'x\n')
    write('data/campaigns/x/split_manifest.json',
          json.dumps({'splits': [{'split_id': 'train_2023', 'directory': 'train_2023'}]}))
    write('data/campaigns/x/normalizer.json', '{}')
    write('uc3m/module.py', 'VALUE = 1\n')
    config = {'_path': str(root/'configs/experiments/c.yaml'), 'algorithm_config': 'configs/algorithms/native.yaml',
              'scenario_catalog': 'configs/scenarios.yaml', 'kpi_catalog': 'configs/evaluation/kpis.yaml',
              'dataset_root': 'data/campaigns/x', 'splits': ['train_2023']}
    inputs = integrity.campaign_inputs(config, root)
    return write('outputs/campaigns/x/campaign_manifest.json',
                 json.dumps({'inputs': inputs, 'identity': {'input_manifest_sha256': canonical_hash(inputs)}}))


def test_campaign_inputs_changed_reports_the_cli_reasons_for_a_code_change(tmp_path):
    # SPEC-015 D-M3-14 (factura_v27 pilot, 2026-12-11): the restart applies the check the CLI refuses with.
    manifest = _prepared_project(tmp_path)
    missing = tmp_path/'drive/campaign_manifest.json'
    assert cs.campaign_inputs_changed(tmp_path, [missing]) is None
    assert cs.campaign_inputs_changed(tmp_path, [manifest, missing]) == []
    (tmp_path/'uc3m/module.py').write_text('VALUE = 2\n', encoding='utf-8')
    assert 'source_changed' in cs.campaign_inputs_changed(tmp_path, [missing, manifest])
    broken = tmp_path/'broken.json'
    broken.write_text('{', encoding='utf-8')
    assert cs.campaign_inputs_changed(tmp_path, [broken]) == ['manifest_unreadable:JSONDecodeError']


def test_only_a_real_change_of_code_or_inputs_retires_a_campaign():
    # SPEC-015 D-M3-14 (owner, 2026-12-12): a cut never loses progress. A manifest that Drive could not read yet,
    # or an input that is missing in this session, is not a change: 1.5b stops and moves nothing.
    assert cs.retirable(['source_changed'])
    assert cs.retirable(['config_changed', 'dataset_missing'])
    assert cs.retirable(['inputs_unrecorded'])
    assert cs.retirable(['input_manifest_mismatch'])
    assert not cs.retirable([])
    assert not cs.retirable(['manifest_unreadable:JSONDecodeError'])
    assert not cs.retirable(['manifest_unreadable:OSError', 'source_changed'])
    assert not cs.retirable(['dataset_missing'])
    assert not cs.retirable(['normalizer_changed_during_verification'])
    assert not cs.retirable(['dataset_path_refused: escapes the project'])
    # SPEC-018 D-18.29: a refused source amendment stops 1.5b; the campaign it was written for is never retired.
    assert not cs.retirable(['source_changed', 'source_amendment_of_another_source'])
    assert not cs.retirable(['source_changed', 'source_amendment_does_not_rebuild_recorded_source'])
    assert not cs.retirable(['source_changed', 'source_amendment_file_changed:uc3m/application/pipeline.py'])


def test_retire_campaign_moves_drive_attempts_to_evidence_and_drops_the_colab_copy(tmp_path):
    drive_campaign = tmp_path/'MyDrive/MADRL_campaigns/alias/cid'
    finished = drive_campaign/'outputs/pilot/happo/try_01/completion.json'
    finished.parent.mkdir(parents=True)
    finished.write_text('{}', encoding='utf-8')
    local = tmp_path/'project/outputs/campaigns/alias'
    (local/'pilot').mkdir(parents=True)
    evidence = tmp_path/'MyDrive'/cs.EVIDENCE_FOLDER
    outcome = cs.retire_campaign(drive_campaign, local, evidence, reasons=['source_changed'], stamp='S')
    target = evidence/'cid_S'
    assert outcome == {'moved_to': str(target), 'removed_local': str(local)}
    assert (target/'outputs/pilot/happo/try_01/completion.json').is_file()
    assert not drive_campaign.exists() and not local.exists()
    log = [json.loads(line) for line in (evidence/'retired.jsonl').read_text(encoding='utf-8').splitlines()]
    assert log == [{'retired_at': 'S', 'source': str(drive_campaign), 'target': str(target),
                    'reasons': ['source_changed']}]
    # A second retirement in the same second never overwrites the first.
    drive_campaign.mkdir(parents=True)
    assert cs.retire_campaign(drive_campaign, local, evidence, stamp='S')['moved_to'] == str(evidence/'cid_S_2')
    assert cs.retire_campaign(drive_campaign, local, evidence) == {'moved_to': None, 'removed_local': None}


def test_resume_decision_never_moves_a_campaign_without_the_owner_flag():
    # SPEC-018 D-18.29(8), owner 2026-12-15: nothing trained is moved without an explicit order.
    assert cs.resume_decision([])['action'] == 'resume'
    assert cs.resume_decision(None)['action'] == 'fresh'
    stop = cs.resume_decision(['source_changed'])
    assert stop['action'] == 'stop' and 'RETIRE_CHANGED_CAMPAIGN = True' in stop['message']
    assert cs.resume_decision(['source_changed'], allow_retire=True)['action'] == 'retire'
    # A refused amendment is never retired, even with the flag, and the message says waiting does not fix it.
    amendment = cs.resume_decision(['source_changed', 'source_amendment_of_another_source'], allow_retire=True)
    assert amendment['action'] == 'stop' and 'ZIP corregido' in amendment['message']
    assert 'source_amendment_of_another_source' in amendment['message']
    assert 'Espera un minuto' in cs.resume_decision(['manifest_unreadable:OSError'])['message']
    assert '1.2 a 1.4' in cs.resume_decision(['dataset_missing'])['message']
    # A campaign retired and not moved back stops the run; the flag lets a new campaign start.
    record = {'retired_at': 'S', 'source': '/content/drive/MyDrive/MADRL_campaigns/a/cid', 'target': 't',
              'reasons': ['source_changed']}
    assert cs.resume_decision(None, retired=record)['action'] == 'stop'
    assert cs.resume_decision(None, retired=record, allow_retire=True)['action'] == 'fresh'


def test_retired_record_finds_the_last_move_of_the_campaign(tmp_path):
    assert cs.retired_record(tmp_path, 'cid') is None
    log = tmp_path/'retired.jsonl'
    log.write_text('\n'.join([
        json.dumps({'source': '/content/drive/MyDrive/MADRL_campaigns/a/cid', 'target': 'first'}),
        'not json',
        json.dumps({'source': r'C:\drive\MADRL_campaigns\a\cid', 'target': 'second'}),
        json.dumps({'source': '/content/drive/MyDrive/MADRL_campaigns/a/other', 'target': 'x'})]) + '\n',
        encoding='utf-8')
    assert cs.retired_record(tmp_path, 'cid')['target'] == 'second'
    assert cs.retired_record(tmp_path, 'missing') is None


def test_restore_summary_lines_show_every_counter_and_each_rejection():
    # Cell 2.1 audit (2026-12-15): the restore printed nothing for 10-30 minutes and hid its counters.
    report = {'restored_complete': ['a', 'b'], 'restored_inprogress': ['c'], 'present': [],
              'rejected': {'inprogress/pilot/maac/try_01': ['sha256 mismatch'], 'pilot/happo/try_02': ['missing']}}
    lines = cs.restore_summary_lines(report)
    assert 'Intentos completos restaurados: 2' in lines and 'Ya presentes en Colab: 0' in lines
    assert any(line.startswith('Intentos en curso restaurados') and line.endswith(': 1') for line in lines)
    assert '  RECHAZADO inprogress/pilot/maac/try_01: sha256 mismatch' in lines
    assert cs.restore_summary_lines(None) == ['La restauración no devolvió su informe JSON: revisa la salida de arriba.']
    # Only a refused cut attempt would restart from episode zero; a refused finished one does not.
    assert cs.rejected_inprogress(report) == ['inprogress/pilot/maac/try_01']
    assert cs.rejected_inprogress(None) == [] and cs.rejected_inprogress({'rejected': {}}) == []


def test_chain_lines_flag_a_restored_file_and_alert_each_stopped_chain(tmp_path):
    # SPEC-018 D-18.29: cells 2.1b, 7.2 and 7.3 read the chains with the same helper.
    assert cs.chain_states(tmp_path) == {} and cs.chain_lines(tmp_path) == []
    stages = tmp_path / 'stages'
    stages.mkdir()
    (stages / 'chains_result.json').write_text('{not json', encoding='utf-8')
    assert cs.chain_states(tmp_path) == {}
    chains = {'HAPPO': {'state': 'running', 'stage': 'hpo_screen', 'done': ['pilot']},
              'MAAC': {'state': 'stopped', 'stage': 'hpo', 'done': ['pilot', 'hpo_screen'],
                       'reason': 'hpo exited with 1'},
              'MATD3': {'state': 'complete', 'stage': None, 'done': list(('pilot', 'hpo_screen'))}}
    (stages / 'chains_result.json').write_text(json.dumps({'chains': chains}), encoding='utf-8')
    rows = cs.chain_lines(tmp_path)
    assert rows == ['  HAPPO: en curso en hpo_screen · etapas hechas: pilot',
                    '  MAAC: detenida en hpo · etapas hechas: pilot, hpo_screen · hpo exited with 1',
                    '  MATD3: completa · etapas hechas: pilot, hpo_screen']
    mtime = (stages / 'chains_result.json').stat().st_mtime
    assert cs.chain_lines(tmp_path, started_at=mtime + 60)[0].startswith('  (estado de la ejecución anterior')
    assert cs.chain_lines(tmp_path, started_at=mtime - 60) == rows
    alerts = cs.stopped_chain_alerts(cs.chain_states(tmp_path))
    assert len(alerts) == 1 and 'la cadena MAAC se detuvo en hpo (hpo exited with 1)' in alerts[0]
    assert 'vuelve a ejecutarla' in alerts[0]


def test_chain_lines_show_the_evaluations_done_left_and_the_end_time(tmp_path):
    # Owner 2026-12-30: the panel only said "evaluando", with no count and no end time.
    import os
    import time
    from datetime import datetime, timezone
    now = time.time()
    started = now - 40 * 60
    stages = tmp_path / 'stages'
    stages.mkdir()
    chain = {'state': 'evaluating', 'stage': 'validation', 'done': ['confirm', 'sensitivity'],
             'updated_at': datetime.fromtimestamp(started, timezone.utc).isoformat()}

    def publish(**changes):
        (stages / 'chains_result.json').write_text(json.dumps({'chains': {'MAAC': dict(chain, **changes)}}),
                                                   encoding='utf-8')

    def report(attempt, when):
        path = tmp_path / attempt / cs.EVALUATION_REPORT
        path.parent.mkdir(parents=True)
        path.write_text('{}', encoding='utf-8')
        os.utime(path, (when, when))

    publish()
    assert len(cs.chain_lines(tmp_path)) == 1                      # no plan, no invented count
    for stage, count in (('confirm', 3), ('sensitivity', 2)):
        rows = [{'algorithm': 'MAAC'}] * count + [{'algorithm': 'HAPPO'}]
        (stages / f'{stage}.json').write_text(json.dumps({'treatments': rows}), encoding='utf-8')
    report('confirm/maac/e1/seed_1001/try_01', started - 86400)    # restored: counts, but not for the pace
    line = cs.chain_lines(tmp_path)[1]
    assert '1/5 (confirm 1/3, sensitivity 0/2) · faltan 4 · ninguna nueva todavía' in line
    report('confirm/maac/e1/seed_1002/try_01', started + 15 * 60)
    report('confirm/maac/e1/seed_1002/try_02', started + 15 * 60)  # same treatment: counted once
    report('sensitivity/maac/e1/weight_01/seed_1001/try_01', started + 30 * 60)
    report('confirm/happo/e1/seed_1001/try_01', now)               # another algorithm
    (tmp_path / 'confirm/maac/e1/seed_1003/try_01/evaluation/.partial_evaluation_x').mkdir(parents=True)
    line = cs.chain_lines(tmp_path)[1]
    assert '3/5 (confirm 2/3, sensitivity 1/2) · faltan 2' in line
    assert 'última hace 10 min · una cada ~15 min · fin en ~20 min' in line
    publish(state='complete', stage=None)
    assert cs.chain_lines(tmp_path)[1].endswith('· faltan 2')      # complete: the count, no forecast
    publish(state='running', stage='sensitivity')
    assert len(cs.chain_lines(tmp_path)) == 1                      # still training
