"""SPEC-016 D-V6-27 and D-V6-29: charging by a FIFO queue per vehicle class, in CityLearn's charger format.

Vehicles of a class arrive by the building's schedule and wait in a FIFO queue for a charger of their class;
there may be more vehicles than chargers. A connection lasts the charging time at the nominal power of the
class's mode (energy of the session / power). Each charger gets an hourly table in the ChargerSimulation
format, and the load factor of the chargers is reported.
SPEC-016 D-V6-76 (owner 2026-12-05): the schedule is the building's own operation block (inferred from its bills,
configs/dataset/building_operation.yaml), never a building type; a vehicle comes on every open day of it.
"""
from datetime import date, timedelta

import numpy as np
import pytest

from uc3m.application.dataset import ev_queue as q
from uc3m.application.dataset import operation as op

DAYS = [date(2023, 1, 2) + timedelta(days=d) for d in range(7)]     # Monday .. Sunday
# synthetic own schedules (D-V6-76), not building types
OFFICE = op.OperatingSchedule(7, 17, ('mon', 'tue', 'wed', 'thu', 'fri'), False)
H24 = op.OperatingSchedule(0, 24, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), True)
MOTO = q.VehicleClass('moto', battery_kwh=2.7, charge_kw=0.6, session_kwh=1.56)
TAXI = q.VehicleClass('mototaxi', battery_kwh=8.6, charge_kw=3.52, session_kwh=4.78/2)
OPENING = {'kind': 'opening', 'window_h': 2}
STOPS = {'kind': 'stops', 'stops': [[12, 14], [18, 20]]}


def test_opening_arrivals_fall_in_the_first_two_hours_and_leave_at_closing():
    sessions = q.class_sessions(MOTO, vehicles=3, operation=OFFICE, rule=OPENING, days=DAYS,
                                rng=np.random.default_rng(0))
    assert len(sessions) == 3*5                                       # its open days only: Monday to Friday
    for s in sessions:
        assert s.arrival % 24 in (7, 8) and s.departure % 24 == 17 and s.departure // 24 == s.arrival // 24


def test_a_24_hour_building_receives_vehicles_every_day_and_mototaxis_stop_twice():
    assert len(q.class_sessions(MOTO, vehicles=1, operation=H24, rule=OPENING, days=DAYS,
                                rng=np.random.default_rng(0))) == 7
    stops = q.class_sessions(TAXI, vehicles=1, operation=H24, rule=STOPS, days=DAYS,
                             rng=np.random.default_rng(0))
    assert len(stops) == 14
    assert {(s.arrival % 24 in (12, 13), s.departure % 24) for s in stops} <= {(True, 14), (False, 20)}


def test_fifo_queue_serves_in_arrival_order_and_waiting_vehicles_connect_when_a_charger_frees():
    # 3 motos at 7:00, one charger, 3 h each at 0.6 kW: they connect at 7, 10 and 13 and leave at closing (17)
    sessions = [q.Session(vehicle=v, arrival=7, departure=17) for v in range(3)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=MOTO)
    assert [(a.vehicle, a.charger, a.connect, a.disconnect) for a in result.assignments] == [
        (0, 0, 7, 10), (1, 0, 10, 13), (2, 0, 13, 16)]
    assert result.unserved == [] and result.waiting_hours == [0, 3, 6]


def test_a_vehicle_that_cannot_connect_before_leaving_is_reported_unserved_and_a_late_one_is_truncated():
    sessions = [q.Session(vehicle=v, arrival=7, departure=12) for v in range(3)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=MOTO)
    assert [(a.vehicle, a.connect, a.disconnect) for a in result.assignments] == [(0, 7, 10), (1, 10, 12)]
    assert [s.vehicle for s in result.unserved] == [2]


