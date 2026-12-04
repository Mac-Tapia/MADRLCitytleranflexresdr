"""SPEC-015 D-M3-20: the step trace of an attempt stays on disk, never accumulated in memory.

factura_v18 kept every trace row (one per agent and step, up to 579 columns) in memory for the whole
attempt and a resume reloaded the whole data/trace.csv. On 2026-12-01 the kernel's OOM killer ended
hpo_screen attempts at 23-33 GiB (episodes 5-6 of 7). The adapter now writes each finished episode to the
CSV and drops it; the end-of-run artifacts stream the file and give the same summaries.
"""
import csv
import sys
import types
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SCHEMA = str(REPO/CAMPAIGN['dataset_root']/'splits/train_2023/schema.json')
STEPS = 4


@pytest.fixture(scope='module')
def common():
    sys.path.insert(0, str(REPO/'CityLearn/scripts'))
    import citylearn_v3_training_common as c
    return c


def _env(common, folder, **kwargs):
    # MAAC's grid adapter (SPEC-015 D-M3-26): the trace persistence is the common adapter's, for every backend.
    return common.CityLearnMAACVecEnv(schema_path=SCHEMA, scenario='E1', seed=0, episode_time_steps=STEPS,
                                      discrete_action_mode='grid', algorithm='MAAC',
                                      live_progress_path=str(Path(folder)/'live_progress.json'), **kwargs)


def _lowest_levels(env):
    """One MAAC action per agent: the one-hot of level 0 on every real equipment."""
    from citylearn.v3.action_grid import LEVELS
    return [[np.tile(np.eye(LEVELS)[0], k) for k in env.adapter.action_grid.branches]]


def _step(env, actions):
    _, _, dones, _ = env.step(actions)
    return bool(np.asarray(dones).all())


def _play(env, episodes):
    """Play ``episodes`` episodes; return the most unwritten trace rows held at any step."""
    actions = _lowest_levels(env)
    held = 0
    start = env.adapter.completed_episode_count
    for episode in range(episodes):
        if episode:
            env.reset()
        for _ in range(STEPS + 2):
            terminated = _step(env, actions)
            held = max(held, len(env.adapter.trace_records))
            if terminated or env.adapter.completed_episode_count > start + episode:
                break
    return held


def _file_rows(path):
    with open(path, newline='', encoding='utf-8') as stream:
        return list(csv.DictReader(stream))


def test_trace_memory_is_bounded_by_one_episode_and_the_file_holds_every_row(common, tmp_path):
    env = _env(common, tmp_path)
    try:
        held = _play(env, 3)
        adapter = env.adapter
        trace = tmp_path/'data/trace.csv'
        rows = _file_rows(trace)
        # Memory never holds more than one episode of trace; after each episode it holds nothing.
        assert held <= STEPS*env.n_agents
        assert adapter.trace_records == []
        assert len(rows) == adapter.trace_row_count() == adapter._trace_flushed_count > STEPS*env.n_agents
        assert {int(r['episode']) for r in rows} == {0, 1, 2}
        view = adapter.flushed_trace_rows()
        assert isinstance(view, common.PersistedTraceRows)
        assert len(view) == len(rows)
        decoded = common._decoded_csv_rows(trace)
        assert list(view) == decoded
        assert view[:3] == decoded[:3] and view[-2:] == decoded[-2:] and view[5] == decoded[5]
        # The end-of-run summaries of the streamed trace equal those of the rows held in memory.
        assert common._exploration_rows(view) == common._exploration_rows(decoded)
        assert common._agent_reward_rows(view) == common._agent_reward_rows(decoded)
        assert common._trace_agent_summary_rows(view) == common._trace_agent_summary_rows(decoded)
        # ...and the reductions are the ones numpy gave on the lists of the in-memory rows.
        agent = decoded[0]['agent']
        rewards = [float(r['reward']) for r in decoded if r['agent'] == agent and r['reward'] is not None]
        summary = next(s for s in common._agent_reward_rows(view) if s['agent'] == agent)
        assert summary['reward_mean'] == float(np.mean(rewards))
        assert summary['reward_total'] == float(np.sum(rewards))
        assert summary['agent_steps'] == sum(1 for r in decoded if r['agent'] == agent)
    finally:
        env.close()


def test_a_resume_keeps_the_trace_on_disk_and_continues_the_same_file(common, tmp_path):
    env = _env(common, tmp_path)
    try:
        _play(env, 3)
        per_episode = STEPS*env.n_agents
    finally:
        env.close()
    trace = tmp_path/'data/trace.csv'
    assert len(_file_rows(trace)) >= 3*per_episode - env.n_agents
    resumed = _env(common, tmp_path, resume_completed_episodes=2)
    try:
        adapter = resumed.adapter
        kept = len(_file_rows(trace))
        # The rows of the two completed episodes stay in the file (the third is cut); none comes back to memory.
        assert {int(r['episode']) for r in _file_rows(trace)} == {0, 1}
        assert adapter.trace_records == [] and adapter._trace_flushed_count == kept
        _play(resumed, 1)
        rows = _file_rows(trace)
        assert adapter.trace_records == []
        assert {int(r['episode']) for r in rows} == {0, 1, 2}
        assert len(rows) == adapter.trace_row_count()
    finally:
        resumed.close()


