"""SPEC-018 D-18.17 (C5): energy balance of the frozen evaluations from the verified step traces.

SYNTHETIC TRACES ONLY, written with step_trace.write_step_trace in tmp_path: no training and no CityLearn simulation.
The values are invented to check the formulas; none may be cited in the thesis.
"""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from uc3m.application.evaluation import step_trace as st
from uc3m.application.evaluation import thesis_energy as te

BUILDINGS = ('Building_0', 'Building_1')
STEPS = 6
SCHEMA = {'seconds_per_time_step': 3600, 'buildings': {
    'Building_0': {'original_id': 'Building_0', 'name': 'EDIFICIO CERO', 'electrical_storage': {'attributes': {'capacity': 100.0, 'initial_soc': 0.5}}},
    'Building_1': {'original_id': 'Building_1', 'name': 'EDIFICIO UNO', 'electrical_storage': {'attributes': {'capacity': 10.0, 'initial_soc': 0.0}}}}}
NET = {'Building_0': [5, -2, 3, -1, 4, 0], 'Building_1': [1, 1, -3, 2, 0, 2]}
PV = {'Building_0': [0, 4, 2, 3, 0, 0], 'Building_1': [0, 0, 5, 1, 0, 0]}
SOC = {'Building_0': [0.6, 0.4, 0.4, 0.7, 0.2, 0.2], 'Building_1': [0.0, 0.5, 1.0, 0.5, 0.5, 0.0]}
EV = {'Building_0': {'c1': [2, -1, 0, 3, -2, 0], 'c2': [0, 0, -4, 0, 1, 0]}, 'Building_1': {'c1': [0, 0, 0, 0, 0, 0]}}
PEAK = [0, 0, 0, 1, 1, 0]
OPEN = {'Building_0': np.array([0, 1, 1, 1, 0, 0], dtype=bool), 'Building_1': np.array([1, 1, 1, 1, 1, 0], dtype=bool)}


# Building_0 controls its AC, BESS and charger c1 (c2 has no action); Building_1 only its BESS.
ACTIONS = {'Building_0': ['cooling_device', 'electrical_storage', 'electric_vehicle_storage_c1'],
           'Building_1': ['electrical_storage']}


def _values(shift=0.0, gap=0.0):
    """Every load term of CityLearn's net consumption; the grid-side BESS closes the balance (+ ``gap`` breaks it)."""
    values = {}
    for b in BUILDINGS:
        values[f'{b}/net_power'] = [v + shift for v in NET[b]]
        ev = [sum(EV[b][c][t] for c in EV[b]) for t in range(STEPS)]
        values[f'{b}/bess_electricity'] = [NET[b][t] + shift + PV[b][t] - 1.0 - 0.5 - ev[t] + gap
                                           for t in range(STEPS)]
        values[f'{b}/non_shiftable_electricity'] = [1.0]*STEPS
        values[f'{b}/heating_electricity'] = [0.0]*STEPS
        values[f'{b}/dhw_electricity'] = [0.0]*STEPS
        values[f'{b}/washing_machine_electricity'] = [0.0]*STEPS
        values[f'{b}/pv_generation'] = PV[b]
        values[f'{b}/bess_soc'] = SOC[b]
        values[f'{b}/non_shiftable_load'] = [1.0]*STEPS
        values[f'{b}/cooling_electricity'] = [0.5]*STEPS
        values[f'{b}/peak_block'] = PEAK
        for channel, power in EV[b].items():
            values[f'{b}/ev_power/{channel}'] = power
    return values


def _evaluation(folder: Path, roles=('control', 'baseline', 'no_control'), seconds=3600, gap=0.0) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    traces = {}
    for index, role in enumerate(roles):
        candidate = {'control': 'policy', 'baseline': 'rbc', 'no_control': 'no_storage_reference'}[role]
        trace = st.build_step_trace(candidate, 'test_2025', '2025-01-01T00:00:00', seconds, BUILDINGS,
                                    _values(shift=float(index), gap=gap), {'action_names': ACTIONS})
        traces[role] = st.write_step_trace(folder, trace)
    (folder/'evaluation_manifest.json').write_text(json.dumps({'schema_version': 2, 'step_traces': traces}),
                                                   encoding='utf-8')
    return folder


