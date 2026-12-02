"""Incremental, cut-safe persistence of finished attempts on a declared Drive folder.

Only local filesystem behavior is established by unit tests. A real Colab/Drive
mount and disconnect requires separate runtime acceptance. Copies in progress
are journaled; a complete copy is published only after its digest verifies.
A published Drive copy whose digest disagrees is retained for diagnosis, never
silently deleted or promoted. Staging folders are hidden siblings
('.<role>_<name>_<hex>', D-M3-22) that no walk or attempt numbering reads; a
local restore copy that a Drive error cut or that fails verification is removed
and retried, since its source stays in Drive. Conflicts make the CLI return 2.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Dict, List

from uc3m.application.dataset.provenance import contained_path
from uc3m.application.training.attempt_evidence import _is_link
from uc3m.application.training.lock import run_lock
from uc3m.application.training.persistence import write_json_atomic

MANIFEST = 'drive_sync_manifest.json'
CAMPAIGN_FILES = ('campaign_manifest.json', 'campaign.json', 'treatments.json', 'configuration_freezes.json',
                  'test_unlock.json')
# Staging copies (SPEC-015 D-M3-22): hidden names '.<role>_<target>_<hex>' beside their target. factura_v19
# (2026-12-02) named them '<target>.<role>_<hex>': a restore cut by a Drive read error left
# 'try_01.restoring_<hex>' in the seed folder, the attempt numbering refused it as an occupied try_ path, the
# treatment failed and the pool admitted nothing more (GPU idle). Every marker is skipped by every walk here.
STAGING_MARKERS = ('.partial_', '.restoring_', '.old_')
# Transient Drive (FUSE) read/write errors: a copy is retried from an empty staging folder before it is given up.
COPY_TRIES = 3
COPY_BACKOFF_SECONDS = 5.0


def is_staging_name(name: str) -> bool:
    return any(marker in name for marker in STAGING_MARKERS)


def _walk_files(root: Path, *, exclude_root=()):
    if _is_link(root):
        raise ValueError('linked artifact root')
    def fail(error):
        raise error
    for directory, dirs, names in os.walk(root, followlinks=False, onerror=fail):
        base = Path(directory)
        kept = []
        for name in sorted(dirs):
            if base == root and name in exclude_root:
                continue
            if is_staging_name(name):
                continue
            if _is_link(base/name):
                raise ValueError(f'linked artifact directory: {base/name}')
            kept.append(name)
        dirs[:] = kept
        for name in sorted(names):
            if is_staging_name(name):
                continue
            path = base/name
            if _is_link(path):
                raise ValueError(f'linked artifact file: {path}')
            yield path


def directory_digest(path: Path, *, training_only=False) -> str:
    """The existing name/NUL/bytes/NUL identity, with bounded checkpoint memory."""
    digest = hashlib.sha256()
    for file in sorted(_walk_files(Path(path), exclude_root=('evaluation',) if training_only else ())):
        digest.update(file.relative_to(path).as_posix().encode('utf-8') + b'\0')
        with file.open('rb') as stream:
            for block in iter(lambda: stream.read(1024*1024), b''):
                digest.update(block)
        digest.update(b'\0')
    return digest.hexdigest()


def _file_digest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _read(path):
    value = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    if not isinstance(value, dict):
        raise ValueError(f'expected mapping: {path}')
    return value


def finished_attempts(artifacts: Path) -> List[Path]:
    return sorted(p.parent for p in _walk_files(Path(artifacts))
                  if p.name == 'attempt.json' and (p.parent/'completion.json').is_file()
                  and INPROGRESS not in p.relative_to(Path(artifacts)).parts)


# SPEC-015 D-M3-14: attempts cut by a session end continue from their last episode checkpoint, so their
# folder (resume/ checkpoint, logs, series) is kept in Drive under this root while they run.
INPROGRESS = 'inprogress'


def _resume_manifests(attempt: Path) -> List[Path]:
    return sorted(Path(attempt).glob('native/**/resume/manifest.json'))


def checkpoint_marker(attempt: Path) -> Dict[str, int]:
    """Episode of every episode checkpoint of an attempt, by the manifest's path inside the attempt."""
    marker = {}
    for manifest in _resume_manifests(attempt):
        marker[manifest.relative_to(attempt).as_posix()] = int(_read(manifest)['episode'])
    return marker


