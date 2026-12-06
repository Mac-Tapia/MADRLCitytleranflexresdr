"""tools/ops/fresh_workflow.py derives the agent count from the configured dataset, not a fixed count (D-V6-62)."""
from tools.ops.fresh_workflow import agent_count_errors


def _schema(n, excluded=0):
    buildings = {f'Building_{i}': {'include': True} for i in range(n)}
    buildings.update({f'Off_{i}': {'include': False} for i in range(excluded)})
    return {'buildings': buildings}


def test_fourteen_buildings_in_every_split_pass():
    schemas = {'train_2023': _schema(14), 'validation_2024': _schema(14, excluded=1), 'test_2025': _schema(14)}
    assert agent_count_errors(schemas) == []


def test_a_split_with_other_buildings_fails():
    schemas = {'train_2023': _schema(14), 'validation_2024': _schema(15), 'test_2025': _schema(14)}
    assert agent_count_errors(schemas) == ['agent_count_mismatch:validation_2024']


def test_declared_count_of_the_workflow_manifest_is_enforced():
    schemas = {'train_2023': _schema(15), 'validation_2024': _schema(15), 'test_2025': _schema(15)}
    assert agent_count_errors(schemas, declared=14) == ['agent_count_mismatch:train_2023',
                                                        'agent_count_mismatch:validation_2024',
                                                        'agent_count_mismatch:test_2025']
