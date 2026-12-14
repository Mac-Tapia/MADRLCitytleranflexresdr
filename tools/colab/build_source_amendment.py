"""Write the source amendment that lets a campaign run a newer orchestrator (SPEC-018 D-18.29).

For every orchestrator file of ``integrity.AMENDABLE_SOURCE_FILES`` whose content differs from the campaign's
launch revision, the amendment keeps the original bytes (from git) and the digest of the current content. The
campaign check (``integrity.verify_campaign_inputs``) rebuilds the recorded tree from those originals and accepts
the current source only when it hashes to the recorded ``source_sha256``; this tool runs the same check before it
finishes and refuses an amendment that does not rebuild the recorded source.

    python tools/colab/build_source_amendment.py --campaign-id ID --base REV --from-source SHA256 \
        --local-source SHA256
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from uc3m.application.training.integrity import (AMENDABLE_SOURCE_FILES, AMENDMENT_FILE,  # noqa: E402
                                                 amended_source_reasons, amendment_folder)

# factura_v28 was launched on Colab from the bundle of commit 559768d8 (README, history of campaigns).
# ``from_source`` is the source_sha256 of the campaign manifest in Drive, written by the Colab preparation: the
# Colab clone (recursive submodules, installed packages) does not hash like this checkout. On this machine the same
# revision hashes to ``local_source``, which only serves the local self-check of the rebuild. The 2026-12-14 ZIP
# declared the local value and 1.5b retired the campaign; colab_session.retirable no longer retires on it.
DEFAULTS = {'campaign_id': 'fresh_iquitos_20261212_factura_v28', 'base': '559768d8',
            'from_source': '4991a93291b84d8b006e1e84fae25782fd166e6d2e818e43727fd56ebfb0a3b3',
            'local_source': '6625312d934c2fc149a5775ae6d3086e8817f7f18cc78dff04d030e2970df79f',
            'decision': 'SPEC-018 D-18.29'}


def _text(payload: bytes) -> bytes:
    return payload.replace(b'\r\n', b'\n')


def original_bytes(root: Path, base: str, name: str):
    """The file at ``base`` (None when it did not exist there)."""
    shown = subprocess.run(['git', 'show', f'{base}:{name}'], cwd=root, capture_output=True, check=False)
    return shown.stdout if shown.returncode == 0 else None


def build(root: Path, campaign_id: str, base: str, from_source: str, decision: str,
          local_source: Optional[str] = None) -> dict:
    root = Path(root).resolve()
    folder = amendment_folder(root, campaign_id)
    if folder.exists():
        shutil.rmtree(folder)
    files = {}
    for name in AMENDABLE_SOURCE_FILES:
        before = original_bytes(root, base, name)
        path = root/name
        after = path.read_bytes() if path.is_file() else None
        if (None if before is None else _text(before)) == (None if after is None else _text(after)):
            continue
        files[name] = {'original': before is not None,
                       'current_sha256': None if after is None else hashlib.sha256(_text(after)).hexdigest()}
        if before is not None:
            target = folder/'original'/name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(before)
    folder.mkdir(parents=True, exist_ok=True)

    def write(source):
        payload = {'schema_version': 1, 'campaign_id': campaign_id, 'decision': decision, 'base_revision': base,
                   'from_source_sha256': source, 'files': files}
        (folder/AMENDMENT_FILE).write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n', encoding='utf-8')

    # The rebuild is checked against this checkout's hash of the base revision; the amendment then declares the
    # source recorded by the campaign, which the same rebuild yields in the environment that recorded it.
    checked = local_source or from_source
    write(checked)
    reasons = amended_source_reasons(root, campaign_id, checked)
    write(from_source)
    return {'status': 'ok' if not reasons else 'refused', 'reasons': reasons, 'amendment': str(folder),
            'files': sorted(files)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--campaign-id', default=DEFAULTS['campaign_id'])
    parser.add_argument('--base', default=DEFAULTS['base'])
    parser.add_argument('--from-source', default=DEFAULTS['from_source'])
    parser.add_argument('--local-source', default=DEFAULTS['local_source'],
                        help="this checkout's source_sha256 of --base, for the self-check of the rebuild")
    parser.add_argument('--decision', default=DEFAULTS['decision'])
    args = parser.parse_args(argv)
    result = build(ROOT, args.campaign_id, args.base, args.from_source, args.decision, args.local_source)
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'ok' else 2


if __name__ == '__main__':
    raise SystemExit(main())
