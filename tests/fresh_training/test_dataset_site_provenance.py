"""AUD-DATA (audit 2026-12-03): the provenance, limitations, quality flags and gates of a built dataset describe
the dataset version and the buildings of its site, never the v5 B01 pilot when the site has no B01 or is v6."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'dataset'))
import build_fresh_campaign_dataset as bf  # noqa: E402

ACTIVE = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']
EV_V6 = yaml.safe_load((REPO/'configs/dataset/ev_v6.yaml').read_text(encoding='utf-8'))
FLEET = {'2': {'chargers': 6, 'vehicles': 5, 'fleet': {'moto': 2, 'mototaxi': 2, 'pickup': 1},
               'class_chargers': {'moto': 2, 'mototaxi': 2, 'pickup': 2}, 'installed_kw': 22.32,
               'coincidence_cap_kw': 22.32},
         '3': {'chargers': 24, 'vehicles': 32, 'fleet': {'moto': 13, 'mototaxi': 13, 'pickup': 6},
               'class_chargers': {'moto': 4, 'mototaxi': 14, 'pickup': 6}, 'installed_kw': 93.92,
               'coincidence_cap_kw': 64.352}}


def _texts(limitations):
    return ' '.join(limitations)


def test_v6_limitations_follow_the_site_and_the_targets():
    texts = bf.site_limitations('v6', bf.BUILDINGS, modeled_months=0)
    joined = _texts(texts)
    assert 'B01' not in joined and 'pilot' not in joined
    assert bf.EV_V6_LIMITATION in texts and bf.EV_PILOT_LIMITATION not in texts
    assert not any(text.startswith('Missing months are modeled') for text in texts)       # no modeled month
    assert 'CityLearn has no demand charge' not in joined                                 # v6 bill_tariff files
    assert any('bill_tariff_Building_' in text and 'D-V6-8' in text for text in texts)
    assert not any(text.startswith('Controlled machine energy') for text in texts)        # D-V6-1
    assert any('D-V6-1' in text for text in texts)


def test_v5_with_b01_keeps_the_pilot_limitations():
    texts = bf.site_limitations('v5', (1,) + tuple(bf.BUILDINGS), modeled_months=5)
    assert bf.EV_PILOT_LIMITATION in texts
    assert any(text.startswith('Missing months are modeled') for text in texts)
    assert 'CityLearn has no demand charge: the peak-block demand charge only enters the MicroGrids sizing.' in texts
    assert sum(text.startswith('B01') for text in texts) == 2


def test_v5_without_b01_declares_no_ev():
    texts = bf.site_limitations('v5', bf.BUILDINGS, modeled_months=0)
    assert bf.EV_PILOT_LIMITATION not in texts and bf.NO_EV_LIMITATION in texts
    assert not any(text.startswith('B01') for text in texts)
    assert bf.ev_parameter('v5', bf.BUILDINGS).startswith('none')


def test_ev_parameter_follows_the_version():
    assert 'D-V6-27' in bf.ev_parameter('v6', bf.BUILDINGS) and 'ev_v6.yaml' in bf.ev_parameter('v6', bf.BUILDINGS)
    assert bf.ev_parameter('v5', (1, 2)) == 'B01 pilot only (configs/dataset/ev_pilot.yaml)'


def test_v6_ev_quantities_come_from_the_v6_fleet_and_its_config():
    quantities = bf.ev_provenance_quantities('v6', (2, 3), fleet=FLEET)
    assert quantities and not any(q['scope'] == 'B01' for q in quantities)
    names = {q['name'] for q in quantities}
    assert 'ev_outside_b01' not in names and 'ev_vehicle_count' not in names
    by = {(q['name'], q['scope']): q for q in quantities}
    for cls, row in EV_V6['classes'].items():
        for key in ('battery_kwh', 'charge_kw', 'discharge_kw', 'kwh_per_km', 'km_per_day'):
            q = by[(f'ev_{cls}_{key}', 'district')]
            assert q['value'] == row[key]['value'], (cls, key)
    # D-V6-94: PE per class (pickup cited, moto/mototaxi assumption); D-V6-95: CONAM 2006 land counts; D-V6-85: PC by use
    assert by[('ev_pickup_penetration', 'district')]['value'] == 0.05 and by[('ev_pickup_penetration', 'district')]['origin'] == 'cited'
    moto = by[('ev_moto_penetration', 'district')]                     # owner assumption, declared with its reason
    assert moto['origin'] == 'assumption' and moto['assumption'] is True and 'extrapolates' in moto['reason']
    assert by[('ev_fleet_composition', 'district')]['value'] == {'moto': 0.6305, 'mototaxi': 0.2746, 'pickup': 0.0949}
    assert not any(n.startswith('ev_pilot_penetration_') for n in names)
    # D-V6-97: direct CO2 factors per class and per fuel, cited (RAGEI 2019, UPME, Enfoque UTE 2024, Toyota WLTP)
    assert by[('ev_pickup_tailpipe_co2_kg_per_km', 'district')]['value'] == 0.249
    assert by[('ev_fuel_co2_gasoline_kg_per_l', 'district')]['origin'] == 'cited'
    office = by[('ev_pilot_charging_points_office', 'district')]
    assert office['value'] == {'per_spaces': 2, 'minimum_spaces': 5} and office['origin'] == 'cited'
    assert by[('ev_pickup_battery_kwh', 'district')]['origin'] == 'cited'
    pending = by[('ev_moto_km_per_day', 'district')]
    assert pending['origin'] == 'assumption' and pending['status'] == 'assumption_pending_user_verification'
    # D-V6-34: battery and charger values carried from the v5 pilot are declared as inherited
    efficiency = by[('ev_battery_efficiency', 'district')]
    assert efficiency['value'] == EV_V6['battery_and_charger']['battery_efficiency']['value']
    assert efficiency['inherited_by'] == 'D-V6-34' and efficiency['inherited_from'] == 'configs/dataset/ev_pilot.yaml'
    assert 'inherited_by' not in by[('ev_capacity_loss_coefficient', 'district')]
    # per building, the counts the builder wrote
    assert by[('ev_chargers', 'B02')]['value'] == 6 and by[('ev_vehicles', 'B03')]['value'] == 32
    assert by[('ev_vehicles', 'B03')]['fleet'] == {'moto': 13, 'mototaxi': 13, 'pickup': 6}
    assert by[('ev_coincidence_cap_kw', 'B03')]['value'] == pytest.approx(64.352)
    assert {q['scope'] for q in quantities if q['name'] == 'ev_chargers'} == {'B02', 'B03'}


def test_v5_ev_quantities_keep_the_b01_pilot_only_with_b01():
    with_b01 = bf.ev_provenance_quantities('v5', (1, 2))
    assert {q['scope'] for q in with_b01 if q['name'] == 'ev_battery_kwh'} == {'B01'}
    assert any(q['name'] == 'ev_outside_b01' for q in with_b01)
    without = bf.ev_provenance_quantities('v5', (2, 3))
    assert not any(q['scope'] == 'B01' for q in without)
    assert [q['value'] for q in without if q['name'] == 'ev_vehicles'] == [0]


def test_quality_flags_follow_the_version():
    targets = []
    v6 = bf.quality_flags(targets, {}, version='v6', buildings=(2, 3), fleet=FLEET)
    methods = dict(zip(v6['variable'], v6['method']))
    assert 'B01' not in methods['ev_sessions'] and '37 EVs' in methods['ev_sessions']
    assert '30 charger sockets' in methods['ev_sessions']
    assert 'D-V6-1' in methods['controlled_machines']
    assert 'D-V6-8' in methods['demand_charge']
    v5 = bf.quality_flags(targets, {}, version='v5', buildings=(1, 2))
    assert dict(zip(v5['variable'], v5['method']))['ev_sessions'].startswith('B01 pilot only')


def test_dhw_reason_names_the_buildings_of_the_schema():
    schema = {'buildings': {'Building_5': {'dhw_device': {}}, 'Building_12': {'dhw_device': {}}, 'Building_2': {}}}
    assert bf.dhw_buildings(schema) == [5, 12]


def test_the_pilot_gate_does_not_need_building_1():
    assert bf.ev_pilot_only_gate({'buildings': {'Building_2': {}}}, (2,)) is True
    assert bf.ev_pilot_only_gate({'buildings': {'Building_2': {'chargers': {'c': {}}}}}, (2,)) is False
    pilot = {'Building_1': {'chargers': {'a': {}, 'b': {}}}, 'Building_2': {}}
    assert bf.ev_pilot_only_gate({'buildings': pilot}, (1, 2)) is True


@pytest.mark.skipif(not (ACTIVE/'provenance.json').is_file(), reason='active dataset not built')
def test_the_active_dataset_records_describe_its_site():
    sites = {f'B{b:02d}' for b in bf.BUILDINGS}
    provenance = json.loads((ACTIVE/'provenance.json').read_text(encoding='utf-8'))
    acceptance = json.loads((ACTIVE/'dataset_acceptance.json').read_text(encoding='utf-8'))
    manifest = json.loads((ACTIVE/'dataset_build_manifest.json').read_text(encoding='utf-8'))
    assert acceptance['dataset_version'] == 'v6'
    for limitations in (provenance['limitations'], acceptance['limitations'], manifest['limitations']):
        assert 'B01' not in _texts(limitations) and 'CityLearn has no demand charge' not in _texts(limitations)
    scopes = {q['scope'] for q in provenance['quantities']}
    assert scopes <= sites | {'district'}, scopes - sites
    names = {q['name'] for q in provenance['quantities']}
    assert 'ev_outside_b01' not in names and 'b01_tariff' not in names
    dhw = next(q for q in provenance['quantities'] if q['name'] == 'dhw_heater_efficiency')
    assert 'B11' not in dhw['reason']
    fleet = json.loads((ACTIVE/'audit'/'ev_fleet_v6.json').read_text(encoding='utf-8'))
    chargers = {q['scope']: q['value'] for q in provenance['quantities'] if q['name'] == 'ev_chargers'}
    assert chargers == {f'B{int(b):02d}': row['chargers'] for b, row in fleet.items()}
    flags = pd.read_csv(ACTIVE/'quality_flags.csv')
    assert not flags['method'].astype(str).str.contains('B01').any()
    assert set(flags['scope']) <= sites | {'district'}


def test_every_v6_ev_assumption_states_its_reason():
    """test_dataset_realism requires a reason on every assumption; ev_v6.yaml writes it as the note/source text."""
    quantities = bf.ev_provenance_quantities('v6', bf.BUILDINGS, fleet={})
    assumptions = [q for q in quantities if q['origin'] == 'assumption']
    assert assumptions
    for q in assumptions:
        assert q['assumption'] is True and q.get('reason'), q


def test_the_build_hashes_every_configuration_it_reads():
    source = (bf.ROOT/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')
    block = source[source.index('    design_inputs = ['):source.index("limitations = site_limitations(")]
    for name in ('B01_SYNTHETIC_PATH', 'DATASET_GATES_PATH', 'HVAC_NORMS_PATH', 'EV_PILOT_PATH', 'BATTERY_CATALOG_PATH',
                 'EV_PILOT_BY_USE_PATH'):
        assert name in block, name
