"""WP-ALG, SPEC-015 D-M3-42 (coordinator, 2026-12-04): reference controllers act in the channel's units.

The rescale a' = low + (a + 1) / 2 (high - low) of D-M3-33(1) belongs to the [-1, 1] output of HAPPO and MATD3 only.
The RBC and the no-storage reference of the frozen evaluator (uc3m policy_inference, read only here) already give
actions in each channel's units: the as-billed air conditioning is a fraction in [0, 1] and a socket at 0 must not
charge. Through ``step_continuous`` a [0, 1] channel turned x into (x + 1) / 2, so the reference air conditioning
never went below 50 % and an idle motorcycle socket charged at 50 %. ``step_env_units`` steps those actions as
``step_continuous`` did before the rescale (HEAD 32a2c989 / CityLearn 15e105a0): clip, the optional grid, _step.
"""
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import citylearn_v3_training_common as common  # noqa: E402

SCHEMA = REPO/yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root'] \
    /'splits/train_2023/schema.json'
STEPS = 48


def _rbc():
    from uc3m.adapters.citylearn.policy_inference import RbcPolicy
    policy = RbcPolicy()
    policy.build_env(common, SCHEMA, 'E1', 0, STEPS)
    return policy


def _drive(step_name):
    """Run the real RBC (as-billed cooling) for 48 steps, with every motorcycle socket forced to 0, through the
    adapter's ``step_name``; return the per-step mismatches between the reference action and the one sent."""
    from citylearn.v3.thermal import as_billed_cooling_action
    policy = _rbc()
    adapter = policy.adapter
    sent = {}
    original = adapter._step

    def spy(action_dict):
        sent.clear()
        sent.update({agent: np.asarray(value, dtype=float).copy() for agent, value in action_dict.items()})
        return original(action_dict)

    adapter._step = spy
    cooling_errors, moto_errors, checked_cooling, checked_moto = [], [], 0, 0
    try:
        observations = policy.reset(0)
        core = policy._core
        for building in core.buildings:
            building._service_guard = False   # the units alone; the guard (SPEC-016 D-V6-140) charges a socket sent 0
        for t in range(STEPS - 1):
            actions = policy.act(observations)
            expected_cooling = {}
            for index, (building, names) in enumerate(zip(core.buildings, core.action_names)):
                for position, name in enumerate(names):
                    if name == 'cooling_device':
                        expected_cooling[(building.name, position)] = as_billed_cooling_action(building)
                    if '_moto_' in name:
                        actions[index][position] = 0.0
            _, _, dones, infos = getattr(adapter, step_name)(actions)
            for (agent, position), value in expected_cooling.items():
                checked_cooling += 1
                if not np.isclose(sent[agent][position], value, atol=1e-6):
                    cooling_errors.append((t, agent, value, float(sent[agent][position])))
            for agent, names in adapter.action_names_by_agent.items():
                applied = np.asarray(infos.get(agent, {}).get('applied_action', []), dtype=float).reshape(-1)
                for position, name in enumerate(names):
                    if '_moto_' not in name:
                        continue
                    checked_moto += 1
                    charged = applied[position] if position < applied.size and np.isfinite(applied[position]) else 0.0
                    if sent[agent][position] != 0.0 or charged > 1e-9:
                        moto_errors.append((t, agent, name, float(sent[agent][position]), float(charged)))
            observations = core.observations
            if all(dones.values()):
                break
    finally:
        adapter.close()
    assert checked_cooling > 0 and checked_moto > 0
    return cooling_errors, moto_errors


def test_reference_actions_reach_the_environment_in_the_channel_units():
    cooling_errors, moto_errors = _drive('step_env_units')
    assert cooling_errors == [], cooling_errors[:5]
    assert moto_errors == [], moto_errors[:5]


def test_the_policy_rescale_would_distort_the_reference_actions():
    """The defect step_env_units removes: through step_continuous an idle socket gets (0 + 1) / 2 = 0.5."""
    cooling_errors, moto_errors = _drive('step_continuous')
    assert moto_errors and all(sent == pytest.approx(0.5) for _, _, _, sent, _ in moto_errors)
    assert cooling_errors


def test_every_step_keeps_the_actions_sent_to_the_environment():
    adapter = common.CityLearnV3BackendAdapter(schema_path=str(SCHEMA), scenario='E1', seed=0, episode_time_steps=4,
                                               algorithm='MADRL', live_progress_path=None, trace_record_interval=0)
    try:
        adapter.reset()
        received = {}
        original = adapter._step

        def spy(action_dict):
            received.update({agent: np.asarray(value).copy() for agent, value in action_dict.items()})
            return original(action_dict)

        adapter._step = spy
        zeros = [np.zeros(adapter.action_dims[a], dtype=np.float32) for a in adapter.agents]
        for step in ('step_env_units', 'step_continuous'):
            adapter.__dict__.pop('_last_sent_actions', None)
            getattr(adapter, step)(zeros)
            assert set(adapter._last_sent_actions) == set(adapter.agents)
            for agent in adapter.agents:
                np.testing.assert_array_equal(adapter._last_sent_actions[agent], received[agent])
            # the stored copy is not the dict passed on, so a later in-place change cannot alter the record
            assert all(adapter._last_sent_actions[a] is not received[a] for a in adapter.agents)
    finally:
        adapter.close()
    adapter = common.CityLearnV3BackendAdapter(schema_path=str(SCHEMA), scenario='E1', seed=0, episode_time_steps=4,
                                               algorithm='MAAC', live_progress_path=None, trace_record_interval=0)
    try:
        adapter.reset()
        received.clear()
        original = adapter._step
        adapter._step = spy
        adapter.step_discrete([np.zeros(len(adapter.action_names_by_agent[a]), dtype=int) for a in adapter.agents])
        for agent in adapter.agents:
            np.testing.assert_array_equal(adapter._last_sent_actions[agent], received[agent])
    finally:
        adapter.close()


