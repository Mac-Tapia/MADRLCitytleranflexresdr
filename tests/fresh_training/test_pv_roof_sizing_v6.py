"""SPEC-016 D-V6-73 (owner, 2026-12-04): v6 sizes the PV by the roof in every building.

The capacity is the modules that fit on Area_Techada_m2 x usable_area_fraction (0.63); the PV/load <= 1.0 bound of
D-V6-9 (SPEC-014 D-M2-1) no longer applies to v6. The surplus charges the BESS or is exported at the D-V6-69 export
tariff. The MicroGrids LP stays as an audit of the economic optimum under the roof bound (pv_kwp_lp).
"""
import json
import os
from pathlib import Path
import sys

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

import building_ids as bi  # noqa: E402
import size_der_microgrids as sd  # noqa: E402

BUILDER = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')
MODULE = {'Vmpo': 40.0, 'Impo': 5.0, 'Area': 1.5}          # 0.2 kWp per module, 1.5 m2
CAMPAIGN = Path(os.environ.get('WP_ENV_ROOF_CAMPAIGN', REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']))   # the configured dataset
V6_BUILDINGS = 14


def test_the_roof_holds_the_modules_that_fit_on_the_usable_area():
    assert sd.roof_modules(100.0, MODULE, 0.63) == 42                  # 63 m2 / 1.5 m2
    assert sd.roof_bound_kwp(100.0, MODULE, 0.63) == pytest.approx(42*0.2)
    assert sd.roof_modules(1.0, MODULE, 0.63) == 0


def _row(**over):
    row = {'pv_sizing_rule': 'roof', 'pv_modules': 42, 'pv_modules_roof': 42, 'pv_kwp': 8.4, 'roof_bound_kwp': 8.4,
           'pv_kwp_lp': 3.0}
    row.update(over)
    return row


def test_the_gate_passes_only_when_every_building_is_sized_by_its_roof():
    assert sd.pv_roof_sized_gate({'2': _row(), '3': _row()}) is True
    # an array cut below the roof (the old PV/load fit) fails
    assert sd.pv_roof_sized_gate({'2': _row(), '3': _row(pv_modules=30, pv_kwp=6.0)}) is False
    assert sd.pv_roof_sized_gate({'2': _row(pv_sizing_rule='load_bounded')}) is False


def test_the_gate_fails_closed():
    assert sd.pv_roof_sized_gate({}) is False
    assert sd.pv_roof_sized_gate({'2': _row(pv_kwp_lp=None)}) is False      # the LP audit is part of the record
    assert sd.pv_roof_sized_gate({'2': _row(pv_modules_roof=None)}) is False


def test_the_v6_builder_sizes_by_the_roof_and_replaces_the_load_gate():
    assert "gates['pv_roof_sized'] = sd.pv_roof_sized_gate(" in BUILDER
    assert "gates.pop('pv_to_load_bounded')" in BUILDER
    assert 'SPEC-016 D-V6-73' in BUILDER


def test_the_load_ratio_is_retired_for_v6_with_the_decision_and_kept_for_v5():
    entry = sd.load_economics()['pv']['max_pv_to_load_ratio']
    assert entry['applies_to_dataset_versions'] == ['v5']
    assert 'D-V6-73' in entry['superseded_by']


def test_every_building_of_the_built_v6_dataset_is_sized_by_its_roof():
    report_path = CAMPAIGN/'audit/der_sizing_microgrids.json'
    if not report_path.exists():
        pytest.skip(f'{CAMPAIGN} not built in this checkout')
    rows = json.loads(report_path.read_text(encoding='utf-8'))['buildings']
    schema = json.loads((CAMPAIGN/'dataset/schema.json').read_text(encoding='utf-8'))
    assert len(rows) == V6_BUILDINGS
    for building, row in rows.items():
        assert row['pv_kwp'] == pytest.approx(row['roof_bound_kwp'], abs=1e-6), building
        # audit rows keep the original inventory number; the dataset name comes from original_id (D-V6-74)
        nominal = schema['buildings'][bi.dataset_name(schema, int(building))]['pv']['attributes']['nominal_power']
        assert nominal == pytest.approx(row['roof_bound_kwp'], abs=1e-6), building
        assert row.get('pv_kwp_lp') is not None, building