def verified_checkpoint(attempt: Path) -> bool:
    """Every file a checkpoint manifest names exists with its recorded sha256."""
    manifests = _resume_manifests(attempt)
    try:
        for path in manifests:
            manifest, root = _read(path), path.parent
            for entry in [manifest['state']] + list(manifest.get('replay_chunks') or []):
                named = contained_path(root, entry['path'])
                if not named.is_file() or _file_digest(named) != entry['sha256']:
                    return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return bool(manifests)


# SPEC-015 D-M3-19 (factura_v18): the last episode checkpoint of a verified attempt of a retaining stage
# (configs/experiments/iquitos.yaml retain_final_checkpoint), kept outside the attempt folder so the
# attempt's Drive digest stays its training snapshot. Copied to Drive once, verified, then freed locally.
RETAINED = 'retained'


def retained_checkpoints(artifacts: Path) -> List[Path]:
    root = Path(artifacts)/RETAINED
    return sorted(p.parent for p in root.glob('**/retained.json')) if root.is_dir() else []


def verified_retained(folder: Path) -> bool:
    """Every checkpoint retained.json lists exists and every file its manifest names has its sha256."""
    try:
        listed = _read(Path(folder)/'retained.json')['checkpoints']
        for entry in listed:
            manifest_path = contained_path(Path(folder), entry['path'] + '/manifest.json')
            manifest, root = _read(manifest_path), manifest_path.parent
            if int(manifest['episode']) != int(entry['episode']):
                return False
            for item in [manifest['state']] + list(manifest.get('replay_chunks') or []):
                named = contained_path(root, item['path'])
                if not named.is_file() or _file_digest(named) != item['sha256']:
                    return False
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return bool(listed)


def _sync_retained(artifacts, drive, manifest, report):
    """Copy each retained checkpoint to Drive once, verified in a staging folder, and free the local copy."""
    recorded = manifest['retained']
    report.update(retained_copied=[], retained_freed=[], retained_retry=[])
    for folder in retained_checkpoints(artifacts):
        relative = folder.relative_to(artifacts).as_posix()
        marker = _file_digest(folder/'retained.json')
        target = contained_path(drive, relative)
        if recorded.get(relative) != marker or not verified_retained(target):
            if not verified_retained(folder):
                report['retained_retry'].append(relative)
                continue
            staging = _unique_staging(target, 'partial')
            staging.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(folder, staging, ignore=_ignore_staging)
            if not verified_retained(staging) or _file_digest(staging/'retained.json') != marker:
                shutil.rmtree(staging, ignore_errors=True)
                report['retained_retry'].append(relative)
                continue
            if target.exists():
                shutil.rmtree(target)
            staging.rename(target)
            recorded[relative] = marker
            _write_manifest(drive, manifest)
            report['retained_copied'].append(relative)
        # Drive holds a verified copy: the local one only fills the Colab disk.
        shutil.rmtree(folder)
        report['retained_freed'].append(relative)


def inprogress_attempts(artifacts: Path) -> List[Path]:
    return sorted(p.parent for p in _walk_files(Path(artifacts))
                  if p.name == 'attempt.json' and not (p.parent/'completion.json').is_file()
                  and _resume_manifests(p.parent))


def _completed_successfully(attempt: Path) -> bool:
    """The attempt holds a completion.json whose decision is training_complete (D-M3-21)."""
    path = Path(attempt)/'completion.json'
    try:
        return path.is_file() and _read(path).get('training_complete') is True
    except (OSError, ValueError):
        return False