def test_charger_table_follows_citylearn_charger_simulation():
    sessions = [q.Session(vehicle=0, arrival=7, departure=17), q.Session(vehicle=1, arrival=8, departure=17)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=MOTO)
    table = q.charger_tables(result, chargers=1, hours=24, vehicle_class=MOTO, ids=['moto_a', 'moto_b'])[0]
    assert list(table) == list(q.CHARGER_COLUMNS) + [q.TRIP_COLUMN]
    state = table['electric_vehicle_charger_state']
    assert state[6] == 2 and list(state[7:13]) == [1]*6 and state[13] == 3 and state[0] == 3
    assert table['electric_vehicle_id'][7] == 'moto_a' and table['electric_vehicle_id'][10] == 'moto_b'
    arrival_soc = 100*(1 - 1.56/2.7)
    assert table['electric_vehicle_estimated_soc_arrival'][10] == pytest.approx(arrival_soc)
    assert table['electric_vehicle_required_soc_departure'][7] == pytest.approx(100.0)
    assert list(table['electric_vehicle_departure_time'][7:10]) == [2, 1, 0]
    # estimated arrival 0 steps on the incoming row, as CityLearn's reference dataset (charger_10_1.csv)
    assert table['electric_vehicle_estimated_arrival_time'][6] == 0 and table['electric_vehicle_id'][13] == 'NONE'


def test_a_truncated_connection_asks_only_the_soc_it_can_reach_at_nominal_power():
    result = q.fifo_queue([q.Session(0, 7, 9)], chargers=1, vehicle_class=MOTO)
    table = q.charger_tables(result, chargers=1, hours=24, vehicle_class=MOTO, ids=['m'])[0]
    reachable = 100*(1 - 1.56/2.7 + 2*0.6/2.7)
    assert table['electric_vehicle_required_soc_departure'][7] == pytest.approx(reachable)


def test_load_factor_is_delivered_energy_over_installed_power_by_hours():
    sessions = [q.Session(vehicle=v, arrival=7, departure=17) for v in range(3)]
    result = q.fifo_queue(sessions, chargers=2, vehicle_class=MOTO)
    assert q.load_factor(result, chargers=2, hours=24, vehicle_class=MOTO) == pytest.approx(3*1.56/(2*0.6*24))


def _district():
    import sys
    from pathlib import Path

    repo = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(repo/'tools/dataset'))
    from buildingcsv_inputs import load_building_inventory

    from uc3m.application.dataset import ev_sizing as es
    rules = es.load_ev_rules(repo/'configs/dataset/ev_v6.yaml')
    operations = op.site_operations()      # D-V6-76: each building's own operation block
    inventory = load_building_inventory()
    # SPEC-016 D-V6-62 and D-V6-109: the site plans only the buildings of its operation registry, as
    # build_fresh_campaign_dataset.write_v6_fleet_and_bills does, whatever rows the inventory carries.
    plans = {b: plan for b, plan in es.district_ev_plan(inventory, rules).items() if b in operations}
    assert sorted(plans) == sorted(operations)       # SPEC-019 D-19.5: N buildings of the registry, none fixed
    return rules, operations, inventory, plans


YEAR = [date(2023, 1, 1) + timedelta(days=d) for d in range(365)]


def test_session_energy_comes_from_the_class_distance_and_consumption():
    rules = _district()[0]
    assert q.vehicle_class('moto', rules).session_kwh == pytest.approx(0.039*40.0)
    assert q.vehicle_class('mototaxi', rules).session_kwh == pytest.approx(0.125*38.25/2)   # 2 stops a day
    pickup = q.vehicle_class('pickup', rules)
    assert pickup.charge_kw == pytest.approx(7.04) and pickup.battery_kwh == pytest.approx(98.4)


