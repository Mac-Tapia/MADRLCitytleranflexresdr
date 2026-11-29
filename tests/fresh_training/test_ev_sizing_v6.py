"""SPEC-016 FR-016.5, D-V6-6 and D-V6-21: chargers and vehicles per building from verified sources.

Spaces = parking area / area per space from RNE A.010 (half aisle included); charging points = 1 per
10 spaces above 20 (EPBD 2024 art. 14(2)); EVs = 5 % of the spaces (declared assumption); power by
vehicle class from D.S. 036-2023-EM at 220 V. Heavy-vehicle buildings count light spaces only.
D-V6-23 and D-V6-26: three classes (motorcycles, mototaxis, V2G pickups) in every building, the classes
named by the predominant type sharing 80 % and the others 20 %, with largest-remainder rounding.
"""
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

from buildingcsv_inputs import load_building_inventory  # noqa: E402
from uc3m.application.dataset import ev_sizing as es  # noqa: E402

RULES_PATH = REPO/'configs/dataset/ev_v6.yaml'


@pytest.fixture(scope='module')
def rules():
    return es.load_ev_rules(RULES_PATH)


def test_space_areas_derive_from_the_a010_dimensions(rules):
    space = rules['space_m2']
    assert space['car_public']['value'] == pytest.approx(2.50*(5.00 + 6.50/2))
    assert space['car_private']['value'] == pytest.approx(2.40*(5.00 + 6.00/2))
    assert space['moto_public']['value'] == pytest.approx(1.50*(2.50 + 6.50/2))
    assert space['moto_private']['value'] == pytest.approx(1.50*(2.50 + 6.00/2))


def test_named_classes_follow_the_predominant_type(rules):
    assert es.named_classes('Motos_Motokars', rules) == ['moto', 'mototaxi']
    assert es.named_classes('Mixed_Motos_Trucks', rules) == ['moto', 'pickup']
    assert es.named_classes('Motos_Taxis_Buses', rules) == ['moto', 'mototaxi']          # buses are heavy, left out
    assert es.named_classes('Bicycles_Motos', rules) == ['moto'] and es.named_classes('Motos_Students', rules) == ['moto']
    for light in ('Military_Vehicles', 'Emergency_Trucks', 'Heavy_Cargo_Trucks', 'Heavy_Industrial_Cranes',
                  'Emergency_Ambulances', 'Medical_Pickups', 'Ambulances_Staff'):
        assert es.named_classes(light, rules) == ['pickup'], light
    assert es.space_class('Motos_Cars', rules) == 'moto' and es.space_class('Medical_Pickups', rules) == 'car'


@pytest.mark.parametrize('vehicle_type, n, expected', [
    ('Motos_Motokars_Massive', 52, {'moto': 21, 'mototaxi': 21, 'pickup': 10}),
    ('Emergency_Ambulances', 11, {'moto': 1, 'mototaxi': 1, 'pickup': 9}),
    ('Motos_Students', 7, {'moto': 5, 'mototaxi': 1, 'pickup': 1}),
    ('Motos_Cars', 1, {'moto': 1, 'mototaxi': 0, 'pickup': 0}),
    ('Motos_Taxis_Buses', 32, {'moto': 13, 'mototaxi': 13, 'pickup': 6}),
])
def test_fleet_split_gives_80_percent_to_the_named_classes(rules, vehicle_type, n, expected):
    fleet = es.fleet_split(vehicle_type, n, rules)
    assert fleet == expected and sum(fleet.values()) == n