def _ignore_staging(path, names):
    return [name for name in names if name.endswith('.tmp') or is_staging_name(name)]


def _read_manifest(drive: Path) -> Dict[str, object]:
    path = contained_path(drive, MANIFEST)
    state = _read(path) if path.is_file() else {}
    for key in ('attempts', 'files', 'pending_files', 'pending_attempts', 'attempt_scopes', 'post_files',
                'inprogress', 'retained'):
        state.setdefault(key, {})
        if not isinstance(state[key], dict):
            raise ValueError(f'invalid Drive manifest {key}')
    return state


def _write_manifest(drive: Path, manifest) -> None:
    write_json_atomic(contained_path(drive, MANIFEST), manifest)


def _is_stage_log(relative: str) -> bool:
    """Stage files rewritten on every launch: a local copy newer than Drive is expected, never a conflict."""
    folder, _, name = relative.rpartition('/')
    return folder == 'stages' and name.endswith(('_gpu_memory.json', '_result.json', 'owner_authorizations.jsonl'))


def _campaign_files(root: Path) -> List[Path]:
    files = [contained_path(root, name) for name in CAMPAIGN_FILES if (root/name).is_file()]
    if (root/'stages').is_dir():
        files += sorted(_walk_files(root/'stages'))
    return files


def _unique_staging(target: Path, role: str) -> Path:
    """A hidden sibling of ``target``: never inside the try_NN namespace of the attempt numbering (D-M3-22)."""
    return target.with_name('.' + role + '_' + target.name + '_' + uuid.uuid4().hex)


def _remove_staging(staging: Path) -> None:
    if staging.is_dir() and not _is_link(staging):
        shutil.rmtree(staging, ignore_errors=True)
    elif staging.exists() or _is_link(staging):
        staging.unlink(missing_ok=True)


def _copy_verified(copy, source: Path, target: Path, role: str, verify, *, tries: int = None,
                   sleep=None) -> Path:
    """Copy ``source`` into a fresh staging sibling of ``target`` and return it once ``verify`` accepts it.

    A transient Drive error (OSError) or a copy that fails ``verify`` is removed and retried from an empty
    staging folder up to ``tries`` times; nothing half-copied is ever left behind (D-M3-22). Raises the last
    OSError, or ValueError when every copy failed verification.
    """
    import time
    tries = COPY_TRIES if tries is None else max(1, int(tries))
    sleep = time.sleep if sleep is None else sleep
    last: Exception = ValueError(f'copy of {source} never verified')
    for attempt in range(tries):
        staging = _unique_staging(target, role)
        try:
            staging.parent.mkdir(parents=True, exist_ok=True)
            copy(source, staging)
            if verify(staging):
                return staging
            last = ValueError(f'copy of {source} failed verification')
        except OSError as exc:
            last = exc
        _remove_staging(staging)
        if attempt + 1 < tries:
            sleep(COPY_BACKOFF_SECONDS * (attempt + 1))
    raise last


def _postprocessing_files(root, manifest):
    for attempt in finished_attempts(root):
        evaluation = contained_path(attempt, 'evaluation')
        if evaluation.is_dir():
            yield from _walk_files(evaluation)
    for record in (manifest.get('analyses') or {}).values():
        entry = contained_path(root, record['path'])
        if not entry.is_file() or _file_digest(entry) != record['sha256']:
            raise ValueError('registered analysis manifest missing or changed')
        yield from _walk_files(entry.parent)


def _copy_training(source, target):
    # A model snapshot is immutable; evaluations are appended separately.
    return shutil.copytree(source, target, ignore=lambda path, names:
        ['evaluation'] if Path(path) == source and 'evaluation' in names else [])


def _snapshot_digest(path, manifest, relative):
    return directory_digest(path, training_only=manifest['attempt_scopes'].get(relative) == 'training_v1')


