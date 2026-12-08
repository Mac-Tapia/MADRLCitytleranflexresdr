"""SPEC-016 3b.4: the builder gains a v6 mode that wires the v6 pieces and leaves the v5 path untouched."""
import re
import sys
from pathlib import Path

import numpy as np
import pytest
import pandas as pd

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

import build_fresh_campaign_dataset as bf  # noqa: E402

SOURCE = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')


def test_the_builder_builds_only_v6():
    # SPEC-016 D-V6-76: v5 needed the building-type registry that was removed; only v6 is built, by default
    assert "'--dataset-version'" in SOURCE and "choices=('v6',)" in SOURCE and "default='v6'" in SOURCE


def test_the_v6_bess_is_the_lp_optimum_of_the_catalog_battery_and_is_always_gated():
    """SPEC-016 D-V6-116: no design rule; the LP optimizes the catalog battery and CityLearn v3 checks every BESS."""
    assert "'--bess-design-rule'" not in SOURCE and 'bess_rule_applies' not in SOURCE
    assert 'bess_design_rule' not in SOURCE and "design['bess_rule']" not in SOURCE
    assert "design['economics'] = sd.catalog_bess_economics(design['economics'], design['bess_model'])" in SOURCE
    assert "v6_size = bs.size_bess_lp(lp['bess_kwh'], design['bess_model'])" in SOURCE
    assert "gates['bess_shaves_peak']" in SOURCE and 'BESS_MIN_DELIVERED' in SOURCE
    assert not (REPO/'configs/dataset/bess_design_rule.yaml').exists()


def test_the_v6_mode_wires_every_v6_piece():
    for call in ('v6.site_schema(', 'v6.weather_frame(', 'distill_v6(', 'capped_block_flags(', 'write_ev_fleet(',
                 'write_bill_tariff_files(', 'peak_contrast(', 'add_dhw_storage(', 'hourly_carbon_intensity(',
                 'size_bess_lp(', 'bess_attributes(', "design['ev_planned_kwh_h']", 'redistill_peaks(',
                 "gates['peak_contrast']", 'DATASET_GATES_PATH'):
        assert call in SOURCE, call
    # SPEC-016 D-V6-109: no synthetic bill step is left (every site building has its own bills)
    for call in ('write_synthetic_bill(', 'synthetic_months('):
        assert call not in SOURCE, call
    assert re.search(r'\w_synthetic\b', SOURCE) is None   # no per-building synthetic bill module or helper
    # SPEC-016 D-V6-117: the build reads no legacy building table (with building types and the retired buildings) and writes no washing machine
    for name in ('generate_iquitos_dataset', 'SchemaBuilder', 'SupportFilesGenerator', 'sync_controlled_machines',
                 'dimension_ev_chargers', 'size_bess_optimal', 'remove_washing_machines('):
        assert name not in SOURCE, name


def test_no_step_after_the_distillation_turns_the_cooling_autosize_back_on():
    # FR-016.3: distill_v6 fixes each building's cooling power at capacity / design COP with autosize off. The former
    # fix_schema_cooling step ran after it and set autosize back on, so CityLearn resized the air conditioning from
    # the modelled demand and the splits froze that size (iquitos_v6_trial24 Building_0: 10.4 kW against 57.6 kW).
    assert 'import fix_schema_cooling' not in SOURCE and 'fsc.main()' not in SOURCE
    assert not (REPO/'tools/dataset/fix_schema_cooling.py').exists()
    assert "['autosize'] = True" not in SOURCE and '["autosize"] = True' not in SOURCE


def test_the_schema_skeleton_holds_only_the_site_buildings():
    # SPEC-016 D-V6-117: the skeleton is written from the site's buildings only, with no type, name or washing machine
    import build_v6_parts as v6
    schema = v6.site_schema([2, 12, 5], n_hours=48)
    assert list(schema['buildings']) == ['Building_2', 'Building_5', 'Building_12']
    assert schema['simulation_end_time_step'] == 47 and schema['electric_vehicles_def'] == {}
    for name, building in schema['buildings'].items():
        assert building['pricing'] == f"pricing_{name.split('_')[1]}.csv"
        assert set(building) == {'include', 'energy_simulation', 'weather', 'carbon_intensity', 'pricing',
                                 'inactive_observations', 'inactive_actions', 'cooling_device', 'pv'}
    assert not any('washing_machine' in key for key in (*schema['observations'], *schema['actions']))
    weather = pd.DataFrame({'T2M': [1.0, 2.0, 3.0], 'RH2M': [4.0, 5.0, 6.0], 'DHI': [7.0, 8.0, 9.0],
                            'DNI': [100.0, 200.0, 300.0], 'GHI': [8.5, 10.5, 8.0]})
    frame = v6.weather_frame(weather)
    assert list(frame['outdoor_dry_bulb_temperature_predicted_2']) == [3.0, 3.0, 3.0]
    # SPEC-016 D-V6-128: the direct component on the horizontal plane, GHI - DHI (never negative), not the DNI.
    assert list(frame['direct_solar_irradiance']) == [1.5, 2.5, 0.0]
    assert list(frame['diffuse_solar_irradiance'] + frame['direct_solar_irradiance']) == [8.5, 10.5, 9.0]
    assert list(frame['direct_solar_irradiance_predicted_1']) == [2.5, 0.0, 0.0]


