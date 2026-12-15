"""SPEC-019 D-19.2 and FR-019.2: the data checklist, run before the dataset is built.

Each gap names the building and the datum. A building without measured bills is rejected; its schedule and its
type are never required (SPEC-016 D-V6-76). The buildings are synthetic, internal to the test (D-19.3(b)).
"""
from pathlib import Path

import pytest

from uc3m.application.deployment import data_checklist as dc

IQUITOS_INPUTS = Path(__file__).resolve().parents[2]/'CityLearn/data/buildingcsv'


def _messages(report):
    return [(f.building, f.datum, f.severity) for f in report.findings]


def test_complete_buildings_are_ready_to_build(tmp_path, buildings_writer):
    report = dc.check_folder(buildings_writer(tmp_path, 3))
    assert report.ok and report.findings == () and report.buildings == ('Building_0', 'Building_1', 'Building_2')
    assert report.measured_months == {'Building_0': 12, 'Building_1': 12, 'Building_2': 12}


def test_a_building_without_bills_is_rejected_by_name(tmp_path, buildings_writer):
    report = dc.check_folder(buildings_writer(tmp_path, 3, bills={'Building_1': None}))
    assert report.rejected == ('Building_1',)
    assert ('Building_1', 'bills', dc.ERROR) in _messages(report)
    assert 'Building_1' in dc.format_report(report) and 'do not build' in dc.format_report(report)


@pytest.mark.parametrize('row, datum', [
    ('Building_0,S,,5,None,4,0,Autos', 'Area_Techada_m2'),
    ('Building_0,S,0,5,None,4,0,Autos', 'Area_Techada_m2'),
    ('Building_0,S,900,5,None,4,,Autos', 'Area_Estacionamiento_m2'),
    ('Building_0,S,900,5,None,4,-3,Autos', 'Area_Estacionamiento_m2'),
    ('Building_0,S,900,5,,4,0,Autos', 'Sistemas_Refrigeracion_Grandes'),
    ('Building_0,S,900,5,None,,0,Autos', 'Cant_Est_Unidades_Autonomas_Split'),
    ('Building_0,S,900,5,None,2.5,0,Autos', 'Cant_Est_Unidades_Autonomas_Split'),
])
def test_each_missing_inventory_datum_is_named(tmp_path, buildings_writer, row, datum):
    report = dc.check_folder(buildings_writer(tmp_path, 2, rows={'Building_0': row}))
    assert report.rejected == ('Building_0',)
    assert ('Building_0', datum, dc.ERROR) in _messages(report)


def test_zero_parking_and_no_large_systems_are_declared_values(tmp_path, buildings_writer):
    report = dc.check_folder(buildings_writer(tmp_path, 1, rows={'Building_0': 'Building_0,S,900,5,None,0,0,'}))
    assert report.ok, _messages(report)


def test_bills_without_energy_or_demand_are_rejected(tmp_path, buildings_writer):
    no_energy = ['Building_0;ene;2023;;;1;0,5;0;0;BT3']
    no_demand = ['Building_1;ene;2023;100;300;1;;400;100;BT3', 'Building_1;feb;2023;100;300;1;1,7;400;100;BT3']
    report = dc.check_folder(buildings_writer(tmp_path, 3, bills={'Building_0': no_energy, 'Building_1': no_demand}))
    assert report.rejected == ('Building_0', 'Building_1')
    assert ('Building_0', 'peak / off-peak energy', dc.WARNING) in _messages(report)
    assert ('Building_1', 'load factor', dc.WARNING) in _messages(report)
    assert ('Building_1', 'maximum demand / load factor', dc.ERROR) in _messages(report)


def test_a_measured_maximum_demand_replaces_the_load_factor(tmp_path):
    rows = [{'month': 1, 'year': 2023, 'peak_kwh': 10.0, 'offpeak_kwh': 20.0, 'load_factor': None,
             'max_demand_kw': 5.0}]
    findings, months = dc.check_bills('Building_7', rows)
    assert findings == [] and months == 1


def test_bill_file_columns_and_orphan_bills(tmp_path, buildings_writer):
    folder = buildings_writer(tmp_path, 2)
    (folder/'Building_1.csv').write_text('ID;Mes;Anio;EnergiaActivaHoraPunta\nB;ene;2023;1\n', encoding='utf-8')
    (folder/'Building_9.csv').write_text((folder/'Building_0.csv').read_text(encoding='utf-8'), encoding='utf-8')
    report = dc.check_folder(folder)
    messages = _messages(report)
    assert any(b == 'Building_1' and 'energiaactivafuerapunta' in d for b, d, _ in messages), messages
    assert ('Building_9', 'inventory', dc.ERROR) in messages
    assert report.rejected == ('Building_1', 'Building_9')


def test_missing_inventory_is_reported(tmp_path):
    report = dc.check_folder(tmp_path)
    assert not report.ok and report.findings[0].datum == 'building.csv'


def test_no_schedule_and_no_type_are_required(tmp_path, buildings_writer):
    # SPEC-016 D-V6-76: the inventory without its declared-use column still passes; a declared schedule may name
    # only inventory buildings.
    folder = buildings_writer(tmp_path, 2)
    text = (folder/'building.csv').read_text(encoding='utf-8')
    assert 'Tipo_Uso' not in text
    inventory = dc.read_inventory(folder/'building.csv')
    bills = {b: dc.read_bills(folder/f'{b}.csv')[0] for b in inventory}
    assert dc.check_site_data(inventory, bills, declared_schedules={'Building_0': {}}).ok
    report = dc.check_site_data(inventory, bills, declared_schedules={'Building_5': {}})
    assert ('Building_5', 'declared schedule', dc.ERROR) in _messages(report)


def test_cli_exit_code_and_messages(tmp_path, buildings_writer, capsys):
    from tools.deployment import check_building_data as cli
    assert cli.main([str(buildings_writer(tmp_path/'ok', 2))]) == 0
    assert cli.main([str(buildings_writer(tmp_path/'bad', 2, bills={'Building_0': None}))]) == 1
    out = capsys.readouterr().out
    assert 'Building_0: bills: no measured bills' in out


@pytest.mark.skipif(not (IQUITOS_INPUTS/'building.csv').is_file(), reason='CityLearn submodule not checked out')
def test_the_iquitos_inputs_pass_the_checklist():
    report = dc.check_folder(IQUITOS_INPUTS)
    assert report.ok, [str(f) for f in report.findings]
    assert len(report.buildings) == len(dc.read_inventory(IQUITOS_INPUTS/'building.csv'))
