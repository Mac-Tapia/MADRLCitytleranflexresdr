"""SPEC-016 D-V6-116: the BESS of each building is the MicroGrids LP optimum for the catalog battery.

The LP optimizes the battery CityLearn v3 simulates (round trip, depth of discharge and kW/kWh of the first fully
declared model of CityLearn's catalog) with the cited investment; the optimum becomes whole catalog modules. The
dataset gate checks the flat shave the sized battery sustains (sustained_shave_kw).
"""
import math
import sys
from pathlib import Path

import numpy as np
import pytest

from uc3m.application.dataset import bess_sizing as bs

REPO = Path(__file__).resolve().parents[2]
CATALOG = REPO/'CityLearn/data/misc/battery_choices.yaml'
sys.path.insert(0, str(REPO/'tools/dataset'))
import size_der_microgrids as sd  # noqa: E402


def test_the_catalog_model_is_the_first_with_every_parameter_declared():
    model = bs.select_catalog_model(bs.load_battery_catalog(CATALOG))
    assert model.name == 'PowerPlus LiFe2433P'
    assert (model.capacity_kwh, model.nominal_power_kw, model.efficiency, model.depth_of_discharge) == \
        (3.3, 1.61, 0.96, 0.8)       # SPEC-016 D-V6-138: the datasheet's recommended shut-down SoC is 20 %
    # 14 %/year of the datasheet per hour, 0.14/8760 (audit 2026-12-04: the former 0.00159817 was 100 x that)
    assert model.loss_coefficient == pytest.approx(0.14/8760, rel=1e-3)


def test_the_gated_shave_is_the_one_the_battery_sustains_on_its_steepest_day():
    # the gate's shave: a steep day needs more energy above the monthly threshold than the mean day
    hours = np.arange(48)
    block = np.isin(hours % 24, [18, 19, 20, 21, 22])
    days = np.where(block, 10.0, 0.0).reshape(-1, 24)
    days[1, 18:23] = [10.0, 10.0, 40.0, 10.0, 10.0]
    # one month, 20 kWh deliverable: day 2 needs S, day 1 needs 5 x (S - 30) once S > 30, so S = 20
    shave = bs.sustained_shave_kw(days, month_of_day=np.zeros(2, dtype=int), deliverable_kwh=20.0, power_kw=50.0)
    assert shave == pytest.approx(20.0, abs=1e-3)
    # two months: each month is held against its own maximum (10 kW and 40 kW)
    shave = bs.sustained_shave_kw(days, month_of_day=np.array([1, 2]), deliverable_kwh=20.0, power_kw=50.0)
    assert shave == pytest.approx(4.0, abs=1e-3)                # month 1: 5 x S <= 20
    assert bs.sustained_shave_kw(days, month_of_day=np.zeros(2, dtype=int), deliverable_kwh=1e6,
                                 power_kw=15.0) == pytest.approx(15.0)       # never above the battery power
    assert bs.sustained_shave_kw(days, month_of_day=np.zeros(2, dtype=int), deliverable_kwh=0.0, power_kw=5.0) == 0.0


def test_the_lp_optimizes_the_catalog_battery_and_not_the_microgrids_example():
    model = bs.select_catalog_model(bs.load_battery_catalog(CATALOG))
    params = bs.lp_battery_parameters(model)
    assert params['charge_efficiency'] == pytest.approx(math.sqrt(0.96))
    assert params['discharge_efficiency'] == pytest.approx(math.sqrt(0.96))
    assert params['minimum_soc_fraction'] == pytest.approx(0.2)      # 1 - DoD (D-V6-138)
    assert params['max_discharge_time_h'] == pytest.approx(3.3/1.61)
    economics = sd.catalog_bess_economics(sd.load_economics(), model)
    bess = economics['bess']
    for key, value in params.items():
        assert bess[key]['value'] == pytest.approx(value) and bess[key]['status'] == 'catalog_datasheet'
    # pack + power conversion per kWh of the module (NREL ATB 2024, cited in der_economics.yaml)
    assert bess['capex_usd_per_wh']['value'] == pytest.approx((215.0 + 162.825*1.61/3.3)/1000.0)
    assert bess['om_fraction_of_capex_per_year']['value'] == 0.025 and bess['replacement_year']['value'] == 15
    raw = sd.load_economics()['bess']
    assert 'capex_usd_per_wh' not in raw and 'charge_efficiency' not in raw     # no upstream example value is left


def test_the_lp_optimum_becomes_whole_catalog_modules():
    model = bs.select_catalog_model(bs.load_battery_catalog(CATALOG))
    size = bs.size_bess_lp(364.8, model)
    assert size.units == round(364.8/3.3) == 111
    assert size.capacity_kwh == pytest.approx(111*3.3) and size.nominal_power_kw == pytest.approx(111*1.61)
    assert size.sizing_function == 'microgrids_lp' and size.required_kwh == pytest.approx(364.8)
    assert bs.size_bess_lp(2.0, model).units == 1          # an optimum of less than one module still installs one
    assert bs.size_bess_lp(0.4, model).units == 0          # below 1 kWh the LP installs no battery
    assert bs.size_bess_lp(-0.0, model).capacity_kwh == 0.0


def test_the_bess_starts_every_episode_at_its_recommended_floor():
    # SPEC-016 D-V6-138 (audit 2026-12-15): with DoD 0.8 an initial SOC of 0.0 started every episode below the
    # floor 1 - DoD, so the battery-health KPI counted hours the agent never caused.
    import build_v6_parts as parts
    model = bs.select_catalog_model(bs.load_battery_catalog(CATALOG))
    attributes = parts.bess_attributes(bs.size_bess_lp(23.1, model))
    assert attributes['depth_of_discharge'] == 0.8
    assert attributes['initial_soc'] == pytest.approx(1.0 - attributes['depth_of_discharge']) == pytest.approx(0.2)