def test_billed_load_of_a_building_without_washing_machines(tmp_path):
    hours = 48
    pd.DataFrame({'non_shiftable_load': np.ones(hours), 'cooling_demand': np.zeros(hours),
                  'dhw_demand': np.zeros(hours)}).to_csv(tmp_path/'Building_1.csv', index=False)
    schema = {'buildings': {'Building_1': {'cooling_device': {'attributes': {'efficiency': 0.3,
                                                                            'target_cooling_temperature': 8.5}}}}}
    parts = bf.as_billed_load(tmp_path, 1, schema, np.full(hours, 28.0))
    assert np.allclose(parts['machines'], 0.0) and np.allclose(parts['total'], 1.0)


def test_the_v6_shaving_check_uses_the_catalog_power_in_the_schema():
    # iquitos_v6_trial3: with bess_kw = capacity / max discharge time (v5) the check normalized its actions by a
    # power 2.4 times smaller than the schema's and Building_2/Building_3 delivered 78 % and 49 % of the shave; with the
    # catalog power every building delivered 100 % (rerun of citylearn_peak_shaving on trial3).
    assert "round(v6_size.nominal_power_kw, 3) if v6_size is not None" in SOURCE


def test_the_gated_shave_is_the_one_the_sized_battery_sustains_on_the_simulated_import():
    # SPEC-016 D-V6-116: the gate checks the shave the battery sustains on CityLearn's own import, with the curves of
    # the battery in the environment (here CityLearn's generic ones, to check that they are read).
    index = pd.date_range('2023-01-01', periods=48, freq='h')
    net = np.where(np.isin(index.hour, [18, 19, 20, 21, 22]), 10.0, 2.0)
    net[24 + 20] = 30.0
    # the battery of trial27 (seed 2024): round trip 0.79-0.902, power 0.655 of nominal at the 0.88 ceiling
    efficiency = [[0.0, 0.3, 0.7, 0.8, 1.0], [0.79, 0.835, 0.893, 0.902, 0.871]]
    power = [[0.0, 0.8, 1.0], [0.975, 0.925, 0.25]]
    # delivered = 100 x (0.88 - 0.2) x sqrt(0.79) = 60.44 kWh; past 20 kW the need is 5 S - 80
    shave = bf.simulated_shave_kw(net, capacity_kwh=100.0, power_kw=50.0, depth_of_discharge=0.8, soc_ceiling=0.88,
                                  index=index, power_efficiency_curve=efficiency, capacity_power_curve=power)
    assert shave == pytest.approx((100.0*0.68*0.79**0.5 + 80.0)/5.0, abs=1e-3)
    # with 30 kW nominal only 0.655 x 30 = 19.65 kW are available at the ceiling
    assert bf.simulated_shave_kw(net, capacity_kwh=100.0, power_kw=30.0, depth_of_discharge=0.8, soc_ceiling=0.88,
                                 index=index, power_efficiency_curve=efficiency,
                                 capacity_power_curve=power) == pytest.approx(30.0*0.655, abs=1e-3)
    assert "simulated[key] = simulated_shave_kw(" in SOURCE and "row['design_shaved_kw']" not in SOURCE


def test_the_shaving_fraction_is_measured_against_what_each_month_can_shave():
    """A month whose whole peak-block import is below the rule's shave and goes to 0 delivers all it can."""
    shaved = 6.84
    no_control = {'3': 9.15, '4': 6.01}
    assert bf.delivered_fraction_worst_month(no_control, {'3': 2.31, '4': 0.0}, shaved) == pytest.approx(1.0, abs=1e-3)
    assert bf.delivered_fraction_worst_month(no_control, {'3': 5.0, '4': 0.0}, shaved) == pytest.approx(4.15/6.84)
    assert bf.delivered_fraction_worst_month({'1': 9.0}, {'1': 9.0}, shaved) == 0.0
