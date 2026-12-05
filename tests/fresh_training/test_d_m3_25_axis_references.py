"""SPEC-015 D-M3-25: each reward axis is normalized by its magnitude in the uncontrolled run.

The factura_v20 pilot measured the flexibility axis at ~94 % of the weighted reward and the cost axis at ~0.5 % under
E1 (0.60 flex / 0.25 cost / 0.15 CO2): the fixed kW references (25 kW peak, 15 kW ramp per building) did not follow
the district. With the references of the uncontrolled run, every axis has mean magnitude 1 without control, so its
mean weighted contribution is its matrix weight and the priority order of E1, E2 and E3 holds. The references are
data constants shared by every agent, so the team_mean payoff remains one identical-interest game.
"""
import numpy as np
import pytest

STEPS, BUILDINGS = 24*14, 3


def _series(seed=0):
    rng = np.random.default_rng(seed)
    hours = np.arange(STEPS) % 24
    nets, prices, carbons = [], [], []
    for b in range(BUILDINGS):
        size = (10.0, 80.0, 400.0)[b]
        solar = np.clip(np.sin((hours - 6)/12*np.pi), 0, None)*size*0.6
        nets.append(size*(0.6 + 0.4*(hours >= 18)) + rng.normal(0, size*0.05, STEPS) - solar)
        prices.append(np.where(hours >= 18, 0.25, 0.15))
        carbons.append(np.full(STEPS, 0.45))
    return nets, prices, carbons


def _reward(scenario):
    from citylearn.v3.reward import CityLearnV3MADRLRewardFunction
    return CityLearnV3MADRLRewardFunction({'central_agent': False, 'seconds_per_time_step': 3600},
                                          algorithm='MATD3', scenario=scenario)


def _run(reward, nets, prices, carbons):
    reward.reset()
    totals = {'weighted_flex': [], 'weighted_carbon': [], 'weighted_cost': []}
    # Mean magnitude per building, then the mean over buildings: with PV export the signs of the buildings differ.
    for t in range(STEPS):
        observations = [{'net_electricity_consumption': nets[b][t], 'electricity_pricing': prices[b][t],
                         'carbon_intensity': carbons[b][t], 'hour': t % 24 + 1} for b in range(BUILDINGS)]
        reward.calculate(observations)
        components = reward._last_component_breakdown['components']
        for key in totals:
            totals[key].append([c[key] for c in components])
    return {key[len('weighted_'):]: float(np.mean(np.abs(np.asarray(v)))) for key, v in totals.items()}


@pytest.mark.parametrize('scenario', ['E1', 'E2', 'E3'])
def test_without_control_each_axis_contributes_its_matrix_weight(scenario):
    nets, prices, carbons = _series()
    reward = _reward(scenario)
    reward.set_baseline_series(nets, prices, carbons)
    measured = _run(reward, nets, prices, carbons)
    for axis, weight in reward.axis_weights.items():
        assert measured[axis] == pytest.approx(weight, rel=1e-6)
    order = sorted(measured, key=measured.get, reverse=True)
    assert order == sorted(reward.axis_weights, key=reward.axis_weights.get, reverse=True)


def test_e1_follows_the_thesis_order_flexibility_cost_co2():
    reward = _reward('E1')
    assert reward.axis_weights == pytest.approx({'flex': 0.60, 'cost': 0.25, 'carbon': 0.15})


def test_the_references_are_data_constants_shared_by_every_agent():
    nets, prices, carbons = _series()
    reward = _reward('E1')
    refs = reward.set_baseline_series(nets, prices, carbons)
    assert refs['method'] == 'uncontrolled_mean_magnitude' and refs['steps'] == STEPS
    assert len(refs['carbon_term']) == len(refs['cost_term']) == BUILDINGS
    _run(reward, nets, prices, carbons)
    assert reward._baseline_refs == refs                  # an episode does not move them
    assert reward.metadata['axis_references'] == refs     # and they are recorded with the run


def test_the_team_payoff_stays_one_common_value():
    import inspect
    from citylearn.dec_pomdp import CityLearnDecPOMDPEnv
    assert inspect.signature(CityLearnDecPOMDPEnv.__init__).parameters['reward_aggregation'].default == 'team_mean'
    source = inspect.getsource(CityLearnDecPOMDPEnv)
    assert 'set_baseline_series' in source and 'uncontrolled_net_series' in source


