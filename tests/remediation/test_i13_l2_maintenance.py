"""L2-001/002/004/007/008/009: maintenance tools on disposable trees only.

Every written path lives under pytest's tmp_path. The only roots outside it are
paths that are asserted not to exist and are handed to a read-only Plan phase
with an empty manifest. Word documents are replaced by an in-memory stub: no
.docx is ever opened. Scripts with a mutating phase run against a sandbox tree
or a sandbox copy of the script, never against repository content.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from tools.ops import audit_duplicate_files as adf
from tools.ops import historical_inventory as hi

REPO = Path(__file__).resolve().parents[2]
RENAME = REPO/'scripts/maintenance/rename_paths.ps1'
RETIRE = REPO/'scripts/maintenance/retire_historical_outputs.ps1'
NO_PROCESSES = lambda: ()  # noqa: E731 - explicit empty process snapshot
POWERSHELL = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File']


def _write(path, payload=b'x'):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload if isinstance(payload, bytes) else payload.encode('utf-8'))
    return path


def _junction(target, link):
    import _winapi
    link.parent.mkdir(parents=True, exist_ok=True)
    _winapi.CreateJunction(str(target), str(link))
    return link


# --- L2-001 rename_paths.ps1: -Root containment ---------------------------------

def _rename_plan(tmp_path, root, moves=()):
    manifest = _write(tmp_path/'manifest'/f'{uuid.uuid4().hex}.json', json.dumps({
        'schema_version': 1, 'root': str(root), 'moves': list(moves), 'references': [],
        'duplicates': [], 'cleanup_directories': []}))
    return subprocess.run([*POWERSHELL, str(RENAME), '-Phase', 'Plan', '-Root', str(root),
                           '-Manifest', str(manifest)],
                          capture_output=True, text=True, cwd=REPO, timeout=300)


@pytest.mark.parametrize('kind', ['other_drive_root', 'repository_sibling', 'temp_sibling'])
def test_l2_001_root_outside_repository_and_temp_is_refused(tmp_path, kind):
    token = f'i13_l2_absent_{uuid.uuid4().hex}'
    temp = Path(tempfile.gettempdir()).resolve()
    root = {'other_drive_root': Path(REPO.anchor)/token,
            'repository_sibling': Path(f'{REPO}_{token}'),
            'temp_sibling': Path(f'{temp}_{token}')}[kind]
    assert not root.exists()
    result = _rename_plan(tmp_path, root)
    assert not root.exists()
    assert result.returncode != 0, result.stdout
    assert 'neither this repository nor' in result.stderr
    assert 'Ready:' not in result.stdout


def test_l2_001_temp_root_reached_through_a_link_is_refused(tmp_path):
    real = tmp_path/'elsewhere'
    _write(real/'project/old.md')
    link = _junction(real, tmp_path/'linked')
    digest = hashlib.sha256(b'x').hexdigest()
    result = _rename_plan(tmp_path, link/'project', [
        {'old_path': 'old.md', 'new_path': 'new.md', 'source_hash': digest}])
    assert result.returncode != 0, result.stdout
    assert 'Linked path rejected' in result.stderr


def test_l2_001_real_temp_root_still_plans(tmp_path):
    root = tmp_path/'project'
    _write(root/'old.md')
    digest = hashlib.sha256(b'x').hexdigest()
    result = _rename_plan(tmp_path, root, [
        {'old_path': 'old.md', 'new_path': 'new.md', 'source_hash': digest}])
    assert result.returncode == 0, result.stderr
    assert 'Ready: 1 moves' in result.stdout
    assert (root/'old.md').is_file() and not (root/'new.md').exists()


# --- L2-004 retire_historical_outputs.ps1: ancestors right before each removal --

def test_l2_004_ancestor_swapped_to_link_after_verification_blocks_removal(tmp_path):
    root = tmp_path/'project'
    _write(root/'outputs/_drive_madrl/data.json', b'first target')
    second = 'citylearn_v3_madrl_full_20260615_074011_v4'
    _write(root/f'outputs/{second}/ckpt/actor.pt', b'second target')
    _write(root/'outputs/README.md', b'# outputs')
    plan = hi.inventory_historical_outputs(root, process_lister=NO_PROCESSES)
    assert plan.deletion_order[:2] == ('R-01', 'R-02')
    plan_path = tmp_path/'plan.json'
    plan_path.write_text(json.dumps(plan.as_dict(), indent=2), encoding='utf-8')
    moved = tmp_path/'moved_outputs'
    log = tmp_path/'retire.log'
    with open(log, 'wb') as stream:
        process = subprocess.Popen([*POWERSHELL, str(RETIRE), '-Phase', 'Execute', '-Manifest', str(plan_path),
                                    '-ProjectRoot', str(root)], cwd=REPO, stdout=stream, stderr=stream)
        try:
            # The first removal happens after the Python verifier has already
            # accepted every target; the ancestor changes inside that window.
            deadline = time.monotonic() + 300
            while (root/'outputs/_drive_madrl').exists():
                assert process.poll() is None, log.read_text(errors='replace')
                assert time.monotonic() < deadline
                time.sleep(0.001)
            while not moved.exists():
                try:
                    os.rename(root/'outputs', moved)
                except PermissionError:
                    assert time.monotonic() < deadline
                    time.sleep(0.001)
            _junction(moved, root/'outputs')
            swapped_in_time = (moved/second/'ckpt/actor.pt').is_file()
            process.wait(timeout=300)
        finally:
            if process.poll() is None:
                process.kill()
    assert swapped_in_time, 'the script reached the second target before the swap; window not exercised'
    try:
        assert (moved/second/'ckpt/actor.pt').read_bytes() == b'second target'
        outcome = {t['target_id']: t for t in json.loads(
            (tmp_path/'retirement_result.json').read_text(encoding='utf-8'))['targets']}
        assert outcome['R-01']['status'] == 'deleted'
        assert outcome['R-02']['status'] == 'failed'
        assert any('reparse' in reason for reason in outcome['R-02']['reasons'])
    finally:
        os.rmdir(root/'outputs')  # removes the junction itself, never its target


# --- L2-007 audit_duplicate_files.py: consumers at verification time -------------

GENERATOR = 'import math\n\n\ndef build(values):\n    total = sum(values)\n    return math.sqrt(total)\n'
CANONICAL = 'tools/colab/build_notebook.py'
REDUNDANT = 'tools/colab/build_notebook_old.py'


def _consolidation_tree(tmp_path, files):
    root = tmp_path/'project'
    for rel, payload in files.items():
        _write(root/rel, payload)
    registry = _write(root/'governance/repository_layout.yaml', yaml.safe_dump({
        'schema_version': 1,
        'consolidation': {'canonical_sources': {'notebook.generator': CANONICAL}}}))
    inventory = adf.find_duplicate_candidates(root, registry)
    return root, registry, adf.build_canonicalization_plan(inventory, []).as_dict()


@pytest.mark.parametrize('rel,text', [
    ('tools/new_consumer.py', 'from tools.colab.build_notebook_old import build\n'),
    ('docs/guide.md', f'Run `{REDUNDANT}` first.\n'),
    ('scripts/run.ps1', f'& python {REDUNDANT.replace("/", chr(92))}\n'),
])
def test_l2_007_consumer_added_after_plan_blocks_delete(tmp_path, rel, text):
    root, registry, plan = _consolidation_tree(tmp_path, {CANONICAL: GENERATOR, REDUNDANT: GENERATOR})
    [before] = adf.verify_plan(plan, root, registry)
    assert before['decision'] == 'delete', before['reasons']
    _write(root/rel, text)
    [after] = adf.verify_plan(plan, root, registry)
    assert after['decision'] == 'blocked'
    assert after['absolute_path'] is None
    assert any('active consumers' in reason and rel in reason for reason in after['reasons'])


def test_l2_007_records_and_unchanged_group_members_are_not_new_consumers(tmp_path):
    third = 'tools/colab/build_notebook_bak.py'
    payload = GENERATOR + f'# clones: {REDUNDANT} {third}\n'
    root, registry, plan = _consolidation_tree(tmp_path, {CANONICAL: payload, REDUNDANT: payload, third: payload})
    assert sorted(row['path'] for row in plan['removed_paths']) == [third, REDUNDANT]
    _write(root/'docs/audits/note.md', f'Historical mention of {REDUNDANT}.\n')
    assert [d['decision'] for d in adf.verify_plan(plan, root, registry)] == ['delete', 'delete']


def test_l2_007_group_member_edited_to_consume_is_blocked(tmp_path):
    third = 'tools/colab/build_notebook_bak.py'
    root, registry, plan = _consolidation_tree(tmp_path, {CANONICAL: GENERATOR, REDUNDANT: GENERATOR,
                                                          third: GENERATOR})
    _write(root/third, GENERATOR + f'# now depends on {REDUNDANT}\n')
    decisions = {d['path']: d for d in adf.verify_plan(plan, root, registry)}
    assert decisions[third]['decision'] == 'blocked'
    assert decisions[REDUNDANT]['decision'] == 'blocked'


# --- L2-008 / L2-009 historical_inventory.py ------------------------------------

@pytest.fixture
def no_read_spies(monkeypatch):
    calls = []
    real_walk, real_hash = hi._walk_files, hi._sha256_file

    def walk(top):
        calls.append(('walk', Path(top)))
        return real_walk(top)

    def digest(path):
        calls.append(('hash', Path(path)))
        return real_hash(path)

    monkeypatch.setattr(hi, '_walk_files', walk)
    monkeypatch.setattr(hi, '_sha256_file', digest)
    return calls


def test_l2_008_reparse_ancestor_stops_walk_and_hash(tmp_path, no_read_spies):
    root = tmp_path/'project'
    root.mkdir()
    elsewhere = tmp_path/'elsewhere'
    _write(elsewhere/'_drive_madrl/secret.bin', b'external bytes')
    _write(elsewhere/'orchestration-tests.xml', b'<external/>')
    _junction(elsewhere, root/'outputs')
    plan = hi.inventory_historical_outputs(root, process_lister=NO_PROCESSES)
    by_id = {t.target_id: t for t in plan.targets}
    for target_id in ('R-01', 'R-07'):
        assert by_id[target_id].decision == 'blocked'
        assert 'reparse_point_ancestor' in by_id[target_id].reasons
        assert by_id[target_id].files == () and by_id[target_id].total_bytes == 0
    assert no_read_spies == []


def test_l2_008_regular_tree_is_still_inventoried(tmp_path, no_read_spies):
    root = tmp_path/'project'
    _write(root/'outputs/_drive_madrl/data.json', b'bytes')
    target = {t.target_id: t for t in hi.inventory_historical_outputs(root, process_lister=NO_PROCESSES).targets}['R-01']
    assert target.decision == 'delete' and target.total_bytes == 5
    assert [kind for kind, _ in no_read_spies] == ['walk', 'hash']


def test_l2_009_scan_consumers_does_not_follow_file_links(tmp_path, monkeypatch):
    root = tmp_path/'project'
    outside = _write(tmp_path/'elsewhere/secret.py', "ROOT = 'outputs/_drive_madrl'\n")
    _write(root/'tools/real_consumer.py', "ROOT = 'outputs/_drive_madrl'\n")
    link = root/'tools/linked_consumer.py'
    try:
        os.symlink(outside, link)
    except OSError:
        # Creating file symlinks needs a privilege this account may lack. The
        # regular file then stands for the link: only the link test identifies it.
        shutil.copyfile(outside, link)
        real_is_reparse = hi._is_reparse
        monkeypatch.setattr(hi, '_is_reparse', lambda path: Path(path) == link or real_is_reparse(path))
    found = hi.scan_consumers(root, (('R-01', 'outputs/_drive_madrl'),))
    assert [row['path'] for row in found] == ['tools/real_consumer.py']
