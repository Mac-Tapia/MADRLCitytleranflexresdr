"""SPEC-018 D-18.17: tools/thesis/campaign_results.py over a synthetic Drive tree (no training, no simulation).

The campaign has outputs but no registered analysis, the situation of factura_v22 before its closing: the real
verifier (pipeline.read_verified_analysis) refuses, the result is incomplete, nothing is decided and Drive is left
exactly as it was.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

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


def _campaign_with_operation(tmp_path, blocks, *, rows=8760, year=2025):
    """A campaign folder: dataset/building_metadata.json (building_operation) and splits/test_<year>/ CSVs."""
    import pandas as pd
    root = tmp_path/'campaign'
    (root/'dataset').mkdir(parents=True)
    split = root/'splits'/f'test_{year}'
    split.mkdir(parents=True)
    (root/'dataset'/'building_metadata.json').write_text(json.dumps(
        {'building_operation': {'decision': 'SPEC-016 D-V6-76', 'buildings': blocks}}), encoding='utf-8')
    index = pd.date_range(f'{year}-01-01', periods=rows, freq='h')
    schema = {'buildings': {}}
    for name, block in blocks.items():
        pd.DataFrame({'month': index.month, 'hour': index.hour}).to_csv(split/f'{name}.csv', index=False)
        schema['buildings'][name] = {'include': True, 'original_id': block['original_id'],
                                     'energy_simulation': f'{name}.csv'}
    return split, schema


def _block(original_id, open_h, close_h, days, holidays_open=False):
    return {'original_id': original_id, 'open_h': open_h, 'close_h': close_h, 'open_days': days,
            'holidays_open': holidays_open, 'origin': 'assumption'}


def test_thesis_results_cli_resolves_each_building_own_hours_from_the_dataset(tmp_path):
    # SPEC-016 D-V6-76 and SPEC-019 FR-019.6: any number of buildings, each with its own schedule, no class.
    blocks = {'Building_0': _block('Building_0', 8, 16, ['mon', 'tue', 'wed', 'thu', 'fri']),
              'Building_1': _block('Building_1', 0, 24, ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'], True),
              'Building_2': _block('Building_2', 20, 4, ['mon', 'tue', 'wed', 'thu', 'fri', 'sat'])}
    split, schema = _campaign_with_operation(tmp_path, blocks)
    hours = cli.operating_hours_resolver('abc123')(split, schema)
    source = hours.pop('_source')
    assert source['rule'] == 'D-V6-76 building_operation' and source['year'] == 2025 and source['metadata_sha256']
    assert sorted(hours) == sorted(blocks)
    for name, entry in hours.items():
        assert entry['reason'] is None, (name, entry)
        assert len(entry['mask']) == 8760 and entry['mask'].any()
    assert hours['Building_1']['mask'].all()                               # round the clock, holidays open
    office = hours['Building_0']
    assert office['open_days'] == 'lunes, martes, miércoles, jueves, viernes' and office['opening'] == 8
    assert not office['mask'][0:24].any()                                  # 1 January 2025: national holiday
    assert office['mask'][24 + 8] and not office['mask'][24 + 16]         # 2 January, 08:00 open, 16:00 closed
    printed = json.dumps({b: {k: v for k, v in e.items() if k != 'mask'} for b, e in hours.items()})
    assert not any(word in printed for word in ('canonical_type', 'peer_group', 'Office', 'office_daytime'))


def test_thesis_results_cli_marks_a_building_without_its_schedule_instead_of_guessing(tmp_path):
    blocks = {'Building_0': _block('Building_0', 8, 16, ['mon'])}
    split, schema = _campaign_with_operation(tmp_path, blocks)
    schema['buildings']['Building_0']['original_id'] = 'Building_1'                    # another building's schedule
    assert cli.operating_hours_resolver()(split, schema)['Building_0']['mask'] is None
    short, short_schema = _campaign_with_operation(tmp_path/'short', blocks, rows=100)
    (short/'Building_0.csv').write_text('month,hour\n' + '1,5\n'*100, encoding='utf-8')   # calendar mismatch
    assert 'calendar' in cli.operating_hours_resolver()(short, short_schema)['Building_0']['reason']
    (tmp_path/'campaign'/'dataset'/'building_metadata.json').unlink()
    missing = cli.operating_hours_resolver()(split, schema)
    assert missing['Building_0']['mask'] is None and missing['_source']['metadata'] is None
