"""SPEC-017 FR-017.6: the 5R1C building of the v3 layer heats a cold site; Iquitos (no heating) is unchanged."""
from types import SimpleNamespace

import numpy as np
import pytest

from citylearn.v3 import thermal as th

STEPS = 4


class Heater:
    """Electric heater: thermal output = efficiency x electric power (not a heat pump)."""
    nominal_power = 50.0

    def get_max_output_power(self, max_electric_power):
        return 0.95*max_electric_power


class Building:
    """The ISO13790Building methods under test on a minimal building (no dataset, no simulator)."""
    update_heating_demand = th.ISO13790Building.update_heating_demand
    update_indoor_dry_bulb_temperature = th.ISO13790Building.update_indoor_dry_bulb_temperature
    _controls_heating = th.ISO13790Building._controls_heating
    _heating_thermostat_limit_kwh = th.ISO13790Building._heating_thermostat_limit_kwh
    _drivers = th.ISO13790Building._drivers

    def __init__(self, *, outdoor=2.0, hvac_mode=2, actions=('heating_device',), heater=True, data_heating=0.0):
        self.dynamics = th.ISO13790Dynamics(floor_area_m2=500.0, envelope_w_m2k=1.5, solar_aperture_fraction=0.02,
                                            ventilation_m3_s=0.2, set_point=21.0, pressure_kpa=65.0)
        self.dynamics.theta_m = 12.0
        self.active_actions = set(actions)
        self.simulate_dynamics = True
        self.heating_device = Heater() if heater else None
        self.algorithm_action_based_time_step_hours_ratio = 1.0
        self.time_step = 0

        def series(value):
            return np.full(STEPS, value, dtype=np.float32)

        self.weather = SimpleNamespace(outdoor_dry_bulb_temperature=series(outdoor),
                                       diffuse_solar_irradiance=series(0.0), direct_solar_irradiance=series(0.0),
                                       outdoor_relative_humidity=series(60.0))
        self.energy_simulation = SimpleNamespace(
            hvac_mode=np.full(STEPS, hvac_mode), heating_demand=series(data_heating),
            heating_demand_without_control=series(0.0), cooling_demand=series(0.0),
            cooling_demand_without_control=series(0.0), comfort_band=None, occupant_count=series(0.0),
            non_shiftable_load=series(0.0), indoor_dry_bulb_temperature=series(12.0))


def _indoor(building, action):
    building.update_heating_demand(action)
    building.update_indoor_dry_bulb_temperature()
    return float(building.energy_simulation.indoor_dry_bulb_temperature[0])


def test_heating_warms_a_cold_building_and_costs_heat():
    off, on = Building(), Building()
    assert _indoor(on, 1.0) > _indoor(off, 0.0) + 1.0
    assert float(on.energy_simulation.heating_demand[0]) > 0.0
    assert float(off.energy_simulation.heating_demand[0]) == 0.0


def test_thermostat_stops_heating_at_set_point_plus_band():
    building = Building()
    building.heating_device.nominal_power = 5000.0          # oversized: only the thermostat can stop it
    air = _indoor(building, 1.0)
    assert air == pytest.approx(21.0 + th.DEFAULT_COMFORT_BAND_C, abs=1e-2)
    assert float(building.energy_simulation.heating_demand[0]) < 0.95*5000.0


def test_cooling_mode_or_no_heating_device_keeps_the_data_value():
    for building in (Building(hvac_mode=1, data_heating=3.0), Building(actions=('cooling_device',), data_heating=3.0),
                     Building(heater=False, data_heating=3.0)):
        building.update_heating_demand(1.0)
        assert float(building.energy_simulation.heating_demand[0]) == pytest.approx(3.0)


def test_uncontrolled_heating_series_never_drives_the_air():
    # Iquitos (SPEC-016): without a controlled heating device the 5R1C ignores the heating column, as before.
    plain = Building(actions=('cooling_device',), data_heating=0.0)
    with_data = Building(actions=('cooling_device',), data_heating=30.0)
    plain.update_indoor_dry_bulb_temperature()
    with_data.update_indoor_dry_bulb_temperature()
    assert float(with_data.energy_simulation.indoor_dry_bulb_temperature[0]) == pytest.approx(
        float(plain.energy_simulation.indoor_dry_bulb_temperature[0]))
