"""SPEC-019 D-19.3(c): the declared use describes the sample, any number of buildings; the dataset never reads it."""
import ast
import json
from pathlib import Path

import pytest

from uc3m.application.evaluation.sample_description import USE_COLUMN, describe_sample, sample_markdown

ROOT = Path(__file__).resolve().parents[2]


def _site(tmp_path, mapping, inventory):
    (tmp_path/'audit').mkdir()
    (tmp_path/'audit'/'building_id_map.json').write_text(json.dumps({'map': mapping}), encoding='utf-8')
    csv_path = tmp_path/'building.csv'
    lines = ['ID_Edificio,Nombre_Edificio,Area_Techada_m2,Tipo_Uso_CityLearn']
    lines += [f'{i},{n},{a},{u}' for i, n, a, u in inventory]
    csv_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return csv_path


def test_rows_follow_the_dataset_for_any_number_of_buildings(tmp_path):
    inventory = [('Building_0', 'Dos', '250', 'Industrial'), ('Building_1', 'Tres', '', ''), ('Building_2', 'Cuatro', '100', 'Office')]
    mapping = {'Building_1': 'Building_1', 'Building_0': 'Building_0'}               # Building_2 of the inventory left out, any N
    rows = describe_sample(tmp_path, _site(tmp_path, mapping, inventory))
    assert [r['building'] for r in rows] == ['Building_0', 'Building_1']
    assert rows[0]['declared_use'] == 'Industrial' and rows[1]['declared_use'] is None
    text = sample_markdown(rows)
    assert 'Muestra de 2 edificios con 1 usos declarados' in text and 'sin dato' in text


def test_a_dataset_building_missing_from_the_inventory_is_refused(tmp_path):
    with pytest.raises(ValueError):
        describe_sample(tmp_path, _site(tmp_path, {'Building_0': 'Building_6'}, [('Building_2', 'Cuatro', '1', 'Office')]))


def test_no_dataset_module_reads_the_declared_use():
    readers = []
    for folder in ('uc3m/application/dataset', 'tools/dataset', 'CityLearn/citylearn'):
        for path in sorted((ROOT/folder).rglob('*.py')):
            tree = ast.parse(path.read_text(encoding='utf-8'))
            if any(isinstance(n, ast.Constant) and n.value == USE_COLUMN for n in ast.walk(tree)):
                readers.append(path.relative_to(ROOT).as_posix())
    # SPEC-016 D-V6-85 (owner 2026-12-05): the declared use is read once, by the EV pilot (PC by use), and by no
    # building model; the inventory keeps it only as ``ev_pilot_use``.
    assert readers == ['tools/dataset/buildingcsv_inputs.py']
    source = (ROOT/readers[0]).read_text(encoding='utf-8')
    assert source.count(f'"{USE_COLUMN}"') == 1 and f'ev_pilot_use=str(row.get("{USE_COLUMN}"' in source
