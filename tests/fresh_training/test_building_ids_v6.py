"""SPEC-016 D-V6-74, D-V6-118 (owner, 2026-12-04, 2026-12-06): one building code, Building_0 .. Building_13.

The sources (bills CityLearn/data/buildingcsv/Building_<k>.csv, inventory ID_Edificio), the dataset, the chargers and
EVs, the audits and the thesis name a building the same way; the renumbering of D-V6-74 is the identity and checks the
order. audit/building_id_map.json records the map with its sha256 in the build manifest.
"""
import hashlib
import json
import os
from pathlib import Path
import sys

import pandas as pd
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

import building_ids as bi  # noqa: E402

BUILDER = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')
CAMPAIGN = Path(os.environ.get('WP_ENV_IDS_CAMPAIGN', REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']))   # the configured dataset
SOURCES = REPO/'CityLearn/data/buildingcsv'
SITE = tuple(range(14))


def test_the_map_is_the_identity_in_inventory_order():
    mapping = bi.id_map(SITE)
    assert mapping == {f'Building_{k}': f'Building_{k}' for k in range(14)}
    assert bi.original_label(13) == 'Building_13' and bi.label_number('Building_13') == 13
    with pytest.raises(ValueError):
        bi.id_map((0, 1, 0))
    with pytest.raises(ValueError):
        bi.label_number('B02')     # the inventory code of before D-V6-118 is no building code


def test_the_sources_carry_the_dataset_code():
    bills = sorted(p.name for p in SOURCES.glob('*.csv') if p.name != 'building.csv')
    assert bills == sorted(f'Building_{k}.csv' for k in range(14))
    ids = pd.read_csv(SOURCES/'building.csv')['ID_Edificio'].tolist()
    assert ids == [f'Building_{k}' for k in range(14)]
    for k in range(14):
        header = (SOURCES/f'Building_{k}.csv').read_bytes().split(b'\n', 1)[0].lstrip(b'\xef\xbb\xbf')
        assert header.split(b';')[0] == f'Building_{k}'.encode()


def _tiny(tmp_path, numbers=(0, 1, 2)):
    buildings = {}
    for b in numbers:
        (tmp_path/f'Building_{b}.csv').write_text(f'load\n{b}\n', encoding='utf-8')
        (tmp_path/f'pricing_{b}.csv').write_text(f'price\n{b}\n', encoding='utf-8')
        (tmp_path/f'bill_tariff_Building_{b}.csv').write_text(f'rate\n{b}\n', encoding='utf-8')
        buildings[f'Building_{b}'] = {'energy_simulation': f'Building_{b}.csv', 'pricing': f'pricing_{b}.csv',
                                      'bill_tariff': f'bill_tariff_Building_{b}.csv',
                                      'chargers': {f'Building_{b}_moto_unit_01_socket_1': {}}}
    (tmp_path/'schema.json').write_text(json.dumps({'buildings': buildings}), encoding='utf-8')
    return tmp_path


def test_renumbering_is_the_identity_and_keeps_every_file(tmp_path):
    mapping = bi.renumber_dataset(_tiny(tmp_path), (0, 1, 2))
    schema = json.loads((tmp_path/'schema.json').read_text(encoding='utf-8'))
    assert list(schema['buildings']) == ['Building_0', 'Building_1', 'Building_2']
    assert mapping == {f'Building_{k}': f'Building_{k}' for k in range(3)}
    for k in range(3):
        config = schema['buildings'][f'Building_{k}']
        assert config['original_id'] == f'Building_{k}' and config['energy_simulation'] == f'Building_{k}.csv'
        assert (tmp_path/config['energy_simulation']).read_text(encoding='utf-8') == f'load\n{k}\n'
        assert (tmp_path/config['bill_tariff']).read_text(encoding='utf-8') == f'rate\n{k}\n'
        assert f'Building_{k}_moto_unit_01_socket_1' in config['chargers']
    assert not list(tmp_path.glob('.renumber_*'))
    assert bi.dataset_name(schema, 2) == 'Building_2' and bi.originals_by_name(schema)['Building_1'] == 1


def test_a_schema_out_of_inventory_order_is_refused(tmp_path):
    with pytest.raises(ValueError):
        bi.renumber_dataset(_tiny(tmp_path, (0, 2)), (0, 1))


def test_the_builder_checks_the_codes_before_the_gates_and_records_the_map_hash():
    assert 'bi.renumber_dataset(out, request.buildings)' in BUILDER
    assert BUILDER.index('bi.renumber_dataset(out, request.buildings)') < BUILDER.index('clean_orphans(out, audit_dir)\n')
    assert "'building_id_map':" in BUILDER and 'D-V6-118' in BUILDER
    assert "['name'] = inventory[bi.label_number(name)].name" in BUILDER   # every schema building carries its name


def test_the_built_v6_dataset_uses_the_one_code_and_names_every_building():
    schema_path = CAMPAIGN/'dataset/schema.json'
    if not schema_path.exists():
        pytest.skip(f'{CAMPAIGN} not built in this checkout')
    schema = json.loads(schema_path.read_text(encoding='utf-8'))
    names = list(schema['buildings'])
    assert names == [f'Building_{k}' for k in range(14)]
    assert [schema['buildings'][n].get('original_id') for n in names] == names
    inventory = pd.read_csv(CAMPAIGN/'raw/buildingcsv/building.csv')
    assert inventory['ID_Edificio'].tolist() == names
    assert [schema['buildings'][n]['name'] for n in names] == inventory['Nombre_Edificio'].str.strip().tolist()
    path = CAMPAIGN/'audit'/bi.MAP_FILE
    document = json.loads(path.read_text(encoding='utf-8'))
    assert document['map'] == dict(zip(names, names))
    manifest = json.loads((CAMPAIGN/'dataset_build_manifest.json').read_text(encoding='utf-8'))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest['building_id_map'] == {'path': 'audit/building_id_map.json', 'sha256': digest,
                                           'decision': bi.DECISION}
    acceptance = json.loads((CAMPAIGN/'dataset_acceptance.json').read_text(encoding='utf-8'))
    assert acceptance['building_id_map']['sha256'] == digest
    for name in names:
        chargers = schema['buildings'][name].get('chargers') or {}
        assert chargers and all(c.startswith(f'{name}_') for c in chargers)
