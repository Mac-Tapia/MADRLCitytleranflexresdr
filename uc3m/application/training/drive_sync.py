"""Incremental, cut-safe persistence of finished attempts on a declared Drive folder.

Only local filesystem behavior is established by unit tests. A real Colab/Drive
mount and disconnect requires separate runtime acceptance. Copies in progress
are journaled; a complete copy is published only after its digest verifies.
A published Drive copy whose digest disagrees is retained for diagnosis, never
silently deleted or promoted. Staging folders are hidden siblings
('.<role>_<name>_<hex>', D-M3-22) that no walk or attempt numbering reads; a
local restore copy that a Drive error cut or that fails verification is removed
and retried, since its source stays in Drive.

D-M3-23 (audit of dc548d46): a Drive entry the restore rejects keeps its attempt number reserved locally
(fresh_policy.RESERVED_ATTEMPTS), so no new attempt reuses it and overwrites or conflicts with its Drive copy;
such an entry is reported in ``quarantined``. The in-progress swap is retried and rolled back on a Drive error,
and the restore falls back to a verified hidden sibling copy whose checkpoint is not older than the recorded
one. A finished attempt already recorded with unchanged local file sizes/mtimes and unchanged Drive file sizes
is not hashed again (the restore still verifies every byte); in-progress checkpoints are copied first. Files
that vanish while walked (``*.tmp`` of atomic writes, rotated checkpoints) are skipped, and a copy that fails
its digest is cleaned up and reported in ``copy_retry`` instead of leaving a staging folder or write-ahead entry.

CLI exit: 2 for status 'refused', for any 'conflicts', and for any 'rejected' entry that is not in
'quarantined'; 0 otherwise, including a restore whose only problems are quarantined rejections (the JSON
report still lists them).
"""
from __future__ import annotations

import argparse
import collections
import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from typing import Callable, Dict, List, Optional

from uc3m.application.dataset.provenance import contained_path
from uc3m.application.training.attempt_evidence import _is_link
from uc3m.application.training.lock import run_lock
from uc3m.application.training.persistence import write_json_atomic

MANIFEST = 'drive_sync_manifest.json'
# Total audit 2026-12-08 (critical): hpo_promotion.json is recorded by hash in the manifest (fresh_campaign
# write_hpo_promotion, SPEC-015 D-M3-12); without its copy a session cut after the promotion blocked hpo and every
# stage after it (load_hpo_promotion refuses a missing file), against D-M3-14.
CAMPAIGN_FILES = ('campaign_manifest.json', 'campaign.json', 'treatments.json', 'configuration_freezes.json',
                  'test_unlock.json', 'hpo_promotion.json')
# Staging copies (SPEC-015 D-M3-22): hidden names '.<role>_<target>_<hex>' beside their target. factura_v19
# (2026-12-02) named them '<target>.<role>_<hex>': a restore cut by a Drive read error left
# 'try_01.restoring_<hex>' in the seed folder, the attempt numbering refused it as an occupied try_ path, the
# treatment failed and the pool admitted nothing more (GPU idle). Every marker is skipped by every walk here.
STAGING_MARKERS = ('.partial_', '.restoring_', '.old_')
# Transient Drive (FUSE) read/write errors: a copy is retried from an empty staging folder before it is given up.
COPY_TRIES = 3
COPY_BACKOFF_SECONDS = 5.0
# Audit M5 (2026-12-04): every DEEP_CHECK_EVERY syncs, and on the protected final copy (--deep), a registered
# finished attempt is compared file by file (names and sizes on Drive, names, sizes and mtimes locally), not only by
# its root entries (hallazgo 9). Byte digests are still read whenever that comparison differs and on every restore.
# SPEC-015 D-M3-39 (M5): names and sizes rechecked every N cycles and in the protected final copy.
DEEP_CHECK_EVERY = 10
LOCK_POLL_SECONDS = 1.0
# SPEC-018 D-18.37: the restore of factura_v31 on 2026-12-20 read about 62 GiB of finished attempts twice over the
# Drive mount (a digest of the Drive copy, then the copy) one attempt after another, took more than four hours and
# the idle Colab session was closed before the training started. The attempts are now copied by this many workers
# at once and each Drive copy is read once: the local copy is verified against the digest the manifest records.
RESTORE_WORKERS = 8
# SPEC-018 D-18.43: the restore of 2026-12-29 went on for more than three hours without printing a line. An attempt
# holds many files of about 1 KB (one TensorBoard file per building and metric), each one a round trip to Drive, and
# they were read one after another inside each attempt. Every restored attempt now reads this many files at once,
# with the same byte check, and the restore prints its progress every PROGRESS_SECONDS.
FILE_READERS = 6
READ_AHEAD_BYTES = 4 * 2 ** 20     # a larger file is streamed, never held in memory
PROGRESS_SECONDS = 60.0


def is_staging_name(name: str) -> bool:
    return any(marker in name for marker in STAGING_MARKERS)


def _walk_files(root: Path, *, exclude_root=(), skip_tmp=False):
    if _is_link(root):
        raise ValueError('linked artifact root')
    def fail(error):
        # D-M3-23: a folder removed while walked (a rotated checkpoint) is skipped; any other error stops.
        if isinstance(error, FileNotFoundError) and Path(getattr(error, 'filename', '') or '') != Path(root):
            return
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
            if is_staging_name(name) or (skip_tmp and name.endswith('.tmp')):
                continue
            path = base/name
            if _is_link(path):
                raise ValueError(f'linked artifact file: {path}')
            yield path


def _posix_key(relative: str) -> PurePosixPath:
    # SPEC-018 D-18.41: the order of the files in a digest is the order of their posix parts, as the sorted PosixPath
    # objects of Colab always gave; a Windows Path sorts without case and gave the PC another digest of the same bytes.
    return PurePosixPath(relative)


def directory_digest(path: Path, *, training_only=False) -> str:
    """The existing name/NUL/bytes/NUL identity, with bounded checkpoint memory."""
    digest = hashlib.sha256()
    files = _walk_files(Path(path), exclude_root=('evaluation',) if training_only else ())
    for file in sorted(files, key=lambda item: _posix_key(item.relative_to(path).as_posix())):
        digest.update(file.relative_to(path).as_posix().encode('utf-8') + b'\0')
        with file.open('rb') as stream:
            for block in iter(lambda: stream.read(1024*1024), b''):
                digest.update(block)
        digest.update(b'\0')
    return digest.hexdigest()


# SPEC-018 D-18.41 (owner 2026-12-24: «investiga y corrige sin perder nada»): the local disk of the Colab H100 held a
# full copy of every finished attempt. factura_v31 measured 164 finished attempts at 172 GB of 236 GB after the
# restore; a finished HPO MAAC attempt is 2.1-2.3 GB, of which 1.36 GB are its 20 per-episode models (a retaining stage
# keeps them, D-M3-51) and 0.44 GB its compressed step trace. At about 324 attempts the campaign would not fit and
# the restore would stop. A completed attempt keeps in Colab what the campaign reads from it: its evidence, its
# results, the model bundle that learning_evidence.json names (trust and frozen evaluation), its segment times. Its
# step trace (trace.csv.gz, read only by the thesis reports from the Drive mirror), its per-episode and rolling models
# (read only to resume an unfinished attempt) and its CSV cache (native_cache, used only while it trains) stay in
# Drive only. Nothing is deleted from Drive and every byte is still verified: the digest of the local copy reads the
# files it does not hold from the Drive copy, so it is the same digest the manifest records.
DRIVE_ONLY_NAMES = frozenset({'trace.csv.gz', 'checkpoint_latest.pt'})
DRIVE_ONLY_ROOT_DIRS = frozenset({'native_cache'})
_EPISODE_MODEL = re.compile(r'checkpoint_episode_\d+\.pt')


def drive_only_rule(attempt: Path) -> Optional[Callable[[str], bool]]:
    """Which files of a completed attempt stay only in Drive (SPEC-018 D-18.41); None when it keeps them all.

    The predicate takes the posix path of a file relative to the attempt. Only a completed attempt (completion.json
    training_complete true) whose learning_evidence.json names its model bundle has such files; a file of that
    bundle, of a resume folder or of the evaluation is never one of them.
    """
    try:
        if _read(Path(attempt)/'completion.json').get('training_complete') is not True:
            return None
        listed = _read(Path(attempt)/'learning_evidence.json').get('checkpoint_files')
    except (OSError, ValueError):
        return None
    if not isinstance(listed, list) or not listed or not all(isinstance(name, str) for name in listed):
        return None
    named = frozenset(Path(name).as_posix() for name in listed)

    def drive_only(relative: str) -> bool:
        parts = relative.split('/')
        if relative in named or len(parts) < 2 or 'resume' in parts[:-1]:
            return False
        if parts[0] in DRIVE_ONLY_ROOT_DIRS:
            return True
        return parts[0] == 'native' and (parts[-1] in DRIVE_ONLY_NAMES or bool(_EPISODE_MODEL.fullmatch(parts[-1])))
    return drive_only


class _Activity:
    """Files and bytes read from Drive by the restore; only the progress line shows them (D-18.43)."""

    def __init__(self):
        self._guard, self.files, self.bytes = threading.Lock(), 0, 0

    def add(self, size: int) -> None:
        with self._guard:
            self.files += 1
            self.bytes += size


_ACTIVITY = _Activity()


def _small_file(path: Path) -> Optional[bytes]:
    """The whole file, or None when it is larger than READ_AHEAD_BYTES (the caller streams it)."""
    return path.read_bytes() if path.stat().st_size <= READ_AHEAD_BYTES else None


def _read_ahead(files: List[Path]):
    """``(file, its bytes or None)`` in the order of ``files``, reading FILE_READERS of them at once (D-18.43)."""
    if not files:
        return
    waiting, rest = collections.deque(), iter(files)
    with ThreadPoolExecutor(max_workers=max(1, FILE_READERS)) as pool:
        try:
            while True:
                while len(waiting) < 2 * max(1, FILE_READERS):
                    file = next(rest, None)
                    if file is None:
                        break
                    waiting.append((file, pool.submit(_small_file, file)))
                if not waiting:
                    return
                file, future = waiting.popleft()
                yield file, future.result()
        finally:
            for _, future in waiting:
                future.cancel()


def _copy_hashed(source: Path, target: Path) -> str:
    """Copy one file and return the sha256 of the bytes read from ``source`` (one read of the Drive file)."""
    digest = hashlib.sha256()
    with open(source, 'rb') as origin, open(target, 'wb') as copied:
        for block in iter(lambda: origin.read(1024*1024), b''):
            digest.update(block)
            copied.write(block)
    shutil.copystat(source, target)
    return digest.hexdigest()


def _copy_tree(source: Path, target: Path, ignore=None, hashes: Optional[Dict[Path, str]] = None) -> Path:
    """``shutil.copytree`` for the restore, with FILE_READERS folders or files of the tree at once (D-18.43).

    The caller verifies the copy; the first error stops it and is raised, as an OSError of the copy. ``hashes``, when
    given, receives the sha256 of the bytes read for each copied file (D-18.44).
    """
    def listing(pair):
        folder, copied = pair
        with os.scandir(folder) as entries:
            rows = sorted(((entry.name, entry.is_dir()) for entry in entries))
        ignored = set(ignore(str(folder), [name for name, _ in rows])) if ignore else set()
        copied.mkdir(parents=True)
        return [(folder/name, copied/name, is_dir) for name, is_dir in rows if name not in ignored]

    def copy(pair):
        if hashes is None:
            shutil.copy2(*pair)
        else:
            hashes[pair[1]] = _copy_hashed(*pair)
        _ACTIVITY.add(pair[1].stat().st_size)

    target, files, folders = Path(target), [], [(Path(source), Path(target))]
    with ThreadPoolExecutor(max_workers=max(1, FILE_READERS)) as pool:
        while folders:
            found = [row for rows in pool.map(listing, folders) for row in rows]
            folders = [(origin, copied) for origin, copied, is_dir in found if is_dir]
            files += [(origin, copied) for origin, copied, is_dir in found if not is_dir]
        for _ in pool.map(copy, files):
            pass
    return target


