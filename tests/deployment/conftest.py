"""SPEC-019 FR-019.3 (D-19.3(b)): minimal data internal to the deployment tests.

Every site, inventory, bill, schema and attempt record here is synthetic, with round values, written to a pytest
temporary folder. None is a published site, dataset or result, and no file is added to configs/sites/ (D-19.3).
"""
import json
from pathlib import Path

import pytest
import yaml

LINK = 'https://example.org/synthetic-test-source'


def write_site(root: Path, *, points=None, assignment=None, system='SEIN', **overrides) -> Path:
    """A complete synthetic site configuration (cold place, made-up round values) and the files it names."""
    root.mkdir(parents=True, exist_ok=True)
    for name in ('emissions.yaml', 'tariffs.csv', 'export.csv', 'envelope.yaml', 'holidays.yaml'):
        (root/name).write_text('synthetic: true\n', encoding='utf-8')
    (root/'bills').mkdir(exist_ok=True)
    (root/'bills/building.csv').write_text('ID_Edificio\n', encoding='utf-8')
    points = points if points is not None else [
        {'id': 'P1', 'distribution_company': 'Synthetic Distribution', 'electrical_system': system,
         'import_limit_kw': 100.0, 'export_limit_kw': 40.0, 'origin': 'cited', 'source': LINK},
        {'id': 'P2', 'distribution_company': 'Synthetic Distribution', 'electrical_system': system,
         'import_limit_kw': 50.0, 'export_limit_kw': 20.0, 'origin': 'cited', 'source': LINK}]
    assignment = assignment if assignment is not None else {'Building_0': 'P1', 'Building_1': 'P1',
                                                            'Building_2': 'P2'}
    cited = {'origin': 'cited', 'source': LINK}
    raw = {
        'schema_version': 1, 'name': 'synthetic_cold_site',
        'location': {'latitude': -15.0, 'longitude': -70.0, 'time_zone_name': 'America/Lima', **cited},
        'time_zone': {'utc_offset_hours': -5, **cited},
        'elevation_m': {'value': 3800.0, 'origin': 'measured', 'source': LINK},
        'campaign_years': {'years': [2023, 2024, 2025], 'origin': 'design_rule', 'source': LINK},
        'peak_block': {'hours': [18, 19, 20, 21, 22], 'origin': 'assumption', 'note': 'synthetic'},
        'electrical_system': {'system': system, 'operator': 'COES', **cited},
        'grid_emission_factor': {'file': 'emissions.yaml', 'origin': 'measured', 'source': LINK},
        'distribution_company': {'name': 'Synthetic Distribution', **cited},
        'tariff_sheet': {'file': 'tariffs.csv', **cited},
        'export_price': {'file': 'export.csv', **cited},
        'climate': {'series': 'synthetic hourly series', 'origin': 'measured', 'source': LINK},
        'bioclimatic_zone': {'zone': 'synthetic cold zone', 'envelope_bounds_file': 'envelope.yaml', **cited},
        'holidays': {'national_file': 'holidays.yaml', 'regional': [], **cited},
        'grid_connection': {'points': points},
        'building_connection_points': {'assignment': assignment, 'origin': 'design_rule', 'source': LINK},
        'building_data': {'inventory': 'bills/building.csv', 'bills_dir': 'bills', 'origin': 'measured',
                          'source': LINK},
        'files': {},
    }
    raw.update(overrides)
    path = root/'site.yaml'
    path.write_text(yaml.safe_dump(raw, sort_keys=False, allow_unicode=True), encoding='utf-8')
    return path


INVENTORY_HEADER = ('ID_Edificio,Nombre_Edificio,Area_Techada_m2,Cant_Estimada_Oficinas_Locales,'
                    'Sistemas_Refrigeracion_Grandes,Cant_Est_Unidades_Autonomas_Split,Area_Estacionamiento_m2,'
                    'Tipo_Vehiculo_Predominante_Estac')
BILL_HEADER = 'ID;Mes;Anio;EnergiaActivaHoraPunta;EnergiaActivaFueraPunta;EnergiaReactiva;FactorCarga;' \
              'totalEnergiaActiva;TotalFacturado;Tarifa'
MONTHS = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic')


def write_buildings(folder: Path, n: int, *, rows=None, bills=None) -> Path:
    """Inventory and one year of monthly bills for ``n`` synthetic buildings (round values)."""
    folder.mkdir(parents=True, exist_ok=True)
    rows = rows or {}
    lines = [INVENTORY_HEADER]
    for b in range(n):
        name = f'Building_{b}'
        lines.append(rows.get(name, f'{name},Synthetic {b},{1000 + 100*b},5,None,{4 + b},{200*b},Autos'))
    (folder/'building.csv').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    bills = bills or {}
    for b in range(n):
        name = f'Building_{b}'
        if name in bills and bills[name] is None:
            continue
        body = bills.get(name) or [f'{name};{m};2023;100,0;300,0;10,0;0,5;400,0;100;BT3' for m in MONTHS]
        (folder/f'{name}.csv').write_text('\n'.join([BILL_HEADER, *body]) + '\n', encoding='utf-8')
    return folder


def write_schema(root: Path, n: int, *, vehicles_per_building: int = 2, heating: bool = False) -> Path:
    """A minimal CityLearn schema of ``n`` buildings with EV arrival tables (no simulation CSVs needed)."""
    root.mkdir(parents=True, exist_ok=True)
    buildings, vehicles = {}, {}
    for b in range(n):
        name = f'Building_{b}'
        ids = [f'{name}_car_{k:02d}' for k in range(vehicles_per_building)]
        table = f'ev_arrivals_{name}.csv'
        (root/table).write_text('electric_vehicle_id,vehicle_class,arrival_step,departure_step,trip_kwh\n'
                                + ''.join(f'{v},car,1,5,2.0\n' for v in ids), encoding='utf-8')
        buildings[name] = {'include': True, 'energy_simulation': f'{name}.csv',
                           'chargers': {f'{name}_socket_1': {'type': 'citylearn.electric_vehicle_charger.Charger'}},
                           'electric_vehicle_arrivals': table}
        if heating:
            buildings[name]['heating_device'] = {'type': 'citylearn.energy_model.ElectricHeater'}
        vehicles.update({v: {'include': True, 'vehicle_class': 'car'} for v in ids})
    schema = {'random_seed': 0, 'root_directory': None, 'central_agent': False, 'seconds_per_time_step': 3600,
              'observations': {'hour': {'active': True}}, 'actions': {'electrical_storage': {'active': True}},
              'electric_vehicles_def': vehicles, 'buildings': buildings}
    path = root/'schema.json'
    path.write_text(json.dumps(schema), encoding='utf-8')
    return path


def attempt_record(attempt_id: str, algorithm: str, *, agents: int, episodes: int, wall_s: float,
                   ram_gib: float, vram_gib: float, **overrides) -> dict:
    """A synthetic learning_evidence.json record with the fields native_entrypoint.py writes."""
    record = {'attempt_id': attempt_id, 'algorithm': algorithm, 'exit_code': 0, 'agents': agents,
              'train_wall_clock_s': wall_s, 'train_wall_clock_complete': True, 'completed_episodes': episodes,
              'ram_peak_gib': ram_gib, 'cuda_peak': {'allocated_gib': vram_gib*0.9, 'reserved_gib': vram_gib}}
    record.update(overrides)
    return record


@pytest.fixture
def site_writer():
    return write_site


@pytest.fixture
def buildings_writer():
    return write_buildings


@pytest.fixture
def schema_writer():
    return write_schema


@pytest.fixture
def record_factory():
    return attempt_record
