"""SPEC-016 T1 of docs/plans/modulo3b_iquitos_v6.md: chargers and EVs of the queue into a CityLearn schema.

Every charger of the plan gets its ChargerSimulation CSV and its schema entry; every EV id in a CSV exists in
electric_vehicles_def with its class battery; only pickups discharge (V2L 6.6 kW, D-V6-32); mode, connector and
standard come from the class (D-V6-33); battery and charger parameters from D-V6-34; CityLearn v3 loads it.
"""
import json
import shutil
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

from buildingcsv_inputs import load_building_inventory  # noqa: E402
import building_ids as bi  # noqa: E402
import write_ev_v6 as wv  # noqa: E402
from uc3m.application.dataset import ev_queue as q  # noqa: E402
from uc3m.application.dataset import ev_sizing as es  # noqa: E402
from uc3m.application.dataset import operation as op  # noqa: E402

RULES = es.load_ev_rules(REPO/'configs/dataset/ev_v6.yaml')
OPERATIONS = op.site_operations()     # SPEC-016 D-V6-76: each building's own operation block, no type
INVENTORY = load_building_inventory()
PLANS = es.district_ev_plan(INVENTORY, RULES)
YEAR = [date(2023, 1, 1) + timedelta(days=d) for d in range(365)]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SPLIT = REPO/CAMPAIGN['dataset_root']/'splits/train_2023'
# SPEC-016 D-V6-74, D-V6-118: one building code; the fixture writes a synthetic schema keyed Building_<k>.
W03, W17 = 'Building_1', 'Building_13'
Building_1, Building_13 = W03, W17


def _schema(buildings):
    return {'buildings': {f'Building_{b}': {'chargers': {'old_charger': {}}} for b in buildings},
            'electric_vehicles_def': {'EV_OLD': {}}}


@pytest.fixture(scope='module')
def written(tmp_path_factory):
    out = tmp_path_factory.mktemp('ev')
    schema = _schema((1, 13))
    report = wv.write_ev_fleet(out, schema, plans={b: PLANS[b] for b in (1, 13)}, operations=OPERATIONS, rules=RULES,
                               days=YEAR)
    return out, schema, report


def test_every_charger_gets_its_csv_and_schema_entry_and_old_ones_are_replaced(written):
    out, schema, report = written
    for b in (1, 13):
        chargers = schema['buildings'][f'Building_{b}']['chargers']
        assert 'old_charger' not in chargers and len(chargers) == report[b]['chargers']
        # physical units never outnumber the vehicles (sockets may: a pickup keeps its socket, D-V6-42)
        assert 0 < sum(report[b]['physical_chargers'].values()) <= PLANS[b].vehicles
        assert report[b]['epbd_points'] == PLANS[b].chargers
        for name, entry in chargers.items():
            frame = pd.read_csv(out/entry['charger_simulation'])
            assert list(frame.columns) == list(q.CHARGER_COLUMNS) + [q.TRIP_COLUMN] and len(frame) == 8760, name
    assert 'EV_OLD' not in schema['electric_vehicles_def']
    assert sum(report[1]['class_chargers'].values()) == report[1]['chargers'] and set(report[1]['load_factor']) == set(es.CLASSES)


def test_every_ev_of_the_arrivals_exists_with_its_class_battery(written):
    out, schema, report = written
    evs = schema['electric_vehicles_def']
    # D-V6-86: the schema declares the pool of each class (Poisson 99.9 % quantile of the planned daily arrivals)
    pools = [n for b in (1, 13) for n in report[b]['daily_arrivals']['pool'].values()]
    assert len(evs) == sum(pools) >= PLANS[1].vehicles + PLANS[13].vehicles
    for b in (1, 13):
        # D-V6-90: the vehicles come from the arrivals table (the sockets are filled online by CityLearn)
        arrivals = pd.read_csv(out/schema['buildings'][f'Building_{b}']['electric_vehicle_arrivals'])
        for ev, kind in arrivals[['electric_vehicle_id', 'vehicle_class']].drop_duplicates().itertuples(index=False):
            assert evs[ev]['vehicle_class'] == kind
            if True:
                battery = evs[ev]['battery']['attributes']
                assert battery['capacity'] == RULES['classes'][kind]['battery_kwh']['value'], ev
                assert battery['efficiency'] == 0.92 and battery['depth_of_discharge'] == 0.80
                assert battery['capacity_loss_coefficient'] == 1e-5
                # D-V6-71: the EV self-discharge comes from ev_v6.yaml, not a constant of the writer
                assert battery['loss_coefficient'] == RULES['battery_and_charger']['loss_coefficient_per_hour']['value']


