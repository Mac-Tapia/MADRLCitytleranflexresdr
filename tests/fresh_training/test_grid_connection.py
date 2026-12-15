"""SPEC-016 D-V6-103 (owner 2026-12-05): the connection-point limits come from the design-year bills.

Import limit = sum over the site's buildings of max_month E / (LF x hours) over the measured 2023 bills the dataset
builder uses (load factor in (0, 1], no partial or implausible month); export limit = the same value (declared
assumption, kept in the fit but never read by the reward or the KPI since SPEC-016 D-V6-135). The campaign's normalizer carries the limits fitted on train, so every split uses them.
"""
import json
from pathlib import Path

import pytest
import yaml

from uc3m.application.dataset import construction as cn
from uc3m.application.dataset.grid_connection import building_max_demand_kw, connection_limits

REPO = Path(__file__).resolve().parents[2]
ROOT = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']


def _record(month, energy, load_factor, flags=()):
    return cn.MonthlyRecord(2, 2023, month, energy, energy / 4, energy * 3 / 4, 'measured', 'billing', 'measured',
                            ('Building_0',), tuple(flags), load_factor)


def test_the_maximum_demand_of_a_month_is_its_energy_over_load_factor_and_hours():
    records = [_record(1, 7440.0, 0.5), _record(2, 6720.0, 0.25), _record(3, 99999.0, 0.01, ('partial_month_suspect',))]
    row = building_max_demand_kw(records)
    assert row['month'] == 2 and row['months'] == 2
    assert row['max_demand_kw'] == pytest.approx(6720.0 / (0.25 * 28 * 24))     # 40 kW; January is 20 kW
    assert building_max_demand_kw([_record(1, 100.0, None)])['max_demand_kw'] is None


def test_the_site_limit_is_the_sum_of_the_2023_maximum_demand():
    if not (ROOT/'raw/buildingcsv').exists():
        pytest.skip('the configured dataset raw sources are not in this checkout')
    limits = connection_limits(ROOT)
    assert len(limits['buildings']) == 14
    assert limits['import_kw'] == pytest.approx(sum(r['max_demand_kw'] for r in limits['buildings'].values()))
    assert limits['export_kw'] is None and 'D-V6-135' in limits['export_rule']   # no export limit (2026-12-15)
    assert limits['import_kw'] == pytest.approx(2655.5, abs=0.05)               # owner decision of 2026-12-05
    assert limits['buildings']['Building_10']['months'] == 11                    # Building_10: one partial month excluded


def test_the_campaign_normalizer_carries_the_train_limits():
    normalizer = ROOT/'normalizer.json'
    if not normalizer.exists():
        pytest.skip('the configured campaign normalizer is not in this checkout')
    refs = json.loads(normalizer.read_text(encoding='utf-8'))['v3_references']
    assert refs['grid_connection']['import_kw'] == pytest.approx(2655.5, abs=0.05)
    assert refs['grid_connection'].get('export_kw') is None                      # D-V6-135: import limit only
    assert refs['flex_terms']['dso_excess'] > 0.0                                 # the uncontrolled run exceeds it
    assert refs['grid_connection_source']['decision'] == 'SPEC-016 D-V6-103'
