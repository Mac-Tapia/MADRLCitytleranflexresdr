"""SPEC-015 D-M3-21: an attempt killed from outside is an interruption, never a result.

On 2026-12-01 the kernel's OOM killer ended three hpo_screen attempts of factura_v18 (episodes 4-5 of 7). The
stage recorded completion.json {evidence_not_persisted} for each, the Drive sync then deleted their episode
checkpoints and a relaunch would have trained them again from episode zero. Now:

* a child that ends by SIGKILL, or whose process tree the kernel log reports as OOM-killed, raises ChildKilled;
* run_stage writes no completion for it and continues it from its checkpoint, in its own folder, after a pause;
* the Drive sync releases a checkpoint only for a verified completion;
* the pool keeps a system reserve and, after the pilot, reserves the pilot's measured peak (whole tree) x 1.10.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tests.fresh_training.factories import configured_pilot
from uc3m.adapters import process_tree as pt
from uc3m.application.training import cli
from uc3m.application.training import drive_sync as ds
from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training.interruption import ChildKilled

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO/'configs/experiments/iquitos.yaml'
# SPEC-015 D-M3-26/D-M3-27 (factura_v21): the pilot trains HAPPO, MATD3 and MAAC in one phase; MATD3 is the
# killed attempt below.
PILOT = configured_pilot(CONFIG).treatments   # SPEC-018 D-18.3: every algorithm on each development seed
FIRST_SEED = configured_pilot(CONFIG).seeds[0]


def _the_matd3(treatment) -> bool:
    """The one MATD3 pilot treatment these tests kill (the first development seed)."""
    return treatment['algorithm'] == 'MATD3' and int(treatment['seed']) == FIRST_SEED
OOM_LINE = ('[ 2238.072033] Memory cgroup out of memory: Killed process {pid} (python) total-vm:44924428kB, '
            'anon-rss:23181836kB, file-rss:62208kB, shmem-rss:8064kB, UID:0 pgtables:47496kB oom_score_adj:0')


def _checkpoint(attempt_root, episode):
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import torch
    import episode_resume as er
    output = attempt_root/'native/E1_s901'
    (output/'data').mkdir(parents=True, exist_ok=True)
    (output/'data/timeseries.csv').write_text('ep\n' * episode, encoding='utf-8')
    er.save_episode_checkpoint(output, algorithm='MATD3', episode=episode, modules={'net': torch.nn.Linear(2, 2)})


def test_kernel_oom_kills_match_only_the_attempts_own_pids():
    log = '\n'.join([OOM_LINE.format(pid=111102), OOM_LINE.format(pid=999),
                     '[ 1.0] Killed process 111103 (python) by an operator, not out of memory'])
    assert pt.kernel_oom_kills([111102, 111103], dmesg=lambda: log) == [OOM_LINE.format(pid=111102).strip()]
    assert pt.kernel_oom_kills([5], dmesg=lambda: log) == []
    assert pt.kernel_oom_kills([], dmesg=lambda: log) == []

    def unreadable():
        raise OSError('dmesg: read kernel buffer failed: Operation not permitted')
    assert pt.kernel_oom_kills([111102], dmesg=unreadable) == []


def test_an_end_by_sigkill_or_by_an_oom_kill_of_the_tree_is_an_interruption(tmp_path):
    cli.killed_from_outside(0, tmp_path)
    with pytest.raises(ChildKilled) as killed:
        cli.killed_from_outside(-9, tmp_path, dmesg=lambda: '')
    assert killed.value.code == -9 and killed.value.evidence == ['child ended by SIGKILL']
    # HAPPO: its environment child is OOM-killed, the trainer then exits with an error of its own.
    (tmp_path/cli.PROCESS_TREE_PIDS).write_text(json.dumps([4100, 4101]), encoding='utf-8')
    with pytest.raises(ChildKilled) as killed:
        cli.killed_from_outside(1, tmp_path, dmesg=lambda: OOM_LINE.format(pid=4101))
    assert killed.value.code == 1 and 'Killed process 4101' in killed.value.evidence[0]
    # An error of the attempt's own, or another signal (a segfault), stays the attempt's result.
    cli.killed_from_outside(1, tmp_path, dmesg=lambda: OOM_LINE.format(pid=777))
    cli.killed_from_outside(-11, tmp_path, dmesg=lambda: '')


def test_a_killed_attempt_with_a_checkpoint_continues_in_its_own_folder_without_a_completion(tmp_path, monkeypatch):
    from tests.fresh_training.test_campaign_contract import _learned
    monkeypatch.setattr(fc, 'KILL_BACKOFF_SECONDS', 0.0)
    campaign = tmp_path/'campaign'
    fc.prepare_campaign(CONFIG, REPO, artifact_root=campaign)
    calls, seen = [], {}

    def learner(treatment, attempt_root):
        calls.append((_the_matd3(treatment), attempt_root))
        if _the_matd3(treatment) and 'killed' not in seen:
            seen['killed'] = attempt_root
            _checkpoint(attempt_root, 2)
            raise ChildKilled(-9, ['child ended by SIGKILL'])
        if _the_matd3(treatment):
            assert not (attempt_root/'completion.json').exists()      # nothing was decided for the kill
        return _learned(treatment, attempt_root)
    result = fc.run_stage(campaign/'campaign_manifest.json', 'pilot', learner, REPO, authorized=True)
    assert result['completed_treatments'] == PILOT
    matd3 = [root for killed, root in calls if killed]
    assert matd3 == [seen['killed'], seen['killed']]                  # resumed in try_01, not a new attempt
    log = [json.loads(line) for line in (seen['killed']/fc.INTERRUPTIONS).read_text(encoding='utf-8').splitlines()]
    assert log[0]['action'] == 'resume_from_checkpoint' and log[0]['checkpoint'] and log[0]['exit_code'] == -9
    decision = json.loads((seen['killed']/'completion.json').read_text(encoding='utf-8'))
    assert decision['training_complete'] is True


def test_a_killed_attempt_is_left_interrupted_and_resumable_when_it_cannot_continue_now(tmp_path, monkeypatch):
    from tests.fresh_training.test_campaign_contract import _learned
    monkeypatch.setattr(fc, 'KILL_BACKOFF_SECONDS', 0.0)
    monkeypatch.setattr(fc, 'KILL_RESUMES', 1)
    campaign, drive = tmp_path/'campaign', tmp_path/'drive'
    fc.prepare_campaign(CONFIG, REPO, artifact_root=campaign)
    manifest_path = campaign/'campaign_manifest.json'
    roots = []

    def always_killed(treatment, attempt_root):
        if _the_matd3(treatment):
            roots.append(attempt_root)
            _checkpoint(attempt_root, 3)
            raise ChildKilled(1, [OOM_LINE.format(pid=1)])
        return _learned(treatment, attempt_root)
    result = fc.run_stage(manifest_path, 'pilot', always_killed, REPO, authorized=True)
    # MATD3 stays unfinished and its phase incomplete; the other treatments of the one phase finish (D-M3-27).
    assert result['status'] == 'incomplete'
    assert result['completed_treatments'] == PILOT - 1 and len(roots) == 2 and roots[0] == roots[1]
    attempt = roots[0]
    assert not (attempt/'completion.json').exists()
    relative = attempt.relative_to(campaign).as_posix()
    synced = ds.sync_finished_attempts(campaign, drive)
    assert relative in synced['inprogress_copied'] and relative not in synced['inprogress_released']
    calls = []

    def relaunch(treatment, attempt_root):
        calls.append((treatment['algorithm'], attempt_root))
        return _learned(treatment, attempt_root)
    second = fc.run_stage(manifest_path, 'pilot', relaunch, REPO, authorized=True)
    assert second['completed_treatments'] == PILOT
    assert calls == [('MATD3', attempt)]                              # the verified ones are reused


def test_a_killed_attempt_without_a_checkpoint_is_not_recorded_as_a_result(tmp_path, monkeypatch):
    from tests.fresh_training.test_campaign_contract import _learned
    monkeypatch.setattr(fc, 'KILL_BACKOFF_SECONDS', 0.0)
    campaign = tmp_path/'campaign'
    fc.prepare_campaign(CONFIG, REPO, artifact_root=campaign)
    roots = []

    def learner(treatment, attempt_root):
        if _the_matd3(treatment) and not roots:
            roots.append(attempt_root)
            raise ChildKilled(-9, ['child ended by SIGKILL'])
        return _learned(treatment, attempt_root)
    result = fc.run_stage(campaign/'campaign_manifest.json', 'pilot', learner, REPO, authorized=True)
    assert result['completed_treatments'] == PILOT - 1
    assert not (roots[0]/'completion.json').exists()
    entry = json.loads((roots[0]/fc.INTERRUPTIONS).read_text(encoding='utf-8'))
    assert entry['action'] == 'left_interrupted' and entry['checkpoint'] is False


def test_the_drive_sync_releases_a_checkpoint_only_for_a_verified_completion(tmp_path):
    artifacts, drive = tmp_path/'campaign', tmp_path/'drive'
    (artifacts).mkdir()
    (artifacts/'campaign_manifest.json').write_text(json.dumps({'campaign_id': 'c', 'spec_hash': 'h'}),
                                                    encoding='utf-8')
    attempts = {}
    for name in ('failed', 'verified'):
        attempt = artifacts/f'hpo_screen/matd3/e1/config_01/seed_90{len(attempts) + 1}/try_01'
        attempt.mkdir(parents=True)
        (attempt/'attempt.json').write_text('{}', encoding='utf-8')
        _checkpoint(attempt, 4)
        attempts[name] = attempt
    copied = ds.sync_finished_attempts(artifacts, drive)['inprogress_copied']
    assert len(copied) == 2
    for name, complete in (('failed', False), ('verified', True)):
        (attempts[name]/'completion.json').write_text(
            json.dumps({'training_complete': complete, 'reasons': [] if complete else ['evidence_not_persisted']}),
            encoding='utf-8')
    report = ds.sync_finished_attempts(artifacts, drive)
    failed = attempts['failed'].relative_to(artifacts).as_posix()
    verified = attempts['verified'].relative_to(artifacts).as_posix()
    assert report['inprogress_released'] == [verified]
    assert (drive/ds.INPROGRESS/failed/'native/E1_s901/resume/manifest.json').is_file()
    assert not (drive/ds.INPROGRESS/verified).exists()


def test_the_pool_keeps_the_system_reserve(tmp_path):
    config = {'resource_authorization': {'system_ram_reserve_gib': 12}}
    measured = cli.with_system_reserve({'ram_gib': 173.3, 'vram_gib': 94.4, 'cpu_count': 48}, config)
    assert measured['ram_gib'] == pytest.approx(161.3)
    assert measured['ram_available_gib'] == 173.3 and measured['system_ram_reserve_gib'] == 12
    assert cli.with_system_reserve({'ram_gib': None}, config) == {'ram_gib': None}
    campaign = __import__('yaml').safe_load(CONFIG.read_text(encoding='utf-8'))
    assert float(campaign['resource_authorization']['system_ram_reserve_gib']) > 0


def _pilot_attempt(artifacts, algorithm, peak, episodes=3, complete=True):
    attempt = artifacts/f'pilot/{algorithm.lower()}/e1/seed_901/try_01'
    attempt.mkdir(parents=True)
    (attempt/'completion.json').write_text(json.dumps({'training_complete': complete}), encoding='utf-8')
    (attempt/'learning_evidence.json').write_text(
        json.dumps({'ram_peak_gib': peak, 'completed_episodes': episodes}), encoding='utf-8')


def test_after_the_pilot_each_algorithm_reserves_its_measured_peak_grown_to_the_stage(tmp_path):
    algorithms = fc.load_algorithm_config(REPO/'configs/algorithms/native.yaml')['algorithms']
    _pilot_attempt(tmp_path, 'HAPPO', 33.0)                # the whole tree, environment child included
    _pilot_attempt(tmp_path, 'MAAC', 9.0)                  # its replay grows with the episodes
    _pilot_attempt(tmp_path, 'MATD3', 50.0, complete=False)
    floors = cli.pilot_ram_floors(tmp_path, algorithms, {'HAPPO': 7, 'MATD3': 7, 'MAAC': 20})
    assert floors['HAPPO']['ram_gib'] == 37                # ceil(1.10 x 33.0); its rollout does not grow
    growth = float(algorithms['MAAC']['ram_growth_gib_per_episode'])
    assert growth > 0
    assert floors['MAAC']['ram_gib'] == __import__('math').ceil(1.10*(9.0 + growth*17))
    assert 'MATD3' not in floors                           # an unverified pilot never sets a reservation


def test_the_tree_peak_counts_the_children_of_the_attempt(tmp_path):
    from uc3m.adapters.algorithms import native_entrypoint as ne
    proc = tmp_path/'proc'

    def process(pid, parent, rss_kib):
        (proc/str(pid)).mkdir(parents=True)
        (proc/str(pid)/'stat').write_text(f'{pid} (python x) S {parent} 1 1', encoding='utf-8')
        (proc/str(pid)/'status').write_text(f'Name:\tpython\nVmRSS:\t{rss_kib} kB\n', encoding='utf-8')
    process(100, 1, 8*1024**2)          # the trainer: 8 GiB
    process(101, 100, 20*1024**2)       # HAPPO's environment child: 20 GiB
    process(102, 101, 1*1024**2)        # a grandchild
    process(200, 1, 50*1024**2)         # another attempt: not counted
    total, pids = ne.process_tree_rss(100, proc)
    assert total == pytest.approx(29.0) and pids == {100, 101, 102}
    path = tmp_path/'pids.json'
    sampler = ne.TreeMemoryPeak(proc_root=proc, pids_path=path)
    sampler.sample()
    assert sampler.peak_gib == ne.process_tree_rss(__import__('os').getpid(), proc)[0]
    assert ne.process_tree_rss(1, tmp_path/'absent') == (None, set())


def test_a_stopped_stage_cell_kills_the_cli_and_waits_for_its_attempts(tmp_path):
    sys.path.insert(0, str(REPO/'tools/colab'))
    import colab_session as cs
    child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    alive = [[11, 12], [12], []]
    left = cs.stop_stage_child(child, timeout_seconds=30, poll_seconds=0, alive=lambda: alive.pop(0),
                               sleep=lambda seconds: None)
    assert child.returncode is not None and child.returncode != 0 and left == []


def test_the_terminal_stop_kills_the_cli_first_and_forces_only_what_outlives_it(tmp_path):
    sys.path.insert(0, str(REPO/'tools/colab'))
    import stop_stage
    proc = tmp_path/'proc'
    for pid, command in ((300, b'python\0-m\0uc3m.application.training.cli\0--stage\0hpo_screen\0--execute'),
                         (301, b'python\0-m\0uc3m.application.training.cli\0--stage\0prepare'),
                         (302, b'python\0-m\0uc3m.adapters.algorithms.native_entrypoint')):
        (proc/str(pid)).mkdir(parents=True)
        (proc/str(pid)/'cmdline').write_bytes(command)
    assert stop_stage.stage_clis(proc) == [300]
    killed, order = [], []

    def kill(pid, signum):
        killed.append(pid)
        order.append('cli')
    alive = [[302], []]
    report = stop_stage.stop(timeout_seconds=30, proc_root=proc, kill=kill, killpg=lambda *a: order.append('pg'),
                             alive=lambda: alive.pop(0) if alive else [], sleep=lambda s: None)
    assert killed == [300] and order == ['cli'] and report['alive_children'] == []
    artifacts = tmp_path/'campaign'
    cut = artifacts/'hpo_screen/matd3/e1/config_02/seed_903/try_01'
    cut.mkdir(parents=True)
    (cut/'attempt.json').write_text('{}', encoding='utf-8')
    _checkpoint(cut, 4)
    done = artifacts/'hpo_screen/happo/e1/config_01/seed_901/try_01'
    done.mkdir(parents=True)
    (done/'attempt.json').write_text('{}', encoding='utf-8')
    (done/'completion.json').write_text('{"training_complete": true}', encoding='utf-8')
    assert stop_stage.interrupted_attempts(artifacts) == [
        {'attempt': 'hpo_screen/matd3/e1/config_02/seed_903/try_01', 'episode': 4}]
