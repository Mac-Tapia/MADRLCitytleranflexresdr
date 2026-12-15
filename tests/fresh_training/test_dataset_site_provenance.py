"""AUD-DATA (audit 2026-12-03): the provenance, limitations, quality flags and gates of a built dataset describe
the dataset version and the buildings of its site. SPEC-016 D-V6-109: only v6 is built and nothing of a retired
building, a synthetic bill or the v5 EV pilot is left in the builder."""
import json
import re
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
FLEET = {'0': {'chargers': 6, 'vehicles': 5, 'fleet': {'moto': 2, 'mototaxi': 2, 'pickup': 1},
               'class_chargers': {'moto': 2, 'mototaxi': 2, 'pickup': 2}, 'installed_kw': 22.32,
               'coincidence_cap_kw': 22.32},
         '1': {'chargers': 24, 'vehicles': 32, 'fleet': {'moto': 13, 'mototaxi': 13, 'pickup': 6},
               'class_chargers': {'moto': 4, 'mototaxi': 14, 'pickup': 6}, 'installed_kw': 93.92,
               'coincidence_cap_kw': 64.352}}


def _texts(limitations):
    return ' '.join(limitations)


# A building code outside the site (SPEC-016 D-V6-62, D-V6-109): Building_<n> with n not a building of the site, or
# any inventory code of before D-V6-118 (B02, B_17, b01 in an identifier), since the one code is Building_<k>.
# The site is read from the builder's registry, never written here.
_BUILDING_CODE = re.compile(r'(?<![A-Za-z0-9])(?:Building_(\d+)|[Bb]_?(\d{2}))(?![0-9])')


def _foreign_buildings(text):
    site = set(bf.BUILDINGS)
    return {m.group(0) for m in _BUILDING_CODE.finditer(str(text))
            if m.group(1) is None or int(m.group(1)) not in site}


def test_the_foreign_building_check_accepts_the_site_and_rejects_any_other_code():
    inside = ' '.join(f'Building_{b} ev_Building_{b}' for b in bf.BUILDINGS)
    assert bf.BUILDINGS and _foreign_buildings(inside) == set()
    outside = next(n for n in range(100) if n not in set(bf.BUILDINGS))
    assert _foreign_buildings(f'x Building_{outside} y') == {f'Building_{outside}'}
    assert _foreign_buildings(f'Building_{outside}_PATH') == {f'Building_{outside}'}
    assert _foreign_buildings('ev_outside_b01 B_05 B17') == {'b01', 'B_05', 'B17'}   # the old code, D-V6-118


def test_v6_limitations_follow_the_site_and_the_targets():
    texts = bf.site_limitations('v6', bf.BUILDINGS, modeled_months=0)
    joined = _texts(texts)
    assert not _foreign_buildings(joined) and 'pilot' not in joined
    assert bf.EV_V6_LIMITATION in texts
    assert bf.CARBON_LIMITATION in texts and 'D-V6-106' in bf.CARBON_LIMITATION     # measured factor per year
    assert bf.FX_LIMITATION in texts and 'PN01210PM' in bf.FX_LIMITATION             # D-V6-107 monthly rate
    assert 'World Bank' not in joined and 'one constant' not in joined
    assert not any(text.startswith('Missing months are modeled') for text in texts)       # no modeled month
    assert 'CityLearn has no demand charge' not in joined                                 # v6 bill_tariff files
    assert any('bill_tariff_Building_' in text and 'D-V6-8' in text for text in texts)
    assert not any(text.startswith('Controlled machine energy') for text in texts)        # D-V6-1
    assert any('D-V6-1' in text for text in texts)


def test_v6_limitations_keep_modeled_months_when_there_are_some():
    texts = bf.site_limitations('v6', bf.BUILDINGS, modeled_months=5)
    assert any(text.startswith('Missing months are modeled') for text in texts)


@pytest.mark.parametrize('call', [
    lambda: bf.site_limitations('v5', bf.BUILDINGS),
    lambda: bf.ev_parameter('v5', bf.BUILDINGS),
    lambda: bf.ev_provenance_quantities('v5', (0, 1)),
    lambda: bf.ev_sessions_flag('v5', (0, 1)),
    lambda: bf.quality_flags([], {}, version='v5', buildings=(0, 1)),
])
def test_v5_is_no_longer_built(call):
    # SPEC-016 D-V6-76 and D-V6-109: the v5 pilot and its texts are gone; asking for them raises
    with pytest.raises(ValueError, match='D-V6-109'):
        call()