def _combined_digests(local: Path, drive: Path, drive_only, *, with_drive: bool = False):
    """``(digest of local completed by drive, digest of drive or None)``, training snapshot scope (D-18.41).

    The first is the digest ``directory_digest(..., training_only=True)`` gives the local attempt with every file
    it lacks and ``drive_only`` names read from the Drive copy; equal to the recorded digest only when every file
    it holds has the recorded bytes. ``with_drive`` also returns the digest of the whole Drive copy from the same
    read: a file only Drive holds is read once for both.
    """
    local, drive = Path(local), Path(drive)
    rows: Dict[str, List[Optional[Path]]] = {}
    for file in _walk_files(local, exclude_root=('evaluation',)):
        rows.setdefault(file.relative_to(local).as_posix(), [None, None])[0] = file
    if with_drive or drive.is_dir():
        for file in _walk_files(drive, exclude_root=('evaluation',)):
            relative = file.relative_to(drive).as_posix()
            if with_drive or (relative not in rows and drive_only(relative)):
                rows.setdefault(relative, [None, None])[1] = file
    mine, theirs = hashlib.sha256(), hashlib.sha256()
    plan = []
    for relative in sorted(rows, key=_posix_key):
        here, there = rows[relative]
        mine_from = here if here is not None else (there if there is not None and drive_only(relative) else None)
        theirs_from = there if with_drive else None
        reads = ([(mine_from, [mine, theirs])] if mine_from is not None and mine_from is theirs_from else
                 [(file, [hasher]) for file, hasher in ((mine_from, mine), (theirs_from, theirs)) if file is not None])
        plan.append((relative, there, reads))
    # D-18.43: the small files of the Drive copy are read several at once; they enter the digests in the same order.
    ahead = _read_ahead([file for _, there, reads in plan for file, _ in reads if file is there])
    for relative, there, reads in plan:
        for file, hashers in reads:
            for hasher in hashers:
                hasher.update(relative.encode('utf-8') + b'\0')
            content = next(ahead)[1] if file is there else None
            size = 0
            with (io.BytesIO(content) if content is not None else file.open('rb')) as stream:
                for block in iter(lambda: stream.read(1024*1024), b''):
                    size += len(block)
                    for hasher in hashers:
                        hasher.update(block)
            if file is there:
                _ACTIVITY.add(size)
            for hasher in hashers:
                hasher.update(b'\0')
    return mine.hexdigest(), (theirs.hexdigest() if with_drive else None)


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
    """Attempts with a completion.json whose snapshot is final.

    WP-BACK hallazgo 1: a verified attempt releases its episode checkpoints right after its completion.json; until
    that release is done (or recorded as failed) its folder still changes, so it is not copied yet.
    """
    from uc3m.application.training.checkpoint_release import pending_release
    return sorted(p.parent for p in _walk_files(Path(artifacts))
                  if p.name == 'attempt.json' and (p.parent/'completion.json').is_file()
                  and INPROGRESS not in p.relative_to(Path(artifacts)).parts
                  and not pending_release(p.parent))


# SPEC-015 D-M3-14: attempts cut by a session end continue from their last episode checkpoint, so their
# folder (resume/ checkpoint, logs, series) is kept in Drive under this root while they run.
INPROGRESS = 'inprogress'


# SPEC-015 D-M3-51 (owner 2026-12-06): every attempt that has not finished keeps its logs, series and timings in Drive at every sync,
# from its first minute: an attempt cut before its first episode checkpoint is not in INPROGRESS (it restarts from
# episode 0), and the INPROGRESS copy is refreshed only at a new checkpoint. The restore never reads this folder (it
# reads the Drive manifest only); the copy is a record, released once the finished attempt is recorded in Drive.
ATTEMPT_LOGS = 'attempt_logs'
LOG_SUFFIXES = ('.log', '.txt', '.json', '.jsonl', '.csv', '.md')
# SPEC-018 D-18.35: the step trace never travels as a log, and a log above this size only until the attempt has an
# episode checkpoint (its in-progress copy then carries it). Every sync used to copy them again, whole.
LOG_LARGE_BYTES = 2 ** 20
LOG_MAX_BYTES = 64 * 2 ** 20       # a larger file waits for the finished or in-progress copy (reported, never silent)


def unfinished_attempts(artifacts: Path) -> List[Path]:
    """Attempts with an attempt.json and no completion.json, whether or not they hold an episode checkpoint."""
    return sorted(p.parent for p in _walk_files(Path(artifacts))
                  if p.name == 'attempt.json' and not (p.parent/'completion.json').is_file()
                  and INPROGRESS not in p.relative_to(Path(artifacts)).parts)


def _sync_attempt_logs(artifacts, drive, manifest, report):
    """Copy the text records of every unfinished attempt to ``<drive>/attempt_logs/<attempt>`` incrementally."""
    recorded = manifest[ATTEMPT_LOGS]
    report.update(attempt_logs_copied=[], attempt_logs_retry=[], attempt_logs_released=[], attempt_logs_too_large=[])
    active = set()
    for attempt in unfinished_attempts(artifacts):
        relative = attempt.relative_to(artifacts).as_posix()
        active.add(relative)
        previous = dict(recorded.get(relative) or {})
        target = contained_path(drive, f'{ATTEMPT_LOGS}/{relative}')
        current, changed = {}, False
        try:
            checkpointed = bool(_resume_manifests(attempt))
            for file in _walk_files(attempt, exclude_root=INPROGRESS_EXCLUDED, skip_tmp=True):
                inner = file.relative_to(attempt)
                if file.suffix.lower() not in LOG_SUFFIXES or 'resume' in inner.parts:
                    continue                  # checkpoints and weights travel with the in-progress copy
                if file.name in SEGMENTED_NAMES:
                    continue                  # SPEC-018 D-18.35: it travels once, in segments
                name = inner.as_posix()
                try:
                    info = file.stat()
                except FileNotFoundError:
                    continue
                if checkpointed and info.st_size > LOG_LARGE_BYTES:
                    if name in previous:
                        current[name] = previous[name]
                    continue
                if info.st_size > LOG_MAX_BYTES:
                    report['attempt_logs_too_large'].append(f'{relative}/{name}')
                    continue
                key = [info.st_size, info.st_mtime_ns]
                destination = target/inner
                if previous.get(name) == key and destination.is_file():
                    current[name] = key
                    continue
                try:
                    _copy_file_atomic(file, destination)
                    after = file.stat()
                except FileNotFoundError:
                    continue
                changed = True
                if [after.st_size, after.st_mtime_ns] == key:
                    current[name] = key       # a file written during its copy is copied again at the next sync
        except (OSError, ValueError):
            report['attempt_logs_retry'].append(relative)   # retried at the next sync; training never stops
            continue
        if changed or relative not in recorded:
            recorded[relative] = current
            _write_manifest(drive, manifest)
            report['attempt_logs_copied'].append(relative)
    return active


def _release_attempt_logs(drive, manifest, report, active):
    """Remove the log copy of an attempt once its finished copy (logs included) is recorded in Drive."""
    recorded = manifest[ATTEMPT_LOGS]
    for relative in sorted(set(recorded) - active):
        if relative not in manifest['attempts']:
            continue                          # cut and not restarted yet, or its finished copy is still pending
        target = contained_path(drive, f'{ATTEMPT_LOGS}/{relative}')
        try:
            if target.exists():
                _discard_tree(target)
        except OSError:
            report['attempt_logs_retry'].append(relative)
            continue
        del recorded[relative]
        _write_manifest(drive, manifest)
        report['attempt_logs_released'].append(relative)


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


# SPEC-015 D-M3-38: a target still planned is not retained.
def verified_retained(folder: Path) -> bool:
    """Every checkpoint retained.json lists exists and every file its manifest names has its sha256."""
    try:
        record = _read(Path(folder)/'retained.json')
        if record.get('status') == 'planned':      # audit A3: a release cut before its checkpoints were in place
            return False
        listed = record['checkpoints']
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
        staging = None
        # WP-BACK hallazgo 2: a Drive error on one retained checkpoint is retried at the next sync; it never stops
        # the sync of the others nor leaves a staging folder.
        try:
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
                    _remove_staging(staging)
                    report['retained_retry'].append(relative)
                    continue
                if target.exists():
                    shutil.rmtree(target)
                staging.rename(target)
                staging = None
                recorded[relative] = marker
                _write_manifest(drive, manifest)
                report['retained_copied'].append(relative)
            # Drive holds a verified copy: the local one only fills the Colab disk.
            shutil.rmtree(folder)
            report['retained_freed'].append(relative)
        except OSError:
            if staging is not None:
                _remove_staging(staging)
            report['retained_retry'].append(relative)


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


# SPEC-015 D-M3-39 (M6): manifest writes are retried; a failure is reported, never silent.
class _ManifestWriteFailed(Exception):
    """The Drive manifest could not be written after COPY_TRIES (not an OSError: no per-file handler takes it)."""


def _read_manifest(drive: Path) -> Dict[str, object]:
    """The Drive manifest; a torn or unreadable one is refused (ValueError) and never rewritten (audit M6)."""
    path = contained_path(drive, MANIFEST)
    try:
        state = _read(path) if path.is_file() else {}
    except (OSError, ValueError) as exc:
        raise ValueError(f'unreadable Drive manifest {MANIFEST}: {type(exc).__name__}: {exc}; it is left as it '
                         'is for inspection and the sync is refused') from exc
    for key in ('attempts', 'files', 'pending_files', 'pending_attempts', 'attempt_scopes', 'post_files',
                'inprogress', 'retained', 'attempt_stats', 'inprogress_files', ATTEMPT_LOGS):
        state.setdefault(key, {})
        if not isinstance(state[key], dict):
            raise ValueError(f'invalid Drive manifest {key}')
    return state


def _write_manifest(drive: Path, manifest) -> None:
    """Atomic write of the Drive manifest, retried on a transient Drive error (audit M6)."""
    error = None
    for attempt in range(COPY_TRIES):
        try:
            write_json_atomic(contained_path(drive, MANIFEST), manifest)
            return
        except OSError as exc:
            error = exc
            if attempt + 1 < COPY_TRIES:
                time.sleep(COPY_BACKOFF_SECONDS*(attempt + 1))
    raise _ManifestWriteFailed(f'{type(error).__name__}: {error}')


def _is_stage_log(relative: str) -> bool:
    """Stage files rewritten on every launch: a local copy newer than Drive is expected, never a conflict."""
    folder, _, name = relative.rpartition('/')
    return folder == 'stages' and name.endswith(('_gpu_memory.json', '_result.json', 'owner_authorizations.jsonl'))


def _campaign_files(root: Path) -> List[Path]:
    files = [contained_path(root, name) for name in CAMPAIGN_FILES if (root/name).is_file()]
    if (root/'stages').is_dir():
        # D-M3-23: '*.tmp' are write_json_atomic files in flight, renamed away at any moment.
        files += sorted(_walk_files(root/'stages', skip_tmp=True))
    return files


_STAGED: List[Path] = []      # staging paths created by the running sync (removed if it fails, audit M6)


def _unique_staging(target: Path, role: str) -> Path:
    """A hidden sibling of ``target``: never inside the try_NN namespace of the attempt numbering (D-M3-22)."""
    staging = target.with_name('.' + role + '_' + target.name + '_' + uuid.uuid4().hex)
    _STAGED.append(staging)
    return staging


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


def _copy_training(source, target, drive_only=None, tree=None):
    # A model snapshot is immutable; evaluations are appended separately. SPEC-018 D-18.41: ``drive_only`` (a
    # drive_only_rule) leaves the files it names out of the copy; they stay in the Drive copy. The restore passes
    # ``tree`` = _copy_tree (D-18.43); the copy to Drive while the campaign trains keeps shutil.copytree.
    source = Path(source)

    def ignore(path, names):
        base = Path(path)
        if base == source:
            return [name for name in names if name == 'evaluation'
                    or (drive_only is not None and name in DRIVE_ONLY_ROOT_DIRS)]
        if drive_only is None:
            return []
        prefix = base.relative_to(source).as_posix()
        return [name for name in names if drive_only(f'{prefix}/{name}')]
    return (tree or shutil.copytree)(source, target, ignore=ignore)


def _snapshot_digest(path, manifest, relative):
    return directory_digest(path, training_only=manifest['attempt_scopes'].get(relative) == 'training_v1')