def sync_finished_attempts(artifacts: Path, drive: Path) -> Dict[str, object]:
    artifacts, drive = Path(artifacts), Path(drive)
    drive.mkdir(parents=True, exist_ok=True)
    with run_lock(contained_path(drive, '.sync.lock')):
        return _sync(artifacts, drive)


def _sync(artifacts, drive):
    manifest = _read_manifest(drive)
    report = {'copied': [], 'already_synced': [], 'conflicts': [], 'files': [], 'recovered': []}
    local_path = contained_path(artifacts, 'campaign_manifest.json')
    local = _read(local_path) if local_path.is_file() else {}
    remote = _read(contained_path(drive, 'campaign_manifest.json')) if (drive/'campaign_manifest.json').is_file() else {}
    if (remote and (remote.get('campaign_id') != local.get('campaign_id')
                   or remote.get('spec_hash') != local.get('spec_hash'))):
        report['conflicts'].append('campaign_manifest.json')
        return report
    if manifest.get('campaign_id') not in (None, local.get('campaign_id')):
        report['conflicts'].append(MANIFEST)
        return report
    manifest['campaign_id'] = local.get('campaign_id')
    # Restore needs the bound plan before it can judge any copied native model.
    for file in _campaign_files(artifacts):
        relative = file.relative_to(artifacts).as_posix()
        target = contained_path(drive, relative)
        digest = _file_digest(file)
        if not target.is_file() or _file_digest(target) != digest:
            target.parent.mkdir(parents=True, exist_ok=True)
            staging = _unique_staging(target, 'partial')
            shutil.copy2(file, staging)
            if _file_digest(staging) != digest:
                report['conflicts'].append(relative)
                continue
            # Write-ahead: a cut after the replace leaves bytes the manifest can still recognize.
            manifest['pending_files'][relative] = digest
            _write_manifest(drive, manifest)
            staging.replace(target)
        manifest['files'][relative] = digest
        manifest['pending_files'].pop(relative, None)
        _write_manifest(drive, manifest)
        report['files'].append(relative)
    for attempt in finished_attempts(artifacts):
        relative = attempt.relative_to(artifacts).as_posix()
        digest = directory_digest(attempt, training_only=True)
        target = contained_path(drive, relative)
        if target.exists():
            recorded = manifest['attempts'].get(relative)
            scope = manifest['attempt_scopes'].get(relative)
            # Migrate a legacy full-directory digest only after re-reading its
            # original remote snapshot, never by trusting the new local copy.
            legacy_ok = scope is None and (recorded is None or directory_digest(target) == recorded)
            if (directory_digest(target, training_only=True) != digest
                    or (scope == 'training_v1' and recorded != digest)
                    or (scope not in (None, 'training_v1')) or (scope is None and not legacy_ok)):
                report['conflicts'].append(relative)
                continue
            if relative not in manifest['attempts']:
                report['recovered'].append(relative)
            report['already_synced'].append(relative)
        else:
            staging = _unique_staging(target, 'partial')
            manifest['pending_attempts'][relative] = {
                'sha256': digest, 'scope': 'training_v1', 'staging': staging.relative_to(drive).as_posix()}
            _write_manifest(drive, manifest)  # write-ahead: survives a cut after the following rename
            try:
                _copy_training(attempt, staging)
            except OSError:
                # A Drive write error before the rename: nothing was published, so the write-ahead entry and
                # the half copy go and the next sync copies the attempt again (D-M3-22).
                _remove_staging(staging)
                manifest['pending_attempts'].pop(relative, None)
                _write_manifest(drive, manifest)
                report.setdefault('copy_retry', []).append(relative)
                continue
            if directory_digest(staging, training_only=True) != digest:
                report['conflicts'].append(relative)
                continue
            staging.rename(target)
            report['copied'].append(relative)
        manifest['attempts'][relative] = digest
        manifest['attempt_scopes'][relative] = 'training_v1'
        manifest['pending_attempts'].pop(relative, None)
        _write_manifest(drive, manifest)
    _sync_inprogress(artifacts, drive, manifest, report)
    _sync_retained(artifacts, drive, manifest, report)
    for file in _postprocessing_files(artifacts, local):
        relative = file.relative_to(artifacts).as_posix()
        target, digest = contained_path(drive, relative), _file_digest(file)
        if target.exists() and (not target.is_file() or _file_digest(target) != digest):
            report['conflicts'].append(relative)
            continue
        if manifest['post_files'].get(relative, digest) != digest:
            report['conflicts'].append(relative)
            continue
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            staging = _unique_staging(target, 'partial')
            shutil.copy2(file, staging)
            if _file_digest(staging) != digest:
                report['conflicts'].append(relative)
                continue
            staging.rename(target)
        manifest['post_files'][relative] = digest
        _write_manifest(drive, manifest)
    _write_manifest(drive, manifest)
    return report