def test_the_online_queue_contract_is_written(written):
    # D-V6-90 (owner, 2026-12-05): sockets all AWAY, one arrivals table per building with every drawn session, each
    # EV with its driver's threshold and class, the class parameters, the reserve and the queue mode in the schema
    out, schema, report = written
    assert schema['electric_vehicle_queue'] == 'online' and schema['electric_vehicle_arrival_soc'] == 'endogenous'
    assert schema['electric_vehicle_plug_reserve_soc'] == q.PLUG_RESERVE_SOC
    assert schema['electric_vehicle_queue_rest_steps'] == int(q._value(RULES['queue_rules']['free_hours_between_sessions']))
    for kind, params in schema['electric_vehicle_classes'].items():
        spec = q.vehicle_class(kind, RULES)
        assert params == {'battery_kwh': spec.battery_kwh, 'session_kwh': spec.session_kwh,
                          'stays_connected': spec.stays_connected,
                          # D-V6-97: the factors of the direct CO2 avoided, from ev_v6.yaml
                          'kwh_per_km': RULES['classes'][kind]['kwh_per_km']['value'],
                          # D-V6-123: times the fossil volume share of the class fuel (Diesel B5 0.95)
                          'tailpipe_co2_kg_per_km': RULES['classes'][kind]['tailpipe_co2_kg_per_km']['value']
                          * RULES['fuel_fossil_share'][RULES['class_fuel'][kind]]['value'],
                          # D-V6-134: the pickup leaves at its recommended minimum plus its round trip
                          **({'departure_soc': 1.0 - RULES['battery_and_charger']['battery_depth_of_discharge']['value']
                              + spec.session_kwh/spec.battery_kwh} if kind == 'pickup' else {})}
    assert schema['electric_vehicle_classes']['pickup']['tailpipe_co2_kg_per_km'] == pytest.approx(0.249*0.95)
    assert schema['electric_vehicle_classes']['moto']['tailpipe_co2_kg_per_km'] == pytest.approx(0.0481)
    for b in (1, 13):
        entry = schema['buildings'][f'Building_{b}']
        assert entry['electric_vehicle_arrivals'] == f'ev_arrivals_Building_{b}.csv'
        arrivals = pd.read_csv(out/entry['electric_vehicle_arrivals'])
        assert list(arrivals.columns) == list(wv.ARRIVAL_COLUMNS)
        keys = list(zip(arrivals['arrival_step'], arrivals['electric_vehicle_id']))
        assert keys == sorted(keys) and (arrivals['departure_step'] > arrivals['arrival_step']).all()
        assert (arrivals['trip_kwh'] > 0).all() and arrivals['arrival_step'].between(0, 8759).all()
        assert len(arrivals) == sum(report[b]['daily_arrivals']['sessions'].values())
        assert report[b]['queue_estimate'] == 'offline_fifo_nominal_charging'
        for charger in entry['chargers'].values():
            frame = pd.read_csv(out/charger['charger_simulation'])
            assert set(frame['electric_vehicle_charger_state']) == {q.AWAY}
            assert set(frame['electric_vehicle_id']) == {'NONE'} and not frame[q.TRIP_COLUMN].any()
        for ev in set(arrivals['electric_vehicle_id']):
            assert 0.0 <= schema['electric_vehicles_def'][ev]['plug_in_threshold_soc'] <= 1.0


def test_ev_self_discharge_is_declared_in_ev_v6_yaml_as_an_assumed_constant():
    # D-V6-71: 14 % per annum per hourly step, assumed by analogy with the PowerPlus LiFe2433P of the BESS catalogue
    raw = yaml.safe_load((REPO/'configs/dataset/ev_v6.yaml').read_text(encoding='utf-8'))
    entry = raw['battery_and_charger']['loss_coefficient_per_hour']
    assert entry['value'] == pytest.approx(0.14/8760, rel=1e-12)
    assert entry['origin'] == 'assumption' and 'LiFe2433P' in entry['source'] and 'FIXED CONSTANT' in entry['source']
    assert not hasattr(wv, 'EV_LOSS_COEFFICIENT_PER_HOUR')
    assert wv.ev_loss_coefficient_per_hour(RULES) == entry['value']
    with pytest.raises(KeyError, match='loss_coefficient_per_hour'):
        wv.ev_loss_coefficient_per_hour({'battery_and_charger': {}})


