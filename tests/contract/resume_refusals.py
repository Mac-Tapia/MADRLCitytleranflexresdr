"""Helpers of the exact-resume contracts for WP-ALG audit A1 (2026-12-04): a resume of another run is refused.

``with_changed_code`` copies a finished or cut attempt and rewrites the code fingerprint its checkpoint recorded, as
if the learner's code had changed since (the manifest hash is updated, so only the fingerprint differs). The real
launcher must then refuse ``--resume-exact`` before it builds anything.
"""
import hashlib
import json
import shutil
from pathlib import Path

import torch

DIAGNOSTICS = 'data/algorithm_diagnostics.jsonl'
STALE_DIAGNOSTICS_ROW = '{"stale": "written after the checkpoint, before the cut"}\n'


def copy_attempt(source: Path, destination: Path) -> Path:
    shutil.copytree(source, destination)
    return destination


def with_changed_code(source: Path, destination: Path, group: str = 'backend') -> Path:
    copy_attempt(source, destination)
    manifests = sorted(destination.glob('**/resume/manifest.json'))
    assert manifests, f'no checkpoint under {destination}'
    for manifest_path in manifests:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        state_path = manifest_path.parent/manifest['state']['path']
        state = torch.load(state_path, map_location='cpu', weights_only=False)
        assert group in state['counters']['code_fingerprint'], sorted(state['counters']['code_fingerprint'])
        state['counters']['code_fingerprint'][group] = '0'*64
        torch.save(state, state_path)
        manifest['state']['sha256'] = hashlib.sha256(state_path.read_bytes()).hexdigest()
        manifest_path.write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return destination


def append_stale_diagnostics(job: Path) -> None:
    """A cut between the episode's diagnostics row and its checkpoint leaves one row the checkpoint does not name."""
    with open(Path(job)/DIAGNOSTICS, 'a', encoding='utf-8') as stream:
        stream.write(STALE_DIAGNOSTICS_ROW)


def diagnostics_rows(job: Path):
    return [json.loads(line) for line in (Path(job)/DIAGNOSTICS).read_text(encoding='utf-8').splitlines()]
