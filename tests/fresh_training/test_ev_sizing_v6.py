"""SPEC-016 FR-016.5, D-V6-6 and D-V6-21: chargers and vehicles per building from verified sources.

Spaces = parking area / area per space from RNE A.010 (half aisle included); power by vehicle class from
D.S. 036-2023-EM at 220 V. Heavy-vehicle buildings count light spaces only. Three classes (motorcycles, mototaxis,
V2G pickups) in every building. The earlier rules (EPBD 1 per 10 spaces, 5 % of the spaces, 80/20 split by type,
PE by use) are replaced: EVs = spaces x peak occupancy (D-V6-83) x Iquitos class share (D-V6-95, CONAM 2006
land counts) x PE of the class (D-V6-94: pickup cited, moto and mototaxi owner assumption), largest-remainder rounding.
D-V6-76 (owner 2026-12-05): no building use type. The space of a class is the smallest A.010 area of the class
(ev_v6.yaml space_bound) and the D.S. 036-2023-EM demand-factor table is only a declared upper bound (its largest
first threshold), without a row per installation type.
D-V6-85 (owner 2026-12-05): Iquitos has no EV today, so the EV layer is a pilot whose PC charging
points (EPBD 2024 art. 14(1)) follow the inventory's declared use (configs/dataset/ev_pilot_by_use.yaml); only the EV
layer reads that use.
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
    ('Motos_Motokars_Massive', 52, {'moto': 40, 'mototaxi': 7, 'pickup': 5}),
    ('Emergency_Ambulances', 11, {'moto': 9, 'mototaxi': 1, 'pickup': 1}),
    ('Motos_Students', 7, {'moto': 5, 'mototaxi': 1, 'pickup': 1}),
    ('Motos_Cars', 1, {'moto': 1, 'mototaxi': 0, 'pickup': 0}),
    ('Motos_Taxis_Buses', 32, {'moto': 25, 'mototaxi': 4, 'pickup': 3}),
])
def test_fleet_split_follows_the_iquitos_class_shares(rules, vehicle_type, n, expected):
    # D-V6-95 (owner 2026-12-05, replaces the 80/20 split of D-V6-26): Iquitos shares, largest remainder; D-V6-136
    # (owner 2026-12-15): MTC 2023 registry of the PDM Iquitos 2025-2045 (52 x 0.773 = 40.2, x 0.126 = 6.6, x 0.101 = 5.3)
    fleet = es.fleet_split(vehicle_type, n, rules)
    assert fleet == expected and sum(fleet.values()) == n


def test_charging_points_follow_the_declared_use_epbd_art_14_1(rules):
    # D-V6-85: PC = one point per 2 spaces in offices (art. 14(1) last subparagraph), per 5 elsewhere (art. 14(1)(a)),
    # above 5 spaces
    plan = es.ev_plan(parking_m2=2000.0, vehicle_type='Ambulances_Staff', use='Healthcare', rules=rules)
    spaces = int(2000.0//es.space_area_m2('car', rules))
    assert es.space_area_m2('car', rules) == rules['space_m2']['car_private']['value']
    assert plan.spaces == spaces and plan.chargers == spaces//5 and plan.charging_point_group == 'other_non_residential'
    assert plan.space_class == 'car' and plan.vehicles >= 1                 # D-V6-89 minimum
    office = es.ev_plan(parking_m2=2000.0, vehicle_type='Ambulances_Staff', use='Office', rules=rules)
    assert office.chargers == spaces//2 and office.charging_point_group == 'office'
    # D-V6-89: even a parking below the EPBD threshold keeps one EV and one dual-socket charger
    tiny = es.ev_plan(parking_m2=45.0, vehicle_type='Motos_Staff', use='Office', rules=rules)
    assert tiny.spaces <= 5 and tiny.chargers == 2 and tiny.vehicles == 1 and tiny.fleet['moto'] == 1


def test_every_building_of_the_site_has_evs_and_sockets_even_with_a_low_pe(rules):
    # D-V6-89 (owner 2026-12-05): a PE that rounds to no EV still leaves one EV and one dual-socket charger
    import copy
    low = copy.deepcopy(rules)
    for row in low['classes'].values():
        row['penetration'] = dict(row['penetration'], value=0.0001)
    from uc3m.application.dataset import operation as op
    site = op.site_operations()
    plans = {b: p for b, p in es.district_ev_plan(load_building_inventory(), low).items() if b in site}
    assert plans and all(p.vehicles >= 1 and p.chargers >= 2 for p in plans.values())
    assert low['pilot_minimum']['origin'] == 'design_rule' and 'D-V6-89' in low['pilot_minimum']['source']


def test_the_evs_are_the_iquitos_shares_times_the_official_pe_of_each_class(rules):
    # D-V6-94 and D-V6-95 (owner 2026-12-05): spaces x 0.85 (D-V6-83) x sum(class share x class PE)
    plan = es.ev_plan(parking_m2=9000.0, vehicle_type='Motos_Motokars_Massive', use='Commercial_Mall', rules=rules)
    share = 0.773*0.05 + 0.126*0.05 + 0.101*0.05   # D-V6-132   # D-V6-136: MTC 2023 via PDM Iquitos 2025-2045 p. 356
    assert rules['fleet_split']['composition'] == {'moto': 0.773, 'mototaxi': 0.126, 'pickup': 0.101}
    assert sum(rules['fleet_split']['composition'].values()) == pytest.approx(1.0)
    assert 'TOMO_I_DIAGNOSTICO_PDM_IQUITOS_2045.pdf' in rules['fleet_split']['source']
    assert plan.vehicles == round(0.85*plan.spaces*share) and plan.space_class == 'moto'
    assert plan.vehicles <= plan.chargers and plan.penetration == {'moto': 0.05, 'mototaxi': 0.05, 'pickup': 0.05}  # D-V6-132
    assert plan.fleet['moto'] > plan.fleet['pickup'] > 0 and plan.penetration_group == ''
    # the predominant type no longer weighs the classes: a pickup parking gets the same split
    pickups = es.ev_plan(parking_m2=9000.0, vehicle_type='Ambulances_Staff', use='Commercial_Mall', rules=rules)
    assert es.class_weights('Ambulances_Staff', rules) == es.class_weights('Motos_Motokars_Massive', rules)
    assert pickups.vehicles == round(0.85*pickups.spaces*share)


def test_only_pickups_are_bidirectional(rules):
    classes = rules['classes']
    assert set(classes) == {'moto', 'mototaxi', 'pickup'}
    assert classes['pickup']['v2g'] is True and classes['pickup']['discharge_kw']['value'] > 0
    assert classes['moto']['v2g'] is False and classes['mototaxi']['v2g'] is False


def test_every_rule_value_declares_its_origin():
    raw = yaml.safe_load(RULES_PATH.read_text(encoding='utf-8'))
    pilot = yaml.safe_load((REPO/raw['pilot_by_use']['file']).read_text(encoding='utf-8'))
    entries = list(raw['space_m2'].values()) + [raw['pilot_by_use'], raw['fleet_split']]
    entries += list(pilot['charging_point_groups'].values())
    assert 'penetration_groups' not in pilot                             # D-V6-94: the use no longer sets the PE
    for params in raw['classes'].values():
        entries += [v for k, v in params.items() if isinstance(v, dict)]
    for entry in entries:
        assert entry['origin'] in {'measured', 'cited', 'design_rule', 'assumption',
                                   'assumption_pending_user_verification'}, entry
        assert entry.get('source') or entry.get('note'), entry


def test_every_inventory_building_gets_a_plan_and_heavy_fleets_are_declared(rules):
    # SPEC-019 D-19.5: N buildings from the inventory; the heavy fleets are the ones the inventory declares
    inventory = load_building_inventory()
    plans = es.district_ev_plan(inventory, rules)
    assert len(plans) == len(inventory) > 0 and all(p.chargers >= 0 for p in plans.values())
    heavy = [b for b, row in inventory.items() if row.tipo_vehiculo_predominante in rules['heavy_vehicle_types']]
    assert heavy
    for b in heavy:
        assert plans[b].space_class == 'car' and 'heavy vehicles excluded' in plans[b].note
    from uc3m.application.dataset import operation as op
    site = op.site_operations()                                   # only the 14 buildings of the site are reported
    totals = {c: sum(p.fleet[c] for b, p in plans.items() if b in site) for c in ('moto', 'mototaxi', 'pickup')}
    # D-V6-76: smallest A.010 space; D-V6-83: x 0.85 peak occupancy; D-V6-94/95: official PE x Iquitos class shares;
    # before the V2G pickups of D-V6-63 that the build adds
    # D-V6-136: MTC 2023 shares of the PDM Iquitos 2025-2045 (CONAM 2006 gave 74, 32, 11: the same 117 vehicles)
    assert totals == {'moto': 91, 'mototaxi': 17, 'pickup': 9}
    assert all(min(p.fleet.values()) >= 0 for p in plans.values())
    assert sum(p.chargers for p in plans.values()) > 2                      # replaces the 2-motorcycle pilot


@pytest.mark.parametrize('installed, expected', [
    (30.0, 30.0),                                   # up to the largest first threshold (100 kW): factor 1
    (100.0, 100.0),
    (147.84, 100.0 + 0.6*47.84),                    # 100-150 kW: 0.6
    (366.0, 100.0 + 0.6*50.0 + 0.5*216.0),          # above 150 kW: 0.5
])
def test_coincidence_factor_bounds_the_building_charging_power_without_a_type_row(rules, installed, expected):
    # D-V6-27 (FC): D.S. 036-2023-EM art. 13.3.1, demand factor with a charge-management system, lower end of each
    # range ("como minimo"). D-V6-76: only as a declared bound, the row with the largest first threshold.
    assert es.coincidence_cap_kw(installed, rules) == pytest.approx(expected)
    assert 'use_types' not in rules['demand_factor'] and rules['demand_factor']['bound_rule']['origin']


def test_only_the_ev_pilot_reads_the_declared_use(rules):
    # D-V6-85 amends D-V6-76 for the EV layer only: spaces and the coincidence cap stay without a type row, the use
    # is read into ev_pilot_use alone, and every use of the inventory is in exactly one PE and one PC group.
    assert 'private_use_types' not in rules and rules['space_bound']['origin']
    inventory = load_building_inventory()
    assert not any(hasattr(b, 'tipo_uso_citylearn') for b in inventory.values())
    from buildingcsv_inputs import inventory_as_records
    assert all('ev_pilot_use' not in row for row in inventory_as_records(inventory))       # load reports carry no use
    for b in inventory.values():
        assert b.ev_pilot_use
        es.pilot_charging_points(b.ev_pilot_use, rules)
    with pytest.raises(ValueError, match='D-V6-85'):
        es.pilot_charging_points('Stadium', rules)


def test_the_pe_is_official_per_class_and_the_use_changes_only_the_pc(rules):
    # D-V6-94 (owner 2026-12-05): pickup 5 % cited (NDC ECM30, MINEM/GIZ); moto and mototaxi 1 %, an owner assumption
    # that extrapolates the national business-as-usual fleet scenario (it does not cover L-category vehicles)
    assert es.class_penetration(rules) == {'moto': 0.05, 'mototaxi': 0.05, 'pickup': 0.05}  # D-V6-132
    classes = rules['classes']
    assert classes['pickup']['penetration']['origin'] == 'cited'
    for c in ('moto', 'mototaxi'):
        entry = classes[c]['penetration']
        assert entry['origin'] == 'assumption' and entry['declared_by'] == 'owner' and 'extrapolates' in entry['source']
    assert all('D-V6-94' in classes[c]['penetration']['source'] for c in es.CLASSES)
    office = es.ev_plan(parking_m2=2500.0, vehicle_type='Motos_Staff', use='Office', rules=rules)
    mall = es.ev_plan(parking_m2=2500.0, vehicle_type='Motos_Staff', use='Commercial_Mall', rules=rules)
    assert office.spaces == mall.spaces and office.vehicles == mall.vehicles and office.fleet == mall.fleet
    assert office.chargers > mall.chargers                                # PC: 1 per 2 spaces vs 1 per 5


def _with_penetration(rules, **values):
    import copy
    changed = copy.deepcopy(rules)
    for cls, value in values.items():
        changed['classes'][cls]['penetration'] = dict(changed['classes'][cls]['penetration'], value=value)
    return changed


def test_each_class_counts_its_own_penetration_factor(rules):
    # D-V6-27 (3): PE is per class and replaces the single 5 %; EVs per class = spaces x fleet weight x PE.
    base = es.ev_plan(parking_m2=9000.0, vehicle_type='Motos_Motokars_Massive', use='Commercial_Mall', rules=rules)
    more = es.ev_plan(parking_m2=9000.0, vehicle_type='Motos_Motokars_Massive', use='Commercial_Mall',
                      rules=_with_penetration(rules, pickup=0.10))
    assert abs(more.fleet['pickup'] - 2*base.fleet['pickup']) <= 1 and abs(more.fleet['moto'] - base.fleet['moto']) <= 1
    assert more.vehicles == round(more.spaces*0.85*(0.6305*0.05 + 0.2746*0.05 + 0.0949*0.10))   # D-V6-83/95
    assert 'ev_share' not in rules                                   # the single share is gone


def test_vehicles_may_outnumber_the_chargers_and_wait_in_the_queue(rules):
    plan = es.ev_plan(parking_m2=2000.0, vehicle_type='Ambulances_Staff', use='Healthcare',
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


def test_the_fleet_counts_the_vehicles_parked_at_the_same_time(rules):
    """D-V6-83: EVs = spaces x cited peak occupancy x penetration, one occupancy for every building."""
    occupancy = rules['parking_occupancy']['peak']
    assert occupancy['value'] == 0.85 and occupancy['origin'] == 'cited' and 'Shoup' in occupancy['source']
    assert es.concurrent_vehicles(100, rules) == pytest.approx(85.0)
    full = {**rules, 'parking_occupancy': {'peak': {**occupancy, 'value': 1.0}}}
    plan = es.ev_plan(parking_m2=9000.0, vehicle_type='Motos_Motokars_Massive', use='Retail', rules=rules)
    every_space = es.ev_plan(parking_m2=9000.0, vehicle_type='Motos_Motokars_Massive', use='Retail', rules=full)
    share = sum(es.class_weights('Motos_Motokars_Massive', rules)[c]*es.class_penetration(rules)[c] for c in es.CLASSES)
    assert plan.vehicles == round(plan.spaces*0.85*share) < every_space.vehicles == round(plan.spaces*share)
    with pytest.raises(ValueError):
        es.concurrent_vehicles(10, {'parking_occupancy': {'peak': {'value': 1.2}}})


def test_each_class_declares_its_charging_mode_connector_and_direction(rules):
    # D-V6-82 (replaces the mode 2 of D-V6-33): every class charges on a mode 3 Type 2 wallbox with two sockets (AC);
    # the vehicle limits the power. D-V6-32/63: only pickups discharge, 6.6 kW.
    classes = rules['classes']
    for kind, mode in (('moto', 3), ('mototaxi', 3), ('pickup', 3)):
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
    # Audit 2026-11-29: dataset_acceptance.json of iquitos_v6_trial13 still listed the v5 pilot limitation although
    # the v6 schema has chargers in every building. SPEC-016 D-V6-109: the v5 pilot text is gone from the builder.
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'/'dataset'))
    import build_fresh_campaign_dataset as builder
    assert builder.EV_V6_LIMITATION in builder.LIMITATIONS
    assert 'D-V6-45' in builder.EV_V6_LIMITATION and 'every building' in builder.EV_V6_LIMITATION
    assert not hasattr(builder, 'EV_PILOT_LIMITATION')


def test_direct_co2_factors_follow_their_cited_fuel_and_consumption(rules):
    # D-V6-97 (owner 2026-12-05): the tailpipe CO2 an EV avoids per km of its class, from the official fuel factors of
    # Peru's GHG inventory (RAGEI 2019, IPCC 2006 defaults) and a cited consumption per class
    gasoline = rules['fuel_co2']['gasoline_kg_per_l']['value']
    assert gasoline == pytest.approx(69300*1.18e-4/3.785411, abs=1e-4)
    assert rules['fuel_co2']['diesel_kg_per_l']['value'] == pytest.approx(74100*1.35e-4/3.785411, abs=1e-4)
    tailpipe = {c: rules['classes'][c]['tailpipe_co2_kg_per_km'] for c in es.CLASSES}
    assert tailpipe['moto']['value'] == pytest.approx(gasoline*3.785411/170, abs=1e-4)      # UPME ~170 km/gal
    assert tailpipe['mototaxi']['value'] == pytest.approx(gasoline/26, abs=1e-4)             # 26 km/L, Enfoque UTE
    assert tailpipe['pickup']['value'] == pytest.approx((0.241 + 0.257)/2)                   # Toyota WLTP range
    for entry in tailpipe.values():
        assert entry['origin'] == 'cited' and 'D-V6-97' in entry['source']
    # D-V6-123: the same fuel criterion as the grid factor; Diesel B5 is 95 % fossil, gasoline counted 100 %
    share = rules['fuel_fossil_share']
    assert rules['class_fuel'] == {'moto': 'gasoline', 'mototaxi': 'gasoline', 'pickup': 'diesel'}
    assert share['diesel']['value'] == 0.95 and share['diesel']['origin'] == 'cited'
    assert 'DS N. 021-2007-EM' in share['diesel']['source']
    assert share['gasoline']['value'] == 1.0 and share['gasoline']['reason']
    grid = yaml.safe_load((REPO/'configs/dataset/grid_emissions.yaml').read_text(encoding='utf-8'))
    assert 1 - grid['fuels']['diesel_2']['biogenic_volume_fraction']['value'] == share['diesel']['value']


def test_one_city_wide_composition_and_the_located_buildings(rules):
    # D-V6-136 (owner 2026-12-15): the city is uniform, every building takes the MTC 2023 registry of the PDM Iquitos
    # 2025-2045 (p. 356); the PDLC San Juan Bautista estimate (MPM 2018, p. 174) is a cited contrast, never used
    split = rules['fleet_split']
    contrast = split['contrast']
    assert contrast['used'] is False and 'pdlc-mdsjb-jun-2024.pdf' in contrast['source'] and 'p. 174' in contrast['source']
    counts = {'moto': 70500, 'mototaxi': 61000 + 1058, 'pickup': 361 + 95 + 202}
    for kind, value in counts.items():
        assert contrast['composition'][kind] == pytest.approx(value/sum(counts.values()), abs=1e-6)
    assert 'by_district' not in split
    assert es.class_weights('Motos_Motokars', rules) == pytest.approx(split['composition'])
    located = split['building_district']['buildings']
    assert set(located) == {f'Building_{i}' for i in range(14)}               # only the 14 buildings of the site
    for building, row in located.items():
        if row['district'] is None:                                            # no published address: declared
            assert 'no published address' in row['source'] and 'lat' not in row, building
            continue
        assert 'http' in row['source'], building                               # every location carries its link
        assert -4.0 < row['lat'] < -3.6 and -73.4 < row['lon'] < -73.2, building   # inside the city of Iquitos
