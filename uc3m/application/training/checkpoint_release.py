"""Release of the episode checkpoints of a verified attempt, after its completion (WP-BACK hallazgo 1, 2026-12-04).

SPEC-015 D-M3-14 frees the episode checkpoints of a verified attempt; D-M3-19 moves the last one of a retaining
stage to ``<artifacts>/retained/<attempt path>``. The native entrypoint did both right after writing a verified
``learning_evidence.json`` and before the CLI wrote ``completion.json``: a session cut in between left an attempt
with verified evidence, no completion and no checkpoint. Under the CLI the entrypoint now defers the release
(``--defer-checkpoint-release``) and ``fresh_campaign.run_stage`` calls it right after ``completion.json``.

Standard library only (no torch): it runs in the CLI process. Application layer (SPEC-015 D-M3-47): moved from
uc3m/adapters/algorithms on 2026-12-04, because uc3m/application reaches adapters only through composition roots. Every step is idempotent, so a relaunch finishes a
release a cut interrupted:

* the evidence records the planned ``retained_checkpoints`` and ``retained.json`` is written atomically with the
  same plan (``status: planned``) before anything moves; it becomes ``status: retained`` once every checkpoint is
  in place (audit A3, 2026-12-04: a cut between the move and that write used to leave moved checkpoints without a
  record, invisible to the Drive sync);
* a relaunch with nothing left to move reconciles ``evidence.retained_checkpoints`` with the target and finishes
  the record (``reconcile_retained``);
* a manifest is the last file removed from a cleared checkpoint, so a pending release stays visible
  (``pending_release``) until it is done;
* a checkpoint already moved under ``retained/`` (same episode) is not moved again;
* SPEC-015 D-M3-51 (owner 2026-12-06): when nothing is retained, the per-episode models of MAAC (``checkpoint_episode_<N>.pt``, one
  per episode) are pruned to the last one before the checkpoints are cleared, so a finished attempt does not carry
  every episode's model to Drive. A retaining stage keeps them: its continuation rewinds to the retained checkpoint,
  whose artifact index names them.
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

RESUME_DIR = 'resume'
MANIFEST = 'manifest.json'
RETAINED_RECORD = 'retained.json'
EVIDENCE = 'learning_evidence.json'
# Recorded in the evidence when a release failed: the attempt is then synced and kept as it stands.
RELEASE_ERROR = 'checkpoint_release_error'
# Written in the evidence by the entrypoint under the CLI: the release waits for completion.json.
DEFERRED_KEY, DEFERRED = 'checkpoint_release', 'deferred_to_completion'
LEGACY_RELEASE_ERROR = 'post_verification_error'
# SPEC-015 D-M3-38: retained.json is written planned before the move and retained after it.
RETAINED_PLANNED, RETAINED_DONE = 'planned', 'retained'


EPISODE_MODEL_PREFIX = 'checkpoint_episode_'


def prune_episode_models(attempt_root: Path) -> List[str]:
    """Remove every per-episode model but the last of its folder and any file the evidence names as the model.

    Only ``native/**/checkpoint_episode_<N>.pt`` outside ``resume/`` is touched; ``model.pt``, ``checkpoint_latest.pt``
    and the bundle of ``learning_evidence.json`` (``checkpoint_files``) stay. Idempotent."""
    attempt_root = Path(attempt_root)
    named = {Path(p).as_posix() for p in (_read_json(attempt_root/EVIDENCE) or {}).get('checkpoint_files') or []}
    folders: Dict[Path, List[tuple]] = {}
    for path in attempt_root.glob(f'native/**/{EPISODE_MODEL_PREFIX}*.pt'):
        if RESUME_DIR in path.relative_to(attempt_root).parts:
            continue
        suffix = path.stem[len(EPISODE_MODEL_PREFIX):]
        if suffix.isdigit():
            folders.setdefault(path.parent, []).append((int(suffix), path))
    removed = []
    for items in folders.values():
        last = max(number for number, _ in items)
        for number, path in items:
            relative = path.relative_to(attempt_root).as_posix()
            if number < last and relative not in named:
                path.unlink(missing_ok=True)
                removed.append(relative)
    return sorted(removed)


def resume_manifests(attempt_root: Path) -> List[Path]:
    return sorted(Path(attempt_root).glob(f'native/**/{RESUME_DIR}/{MANIFEST}'))


def _read_json(path: Path) -> Optional[dict]:
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _write_json_atomic(path: Path, payload) -> None:
    path = Path(path)
    temporary = path.with_name(f'.{path.name}.{os.getpid()}.release.tmp')
    temporary.write_bytes(json.dumps(payload, indent=2, default=str).encode('utf-8'))
    os.replace(temporary, path)


def verified_evidence(attempt_root: Path) -> bool:
    return (_read_json(Path(attempt_root)/EVIDENCE) or {}).get('verified') is True


def pending_release(attempt_root: Path) -> bool:
    """A verified attempt whose entrypoint deferred the release, that still holds episode checkpoints and whose
    release has not failed (an attempt of a learner without that deferral keeps its checkpoints as they are)."""
    evidence = _read_json(Path(attempt_root)/EVIDENCE) or {}
    eligible = (evidence.get('verified') is True and evidence.get(DEFERRED_KEY) == DEFERRED
                and RELEASE_ERROR not in evidence and LEGACY_RELEASE_ERROR not in evidence)
    # SPEC-015 D-M3-38, total audit 2026-12-08 (high): a cut after every checkpoint moved and before retained.json
    # said 'retained' left nothing in resume/, so the release (and its reconciliation) never ran again; a planned
    # retention not yet marked done in the evidence is still pending.
    unfinished_retention = bool(evidence.get('retained_checkpoints')) and evidence.get(RETAINED_STATUS_KEY) != RETAINED_DONE
    return eligible and (bool(resume_manifests(attempt_root)) or unfinished_retention)


def _episode(manifest: Path) -> Optional[int]:
    value = (_read_json(manifest) or {}).get('episode')
    return int(value) if isinstance(value, int) else None


def _clear(resume: Path) -> None:
    """Remove a checkpoint folder, its manifest last (a cut leaves it visibly pending, never half-hidden)."""
    manifest = resume/MANIFEST
    for path in sorted(resume.rglob('*'), reverse=True):
        if path == manifest:
            continue
        if path.is_file() or path.is_symlink():
            path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
    manifest.unlink(missing_ok=True)
    shutil.rmtree(resume, ignore_errors=True)


def release_checkpoints(attempt_root: Path, retain_target: Optional[Path] = None) -> Dict[str, Any]:
    """Free (or, with ``retain_target``, move there) every episode checkpoint of a verified attempt.

    Returns ``{'action': 'cleared'|'retained'|'none', 'checkpoints': [{'path', 'episode'}]}``. Raises on a
    filesystem error or a conflicting retained copy; the caller records it (``RELEASE_ERROR``).
    """
    attempt_root = Path(attempt_root)
    manifests = resume_manifests(attempt_root)
    if not manifests:
        if retain_target is not None:
            return reconcile_retained(attempt_root, retain_target)
        return {'action': 'none', 'checkpoints': []}
    found = [{'path': m.parent.relative_to(attempt_root).as_posix(), 'episode': _episode(m)} for m in manifests]
    if retain_target is None:
        pruned = prune_episode_models(attempt_root)     # before the clear, so a cut leaves the release pending
        for manifest in manifests:
            _clear(manifest.parent)
        return {'action': 'cleared', 'checkpoints': found, **({'pruned_episode_models': pruned} if pruned else {})}
    target = Path(retain_target)
    record = _read_json(target/RETAINED_RECORD) or {}
    kept = {entry['path']: entry for entry in record.get('checkpoints') or [] if isinstance(entry, dict)}
    kept.update({entry['path']: entry for entry in found})
    listed = [kept[path] for path in sorted(kept)]
    # SPEC-015 D-M3-19: recorded in the evidence before anything moves (a cut leaves it pending, then redone).
    evidence_path = attempt_root/EVIDENCE
    evidence = _read_json(evidence_path)
    if evidence is not None and evidence.get('retained_checkpoints') != listed:
        _write_json_atomic(evidence_path, dict(evidence, retained_checkpoints=listed))
    target.mkdir(parents=True, exist_ok=True)
    _write_json_atomic(target/RETAINED_RECORD, {'status': RETAINED_PLANNED, 'checkpoints': listed})
    for manifest, entry in zip(manifests, found):
        destination = target/entry['path']
        if destination.exists():
            if _episode(destination/MANIFEST) != entry['episode']:
                raise FileExistsError(f'retained checkpoint already present: {destination}')
            _clear(manifest.parent)      # moved by an earlier, interrupted release
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(manifest.parent), str(destination))
    _write_json_atomic(target/RETAINED_RECORD, {'status': RETAINED_DONE, 'checkpoints': listed})
    _mark_retained(attempt_root)
    return {'action': 'retained', 'checkpoints': listed}


# SPEC-015 D-M3-38: a relaunch after a cut reconciles the record with the target.
def reconcile_retained(attempt_root: Path, retain_target: Path) -> Dict[str, Any]:
    """Finish a retention whose checkpoints all left the attempt: every one the evidence planned must be in the
    target with the planned episode; ``retained.json`` is then (re)written as done. Raises when one is missing."""
    target = Path(retain_target)
    planned = (_read_json(Path(attempt_root)/EVIDENCE) or {}).get('retained_checkpoints')
    if not planned:
        return {'action': 'none', 'checkpoints': []}
    missing = [entry['path'] for entry in planned if _episode(target/entry['path']/MANIFEST) != entry['episode']]
    if missing:
        raise FileNotFoundError(f'planned retained checkpoints are not in {target}: {missing}')
    record = _read_json(target/RETAINED_RECORD) or {}
    if record.get('status') != RETAINED_DONE or record.get('checkpoints') != planned:
        target.mkdir(parents=True, exist_ok=True)
        _write_json_atomic(target/RETAINED_RECORD, {'status': RETAINED_DONE, 'checkpoints': planned})
    _mark_retained(attempt_root)
    return {'action': 'retained', 'checkpoints': planned}


RETAINED_STATUS_KEY = 'retained_status'


def _mark_retained(attempt_root: Path) -> None:
    """Record in the evidence that the retention is complete (the last step, after retained.json)."""
    path = Path(attempt_root)/EVIDENCE
    evidence = _read_json(path)
    if evidence is not None and evidence.get(RETAINED_STATUS_KEY) != RETAINED_DONE:
        _write_json_atomic(path, dict(evidence, **{RETAINED_STATUS_KEY: RETAINED_DONE}))


def record_release_error(attempt_root: Path, error: BaseException) -> None:
    """Keep a failed release beside the evidence; the attempt is then kept and synced as it stands."""
    path = Path(attempt_root)/EVIDENCE
    evidence = _read_json(path)
    if evidence is not None:
        _write_json_atomic(path, dict(evidence, **{RELEASE_ERROR: f'{type(error).__name__}: {error}'}))
