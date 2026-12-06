"""SPEC-016 D-V6-76 (owner, 2026-12-05): no building type or archetype schedule anywhere in the dataset chain.

Each building has its own schedule, inferred from its own bills (configs/dataset/building_operation.yaml). This
test fails if a type key, an archetype schedule name or a value of the inventory's Tipo_Uso_CityLearn column appears
in the operation registry, the norms and EV rules, the site configuration, the dataset code, or the artifacts of
the configured dataset (dataset_root of configs/experiments/iquitos.yaml, iquitos_v6_trial27: schema, building metadata, audits, acceptance, provenance and build manifest). The raw copies
of the inventory (raw/) are the measured source and are not scanned; building names are not scanned either.
Its artifacts are required (never skipped): build the dataset first.

D-V6-85 (owner 2026-12-05) amends this for the EV pilot only: the declared use sets its PE and PC, read from
configs/dataset/ev_pilot_by_use.yaml into the inventory field ev_pilot_use. The use may appear in artifacts only under
the EV pilot keys (the 'ev_pilot' block of the EV audit and the ev_pilot_* provenance quantities), never elsewhere.
"""
import json
import re
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
# the configured dataset (configs/experiments/iquitos.yaml): iquitos_v6_trial27 since SPEC-018 D-18.21
ACTIVE = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']

TYPE_KEYS = ('canonical_type', 'peer_group', 'use_type', 'use_types', 'building_type', 'building_types',
             'tipo_uso', 'Tipo_Uso', 'private_use_types', 'day_factors_weekday_saturday_sunday', 'bldg_type')
ARCHETYPES = ('office_daytime', 'office_24h', 'airport_extended', 'retail_extended', 'hotel_24h',
              'university_daytime', 'school_daytime', 'healthcare_24h', 'port_extended', 'industrial_shift',
              'laboratory_24h', 'municipal_office', 'industrial_shipyard', 'emergency_operations_office_24h',
              'police_school',
              # v5 type labels of the retired v2 dataset generator (removed 2026-12-06; kept in the git history)
              'salud_24h', 'hotelero_24h', 'transporte_24h', 'portuario_24h', 'universitario', 'administrativo')
# values of the inventory column Tipo_Uso_CityLearn (CityLearn/data/buildingcsv/building.csv)
USE_TYPE_VALUES = ('Assembly', 'Assembly_Military', 'Commercial_Mall', 'Education', 'Healthcare',
                   'Healthcare_Hospital', 'Industrial', 'Industrial_Port', 'Laboratory', 'MultiFamily_Hotel',
                   'Office', 'Office_Critical', 'Retail')

CONFIGS = ('configs/dataset/building_operation.yaml', 'configs/dataset/hvac_norms.yaml',
           'configs/dataset/ev_v6.yaml', 'configs/sites/iquitos.yaml')
CODE = ('uc3m/application/dataset/operation.py', 'uc3m/application/dataset/ev_queue.py',
        'uc3m/application/dataset/ev_sizing.py', 'uc3m/application/dataset/hvac_capacity.py',
        'uc3m/application/dataset/holidays.py', 'uc3m/application/dataset/construction.py',
        'tools/dataset/build_v6_parts.py', 'tools/dataset/write_ev_v6.py', 'tools/dataset/fit_building_operation.py')


def _strip_names(value):
    """Drop building names (free text of the inventory) and the D-V6-85 EV pilot entries before scanning a JSON
    artifact; the pilot entries are the only place the declared use may appear."""
    if isinstance(value, dict):
        if str(value.get('name', '')).startswith('ev_pilot_'):
            return {}
        return {k: _strip_names(v) for k, v in value.items()
                if k not in ('name', 'building_name', 'Nombre_Edificio', 'ev_pilot')}
    if isinstance(value, list):
        return [_strip_names(v) for v in value]
    return value


def test_the_declared_use_stays_inside_the_ev_pilot_file():
    # D-V6-85: the pilot file is the only configuration that names a use; every inventory use is mapped there
    pilot = yaml.safe_load((REPO/'configs/dataset/ev_pilot_by_use.yaml').read_text(encoding='utf-8'))
    assert 'penetration_groups' not in pilot                     # D-V6-94: the use sets only the PC
    for kind in ('charging_point_groups',):
        mapped = [u for g in pilot[kind].values() for u in g['uses']]
        assert sorted(mapped) == sorted(USE_TYPE_VALUES), kind


