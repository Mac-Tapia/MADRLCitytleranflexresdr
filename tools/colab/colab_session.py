"""Colab-kernel helpers of the modular notebook (standard library only).

Interfaces of docs/plans/cuaderno_colab.md, Tarea 1 (plan under owner review):
the notebook cells stay thin and this module, shipped at the root of the overlay
zip, applies the bundle, verifies the checkout and runs the project CLI as
streamed subprocesses whose refusal JSON is always visible.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Callable, Dict, List, Optional, Sequence, Tuple
import zipfile

MANIFEST_NAME = 'colab_bundle_manifest.json'
# Same exclusion as uc3m.application.training.preflight (checked by tests/ops/test_colab_session.py):
# the bundle never carries a secret-looking file, so the checkout check must not count it as extra.
SECRET_MARKERS = ('secret', 'token', 'credential', 'password')
SECRET_SUFFIXES = ('.key', '.pem', '.pfx', '.p12')


def _is_secret_name(path: PurePosixPath) -> bool:
    name = path.name.casefold()
    return (name.startswith('.env') or path.suffix.casefold() in SECRET_SUFFIXES
            or any(marker in name for marker in SECRET_MARKERS))
SESSION_NAME = 'colab_session.py'


def _unsafe(name: str) -> bool:
    posix, windows = PurePosixPath(name), PureWindowsPath(name)
    return (posix.is_absolute() or windows.is_absolute() or bool(windows.drive)
            or '..' in posix.parts or '..' in windows.parts)


def _is_link(entry: zipfile.ZipInfo) -> bool:
    return stat.S_ISLNK(entry.external_attr >> 16)


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _in_scope(relative: str, manifest: Dict[str, object]) -> bool:
    """Same rule as preflight.fresh_source_paths: scope prefixes, source suffixes, configs JSON."""
    scope = manifest.get('source_scope') or []
    suffixes = manifest.get('source_suffixes')
    parts = PurePosixPath(relative).parts
    if '__pycache__' in parts or '.git' in parts or _is_secret_name(PurePosixPath(relative)):
        return False
    if relative in scope:
        return True
    prefix = next((item for item in scope if relative.startswith(item.rstrip('/') + '/')), None)
    if prefix is None:
        return False
    if suffixes is None:
        return True
    suffix = PurePosixPath(relative).suffix
    return suffix in suffixes or (suffix == '.json' and prefix in (manifest.get('source_json_prefixes') or []))


def apply_overlay(bundle: zipfile.ZipFile, project_root: Path) -> Dict[str, object]:
    """Write the bundle into the checkout and remove in-scope files the bundle does not carry."""
    project_root = Path(project_root).resolve()
    manifest = json.loads(bundle.read(MANIFEST_NAME))
    entries = []
    for entry in bundle.infolist():
        if _unsafe(entry.filename):
            raise ValueError(f'unsafe path in the bundle: {entry.filename}')
        if _is_link(entry):
            raise ValueError(f'symbolic link in the bundle: {entry.filename}')
        target = (project_root/entry.filename).resolve()
        if project_root not in target.parents:
            raise ValueError(f'path escapes the checkout: {entry.filename}')
        entries.append((entry, target))
    written = 0
    for entry, target in entries:
        if entry.is_dir() or entry.filename in (MANIFEST_NAME, SESSION_NAME):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(bundle.read(entry))
        written += 1
    files, removed = manifest.get('files') or {}, []
    for path in sorted(p for p in project_root.rglob('*') if p.is_file() and '.git' not in p.parts):
        relative = path.relative_to(project_root).as_posix()
        if _in_scope(relative, manifest) and relative not in files:
            path.unlink()
            removed.append(relative)
    return {'written': written, 'removed': removed}


def _git(project_root: Path, *args: str) -> str:
    return subprocess.check_output(['git', *args], cwd=project_root, text=True).strip()


def verify_checkout(project_root: Path, manifest: Dict[str, object], *, origin: str) -> List[str]:
    """Reasons the checkout differs from the bundle; an empty list means accepted."""
    project_root = Path(project_root)
    reasons = []
    if _git(project_root, 'remote', 'get-url', 'origin') != origin:
        reasons.append('origin_mismatch')
    if _git(project_root, 'rev-parse', 'HEAD') != manifest.get('commit'):
        reasons.append('head_mismatch')
    actual = {}
    for line in _git(project_root, 'submodule', 'status').splitlines():
        fields = line.strip().lstrip('+-U').split()
        if len(fields) >= 2:
            actual[fields[1]] = fields[0]
    for path, commit in sorted((manifest.get('submodules') or {}).items()):
        if actual.get(path) != commit:
            reasons.append(f'submodule_mismatch:{path}')
    files = manifest.get('files') or {}
    for relative, digest in sorted(files.items()):
        path = project_root/relative
        if not path.is_file() or _sha256(path) != digest:
            reasons.append(f'file_mismatch:{relative}')
    for path in sorted(p for p in project_root.rglob('*') if p.is_file() and '.git' not in p.parts):
        relative = path.relative_to(project_root).as_posix()
        if _in_scope(relative, manifest) and relative not in files:
            reasons.append(f'extra_file:{relative}')
    return reasons


def project_python(project_root: Path, chosen: Optional[str]) -> Path:
    """The project Python 3.9 prepared by the installation cell (never another interpreter)."""
    candidate = Path(chosen) if chosen else Path(project_root)/'.venv39-citylearn-v3/bin/python'
    if not candidate.is_file():
        raise FileNotFoundError(f'project Python not found: {candidate}; run the installation cell first')
    return candidate


def drive_root(base: Path, alias: str, campaign_id: str) -> Path:
    """One Drive folder per campaign: two campaigns with the same alias never share attempts."""
    return Path(base)/alias/campaign_id/'outputs'


EVIDENCE_FOLDER = 'MADRL_evidencia_retirada'   # beside MADRL_campaigns: the Drive cleanup of 1.5b never lists it


def campaign_inputs_changed(project_root: Path, manifest_paths: Sequence[Path]) -> Optional[List[str]]:
    """Why a prepared campaign no longer matches this checkout; ``[]`` if it matches, ``None`` if none is prepared.

    SPEC-015 D-M3-14 (factura_v27 pilot, 2026-12-11): the CLI refuses a manifest whose inputs changed
    (``campaign_inputs_changed``), so the restart applies the same check (``verify_campaign_inputs``) to the local
    manifest and to its Drive copy. Any refused copy counts: the 7.1 restores one over the other.
    """
    from uc3m.application.training.integrity import verify_campaign_inputs
    found = False
    for path in manifest_paths:
        if not Path(path).is_file():
            continue
        found = True
        try:
            result = verify_campaign_inputs(Path(path), Path(project_root))
        except (OSError, ValueError, TypeError, AttributeError) as exc:
            return [f'manifest_unreadable:{type(exc).__name__}']
        if not result.accepted:
            return list(result.reasons)
    return [] if found else None


def retirable(reasons: Sequence[str]) -> bool:
    """True only when ``reasons`` show that the code or an input really changed (SPEC-015 D-M3-14).

    Owner, 2026-12-12: a cut of Colab never loses progress. A manifest that Drive could not read yet
    (``manifest_unreadable``), an input missing in this session (``*_missing``), a file rewritten while it was
    read (``*_changed_during_verification``) or a refused path is not a change of code: the campaign stays where
    it is and 1.5b stops without moving anything.

    SPEC-018 D-18.29: a campaign that carries a source amendment the check refuses (``source_amendment_*``) is not
    retired either. The amendment was written to keep that campaign; a wrong amendment is a defect of the
    delivery, so 1.5b stops and the campaign stays in place until a corrected ZIP is loaded (factura_v28,
    2026-12-14: an amendment declared another source and the campaign was retired with its attempts).
    """
    reasons = [str(reason) for reason in reasons]
    if any(reason.startswith(('manifest_unreadable', 'source_amendment_')) or '_path_refused' in reason
           or reason.endswith('_changed_during_verification') for reason in reasons):
        return False
    return any(reason.endswith(('_changed', '_unrecorded')) or reason == 'input_manifest_mismatch'
               for reason in reasons)


def restore_summary_lines(report: Optional[dict]) -> List[str]:
    """Every counter of a drive_sync restore report, in Spanish (cell 2.1); nothing is hidden."""
    if not isinstance(report, dict):
        return ['La restauración no devolvió su informe JSON: revisa la salida de arriba.']
    labels = (('restored_complete', 'Intentos completos restaurados'),
              ('restored_inprogress', 'Intentos en curso restaurados (siguen desde su último episodio)'),
              ('present', 'Ya presentes en Colab'),
              ('restored_failed', 'Intentos fallidos restaurados (su número no se reutiliza)'),
              ('kept_local', 'Registros locales conservados'),
              ('quarantined', 'En cuarentena'),
              ('stage_log_skipped', 'Registros de etapa omitidos'),
              ('post_files_skipped', 'Evaluaciones o análisis no restaurados'))
    lines = [f'{label}: {len(report.get(key) or [])}' for key, label in labels if key in report]
    for relative, reasons in sorted((report.get('rejected') or {}).items()):
        lines.append(f'  RECHAZADO {relative}: {", ".join(map(str, reasons))}')
    return lines


def rejected_inprogress(report: Optional[dict]) -> List[str]:
    """Cut attempts whose copy in Drive was refused: relaunching would start them from episode zero.

    SPEC-018 D-18.37: drive_sync names a refused in-progress attempt by its attempt path (``hpo/.../try_01``), with
    reasons such as ``inprogress_checkpoint_unverified`` or ``untrusted_inprogress_copy:OSError``; the path holds no
    ``inprogress`` part, so the reasons are read too. Before, such a refusal never stopped cell 2.1.
    """
    rejected = (report or {}).get('rejected') or {}
    return sorted(relative for relative, reasons in rejected.items()
                  if 'inprogress' in PurePosixPath(str(relative)).parts or str(relative).startswith('inprogress')
                  or any('inprogress' in str(reason) for reason in (reasons or [])))


REPOSITORY_COPY_ASIDE = Path('/content/fichas_de_github')


def set_aside_repository_copy(project_root: Path, alias: str, drive_manifest: Path,
                              aside_root: Path = REPOSITORY_COPY_ASIDE) -> Dict[str, object]:
    """Move aside the campaign manifests a fresh clone brings from Git, when only the Drive copy is the campaign.

    SPEC-018 D-18.37 (factura_v31, 2026-12-19 and 2026-12-20): ``outputs/campaigns/<alias>`` is tracked in Git
    (D-18.33), so every new Colab session cloned a copy prepared on the PC with another source; 1.5b refused the
    campaign and the owner had to paste a cell. The copy is moved (never deleted, never in Drive) only when the Drive
    manifest verifies with this checkout, the local one does not, and the local folder holds no attempt.
    """
    local = Path(project_root)/'outputs'/'campaigns'/alias
    if not local.exists():
        return {'moved': False, 'reason': 'no_local_copy'}
    if campaign_inputs_changed(project_root, [local/'campaign_manifest.json']) == []:
        return {'moved': False, 'reason': 'local_copy_matches'}
    if campaign_inputs_changed(project_root, [drive_manifest]) != []:
        return {'moved': False, 'reason': 'drive_copy_not_verified'}
    if any(local.rglob('attempt.json')):
        return {'moved': False, 'reason': 'local_attempts'}
    target = Path(aside_root)/alias
    if target.exists():
        return {'moved': False, 'reason': 'aside_exists', 'to': str(target)}
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(local), str(target))
    return {'moved': True, 'reason': 'repository_copy_set_aside', 'to': str(target)}


def retired_record(evidence_root: Path, campaign_id: str) -> Optional[Dict[str, object]]:
    """The last entry of ``evidence_root/retired.jsonl`` that moved ``campaign_id`` away, or None."""
    log = Path(evidence_root)/'retired.jsonl'
    found = None
    try:
        lines = log.read_text(encoding='utf-8').splitlines()
    except OSError:
        return None
    for line in lines:
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if isinstance(entry, dict) and PureWindowsPath(str(entry.get('source', ''))).name == campaign_id:   # / and \
            found = entry
    return found


RETIRE_FLAG = 'RETIRE_CHANGED_CAMPAIGN'


def resume_decision(changed: Optional[Sequence[str]], *, allow_retire: bool = False,
                    retired: Optional[Dict[str, object]] = None) -> Dict[str, object]:
    """What cell 1.5b does with the saved campaign: ``resume``, ``fresh``, ``retire`` or ``stop`` (with its message).

    Owner, 2026-12-15 (SPEC-018 D-18.29(8)): nothing trained is ever moved without an explicit order. A campaign
    prepared with other inputs stops the cell unless the owner sets ``RETIRE_CHANGED_CAMPAIGN = True``; a campaign
    that ``retired.jsonl`` shows as moved away stops it too, so a new campaign never starts over a retired one by
    mistake. Every reason is shown, grouped by what fixes it.
    """
    if changed == []:
        return {'action': 'resume', 'message': 'La campaña preparada coincide con este código: se reanuda.'}
    if changed is None:
        if retired and not allow_retire:
            return {'action': 'stop', 'message': (
                f"No hay campaña en Drive ni en Colab, pero {EVIDENCE_FOLDER}/retired.jsonl registra que se retiró "
                f"el {retired.get('retired_at')} a {retired.get('target')} (motivos: {retired.get('reasons')}). "
                f"No se preparó nada. Para reanudarla, devuelve esa carpeta a {retired.get('source')} y vuelve a "
                f'ejecutar desde la 1.5b. Para empezar una campaña nueva de cero, pon {RETIRE_FLAG} = True.')}
        return {'action': 'fresh', 'message': 'No hay campaña preparada en Drive ni en Colab: la 7.2 la prepara de cero.'}
    reasons = [str(reason) for reason in changed]
    listed = ', '.join(reasons)
    if not retirable(reasons):
        if any(r.startswith('source_amendment_') for r in reasons):
            advice = ('la enmienda de código del ZIP no reconstruye la huella registrada de la campaña. Esperar no lo '
                      'arregla: carga un ZIP corregido (1.1b) y vuelve a ejecutar desde la 1.2.')
        elif any('_path_refused' in r for r in reasons):
            advice = 'una ruta registrada sale del proyecto. Revisa el manifiesto antes de seguir.'
        elif any(r.startswith('manifest_unreadable') or r.endswith('_changed_during_verification') for r in reasons):
            advice = 'Drive aún no deja leer el manifiesto. Espera un minuto y vuelve a ejecutar desde la 1.5.'
        else:
            advice = 'falta una entrada en esta sesión. Repite la preparación (1.2 a 1.4) en este servidor.'
        return {'action': 'stop', 'message': f'No se pudo verificar la campaña guardada ({listed}): {advice} '
                                             'No se movió nada: su avance sigue en Drive.'}
    if allow_retire:
        return {'action': 'retire', 'message': f'La campaña se preparó con otras entradas ({listed}): se retira '
                                               f'por {RETIRE_FLAG} = True.'}
    return {'action': 'stop', 'message': (
        f'La campaña guardada se preparó con otras entradas ({listed}). No se movió nada: sus intentos siguen en '
        f'Drive. Si el ZIP es el correcto y de verdad quieres apartarla (a {EVIDENCE_FOLDER}, sin borrar) y empezar '
        f'de cero, pon {RETIRE_FLAG} = True en la 1.5b; si no, carga el ZIP de la campaña.')}


def retire_campaign(drive_campaign: Path, local_campaign: Path, evidence_root: Path, *,
                    reasons: Sequence[str] = (), stamp: Optional[str] = None) -> Dict[str, object]:
    """Move the Drive folder of a campaign prepared with other inputs into ``evidence_root``; drop the Colab copy.

    The attempts of that campaign (finished or not) cannot be reused by the new one, but they are evidence: the
    Drive folder is moved, never deleted, and the move is appended to ``evidence_root/retired.jsonl``. The Colab
    copy under ``outputs/campaigns/<alias>`` is a mirror of Drive and is removed.
    """
    import shutil
    stamp = stamp or datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    drive_campaign, local_campaign, evidence_root = Path(drive_campaign), Path(local_campaign), Path(evidence_root)
    moved_to = None
    if drive_campaign.exists() or drive_campaign.is_symlink():
        evidence_root.mkdir(parents=True, exist_ok=True)
        target = evidence_root/f'{drive_campaign.name}_{stamp}'
        suffix = 1
        while target.exists() or target.is_symlink():
            suffix += 1
            target = evidence_root/f'{drive_campaign.name}_{stamp}_{suffix}'
        shutil.move(str(drive_campaign), str(target))
        moved_to = str(target)
        with (evidence_root/'retired.jsonl').open('a', encoding='utf-8') as log:
            log.write(json.dumps({'retired_at': stamp, 'source': str(drive_campaign), 'target': moved_to,
                                  'reasons': list(reasons)}) + '\n')
    removed_local = local_campaign.exists() or local_campaign.is_symlink()
    if local_campaign.is_dir() and not local_campaign.is_symlink():
        shutil.rmtree(local_campaign)
    elif removed_local:
        local_campaign.unlink()
    return {'moved_to': moved_to, 'removed_local': str(local_campaign) if removed_local else None}


@dataclass(frozen=True)
class CliResult:
    returncode: int
    report: Optional[dict]
    tail: str
    sync_problems: List[str] = field(default_factory=list)
    final_sync_failed: bool = False


class CliRefused(RuntimeError):
    def __init__(self, returncode: int, report: Optional[dict], tail: str):
        reason = (report or {}).get('status') or (report or {}).get('reason')
        super().__init__(f'CLI exit {returncode}: {reason or "see output"}')
        self.returncode, self.report, self.tail = returncode, report, tail


def _last_json(lines: Sequence[str]) -> Optional[dict]:
    for line in reversed(lines):
        line = line.strip()
        if line.startswith('{'):
            try:
                return json.loads(line)
            except ValueError:
                continue
    return None


def _stream(child: subprocess.Popen, on_line: Callable[[str], object], keep: List[str]) -> int:
    for line in child.stdout:
        keep.append(line)
        del keep[:-200]
        on_line(line.rstrip('\n'))
    return child.wait()


def _kill(child: subprocess.Popen) -> None:
    """End a copy child and reap it (bounded)."""
    if child.poll() is None:
        child.kill()
    try:
        child.communicate(timeout=30)
    except (subprocess.TimeoutExpired, ValueError, OSError):
        pass


def _stop(child: subprocess.Popen) -> None:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=30)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()


TRAINING_CHILD_MARKER = 'uc3m.adapters.algorithms.native_entrypoint'


def training_children(proc_root: Path = Path('/proc')) -> List[int]:
    """PIDs of the attempt processes (native_entrypoint) alive on this machine; [] where /proc is absent."""
    proc_root = Path(proc_root)
    if not proc_root.is_dir():
        return []
    pids = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            command = (entry/'cmdline').read_bytes().replace(b'\0', b' ').decode('utf-8', 'replace')
        except OSError:
            continue
        if TRAINING_CHILD_MARKER in command:
            pids.append(int(entry.name))
    return sorted(pids)


def stop_stage_child(child: subprocess.Popen, *, timeout_seconds: float = 120, poll_seconds: float = 2,
                     alive=training_children, sleep=time.sleep) -> List[int]:
    """End a running stage CLI without letting it write a decision for the attempts it leaves (D-M3-21).

    The CLI is killed at once (SIGKILL): it can no longer write a completion.json, so every running attempt
    stays interrupted at its last episode checkpoint, as when a Colab session ends (D-M3-14). Each attempt
    process watches its parent and ends its own tree when the parent is gone (process_tree.exit_with_parent);
    this waits for them so the last Drive copy sees their final checkpoint. Returns the PIDs still alive.
    """
    if child.poll() is None:
        child.kill()
        child.wait()
    deadline = time.monotonic() + max(0.0, timeout_seconds)
    remaining = alive()
    while remaining and time.monotonic() < deadline:
        sleep(poll_seconds)
        remaining = alive()
    return remaining


def run_cli(argv: Sequence[str], *, cwd: Path, on_line=print, allowed=(0,)) -> CliResult:
    """Run a CLI streaming every line; the last JSON line is the report. Refusals raise CliRefused."""
    child = subprocess.Popen(list(argv), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, bufsize=1)
    lines: List[str] = []
    try:
        returncode = _stream(child, on_line, lines)
    finally:
        _stop(child)
    result = CliResult(returncode, _last_json(lines), ''.join(lines)[-4000:])
    if returncode not in allowed:
        raise CliRefused(returncode, result.report, result.tail)
    return result


def gpu_memory_mib() -> Optional[Tuple[int, int]]:
    """(used, total) MiB of the busiest GPU from nvidia-smi; None when it cannot be read."""
    try:
        output = subprocess.run(['nvidia-smi', '--query-gpu=memory.used,memory.total', '--format=csv,noheader,nounits'],
                                capture_output=True, text=True, timeout=30)
        rows = [tuple(int(value) for value in line.split(',')) for line in output.stdout.splitlines() if line.strip()]
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return max(rows) if output.returncode == 0 and rows else None


def _watch_gpu_peak(stop: threading.Event, path: Path, query, interval_seconds: float, warn=print) -> None:
    """Keep the highest GPU memory seen, atomically: Drive sync may copy the file at any moment.

    WP-BACK hallazgo 12: a corrupt record of an earlier session or a failed write is reported and the watch goes on;
    it used to end the thread silently and the stage lost its GPU peak.
    """
    # A relaunch of the stage keeps the peak of the earlier sessions.
    peak = -1
    if path.is_file():
        try:
            peak = int(json.loads(path.read_text(encoding='utf-8'))['peak_used_mib'])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            warn(f'[gpu] el registro de pico {path.name} no se pudo leer ({type(exc).__name__}); se mide de nuevo')
    while True:
        try:
            sample = query()
            if sample and sample[0] > peak:
                # Outside stages/: Drive sync walks that folder and must not meet a file about to be renamed.
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.parent.parent/(path.name + '.tmp')
                temporary.write_text(json.dumps({'peak_used_mib': sample[0], 'total_mib': sample[1],
                                                 'sampled_at': datetime.now(timezone.utc).isoformat(),
                                                 'interval_seconds': interval_seconds}), encoding='utf-8')
                temporary.replace(path)
                peak = sample[0]
        except (OSError, ValueError, TypeError, IndexError) as exc:
            warn(f'[gpu] no se pudo registrar el pico de GPU ({type(exc).__name__}: {exc}); se reintenta')
        if stop.wait(interval_seconds):
            return


# Audit M5/M6 (2026-12-04): the protected final copy compares every file of the finished attempts and waits for the
# Drive lock a periodic copy may still hold, instead of failing at once.
# SPEC-015 D-M3-39 (M5, M6): the protected final copy is deep and waits for the run lock.
FINAL_SYNC_FLAGS = ('--deep', '--lock-wait-seconds', '120')
DRIVE_SYNC_MODULE = 'uc3m.application.training.drive_sync'


def final_sync_argv(sync_argv: Sequence[str]) -> List[str]:
    """The sync command of the final copy: the drive_sync one gets FINAL_SYNC_FLAGS; any other is left as is."""
    argv = list(sync_argv)
    if DRIVE_SYNC_MODULE in argv and '--sync' in argv and '--deep' not in argv:
        argv += list(FINAL_SYNC_FLAGS)
    return argv


STOP_SYNC_WAIT_SECONDS = 60   # WP-BACK hallazgo 6: how long a stop waits for a periodic copy before ending it


THREAD_VARIABLES = ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS')


def stage_environment(stage_argv: Sequence[str]) -> Optional[Dict[str, str]]:
    """One thread per process for ``pipeline evaluate``; None (the inherited environment) for anything else.

    The evaluation runs one process per CPU and each opened one thread per CPU: on 2027-01-01 (factura_v31, test_2025)
    47 processes kept 48 CPUs at a load of 690 and the MAAC policies waited at every small tensor operation, about 630
    simulated hours per hour. Training already fixes one thread (``torch_threads``); its environment is not touched.
    """
    argv = [str(part) for part in stage_argv]
    if 'uc3m.application.pipeline' not in argv or 'evaluate' not in argv:
        return None
    return {**os.environ, **dict.fromkeys(THREAD_VARIABLES, '1')}


def run_stage_with_sync(stage_argv: Sequence[str], sync_argv: Sequence[str], *, cwd: Path,
                        interval_seconds: int = 60, on_line=print, allowed=(0,), gpu_peak_path: Optional[Path] = None,
                        gpu_query=gpu_memory_mib, gpu_interval_seconds: float = 30,
                        sync_timeout_seconds: float = 3600,
                        stop_sync_wait_seconds: float = STOP_SYNC_WAIT_SECONDS) -> CliResult:
    """Run a stage while finished attempts are synced; always stops the child and syncs a last time.

    A failed copy never stops training, but it is shown and returned in sync_problems: a silent one could lose the
    attempts of a session. A copy that hangs on Drive is stopped after sync_timeout_seconds, so the next one can run
    and the cell always ends. gpu_peak_path keeps the GPU memory peak of the stage (SPEC-015: requirements are estimates).

    WP-BACK hallazgo 6: at the stop, a periodic copy still running is awaited at most ``stop_sync_wait_seconds`` and
    then ended (it used to be awaited up to an hour), and the final copy is protected: a first interrupt during it is
    answered with a warning and the copy goes on; only a second one ends it, reported as a failed final copy.
    """
    stop = threading.Event()
    sync_problems: List[str] = []
    running: List[subprocess.Popen] = []

    def sync(protected: bool = False) -> bool:
        argv = final_sync_argv(sync_argv) if protected else list(sync_argv)
        child = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        running.append(child)
        interrupts = 0
        try:
            while True:
                try:
                    output, _ = child.communicate(timeout=sync_timeout_seconds)
                    problem = (None if child.returncode == 0
                               else f'copia a Drive con código {child.returncode}: {(output or "")[-500:].strip()}')
                    break
                except subprocess.TimeoutExpired:
                    _kill(child)
                    problem = f'copia a Drive sin terminar en {sync_timeout_seconds} s: se detuvo'
                    break
                except KeyboardInterrupt:
                    interrupts += 1
                    if not protected or interrupts > 1:
                        _kill(child)
                        if not protected:
                            raise
                        problem = 'copia final a Drive interrumpida por una segunda parada: puede faltar el último punto de control'
                        break
                    on_line('[sync] AVISO: la copia final a Drive sigue en curso; espera a que termine. '
                            'Una segunda interrupción la corta y puede perder el último punto de control.')
        finally:
            if child in running:
                running.remove(child)
        if problem:
            sync_problems.append(problem)
            on_line('[sync] ' + problem)
        return problem is None

    def keep_syncing():
        while not stop.wait(interval_seconds):
            sync()
    syncer = threading.Thread(target=keep_syncing, daemon=True)
    syncer.start()
    watcher = None
    if gpu_peak_path is not None:
        watcher = threading.Thread(target=_watch_gpu_peak, args=(stop, Path(gpu_peak_path), gpu_query,
                                                                 gpu_interval_seconds, on_line), daemon=True)
        watcher.start()
    child = subprocess.Popen(list(stage_argv), cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             text=True, bufsize=1, env=stage_environment(stage_argv))
    lines: List[str] = []
    final_ok = False
    try:
        returncode = _stream(child, on_line, lines)
    finally:
        try:
            # SPEC-015 D-M3-21: a stopped cell kills the stage CLI and waits for its attempts to end, so they stay
            # resumable and the last copy below takes their final checkpoint (on 2026-12-01 a SIGTERM left it alive).
            left = stop_stage_child(child)
            if left:
                on_line(f'[parada] siguen vivos {len(left)} procesos de entrenamiento: {left}')
            stop.set()
            syncer.join(timeout=stop_sync_wait_seconds)
            if syncer.is_alive():
                for periodic in list(running):
                    _kill(periodic)
                on_line(f'[sync] la copia periódica seguía tras {stop_sync_wait_seconds} s: se detuvo para la copia final')
                syncer.join(timeout=60)
            if watcher is not None:
                watcher.join(timeout=60)
        except KeyboardInterrupt:
            stop.set()
            on_line('[parada] interrupción durante la parada: se hace igualmente la copia final a Drive')
        final_ok = sync(protected=True)
    result = CliResult(returncode, _last_json(lines), ''.join(lines)[-4000:], sync_problems, not final_ok)
    if returncode not in allowed:
        raise CliRefused(returncode, result.report, result.tail)
    return result


CHAINS_RESULT = PurePosixPath('stages') / 'chains_result.json'   # written by training/chains.py (D-18.29)
CHAIN_STATES = {'pending': 'pendiente', 'running': 'en curso', 'evaluating': 'evaluando', 'complete': 'completa',
                'stopped': 'detenida', 'cancelled': 'cancelada'}


def chain_states(artifact_root: Path) -> Dict[str, dict]:
    """Every chain of stages/chains_result.json; {} when the file is missing or unreadable (never raises)."""
    try:
        chains = json.loads((Path(artifact_root) / CHAINS_RESULT).read_text(encoding='utf-8')).get('chains')
    except (OSError, ValueError, AttributeError):
        return {}
    return {str(name): dict(chain) for name, chain in (chains or {}).items() if isinstance(chain, dict)}


EVALUATED_STAGES = ('confirm', 'sensitivity')   # what a chain evaluates once trained (training/chains.py)
EVALUATION_REPORT = 'evaluation/validation_2024/kpi_report.json'   # renamed into place only when complete


def evaluation_line(artifact_root: Path, name: str, chain: dict, *, now: Optional[float] = None) -> Optional[str]:
    """How many frozen evaluations a chain has closed, how many are left and when it ends; None without a plan.

    The pace only counts the reports written since the chain began to evaluate (``updated_at``): the restored ones
    were made in another session. It is an average, so evaluations running at once are already in it.
    """
    root, now = Path(artifact_root), time.time() if now is None else now
    planned, closed = {}, {}
    for stage in EVALUATED_STAGES:
        try:
            rows = json.loads((root / 'stages' / f'{stage}.json').read_text(encoding='utf-8'))['treatments']
            planned[stage] = sum(str(row['algorithm']).lower() == name.lower() for row in rows)
        except (OSError, ValueError, KeyError, TypeError):
            return None
        reports = {}                    # one per treatment: a replaced attempt never counts twice
        for depth in ('*', '*/*'):      # scenario/seed, or scenario/weight/seed in sensitivity
            for path in (root / stage / name.lower()).glob(f'{depth}/seed_*/try_*/{EVALUATION_REPORT}'):
                try:
                    treatment = path.parents[3]
                    reports[treatment] = max(reports.get(treatment, 0.0), path.stat().st_mtime)
                except OSError:
                    continue
        closed[stage] = reports
    total, done = sum(planned.values()), sum(map(len, closed.values()))
    left = max(0, total - done)
    detail = ', '.join(f'{stage} {len(closed[stage])}/{planned[stage]}' for stage in EVALUATED_STAGES)
    text = f'    evaluaciones de {name}: {done}/{total} ({detail}) · faltan {left}'
    if chain.get('state') != 'evaluating' or not left:
        return text
    try:
        started = datetime.fromisoformat(chain['updated_at']).timestamp()
    except (KeyError, TypeError, ValueError):
        return text
    fresh = [when for reports in closed.values() for when in reports.values() if when > started]
    if not fresh:
        return text + f' · ninguna nueva todavía, evaluando desde hace {max(0, now - started) / 60:.0f} min'
    pace = (max(fresh) - started) / len(fresh)
    remaining = max(0.0, left * pace - (now - max(fresh)))
    return text + (f' · última hace {max(0, now - max(fresh)) / 60:.0f} min · una cada ~{pace / 60:.0f} min · '
                   f'fin en ~{remaining / 60:.0f} min')


def chain_lines(artifact_root: Path, *, started_at: Optional[float] = None) -> List[str]:
    """One line per MADRL with its chain (SPEC-018 D-18.29), and its evaluations once it is trained.

    With ``started_at`` a file older than it is flagged: it was restored from Drive and describes an earlier run.
    """
    chains = chain_states(artifact_root)
    rows = []
    if chains and started_at is not None:
        try:
            if (Path(artifact_root) / CHAINS_RESULT).stat().st_mtime < started_at:
                rows.append('  (estado de la ejecución anterior; la CLI lo reescribe en cuanto arranca)')
        except OSError:
            pass
    for name, chain in sorted(chains.items()):
        done = ', '.join(chain.get('done') or []) or 'ninguna'
        where = f" en {chain['stage']}" if chain.get('stage') else ''
        why = f" · {chain['reason']}" if chain.get('reason') else ''
        rows.append(f"  {name}: {CHAIN_STATES.get(chain.get('state'), chain.get('state'))}{where} · "
                    f"etapas hechas: {done}{why}")
        progress = (evaluation_line(artifact_root, name, chain)
                    if chain.get('state') in ('evaluating', 'complete') else None)
        if progress:
            rows.append(progress)
    return rows


def stopped_chain_alerts(chains: Dict[str, dict]) -> List[str]:
    """A visible warning per stopped chain while the others keep training (cell 7.2 audit, 2026-12-15)."""
    return [f"AVISO: la cadena {name} se detuvo en {chain.get('stage') or '?'} ({chain.get('reason') or 'sin motivo'})"
            '; las otras siguen. Cuando la 7.2 termine, vuelve a ejecutarla: esa cadena reanuda donde quedó, con '
            'sus intentos verificados (SPEC-015 D-M3-14).'
            for name, chain in sorted(chains.items()) if chain.get('state') == 'stopped']


def phase_plan_lines(report: Optional[dict], stage: str) -> List[str]:
    """Display of `cli --stage prepare`: measured resources and the phase table of one stage, as given.

    Phases are labelled by their algorithms, never by a number: run_stage skips the empty
    phases of a stage, so a position would not match the campaign phase number.
    """
    report = report or {}
    plan = (report.get('phase_plan') or {}).get(stage)
    if plan is None:
        return [f'El JSON de prepare no trae phase_plan para {stage}']
    measured = report.get('measured_resources') or {}
    lines = ['Recursos medidos: ' + ', '.join(f'{k}={v}' for k, v in measured.items()),
             f"Fases de entrenamiento de la campaña: {report.get('training_phases')}", f'Plan de la etapa {stage}:']
    for phase in plan:
        lines.append(f"  Fase {phase.get('algorithms')}: treatments={phase.get('treatments')} "
                     f"T={phase.get('episode_time_steps')} workers={phase.get('workers')} "
                     f"razones={phase.get('reasons') or []} límites={phase.get('bounds')}")
        if phase.get('workers') == 0:
            lines.append(f"    NO correrá en este runtime: {phase.get('reasons') or []}")
    pool = (report.get('pool_plan') or {}).get(stage)
    if pool:
        # Owner 2026-11-29: one pool for the stage; phase 1 enters first and, as attempts end, a phase-1
        # attempt that fits or else the lightest phase-2 one takes the freed reservation.
        lines.append(f"Pool de la etapa: hasta {pool.get('workers')} intentos a la vez; cada uno reserva lo suyo "
                     "(la fase 1 entra primero y la fase 2 ocupa lo que se libera, la más liviana primero):")
        for name, reserved in (pool.get('reservations') or {}).items():
            lines.append(f"  {name}: RAM {reserved.get('ram_gib')} GiB, VRAM {reserved.get('vram_gib')} GiB")
    return lines


def stopped_phase_label(report: Optional[dict]) -> Optional[str]:
    """Algorithms of the phase where the stage stopped (stopped_at_phase indexes report['phases'])."""
    report = report or {}
    index, phases = report.get('stopped_at_phase'), report.get('phases') or []
    if index is None or not isinstance(index, int) or not 0 <= index < len(phases):
        return None
    return str(phases[index].get('algorithms'))


def _stage_result_file(report: dict) -> Optional[dict]:
    """``<artifacts>/stages/<stage>_result.json`` named by the CLI's final JSON (WP-BACK hallazgo 13)."""
    artifacts, stage = report.get('artifacts'), report.get('stage')
    if not artifacts or not stage:
        return None
    try:
        value = json.loads((Path(artifacts)/'stages'/f'{stage}_result.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _number(value) -> str:
    return 'n/d' if value is None else f'{value:.4f}'


def stage_result_lines(report: Optional[dict], stage_result: Optional[dict] = None) -> List[str]:
    """Display of the final `--execute` JSON and the treatments of the stage result that hold an error.

    Without ``stage_result`` the stage result named by the report (``artifacts`` and ``stage``) is read, so the
    errors of each treatment are always shown.
    """
    report = report or {}
    gate = report.get('pilot_learning_gate')
    if gate is not None:
        # SPEC-015 D-M3-24 (robust form) computes it; SPEC-015 D-M3-67 (owner 2026-12-08): it is informative and the
        # campaign goes on whatever its result.
        lines = [f"Compuerta de aprendizaje del piloto (informativa, D-M3-67): "
                 f"{'superada' if gate.get('passed') else 'no superada aún'} ({gate.get('rule')})"]
        for name, row in (gate.get('algorithms') or {}).items():
            units = row.get('units') or {}
            # SPEC-015 D-M3-55: the trend decides; the control against the no-control reference is only recorded.
            control = ('supera' if row.get('control_passed') else 'aún no supera') + ' a la referencia sin control'
            lines.append(f"  {name}: {'aprende' if row.get('passed') else 'NO aprende'}"
                         f"{'' if row.get('control_decides', True) else f' (control informativo: {control})'}; mejora media "
                         f"{_number(row.get('mean_improvement'))} frente a tolerancia "
                         f"{_number(row.get('mean_tolerance'))} (ruido {_number(row.get('episode_noise'))}, "
                         f"t {_number(row.get('t_quantile'))}, gl {row.get('degrees_of_freedom')}); unidades que "
                         f"aprenden {row.get('learning_units')}/{len(units)}; evaluación determinista "
                         f"{_number(row.get('mean_final_evaluation_reward'))} frente a sin control "
                         f"{_number(row.get('mean_no_control_reward'))}"
                         + (f"; motivos {row.get('reasons')}" if row.get('reasons') else ''))
            for unit, detail in sorted(units.items()):
                rewards = ', '.join(f'{value:.4f}' for value in detail.get('train_rewards') or [])
                lines.append(f"    {unit}: entrenamiento [{rewards}]; evaluación "
                             f"{_number(detail.get('final_evaluation_reward'))}; sin control "
                             f"{_number(detail.get('no_control_reward'))}")
        return lines
    if stage_result is None:
        stage_result = _stage_result_file(report)
    stopped = stopped_phase_label(report)
    lines = [f"Estado={report.get('status')}" + (f'; se detuvo en la fase {stopped}' if stopped else '')]
    for phase in report.get('phases') or []:
        lines.append(f"  Fase {phase.get('algorithms')}: workers={phase.get('workers')} "
                     f"failed={phase.get('failed')}")
    for treatment in (stage_result or {}).get('treatments') or []:
        if treatment.get('error'):
            lines.append(f"  ERROR {treatment.get('treatment_id')}: {treatment['error']}")
    return lines