def _stat_fingerprint(path: Path, *, with_mtime: bool) -> str:
    """Names and sizes (and local mtimes) of the training snapshot, read without opening a file (D-M3-23)."""
    digest = hashlib.sha256()
    # D-18.44: the order of the posix parts, the one Colab always gave, also on a Windows checkout.
    for file in sorted(_walk_files(Path(path), exclude_root=('evaluation',)),
                       key=lambda item: _posix_key(item.relative_to(path).as_posix())):
        info = file.stat()
        fields = [file.relative_to(path).as_posix(), str(info.st_size)] + ([str(info.st_mtime_ns)] if with_mtime else [])
        digest.update('\0'.join(fields).encode('utf-8') + b'\n')
    return digest.hexdigest()


def _drive_fingerprint(path: Path) -> str:
    """``_stat_fingerprint(path, with_mtime=False)`` listing FILE_READERS folders at once (D-18.44)."""
    path = Path(path)
    if _is_link(path):
        raise ValueError('linked artifact root')

    def listing(folder):
        rows, folders = [], []
        with os.scandir(folder) as entries:
            for entry in entries:
                child = folder/entry.name
                is_dir = entry.is_dir()
                if is_staging_name(entry.name) or (is_dir and folder == path and entry.name == 'evaluation'):
                    continue
                if _is_link(child):
                    raise ValueError(f'linked artifact: {child}')
                if is_dir:
                    folders.append(child)
                else:
                    rows.append((child.relative_to(path).as_posix(), entry.stat().st_size))
        return rows, folders
    rows, folders = [], [path]
    with ThreadPoolExecutor(max_workers=max(1, FILE_READERS)) as pool:
        while folders:
            found = list(pool.map(listing, folders))
            rows += [row for files, _ in found for row in files]
            folders = [folder for _, inner in found for folder in inner]
    digest = hashlib.sha256()
    for relative, size in sorted(rows, key=lambda row: _posix_key(row[0])):
        digest.update(f'{relative}\0{size}'.encode('utf-8') + b'\n')
    return digest.hexdigest()


def _kept_digest(path: Path, drive_only) -> str:
    """The digest of the files of a completed attempt that its restore copies (D-18.44)."""
    digest, path = hashlib.sha256(), Path(path)
    names = [file.relative_to(path).as_posix() for file in _walk_files(path, exclude_root=('evaluation',))]
    for relative in sorted((name for name in names if not drive_only(name)), key=_posix_key):
        digest.update(relative.encode('utf-8') + b'\0' + bytes.fromhex(_file_digest(path/relative)))
    return digest.hexdigest()


def _root_fingerprint(path: Path, *, with_mtime: bool) -> str:
    """Names, kinds and sizes (and local mtimes) of the attempt's root entries only: one directory listing.

    WP-BACK hallazgo 9: a registered finished attempt is immutable; walking every file of every finished attempt in
    each sync cycle grew with the campaign. Its completion.json and the other root files (evidence, attempt,
    resolved treatment, native.bin...) are compared at the root; any difference falls back to the full check.
    """
    digest = hashlib.sha256()
    with os.scandir(path) as entries:
        rows = sorted(entries, key=lambda entry: entry.name)
    for entry in rows:
        if is_staging_name(entry.name) or entry.name == 'evaluation' or entry.name.endswith('.tmp'):
            continue
        info = entry.stat(follow_symlinks=False)
        kind = 'd' if entry.is_dir(follow_symlinks=False) else 'f'
        fields = [entry.name, kind] + ([str(info.st_size)] if kind == 'f' else [])
        if with_mtime and kind == 'f':
            fields.append(str(info.st_mtime_ns))
        digest.update('\0'.join(fields).encode('utf-8') + b'\n')
    return digest.hexdigest()


def _unchanged_since_sync(attempt, target, manifest, relative, deep: bool = False) -> bool:
    """D-M3-23 (C3): the recorded Drive copy and the local attempt have not changed since a verified sync.

    A finished attempt is immutable: once its training snapshot verified on both sides, a later sync compares
    only its root entries (completion.json and the other root files; WP-BACK hallazgo 9) on both sides instead of
    walking or re-reading every file over the FUSE mount. An entry recorded before that check uses the full
    names/sizes/mtimes comparison once. Any difference falls back to the full digest comparison; the restore always
    verifies every byte.
    """
    stats = manifest['attempt_stats'].get(relative)
    if (not isinstance(stats, dict) or manifest['attempts'].get(relative) is None
            or manifest['attempt_scopes'].get(relative) != 'training_v1'
            or relative in manifest['pending_attempts'] or not target.is_dir()):
        return False
    if 'local_root' in stats and not deep:
        return (stats.get('local_root') == _root_fingerprint(attempt, with_mtime=True)
                and stats.get('drive_root') == _root_fingerprint(target, with_mtime=False))
    unchanged = (stats.get('local') == _stat_fingerprint(attempt, with_mtime=True)
                 and stats.get('drive') == _stat_fingerprint(target, with_mtime=False))
    if unchanged:
        stats.update(_root_stats(attempt, target))
    return unchanged


def _root_stats(attempt: Path, target: Path) -> Dict[str, str]:
    return {'local_root': _root_fingerprint(attempt, with_mtime=True),
            'drive_root': _root_fingerprint(target, with_mtime=False)}


def _sync_finished_attempt(artifacts, drive, manifest, report, attempt, deep=False):
    relative = attempt.relative_to(artifacts).as_posix()
    target = contained_path(drive, relative)
    staging = None
    try:
        if _unchanged_since_sync(attempt, target, manifest, relative, deep):
            report['already_synced'].append(relative)
            return
        recorded = manifest['attempts'].get(relative)
        scope = manifest['attempt_scopes'].get(relative)
        drive_only = drive_only_rule(attempt) if target.exists() else None
        if drive_only is not None:
            # SPEC-018 D-18.41: a restored completed attempt holds no Drive-only file; the Drive copy supplies them.
            digest, remote = _combined_digests(attempt, target, drive_only, with_drive=True)
        else:
            digest = directory_digest(attempt, training_only=True)
            remote = directory_digest(target, training_only=True) if target.exists() else None
        if target.exists():
            # Migrate a legacy full-directory digest only after re-reading its
            # original remote snapshot, never by trusting the new local copy.
            legacy_ok = scope is None and (recorded is None or directory_digest(target) == recorded)
            if (remote != digest
                    or (scope == 'training_v1' and recorded != digest)
                    or (scope not in (None, 'training_v1')) or (scope is None and not legacy_ok)):
                report['conflicts'].append(relative)
                return
            if relative not in manifest['attempts']:
                report['recovered'].append(relative)
            report['already_synced'].append(relative)
        elif scope == 'training_v1' and recorded not in (None, digest):
            # SPEC-018 D-18.41: a recorded attempt whose Drive copy is gone is never replaced by other bytes (a local
            # copy without its Drive-only files cannot rebuild it); the record stays and the conflict is reported.
            report['conflicts'].append(relative)
            return
        else:
            staging = _unique_staging(target, 'partial')
            manifest['pending_attempts'][relative] = {
                'sha256': digest, 'scope': 'training_v1', 'staging': staging.relative_to(drive).as_posix()}
            _write_manifest(drive, manifest)  # write-ahead: survives a cut after the following rename
            _copy_training(attempt, staging)
            if directory_digest(staging, training_only=True) != digest:
                raise _CopyMismatch(relative)
            staging.rename(target)
            staging = None
            report['copied'].append(relative)
        stats = {'local': _stat_fingerprint(attempt, with_mtime=True),
                 'drive': _stat_fingerprint(target, with_mtime=False), **_root_stats(attempt, target)}
        rule = drive_only_rule(attempt)
        if rule is not None:
            stats['kept'] = _kept_digest(attempt, rule)      # D-18.44: what a later restore verifies
    except (OSError, _CopyMismatch):
        # A Drive error before the rename, or a copy that failed its digest (D-M3-22, D-M3-23 C5): nothing was
        # published, so the half copy and its write-ahead entry go and the next sync copies the attempt again.
        if staging is not None:
            _remove_staging(staging)
            manifest['pending_attempts'].pop(relative, None)
            _write_manifest(drive, manifest)
        report.setdefault('copy_retry', []).append(relative)
        return
    manifest['attempts'][relative] = digest
    manifest['attempt_scopes'][relative] = 'training_v1'
    manifest['attempt_stats'][relative] = stats
    manifest['pending_attempts'].pop(relative, None)
    _write_manifest(drive, manifest)


# SPEC-015 D-M3-39 (M7): a copy failing its sha drops the recorded stats of those files.
class _CopyMismatch(Exception):
    """A staging copy whose digest differs from its source; ``files`` names the files that failed."""

    def __init__(self, *args, files=()):
        super().__init__(*args)
        self.files = list(files)


# SPEC-015 D-M3-39 (M6): the final copy waits for run_lock up to a deadline.
def _acquire_lock(path: Path, wait_seconds: float):
    """``run_lock`` entered, retried until ``wait_seconds`` (audit M6: the final copy waits for a periodic one)."""
    deadline = time.monotonic() + max(0.0, float(wait_seconds))
    while True:
        lock = run_lock(path)
        try:
            lock.__enter__()
            return lock
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(min(LOCK_POLL_SECONDS, max(0.0, deadline - time.monotonic())))


def sync_finished_attempts(artifacts: Path, drive: Path, *, deep: bool = False,
                           lock_wait_seconds: float = 0.0) -> Dict[str, object]:
    artifacts, drive = Path(artifacts), Path(drive)
    drive.mkdir(parents=True, exist_ok=True)
    lock = _acquire_lock(contained_path(drive, '.sync.lock'), lock_wait_seconds)
    try:
        del _STAGED[:]
        try:
            return _sync(artifacts, drive, deep)
        except _ManifestWriteFailed as exc:
            # Audit M6: nothing renamed after a failed write-ahead; the staging copies of this run go.
            for staging in list(_STAGED):
                _remove_staging(staging)
            return {'status': 'manifest_write_failed', 'manifest_error': str(exc), 'conflicts': [],
                    'action': 'the next sync retries; Drive keeps the last manifest written'}
    finally:
        del _STAGED[:]
        lock.__exit__(None, None, None)


def _sync(artifacts, drive, deep=False):
    manifest = _read_manifest(drive)
    cycles = int(manifest.get('sync_cycles') or 0) + 1
    manifest['sync_cycles'] = cycles
    deep = bool(deep) or cycles % DEEP_CHECK_EVERY == 0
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
    # D-M3-23 (C3): in-progress checkpoints first, so a long finished-attempt pass never leaves them stale.
    # WP-BACK hallazgo 2: also before the campaign files, so a Drive error there never costs a session's checkpoints.
    # The in-progress copies only need the Drive manifest; the restore of the campaign files is unchanged.
    running = _sync_inprogress(artifacts, drive, manifest, report)
    _retire_reopened(artifacts, drive, manifest, report)
    logging = _sync_attempt_logs(artifacts, drive, manifest, report)
    # Restore needs the bound plan before it can judge any copied native model.
    for file in _campaign_files(artifacts):
        relative = file.relative_to(artifacts).as_posix()
        target = contained_path(drive, relative)
        staging = None
        try:
            digest = _file_digest(file)
            if not target.is_file() or _file_digest(target) != digest:
                target.parent.mkdir(parents=True, exist_ok=True)
                staging = _unique_staging(target, 'partial')
                shutil.copy2(file, staging)
                if _file_digest(staging) != digest:
                    # D-M3-23 (C5): a copy that fails its digest is a failed copy, retried next sync.
                    _remove_staging(staging)
                    report.setdefault('copy_retry', []).append(relative)
                    continue
                # Write-ahead: a cut after the replace leaves bytes the manifest can still recognize.
                manifest['pending_files'][relative] = digest
                _write_manifest(drive, manifest)
                staging.replace(target)
        except FileNotFoundError:
            # D-M3-23 (C4): the stage file was rotated away while it was read; the next sync sees its successor.
            if staging is not None:
                _remove_staging(staging)
            if manifest['pending_files'].pop(relative, None) is not None:
                _write_manifest(drive, manifest)
            continue
        except OSError:
            # WP-BACK hallazgo 2: a Drive (FUSE) error on one file is retried at the next sync; the rest goes on.
            if staging is not None:
                _remove_staging(staging)
            report.setdefault('copy_retry', []).append(relative)
            continue
        manifest['files'][relative] = digest
        manifest['pending_files'].pop(relative, None)
        _write_manifest(drive, manifest)
        report['files'].append(relative)
    report['deep_check'] = deep
    for attempt in finished_attempts(artifacts):
        _sync_finished_attempt(artifacts, drive, manifest, report, attempt, deep)
    _release_inprogress(artifacts, drive, manifest, report, running)
    _release_attempt_logs(drive, manifest, report, logging)
    _sync_retained(artifacts, drive, manifest, report)
    for file in _postprocessing_files(artifacts, local):
        relative = file.relative_to(artifacts).as_posix()
        staging = None
        try:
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
                    _remove_staging(staging)      # D-M3-23 (C5): a failed copy, retried at the next sync
                    report.setdefault('copy_retry', []).append(relative)
                    continue
                staging.rename(target)
                staging = None
            manifest['post_files'][relative] = digest
            _write_manifest(drive, manifest)
        except OSError:
            # WP-BACK hallazgo 2: a Drive error on one evaluation file is retried at the next sync.
            if staging is not None:
                _remove_staging(staging)
            report.setdefault('copy_retry', []).append(relative)
    _write_manifest(drive, manifest)
    return report