def _hours(mask=OPEN):
    return {b: {'mask': mask.get(b), 'opening': 8, 'closing': 18, 'open_days': 'lunes a viernes',
                'reason': None if mask.get(b) is not None else 'sin horario'} for b in BUILDINGS}


def test_thesis_energy_import_minus_export_equals_the_sum_of_net_power(tmp_path):
    balance = te.evaluation_balance(_evaluation(tmp_path/'e'), SCHEMA, _hours())
    for role, shift in (('control', 0.0), ('baseline', 1.0), ('no_control', 2.0)):
        for b in BUILDINGS:
            row = balance['roles'][role]['buildings'][b]
            net = sum(v + shift for v in NET[b])
            assert row['grid_import_kwh'] - row['grid_export_kwh'] == pytest.approx(net)
            assert row['grid_import_kwh'] == pytest.approx(sum(max(v + shift, 0) for v in NET[b]))
        district = balance['roles'][role]['district']
        assert district['grid_import_kwh'] - district['grid_export_kwh'] == pytest.approx(
            sum(sum(v + shift for v in NET[b]) for b in BUILDINGS))
    diff = balance['difference_control_minus_no_control']['buildings']['Building_0']
    assert diff['grid_import_kwh'] == pytest.approx(
        balance['roles']['control']['buildings']['Building_0']['grid_import_kwh']
        - balance['roles']['no_control']['buildings']['Building_0']['grid_import_kwh'])


def test_thesis_energy_bess_throughput_is_the_sum_of_abs_delta_soc_times_the_schema_capacity(tmp_path):
    row = te.evaluation_balance(_evaluation(tmp_path/'e'), SCHEMA, _hours())['roles']['control']['buildings']
    soc0 = [0.5] + SOC['Building_0']
    delta = np.diff(soc0)
    assert row['Building_0']['bess_throughput_kwh'] == pytest.approx(np.abs(delta).sum()*100.0)
    assert row['Building_0']['bess_charge_kwh'] == pytest.approx(delta[delta > 0].sum()*100.0)
    assert row['Building_0']['bess_discharge_kwh'] == pytest.approx(-delta[delta < 0].sum()*100.0)
    assert row['Building_1']['bess_throughput_kwh'] == pytest.approx(np.abs(np.diff([0.0] + SOC['Building_1'])).sum()*10.0)


def test_thesis_energy_v2g_is_the_negative_charger_power_and_g2v_the_positive(tmp_path):
    row = te.evaluation_balance(_evaluation(tmp_path/'e'), SCHEMA, _hours())['roles']['control']['buildings']
    assert row['Building_0']['ev_g2v_kwh'] == pytest.approx(2 + 3 + 1)
    assert row['Building_0']['ev_v2g_kwh'] == pytest.approx(-(1 + 2 + 4))       # sign of the trace: V2G < 0
    assert row['Building_1']['ev_v2g_kwh'] == 0.0


def test_thesis_energy_pv_peak_and_operating_hours_partition_the_totals(tmp_path):
    row = te.evaluation_balance(_evaluation(tmp_path/'e'), SCHEMA, _hours())['roles']['control']['buildings']
    b0 = row['Building_0']
    assert b0['pv_generation_kwh'] == pytest.approx(9.0)
    # self-consumed PV = sum max(0, pv - export): 0, 4-2, 2, 3-1, 0, 0
    assert b0['pv_self_consumed_kwh'] == pytest.approx(6.0)
    for prefix in ('grid_import', 'net'):
        assert b0[f'{prefix}_peak_kwh'] + b0[f'{prefix}_offpeak_kwh'] == pytest.approx(b0[f'{prefix}_kwh'])
        assert b0[f'{prefix}_open_kwh'] + b0[f'{prefix}_closed_kwh'] == pytest.approx(b0[f'{prefix}_kwh'])
    assert b0['grid_import_open_kwh'] == pytest.approx(3.0)            # steps 1..3 open: imports 0, 3, 0
    assert b0['cooling_kwh'] == pytest.approx(3.0) and b0['non_shiftable_kwh'] == pytest.approx(6.0)


