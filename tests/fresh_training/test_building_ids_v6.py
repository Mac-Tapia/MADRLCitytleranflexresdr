"""SPEC-016 D-V6-74 (owner, 2026-12-04): the dataset buildings are Building_0 .. Building_13 in inventory order.

Sources keep the inventory ID (B02 ...); the dataset uses the agents' index 0..n-1, every schema building carries
``original_id`` and audit/building_id_map.json gives new -> original, with its sha256 in the build manifest.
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
SITE = (2, 3, 4, 5, 7, 8, 9, 10, 12, 13, 14, 15, 16, 17)


def test_the_map_follows_the_inventory_order():
    mapping = bi.id_map(SITE)
    assert list(mapping) == [f'Building_{k}' for k in range(14)]
    assert mapping['Building_0'] == 'B02' and mapping['Building_4'] == 'B07' and mapping['Building_13'] == 'B17'
    with pytest.raises(ValueError):
        bi.id_map((2, 3, 2))


def _tiny(tmp_path, originals=(2, 3, 4)):
    buildings = {}
    for b in originals:
        (tmp_path/f'Building_{b}.csv').write_text(f'load\n{b}\n', encoding='utf-8')
        (tmp_path/f'pricing_{b}.csv').write_text(f'price\n{b}\n', encoding='utf-8')
        (tmp_path/f'bill_tariff_Building_{b}.csv').write_text(f'rate\n{b}\n', encoding='utf-8')
        buildings[f'Building_{b}'] = {'energy_simulation': f'Building_{b}.csv', 'pricing': f'pricing_{b}.csv',
                                      'bill_tariff': f'bill_tariff_Building_{b}.csv',
                                      'chargers': {f'B{b:02d}_moto_unit_01_socket_1': {}}}
    (tmp_path/'schema.json').write_text(json.dumps({'buildings': buildings}), encoding='utf-8')
    return tmp_path


def test_renumbering_renames_schema_and_files_without_overwriting(tmp_path):
    # Building_2 -> Building_0 and Building_4 -> Building_2: a one-step rename would overwrite B04's file
    mapping = bi.renumber_dataset(_tiny(tmp_path), (2, 3, 4))
    schema = json.loads((tmp_path/'schema.json').read_text(encoding='utf-8'))
    assert list(schema['buildings']) == ['Building_0', 'Building_1', 'Building_2']
    assert mapping == {'Building_0': 'B02', 'Building_1': 'B03', 'Building_2': 'B04'}
    for k, b in enumerate((2, 3, 4)):
        config = schema['buildings'][f'Building_{k}']
        assert config['original_id'] == f'B{b:02d}'
        assert config['energy_simulation'] == f'Building_{k}.csv'
        assert (tmp_path/config['energy_simulation']).read_text(encoding='utf-8') == f'load\n{b}\n'
        assert (tmp_path/config['pricing']).read_text(encoding='utf-8') == f'price\n{b}\n'
        assert (tmp_path/config['bill_tariff']).read_text(encoding='utf-8') == f'rate\n{b}\n'
        assert f'B{b:02d}_moto_unit_01_socket_1' in config['chargers']      # charger IDs keep the inventory ID
    assert not list(tmp_path.glob('.renumber_*'))
    assert bi.dataset_name(schema, 4) == 'Building_2' and bi.originals_by_name(schema)['Building_1'] == 3


def test_a_schema_without_original_id_keeps_its_names():
    schema = {'buildings': {'Building_2': {}, 'Building_17': {}}}       # trial14 and earlier
    assert bi.originals_by_name(schema) == {'Building_2': 2, 'Building_17': 17}
    assert bi.dataset_name(schema, 17) == 'Building_17'


def test_the_builder_renumbers_before_the_gates_and_records_the_map_hash():
    assert 'bi.renumber_dataset(out, request.buildings)' in BUILDER
    # the renumbering precedes the orphan cleaning and the CSV audit; the CityLearn gates run after build_dataset
    assert BUILDER.index('bi.renumber_dataset(out, request.buildings)') < BUILDER.index('clean_orphans(out, audit_dir)\n')
    assert "'building_id_map':" in BUILDER and 'SPEC-016 D-V6-74' in BUILDER


def test_the_built_v6_dataset_is_numbered_0_to_13_with_its_original_ids():
    schema_path = CAMPAIGN/'dataset/schema.json'
    if not schema_path.exists():
        pytest.skip(f'{CAMPAIGN} not built in this checkout')
    schema = json.loads(schema_path.read_text(encoding='utf-8'))
    names = list(schema['buildings'])
    assert names == [f'Building_{k}' for k in range(len(names))] and len(names) == 14
    originals = [schema['buildings'][n].get('original_id') for n in names]
    assert all(originals), 'every building needs its original_id'
    # coherent with the inventory: the site's IDs in the order of raw/buildingcsv/building.csv
    inventory = pd.read_csv(CAMPAIGN/'raw/buildingcsv/building.csv')['ID_Edificio'].str.replace('_', '').tolist()
    assert originals == [i for i in inventory if i in set(originals)]
    path = CAMPAIGN/'audit'/bi.MAP_FILE
    document = json.loads(path.read_text(encoding='utf-8'))
    assert document['map'] == dict(zip(names, originals))
    manifest = json.loads((CAMPAIGN/'dataset_build_manifest.json').read_text(encoding='utf-8'))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert manifest['building_id_map'] == {'path': 'audit/building_id_map.json', 'sha256': digest,
                                           'decision': bi.DECISION}
    acceptance = json.loads((CAMPAIGN/'dataset_acceptance.json').read_text(encoding='utf-8'))
    assert acceptance['building_id_map']['sha256'] == digest
    for name in names:
        config = schema['buildings'][name]
        assert (CAMPAIGN/'dataset'/config['energy_simulation']).exists()
        assert config['energy_simulation'] == f'{name}.csv'