def test_chargers_are_one_per_ten_spaces_above_twenty(rules):
    plan = es.ev_plan(parking_m2=2000.0, use_type='Healthcare', vehicle_type='Ambulances_Staff', rules=rules)
    spaces = int(2000.0//rules['space_m2']['car_public']['value'])
    assert plan.spaces == spaces and plan.chargers == spaces//10
    assert plan.space_class == 'car' and plan.fleet['pickup'] >= plan.fleet['moto']
    small = es.ev_plan(parking_m2=200.0, use_type='MultiFamily_Hotel', vehicle_type='Motos_Cars', rules=rules)
    assert small.spaces == int(200.0//rules['space_m2']['moto_private']['value']) and small.spaces > 20
    tiny = es.ev_plan(parking_m2=100.0, use_type='Office', vehicle_type='Motos_Staff', rules=rules)
    assert tiny.spaces <= 20 and tiny.chargers == 0 and tiny.vehicles == 0


def test_with_five_percent_per_class_vehicles_are_five_percent_of_the_spaces(rules):
    plan = es.ev_plan(parking_m2=9000.0, use_type='Commercial_Mall', vehicle_type='Motos_Motokars_Massive',
                      rules=rules)
    assert plan.vehicles == round(0.05*plan.spaces) and plan.space_class == 'moto'
    assert plan.vehicles <= plan.chargers
    assert plan.fleet == {'moto': 21, 'mototaxi': 21, 'pickup': 10}


def test_only_pickups_are_bidirectional(rules):
    classes = rules['classes']
    assert set(classes) == {'moto', 'mototaxi', 'pickup'}
    assert classes['pickup']['v2g'] is True and classes['pickup']['discharge_kw']['value'] > 0
    assert classes['moto']['v2g'] is False and classes['mototaxi']['v2g'] is False


def test_every_rule_value_declares_its_origin():
    raw = yaml.safe_load(RULES_PATH.read_text(encoding='utf-8'))
    entries = list(raw['space_m2'].values()) + [raw['charging_points'], raw['fleet_split']]
    for params in raw['classes'].values():
        entries += [v for k, v in params.items() if isinstance(v, dict)]
    for entry in entries:
        assert entry['origin'] in {'measured', 'cited', 'design_rule', 'assumption',
                                   'assumption_pending_user_verification'}, entry
        assert entry.get('source') or entry.get('note'), entry


def test_the_17_buildings_get_a_plan_and_heavy_fleets_are_declared(rules):
    plans = es.district_ev_plan(load_building_inventory(), rules)
    assert len(plans) == 17 and all(p.chargers >= 0 for p in plans.values())
    for b in (8, 9, 14, 16):
        assert plans[b].space_class == 'car' and 'heavy vehicles excluded' in plans[b].note
    totals = {c: sum(p.fleet[c] for p in plans.values()) for c in ('moto', 'mototaxi', 'pickup')}
    assert totals == {'moto': 72, 'mototaxi': 52, 'pickup': 78}
    assert all(min(p.fleet.values()) >= 0 for p in plans.values())
    assert sum(p.chargers for p in plans.values()) > 2                      # replaces the 2-motorcycle pilot


@pytest.mark.parametrize('use_type, installed, expected', [
    ('Office', 30.0, 30.0),                                      # up to 40 kW: factor 1
    ('Office', 100.0, 40.0 + 0.6*60.0),                          # 40-150 kW: 0.6
    ('Commercial_Mall', 366.0, 100.0 + 0.6*50.0 + 0.5*216.0),    # mall: 1 up to 100, 0.6 to 150, 0.5 above
    ('Healthcare_Hospital', 147.84, 20.0 + 0.6*127.84),          # IPRESS: 1 up to 20 kW
    ('Education', 10.0, 10.0),
])
def test_coincidence_factor_caps_the_building_charging_power(rules, use_type, installed, expected):
    # D-V6-27 (FC): D.S. 036-2023-EM art. 13.3.1, demand factor with a charge-management system,
    # lower end of each range ("como minimo").
    assert es.coincidence_cap_kw(installed, use_type, rules) == pytest.approx(expected)


def test_every_inventory_use_type_has_a_demand_factor_row(rules):
    types = {b.tipo_uso_citylearn for b in load_building_inventory().values()}
    assert types <= set(rules['demand_factor']['use_types'])


def _with_penetration(rules, **values):
    changed = {**rules, 'classes': {c: dict(p) for c, p in rules['classes'].items()}}
    for kind, value in values.items():
        changed['classes'][kind]['penetration'] = {**rules['classes'][kind]['penetration'], 'value': value}
    return changed


def test_each_class_counts_its_own_penetration_factor(rules):
    # D-V6-27 (3): PE is per class and replaces the single 5 %; EVs per class = spaces x fleet weight x PE.
    base = es.ev_plan(parking_m2=9000.0, use_type='Commercial_Mall', vehicle_type='Motos_Motokars_Massive',
                      rules=rules)
    more = es.ev_plan(parking_m2=9000.0, use_type='Commercial_Mall', vehicle_type='Motos_Motokars_Massive',
                      rules=_with_penetration(rules, pickup=0.10))
    assert abs(more.fleet['pickup'] - 2*base.fleet['pickup']) <= 1 and abs(more.fleet['moto'] - base.fleet['moto']) <= 1
    assert more.vehicles == round(more.spaces*(0.4*0.05 + 0.4*0.05 + 0.2*0.10))
    assert 'ev_share' not in rules                                   # the single share is gone


def test_vehicles_may_outnumber_the_chargers_and_wait_in_the_queue(rules):
    plan = es.ev_plan(parking_m2=2000.0, use_type='Healthcare', vehicle_type='Ambulances_Staff',
                      rules=_with_penetration(rules, moto=0.3, mototaxi=0.3, pickup=0.3))
    assert plan.vehicles > plan.chargers > 0


def test_chargers_are_split_among_the_classes_by_their_vehicles(rules):
    # P-V6-14: chargers per class in proportion to the class's EVs (largest remainder), at least one per class
    # with vehicles when there are enough chargers; a class without vehicles gets none.
    assert es.charger_split(10, {'moto': 21, 'mototaxi': 21, 'pickup': 10}) == {'moto': 4, 'mototaxi': 4, 'pickup': 2}
    assert es.charger_split(3, {'moto': 9, 'mototaxi': 1, 'pickup': 1}) == {'moto': 1, 'mototaxi': 1, 'pickup': 1}
    assert es.charger_split(4, {'moto': 3, 'mototaxi': 0, 'pickup': 1}) == {'moto': 3, 'mototaxi': 0, 'pickup': 1}
    assert es.charger_split(0, {'moto': 3, 'mototaxi': 0, 'pickup': 1}) == {'moto': 0, 'mototaxi': 0, 'pickup': 0}
    plans = es.district_ev_plan(load_building_inventory(), rules)
    for plan in plans.values():
        assert sum(plan.class_chargers.values()) == plan.chargers
        assert all(plan.class_chargers[c] == 0 for c in plan.fleet if plan.fleet[c] == 0)


MODE_LIMIT_KW = {2: 220*16/1000, 3: 220*32/1000}     # D.S. 036-2023-EM annexes 5 and 6, single phase


def test_each_class_declares_its_charging_mode_connector_and_direction(rules):
    # D-V6-33: motorcycles and mototaxis charge in mode 2 (socket, unidirectional by market technology);
    # pickups in mode 3 semi-fast (AC, Type 2). D-V6-32: pickups discharge only through V2L at 6.6 kW.
    classes = rules['classes']
    for kind, mode in (('moto', 2), ('mototaxi', 2), ('pickup', 3)):
        equipment = classes[kind]['charging']
        assert equipment['mode'] == mode and equipment['origin'] in ('design_rule', 'cited'), kind
        # Owner 2026-11-07: IEC 61851-1 charging modes, alternating current for every class (no DC mode 4).
        assert equipment['standard'] == 'IEC 61851-1' and equipment['current'] == 'AC', kind
        assert equipment['connector'] and equipment['category'] and equipment['source'], kind
        assert classes[kind]['charge_kw']['value'] <= MODE_LIMIT_KW[mode] + 1e-9, kind
    assert classes['moto']['charging']['direction'] == classes['mototaxi']['charging']['direction'] == 'unidirectional'
    assert classes['moto']['discharge_kw']['value'] == classes['mototaxi']['discharge_kw']['value'] == 0.0
    pickup = classes['pickup']
    assert pickup['charging']['direction'] == 'v2b_through_v2l' and pickup['charging']['category'] == 'semi_fast'
    assert pickup['discharge_kw']['value'] == pytest.approx(6.6) and pickup['discharge_kw']['origin'] == 'cited'
    assert classes['moto']['charging']['category'] == classes['mototaxi']['charging']['category'] == 'slow'


def test_a_v6_build_declares_the_ev_fleet_not_the_v5_pilot():
    # Audit 2026-11-29: dataset_acceptance.json of iquitos_v6_trial13 still lists the v5 limitation
    # ("only a 2-motorcycle pilot at B01") although the v6 schema has chargers in every building.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'/'dataset'))
    import build_fresh_campaign_dataset as builder
    source = Path(builder.__file__).read_text(encoding='utf-8')
    assert builder.EV_PILOT_LIMITATION in builder.LIMITATIONS
    assert 'D-V6-45' in builder.EV_V6_LIMITATION and 'every building' in builder.EV_V6_LIMITATION
    assert "EV_V6_LIMITATION if text == EV_PILOT_LIMITATION else text" in source
