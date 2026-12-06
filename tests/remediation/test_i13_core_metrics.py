"""Analytical counterexamples, not measured campaign results."""
import pytest

from uc3m.reward.term_telemetry import RewardTelemetryRecorder


def test_telemetry_sums_per_building_rates_and_refuses_a_fake_district_price():
    recorder = RewardTelemetryRecorder()
    recorder._series = {
        0: dict(net=[1., 2.], baseline=[3., 4.], price=[.1, .2], carbon=[.5, .6]),
        1: dict(net=[1., 2.], baseline=[2., 3.], price=[.3, .4], carbon=[.7, .8]),
    }
    result = recorder._episode_indicators()
    district = result['district']
    assert district['electricity_cost_total'] == pytest.approx(1.6)
    assert district['electricity_cost_delta'] == pytest.approx(-1.3)
    assert district['carbon_emissions_total'] == pytest.approx(4.)
    assert district['carbon_emissions_delta'] == pytest.approx(-3.7)
    assert district['price_signal_deviation'] is None
    assert result['unavailable']['district.price_signal_deviation'] == 'heterogeneous_building_prices'