def _findings(text: str, *, values: bool = True) -> list:
    found = [k for k in TYPE_KEYS if re.search(rf'(?<![A-Za-z_]){re.escape(k)}(?![A-Za-z_])', text)]
    found += [a for a in ARCHETYPES if a in text]
    if values:   # an inventory use-type value as a whole quoted or YAML scalar
        found += [v for v in USE_TYPE_VALUES if re.search(rf'["\':]\s*{re.escape(v)}\s*(["\',\n}}\]]|$)', text)]
    return found


@pytest.mark.parametrize('path', CONFIGS)
def test_no_type_in_the_registry_norms_ev_rules_and_site(path):
    text = (REPO/path).read_text(encoding='utf-8')
    assert _findings(text) == [], path


def test_the_building_type_registry_is_gone_and_the_site_points_to_the_operation_registry():
    assert not (REPO/'configs/dataset/building_types.yaml').exists()
    site = yaml.safe_load((REPO/'configs/sites/iquitos.yaml').read_text(encoding='utf-8'))
    assert 'building_types' not in site['files']
    assert site['files']['building_operation'] == 'configs/dataset/building_operation.yaml'


@pytest.mark.parametrize('path', CODE)
def test_no_type_in_the_dataset_code(path):
    # docstrings and comments may name the removed decision; the scan ignores lines that cite D-V6-76 or P-V6-
    lines = [line for line in (REPO/path).read_text(encoding='utf-8').splitlines()
             if 'D-V6-76' not in line and 'P-V6-' not in line]
    assert _findings('\n'.join(lines), values=False) == [], path


def _active_artifacts():
    dataset = ACTIVE/'dataset'
    assert (dataset/'schema.json').is_file(), 'configured dataset missing: build it first (never skipped)'
    paths = [dataset/'schema.json', dataset/'building_metadata.json', ACTIVE/'dataset_acceptance.json',
             ACTIVE/'provenance.json', ACTIVE/'dataset_build_manifest.json']
    paths += sorted((ACTIVE/'audit').glob('*.json'))
    return paths


def test_no_type_in_the_active_dataset_artifacts():
    findings = {}
    for path in _active_artifacts():
        text = json.dumps(_strip_names(json.loads(path.read_text(encoding='utf-8'))), ensure_ascii=False)
        found = _findings(text)
        if found:
            findings[path.relative_to(ACTIVE).as_posix()] = found
    assert findings == {}


def test_the_active_dataset_carries_every_buildings_own_schedule_inside_the_dataset():
    import hashlib
    audit_path = ACTIVE/'audit/building_operation.json'
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    registry = yaml.safe_load((REPO/'configs/dataset/building_operation.yaml').read_text(encoding='utf-8'))
    # SPEC-019 D-19.5: N buildings from the site's registry, never a fixed number
    assert len(audit['buildings']) == len(registry['buildings']) > 0
    assert sorted(row['original_id'] for row in audit['buildings'].values()) == sorted(f'Building_{int(b)}' for b in registry['buildings'])
    for name, row in audit['buildings'].items():
        for key in ('original_id', 'open_h', 'close_h', 'open_days', 'holidays_open', 'origin', 'method',
                    'fit_error', 'passes_schedule_gate', 'fit'):
            assert key in row, (name, key)
        assert 'alternatives_meeting_criteria' in row['fit'] and 'indistinguishable' in row['fit'], name
    metadata = json.loads((ACTIVE/'dataset/building_metadata.json').read_text(encoding='utf-8'))
    inside = metadata['building_operation']
    assert inside['audit_sha256'] == hashlib.sha256(audit_path.read_bytes()).hexdigest()
    assert set(inside['buildings']) == set(audit['buildings'])
    # the schedules travel inside building_metadata.json, so the recorded dataset_hash covers them
    from uc3m.application.dataset.construction import hash_directory
    manifest = json.loads((ACTIVE/'dataset_build_manifest.json').read_text(encoding='utf-8'))
    files, dataset_hash = hash_directory(ACTIVE/'dataset')
    assert dataset_hash == manifest['dataset_hash'] and 'building_metadata.json' in manifest['files']
    assert files['building_metadata.json'] == manifest['files']['building_metadata.json']