def _sync_inprogress(artifacts, drive, manifest, report):
    """Copy each running attempt to Drive once per new episode checkpoint; release it once it finished.

    The copy is taken after the checkpoint manifest is written, verified against it in a staging folder and
    only then swapped in, so Drive always holds a complete, verified checkpoint of the attempt. A copy that
    races the next checkpoint fails verification and is retried at the next sync.
    """
    recorded = manifest['inprogress']
    report.update(inprogress_copied=[], inprogress_current=[], inprogress_retry=[], inprogress_released=[])
    running = set()
    for attempt in inprogress_attempts(artifacts):
        relative = attempt.relative_to(artifacts).as_posix()
        running.add(relative)
        marker = checkpoint_marker(attempt)
        if recorded.get(relative) == marker:
            report['inprogress_current'].append(relative)
            continue
        target = contained_path(drive, f'{INPROGRESS}/{relative}')
        # One try per sync: a copy that races the next checkpoint, or a Drive error, is retried at the next
        # sync; it never stops the sync of the other attempts and never leaves a staging folder (D-M3-22).
        try:
            staging = _copy_verified(
                lambda src, dst: shutil.copytree(src, dst, ignore=_ignore_staging), attempt, target, 'partial',
                lambda copied: verified_checkpoint(copied) and checkpoint_marker(copied) == marker, tries=1)
        except (OSError, ValueError):
            report['inprogress_retry'].append(relative)
            continue
        previous = None
        if target.exists():
            previous = _unique_staging(target, 'old')
            target.rename(previous)
        staging.rename(target)
        recorded[relative] = marker
        _write_manifest(drive, manifest)
        if previous is not None:
            shutil.rmtree(previous, ignore_errors=True)
        report['inprogress_copied'].append(relative)
    for relative in sorted(set(recorded) - running):
        # SPEC-015 D-M3-21: only a verified completion releases the Drive checkpoint. A failed decision keeps
        # it, so an attempt that ended badly can still be inspected and, if its end was an interruption,
        # continued; on 2026-12-01 a release erased the episode-4 checkpoints of three OOM-killed attempts.
        if _completed_successfully(contained_path(artifacts, relative)):
            target = contained_path(drive, f'{INPROGRESS}/{relative}')
            if target.exists():
                shutil.rmtree(target)
            del recorded[relative]
            _write_manifest(drive, manifest)
            report['inprogress_released'].append(relative)


