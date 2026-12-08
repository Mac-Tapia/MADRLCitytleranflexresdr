"""Total audit 2026-12-08 (high): the CSV integrity audit checks ev_arrivals_*.csv, the only input that moves the EVs
of the online queue (SPEC-016 D-V6-90..97)."""
import sys
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'dataset'))

import audit_citylearn_csv_integrity as audit  # noqa: E402


def _write(path, rows):
    pd.DataFrame(rows, columns=audit.ARRIVAL_COLUMNS).to_csv(path, index=False)


def test_valid_arrivals_pass_and_corrupt_ones_fail(tmp_path):
    good = tmp_path/'ev_arrivals_Building_0.csv'
    _write(good, [['Building_0_moto_01', 'moto', 10, 20, 1.5], ['Building_0_pickup_01', 'pickup', 30, 40, 8.0]])
    issues = []
    assert audit._check_arrivals(good, issues, {'Building_0': {}})['status'] == 'ok' and issues == []
    bad = tmp_path/'ev_arrivals_Building_9.csv'
    _write(bad, [['Building_9_moto_01', 'moto', 20, 10, -1.0], ['Building_9_bus_01', 'bus', 5, 30000, None]])
    issues = []
    result = audit._check_arrivals(bad, issues, {'Building_0': {}})
    assert result['status'] == 'failed'
    text = ' '.join(issues)
    for expected in ('NaN', 'trip_kwh', 'pasos fuera', 'desconocidas', 'fuera del schema'):
        assert expected in text, expected


def test_the_campaign_arrivals_pass():
    dataset = REPO/'data/campaigns/iquitos_v6_trial27/dataset'
    if not dataset.is_dir():
        import pytest
        pytest.skip('trial27 dataset not built in this checkout')
    import json
    buildings = json.loads((dataset/'schema.json').read_text(encoding='utf-8'))['buildings']
    for path in sorted(dataset.glob('ev_arrivals_*.csv')):
        issues = []
        assert audit._check_arrivals(path, issues, buildings)['status'] == 'ok', issues
