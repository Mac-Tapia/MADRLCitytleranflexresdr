"""SPEC-018 D-18.17: tools/thesis/campaign_results.py over a synthetic Drive tree (no training, no simulation).

The campaign has outputs but no registered analysis, the situation of factura_v22 before its closing: the real
verifier (pipeline.read_verified_analysis) refuses, the result is incomplete, nothing is decided and Drive is left
exactly as it was.
"""
from __future__ import annotations

import json
from pathlib import Path

from tools.thesis import campaign_results as cli
from uc3m.application.evaluation import thesis_results as tr
from tests.unit.test_drive_mirror_readonly import CAMPAIGN, _drive, _tree


def _args(tmp_path: Path, command: str, base: Path):
    return [command, '--drive', str(base), '--alias', 'iquitos_factura_v22', '--campaign-id', CAMPAIGN,
            '--mirror-root', str(tmp_path/'drive_mirror'), '--results-root', str(tmp_path/'thesis_results')]


def test_thesis_results_cli_all_reports_incomplete_without_analyses_and_leaves_drive_untouched(tmp_path, capsys):
    drive = _drive(tmp_path)
    base = drive.parent.parent.parent              # <base>/<alias>/<campaign_id>/outputs
    before = _tree(base)
    assert cli.main(_args(tmp_path, 'all', base)) == 1
    assert _tree(base) == before
    mirror = tmp_path/'drive_mirror'/'iquitos_factura_v22'/CAMPAIGN
    assert (mirror/'campaign_manifest.json').is_file()
    out = tmp_path/'thesis_results'/'iquitos_factura_v22'/CAMPAIGN
    results = json.loads((out/tr.RESULTS_JSON).read_text(encoding='utf-8'))
    assert results['status'] == 'incomplete'
    assert all(d['decision'] is None for d in results['hypotheses']['specific'])
    assert 'confirm:test_2025' in json.dumps(results['missing'])
    printed = capsys.readouterr().out
    assert '"general": null' in printed
    assert cli.main(_args(tmp_path, 'check', base)) == 1


def test_thesis_results_cli_pull_without_a_campaign_folder_is_incomplete(tmp_path):
    base = tmp_path/'MADRL_campaigns'
    base.mkdir()
    assert cli.main(_args(tmp_path, 'pull', base)) == 1
    assert not (tmp_path/'drive_mirror').exists()