def _restore_inprogress(drive, artifacts, manifest, report):
    """Bring back the attempts that were running when the session ended, at their last verified checkpoint."""
    report.update(restored_inprogress=[], inprogress_kept_local=[])
    for relative, marker in sorted(manifest['inprogress'].items()):
        try:
            if relative in manifest['attempts']:
                continue                       # its finished copy is the one that counts
            source, target = contained_path(drive, f'{INPROGRESS}/{relative}'), contained_path(artifacts, relative)
            if not source.is_dir() or not verified_checkpoint(source) or checkpoint_marker(source) != marker:
                report['rejected'][relative] = ['inprogress_checkpoint_unverified']
                continue
            if target.exists():
                if (target/'completion.json').is_file() or (
                        verified_checkpoint(target)
                        and max(checkpoint_marker(target).values()) >= max(marker.values())):
                    report['inprogress_kept_local'].append(relative)
                    continue
            # factura_v19 (2026-12-02): a Drive read error in the middle of this copy left a half-copied
            # 'try_01.restoring_<hex>' that later failed the treatment. The copy is retried and never left behind.
            try:
                staging = _copy_verified(
                    lambda src, dst: shutil.copytree(src, dst, ignore=_ignore_staging), source, target, 'restoring',
                    lambda copied: verified_checkpoint(copied) and checkpoint_marker(copied) == marker)
            except ValueError:
                report['rejected'][relative] = ['inprogress_local_copy_unverified']
                continue
            if target.exists():
                shutil.rmtree(target)
            staging.rename(target)
            report['restored_inprogress'].append(relative)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report['rejected'][relative] = [f'untrusted_inprogress_copy:{type(exc).__name__}']


def _trust_reasons(artifacts: Path, campaign_id: str, attempt: Path) -> List[str]:
    from uc3m.application.training.attempt_trust import treatment_trust_reasons
    resolved = _read(attempt/'resolved_treatment.json')
    record = _read(attempt/'attempt.json')
    treatment = {'treatment_id': resolved.get('treatment_id'),
                 'attempts': [{'attempt_id': record.get('attempt_id'),
                               'path': attempt.relative_to(artifacts).as_posix(), 'training_complete': True}]}
    return treatment_trust_reasons(artifacts, campaign_id, treatment)


def _recover_pending(drive, manifest, report):
    for relative, pending in list(manifest['pending_attempts'].items()):
        try:
            target = contained_path(drive, relative)
            digest = pending['sha256']
            source = target if target.is_dir() else contained_path(drive, pending['staging'])
            scoped = pending.get('scope') == 'training_v1'
            if not source.is_dir() or directory_digest(source, training_only=scoped) != digest:
                report['rejected'][relative] = ['pending_copy_incomplete']
                continue
            if source != target:
                target.parent.mkdir(parents=True, exist_ok=True)
                source.rename(target)
            manifest['attempts'][relative] = digest
            if scoped:
                manifest['attempt_scopes'][relative] = 'training_v1'
            del manifest['pending_attempts'][relative]
            _write_manifest(drive, manifest)
        except (OSError, ValueError, KeyError, TypeError):
            report['rejected'][relative] = ['untrusted_pending_copy']


def restore_finished_attempts(drive: Path, artifacts: Path, campaign_id: str, *, trust=None) -> Dict[str, object]:
    drive, artifacts = Path(drive), Path(artifacts)
    artifacts.mkdir(parents=True, exist_ok=True)
    with run_lock(contained_path(drive, '.sync.lock')):
        return _restore(drive, artifacts, campaign_id, trust or _trust_reasons)


