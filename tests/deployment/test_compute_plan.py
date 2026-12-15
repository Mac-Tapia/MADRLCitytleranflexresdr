"""SPEC-019 D-19.6(d-e) and FR-019.11: compute plan of a concession from the H100 pilot attempt records.

There is no factura_v30 pilot yet: the plan fails clearly without records. The records here are synthetic,
internal to the test, with the fields native_entrypoint.py writes (D-19.3(b)).
"""
import json

import pytest

from uc3m.application.deployment import compute_plan as cp


def test_without_records_the_plan_fails_and_says_why():
    with pytest.raises(ValueError, match='no attempt record of the H100 pilot'):
        cp.concession_plan([], {'P1': 14}, episodes=10, memory_budget_gib=80, memory_budget_source='x')


def test_records_without_measurements_are_not_used(record_factory):
    records = [record_factory('a1', 'HAPPO', agents=14, episodes=2, wall_s=100, ram_gib=7, vram_gib=7,
                              train_wall_clock_complete=False),
               record_factory('a2', 'HAPPO', agents=14, episodes=2, wall_s=100, ram_gib=7, vram_gib=7, exit_code=1),
               record_factory('a3', 'HAPPO', agents=14, episodes=0, wall_s=100, ram_gib=7, vram_gib=7)]
    with pytest.raises(ValueError, match='None of the 3 records is usable') as error:
        cp.per_agent_costs(records)
    assert 'train_wall_clock_complete' in str(error.value) and 'exit_code 1' in str(error.value)


def test_cost_per_agent_and_team_plan(record_factory):
    records = [record_factory('h1', 'happo', agents=14, episodes=2, wall_s=2800, ram_gib=14, vram_gib=7),
               record_factory('h2', 'HAPPO', agents=14, episodes=4, wall_s=5600, ram_gib=28, vram_gib=7),
               record_factory('m1', 'MATD3', agents=14, episodes=2, wall_s=1400, ram_gib=7, vram_gib=14),
               record_factory('bad', 'MAAC', agents=14, episodes=2, wall_s=None, ram_gib=7, vram_gib=7)]
    plan = cp.concession_plan(records, {'P1': 14, 'P2': 6}, episodes=10, memory_budget_gib=8.0,
                              memory_budget_source='synthetic device of the test')
    assert set(plan.algorithms) == {'HAPPO', 'MATD3'} and len(plan.excluded) == 1
    happo = plan.algorithms['HAPPO']
    assert happo.cost.seconds_per_agent_episode == pytest.approx(100.0)       # 2800 / (14 x 2)
    assert happo.cost.vram_gib_per_agent == pytest.approx(0.5)                 # reserved 7 GiB / 14
    assert happo.cost.ram_gib_per_agent == pytest.approx(1.5)                  # median of 1.0 and 2.0
    assert happo.max_team_agents == 16                                          # floor(8 / 0.5)
    p1, p2 = happo.teams
    assert p1.hours == pytest.approx(100*14*10/3600) and p2.hours == pytest.approx(100*6*10/3600)
    assert happo.total_hours == pytest.approx(p1.hours + p2.hours)              # D-19.6(e): sum of the teams
    assert happo.oversized == ()
    matd3 = plan.algorithms['MATD3']
    assert matd3.max_team_agents == 8 and matd3.oversized == ('P1',)            # 14 agents need 14 GiB > 8
    assert plan.scaling.startswith('linear per agent')


def test_ram_budget_and_agents_from_the_schema(tmp_path, record_factory):
    schema = tmp_path/'schema.json'
    schema.write_text(json.dumps({'buildings': {f'Building_{i}': {'include': i != 3} for i in range(5)}}),
                      encoding='utf-8')
    record = record_factory('h1', 'MAAC', agents=None, episodes=1, wall_s=400, ram_gib=2, vram_gib=1,
                            native_arguments=['--schema-path', str(schema)])
    plan = cp.concession_plan([record], {'P1': 4}, episodes=1, memory_budget_gib=4,
                              memory_budget_source='synthetic', memory_kind='ram')
    maac = plan.algorithms['MAAC']
    assert maac.cost.seconds_per_agent_episode == pytest.approx(100.0) and maac.max_team_agents == 8


@pytest.mark.parametrize('kwargs, fragment', [
    ({'memory_budget_gib': 0}, 'memory budget'), ({'memory_budget_source': ''}, 'memory budget'),
    ({'episodes': 0}, 'episodes'), ({'memory_kind': 'disk'}, 'memory_kind')])
def test_plan_inputs_are_checked(record_factory, kwargs, fragment):
    args = {'episodes': 1, 'memory_budget_gib': 8, 'memory_budget_source': 'x', **kwargs}
    record = record_factory('h1', 'HAPPO', agents=2, episodes=1, wall_s=10, ram_gib=1, vram_gib=1)
    with pytest.raises(ValueError, match=fragment):
        cp.concession_plan([record], {'P1': 2}, **args)


def test_missing_memory_peak_blocks_the_largest_team(record_factory):
    record = record_factory('h1', 'HAPPO', agents=2, episodes=1, wall_s=10, ram_gib=1, vram_gib=1, cuda_peak={})
    with pytest.raises(ValueError, match='no vram peak'):
        cp.concession_plan([record], {'P1': 2}, episodes=1, memory_budget_gib=8, memory_budget_source='x')


def test_cli_fails_without_records_and_plans_with_them(tmp_path, record_factory, capsys):
    from tools.deployment import compute_plan as cli
    base = ['--team', 'P1=4', '--episodes', '2', '--memory-budget-gib', '8', '--memory-budget-source', 'synthetic']
    assert cli.main(['--records', str(tmp_path/'none'), *base]) == 1
    assert 'no attempt record of the H100 pilot' in capsys.readouterr().err
    attempt = tmp_path/'pilot/attempt_1'
    attempt.mkdir(parents=True)
    (attempt/'learning_evidence.json').write_text(json.dumps(
        record_factory('h1', 'HAPPO', agents=4, episodes=1, wall_s=40, ram_gib=4, vram_gib=2)), encoding='utf-8')
    assert cli.main(['--records', str(tmp_path/'pilot'), *base, '--json-out', str(tmp_path/'plan.json')]) == 0
    plan = json.loads((tmp_path/'plan.json').read_text(encoding='utf-8'))
    assert plan['algorithms']['HAPPO']['max_team_agents'] == 16 and plan['algorithms']['HAPPO']['teams'][0]['fits']
