"""Files the project hashes are written with LF on every platform.

On Windows ``Path.write_text`` turns '\\n' into '\\r\\n': a campaign prepared there
recorded stage hashes that no Linux checkout (Colab) or Git blob reproduces
(``stages/pilot.json`` 4899b9ca... on Windows, d335120e... in Colab, same content).
"""
import ast
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_uc3m_never_writes_text_with_platform_newlines():
    offenders = []
    for path in sorted((ROOT/'uc3m').rglob('*.py')):
        tree = ast.parse(path.read_text(encoding='utf-8'))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr == 'write_text'):
                offenders.append(f'{path.relative_to(ROOT).as_posix()}:{node.lineno}')
    assert offenders == [], 'use write_bytes(text.encode("utf-8")) or write_json_atomic: ' + ', '.join(offenders)


def test_prepared_stage_hash_is_the_hash_of_lf_bytes(tmp_path):
    from uc3m.application.training import fresh_campaign as fc
    manifest = fc.prepare_campaign(ROOT/'configs/experiments/iquitos.yaml', ROOT, artifact_root=tmp_path/'campaign')
    for stage, entry in manifest['stages'].items():
        raw = (tmp_path/'campaign'/entry['path']).read_bytes()
        assert b'\r\n' not in raw, stage
        assert hashlib.sha256(raw).hexdigest() == entry['sha256'], stage
    raw = (tmp_path/'campaign'/'campaign_manifest.json').read_bytes()
    assert b'\r\n' not in raw and json.loads(raw)['campaign_id'] == manifest['campaign_id']