def _restore(drive, artifacts, campaign_id, trust):
    manifest = _read_manifest(drive)
    report = {'restored_complete': [], 'restored_failed': [], 'rejected': {}, 'present': [],
              'files': [], 'conflicts': [], 'kept_local': []}
    if manifest.get('campaign_id') not in (None, campaign_id):
        report['conflicts'].append('foreign_campaign')
        return report
    local_path = contained_path(artifacts, 'campaign_manifest.json')
    if local_path.is_file() and _read(local_path).get('campaign_id') != campaign_id:
        report['conflicts'].append('foreign_local_campaign')
        return report
    _recover_pending(drive, manifest, report)
    for relative, digest in sorted(manifest['files'].items()):
        try:
            source, target = contained_path(drive, relative), contained_path(artifacts, relative)
            if source.is_file() and _file_digest(source) == manifest['pending_files'].get(relative):
                digest = manifest['pending_files'][relative]
            if not source.is_file() or _file_digest(source) != digest:
                report['conflicts'].append(relative)
            elif not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    staging = _copy_verified(shutil.copy2, source, target, 'restoring',
                                             lambda copied: _file_digest(copied) == digest)
                except ValueError:
                    report['conflicts'].append(relative)
                    continue
                staging.rename(target)
                report['files'].append(relative)
            elif not target.is_file() or _file_digest(target) != digest:
                report['kept_local' if _is_stage_log(relative) else 'conflicts'].append(relative)
        except (OSError, ValueError, TypeError):
            report['conflicts'].append(relative)
    if report['conflicts']:
        return report
    for relative, digest in sorted(manifest['attempts'].items()):
        try:
            source, target = contained_path(drive, relative), contained_path(artifacts, relative)
            if not source.is_dir() or _snapshot_digest(source, manifest, relative) != digest:
                report['rejected'][relative] = ['drive_copy_digest_mismatch']
                continue
            if target.exists():
                if not target.is_dir() or _snapshot_digest(target, manifest, relative) != digest:
                    report['conflicts'].append(relative)
                else:
                    complete = _read(target/'completion.json').get('training_complete') is True
                    reasons = trust(artifacts, campaign_id, target) if complete else []
                    if reasons:
                        report['rejected'][relative] = list(reasons)
                    else:
                        report['present'].append(relative)
                continue
            copy = _copy_training if manifest['attempt_scopes'].get(relative) == 'training_v1' else shutil.copytree
            try:
                staging = _copy_verified(copy, source, target, 'restoring',
                                         lambda copied: _snapshot_digest(copied, manifest, relative) == digest)
            except ValueError:
                report['rejected'][relative] = ['local_copy_digest_mismatch']
                continue
            complete = _read(staging/'completion.json').get('training_complete') is True
            reasons = trust(artifacts, campaign_id, staging) if complete else []
            if reasons:
                _remove_staging(staging)   # a local copy of the Drive evidence, which stays in Drive
                report['rejected'][relative] = list(reasons)
                continue
            staging.rename(target)
            report['restored_complete' if complete else 'restored_failed'].append(relative)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report['rejected'][relative] = [f'untrusted_copy:{type(exc).__name__}']
    _restore_inprogress(drive, artifacts, manifest, report)
    if report['conflicts'] or report['rejected']:
        return report
    for relative, digest in sorted(manifest['post_files'].items()):
        try:
            parts = relative.split('/')
            if not ((parts[0] == 'analysis') or any(
                    relative.startswith(attempt+'/evaluation/') for attempt in manifest['attempts'])):
                raise ValueError('postprocessing path outside declared artifacts')
            source, target = contained_path(drive, relative), contained_path(artifacts, relative)
            if not source.is_file() or _file_digest(source) != digest:
                raise ValueError('postprocessing digest mismatch')
            if target.exists():
                if not target.is_file() or _file_digest(target) != digest:
                    raise ValueError('conflicting local postprocessing')
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                staging = _copy_verified(shutil.copy2, source, target, 'restoring',
                                         lambda copied: _file_digest(copied) == digest)
                staging.rename(target)
                report['files'].append(relative)
        except (OSError, ValueError, TypeError):
            report['conflicts'].append(relative)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--artifacts', type=Path, required=True)
    parser.add_argument('--drive', type=Path, required=True)
    parser.add_argument('--campaign-id')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--sync', action='store_true')
    action.add_argument('--restore', action='store_true')
    args = parser.parse_args(argv)
    if args.restore and not args.campaign_id:
        parser.error('--restore needs --campaign-id')
    try:
        result = (restore_finished_attempts(args.drive, args.artifacts, args.campaign_id) if args.restore
                  else sync_finished_attempts(args.artifacts, args.drive))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        result = {'status': 'refused', 'reason': f'{type(exc).__name__}: {exc}'}
    print(json.dumps(result))
    return 2 if result.get('status') == 'refused' or result.get('conflicts') or result.get('rejected') else 0


if __name__ == '__main__':
    sys.exit(main())