# SPEC-018 D-18.35 (factura_v31, 2026-12-18; owner: «corrige el problema del disco sin perder nada de la campaña»).
# data/trace.csv grows about 120 MB per episode and is only appended to, yet every new checkpoint copied it whole
# again: Google Drive uploaded two hours late, what waited for its upload filled the Colab disk (the three chains
# stopped with ENOSPC) and every replaced version went to the Drive trash. In an in-progress copy the trace now
# travels as compressed segments, one per new episode, beside an index with the sha256 of each one; the restore
# joins them back into the same bytes. Finished attempts are unchanged (trace.csv.gz, D-M3-70).
SEGMENTED_NAMES = ('trace.csv',)
SEGMENTS_SUFFIX = '.segments'
SEGMENTS_INDEX = 'index.json'
TAIL_BYTES = 1 << 20      # the boundary identity of CityLearn/scripts/episode_resume.py (_tail_sha256)


def _tail_sha256(path: Path, size: int) -> str:
    start = max(0, int(size) - TAIL_BYTES)
    with open(path, 'rb') as stream:
        stream.seek(start)
        block = stream.read(int(size) - start)
    return hashlib.sha256(block).hexdigest() if len(block) == int(size) - start else ''


def _segmented_files(attempt: Path, manifests: Dict[str, bytes]) -> Dict[str, Dict[str, object]]:
    """Append-only series a checkpoint manifest records, with their size and tail at that checkpoint."""
    found = {}
    for relative, data in manifests.items():
        output = (Path(attempt)/relative).parent.parent
        for name, entry in (json.loads(data.decode('utf-8')).get('artifacts') or {}).items():
            path = output/name
            if path.name in SEGMENTED_NAMES and path.is_file():
                found[path.relative_to(attempt).as_posix()] = entry
    return found


def _read_segments(folder: Path):
    """The index of ``folder`` when it is contiguous and names files of their recorded size, else None."""
    try:
        index = _read(folder/SEGMENTS_INDEX)
        end = 0
        for entry in index['segments']:
            if (int(entry['start']) != end or Path(entry['path']).name != entry['path']
                    or (folder/entry['path']).stat().st_size != int(entry['bytes'])):
                return None
            end = int(entry['end'])
        return index if end == int(index['size']) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _mirror_segments(source: Path, folder: Path, size: int, tail_sha256: str) -> List[Path]:
    """Bring ``folder`` up to the first ``size`` bytes of ``source``: only the bytes it lacks are written.

    ``size`` and ``tail_sha256`` are what the checkpoint recorded. Segments that are not a prefix of ``source`` (a
    damaged index or file) are written again from the start. The index goes last: a cut leaves the previous one.
    """
    size = int(size)
    if source.stat().st_size < size or _tail_sha256(source, size) != tail_sha256:
        raise _CopyMismatch(source.name)
    index = _read_segments(folder)
    if index is None or int(index['size']) > size or _tail_sha256(source, int(index['size'])) != index['tail_sha256']:
        index = {'schema_version': 1, 'size': 0, 'segments': []}
    start = int(index['size'])
    if start < size:
        folder.mkdir(parents=True, exist_ok=True)
        target = folder/f'{start:015d}-{size:015d}.gz'
        staging = _unique_staging(target, 'partial')
        digest, left = hashlib.sha256(), size - start
        try:
            with open(source, 'rb') as plain, gzip.open(staging, 'wb', compresslevel=6) as packed:
                plain.seek(start)
                while left:
                    block = plain.read(min(left, 1 << 20))
                    if not block:
                        raise _CopyMismatch(source.name)
                    digest.update(block)
                    packed.write(block)
                    left -= len(block)
            staging.replace(target)
        except BaseException:
            _remove_staging(staging)
            raise
        index = {'schema_version': 1, 'size': size, 'tail_sha256': tail_sha256, 'segments': index['segments'] + [
            {'path': target.name, 'start': start, 'end': size, 'sha256': digest.hexdigest(),
             'bytes': target.stat().st_size}]}
        write_json_atomic(folder/SEGMENTS_INDEX, index)
    return [folder/SEGMENTS_INDEX] + [folder/entry['path'] for entry in index['segments']]


def _join_segments(root: Path, partial: bool = False) -> None:
    """Write every segmented series of a restored copy back as its plain file; OSError when a segment is damaged.

    ``partial`` (the previous generation, whose newer segments may not have reached Drive) joins the undamaged
    prefix; the caller then checks it against the size and tail that generation recorded.
    """
    import zlib
    for folder in sorted(p for p in Path(root).rglob('*' + SEGMENTS_SUFFIX) if p.is_dir()):
        plain = folder.with_name(folder.name[:-len(SEGMENTS_SUFFIX)])
        if not (folder/SEGMENTS_INDEX).is_file() and plain.is_file():
            shutil.rmtree(folder)     # a cut before the first index: the whole file of the older copy still counts
            continue
        index = _segments_prefix(folder) if partial else _read_segments(folder)
        if index is None:
            raise OSError(f'damaged segments: {folder}')
        joined = folder.with_name(plain.name + '.joined.tmp')
        try:
            with open(joined, 'wb') as output:
                for entry in index['segments']:
                    digest = hashlib.sha256()
                    with gzip.open(folder/entry['path'], 'rb') as packed:
                        for block in iter(lambda: packed.read(1 << 20), b''):
                            digest.update(block)
                            output.write(block)
                    if digest.hexdigest() != entry['sha256']:
                        raise OSError(f"segment digest mismatch: {folder/entry['path']}")
            if joined.stat().st_size != int(index['size']):
                raise OSError(f'joined size mismatch: {folder}')
            os.replace(joined, plain)
        except (EOFError, zlib.error) as exc:
            raise OSError(f'damaged segment in {folder}: {exc}') from exc
        finally:
            joined.unlink(missing_ok=True)
        shutil.rmtree(folder)


def _segments_prefix(folder: Path):
    """The index cut at its first segment that is missing, incomplete or damaged (None without a usable index)."""
    import zlib
    try:
        index, kept, end = _read(folder/SEGMENTS_INDEX), [], 0
        entries = [(int(e['start']), int(e['end']), contained_path(folder, e['path']), e) for e in index['segments']]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    for start, stop, path, entry in entries:
        digest = hashlib.sha256()
        try:
            with gzip.open(path, 'rb') as packed:
                for block in iter(lambda: packed.read(1 << 20), b''):
                    digest.update(block)
        except (OSError, EOFError, zlib.error):
            break
        if start != end or digest.hexdigest() != entry['sha256']:
            break
        kept.append(entry)
        end = stop
    return dict(index, segments=kept, size=end)


# SPEC-018 D-18.35: what is written in the mounted folder reaches Google Drive later (two hours later on 2026-12-18),
# while its removals are applied on their own. factura_v31 lost from its live Drive copy the MAAC states of episodes
# 10 and 11 before the newer ones had been uploaded. An in-progress copy therefore keeps the previous checkpoint too,
# with its manifest, and nothing is removed while what replaces it is still waiting for its upload.
PREVIOUS_MANIFEST = 'manifest.previous.json'


def _uploaded(path: Path) -> bool:
    """False while the Drive mount still reports a local identifier for ``path`` (it has not been uploaded yet).

    A file system without that attribute (tests, a plain folder) has nothing pending.
    """
    try:
        return not os.getxattr(str(path), 'user.drive.id').decode('utf-8', 'replace').startswith('local')
    except (OSError, AttributeError):
        return True


def _named_files(manifest_path: Path) -> List[Path]:
    """The state and replay chunks a checkpoint manifest names ([] when it cannot be read)."""
    try:
        manifest = _read(manifest_path)
        return [contained_path(manifest_path.parent, entry['path'])
                for entry in [manifest['state']] + list(manifest.get('replay_chunks') or [])]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def _keep_previous_generation(target: Path, manifests: Dict[str, bytes]) -> set:
    """Set the manifest in Drive aside as the previous generation; return what that generation needs.

    Only a verified older checkpoint is set aside; a retry of the same one keeps the generation already there.
    """
    kept = set()
    for relative, data in manifests.items():
        current = target/relative
        previous = current.with_name(PREVIOUS_MANIFEST)
        named = _named_files(current)
        if named and current.read_bytes() != data and all(path.is_file() for path in named):
            staging = _unique_staging(previous, 'partial')
            try:
                staging.write_bytes(current.read_bytes())
                staging.replace(previous)
            except BaseException:
                _remove_staging(staging)
                raise
        files = _named_files(previous)
        if files:
            kept.update(path.relative_to(target).as_posix() for path in [previous] + files)
    return kept


def _previous_marker(source: Path) -> Optional[Dict[str, int]]:
    """The marker of the previous generation of an in-progress copy when every file it names is intact, else None."""
    marker = {}
    for manifest in _resume_manifests(source):
        previous = manifest.with_name(PREVIOUS_MANIFEST)
        if not previous.is_file():
            previous = manifest
        try:
            record = _read(previous)
            for entry in [record['state']] + list(record.get('replay_chunks') or []):
                if _file_digest(contained_path(previous.parent, entry['path'])) != entry['sha256']:
                    return None
            marker[manifest.relative_to(source).as_posix()] = int(record['episode'])
        except (OSError, ValueError, KeyError, TypeError):
            return None
    return marker or None


def _series_cover_checkpoint(attempt: Path) -> bool:
    """Every segmented series holds at least the bytes its checkpoint recorded."""
    for manifest in _resume_manifests(attempt):
        output = manifest.parent.parent
        for name, entry in (_read(manifest).get('artifacts') or {}).items():
            if Path(name).name in SEGMENTED_NAMES:
                path = output/name
                if not path.is_file() and path.with_name(path.name + '.gz').is_file():
                    continue          # SPEC-015 D-M3-70: compressed after the checkpoint; the resume decompresses it
                if (not path.is_file() or path.stat().st_size < int(entry['size'])
                        or _tail_sha256(path, entry['size']) != entry['tail_sha256']):
                    return False
    return True


def _copy_inprogress_back(source: Path, target: Path) -> None:
    _copy_tree(source, target, ignore=_ignore_staging)
    _join_segments(target)
    for manifest in _resume_manifests(target):
        manifest.with_name(PREVIOUS_MANIFEST).unlink(missing_ok=True)


def _copy_previous_back(source: Path, target: Path) -> None:
    """The restored copy at its previous generation: the newest one never finished its upload."""
    _copy_tree(source, target, ignore=_ignore_staging)
    _join_segments(target, partial=True)
    for manifest in _resume_manifests(target):
        previous = manifest.with_name(PREVIOUS_MANIFEST)
        if previous.is_file():
            os.replace(previous, manifest)


