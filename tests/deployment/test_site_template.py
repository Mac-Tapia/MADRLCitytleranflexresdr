"""SPEC-019 D-19.1, FR-019.1 and FR-019.7: the Peruvian site template and its validator.

The template lists every field of D-19.1 (and the grid connection of FR-019.7 and the building connection points of
FR-019.10); a filled site keeps no A_COMPLETAR marker and every value has its origin and a source with a link or a
repository path. configs/sites/iquitos.yaml is checked without being modified.
"""
import hashlib
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from uc3m.application.dataset import site as site_config
from uc3m.application.deployment import grid_coordination as gc
from uc3m.application.deployment import site_template as st

from tests.deployment.conftest import LINK

IQUITOS = st.REPO/'configs/sites/iquitos.yaml'


def test_template_lists_every_field_and_marks_what_the_site_provides():
    raw = st.load_template()
    assert st.check_template(raw) == ()
    assert set(st.FIELDS) <= set(raw)
    marked = {name for name in st.FIELDS if st._markers(raw[name], name)}
    complete = set(st.FIELDS) - marked
    assert complete == {'time_zone'}, complete          # the only value equal for every place of Peru
    for name in marked:
        assert raw[name]['to_provide'].strip(), name
    assert raw['holidays']['national_file'] == 'configs/dataset/peru_holidays.yaml'
    # FR-017.5: every number of the template has its origin
    assert site_config.undeclared_values(raw) == [] and site_config.unknown_origins(raw) == []


def test_template_used_as_a_site_is_rejected_field_by_field():
    report = st.check_site(st.TEMPLATE)
    assert not report.ok
    expected = {name for name in st.FIELDS if name != 'time_zone'} | {'name'}
    assert set(report.gaps()) == expected
    assert any(st.MARKER in i.message for i in report.issues if i.field == 'grid_connection')


def test_template_rejects_a_marker_without_its_instruction():
    raw = st.load_template()
    del raw['climate']['to_provide']
    issues = st.check_template(raw)
    assert [i.field for i in issues] == ['climate'] and 'to_provide' in issues[0].message
    del raw['export_price']
    assert {i.field for i in st.check_template(raw)} == {'climate', 'export_price'}


def test_a_filled_site_passes(tmp_path, site_writer):
    report = st.check_site(site_writer(tmp_path), repo=tmp_path)
    assert report.ok, [str(i) for i in report.issues]
    assert report.spec017_loadable


@pytest.mark.parametrize('field, change, fragment', [
    ('climate', {'series': 'A_COMPLETAR'}, 'A_COMPLETAR'),
    ('distribution_company', {'name': 'X', 'origin': 'invented', 'source': LINK}, 'origin'),
    ('export_price', {'file': 'export.csv', 'origin': 'cited', 'source': 'a book somewhere'}, 'no link'),
    ('tariff_sheet', {'file': 'missing.csv', 'origin': 'cited', 'source': LINK}, 'does not exist'),
    ('electrical_system', {'system': 'SEN', 'operator': 'COES', 'origin': 'cited', 'source': LINK}, 'SEIN'),
    ('bioclimatic_zone', {'zone': 'z', 'origin': 'cited', 'source': LINK}, 'needs the values'),
    ('peak_block', {'hours': [25], 'origin': 'assumption', 'note': 'x'}, '0-23'),
    ('location', {'latitude': -15.0, 'longitude': -70.0, 'time_zone_name': 'America/Lima', 'origin': 'cited'},
     'without its source'),
])
def test_each_incomplete_field_is_named(tmp_path, site_writer, field, change, fragment):
    report = st.check_site(site_writer(tmp_path, **{field: change}), repo=tmp_path)
    assert not report.ok
    assert any(i.field == field and fragment in i.message for i in report.issues), [str(i) for i in report.issues]


def test_a_missing_field_is_named(tmp_path, site_writer):
    path = site_writer(tmp_path)
    raw = yaml.safe_load(path.read_text(encoding='utf-8'))
    del raw['holidays']
    path.write_text(yaml.safe_dump(raw), encoding='utf-8')
    report = st.check_site(path, repo=tmp_path)
    assert report.gaps() == ('holidays',)


