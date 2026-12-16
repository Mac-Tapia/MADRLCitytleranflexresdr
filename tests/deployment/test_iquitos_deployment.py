"""SPEC-019 D-19.7 (with D-19.1, FR-019.7, FR-019.10 and FR-019.11) applied to Iquitos.

configs/sites/iquitos_despliegue.yaml extends configs/sites/iquitos.yaml (read by the dataset builder, part of the
build hash of iquitos_v6_trial31 and of the frozen factura_v30) without modifying it, and declares every template
field that file lacks. Its numbers are tied to the dataset they describe: the import limit is the one
uc3m/application/dataset/grid_connection.py computes over trial31, and the assignment covers exactly the agents of
the trial31 schema. docs/audits/plan_computo_concesion_iquitos.json is the compute plan from the measured H100
pilot records; it is recomputed from them where the local copy exists.
"""
import hashlib
import json
from pathlib import Path

import pytest
import yaml

from uc3m.application.dataset.grid_connection import connection_limits
from uc3m.application.deployment import compute_plan as cp
from uc3m.application.deployment import partition as pt
from uc3m.application.deployment import site_template as st

REPO = st.REPO
BASE = REPO/'configs/sites/iquitos.yaml'
DEPLOYMENT = REPO/'configs/sites/iquitos_despliegue.yaml'
DATASET = REPO/'data/campaigns/iquitos_v6_trial31'
SCHEMA = DATASET/'splits/train_2023/schema.json'
PLAN = REPO/'docs/audits/plan_computo_concesion_iquitos.json'


def test_the_iquitos_deployment_declaration_is_complete_and_leaves_the_dataset_site_untouched():
    before = hashlib.sha256(BASE.read_bytes()).hexdigest()
    report = st.check_site(DEPLOYMENT)
    assert hashlib.sha256(BASE.read_bytes()).hexdigest() == before
    assert report.ok, st.format_report(report)
    assert report.spec017_loadable
    raw, spec017 = st.load_declaration(DEPLOYMENT)
    assert spec017 == BASE
    assert raw['distribution_company']['name'] == 'Electro Oriente S.A.A.'
    assert raw['electrical_system']['system'] == 'aislado'
    # SPEC-017 D-017-1: the peak block is cited and keeps the hours the dataset uses
    base = yaml.safe_load(BASE.read_text(encoding='utf-8'))
    assert raw['peak_block']['origin'] == 'cited' and raw['peak_block']['hours'] == base['peak_block']['hours']


def test_the_dataset_builder_does_not_read_the_deployment_declaration():
    builder = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')
    assert 'iquitos_despliegue' not in builder
    assert "configs/sites/iquitos.yaml" in builder


@pytest.mark.skipif(not DATASET.is_dir(), reason='iquitos_v6_trial31 is not built in this checkout')
def test_the_declared_import_limit_is_the_one_computed_over_trial31():
    limits = connection_limits(DATASET)
    (point,) = st.connection_points(st.load_declaration(DEPLOYMENT)[0])
    assert point.import_limit_kw == pytest.approx(limits['import_kw'], abs=0.05)
    assert point.export_limit_kw is None and limits['export_kw'] is None        # SPEC-016 D-V6-135


@pytest.mark.skipif(not SCHEMA.is_file(), reason='iquitos_v6_trial31 is not built in this checkout')
def test_the_declared_assignment_partitions_trial31_into_the_campaign_team():
    schema = json.loads(SCHEMA.read_text(encoding='utf-8'))
    assignment = pt.declared(st.building_assignment(st.load_declaration(DEPLOYMENT)[0]))
    assert set(assignment.points) == set(pt.included_buildings(schema))
    (team,) = pt.partition_schema(schema, assignment, root_directory=SCHEMA.parent)
    assert team.point == 'iquitos_district' and len(team.buildings) == 14
    assert set(team.vehicles) == set(schema['electric_vehicles_def'])


def _write(folder: Path, name: str, raw: dict) -> Path:
    path = folder/name
    path.write_text(yaml.safe_dump(raw), encoding='utf-8')
    return path


@pytest.mark.parametrize('case, message', [
    ('missing_base', 'does not exist'),
    ('other_name', 'differs from the extended site'),
    ('nested', 'one level only'),
])
def test_extends_is_rejected_when_it_cannot_be_resolved(tmp_path, case, message):
    _write(tmp_path, 'base.yaml', {'schema_version': 1, 'name': 'site'})
    _write(tmp_path, 'nested.yaml', {'schema_version': 1, 'name': 'site', 'extends': 'base.yaml'})
    target = {'missing_base': 'absent.yaml', 'other_name': 'base.yaml', 'nested': 'nested.yaml'}[case]
    name = 'other' if case == 'other_name' else 'site'
    path = _write(tmp_path, 'deployment.yaml', {'schema_version': 1, 'name': name, 'extends': target})
    with pytest.raises(ValueError, match=message):
        st.load_declaration(path, repo=tmp_path)
    report = st.check_site(path, repo=tmp_path)
    assert not report.ok and report.gaps() == ('extends',)


def test_the_compute_plan_evidence_is_declared_and_reproducible():
    evidence = json.loads(PLAN.read_text(encoding='utf-8'))
    plan = evidence['plan']
    assert plan['scaling'].startswith('linear per agent') and 'P-19-4' in plan['scaling']
    assert set(plan['algorithms']) == {'HAPPO', 'MATD3', 'MAAC'}
    assert plan['episodes'] == 1806 == (54 + 504 + 1620 + 2160 + 1080) // 3
    assert all(team['fits'] for algo in plan['algorithms'].values() for team in algo['teams'])
    assert 'factura_v26' in evidence['source'] and 'factura_v30' in evidence['limitation']
    paths = [REPO/r['path'] for r in evidence['records']]
    if not all(p.is_file() for p in paths):
        pytest.skip('the local copy of the H100 pilot records is not in this checkout (outputs/ is not versioned)')
    for record, path in zip(evidence['records'], paths):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == record['sha256'], path
    again = cp.plan_as_dict(cp.concession_plan(cp.load_records(paths), {'iquitos_district': 14},
                                               episodes=plan['episodes'],
                                               memory_budget_gib=plan['memory_budget_gib'],
                                               memory_budget_source=plan['memory_budget_source']))
    for algo, values in plan['algorithms'].items():
        assert again['algorithms'][algo]['total_hours'] == pytest.approx(values['total_hours'])
