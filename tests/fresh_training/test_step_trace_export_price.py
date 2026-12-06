"""Export price in the KPI trace and in the per-step trace (SPEC-016 D-V6-69, SPEC-018 D-18.9).

_physical_trace carries, per building, 'export_price' = Building.electricity_export_pricing (citylearn.v3.
export_tariff), declared in USD/kWh beside 'price'; kpi_contract energy_cost settles an exported kWh at it. The
per-step trace (version 3) records the same series. The real 48-step episodes of test_step_trace run on the
configured dataset, iquitos_v6_trial27, which declares export_tariff (the effective busbar price capped at the
purchase price, D-V6-121); a dataset without it (trial14 and earlier) keeps net billing, export price equal to the purchase price. The settlement itself
is checked on a stub core whose export price differs from the purchase price.
"""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from tests.fresh_training.test_step_trace import real_evaluation, wp_alg_interface  # noqa: F401

NET = [2.0, -3.0, 1.0, -1.0]
PRICE = [0.2, 0.2, 0.25, 0.25]
EXPORT = [0.09, 0.08, 0.09, 0.07]


def _core(tmp_path, export):
    (tmp_path/'split_manifest.json').write_text(json.dumps(
        {'splits': [{'split_id': 'train_2023', 'start': '2023-01-02T00:00:00'}]}), encoding='utf-8')
    (tmp_path/'provenance.json').write_text(json.dumps({'billing_currency': 'PEN', 'pen_per_usd': 3.7}),
                                           encoding='utf-8')
    building = SimpleNamespace(
        name='Building_0', net_electricity_consumption=np.array(NET), electric_vehicle_chargers=[],
        electrical_storage=SimpleNamespace(energy_balance=np.zeros(len(NET))),
        pricing=SimpleNamespace(electricity_pricing=np.array(PRICE)),
        electricity_export_pricing=np.array(export),
        carbon_intensity=SimpleNamespace(carbon_intensity=np.full(len(NET), 0.5)))
    # A CityLearnEnv always carries its schema; D-V6-74 reads the inventory number of each building from it.
    return SimpleNamespace(buildings=[building], schema={'buildings': {'Building_0': {'original_id': 'Building_0'}}})


def test_energy_cost_settles_the_export_at_the_export_price(tmp_path):
    from uc3m.adapters.citylearn.policy_inference import _physical_trace
    from uc3m.application.evaluation.kpi_contract import _quantity
    trace, _, _ = _physical_trace(_core(tmp_path, EXPORT), len(NET), tmp_path, 'train_2023')
    assert trace.units['export_price'] == 'USD/kWh' == trace.units['price']
    assert trace.series_by_building['Building_0']['export_price'] == pytest.approx(EXPORT)
    by_hand = 2.0*0.2 + (-3.0)*0.08 + 1.0*0.25 + (-1.0)*0.07          # import at the price, export at its own
    net_billing = sum(p*c for p, c in zip(NET, PRICE))                 # every kWh at the purchase price
    assert _quantity(trace, 'energy_cost') == pytest.approx(by_hand)
    assert abs(by_hand - net_billing) > 0.1
    # The export price is an exogenous signal: another export tariff is another episode for the comparison.
    other, _, _ = _physical_trace(_core(tmp_path, PRICE), len(NET), tmp_path, 'train_2023')
    assert other.exogenous_hash != trace.exogenous_hash
    # Without an export tariff (export price = purchase price, trial14) the settlement is net billing.
    assert _quantity(other, 'energy_cost') == pytest.approx(net_billing)


def test_the_real_episode_records_the_export_price(tmp_path_factory):
    """The export price of the configured dataset, in the KPI trace and in the step trace alike: with export_tariff
    (trial15, D-V6-69) it is the effective busbar price (D-V6-121), never above the purchase price and below it in some hour;
    without it, net billing (citylearn.v3.export_tariff.NET_BILLING_SOURCE), equal to the purchase price."""
    import yaml
    from tests.fresh_training.test_step_trace import REPO
    config = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
    schema = json.loads((REPO/config['dataset_root']/'splits/train_2023/schema.json').read_text(encoding='utf-8'))
    declared = schema.get('export_tariff') is not None
    from uc3m.application.evaluation.step_trace import STEP_TRACE_VERSION, read_step_trace
    traced = real_evaluation(tmp_path_factory.mktemp('step_trace'))[0]
    assert STEP_TRACE_VERSION == 3
    for run in traced.runs:
        trace = read_step_trace(traced.folder, run.policy)
        for building in trace.buildings:
            series = run.trace.series_by_building[building]
            export, price = np.asarray(series['export_price']), np.asarray(series['price'])
            if declared:
                assert np.all(export <= price + 1e-12) and np.any(export < price - 1e-9)
            else:
                assert series['export_price'] == series['price']
            np.testing.assert_array_equal(trace.series(building, 'export_price'),
                                          np.asarray(series['export_price'], dtype=np.float32))
            assert trace.meta[f'{building}/export_price']['unit'] == 'USD/kWh'
