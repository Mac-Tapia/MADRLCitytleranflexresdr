"""SPEC-019 D-19.6(d) and FR-019.10: one MADRL team per connection point, from an existing schema.

The partition never rebuilds the dataset: each team schema is the original one with only its buildings and
vehicles, reading the CSVs from the original folder. The example keeps the 14 buildings of a schema shaped like
Iquitos in one pending point; the universality case uses other building counts. Schemas are synthetic (D-19.3(b)).
"""
import json

import pytest
import yaml

from uc3m.application.deployment import partition as pt
from uc3m.application.deployment import site_template as st


def _load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def test_fourteen_buildings_stay_in_one_pending_point(tmp_path, schema_writer):
    path = schema_writer(tmp_path, 14)
    schema = _load(path)
    assignment = pt.single_point(schema)
    assert assignment.status == pt.ASSIGNMENT_PENDING and assignment.point_ids == (pt.PENDING_POINT,)
    (team,) = pt.partition_schema(schema, assignment, root_directory=tmp_path)
    assert team.buildings == tuple(f'Building_{i}' for i in range(14))
    expected = dict(schema, root_directory=str(tmp_path.resolve()))
    assert team.schema == expected                     # the same team the campaign trains, only the root set
    assert schema['root_directory'] is None            # the input schema is never modified


def test_declared_points_split_buildings_and_their_vehicles(tmp_path, schema_writer):
    schema = _load(schema_writer(tmp_path, 5, vehicles_per_building=3))
    assignment = pt.declared({'Building_0': 'P1', 'Building_1': 'P2', 'Building_2': 'P1', 'Building_3': 'P2',
                              'Building_4': 'P3'})
    teams = {t.point: t for t in pt.partition_schema(schema, assignment, root_directory=tmp_path)}
    assert set(teams) == {'P1', 'P2', 'P3'}
    assert teams['P1'].buildings == ('Building_0', 'Building_2')
    assert set(teams['P1'].schema['buildings']) == {'Building_0', 'Building_2'}
    assert all(v.startswith(('Building_0_', 'Building_2_')) for v in teams['P1'].schema['electric_vehicles_def'])
    assert sum(len(t.vehicles) for t in teams.values()) == len(schema['electric_vehicles_def'])
    assert all(t.schema['random_seed'] == schema['random_seed'] for t in teams.values())


def test_every_building_needs_one_known_point(tmp_path, schema_writer):
    schema = _load(schema_writer(tmp_path, 3))
    with pytest.raises(ValueError, match='without a connection point'):
        pt.partition_schema(schema, pt.declared({'Building_0': 'P1'}), root_directory=tmp_path)
    with pytest.raises(ValueError, match='not agents'):
        pt.partition_schema(schema, pt.declared({'Building_0': 'P1', 'Building_1': 'P1', 'Building_2': 'P1',
                                                 'Building_9': 'P2'}), root_directory=tmp_path)


def test_a_vehicle_shared_by_two_points_or_orphaned_is_rejected(tmp_path, schema_writer):
    schema = _load(schema_writer(tmp_path, 2))
    table = tmp_path/schema['buildings']['Building_1']['electric_vehicle_arrivals']
    table.write_text(table.read_text(encoding='utf-8') + 'Building_0_car_00,car,7,9,1.0\n', encoding='utf-8')
    split = pt.declared({'Building_0': 'P1', 'Building_1': 'P2'})
    with pytest.raises(ValueError, match='one connection point'):
        pt.partition_schema(schema, split, root_directory=tmp_path)
    schema = _load(schema_writer(tmp_path/'b', 2))
    schema['electric_vehicles_def']['ghost_car'] = {'include': True}
    with pytest.raises(ValueError, match='arrive at no building'):
        pt.partition_schema(schema, pt.single_point(schema), root_directory=tmp_path/'b')


def test_the_site_declares_the_assignment(tmp_path, site_writer, schema_writer):
    raw = yaml.safe_load(site_writer(tmp_path/'site').read_text(encoding='utf-8'))
    assignment = pt.declared(st.building_assignment(raw))
    schema = _load(schema_writer(tmp_path/'schema', 3))
    teams = pt.partition_schema(schema, assignment, root_directory=tmp_path/'schema')
    assert [(t.point, len(t.buildings)) for t in teams] == [('P1', 2), ('P2', 1)]


def test_cli_writes_team_schemas_outside_the_dataset(tmp_path, schema_writer, site_writer, capsys):
    from tools.deployment import partition_schema as cli
    path = schema_writer(tmp_path/'dataset', 3)
    assert cli.main([str(path), '--out', str(tmp_path/'teams'), '--site', str(site_writer(tmp_path/'site'))]) == 0
    manifest = json.loads((tmp_path/'teams/partition.json').read_text(encoding='utf-8'))
    assert manifest['assignment_status'] == pt.ASSIGNMENT_DECLARED
    assert [t['agents'] for t in manifest['teams']] == [['Building_0', 'Building_1'], ['Building_2']]
    team = json.loads((tmp_path/'teams/P2/schema.json').read_text(encoding='utf-8'))
    assert team['root_directory'] == str((tmp_path/'dataset').resolve())
    with pytest.raises(SystemExit):
        cli.main([str(path), '--out', str(st.REPO/'data/should_not_be_written')])
    assert not (st.REPO/'data/should_not_be_written').exists()