def test_only_pickups_discharge_and_equipment_follows_the_class(written):
    _, schema, _ = written
    for entry in schema['buildings'][W03]['chargers'].values():
        kind, hardware, attributes = entry['hardware']['vehicle_class'], entry['hardware'], entry['attributes']
        charging = RULES['classes'][kind]['charging']
        assert hardware['charging_mode'] == f"IEC_61851-1_Mode_{charging['mode']}_AC"
        assert hardware['connector'] == charging['connector'] and hardware['direction'] == charging['direction']
        assert attributes['max_charging_power'] == RULES['classes'][kind]['charge_kw']['value']
        assert attributes['efficiency'] == 0.95
        expected_discharge = 6.6 if kind == 'pickup' else 0.0
        assert attributes['max_discharging_power'] == pytest.approx(expected_discharge)
        assert attributes['min_charging_power'] == pytest.approx(1.32 if attributes['max_charging_power'] >= 1.32
                                                                 else 0.0)


def test_citylearn_v3_loads_and_steps_the_written_fleet(tmp_path):
    from citylearn.v3.environment import make_citylearn_v3_env
    split = tmp_path/'train_2023'
    shutil.copytree(SPLIT, split)
    schema = json.loads((split/'schema.json').read_text(encoding='utf-8'))
    wv.write_ev_fleet(split, schema, plans={1: PLANS[1]}, operations=OPERATIONS, rules=RULES,
                      days=YEAR, keep_others=True)
    (split/'schema.json').write_text(json.dumps(schema), encoding='utf-8')
    env = make_citylearn_v3_env(schema_path=split/'schema.json', scenario='E1', seed=0, episode_time_steps=24)
    try:
        observations, _ = env.reset()
        actions = {a: np.zeros(env.action_space(a).shape, dtype=np.float32) for a in env.possible_agents}
        _, rewards, _, _, _ = env.step(actions)
        assert all(np.isfinite(float(r)) for r in rewards.values())
        b3 = next(b for b in env.env.buildings if b.name == Building_1)
        written = schema['buildings'][Building_1]['chargers']
        assert len(b3.electric_vehicle_chargers) == len(written)
        pickups = [c for c in b3.electric_vehicle_chargers if c.max_discharging_power > 0]
        assert len(pickups) == sum(1 for e in written.values() if e['hardware']['vehicle_class'] == 'pickup')
        assert all(c.max_discharging_power == pytest.approx(6.6) for c in pickups)
    finally:
        env.close()


def test_charger_csv_names_follow_the_pattern_the_integrity_audit_reads(written):
    # The CSV integrity audit and the orphan cleaner only see charger_*.csv (failure of iquitos_v6_trial2).
    out, schema, _ = written
    referenced = {e['charger_simulation'] for name in (W03, W17) for e in schema['buildings'][name]['chargers'].values()}
    assert referenced and all(name.startswith('charger_') and name.endswith('.csv') for name in referenced)
    assert referenced <= {p.name for p in out.glob('charger_*.csv')}


def test_ev_battery_curves_are_fixed_so_the_departure_soc_is_reachable(written):
    # Without curves CityLearn draws random ones that cut the power near full (energy_model.py); P-V6-22 fixes
    # them flat at the class power and battery efficiency, the assumption the queue's charging time uses.
    _, schema, _ = written
    for ev in schema['electric_vehicles_def'].values():
        attributes = ev['battery']['attributes']
        assert attributes['capacity_power_curve'] == [[0.0, 1.0], [1.0, 1.0]]
        assert attributes['power_efficiency_curve'] == [[0.0, 0.92], [1.0, 0.92]]
    hardware = next(iter(schema['buildings'][W03]['chargers'].values()))['hardware']
    assert hardware['socket_count_per_physical_unit'] == RULES['charging_unit']['sockets_per_unit']['value']