# SPEC-018 D-18.36 (factura_v31, 2026-12-18): two MATD3 attempts reached Drive with the state and the whole replay of
# episode 4 and a step trace that ends two episodes earlier (the session was recycled; no complete version is left).
# The trace only feeds descriptive tables and figures of the training: never the learning, the KPIs or the selection.
# Such an attempt goes on from its last checkpoint. The resume counts the rows of the trace from its end (the warm-up
# precedes them), so each missing row keeps its place: it carries its step and agent, taken from the complete
# timeseries.csv, and every measurement empty, which the tables skip. series_gap.json declares them.
SERIES_GAP = 'series_gap.json'
_STEP_KEYS = ('algorithm', 'scenario', 'episode', 'episode_step', 'global_step', 'time_step')


class _SeriesGapError(OSError):
    """The missing part of a step trace cannot be told exactly; the copy is refused as before."""


def _fill_series_gap(output: Path, trace: Path, record: Dict[str, object]) -> Optional[Dict[str, object]]:
    """Give the missing rows of ``trace`` their place, without measurements; None when it lacks nothing."""
    artifacts = record['artifacts']
    entry = artifacts[trace.relative_to(output).as_posix()]
    recorded, size = int(entry['size']), trace.stat().st_size
    if size >= recorded:
        if _tail_sha256(trace, recorded) != entry['tail_sha256']:
            raise _SeriesGapError(f'{trace} differs from its checkpoint')
        return None
    series = trace.with_name('timeseries.csv')
    kept = artifacts.get(series.relative_to(output).as_posix())
    if not kept or not series.is_file() or _tail_sha256(series, kept['size']) != kept['tail_sha256']:
        raise _SeriesGapError(f'{series} does not cover the checkpoint')
    with open(series, 'rb') as stream:
        steps = list(csv.DictReader(io.StringIO(stream.read(int(kept['size'])).decode('utf-8'), newline='')))
    lines, end, recent = 0, 0, collections.deque(maxlen=4096)      # the whole lines, with where each one ends
    with open(trace, 'rb') as stream:
        header = stream.readline()
        end = len(header)
        for line in stream:
            if line.endswith(b'\n'):
                lines, end = lines + 1, end + len(line)
                recent.append((end, line))
    names = next(csv.reader([header.decode('utf-8')]), [])
    if not set(_STEP_KEYS + ('agent', 'agent_index')) <= set(names) or not steps or not lines:
        raise _SeriesGapError(f'{trace} has no usable header or rows')
    tail = [(stop, dict(zip(names, next(csv.reader([line.decode('utf-8')]))))) for stop, line in recent]

    def same_step(row, other):
        return all(row[key] == other[key] for key in _STEP_KEYS)
    agents = []
    for _, row in reversed(tail[:-1]):      # the agents of the last step that is surely whole
        if same_step(row, tail[-1][1]):
            continue
        if agents and not same_step(row, agents[0]):
            break
        agents.insert(0, row)
    partial = lines % len(agents) if agents else 0
    held = (lines - partial)//len(agents) if agents else 0
    if not agents or len(tail) <= partial or not 0 < held < len(steps) or not same_step(
            tail[-1 - partial][1], steps[held - 1]):
        raise _SeriesGapError(f'the rows of {trace} do not follow {series.name}')
    cut = tail[-1 - partial][0]
    newline = '\r\n' if header.endswith(b'\r\n') else '\n'
    staging = trace.with_name(trace.name + '.filled.tmp')
    try:
        shutil.copyfile(trace, staging)
        with open(staging, 'r+b') as stream:
            stream.truncate(cut)
        with open(staging, 'a', encoding='utf-8', newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=names, restval='', lineterminator=newline)
            for step in steps[held:]:
                shared = {key: step[key] for key in _STEP_KEYS}
                writer.writerows(dict(shared, agent=row['agent'], agent_index=row['agent_index']) for row in agents)
        os.replace(staging, trace)
    finally:
        staging.unlink(missing_ok=True)
    first, last = steps[held], steps[-1]
    return {'checkpoint_episode': int(record['episode']), 'recorded_bytes': recorded, 'kept_bytes': cut,
            'rows_with_measurements': held*len(agents), 'rows_without_measurements': (len(steps) - held)*len(agents),
            'first_missing': {key: first[key] for key in ('episode', 'episode_step', 'global_step')},
            'last_missing': {key: last[key] for key in ('episode', 'episode_step', 'global_step')}}


def _copy_with_series_gap(source: Path, target: Path) -> None:
    """The newest checkpoint with a step trace Drive holds only in part; what is missing is declared."""
    _copy_tree(source, target, ignore=_ignore_staging)
    _join_segments(target, partial=True)
    gaps = {}
    for manifest in _resume_manifests(target):
        manifest.with_name(PREVIOUS_MANIFEST).unlink(missing_ok=True)
        record, output = _read(manifest), manifest.parent.parent
        for name in record.get('artifacts') or {}:
            trace = output/name
            if trace.name not in SEGMENTED_NAMES or (
                    not trace.is_file() and trace.with_name(trace.name + '.gz').is_file()):
                continue
            gap = _fill_series_gap(output, trace, record)
            if gap:
                gaps[trace.relative_to(target).as_posix()] = gap
    if gaps:
        write_json_atomic(target/SERIES_GAP, {'schema_version': 1, 'decision': 'SPEC-018 D-18.36', 'series': gaps})


def _discard(path: Path) -> None:
    """Remove a Drive file nobody needs any more, emptied first: Drive keeps what is removed in its trash for 30
    days and the trash takes storage, so what stays there is an empty file (SPEC-018 D-18.35)."""
    try:
        with open(path, 'r+b') as stream:
            stream.truncate(0)
    except OSError:
        pass
    Path(path).unlink(missing_ok=True)


def _discard_tree(root: Path) -> None:
    for directory, _, names in os.walk(root, followlinks=False):
        for name in names:
            if not _is_link(Path(directory)/name):
                _discard(Path(directory)/name)
    shutil.rmtree(root)


# SPEC-018 D-18.35: an attempt that ended because the disk was full is reopened by run_stage (its failed decision moves
# to <attempt>/disk_full/). If that failed decision had already reached Drive, the copy is set aside, never deleted,
# once the in-progress copy of the reopened attempt is recorded.
REOPENED = 'disk_full'


def reopened(attempt: Path) -> bool:
    return (Path(attempt)/REOPENED).is_dir() and not (Path(attempt)/'completion.json').is_file()


def _retire_reopened(artifacts, drive, manifest, report):
    for relative in sorted(manifest['inprogress']):
        if not reopened(contained_path(artifacts, relative)):
            continue
        target = contained_path(drive, relative)
        try:
            if not target.is_dir() or _completed_successfully(target):
                continue
            for key in ('attempts', 'attempt_scopes', 'attempt_stats', 'pending_attempts'):
                manifest[key].pop(relative, None)
            _write_manifest(drive, manifest)
            aside = contained_path(drive, f'{REOPENED}/{relative}_{uuid.uuid4().hex[:8]}')
            aside.parent.mkdir(parents=True, exist_ok=True)
            target.rename(aside)
            report.setdefault('reopened', []).append(relative)
        except OSError:
            report['inprogress_retry'].append(relative)


# WP-BACK hallazgo 3: regenerable caches never travel to Drive with an in-progress attempt.
INPROGRESS_EXCLUDED = ('native_cache',)


def _sync_inprogress(artifacts, drive, manifest, report):
    """Copy each running attempt to Drive once per new episode checkpoint; release it once it finished.

    WP-BACK hallazgo 3 (2026-12-04): the copy is incremental and in place. Only files that are new or changed since
    the last copy (local size and mtime recorded in ``inprogress_files``) are written, each through a hidden
    temporary name, and ``native_cache`` is never copied. The checkpoint files the new manifest names (state and
    replay chunks, named per episode and never rewritten) are verified by sha256 on Drive before the new manifest
    replaces the previous one atomically; only then are the files the attempt no longer holds removed from Drive. At
    any instant the Drive copy is therefore a complete, verified checkpoint: the previous one or the new one. A
    copy that races the next checkpoint or meets a Drive error is retried at the next sync, without stopping the
    sync of the other attempts.
    """
    recorded = manifest['inprogress']
    report.update(inprogress_copied=[], inprogress_current=[], inprogress_retry=[], inprogress_released=[],
                  inprogress_conflicts=[])
    running = set()
    for attempt in inprogress_attempts(artifacts):
        relative = attempt.relative_to(artifacts).as_posix()
        running.add(relative)
        target = contained_path(drive, f'{INPROGRESS}/{relative}')
        try:
            marker = checkpoint_marker(attempt)
            # D-M3-23: 'current' also needs the Drive copy itself; a restore from a sibling copy recopies it.
            if recorded.get(relative) == marker and target.is_dir() and _same_checkpoint(attempt, target):
                report['inprogress_current'].append(relative)
                continue
            conflict = _inprogress_conflict(attempt, target, marker)
            if conflict:
                # Audit M4: another attempt's copy, or a Drive checkpoint ahead of this one; nothing is touched.
                report['inprogress_conflicts'].append(relative)
                report.setdefault('inprogress_conflict_reasons', {})[relative] = conflict
                continue
            files = _mirror_inprogress(attempt, target, manifest['inprogress_files'].get(relative) or {})
        except _CopyMismatch as mismatch:
            # Audit M7: the files whose sha256 failed on Drive lose their recorded stats, so the next sync copies
            # them again instead of trusting an unchanged local size and mtime.
            previous = dict(manifest['inprogress_files'].get(relative) or {})
            if any(previous.pop(name, None) is not None for name in mismatch.files):
                manifest['inprogress_files'][relative] = previous
                _write_manifest(drive, manifest)
            report['inprogress_retry'].append(relative)
            continue
        except (OSError, ValueError, KeyError, TypeError):
            report['inprogress_retry'].append(relative)
            continue
        recorded[relative] = marker
        manifest['inprogress_files'][relative] = files
        _write_manifest(drive, manifest)
        for sibling in _checkpoint_siblings(target):    # copies an earlier swap or a cut left behind
            _remove_staging(sibling)
        report['inprogress_copied'].append(relative)
    return running


def _same_checkpoint(attempt: Path, target: Path) -> bool:
    """Whether Drive holds these very manifests. SPEC-018 D-18.35: an attempt restored from its previous generation
    trains the same episode again, and its copy must replace the one that never finished its upload."""
    try:
        return all((target/path.relative_to(attempt)).read_bytes() == path.read_bytes()
                   for path in _resume_manifests(attempt))
    except OSError:
        return False


# SPEC-015 D-M3-39 (M4): attempt_id or a newer Drive marker is a conflict; nothing is deleted.
def _inprogress_conflict(attempt: Path, target: Path, marker: Dict[str, int]):
    """Why the Drive copy of an in-progress attempt must not be overwritten (None when it may)."""
    if not target.is_dir():
        return None

    def attempt_id(folder):
        try:
            return _read(folder/'attempt.json').get('attempt_id')
        except (OSError, ValueError):
            return None
    local, remote = attempt_id(attempt), attempt_id(target)
    if local and remote and local != remote:
        return f'attempt_id_differs:{remote}!={local}'
    try:
        remote_marker = checkpoint_marker(target)
    except (OSError, ValueError, KeyError, TypeError):
        return None                              # an unreadable Drive copy is replaced by a verified one
    ahead = sorted(key for key, episode in remote_marker.items() if episode > int(marker.get(key, -1)))
    if ahead and not verified_checkpoint(target):
        return None         # SPEC-018 D-18.35: its newest checkpoint never finished its upload; this one replaces it
    return f'drive_checkpoint_newer:{",".join(ahead)}' if ahead else None


