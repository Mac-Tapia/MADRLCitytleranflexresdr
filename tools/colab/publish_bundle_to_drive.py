"""Copy the campaign ZIP from this computer to Google Drive and confirm it reached the cloud.

A Colab cell runs on a Google server and cannot read this disk. The bridge is Google
Drive for desktop: a file written to its folder is uploaded by Google, and tutorial
cell 1.1b takes it from ``MyDrive/MADRL_campaigns/``. This script

1. takes the single ZIP of the configured campaign from ``outputs/colab_delivery/<alias>/``
   and checks that its manifest names that campaign;
2. copies it to ``<Mi unidad|My Drive>/MADRL_campaigns/``. A copy with the same SHA-256 is
   left as it is, and the copy is verified byte for byte;
3. reads, read-only, the Drive for desktop metadata database until the file has a cloud id
   with the same size and no operation is pending. It exits 0 only then.

    python tools/colab/publish_bundle_to_drive.py [--config YAML] [--drive-root DIR] [--wait SECONDS]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import string
import sys
import time
import zipfile
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT/'configs/experiments/iquitos.yaml'
DRIVE_FOLDER = 'MADRL_campaigns'
DRIVE_NAMES = ('Mi unidad', 'My Drive')


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def campaign(config_path: Path) -> dict:
    import yaml
    payload = yaml.safe_load(Path(config_path).read_text(encoding='utf-8'))
    return {'alias': str(payload['storage_alias']), 'campaign_id': str(payload['campaign_id'])}


def campaign_bundle(root: Path, identity: dict) -> Path:
    """The single ZIP of the campaign in outputs/colab_delivery/<alias>/, checked by its manifest."""
    folder = Path(root)/'outputs/colab_delivery'/identity['alias']
    found = sorted(folder.glob(f"{identity['alias']}_*colab_modular_overlay.zip"))
    if len(found) != 1:
        raise FileNotFoundError(f'expected one campaign ZIP in {folder}, found {[p.name for p in found]}; '
                                'build it with tools/colab/build_colab_bundle.py')
    with zipfile.ZipFile(found[0]) as bundle:
        manifest = json.loads(bundle.read('colab_bundle_manifest.json'))
    if (manifest.get('alias'), manifest.get('campaign_id')) != (identity['alias'], identity['campaign_id']):
        raise ValueError(f"{found[0].name} belongs to {manifest.get('campaign_id')!r}, not {identity['campaign_id']!r}")
    return found[0]


def find_drive_root(candidates: Optional[List[Path]] = None) -> Path:
    """The 'Mi unidad'/'My Drive' folder that Google Drive for desktop mounts (G:\\ by default)."""
    if candidates is None:
        letters = [Path(f'{letter}:\\') for letter in string.ascii_uppercase] if os.name == 'nt' else []
        candidates = [letter/name for letter in letters for name in DRIVE_NAMES]
    found = [path for path in candidates if path.is_dir()]
    if len(found) != 1:
        raise FileNotFoundError(f'Google Drive for desktop folder not found once: {[str(p) for p in found]}; '
                                'pass --drive-root')
    return found[0]


RETIRED_FOLDER = '_retired'
RETIRED_LOG = 'retired.jsonl'


def retire_previous(target_folder: Path, alias: str, keep: str) -> List[dict]:
    """Move every other ZIP of ``alias`` into ``MADRL_campaigns/_retired/`` and log it (WP-BACK hallazgo 13).

    Cell 1.1b takes the campaign ZIP from MADRL_campaigns; an older ZIP of the same alias beside the new one could
    be taken instead. It is moved, never deleted, and each move is appended to ``_retired/retired.jsonl``.
    """
    from datetime import datetime, timezone
    retired = []
    folder = Path(target_folder)/RETIRED_FOLDER
    for old in sorted(Path(target_folder).glob(f'{alias}_*colab_modular_overlay.zip')):
        if old.name == keep or not old.is_file():
            continue
        folder.mkdir(exist_ok=True)
        destination = folder/old.name
        counter = 1
        while destination.exists():
            destination = folder/f'{old.stem}.{counter}{old.suffix}'
            counter += 1
        row = {'retired_at': datetime.now(timezone.utc).isoformat(), 'file': old.name,
               'moved_to': f'{RETIRED_FOLDER}/{destination.name}', 'sha256': sha256(old), 'replaced_by': keep}
        old.replace(destination)
        with open(folder/RETIRED_LOG, 'a', encoding='utf-8') as log:
            log.write(json.dumps(row) + '\n')
        retired.append(row)
    return retired


def publish(bundle: Path, drive_root: Path) -> dict:
    """Copy the ZIP into MADRL_campaigns, never overwriting a different file with the same name.

    The older ZIPs of the alias are retired by ``main`` only once Drive confirmed the upload of this one (SPEC-015
    D-M3-39, audit 2026-12-04): retiring before that could leave the folder without a usable ZIP.
    """
    target_folder = Path(drive_root)/DRIVE_FOLDER
    target_folder.mkdir(exist_ok=True)
    target = target_folder/bundle.name
    digest = sha256(bundle)
    if target.exists():
        if sha256(target) != digest:
            raise FileExistsError(f'{target} exists with other content; it is never overwritten')
        copied = False
    else:
        partial = target.with_name(target.name + '.partial')
        shutil.copyfile(bundle, partial)
        if sha256(partial) != digest:
            partial.unlink()
            raise OSError(f'copy of {bundle.name} does not match its SHA-256')
        partial.replace(target)
        copied = True
    return {'target': str(target), 'sha256': digest, 'bytes': bundle.stat().st_size, 'copied': copied}


def metadata_databases(local_appdata: Optional[Path] = None) -> List[Path]:
    base = Path(local_appdata or os.environ.get('LOCALAPPDATA', ''))/'Google/DriveFS'
    return sorted(base.glob('*/metadata_sqlite_db')) if base.is_dir() else []


def cloud_state(database: Path, name: str, size: int) -> dict:
    """Read-only: cloud id of a non-trashed item with this name and size, and the pending operations of THIS file.

    Owner's sync check 2026-12-08: an operation of another file stuck in the Drive for desktop queue (e.g. an
    unfinished upload of the user's own archives) made the whole queue non-empty, so the ZIP, already in the cloud
    with its size, was never reported uploaded. Each pending operation carries the file's local title in its proto
    blob; only those naming the ZIP block it, the rest are reported as ``other_pending_operations``."""
    connection = sqlite3.connect(f'file:{Path(database).as_posix()}?mode=ro', uri=True)
    connection.text_factory = bytes
    try:
        rows = connection.execute(
            'select id, file_size from items where local_title = ? and trashed = 0 and is_tombstone = 0',
            (name,)).fetchall()   # local_title is TEXT: a bytes parameter would never match
        operations = [row[0] or b'' for row in connection.execute('select proto from operations').fetchall()]
    finally:
        connection.close()
    ids = [row[0].decode() for row in rows if row[0] and int(row[1] or 0) == size]
    title = name.encode('utf-8')
    own = sum(1 for proto in operations if title in bytes(proto))
    return {'cloud_ids': ids, 'pending_operations': own, 'other_pending_operations': len(operations) - own,
            'uploaded': len(ids) == 1 and own == 0}


def wait_uploaded(name: str, size: int, *, databases: List[Path], wait_seconds: float, poll: float = 10.0) -> dict:
    if not databases:
        return {'uploaded': False, 'reason': 'drive_for_desktop_metadata_not_found'}
    deadline = time.monotonic() + wait_seconds
    while True:
        states = [cloud_state(db, name, size) for db in databases]
        state = next((s for s in states if s['uploaded']), states[0])
        if state['uploaded'] or time.monotonic() >= deadline:
            return state
        time.sleep(poll)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or '').splitlines()[0])
    parser.add_argument('--config', type=Path, default=CONFIG)
    parser.add_argument('--drive-root', type=Path, default=None, help="Google Drive for desktop 'Mi unidad' folder")
    parser.add_argument('--wait', type=float, default=900, help='seconds to wait for the upload (default 900)')
    args = parser.parse_args(argv)
    try:
        identity = campaign(args.config)
        bundle = campaign_bundle(ROOT, identity)
        drive_root = args.drive_root or find_drive_root()
        report = {**identity, **publish(bundle, drive_root)}
        report['cloud'] = wait_uploaded(bundle.name, report['bytes'], databases=metadata_databases(),
                                        wait_seconds=args.wait)
        report['retired'] = (retire_previous(Path(drive_root)/DRIVE_FOLDER, identity['alias'], bundle.name)
                             if report['cloud']['uploaded'] else [])
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(json.dumps({'status': 'refused', 'reason': f'{type(exc).__name__}: {exc}'}))
        return 2
    report['status'] = 'in_drive_cloud' if report['cloud']['uploaded'] else 'copied_not_yet_uploaded'
    print(json.dumps(report, indent=2))
    return 0 if report['cloud']['uploaded'] else 1


if __name__ == '__main__':
    sys.exit(main())
