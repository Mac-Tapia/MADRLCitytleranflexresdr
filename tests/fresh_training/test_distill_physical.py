"""SPEC-016 FR-016.1/FR-016.2 (D-V6-14 to D-V6-19): physical cooling inside the distillation of iquitos_v6.

Each measured block (peak and off-peak, D-V6-15) is closed exactly: cooling from capacity x part load /
COP, cut to the ceiling of the block, and the base as the rest, always positive. DHW stays modelled
inside the base, which it never exceeds. The iquitos_v5 residual distillation is left unchanged.
"""
import shutil
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

import distill_building_loads as dl  # noqa: E402
from uc3m.application.dataset import hvac_capacity as hc  # noqa: E402

SPLIT = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']/'splits/train_2023'
# Building_2 without capping, Building_3 with DHW, Building_8 capped in every month (site buildings, SPEC-016 D-V6-62). D-V6-76: the buildings are named by their inventory number, never by a type.
BUILDINGS = (4, 5, 12)


def _configure_own_operation(buildings, year=2023):
    """SPEC-016 D-V6-76: each building's own open hours (operation registry) and the one set point, as the builder
    configures them; replaces the building-type registry."""
    from site_time import hourly_index
    import build_v6_parts as v6
    from uc3m.application.dataset import holidays as hd
    from uc3m.application.dataset import operation as op
    from uc3m.application.dataset import site as st
    site = st.load_site(REPO/'configs/sites/iquitos.yaml')
    index = hourly_index((year,), site.time_zone_name)
    holidays = hd.site_holidays((year,))
    operations = op.site_operations()
    set_point = yaml.safe_load((REPO/'configs/dataset/hvac_norms.yaml').read_text(encoding='utf-8'))['indoor_design']['t_c']
    dl.configure_operation({b: v6.operating_mask(index, operations[b], holidays) for b in buildings}, set_point)


@pytest.fixture(scope='module')
def distilled(tmp_path_factory):
    # The distillation runs before the renumbering of SPEC-016 D-V6-74 and keys buildings by inventory number: the
    # fixture rebuilds that view of the configured split (Building_<inventory number>, from original_id).
    import json
    from tools.dataset import building_ids as bi
    out = tmp_path_factory.mktemp('v6_distill')
    schema = json.loads((SPLIT/'schema.json').read_text(encoding='utf-8'))
    view = {**schema, 'buildings': {}}
    for name, number in bi.originals_by_name(schema).items():
        view['buildings'][f'Building_{number}'] = {**schema['buildings'][name], 'energy_simulation': f'Building_{number}.csv'}
    (out/'schema.json').write_text(json.dumps(view), encoding='utf-8')
    shutil.copyfile(SPLIT/'weather.csv', out/'weather.csv')
    for b in BUILDINGS:
        shutil.copyfile(SPLIT/f'{bi.dataset_name(schema, b)}.csv', out/f'Building_{b}.csv')
    _configure_own_operation(BUILDINGS)
    norms = hc.load_hvac_norms(REPO/'configs/dataset/hvac_norms.yaml')
    weather = pd.read_csv(out/'weather.csv')
    original = {b: pd.read_csv(out/f'Building_{b}.csv') for b in BUILDINGS}
    results = {b: dl.calibrate_building_physical(b, dl.load_schema(out), weather, norms=norms, dataset_dir=out,
                                                 measurements=dl._DEFAULT_MEASUREMENTS)
               for b in BUILDINGS}
    return out, original, results


def _electric(out, schema, b):
    frame = pd.read_csv(out/f'Building_{b}.csv')
    cop = dl.citylearn_cooling_cop(pd.read_csv(out/'weather.csv')['outdoor_dry_bulb_temperature'].to_numpy(),
                                   *dl.physical_cop_params(schema, b))
    _, cop_dhw = dl.get_cop_params(schema, b, dl.DEFAULT_INVENTORY)
    return frame, frame['cooling_demand']/cop, frame['dhw_demand']/cop_dhw


@pytest.mark.parametrize('building', BUILDINGS)
def test_every_measured_block_is_closed_exactly(distilled, building):
    out, _, results = distilled
    frame, cooling, dhw = _electric(out, dl.load_schema(out), building)
    total = frame['non_shiftable_load'] + cooling + dhw
    peak = frame['hour'].isin(dl.PEAK_HOURS)
    bills = dl._DEFAULT_MEASUREMENTS.query('building_id == @building and year == 2023')
    for m in bills.itertuples():
        month = frame['month'] == m.month
        # the CSV is written with 6 decimals (%.6f): at most ~1e-3 kWh of rounding per block (SPEC-016 P-V6-13;
        # with the positive base load below, the FR-016.1 and FR-016.2 checks that FR-016.9 keeps)
        assert total[month & peak].sum() == pytest.approx(m.energia_punta_kwh, abs=1e-3)
        assert total[month & ~peak].sum() == pytest.approx(m.energia_fuera_punta_kwh, abs=1e-3)
    assert len(results[building].report) == len(bills)


@pytest.mark.parametrize('building', BUILDINGS)
def test_base_load_is_positive_every_hour_and_dhw_never_exceeds_it(distilled, building):
    out, _, _ = distilled
    frame, _, dhw = _electric(out, dl.load_schema(out), building)
    assert (frame['non_shiftable_load'] > 0).all()
    assert (dhw <= 0.5*(frame['non_shiftable_load'] + dhw) + 1e-5).all()  # 6-decimal CSV rounding


def test_a_capped_block_is_always_declared_and_an_uncapped_building_keeps_its_physics(distilled):
    # D-V6-76: with its own schedule and the one occupancy density Building_8 is no longer capped (in trial15, as
    # healthcare_24h with the NTS 110 air changes, it was); the contract is that a cap is never silent.
    _, _, results = distilled
    for result in results.values():
        declared = any('capacity overestimated' in note for note in result.declarations)
        assert bool(result.capped_blocks) == declared
        if not result.capped_blocks:
            assert result.declarations == []


def test_no_building_keeps_a_dhw_demand_after_d_v6_127(distilled):
    # SPEC-016 D-V6-127 (owner 2026-12-08, «retirar ACS»): the DHW load stays in the measured base load; the distilled
    # files of the configured dataset carry no DHW demand and the distillation creates none.
    out, original, _ = distilled
    for b in BUILDINGS:
        assert original[b]['dhw_demand'].sum() == 0 and pd.read_csv(out/f'Building_{b}.csv')['dhw_demand'].sum() == 0


def test_capacity_and_cop_are_recorded_for_the_schema(distilled):
    _, _, results = distilled
    for result in results.values():
        assert result.capacity.kw_thermal > 0 and result.nominal_power_kw > 0
        assert result.nominal_power_kw == pytest.approx(result.capacity.kw_thermal/result.design_cop)


def test_bill_reader_drops_empty_rows_and_records_the_reported_total_discrepancy():
    measured = dl._DEFAULT_RAW_MEASUREMENTS
    assert len(measured[measured['building_id'] == 2]) <= 37                # Building_2.csv has ~1e6 empty rows
    shifted = measured[(measured['building_id'] == 6) & (measured['reported_total_delta_kwh'].abs() > 1.0)]
    assert len(shifted) > 0 and np.isfinite(shifted['reported_total_delta_pct']).all()   # D-V6-15: Building_6's printed total differs