def _copy_file_atomic(source: Path, target: Path) -> None:
    """Copy one file through a hidden temporary sibling and rename it over ``target`` (no digest: the checkpoint
    files are verified by sha256 against their manifest before it is published)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = _unique_staging(target, 'partial')
    try:
        shutil.copy2(source, staging)
        staging.replace(target)
    except BaseException:
        _remove_staging(staging)
        raise


def _mirror_inprogress(attempt: Path, target: Path, previous: Dict[str, list]) -> Dict[str, list]:
    """Bring ``target`` to the attempt's current checkpoint incrementally; return the recorded file stats."""
    manifests = {path.relative_to(attempt).as_posix(): path.read_bytes() for path in _resume_manifests(attempt)}
    if not manifests:
        raise ValueError('no episode checkpoint')
    target.mkdir(parents=True, exist_ok=True)
    stats, present = {}, set(manifests)
    # SPEC-018 D-18.35: the step trace travels in segments, up to the bytes the checkpoint recorded.
    segmented = _segmented_files(attempt, manifests)
    for relative, entry in segmented.items():
        folder = (target/relative).with_name(Path(relative).name + SEGMENTS_SUFFIX)
        for file in _mirror_segments(attempt/relative, folder, entry['size'], entry['tail_sha256']):
            present.add(file.relative_to(target).as_posix())
    for file in _walk_files(attempt, exclude_root=INPROGRESS_EXCLUDED, skip_tmp=True):
        relative = file.relative_to(attempt).as_posix()
        if relative in manifests or relative in segmented:
            continue                      # published last, below; or already in segments
        try:
            info = file.stat()
        except FileNotFoundError:
            continue                      # rotated away while walked
        present.add(relative)
        key = [info.st_size, info.st_mtime_ns]
        destination = target/relative
        if previous.get(relative) == key and destination.is_file() and destination.stat().st_size == info.st_size:
            stats[relative] = key
            continue
        try:
            _copy_file_atomic(file, destination)
            after = file.stat()
        except FileNotFoundError:
            present.discard(relative)
            continue
        if [after.st_size, after.st_mtime_ns] == key:
            stats[relative] = key         # a file written during its copy is copied again at the next sync
    # The checkpoint the manifests name must be on Drive, byte for byte, before they are published.
    failed = []
    for relative, data in manifests.items():
        manifest = json.loads(data.decode('utf-8'))
        root = (target/relative).parent
        for entry in [manifest['state']] + list(manifest.get('replay_chunks') or []):
            named = contained_path(root, entry['path'])
            if not named.is_file() or _file_digest(named) != entry['sha256']:
                failed.append(named.relative_to(target).as_posix())
    if failed:
        raise _CopyMismatch(*manifests, files=failed)
    kept = _keep_previous_generation(target, manifests)
    for relative, data in manifests.items():
        destination = target/relative
        staging = _unique_staging(destination, 'partial')
        try:
            staging.write_bytes(data)
            staging.replace(destination)
        except BaseException:
            _remove_staging(staging)
            raise
    # Only now are the files the attempt no longer holds (an earlier episode's state and chunks) removed, and any
    # staging leftover of a cut copy nested inside the attempt (low finding of the audit).
    # SPEC-018 D-18.35: the previous generation stays, and nothing older leaves until that generation is uploaded.
    if all(_uploaded(target/relative) for relative in kept):
        for file in list(_walk_files(target)):
            if file.relative_to(target).as_posix() not in present | kept:
                _discard(file)
    for leftover in _nested_staging(target):
        _remove_staging(leftover)
    return stats


# SPEC-015 D-M3-39: nested .partial_* staging is cleaned.
def _nested_staging(root: Path) -> List[Path]:
    found = []
    for directory, dirs, names in os.walk(root, followlinks=False):
        base = Path(directory)
        for name in list(dirs):
            if is_staging_name(name):
                found.append(base/name)
                dirs.remove(name)
        found += [base/name for name in names if is_staging_name(name)]
    return found


def _release_inprogress(artifacts, drive, manifest, report, running):
    recorded = manifest['inprogress']
    for relative in sorted(set(recorded) - running):
        # SPEC-015 D-M3-21: only a verified completion releases the Drive checkpoint. A failed decision keeps
        # it, so an attempt that ended badly can still be inspected and, if its end was an interruption,
        # continued; on 2026-12-01 a release erased the episode-4 checkpoints of three OOM-killed attempts.
        # D-M3-23: the in-progress copies now go first, so the release also waits until the finished copy of
        # the attempt is recorded in Drive.
        if _completed_successfully(contained_path(artifacts, relative)) and relative in manifest['attempts']:
            target = contained_path(drive, f'{INPROGRESS}/{relative}')
            finished = contained_path(drive, relative)
            if finished.is_dir() and not all(_uploaded(file) for file in _walk_files(finished)):
                continue          # SPEC-018 D-18.35: the finished copy is still waiting for its upload
            try:
                if target.exists():
                    _discard_tree(target)
            except OSError:
                report['inprogress_retry'].append(relative)
                continue
            for sibling in _checkpoint_siblings(target):
                _remove_staging(sibling)
            del recorded[relative]
            _write_manifest(drive, manifest)
            report['inprogress_released'].append(relative)


def _checkpoint_siblings(target: Path) -> List[Path]:
    """Hidden '.old_'/'.partial_' copies of one in-progress attempt that a cut may have left in Drive."""
    pattern = re.compile(r'\.(old|partial)_' + re.escape(target.name) + r'_[0-9a-f]{32}')
    try:
        return sorted(entry for entry in target.parent.iterdir()
                      if pattern.fullmatch(entry.name) and entry.is_dir() and not _is_link(entry))
    except FileNotFoundError:
        return []


def _marker_at_least(marker: Dict[str, int], recorded: Dict[str, int]) -> bool:
    return all(key in marker and int(marker[key]) >= int(episode) for key, episode in recorded.items())


def _best_inprogress_source(source: Path, recorded: Dict[str, int]):
    """The verified copy with the newest checkpoint that is not older than the recorded one (D-M3-23 C2/P4).

    The main copy first; else a hidden sibling a cut between the two renames of the swap left behind.
    Returns ``(path, marker)`` or ``(None, None)``.
    """
    best = None
    for rank, candidate in enumerate([source] + _checkpoint_siblings(source)):
        if not candidate.is_dir() or not verified_checkpoint(candidate):
            continue
        marker = checkpoint_marker(candidate)
        if not _marker_at_least(marker, recorded):
            continue
        key = (sum(marker.values()), -rank)
        if best is None or key > best[0]:
            best = (key, candidate, marker)
    return (best[1], best[2]) if best else (None, None)


def _duration(seconds: float) -> str:
    minutes = int(round(seconds / 60))
    if minutes < 1:
        return 'menos de 1 min'
    return f'{minutes} min' if minutes < 60 else f'{minutes // 60} h {minutes % 60:02d} min'


class _Progress:
    """One line on stderr when a phase of the restore starts, every PROGRESS_SECONDS, and when it ends (D-18.43)."""

    def __init__(self, label: str, total: int):
        self.label, self.total, self.done = label, total, 0
        self._guard, self._stop, self._thread = threading.Lock(), threading.Event(), None

    def step(self) -> None:
        with self._guard:
            self.done += 1

    def line(self) -> str:
        elapsed = time.monotonic() - self._began
        text = (f'[restauración] {self.label}: {self.done} de {self.total} · leídos de Drive '
                f'{_ACTIVITY.files - self._files} archivos y {(_ACTIVITY.bytes - self._bytes) / 2**30:.1f} GiB · '
                f'{_duration(elapsed)}')
        if RESTORE_WORKERS <= self.done < self.total:
            text += f' · faltan unos {_duration(elapsed / self.done * (self.total - self.done))} a este ritmo'
        return text

    def _print(self) -> None:
        print(self.line(), file=sys.stderr, flush=True)

    def _beat(self) -> None:
        while not self._stop.wait(PROGRESS_SECONDS):
            self._print()

    def __enter__(self):
        self._began, self._files, self._bytes = time.monotonic(), _ACTIVITY.files, _ACTIVITY.bytes
        if self.total:
            self._print()
            self._thread = threading.Thread(target=self._beat, daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *error):
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
            self._print()


def _parallel(work, items, label: str):
    """``work(item)`` for every item, by RESTORE_WORKERS threads; the results come back in the order of ``items``.

    SPEC-018 D-18.37: each item is a separate attempt folder (its own Drive source, staging sibling and target), so
    the copies never share a path; the caller merges the results into the report in its usual sorted order.
    """
    items = list(items)
    with _Progress(label, len(items)) as progress:
        def counted(item):
            try:
                return work(item)
            finally:
                progress.step()
        if len(items) < 2 or RESTORE_WORKERS < 2:
            return [counted(item) for item in items]
        with ThreadPoolExecutor(max_workers=min(RESTORE_WORKERS, len(items))) as pool:
            return list(pool.map(counted, items))


def _restore_inprogress(drive, artifacts, manifest, report):
    """Bring back the attempts that were running when the session ended, at their last verified checkpoint."""
    report.update(restored_inprogress=[], inprogress_kept_local=[])
    pending = []
    for relative, marker in sorted(manifest['inprogress'].items()):
        if relative in manifest['attempts']:
            continue                           # its finished copy is the one that counts
        try:
            paths = contained_path(drive, f'{INPROGRESS}/{relative}'), contained_path(artifacts, relative)
        except (OSError, ValueError) as exc:
            report['rejected'][relative] = [f'untrusted_inprogress_copy:{type(exc).__name__}']
            continue
        pending.append((relative, marker, paths))
    for partial in _parallel(lambda item: _restore_one_inprogress(*item), pending, 'intentos cortados'):
        for key, value in partial.items():
            if key == 'rejected':
                report['rejected'].update(value)
            else:
                report.setdefault(key, []).extend(value)


def _restore_one_inprogress(relative, marker, paths):
    """The restore of one in-progress attempt, as a partial report (SPEC-018 D-18.37: run by _parallel).

    ``paths`` (Drive source, local target) were contained by the caller before the threads start: a path is never
    resolved while another thread creates the folders beside it.
    """
    report = {'rejected': {}, 'restored_inprogress': [], 'inprogress_kept_local': []}
    try:
        source, target = paths
        # D-M3-23 (C2, P4): a verified copy newer than the manifest (a cut before its write) is accepted,
        # and a cut between the two renames of the swap leaves a verified hidden sibling to fall back to.
        main, candidates = source, []
        source, marker = _best_inprogress_source(source, marker)
        if source is not None:
            candidates.append((source, marker, _copy_inprogress_back))
        # SPEC-018 D-18.35: when the newest checkpoint never finished its upload, the one before it is used.
        before = _previous_marker(main) if main.is_dir() else None
        if before and before != marker:
            candidates.append((main, before, _copy_previous_back))
        # SPEC-018 D-18.36: last of all, the newest checkpoint with the part of its step trace that Drive holds.
        if source is not None:
            candidates.append((source, marker, _copy_with_series_gap))
        if not candidates:
            report['rejected'][relative] = ['inprogress_checkpoint_unverified']
            return report
        # WP-BACK hallazgo 1: a local attempt whose child already wrote verified evidence is final (the
        # relaunch completes it); an older Drive checkpoint never replaces it.
        if target.exists() and ((target/'completion.json').is_file() or _verified_evidence(target) or (
                verified_checkpoint(target)
                and max(checkpoint_marker(target).values()) >= max(candidates[0][1].values()))):
            report['inprogress_kept_local'].append(relative)
            return report
        # factura_v19 (2026-12-02): a Drive read error in the middle of this copy left a half-copied
        # 'try_01.restoring_<hex>' that later failed the treatment. The copy is retried and never left behind.
        staging = None
        for rank, (source, marker, copy_back) in enumerate(candidates):
            try:
                staging = _copy_verified(
                    copy_back, source, target, 'restoring',
                    lambda copied: (verified_checkpoint(copied) and checkpoint_marker(copied) == marker
                                    and (copy_back is _copy_with_series_gap
                                         or _series_cover_checkpoint(copied))))
                break
            except (OSError, ValueError) as exc:
                # A Drive that cannot be read (an errno) says nothing about what the copy holds: no gap is declared.
                unread = isinstance(exc, OSError) and exc.errno is not None
                if rank + 1 == len(candidates) or (
                        unread and candidates[rank + 1][2] is _copy_with_series_gap):
                    if isinstance(exc, OSError):
                        raise
                    report['rejected'][relative] = ['inprogress_local_copy_unverified']
        if staging is None:
            return report
        if target.exists() and verified_checkpoint(target) and (
                max(checkpoint_marker(target).values()) >= max(marker.values())):
            _remove_staging(staging)          # the previous generation never replaces an equal or newer local one
            report['inprogress_kept_local'].append(relative)
            return report
        if target.exists():
            shutil.rmtree(target)
        staging.rename(target)
        report['restored_inprogress'].append(relative)
        if copy_back is _copy_previous_back:
            report.setdefault('restored_previous_checkpoint', []).append(relative)
        if copy_back is _copy_with_series_gap and (target/SERIES_GAP).is_file():
            report.setdefault('restored_with_series_gap', []).append(relative)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report['rejected'][relative] = [f'untrusted_inprogress_copy:{type(exc).__name__}']
    return report