def test_trace_rows_are_written_in_blocks_inside_an_episode_and_a_resume_drops_the_unfinished_one(
        common, tmp_path, monkeypatch):
    monkeypatch.setattr(common, 'TRACE_FLUSH_ROWS', 20)
    env = _env(common, tmp_path)
    try:
        held = _play(env, 2)
        n_agents = env.n_agents
        assert held < 20 + n_agents
        env.reset()
        _step(env, _lowest_levels(env))
        _step(env, _lowest_levels(env))
        # Two steps of the third episode: 2 x n_agents >= 20 rows reached the file before the episode ended.
        rows = _file_rows(tmp_path/'data/trace.csv')
        assert any(int(r['episode']) == 2 for r in rows)
        assert len(rows) + len(env.adapter.trace_records) == env.adapter.trace_row_count()
    finally:
        env.close()
    resumed = _env(common, tmp_path, resume_completed_episodes=2)
    try:
        rows = _file_rows(tmp_path/'data/trace.csv')
        assert {int(r['episode']) for r in rows} == {0, 1}
        assert resumed.adapter._trace_flushed_count == len(rows) and resumed.adapter.trace_records == []
    finally:
        resumed.close()


def _fake_adapter(common, path):
    fake = types.SimpleNamespace(_incremental_trace_path=path, _incremental_enabled=True, trace_records=[],
                                 _trace_flushed_count=0, _trace_fieldnames=None)
    for name in ('_flush_trace_records', 'trace_row_count', 'flushed_trace_rows'):
        setattr(fake, name, types.MethodType(getattr(common.CityLearnV3BackendAdapter, name), fake))
    return fake


def test_a_widened_schema_rewrites_the_file_streaming_and_keeps_every_row(common, tmp_path):
    path = tmp_path/'trace.csv'
    fake = _fake_adapter(common, path)
    fake.trace_records = [{'episode': 0, 'agent': 'a', 'reward': 1.5}, {'episode': 0, 'agent': 'b', 'reward': -2}]
    fake._flush_trace_records()
    assert fake.trace_records == [] and fake._trace_flushed_count == 2
    fake.trace_records = [{'episode': 1, 'agent': 'a', 'reward': 0.25, 'action_0': 3.0}]
    fake._flush_trace_records()
    rows = common._decoded_csv_rows(path)
    assert fake._trace_flushed_count == 3 and fake.trace_row_count() == 3
    assert rows == [{'action_0': None, 'agent': 'a', 'episode': 0, 'reward': 1.5},
                    {'action_0': None, 'agent': 'b', 'episode': 0, 'reward': -2},
                    {'action_0': 3.0, 'agent': 'a', 'episode': 1, 'reward': 0.25}]
    assert not list(tmp_path.glob('*.tmp'))


def test_warm_up_rows_before_clear_records_are_left_out_as_the_in_memory_list_left_them(common, tmp_path):
    path = tmp_path/'data/trace.csv'
    fake = _fake_adapter(common, path)
    fake.trace_records = [{'episode': 0, 'agent': 'warm', 'reward': 9.0}]
    fake._flush_trace_records()
    fake._trace_flushed_count = 0                       # clear_records after the warm-up
    fake.trace_records = [{'episode': 0, 'agent': 'a', 'reward': 1.0}, {'episode': 0, 'agent': 'b', 'reward': 2.0}]
    view = fake.flushed_trace_rows()
    assert view.skip == 1 and len(view) == 2
    assert [r['agent'] for r in view] == ['a', 'b']
    mirror = tmp_path/'trace.csv'
    common._write_trace_outputs([path, mirror], view)
    assert [r['agent'] for r in common._decoded_csv_rows(path)] == ['a', 'b']
    assert mirror.read_bytes() == path.read_bytes()
    assert [r['agent'] for r in view] == ['a', 'b'] and len(view) == 2


def test_the_artifact_writer_never_rebuilds_the_trace_through_memory(common, tmp_path):
    path = tmp_path/'trace.csv'
    fake = _fake_adapter(common, path)
    fake.trace_records = [{'episode': 0, 'agent': 'a', 'reward': 1.0}]
    fake._flush_trace_records()
    before = path.read_bytes()
    view = common._adapter_trace_rows(fake)
    common._write_trace_outputs([path], view)
    assert path.read_bytes() == before
    assert common._adapter_trace_row_count(fake) == 1
    # An adapter without incremental persistence keeps its rows in memory, as before.
    fake._incremental_enabled = False
    fake.trace_records = [{'episode': 0, 'agent': 'z', 'reward': 0.0}]
    assert common._adapter_trace_rows(fake) == [{'episode': 0, 'agent': 'z', 'reward': 0.0}]