def test_citylearn_v3_carries_the_real_soc_between_sessions(tmp_path):
    # D-V6-41: with electric_vehicle_arrival_soc = endogenous, a vehicle arrives with its last real SOC minus the
    # trip energy, not with a fixed SOC, and no random drift while away. With zero actions nothing charges, so each
    # arrival is emptier than the last. D-V6-90: the connections are those of CityLearn's online queue, whose
    # sessions carry the trip energy deducted at each connection (trips made parked or unserved included).
    from citylearn.v3.environment import make_citylearn_v3_env
    split = tmp_path/'train_2023'
    shutil.copytree(SPLIT, split)
    schema = json.loads((split/'schema.json').read_text(encoding='utf-8'))
    wv.write_ev_fleet(split, schema, plans={1: PLANS[1]}, operations=OPERATIONS, rules=RULES,
                      days=YEAR, keep_others=True)
    assert schema['electric_vehicle_arrival_soc'] == 'endogenous'
    schema['service_guard'] = False   # a zero action must not charge; the guard (D-V6-140) covers the departure SOC
    (split/'schema.json').write_text(json.dumps(schema), encoding='utf-8')
    capacity = RULES['classes']['moto']['battery_kwh']['value']
    steps = 24*28
    env = make_citylearn_v3_env(schema_path=split/'schema.json', scenario='E1', seed=0, episode_time_steps=steps)
    try:
        env.reset()
        zero = {a: np.zeros(env.action_space(a).shape, dtype=np.float32) for a in env.possible_agents}
        for _ in range(steps - 2):
            env.step(zero)
        core = env.env._online_ev_queue.core
        connected = [s for s in core.sessions if s.building == Building_1 and s.kind == 'moto' and s.connect is not None
                     and s.connect >= 1]
        twice = [v for v in {s.vehicle for s in connected} if sum(1 for s in connected if s.vehicle == v) >= 2]
        assert twice, 'no moto of Building_1 connects twice in four weeks: the check would be empty'
        first, second = sorted((s for s in connected if s.vehicle == twice[0]), key=lambda s: s.connect)[:2]
        ev = next(v for v in env.env.electric_vehicles if v.name == twice[0])
        soc = [float(x) for x in ev.battery.soc]
        # Audit 2026-12-04 (finding 1): the trip draws the battery down to 1 - DoD, never to 0; what the battery
        # could not cover is recorded as unserved trip energy of the building (runtime._endogenous_arrival).
        floor = 1.0 - float(ev.battery.depth_of_discharge)
        # the arrival SOC is set on the step before the connection (the battery recomputes it on connecting); the
        # first session's trips may exceed a full battery (D-V6-90 sessions accumulate them), so the floor applies too
        assert soc[first.connect - 1] == pytest.approx(max(floor, 1.0 - first.trip_total_kwh/capacity), abs=1e-6)
        left = soc[second.connect - 2]                                                     # last real SOC, no drift
        assert left == pytest.approx(soc[first.connect], abs=0.02)                         # zero action: no charge
        trip = second.trip_total_kwh
        # runtime._endogenous_arrival: the trip takes only the energy above the floor, and a battery already below
        # it (standby losses) is never raised by a trip
        served = min(trip, max(0.0, left - floor)*capacity)
        assert soc[second.connect - 1] == pytest.approx(left - served/capacity, abs=1e-6)
        unserved = trip - served
        b3 = next(b for b in env.env.buildings if b.name == Building_1)
        assert float(b3.electric_vehicle_unserved_trip_kwh.sum()) >= unserved - 1e-6
        assert soc[second.connect - 1] <= soc[first.connect - 1]            # never fuller without charging
    finally:
        env.close()