def test_a_building_without_bill_tariff_keeps_its_cost_axis_at_its_weight():
    """Without a bill tariff cost_net carries 1/2 of the axis instead of 1/3; the reference follows it."""
    nets, prices, carbons = _series()
    reward = _reward('E3')
    reward.set_baseline_series(nets, prices, carbons)
    measured = _run(reward, nets, prices, carbons)
    assert measured['cost'] == pytest.approx(reward.axis_weights['cost'], rel=1e-6)


def _bill_series(peak_from=18, peak_to=23):
    hours = np.arange(STEPS) % 24
    months = 1 + (np.arange(STEPS) >= STEPS//2)          # two billing months: the block peak resets between them
    block = ((hours >= peak_from) & (hours <= peak_to)).astype(float)
    # SPEC-016 D-V6-64: the replay prices the demand charge in currency with the same rate the observation carries.
    rate = np.full(STEPS, DEMAND_RATE)
    return [{'peak_block': block, 'month': months, 'rate': rate} for _ in range(BUILDINGS)]


DEMAND_RATE = 12.0


def _run_with_bill(reward, nets, prices, carbons, bill):
    """Replays the BillTracker rule: in block hours the month peak rises to the net, and resets each month."""
    reward.reset()
    totals = {'weighted_flex': [], 'weighted_carbon': [], 'weighted_cost': []}
    peaks, current = [0.0]*BUILDINGS, [None]*BUILDINGS
    for t in range(STEPS):
        observations = []
        for b in range(BUILDINGS):
            if bill[b]['month'][t] != current[b]:
                peaks[b], current[b] = 0.0, bill[b]['month'][t]
            observations.append({'net_electricity_consumption': nets[b][t], 'electricity_pricing': prices[b][t],
                                 'carbon_intensity': carbons[b][t], 'hour': t % 24 + 1,
                                 'bill_month_block_peak_kw': peaks[b],
                                 'bill_in_peak_block': float(bill[b]['peak_block'][t]),
                                 'bill_demand_usd_kw_month': DEMAND_RATE})
        reward.calculate(observations)
        for b in range(BUILDINGS):
            if bill[b]['peak_block'][t] > 0.5:
                peaks[b] = max(peaks[b], float(nets[b][t]))
        components = reward._last_component_breakdown['components']
        for key in totals:
            totals[key].append([c[key] for c in components])
    return {key[len('weighted_'):]: float(np.mean(np.abs(np.asarray(v)))) for key, v in totals.items()}


@pytest.mark.parametrize('scenario', ['E1', 'E2', 'E3'])
def test_with_demand_billing_each_axis_still_contributes_its_matrix_weight(scenario):
    """D-M3-25 (audit A1): the cost reference includes cost_peak_billing replayed on the uncontrolled run."""
    nets, prices, carbons = _series()
    bill = _bill_series()
    reward = _reward(scenario)
    refs = reward.set_baseline_series(nets, prices, carbons, bill_series=bill)
    assert len(refs['cost_axis']) == len(refs['carbon_import_term']) == BUILDINGS
    measured = _run_with_bill(reward, nets, prices, carbons, bill)
    for axis, weight in reward.axis_weights.items():
        assert measured[axis] == pytest.approx(weight, rel=1e-6)


def test_carbon_of_imports_has_its_own_reference():
    """D-M3-25 (audit A6): carbon_ci_import is normalized by the uncontrolled imported carbon, not by the net one."""
    nets, prices, carbons = _series()
    reward = _reward('E2')
    refs = reward.set_baseline_series(nets, prices, carbons)
    for b in range(BUILDINGS):
        imported = np.clip(nets[b], 0, None)
        assert refs['carbon_import_term'][b] == pytest.approx(float(np.mean(imported*carbons[b])), rel=1e-6)


def test_a_bill_series_of_the_wrong_length_is_rejected():
    nets, prices, carbons = _series()
    with pytest.raises(ValueError):
        _reward('E1').set_baseline_series(nets, prices, carbons, bill_series=_bill_series()[:1])