def _verified_evidence(attempt: Path) -> bool:
    from uc3m.application.training.checkpoint_release import verified_evidence
    return verified_evidence(attempt)


def _quarantine_rejected(artifacts, report) -> None:
    """D-M3-23 (C1): reserve the attempt number of every rejected Drive entry with no local folder.

    Such an entry stays in Drive for diagnosis; with its number reserved no new attempt reuses it, so the next
    sync neither replaces its in-progress copy nor conflicts with its finished copy. A rejected entry that is
    not an attempt path, or beside a local folder of the same name, is not quarantined.
    """
    from uc3m.application.training.fresh_policy import reserve_attempts
    report['quarantined'] = []
    reserved = {}
    for relative, reasons in sorted(report['rejected'].items()):
        try:
            target = contained_path(artifacts, relative)
        except ValueError:
            continue
        if re.fullmatch(r'try_\d+', target.name) and not os.path.lexists(target):
            reserved[relative] = reasons
    if reserved:
        reserve_attempts(artifacts, reserved)
        report['quarantined'] = sorted(reserved)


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


# SPEC-018 D-18.44: measured on Drive on 2026-12-29, the restore of factura_v31 read about 219 GiB, of which 172 GiB were
# the files D-18.41 leaves in Drive (step traces, per-episode models, CSV caches), read only to rebuild the digest of the
# whole attempt. A completed attempt whose Drive copy still has the names and sizes recorded when it was verified byte by
# byte is now restored reading only the files it copies. These are verified byte by byte: against the digest ``kept``
# recorded with the attempt, or, for an attempt recorded before D-18.44, against the bytes read from Drive, and ``kept``
# is recorded then. The Drive-only files are verified whole by the read-only mirror of the thesis, which is what reads
# them. Any difference falls back to the full check of every byte.
def _restore_kept(artifacts, campaign_id, trust, manifest, relative, source, target, drive_only):
    """The outcome of ``_restore_one_finished`` reading only the copied files; None when the full check is needed."""
    recorded = manifest['attempt_stats'].get(relative)
    if not isinstance(recorded, dict) or not recorded.get('drive') or recorded['drive'] != _drive_fingerprint(source):
        return None
    kept = recorded.get('kept')
    if target.exists():
        if not target.is_dir() or _kept_digest(target, drive_only) != (kept or _kept_digest(source, drive_only)):
            return None
        reasons = trust(artifacts, campaign_id, target)
        return ('rejected', list(reasons)) if reasons else ('present', None)
    hashes: Dict[Path, str] = {}

    def copy(origin, staged):
        hashes.clear()
        tree = _copy_tree if kept else (lambda *args, **named: _copy_tree(*args, hashes=hashes, **named))
        _copy_training(origin, staged, drive_only, tree)

    def verify(copied):
        if kept:
            return _kept_digest(copied, drive_only) == kept
        return all(_file_digest(file) == digest for file, digest in hashes.items())
    try:
        staging = _copy_verified(copy, source, target, 'restoring', verify, tries=1)
    except (OSError, ValueError):
        return None
    reasons = trust(artifacts, campaign_id, staging)
    if reasons:
        _remove_staging(staging)
        return 'rejected', list(reasons)
    stats = {'kept': kept or _kept_digest(staging, drive_only)}
    staging.rename(target)
    stats.update(local=_stat_fingerprint(target, with_mtime=True), drive=recorded['drive'], **_root_stats(target, source))
    return 'restored_complete', stats


def _restore_one_finished(artifacts, campaign_id, trust, manifest, relative, digest, source, target):
    """The restore of one recorded attempt: ``(report key, reasons or stats)`` (SPEC-018 D-18.37: run by _parallel).

    The Drive copy is read once. The local staging copy is verified against the digest that the manifest records,
    which is the same proof the earlier digest of the Drive copy gave; only when that copy never verifies is the
    Drive copy hashed, to tell a changed Drive copy (``drive_copy_digest_mismatch``) from a bad local copy. An
    attempt already present locally keeps the full check of both sides. ``source`` and ``target`` were contained by
    the caller before the threads start.
    """
    try:
        if reopened(target):
            return 'present', None   # SPEC-018 D-18.35: it continues here; the next sync sets it aside
        if not source.is_dir():
            return 'rejected', ['drive_copy_digest_mismatch']
        scoped = manifest['attempt_scopes'].get(relative) == 'training_v1'
        # SPEC-018 D-18.41: a completed attempt is restored without the files that stay only in Drive.
        drive_only = drive_only_rule(source) if scoped else None
        if drive_only is not None:
            outcome = _restore_kept(artifacts, campaign_id, trust, manifest, relative, source, target, drive_only)
            if outcome is not None:
                return outcome
        if target.exists():
            if drive_only is not None and target.is_dir():
                local, remote = _combined_digests(target, source, drive_only, with_drive=True)
            else:
                remote = _snapshot_digest(source, manifest, relative)
                local = _snapshot_digest(target, manifest, relative) if target.is_dir() else None
            if remote != digest:
                return 'rejected', ['drive_copy_digest_mismatch']
            if local != digest:
                return 'conflicts', None
            complete = _read(target/'completion.json').get('training_complete') is True
            reasons = trust(artifacts, campaign_id, target) if complete else []
            return ('rejected', list(reasons)) if reasons else ('present', None)
        if drive_only is not None:
            copy = lambda origin, staged: _copy_training(origin, staged, drive_only, _copy_tree)   # noqa: E731
            verify = lambda copied: _combined_digests(copied, source, drive_only)[0] == digest   # noqa: E731
        else:
            copy = (lambda origin, staged: _copy_training(origin, staged, None, _copy_tree)) if scoped else _copy_tree
            verify = lambda copied: _snapshot_digest(copied, manifest, relative) == digest   # noqa: E731
        try:
            staging = _copy_verified(copy, source, target, 'restoring', verify, tries=1)
        except OSError:
            staging = None              # a transient Drive error: the copy is retried below as before
        except ValueError:
            if _snapshot_digest(source, manifest, relative) != digest:
                return 'rejected', ['drive_copy_digest_mismatch']   # a changed Drive copy is never copied again
            staging = None
        if staging is None:
            try:
                staging = _copy_verified(copy, source, target, 'restoring', verify, tries=max(1, COPY_TRIES - 1))
            except ValueError:
                changed = _snapshot_digest(source, manifest, relative) != digest
                return 'rejected', ['drive_copy_digest_mismatch' if changed else 'local_copy_digest_mismatch']
        complete = _read(staging/'completion.json').get('training_complete') is True
        reasons = trust(artifacts, campaign_id, staging) if complete else []
        if reasons:
            _remove_staging(staging)   # a local copy of the Drive evidence, which stays in Drive
            return 'rejected', list(reasons)
        staging.rename(target)
        stats = None
        if scoped:
            # D-M3-23 (C3): both sides were just verified byte by byte; the next sync compares stats only.
            stats = {'local': _stat_fingerprint(target, with_mtime=True),
                     'drive': _stat_fingerprint(source, with_mtime=False), **_root_stats(target, source)}
            if drive_only is not None:
                stats['kept'] = _kept_digest(target, drive_only)
        return ('restored_complete' if complete else 'restored_failed'), stats
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return 'rejected', [f'untrusted_copy:{type(exc).__name__}']


def _restore_post_file(digest, paths) -> Optional[str]:
    """The restore of one evaluation or analysis file: the report list it goes to, None when already present."""
    if paths is None:
        return 'conflicts'
    source, target = paths
    try:
        if not source.is_file():
            return 'conflicts'
        if target.exists():
            same = target.is_file() and _file_digest(target) == digest and _file_digest(source) == digest
            return None if same else 'conflicts'
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = _copy_verified(shutil.copy2, source, target, 'restoring',
                                 lambda copied: _file_digest(copied) == digest)
        staging.rename(target)
        _ACTIVITY.add(target.stat().st_size)
        return 'files'
    except (OSError, ValueError, TypeError):
        return 'conflicts'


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
                if _is_stage_log(relative):
                    # WP-BACK hallazgo 13: a stage log rewritten on every launch (GPU peak, launch history, owner
                    # authorizations) is a record, not an input; a Drive copy whose bytes changed is skipped and
                    # reported instead of voiding the restore of every attempt.
                    report.setdefault('stage_log_skipped', []).append(relative)
                    continue
                report['conflicts'].append(relative)
            elif not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    staging = _copy_verified(shutil.copy2, source, target, 'restoring',
                                             lambda copied: _file_digest(copied) == digest)
                except ValueError:
                    report.setdefault('stage_log_skipped', []).append(relative) if _is_stage_log(relative) \
                        else report['conflicts'].append(relative)
                    continue
                staging.rename(target)
                report['files'].append(relative)
            elif not target.is_file() or _file_digest(target) != digest:
                report['kept_local' if _is_stage_log(relative) else 'conflicts'].append(relative)
        except (OSError, ValueError, TypeError):
            report.setdefault('stage_log_skipped', []).append(relative) if _is_stage_log(relative) \
                else report['conflicts'].append(relative)
    if report['conflicts']:
        return report
    stats_changed = False
    items, outcomes = [], {}
    for relative, digest in sorted(manifest['attempts'].items()):
        try:
            items.append((relative, digest, contained_path(drive, relative), contained_path(artifacts, relative)))
        except (OSError, ValueError) as exc:
            outcomes[relative] = ('rejected', [f'untrusted_copy:{type(exc).__name__}'])
    outcomes.update(zip((item[0] for item in items), _parallel(
        lambda item: _restore_one_finished(artifacts, campaign_id, trust, manifest, *item), items,
        'intentos terminados')))
    for relative in sorted(outcomes):
        key, value = outcomes[relative]
        if key == 'rejected':
            report['rejected'][relative] = value
        else:
            report[key].append(relative)
        if key in ('restored_complete', 'restored_failed') and value is not None:
            manifest['attempt_stats'][relative] = value
            stats_changed = True
    if stats_changed:
        _write_manifest(drive, manifest)
    _restore_inprogress(drive, artifacts, manifest, report)
    _quarantine_rejected(artifacts, report)
    if report['conflicts'] or set(report['rejected']) - set(report['quarantined']):
        return report
    pending = []
    for relative, digest in sorted(manifest['post_files'].items()):
        if any(relative.startswith(rejected + '/') for rejected in report['rejected']):
            report.setdefault('post_files_skipped', []).append(relative)   # evaluation of a quarantined attempt
            continue
        paths = None                    # refused: a conflict, reported below in the order of the manifest
        try:
            if relative.split('/')[0] == 'analysis' or any(
                    relative.startswith(attempt+'/evaluation/') for attempt in manifest['attempts']):
                paths = contained_path(drive, relative), contained_path(artifacts, relative)
        except (OSError, ValueError, TypeError):
            pass
        pending.append((relative, digest, paths))
    # D-18.43: several evaluation files at once; each Drive file is read once and its local copy is the one verified.
    for (relative, _, _), key in zip(pending, _parallel(lambda item: _restore_post_file(*item[1:]), pending,
                                                        'archivos de evaluación')):
        if key:
            report[key].append(relative)
    return report


# SPEC-018 D-18.17: read-only mirror of a campaign's Drive folder for the thesis results (tools/thesis/campaign_results.py).
# Unlike the restore it takes no lock in Drive, never rewrites drive_sync_manifest.json and writes nothing in Drive:
# the PC can mirror while Colab trains. Everything is copied into a hidden local staging sibling and published only
# after its sha256 (files) or snapshot digest (attempts) equals the one the Drive manifest records.
MIRROR_RECORD = 'drive_mirror_record.json'


def _file_stamp(path: Path, *, with_mtime: bool) -> str:
    info = Path(path).stat()
    return f'{info.st_size}:{info.st_mtime_ns}' if with_mtime else str(info.st_size)


