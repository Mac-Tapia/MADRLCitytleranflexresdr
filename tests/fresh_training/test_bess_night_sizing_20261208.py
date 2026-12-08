"""SPEC-016 D-V6-130 (owner, 2026-12-08): the BESS covers the design night with the PV surplus of the day."""
import numpy as np

from uc3m.application.dataset import bess_sizing as bs

MODEL = bs.BatteryModel('test', capacity_kwh=10.0, nominal_power_kw=5.0, efficiency=0.81, depth_of_discharge=0.9,
                        loss_coefficient=0.0)


def _day(pv_noon, load):
    pv = np.zeros(24)
    pv[8:16] = pv_noon
    return pv, np.full(24, load)


def test_the_night_is_the_deficit_after_the_last_surplus_hour_limited_by_the_stored_surplus():
    pv, load = _day(10.0, 2.0)                      # 8 h x 8 kWh surplus = 64 kWh; night deficit 2 kWh/h
    pv2, load2 = _day(10.0, 2.0)
    nights = bs.night_requirement_kwh(np.r_[pv, pv2], np.r_[load, load2], np.zeros(48),
                                      charge_efficiency=0.9, discharge_efficiency=0.9)
    # day 0: night = hours 16..23 of day 0 and 0..7 of day 1 = 16 h x 2 kWh
    assert np.isclose(nights[0], 32.0)
    small = bs.night_requirement_kwh(np.r_[_day(2.5, 2.0)[0], pv2], np.r_[load, load2], np.zeros(48),
                                     charge_efficiency=0.9, discharge_efficiency=0.9)
    assert np.isclose(small[0], 8*0.5*0.9*0.9)      # only the stored surplus can be delivered


def test_the_ev_is_part_of_the_night_and_a_day_without_surplus_needs_nothing():
    pv, load = _day(10.0, 2.0)
    ev = np.zeros(24)
    ev[18:20] = 3.0
    with_ev = bs.night_requirement_kwh(np.r_[pv, pv], np.r_[load, load], np.r_[ev, ev],
                                       charge_efficiency=1.0, discharge_efficiency=1.0)
    assert np.isclose(with_ev[0], 32.0 + 6.0)
    none = bs.night_requirement_kwh(np.zeros(48), np.full(48, 2.0), np.zeros(48),
                                    charge_efficiency=1.0, discharge_efficiency=1.0)
    assert not none.any()


def test_the_night_size_never_reduces_the_lp_battery_and_rounds_up_to_modules():
    pv, load = _day(10.0, 2.0)
    pv_y, load_y = np.tile(pv, 10), np.tile(load, 10)
    lp = bs.size_bess_lp(10.0, MODEL)
    night = bs.size_bess_night(pv_y, load_y, np.zeros(240), MODEL, lp)
    assert night.sizing_function == 'night_coverage' and night.units > lp.units
    assert night.capacity_kwh*0.9*MODEL.depth_of_discharge >= 32.0 - 1e-6
    big_lp = bs.size_bess_lp(500.0, MODEL)
    assert bs.size_bess_night(pv_y, load_y, np.zeros(240), MODEL, big_lp) is big_lp