def test_pickup_discharge_is_physical_and_may_export(tmp_path):
    # D-V6-63 (owner, 2026-12-04, replaces D-V6-28/D-V6-32): V2G with export. The schema declares the physical
    # discharge limits (electric_vehicle_discharge_limit = physical) and the export tariff with its provenance
    # (D-V6-69, written by the dataset builder). A pickup at -1 discharges within its charger's
    # discharge power and never drains its battery below 1 - DoD; the discharge is no longer capped at the demand.
    from citylearn.v3 import export_tariff
    from citylearn.v3.environment import make_citylearn_v3_env
    split = tmp_path/'train_2023'
    shutil.copytree(SPLIT, split)
    schema = json.loads((split/'schema.json').read_text(encoding='utf-8'))
    declared = schema.get('export_tariff')
    # D-V6-94 leaves Building_13 one pickup (5 % official PE); this physics check raises the pickup PE so that several
    # pickups reach their plug-in threshold (D-V6-84) inside the two-week episode
    import copy
    many = copy.deepcopy(RULES)
    many['classes']['pickup']['penetration'] = dict(many['classes']['pickup']['penetration'], value=0.5)
    plan17 = es.district_ev_plan({13: INVENTORY[13]}, many)[13]
    wv.write_ev_fleet(split, schema, plans={13: plan17}, operations=OPERATIONS, rules=RULES,
                      days=YEAR, keep_others=True)
    assert schema['electric_vehicle_discharge_limit'] == 'physical'
    # D-V6-69: the export tariff is declared by the dataset builder next to the pricing CSVs, never by the EV writer.
    assert schema.get('export_tariff') == declared
    (split/'schema.json').write_text(json.dumps(schema), encoding='utf-8')
    # D-V6-84: a full pickup plugs in only when its SOC falls to its driver's threshold, after several days of trips,
    # so the episode spans two weeks
    env = make_citylearn_v3_env(schema_path=split/'schema.json', scenario='E1', seed=0, episode_time_steps=336)
    try:
        env.reset()
        b17 = next(b for b in env.env.buildings if b.name == Building_13)
        # trial15 declares its export tariff (D-V6-69); a schema without one (trial14) keeps net billing, declared
        source = export_tariff.describe(b17)['source']
        assert (source != export_tariff.NET_BILLING_SOURCE) == (declared is not None)
        agent = env.possible_agents[[b.name for b in env.env.buildings].index(Building_13)]
        names = list(b17.active_actions)
        action = np.zeros(env.action_space(agent).shape, dtype=np.float32)
        for i, n in enumerate(names):
            action[i] = -1.0 if 'electric_vehicle' in n else 0.0                # every charger discharges fully
        others = {a: np.zeros(env.action_space(a).shape, dtype=np.float32) for a in env.possible_agents}
        hours = env.env.seconds_per_time_step/3600.0
        discharged = False
        for _ in range(334):
            env.step({**others, agent: action})
            t = env.env.time_step - 1
            for c in b17.electric_vehicle_chargers:
                kwh = float(c.electricity_consumption[t])
                discharged |= kwh < -1e-6
                assert -kwh <= float(c.max_discharging_power or 0.0)*hours + 1e-6, (t, c.charger_id, kwh)
        assert discharged
        served = {ev.name: ev for c in b17.electric_vehicle_chargers for ev in c.past_connected_evs if ev is not None}
        for ev in served.values():
            # standby self-discharge (loss_coefficient, ev_v6.yaml battery_and_charger.loss_coefficient_per_hour)
            # is not a V2G discharge and may take a parked battery a hair under 1 - DoD over the episode
            assert ev.battery.loss_coefficient == pytest.approx(0.14/8760)
            soc = np.asarray(ev.battery.soc[:env.env.time_step], dtype=float)
            assert soc.min() >= 1.0 - float(ev.battery.depth_of_discharge) - 1e-3, ev.name
    finally:
        env.close()


def test_the_integrity_audit_accepts_the_optional_trip_column(written):
    # iquitos_v6_trial3 failed csv_integrity: the audit demanded exactly CityLearn's 6 columns; the trip energy of
    # D-V6-41 is an optional column, as CityLearn's own loader reads it (citylearn/internal/loading.py).
    import audit_citylearn_csv_integrity as integrity
    out, schema, _ = written
    entry = next(iter(schema['buildings'][W03]['chargers'].values()))
    issues = []
    frame = pd.read_csv(out/entry['charger_simulation'])
    integrity._base_checks(out/entry['charger_simulation'], frame, integrity.CHARGER_COLUMNS, issues)
    assert not [i for i in issues if 'columnas esperadas' in i]
    issues = []
    integrity._base_checks(out/entry['charger_simulation'], frame.assign(stray=1), integrity.CHARGER_COLUMNS, issues)
    assert [i for i in issues if 'columnas esperadas' in i]                     # an unknown column still fails