def test_iquitos_is_checked_without_being_modified():
    before = hashlib.sha256(IQUITOS.read_bytes()).hexdigest()
    report = st.check_site(IQUITOS)
    assert hashlib.sha256(IQUITOS.read_bytes()).hexdigest() == before
    assert report.spec017_loadable                                 # SPEC-017 contract still holds
    assert report.resolved_by_file == {'grid_emission_factor': 'configs/dataset/grid_emissions.yaml',
                                       'holidays': 'configs/dataset/peru_holidays.yaml',
                                       'tariff_sheet': 'data/tariffs/osinergmin/bill_tariffs.csv'}
    # The SPEC-017 site predates the template: these D-19.1 / FR-019.7 / FR-019.10 / D-19.2 fields are not declared
    # in it (editing it would change the build hash of trial31 and the frozen factura_v30); the deployment
    # declaration configs/sites/iquitos_despliegue.yaml extends it with them (tests/deployment/test_iquitos_deployment.py).
    assert set(report.gaps()) == {'time_zone', 'elevation_m', 'electrical_system', 'distribution_company',
                                  'export_price', 'climate', 'bioclimatic_zone', 'grid_connection',
                                  'building_connection_points', 'building_data'}
    assert all('no link' in i.message for i in report.issues if i.field in ('time_zone', 'elevation_m'))


# FR-019.7: connection points with the public grid


def _raw(tmp_path, site_writer, **kwargs):
    return yaml.safe_load(site_writer(tmp_path, **kwargs).read_text(encoding='utf-8'))


def test_connection_points_feed_the_grid_coordination(tmp_path, site_writer):
    points = st.connection_points(_raw(tmp_path, site_writer))
    assert [p.id for p in points] == ['P1', 'P2'] and points[0].electrical_system == 'SEIN'
    now = datetime(2027, 1, 1, 12, tzinfo=timezone(timedelta(hours=-5)))
    condition = gc.SystemCondition('normal', now + timedelta(hours=1), 'COES')
    decision = gc.decide_point(points[0].limits(), now, condition=condition)
    assert decision.mode == gc.MADRL and decision.import_limit_kw == 100.0 and decision.export_limit_kw == 40.0


@pytest.mark.parametrize('point, fragment', [
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'export_limit_kw': 1.0,
      'origin': 'cited', 'source': LINK}, 'missing'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': -1.0,
      'export_limit_kw': 1.0, 'origin': 'cited', 'source': LINK}, 'finite magnitude'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': float('nan'),
      'export_limit_kw': 1.0, 'origin': 'cited', 'source': LINK}, 'finite magnitude'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': 1.0,
      'export_limit_kw': 1.0, 'origin': 'cited'}, 'source'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': 1.0,
      'export_limit_kw': 1.0, 'source': LINK}, 'origin'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': 1.0,
      'export_limit_kw': None, 'origin': 'cited', 'source': LINK}, 'export_limit_rule'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': 1.0,
      'export_limit_kw': 1.0, 'origin': 'cited', 'source': 'a contract on paper'}, 'no link'),
    ({'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'red', 'import_limit_kw': 1.0,
      'export_limit_kw': 1.0, 'origin': 'cited', 'source': LINK}, 'electrical_system'),
])
def test_a_bad_connection_point_is_rejected(tmp_path, site_writer, point, fragment):
    raw = _raw(tmp_path, site_writer, points=[point], assignment={'Building_0': 'P1'})
    with pytest.raises(ValueError, match=fragment):
        st.connection_points(raw)
    report = st.check_site(tmp_path/'site.yaml', repo=tmp_path)
    assert 'grid_connection' in report.gaps()


def test_no_export_cap_needs_its_rule_and_keeps_the_projection_out(tmp_path, site_writer):
    point = {'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'aislado', 'import_limit_kw': 10.0,
             'export_limit_kw': None, 'export_limit_rule': 'no cap, see source', 'origin': 'design_rule',
             'source': LINK}
    raw = _raw(tmp_path, site_writer, points=[point], assignment={'Building_0': 'P1'}, system='aislado')
    (decl,) = st.connection_points(raw)
    assert decl.export_limit_kw is None
    with pytest.raises(ValueError, match='no export cap'):
        decl.limits()


def test_repeated_points_and_unknown_assignment_are_rejected(tmp_path, site_writer):
    point = {'id': 'P1', 'distribution_company': 'D', 'electrical_system': 'SEIN', 'import_limit_kw': 1.0,
             'export_limit_kw': 1.0, 'origin': 'cited', 'source': LINK}
    with pytest.raises(ValueError, match='repeated'):
        st.connection_points(_raw(tmp_path, site_writer, points=[point, dict(point)]))
    raw = _raw(tmp_path, site_writer, points=[point], assignment={'Building_0': 'P9'})
    with pytest.raises(ValueError, match='P9'):
        st.building_assignment(raw)
    assert 'building_connection_points' in st.check_site(tmp_path/'site.yaml', repo=tmp_path).gaps()


def test_cli_checks_the_template_and_reports_iquitos(capsys):
    from tools.deployment import validate_site_config as cli
    assert cli.main(['--template']) == 0
    assert cli.main([str(IQUITOS)]) == 1
    out = capsys.readouterr().out
    assert '[resolved by file] holidays' in out and '[missing] grid_connection' in out