# ---- trace replay of generate_citylearn_v3_building_detail_report (behaviour, audit L-5) --------------------------

class _ReplayAdapter:
    """Records how the report replays a trace; any policy-output step is a failure (D-M3-42)."""
    agents = ['Building_1', 'Building_2']
    action_dims = {'Building_1': 2, 'Building_2': 1}

    def __init__(self, **kwargs):
        self.kwargs, self.stepped, self.resets = kwargs, [], 0

    def reset(self):
        self.resets += 1

    def step_env_units(self, actions):
        self.stepped.append([np.asarray(a, dtype=float).tolist() for a in actions])

    def step_continuous(self, actions):
        raise AssertionError('the replay rescaled the sent actions as a policy output')

    step_discrete = step_continuous


def _trace(path: Path, rows):
    import csv
    fields = ['global_step', 'episode', 'agent', 'action_0', 'action_1']
    with path.open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, '') for k in fields})
    return path


@pytest.fixture(scope='module')
def report():
    import generate_citylearn_v3_building_detail_report as module
    return module


def _replay(report, trace_path, adapter=None):
    adapter = adapter or _ReplayAdapter()
    report._replay_trace(adapter=adapter, trace_path=trace_path, max_steps=None, progress_interval=0,
                         replay_episode=None)
    return adapter


def test_the_trace_replay_steps_the_recorded_actions_in_the_channel_units(report, tmp_path):
    """A [0, 1] channel recorded at 0 (idle socket) or 0.25 is sent as 0 and 0.25, not (x + 1) / 2."""
    trace = _trace(tmp_path/'trace.csv', [
        {'global_step': 0, 'episode': 0, 'agent': 'Building_1', 'action_0': 0.0, 'action_1': -0.25},
        {'global_step': 0, 'episode': 0, 'agent': 'Building_2', 'action_0': 0.25},
        {'global_step': 1, 'episode': 0, 'agent': 'Building_1', 'action_0': 1.0, 'action_1': 0.0},
        {'global_step': 1, 'episode': 0, 'agent': 'Building_2', 'action_0': 0.0},
    ])
    adapter = _replay(report, trace)
    assert adapter.resets == 1
    assert adapter.stepped == [[[0.0, -0.25], [0.25]], [[1.0, 0.0], [0.0]]]


@pytest.mark.parametrize('rows,match', [
    ([{'global_step': 0, 'episode': 0, 'agent': 'Building_1', 'action_0': 0.5},           # action_1 empty
      {'global_step': 0, 'episode': 0, 'agent': 'Building_2', 'action_0': 0.25}], r'Building_1 at global_step 0 has no action_1'),
    ([{'global_step': 0, 'episode': 0, 'agent': 'Building_1', 'action_0': 0.5, 'action_1': 0.0}],
     r'no trace row for Building_2'),
])
def test_a_trace_without_an_action_column_fails_instead_of_sending_zero(report, tmp_path, rows, match):
    with pytest.raises(ValueError, match=match):
        _replay(report, _trace(tmp_path/'trace.csv', rows))


def test_the_report_rebuilds_the_run_on_its_own_schema(report, tmp_path, monkeypatch):
    """L-5: the adapter used to be built without schema_path (the library's default inherited package dataset)."""
    built = []
    monkeypatch.setattr(report, 'CityLearnV3BackendAdapter', lambda **kw: built.append(kw) or _ReplayAdapter(**kw))
    meta = report._metadata({'algorithm': 'matd3', 'scenario': 'E2', 'seed': 7, 'episode_time_steps': 48}, tmp_path)
    report._make_adapter(meta, schema_path=SCHEMA)
    assert built[-1]['schema_path'] == str(SCHEMA) and built[-1]['scenario'] == 'E2'
    assert report._resolve_schema_path({'schema_path': str(SCHEMA)}, None) == SCHEMA
    assert report._resolve_schema_path({'schema_path': 'ignored'}, SCHEMA) == SCHEMA       # explicit wins
    with pytest.raises(ValueError, match='--schema-path'):
        report._resolve_schema_path({}, None)                       # a run without a recorded schema: no default
    with pytest.raises(FileNotFoundError):
        report._resolve_schema_path({'schema_path': str(tmp_path/'absent.json')}, None)
    with pytest.raises(ValueError, match='--schema-path'):       # recorded None: no default schema (D-V6-117)
        report._resolve_schema_path({'schema_path': None}, None)


def test_results_json_records_the_schema_of_the_run(tmp_path):
    """The launchers' results.json names the schema the report must replay on (None only for a run of an older launcher, D-V6-117)."""
    import argparse
    import json
    args = argparse.Namespace(scenario='E1', seed=1, episode_time_steps=4, schema_path=str(SCHEMA))
    common.write_minimal_results_json(output_dir=tmp_path/'run', algorithm='MATD3', backend='off-policy', args=args)
    written = json.loads((tmp_path/'run/results.json').read_text(encoding='utf-8'))
    assert Path(written['schema_path']) == SCHEMA.resolve()
    assert common.results_schema_path(argparse.Namespace(schema_path=None)) is None
    assert common.results_schema_path(argparse.Namespace()) is None