def test_every_building_gets_one_table_per_charger_and_a_report_per_class():
    rules, operations, inventory, plans = _district()
    for building, plan in plans.items():
        charging = q.building_charging(building, plan, operation=operations[building], rules=rules, days=YEAR)
        # D-V6-86: design-day sockets within the PC points of the pilot (D-V6-85); the EVs are a pool around the
        # planned mean daily arrivals
        units = sum(charging.physical_chargers.values())
        assert (0 < units <= plan.chargers//2) if plan.vehicles else not charging.chargers
        assert all(len(t['electric_vehicle_charger_state']) == 24*365 for _, _, t in charging.chargers)
        pool = rules['daily_arrivals']['pool_quantile']['value']
        assert charging.pool == {k: q.poisson_pool(plan.fleet[k], pool) for k in plan.fleet}
        assert sorted(charging.vehicles) == sorted(set(charging.vehicles))
        assert len(charging.vehicles) == sum(charging.pool.values()) >= plan.vehicles
        for kind, factor in charging.load_factor.items():
            assert 0.0 <= factor <= 1.0, (building, kind)
        assert set(charging.unserved) == set(charging.depleted) == {'moto', 'mototaxi', 'pickup'}
        assert charging.coincidence_cap_kw <= charging.installed_kw + 1e-9
        used = {t['electric_vehicle_id'][i] for _, _, t in charging.chargers
                for i in range(0, 24*365, 7) if t['electric_vehicle_id'][i] != 'NONE'}
        assert used <= set(charging.vehicles)


def test_the_queue_is_reproducible_with_its_fixed_seed():
    rules, operations, inventory, plans = _district()
    # the largest fleet of the site
    largest = max(plans, key=lambda b: plans[b].vehicles)     # SPEC-019 D-19.5: no fixed building ID
    runs = [q.building_charging(largest, plans[largest], operation=operations[largest], rules=rules, days=YEAR[:14])
            for _ in range(2)]
    first, second = (r.chargers[0][2]['electric_vehicle_id'] for r in runs)
    assert list(first) == list(second)


def test_connection_time_depends_on_the_battery_state_at_charging():
    # D-V6-31: the connection lasts what the battery needs at that moment, (target - SOC) x battery / power.
    # The SOC carries over: a vehicle that left half charged arrives emptier and stays longer the next time.
    sessions = [q.Session(vehicle=0, arrival=7, departure=9),            # cut: 2 h of the 3 h it needs
                q.Session(vehicle=0, arrival=24 + 7, departure=24 + 17)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=MOTO)
    first, second = result.assignments
    assert first.arrival_soc == pytest.approx(1 - 1.56/2.7)
    assert first.departure_soc == pytest.approx(1 - 1.56/2.7 + 2*0.6/2.7)
    assert second.arrival_soc == pytest.approx(first.departure_soc - 1.56/2.7)
    needed_h = (1 - second.arrival_soc)*2.7/0.6
    assert second.disconnect - second.connect == int(np.ceil(needed_h - 1e-9)) > 3
    assert second.departure_soc == pytest.approx(1.0)


def test_an_unserved_vehicle_arrives_emptier_and_never_below_zero():
    sessions = [q.Session(vehicle=v, arrival=7, departure=8) for v in range(2)] + \
               [q.Session(vehicle=1, arrival=24 + 7, departure=24 + 17)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=MOTO)
    assert [s.vehicle for s in result.unserved] == [1]
    later = result.assignments[-1]
    assert later.vehicle == 1 and later.arrival_soc == pytest.approx(max(0.0, 1 - 2*1.56/2.7))
    assert result.depleted == 1                                      # its trip needed more than it had


def test_required_chargers_is_the_minimum_that_serves_every_session():
    # D-V6-37: chargers of a class = the fewest with which the FIFO queue leaves no vehicle unserved, no trip
    # without energy and every session full over the whole horizon; EPBD points are only reported.
    sessions = [q.Session(vehicle=v, arrival=7, departure=17) for v in range(7)]   # 7 motos, 3 h each, 10 h day
    n = q.required_chargers(sessions, MOTO)
    assert n == 3                                               # 3 chargers serve 3+3+1 in 10 h; 2 serve only 6
    assert q.fifo_queue(sessions, chargers=n, vehicle_class=MOTO).unserved == []
    short = q.fifo_queue(sessions, chargers=n - 1, vehicle_class=MOTO)   # the 7th connects at 16 for 1 h
    assert not q.serves_everyone(short) and q.serves_everyone(q.fifo_queue(sessions, chargers=n, vehicle_class=MOTO))
    assert q.required_chargers([], MOTO) == 0


def test_the_district_has_fewer_chargers_than_vehicles_and_reports_who_found_no_socket():
    # D-V6-88: sockets by turns (analytic, D-V6-87), so arrivals that come together wait and some leave without a
    # socket; the share is reported (service indicator) and the sockets do not follow the number of EVs
    rules, operations, inventory, plans = _district()
    chargers = vehicles = sessions = unserved = 0
    for building, plan in plans.items():
        charging = q.building_charging(building, plan, operation=operations[building], rules=rules, days=YEAR)
        assert charging.epbd_points == plan.chargers
        assert sum(charging.arrivals.values()) > 0, building
        chargers += sum(charging.physical_chargers.values())
        vehicles += len(charging.vehicles)
        sessions += sum(charging.arrivals.values())
        unserved += sum(charging.unserved.values())
    assert 0 < chargers < vehicles
    assert 0 < unserved/sessions < 1


def test_every_physical_charger_has_two_sockets():
    # D-V6-38: chargers are dual-socket units; the queue's sockets are rounded up to whole units and every
    # socket of a unit is simulated (one action per socket), each at its class power (P-V6-20).
    rules, operations, inventory, plans = _district()
    assert rules['charging_unit']['sockets_per_unit']['value'] == 2
    for building in plans:          # SPEC-019 D-19.5: every building of the registry, none fixed
        charging = q.building_charging(building, plans[building], operation=operations[building], rules=rules, days=YEAR[:28])
        for kind in ('moto', 'mototaxi', 'pickup'):
            sockets = [name for name, k, _ in charging.chargers if k == kind]
            units = charging.physical_chargers[kind]
            assert len(sockets) == 2*units, (building, kind)
            assert units <= -(-charging.required_sockets[kind]//2)        # D-V6-86: below it only under the PC cap
            assert all(f'_unit_{u:02d}_socket_' in ' '.join(sockets) for u in range(1, units + 1))
        assert sum(charging.physical_chargers.values())*2 <= plans[building].chargers


def test_vehicles_come_on_every_open_day_and_never_on_a_closed_day_or_holiday():
    # D-V6-76 replaces the day factors by building type (D-V6-39): presence follows the building's own open days,
    # and a holiday closes it unless its operation block keeps it open.
    year = [date(2023, 1, 2) + timedelta(days=d) for d in range(364)]                # 52 full weeks
    holidays = {date(2023, 7, 28), date(2023, 12, 25)}                                # a Friday and a Monday
    for holidays_open, expected_days in ((False, 52*6 - 2), (True, 52*6)):
        schedule = op.OperatingSchedule(7, 19, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat'), holidays_open)
        sessions = q.class_sessions(MOTO, vehicles=20, operation=schedule, rule=OPENING, days=year,
                                    rng=np.random.default_rng(1), holidays=holidays)
        days = [year[s.arrival//24] for s in sessions]
        assert len(sessions) == 20*expected_days
        assert all(d.weekday() != 6 for d in days)
        assert holidays_open or not (set(days) & holidays)


def test_an_overnight_schedule_leaves_the_next_morning():
    night = op.OperatingSchedule(20, 4, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), True)
    sessions = q.class_sessions(MOTO, vehicles=1, operation=night, rule=OPENING, days=DAYS, rng=np.random.default_rng(0))
    assert len(sessions) == 7
    assert all(s.arrival % 24 in (20, 21) and s.departure == 24*(s.arrival//24) + 28 for s in sessions)


def test_daily_km_are_lognormal_around_the_class_mean_and_never_exceed_autonomy():
    # D-V6-40 and P-V6-21: lognormal km with sigma_ln from the 34-45 km/day range of Abaya et al. (2019).
    km = q.draw_daily_km(np.random.default_rng(0), mean_km=40.0, sigma_ln=0.0716, max_km=50.0, size=20000)
    assert abs(km.mean() - 40.0) < 0.2 and km.max() <= 50.0 and km.std() > 1.0
    capped = q.draw_daily_km(np.random.default_rng(0), mean_km=40.0, sigma_ln=0.5, max_km=45.0, size=5000)
    assert capped.max() == pytest.approx(45.0)


def test_charging_time_uses_the_power_that_reaches_the_battery():
    lossy = q.VehicleClass('moto', battery_kwh=2.7, charge_kw=0.6, session_kwh=1.56, efficiency=0.95*0.92)
    assert lossy.charging_hours(1 - 1.56/2.7) == int(np.ceil(1.56/(0.6*0.95*0.92) - 1e-9))   # 3 h -> 3 h
    result = q.fifo_queue([q.Session(0, 7, 17)], chargers=1, vehicle_class=lossy)
    assert result.assignments[0].departure_soc == pytest.approx(1.0)


def test_a_socket_rests_one_hour_between_sessions_so_citylearn_sees_each_departure():
    sessions = [q.Session(vehicle=v, arrival=7, departure=17) for v in range(2)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=MOTO, gap_h=1)
    first, second = result.assignments
    assert second.connect == first.disconnect + 1
    table = q.charger_tables(result, chargers=1, hours=24, vehicle_class=MOTO, ids=['a', 'b'])[0]
    assert table['electric_vehicle_charger_state'][first.disconnect] == 2            # incoming, not 1
    assert table['electric_vehicle_estimated_arrival_time'][first.disconnect] == 0.0


def test_a_vehicle_rests_one_hour_on_any_socket_before_it_connects_again():
    # SPEC-016 D-V6-72: in a 24 h building a pickup that stays until closing (24:00) and comes back at 00:00 was
    # put on another free socket in the same hour, so CityLearn never saw it leave and dropped its trip
    # (iquitos_v6_trial14: 1089 connections in Building_6, Building_8 and Building_13, 11.6 MWh of trips).
    pickup = q.VehicleClass('pickup', battery_kwh=98.4, charge_kw=7.04, session_kwh=10.68, stays_connected=True)
    # vehicle 0 holds socket 0 until 24:00; socket 1 is free from 11:00, so the old queue reconnected it at 24:00
    sessions = [q.Session(0, 0, 24), q.Session(1, 1, 10), q.Session(0, 24, 48)]
    result = q.fifo_queue(sessions, chargers=2, vehicle_class=pickup, gap_h=1)
    first, again = [a for a in result.assignments if a.vehicle == 0]
    assert first.disconnect == 24 and again.connect == first.disconnect + 1      # one hour away, then the trip
    tables = q.charger_tables(result, chargers=2, hours=48, vehicle_class=pickup, ids=['a', 'b'])
    assert not any(table['electric_vehicle_charger_state'][24] == 1 and table['electric_vehicle_id'][24] == 'a'
                   for table in tables)                                          # vehicle a is away at 24:00
    assert sum(table[q.TRIP_COLUMN][again.connect] for table in tables) == pytest.approx(again.trip_kwh)


def test_no_vehicle_of_the_district_changes_socket_without_an_hour_away():
    # D-V6-72 on the whole year of every building: a connection start is never preceded by the same vehicle
    # connected (on any socket) in the hour before, so every trip of the CSV is seen by the runtime.
    rules, operations, inventory, plans = _district()
    moves = []
    for building, plan in plans.items():
        charging = q.building_charging(building, plan, operation=operations[building], rules=rules, days=YEAR)
        connected = {}
        for _, _, table in charging.chargers:
            state, ids = table['electric_vehicle_charger_state'], table['electric_vehicle_id']
            for t in np.flatnonzero(np.asarray(state) == 1):
                connected.setdefault(ids[t], set()).add(int(t))
        for _, _, table in charging.chargers:
            state, ids = np.asarray(table['electric_vehicle_charger_state']), table['electric_vehicle_id']
            for t in np.flatnonzero(state == 1):
                start = t == 0 or state[t - 1] != 1 or ids[t - 1] != ids[t]
                if start and t > 0 and (t - 1) in connected[ids[t]]:
                    moves.append((building, ids[t], int(t)))
    assert moves == []


def test_a_bidirectional_pickup_stays_connected_until_it_leaves():
    # D-V6-42: the pickup keeps its socket while parked, so it can discharge through V2L (V2B).
    pickup = q.VehicleClass('pickup', battery_kwh=98.4, charge_kw=7.04, session_kwh=10.68, stays_connected=True)
    a = q.fifo_queue([q.Session(0, 9, 22)], chargers=1, vehicle_class=pickup).assignments[0]
    assert (a.connect, a.disconnect) == (9, 22) and a.departure_soc == pytest.approx(1.0)


def test_sockets_are_the_95th_percentile_of_twenty_seeds():
    # D-V6-43: per class, the minimum serving every session in each of 20 drawn years; P95 of those.
    rules, operations, inventory, plans = _district()
    # the first building of the registry, with its own schedule (D-V6-76)
    spec = q.vehicle_class('moto', rules)
    needs = [q.required_chargers(q.class_sessions(spec, vehicles=21, operation=next(iter(operations.values())), rule=rules['arrivals']['moto'],
                                                   days=YEAR[:28], rng=np.random.default_rng([k, 4, 0]),
                                                   km=rules['daily_km'], kwh_per_km=0.039, mean_km=40.0,
                                                   max_km=2.7*0.8/0.039), spec, gap_h=1)
             for k in range(20)]
    assert q.socket_percentile(needs, 95) == int(np.ceil(np.percentile(needs, 95)))
    assert rules['socket_sizing']['seeds']['value'] == 20 and rules['socket_sizing']['percentile']['value'] == 95


def test_planned_charging_is_hourly_grid_energy_that_adds_up_to_the_delivered_energy():
    # Input of the dual-function BESS (D-V6-30): the energy the queue charges each hour at nominal power.
    pickup = q.VehicleClass('pickup', battery_kwh=98.4, charge_kw=7.04, session_kwh=10.68, efficiency=0.874,
                            stays_connected=True)
    result = q.fifo_queue([q.Session(0, 9, 22), q.Session(1, 9, 22)], chargers=2, vehicle_class=pickup)
    planned = q.planned_charging_kwh(result, hours=24, vehicle_class=pickup)
    assert planned.sum() == pytest.approx(q.delivered_kwh(result, pickup))
    assert np.all(planned <= 2*7.04 + 1e-9) and planned[:9].sum() == 0 and planned[22:].sum() == 0
    a = result.assignments[0]
    assert a.full_at < a.disconnect and planned[a.full_at:].sum() == 0        # connected but full: nothing drawn


def test_a_vehicle_plugs_in_only_below_its_drivers_threshold_and_its_trips_add_up():
    """SPEC-016 D-V6-84: a full pickup parks without plugging until its SOC falls to its driver's threshold (or the
    next trip would leave less than the 10 % reserve); the trips made meanwhile are the trip of its next connection."""
    pickup = q.VehicleClass('pickup', battery_kwh=100.0, charge_kw=7.0, session_kwh=10.0, stays_connected=True)
    sessions = [q.Session(0, 24*d + 8, 24*d + 17, 10.0) for d in range(6)]
    result = q.fifo_queue(sessions, chargers=1, vehicle_class=pickup, plug_thresholds=[0.65])
    first = result.assignments[0]
    assert first.arrival == 24*3 + 8 and len(result.assignments) == 1     # 0.9, 0.8, 0.7 skipped; plugs at 0.6
    assert result.skipped == 5                                             # full again: 0.9, 0.8 skipped
    assert first.arrival_soc == pytest.approx(0.6) and first.trip_kwh == pytest.approx(40.0)
    ten_days = [q.Session(0, 24*d + 8, 24*d + 17, 10.0) for d in range(10)]
    reserve = q.fifo_queue(ten_days, chargers=1, vehicle_class=pickup, plug_thresholds=[0.05])
    assert reserve.assignments[0].arrival_soc == pytest.approx(0.1)       # 0.1 - next trip < 10 % reserve
    every_day = q.fifo_queue(sessions, chargers=1, vehicle_class=pickup)
    assert every_day.skipped == 0 and len(every_day.assignments) == 6       # without thresholds: every session


def test_plug_in_thresholds_follow_the_cited_distribution():
    import yaml
    from pathlib import Path
    rules = yaml.safe_load((Path(__file__).resolve().parents[2]/'configs/dataset/ev_v6.yaml').read_text(encoding='utf-8'))
    plug = rules['plug_in']
    assert plug['origin'] == 'cited' and 'Franke' in plug['source'] and sum(plug['users']) == 70
    drawn = np.array(q.plug_in_thresholds(np.random.default_rng(0), 20000, plug))
    assert 0.10 <= drawn.min() and drawn.max() <= 0.90
    assert abs((drawn > 0.40).mean() - 0.66) < 0.02                        # 66 % of users above 40 % SOC


def test_the_pool_is_the_poisson_quantile_of_the_mean_daily_arrivals():
    # D-V6-86: the pool covers the busiest day at the 99.9 % Poisson quantile
    assert q.poisson_pool(0, 0.999) == 0
    assert q.poisson_pool(4, 0.999) == 11 and q.poisson_pool(1, 0.999) == 5
    from math import exp, factorial
    k = q.poisson_pool(10, 0.999)

    def cdf(n):
        return sum(exp(-10)*10**i/factorial(i) for i in range(n + 1))

    assert cdf(k) >= 0.999 > cdf(k - 1)


def test_a_random_number_of_vehicles_comes_each_open_day():
    # D-V6-86: each open day min(Poisson(mean), pool) vehicles of the pool come; the count varies by day
    schedule = op.OperatingSchedule(7, 19, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), True)
    sessions = q.class_sessions(MOTO, vehicles=12, operation=schedule, rule=OPENING, days=YEAR, rng=np.random.default_rng(3),
                                daily_mean=4.0)
    per_day = np.bincount([s.arrival//24 for s in sessions], minlength=365)
    assert abs(per_day.mean() - 4.0) < 0.3 and per_day.min() < 4 < per_day.max() <= 12
    assert len({s.vehicle for s in sessions}) == 12                      # every vehicle of the pool comes some day


def test_design_day_sockets_are_the_most_vehicles_connected_at_once():
    # D-V6-86: with a socket for every arrival, the daily maximum of connected vehicles (a socket rests gap_h after)
    day1 = [q.Session(v, 7, 17) for v in range(3)]                       # 3 motos at 7 h, 3 h each: 3 at once
    day2 = [q.Session(v, 24 + 7 + 4*v, 24 + 23) for v in range(3)]       # one every 4 h: 1 at once
    assert q.design_day_sockets(day1 + day2, MOTO, days=3, gap_h=1) == [3, 1]


def test_the_design_day_is_capped_by_the_charging_points_of_the_pilot():
    # D-V6-86 'con tope en el PC': a building whose design day exceeds its PC points gets the PC units, split by need
    from dataclasses import replace
    rules, operations, inventory, plans = _district()
    building = max(plans, key=lambda b: plans[b].vehicles)
    plan = plans[building]
    free = q.building_charging(building, plan, operation=operations[building], rules=rules, days=YEAR[:28])
    tight = replace(plan, chargers=2*max(1, sum(free.physical_chargers.values()) - 2))
    capped = q.building_charging(building, tight, operation=operations[building], rules=rules, days=YEAR[:28])
    assert sum(capped.physical_chargers.values())*2 <= tight.chargers < sum(free.physical_chargers.values())*2


def test_analytic_sockets_divide_the_daily_energy_by_power_hours_and_demand_factor():
    # D-V6-87: ceil(daily kWh by SOC / (socket kW x open hours x FC))
    assert q.analytic_sockets(0.0, charge_kw=7.04, open_hours=10, demand_factor=1.0) == 0
    assert q.analytic_sockets(70.4, charge_kw=7.04, open_hours=10, demand_factor=1.0) == 1
    assert q.analytic_sockets(70.5, charge_kw=7.04, open_hours=10, demand_factor=1.0) == 2
    assert q.analytic_sockets(70.4, charge_kw=7.04, open_hours=10, demand_factor=0.5) == 2
    with pytest.raises(ValueError):
        q.analytic_sockets(10.0, charge_kw=7.04, open_hours=10, demand_factor=0.0)


def test_the_installed_sockets_are_the_analytic_turns_and_the_design_day_is_reported():
    # D-V6-87/88: both reported with the FC of the installed power; the units hold the analytic sockets (turns),
    # unless the PC caps them
    rules, operations, inventory, plans = _district()
    building = next(iter(plans))
    charging = q.building_charging(building, plans[building], operation=operations[building], rules=rules, days=YEAR[:28])
    z = charging.sizing
    assert z['open_hours'] == len(operations[building].hours()) and 0 < z['demand_factor'] <= 1
    installed_kw = sum(2*charging.physical_chargers[k]*q.vehicle_class(k, rules).charge_kw for k in charging.physical_chargers)
    assert charging.installed_kw == pytest.approx(installed_kw)
    for kind, units in charging.physical_chargers.items():
        turns = z['analytic_sockets'][kind]
        assert turns <= max(z['design_day_sockets'][kind], 1)
        assert units <= -(-turns//2) and (units == -(-turns//2) or 2*sum(charging.physical_chargers.values()) <= plans[building].chargers)