def test_thesis_energy_a_building_without_hours_is_marked_and_never_invented(tmp_path):
    hours = _hours({'Building_0': OPEN['Building_0']})
    balance = te.evaluation_balance(_evaluation(tmp_path/'e'), SCHEMA, hours)
    b1 = balance['roles']['control']['buildings']['Building_1']
    assert b1['grid_import_open_kwh'] is None and b1['grid_import_closed_kwh'] is None
    assert balance['roles']['control']['district']['grid_import_open_kwh'] is None


def test_thesis_energy_refuses_steps_that_are_not_hourly(tmp_path):
    with pytest.raises(ValueError, match='3600'):
        te.evaluation_balance(_evaluation(tmp_path/'e', seconds=1800), SCHEMA, _hours())


def test_thesis_energy_without_trace_is_incomplete_with_its_reason(tmp_path):
    folder = _evaluation(tmp_path/'e', roles=('control', 'baseline'))
    with pytest.raises(st.StepTraceMissing):
        te.evaluation_balance(folder, SCHEMA, _hours())
    attempts = [SimpleNamespace(stage='confirm', accepted=True, algorithm='HAPPO', scenario='E1', seed=1001,
                                treatment_id='t1', attempt_root=tmp_path/'a1')]
    (tmp_path/'a1'/'evaluation'/'test_2025').mkdir(parents=True)
    (tmp_path/'a1'/'evaluation'/'test_2025'/'evaluation_manifest.json').write_text(
        json.dumps({'step_traces': st.NOT_RECORDED}), encoding='utf-8')
    result = te.campaign_energy(attempts, 'test_2025', SCHEMA, _hours(), expected_attempts=108)
    assert result['status'] == 'incomplete'
    assert 't1' in result['missing_traces'] and 'StepTraceMissing' in result['missing_traces']['t1']
    assert '0 de 108' in result['reason'] and '1 sin traza' in result['reason']


def test_thesis_energy_campaign_means_over_seeds_with_buildings_by_code_and_name(tmp_path):
    attempts = []
    for seed in (1001, 1002):
        root = tmp_path/f'a{seed}'
        _evaluation(root/'evaluation'/'test_2025')
        attempts.append(SimpleNamespace(stage='confirm', accepted=True, algorithm='MATD3', scenario='E1', seed=seed,
                                        treatment_id=f't{seed}', attempt_root=root))
    result = te.campaign_energy(attempts, 'test_2025', SCHEMA, _hours(), expected_attempts=2)
    assert result['status'] == 'complete'
    row = next(r for r in result['rows'] if r['building'] == 'Building_0' and r['role'] == 'control'
               and r['quantity'] == 'grid_import_kwh')
    assert row['name'] == 'EDIFICIO CERO' and 'original_id' not in row and row['n_seeds'] == 2 and row['mean'] == pytest.approx(12.0)
    assert row['ci95'] is not None
    assert result['buildings']['Building_0']['hours'] == {'opening': 8, 'closing': 18, 'open_days': 'lunes a viernes'}
    assert 'mask' not in json.dumps(result['buildings'])


# --- audit 2026-12-05: every load term, controlled vs uncontrolled, closure ------------------------------------------

def test_controlled_and_uncontrolled_load_follow_each_building_s_own_actions(tmp_path):
    row = te.evaluation_balance(_evaluation(tmp_path/'e'), SCHEMA, _hours())['roles']['control']['buildings']
    bess0 = sum(NET['Building_0'][t] + PV['Building_0'][t] - 1.5 - EV['Building_0']['c1'][t] - EV['Building_0']['c2'][t]
                for t in range(STEPS))
    # Building_0: AC + BESS + charger c1 controlled; non-shiftable and charger c2 (no action) uncontrolled
    assert row['Building_0']['controlled_kwh'] == pytest.approx(0.5*STEPS + bess0 + sum(EV['Building_0']['c1']))
    assert row['Building_0']['uncontrolled_kwh'] == pytest.approx(1.0*STEPS + sum(EV['Building_0']['c2']))
    # Building_1: only its BESS; its AC has no action, so it is uncontrolled
    assert row['Building_1']['uncontrolled_kwh'] == pytest.approx(1.5*STEPS)
    for b in BUILDINGS:
        r = row[b]
        assert r['controlled_kwh'] + r['uncontrolled_kwh'] - r['pv_generation_kwh'] == pytest.approx(r['net_kwh'])
        assert abs(r['balance_residual_kwh']) < 1e-4 and r['heating_kwh'] == 0.0 and r['dhw_kwh'] == 0.0


