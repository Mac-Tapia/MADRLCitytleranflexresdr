"""Para la etapa en curso en Colab sin perder avance (SPEC-015 D-M3-21).

Uso, desde la Terminal de Colab (la celda 7.2 puede seguir abierta):

    cd /content/MADRLCitytleranflexresdr && .venv39-citylearn-v3/bin/python tools/colab/stop_stage.py

Orden (el que funcionó el 2026-12-01, cuando SIGINT y SIGTERM no detuvieron la CLI):
1. Mata la CLI de la etapa con SIGKILL: ya no puede escribir ningún completion.json, así que cada intento en
   curso queda cortado en su último episodio guardado, igual que cuando termina una sesión de Colab (D-M3-14).
2. Espera a que cada intento (native_entrypoint) se cierre solo al quedarse sin padre; al que siga vivo pasado
   el plazo lo mata con su grupo de procesos.
3. Copia a Drive los checkpoints (drive_sync --sync) y lista los intentos cortados con su episodio.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

from colab_session import training_children  # noqa: E402

CLI_MARKER = 'uc3m.application.training.cli'


def _command(pid: int, proc_root: Path) -> str:
    try:
        return (proc_root/str(pid)/'cmdline').read_bytes().replace(b'\0', b' ').decode('utf-8', 'replace')
    except OSError:
        return ''


def stage_clis(proc_root: Path = Path('/proc')):
    """PIDs of stage CLIs launched with --execute (a plan-only CLI is left alone)."""
    proc_root = Path(proc_root)
    if not proc_root.is_dir():
        return []
    return sorted(int(e.name) for e in proc_root.iterdir()
                  if e.name.isdigit() and CLI_MARKER in _command(int(e.name), proc_root)
                  and '--execute' in _command(int(e.name), proc_root))


def campaign_paths(config_path: Path, drive_base: Path):
    import yaml
    config = yaml.safe_load(Path(config_path).read_text(encoding='utf-8'))
    alias, campaign = config['storage_alias'], config['campaign_id']
    return ROOT/'outputs/campaigns'/alias, Path(drive_base)/alias/campaign/'outputs'


def interrupted_attempts(artifacts: Path):
    """Attempts without completion.json that hold an episode checkpoint, with that episode."""
    found = []
    for record in sorted(Path(artifacts).glob('**/attempt.json')):
        attempt = record.parent
        if (attempt/'completion.json').is_file() or 'inprogress' in attempt.relative_to(artifacts).parts:
            continue
        episodes = []
        for manifest in attempt.glob('native/**/resume/manifest.json'):
            with contextlib.suppress(OSError, ValueError, KeyError):
                episodes.append(int(json.loads(manifest.read_text(encoding='utf-8'))['episode']))
        if episodes:
            found.append({'attempt': attempt.relative_to(artifacts).as_posix(), 'episode': max(episodes)})
    return found


def stop(*, timeout_seconds: float = 120, proc_root: Path = Path('/proc'), kill=os.kill, killpg=None,
         alive=training_children, sleep=time.sleep):
    killpg = killpg or getattr(os, 'killpg', None)   # POSIX only: Colab is Linux
    clis = stage_clis(proc_root)
    for pid in clis:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            kill(pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
    deadline = time.monotonic() + timeout_seconds
    remaining = alive()
    while remaining and time.monotonic() < deadline:
        sleep(2)
        remaining = alive()
    forced = []
    for pid in remaining:
        with contextlib.suppress(ProcessLookupError, PermissionError, OSError):
            killpg(os.getpgid(pid) if hasattr(os, 'getpgid') else pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
            forced.append(pid)
    if forced:
        sleep(5)
        remaining = alive()
    return {'killed_cli': clis, 'forced_children': forced, 'alive_children': remaining}


def sync(artifacts: Path, drive: Path, *, attempts: int = 5, wait_seconds: float = 30, sleep=time.sleep):
    """Run drive_sync --sync; retry while another copy (the cell's last one) holds the Drive lock."""
    report, problem = None, None
    for _ in range(attempts):
        done = subprocess.run([sys.executable, '-B', '-m', 'uc3m.application.training.drive_sync',
                               '--artifacts', str(artifacts), '--drive', str(drive), '--sync'],
                              cwd=ROOT, capture_output=True, text=True)
        lines = [line for line in done.stdout.splitlines() if line.strip().startswith('{')]
        if done.returncode == 0 and lines:
            report = json.loads(lines[-1])
            if not report.get('inprogress_retry'):
                return report, None
            problem = f"checkpoints por reintentar: {report['inprogress_retry']}"
        else:
            problem = (done.stdout + done.stderr)[-600:].strip()
        sleep(wait_seconds)
    return report, problem


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--config', type=Path, default=ROOT/'configs/experiments/iquitos.yaml')
    parser.add_argument('--drive-base', type=Path, default=Path('/content/drive/MyDrive/MADRL_campaigns'))
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--no-sync', action='store_true')
    args = parser.parse_args(argv)
    artifacts, drive = campaign_paths(args.config, args.drive_base)
    stopped = stop(timeout_seconds=args.timeout)
    print(f"CLI de la etapa detenida: {stopped['killed_cli'] or 'no había ninguna'}")
    print(f"Entrenamientos vivos: {len(stopped['alive_children'])}"
          + (f" (forzados {stopped['forced_children']})" if stopped['forced_children'] else ''))
    cut = interrupted_attempts(artifacts)
    print(f'Intentos cortados que se reanudan desde su checkpoint: {len(cut)}')
    for entry in cut:
        print(f"  {entry['attempt']}: episodio {entry['episode']} guardado")
    synced, problem = (None, None)
    if not args.no_sync:
        if not drive.parent.is_dir():
            problem = f'no existe la carpeta de la campaña en Drive: {drive.parent}'
        else:
            synced, problem = sync(artifacts, drive)
        print('Copia a Drive: ' + ('correcta' if problem is None else f'CON PROBLEMAS: {problem}'))
    print(json.dumps({'status': 'stopped' if not stopped['alive_children'] and problem is None else 'check',
                      **stopped, 'interrupted_attempts': cut,
                      'drive': None if synced is None else {k: synced.get(k) for k in
                                                            ('inprogress_copied', 'inprogress_current',
                                                             'inprogress_retry')},
                      'problem': problem}))
    return 0 if not stopped['alive_children'] and problem is None else 1


if __name__ == '__main__':
    raise SystemExit(main())