def test_ev_parameter_is_the_v6_fleet():
    assert 'D-V6-27' in bf.ev_parameter('v6', bf.BUILDINGS) and 'ev_v6.yaml' in bf.ev_parameter('v6', bf.BUILDINGS)


def test_no_retired_building_or_v5_pilot_symbol_is_left_in_the_builder():
    # SPEC-016 D-V6-109 (owner 2026-12-05: "no debe quedar nada")
    for name in ('GENERATED_BILLS', 'REPORT_SOURCE', 'REPORT_SHEET', 'SECOND_SUPPLIES', 'DECLARED_BACKCASTS',
                 'EV_PILOT_LIMITATION', 'NO_EV_LIMITATION', 'ev_pilot_only_gate', 'second_supply_rows'):
        assert not hasattr(bf, name), name
    # no symbol and no builder, dataset or configuration file is named after a building outside the site
    assert [name for name in dir(bf) if _foreign_buildings(name)] == []
    for folder in ('tools/dataset', 'uc3m/application/dataset', 'configs/dataset'):
        assert [p.name for p in (REPO/folder).iterdir() if _foreign_buildings(p.name)] == [], folder


def test_v6_ev_quantities_come_from_the_v6_fleet_and_its_config():
    quantities = bf.ev_provenance_quantities('v6', (0, 1), fleet=FLEET)
    assert quantities and {q['scope'] for q in quantities} <= {'Building_0', 'Building_1', 'district'}
    names = {q['name'] for q in quantities}
    assert not any(_foreign_buildings(n) for n in names) and 'ev_vehicle_count' not in names
    by = {(q['name'], q['scope']): q for q in quantities}
    for cls, row in EV_V6['classes'].items():
        for key in ('battery_kwh', 'charge_kw', 'discharge_kw', 'kwh_per_km', 'km_per_day'):
            q = by[(f'ev_{cls}_{key}', 'district')]
            assert q['value'] == row[key]['value'], (cls, key)
    # D-V6-94: PE per class (pickup cited, moto/mototaxi assumption); D-V6-95: CONAM 2006 land counts; D-V6-85: PC by use
    assert by[('ev_pickup_penetration', 'district')]['value'] == 0.05 and by[('ev_pickup_penetration', 'district')]['origin'] == 'cited'
    moto = by[('ev_moto_penetration', 'district')]                     # owner assumption, declared with its reason
    assert moto['origin'] == 'assumption' and moto['assumption'] is True and 'extrapolates' in moto['reason']
    assert by[('ev_fleet_composition', 'district')]['value'] == {'moto': 0.773, 'mototaxi': 0.126, 'pickup': 0.101}   # D-V6-136
    assert not any(n.startswith('ev_pilot_penetration_') for n in names)
    # D-V6-97: direct CO2 factors per class and per fuel, cited (RAGEI 2019, UPME, Enfoque UTE 2024, Toyota WLTP)
    assert by[('ev_pickup_tailpipe_co2_kg_per_km', 'district')]['value'] == 0.249
    assert by[('ev_fuel_co2_gasoline_kg_per_l', 'district')]['origin'] == 'cited'
    office = by[('ev_pilot_charging_points_office', 'district')]
    assert office['value'] == {'per_spaces': 2, 'minimum_spaces': 5} and office['origin'] == 'cited'
    assert by[('ev_pickup_battery_kwh', 'district')]['origin'] == 'cited'
    pending = by[('ev_moto_km_per_day', 'district')]
    assert pending['origin'] == 'assumption' and pending['status'] == 'assumption_pending_user_verification'
    # D-V6-34: battery and charger values are declared assumptions of ev_v6.yaml (no pilot file, D-V6-118)
    efficiency = by[('ev_battery_efficiency', 'district')]
    assert efficiency['value'] == EV_V6['battery_and_charger']['battery_efficiency']['value']
    assert efficiency['origin'] == 'assumption' and 'inherited_from' not in efficiency
    assert 'inherited_by' not in by[('ev_capacity_loss_coefficient', 'district')]
    # per building, the counts the builder wrote
    assert by[('ev_chargers', 'Building_0')]['value'] == 6 and by[('ev_vehicles', 'Building_1')]['value'] == 32
    assert by[('ev_vehicles', 'Building_1')]['fleet'] == {'moto': 13, 'mototaxi': 13, 'pickup': 6}
    assert by[('ev_coincidence_cap_kw', 'Building_1')]['value'] == pytest.approx(64.352)
    assert {q['scope'] for q in quantities if q['name'] == 'ev_chargers'} == {'Building_0', 'Building_1'}