def _inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def mirror_campaign_readonly(drive_campaign_root: Path, mirror_root: Path, *, deep: bool = False,
                             sleep=None) -> Dict[str, object]:
    """Copy the verified outputs of one campaign from Drive into ``mirror_root`` without writing in Drive.

    ``drive_campaign_root`` is ``<base>/<alias>/<campaign_id>/outputs`` (tools/colab/colab_session.drive_root);
    ``mirror_root`` is the local destination (outputs/drive_mirror/<alias>/<campaign_id>). Copied: the campaign
    and stage files (``files``), the finished attempts (``attempts``) and their evaluations and the analyses
    (``post_files``) of the Drive manifest. In-progress attempts and retained checkpoints are not results and
    are not mirrored. Idempotent: an entry already mirrored with the recorded digest and unchanged sizes/mtimes
    on both sides is not read again (``deep`` re-reads every byte). A campaign or stage file whose Drive digest
    changed replaces the mirror copy (Drive is the record of a running campaign); a finished attempt, an
    evaluation or an analysis that differs locally is immutable evidence and is reported in ``conflicts``,
    never overwritten. Status: ``complete`` when every entry is mirrored and verified, ``incomplete`` otherwise,
    ``refused`` when the Drive manifest is missing or unreadable or the mirror belongs to another campaign.
    """
    drive, mirror = Path(drive_campaign_root), Path(mirror_root)
    if _inside(mirror, drive) or _inside(drive, mirror):
        raise ValueError('the mirror and the Drive campaign folder must not contain each other')
    report = {'decision': 'D-18.17', 'status': 'refused', 'campaign_id': None, 'copied': [], 'updated': [],
              'unchanged': [], 'drive_mismatch': [], 'conflicts': [], 'skipped': [], 'stage_log_skipped': [],
              'errors': {}, 'inprogress_not_mirrored': 0}
    source_manifest = drive/MANIFEST
    try:
        raw = source_manifest.read_bytes()      # read once: Colab replaces it atomically, never in place
        manifest = json.loads(raw.decode('utf-8-sig'))
        if not isinstance(manifest, dict):
            raise ValueError('expected mapping')
        for key in ('files', 'pending_files', 'attempts', 'attempt_scopes', 'post_files', 'inprogress'):
            manifest.setdefault(key, {})
            if not isinstance(manifest[key], dict):
                raise ValueError(f'invalid Drive manifest {key}')
    except (OSError, ValueError) as exc:
        report['reason'] = f'{MANIFEST} missing or unreadable in {drive}: {type(exc).__name__}: {exc}'
        return report
    campaign_id = manifest.get('campaign_id')
    report['campaign_id'] = campaign_id
    local_campaign = mirror/'campaign_manifest.json'
    try:
        if local_campaign.is_file() and _read(local_campaign).get('campaign_id') != campaign_id:
            report['reason'] = 'the mirror holds another campaign'
            return report
    except (OSError, ValueError) as exc:
        report['reason'] = f'unreadable mirror campaign manifest: {exc}'
        return report
    mirror.mkdir(parents=True, exist_ok=True)
    record_path = mirror/MIRROR_RECORD
    try:
        previous = (_read(record_path).get('entries') or {}) if record_path.is_file() else {}
    except (OSError, ValueError):
        previous = {}
    entries: Dict[str, dict] = {}
    report['inprogress_not_mirrored'] = len(manifest['inprogress'])

    def remembered(relative, digest, source, target, stamp):
        old = previous.get(relative)
        if deep or not isinstance(old, dict) or old.get('digest') != digest or not target.exists():
            return False
        return old.get('local') == stamp(target, True) and old.get('drive') == stamp(source, False)

    def file_stamp(path, local):
        return _file_stamp(path, with_mtime=local)

    def tree_stamp(path, local):
        return _stat_fingerprint(path, with_mtime=local)

    def note(relative, digest, source, target, stamp):
        entries[relative] = {'digest': digest, 'local': stamp(target, True), 'drive': stamp(source, False)}

    def mirror_file(relative, digest, *, mutable):
        source, target = contained_path(drive, relative), contained_path(mirror, relative)
        if remembered(relative, digest, source, target, file_stamp):
            entries[relative] = previous[relative]
            report['unchanged'].append(relative)
            return True
        if not source.is_file() or _file_digest(source) != digest:
            report['stage_log_skipped' if _is_stage_log(relative) else 'drive_mismatch'].append(relative)
            return False
        if target.exists():
            if target.is_file() and _file_digest(target) == digest:
                note(relative, digest, source, target, file_stamp)
                report['unchanged'].append(relative)
                return True
            if not mutable or not target.is_file():
                report['conflicts'].append(relative)
                return False
        staging = _copy_verified(shutil.copy2, source, target, 'restoring',
                                 lambda copied: _file_digest(copied) == digest, sleep=sleep)
        existed = target.exists()
        os.replace(staging, target)
        note(relative, digest, source, target, file_stamp)
        report['updated' if existed else 'copied'].append(relative)
        return True

    for relative, digest in sorted(manifest['files'].items()):
        try:
            source = contained_path(drive, relative)
            pending = manifest['pending_files'].get(relative)
            if pending and source.is_file() and _file_digest(source) == pending:
                digest = pending
            mirror_file(relative, digest, mutable=True)
        except (OSError, ValueError, TypeError) as exc:
            report['errors'][relative] = f'{type(exc).__name__}: {exc}'
    mirrored_attempts, failed_attempts = set(), set()
    for relative, digest in sorted(manifest['attempts'].items()):
        try:
            source, target = contained_path(drive, relative), contained_path(mirror, relative)
            training = manifest['attempt_scopes'].get(relative) == 'training_v1'
            if training and remembered(relative, digest, source, target, tree_stamp):
                entries[relative] = previous[relative]
                report['unchanged'].append(relative)
                mirrored_attempts.add(relative)
                continue
            if not source.is_dir() or _snapshot_digest(source, manifest, relative) != digest:
                report['drive_mismatch'].append(relative)
                failed_attempts.add(relative)
                continue
            if target.exists():
                if target.is_dir() and _snapshot_digest(target, manifest, relative) == digest:
                    note(relative, digest, source, target, tree_stamp)
                    report['unchanged'].append(relative)
                    mirrored_attempts.add(relative)
                else:
                    report['conflicts'].append(relative)
                    failed_attempts.add(relative)
                continue
            copy = _copy_training if training else shutil.copytree
            staging = _copy_verified(copy, source, target, 'restoring',
                                     lambda copied: _snapshot_digest(copied, manifest, relative) == digest,
                                     sleep=sleep)
            staging.rename(target)
            note(relative, digest, source, target, tree_stamp)
            report['copied'].append(relative)
            mirrored_attempts.add(relative)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            report['errors'][relative] = f'{type(exc).__name__}: {exc}'
            failed_attempts.add(relative)
    for relative, digest in sorted(manifest['post_files'].items()):
        try:
            owner = next((a for a in manifest['attempts'] if relative.startswith(a + '/evaluation/')), None)
            if relative.split('/')[0] != 'analysis' and owner is None:
                report['skipped'].append(relative)
                report['errors'][relative] = 'postprocessing path outside declared artifacts'
                continue
            if owner is not None and owner not in mirrored_attempts:
                report['skipped'].append(relative)    # the evaluation of an attempt that was not mirrored
                continue
            mirror_file(relative, digest, mutable=False)
        except (OSError, ValueError, TypeError) as exc:
            report['errors'][relative] = f'{type(exc).__name__}: {exc}'
    complete = not (report['drive_mismatch'] or report['conflicts'] or report['skipped'] or report['errors'])
    report['status'] = 'complete' if complete else 'incomplete'
    copy_of_manifest = mirror/(MANIFEST + '.tmp')     # the exact bytes read, for provenance
    copy_of_manifest.write_bytes(raw)
    os.replace(copy_of_manifest, mirror/MANIFEST)
    write_json_atomic(record_path, {
        'decision': 'D-18.17', 'source': str(drive), 'campaign_id': campaign_id,
        'drive_manifest_sha256': hashlib.sha256(raw).hexdigest(), 'status': report['status'],
        'mirrored_at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'entries': entries,
        'counts': {key: len(report[key]) for key in ('copied', 'updated', 'unchanged', 'drive_mismatch',
                                                     'conflicts', 'skipped')}})
    return report


# SPEC-018 D-18.22 (owner 2026-12-06): the tutorial writes the figures (section 8 and figures/datos), the software
# gate reports and the final delivery beside outputs/, in <alias>/<campaign_id>/{figures,gates,delivery}; they are
# not in the Drive manifest, so mirror_campaign_readonly never brought them to the PC where the chapters are written.
CAMPAIGN_FOLDERS = ('figures', 'gates', 'delivery')
CAMPAIGN_FOLDERS_DIR = 'campaign_folders'


def mirror_campaign_folders(drive_campaign_root: Path, mirror_root: Path) -> Dict[str, object]:
    """Copy ``figures/``, ``gates/`` and ``delivery/`` of the campaign from Drive to ``<mirror>/campaign_folders``.

    ``drive_campaign_root`` is the same ``<base>/<alias>/<campaign_id>/outputs`` given to mirror_campaign_readonly;
    the folders are its siblings. Read-only on Drive. These are figures and reports the tutorial redraws, not
    evidence: a file is copied when it is missing locally or its size or modification time differs, and a newer
    Drive copy replaces the local one. Files under a ``.tmp`` name (a copy Colab has not finished) are skipped.
    """
    drive_campaign = Path(drive_campaign_root).parent
    target_root = Path(mirror_root)/CAMPAIGN_FOLDERS_DIR
    if _inside(target_root, drive_campaign) or _inside(drive_campaign, target_root):
        raise ValueError('the mirror and the Drive campaign folder must not contain each other')
    report = {'decision': 'D-18.22', 'copied': [], 'unchanged': 0, 'absent': [], 'errors': {}}
    for folder in CAMPAIGN_FOLDERS:
        source_root = drive_campaign/folder
        if not source_root.is_dir():
            report['absent'].append(folder)
            continue
        try:
            sources = list(_walk_files(source_root, skip_tmp=True))
        except (OSError, ValueError) as exc:
            report['errors'][folder] = f'{type(exc).__name__}: {exc}'
            continue
        for source in sources:
            relative = f'{folder}/{source.relative_to(source_root).as_posix()}'
            try:
                target = contained_path(target_root, relative)
                info = source.stat()
                if target.is_file():
                    local = target.stat()
                    if local.st_size == info.st_size and int(local.st_mtime) == int(info.st_mtime):
                        report['unchanged'] += 1
                        continue
                _copy_file_atomic(source, target)      # copy2: the local copy keeps the Drive modification time
                report['copied'].append(relative)
            except (OSError, ValueError) as exc:
                report['errors'][relative] = f'{type(exc).__name__}: {exc}'
    report['status'] = 'incomplete' if report['errors'] else 'complete'
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--artifacts', type=Path, required=True)
    parser.add_argument('--drive', type=Path, required=True)
    parser.add_argument('--campaign-id')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('--sync', action='store_true')
    action.add_argument('--restore', action='store_true')
    parser.add_argument('--deep', action='store_true', help='compare every file of the finished attempts (final copy)')
    parser.add_argument('--lock-wait-seconds', type=float, default=0.0,
                        help='wait up to this long for another sync holding the Drive lock (final copy)')
    args = parser.parse_args(argv)
    if args.restore and not args.campaign_id:
        parser.error('--restore needs --campaign-id')
    try:
        result = (restore_finished_attempts(args.drive, args.artifacts, args.campaign_id) if args.restore
                  else sync_finished_attempts(args.artifacts, args.drive, deep=args.deep,
                                              lock_wait_seconds=args.lock_wait_seconds))
    except (OSError, ValueError, TypeError, KeyError) as exc:
        result = {'status': 'refused', 'reason': f'{type(exc).__name__}: {exc}'}
    print(json.dumps(result))
    # D-M3-23: a rejected entry whose attempt number is reserved (quarantined) does not fail the CLI.
    unquarantined = set(result.get('rejected') or {}) - set(result.get('quarantined') or [])
    return 2 if (result.get('status') in ('refused', 'manifest_write_failed') or result.get('conflicts')
                 or result.get('inprogress_conflicts') or unquarantined) else 0


if __name__ == '__main__':
    sys.exit(main())