def test_a_trace_whose_terms_do_not_add_up_is_refused(tmp_path):
    with pytest.raises(ValueError, match='do not add up'):
        te.evaluation_balance(_evaluation(tmp_path/'e', gap=0.5), SCHEMA, _hours())


def test_the_bill_by_role_is_read_from_the_report():
    payload = {'values': {'bill_cost_total': {'value': 10.0, 'baseline': 12.0}},
               'bill_by_role': {'control': {'energy_purchase_usd': 8.0, 'export_credit_usd': 1.0, 'buildings': {}},
                                'no_control_reference': {'energy_purchase_usd': 9.5, 'export_credit_usd': 0.0}}}
    out = te.bill_from_report(payload)
    assert out['by_role:energy_purchase_usd'] == {'control': 8.0, 'no_control_reference': 9.5}
    assert out['by_role:export_credit_usd']['control'] == 1.0 and 'by_role:buildings' not in out

def test_the_district_bess_sums_only_the_buildings_that_have_one(tmp_path):
    """Total audit 2026-12-08 (high): Building_7 and Building_12 of trial27 have no BESS; the district BESS
    throughput summed None and C5 never had it. Here Building_1 has no electrical storage."""
    schema = json.loads(json.dumps(SCHEMA))
    schema['buildings']['Building_1'].pop('electrical_storage')
    view = te.evaluation_balance(_evaluation(tmp_path/'e'), schema, _hours())['roles']['control']
    assert view['buildings']['Building_1']['bess_throughput_kwh'] is None
    assert view['district']['bess_throughput_kwh'] == pytest.approx(view['buildings']['Building_0']['bess_throughput_kwh'])


def test_the_pv_counts_as_replaced_diesel_on_site_exported_or_through_the_bess():
    """SPEC-015 D-M3-66 (owner, 2026-12-08): the PV replaces diesel whether consumed at once, exported or stored in the BESS and
    delivered later; the BESS energy charged from the grid (valley hours) earns no credit."""
    import numpy as np
    from uc3m.application.evaluation.co2_credits import pv_co2_credit
    ci = np.full(4, 0.8)
    # t0 noon: load 20, PV 50 -> 20 direct, 20 into the BESS, 10 exported (net -10)
    # t1 valley: no PV, load 10, the BESS charges 10 from the grid (net 20)
    # t2 evening: no PV, load 30, the BESS delivers 30 -> 20 of PV origin and 10 of grid origin (mixed pools 2:1)
    # t3 night: no PV, load 5, no BESS
    pv = np.array([50.0, 0.0, 0.0, 0.0])
    bess = np.array([20.0, 10.0, -30.0, 0.0])
    load = np.array([20.0, 10.0, 30.0, 5.0])
    net = load + bess - pv
    row = pv_co2_credit(net, pv, bess, ci)
    assert np.isclose(row['co2_avoided_pv_direct_kg'], 20*0.8)
    assert np.isclose(row['co2_avoided_pv_export_kg'], 10*0.8)
    assert np.isclose(row['co2_avoided_pv_via_bess_kg'], 20*0.8)
    assert np.isclose(row['co2_avoided_pv_kg'], 50*0.8)
    assert np.isclose(row['bess_grid_charge_kwh'], 10.0)
    # the grid-origin peak discharge (10) replaces the diesel its valley charge (10) burnt: no credit at a flat CI
    assert np.isclose(row['co2_bess_grid_shift_kg'], 0.0)
    # without a BESS the credit is the PV consumed or exported
    plain = pv_co2_credit(load - pv, pv, None, ci)
    assert np.isclose(plain['co2_avoided_pv_kg'], 50*0.8)


def test_the_carbon_credits_add_the_direct_ev_co2_to_the_indirect_pv_co2():
    """Owner, 2026-12-08: the carbon credits are the indirect CO2 (PV replacing diesel) plus the direct CO2 (EV km)."""
    from uc3m.application.evaluation import step_trace as st
    from uc3m.application.evaluation import thesis_energy as te
    assert 'ev_direct_co2_avoided' in st.BUILDING_QUANTITIES
    assert {'co2_avoided_ev_direct_kg', 'co2_credits_total_kg'} <= set(te.QUANTITIES)