def test_quality_flags_follow_the_version():
    targets = []
    v6 = bf.quality_flags(targets, {}, version='v6', buildings=(0, 1), fleet=FLEET)
    methods = dict(zip(v6['variable'], v6['method']))
    assert not _foreign_buildings(methods['ev_sessions']) and '37 EVs' in methods['ev_sessions']
    assert '30 charger sockets' in methods['ev_sessions']
    assert 'D-V6-1' in methods['controlled_machines']
    assert 'D-V6-8' in methods['demand_charge']
    assert 'PN01210PM' in methods['pen_per_usd'] and 'PN01210PM' in methods['electricity_pricing']
    # D-V6-106: one carbon row per year, measured for the published years and declared for a repeated one
    carbon = v6[v6['variable'] == 'carbon_intensity'].set_index('period')
    assert carbon.loc['2023', 'status'] == 'measured' and carbon.loc['2024', 'status'] == 'measured'
    assert carbon.loc['2025', 'status'] == 'assumption' and carbon.loc['2025', 'flags'] == 'same_as_2024'


def test_dhw_reason_names_the_buildings_of_the_schema():
    schema = {'buildings': {'Building_5': {'dhw_device': {}}, 'Building_12': {'dhw_device': {}}, 'Building_2': {}}}
    assert bf.dhw_buildings(schema) == [5, 12]


@pytest.mark.skipif(not (ACTIVE/'provenance.json').is_file(), reason='active dataset not built')
def test_the_active_dataset_records_describe_its_site():
    sites = {f'Building_{b}' for b in bf.BUILDINGS}
    provenance = json.loads((ACTIVE/'provenance.json').read_text(encoding='utf-8'))
    acceptance = json.loads((ACTIVE/'dataset_acceptance.json').read_text(encoding='utf-8'))
    manifest = json.loads((ACTIVE/'dataset_build_manifest.json').read_text(encoding='utf-8'))
    assert acceptance['dataset_version'] == 'v6'
    for limitations in (provenance['limitations'], acceptance['limitations'], manifest['limitations']):
        assert not _foreign_buildings(_texts(limitations)) and 'CityLearn has no demand charge' not in _texts(limitations)
    scopes = {q['scope'] for q in provenance['quantities']}
    # a quantity of the whole site may be given per year of the dataset (the effective busbar export price, D-V6-121)
    assert scopes <= sites | {'district'} | {str(year) for year in bf.YEARS}, scopes - sites
    names = {q['name'] for q in provenance['quantities']}
    assert not any(_foreign_buildings(n) for n in names)
    dhw = next(q for q in provenance['quantities'] if q['name'] == 'dhw_heater_efficiency')
    assert not _foreign_buildings(dhw['reason'])
    fleet = json.loads((ACTIVE/'audit'/'ev_fleet_v6.json').read_text(encoding='utf-8'))
    chargers = {q['scope']: q['value'] for q in provenance['quantities'] if q['name'] == 'ev_chargers'}
    assert chargers == {f'Building_{int(b)}': row['chargers'] for b, row in fleet.items()}
    flags = pd.read_csv(ACTIVE/'quality_flags.csv')
    assert not any(_foreign_buildings(m) for m in flags['method'].astype(str))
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
    for name in ('EMISSIONS_PATH', 'DATASET_GATES_PATH', 'HVAC_NORMS_PATH', 'BATTERY_CATALOG_PATH',
                 'EV_PILOT_BY_USE_PATH'):
        assert name in block, name
    assert not _foreign_buildings(block)                                        # D-V6-109
