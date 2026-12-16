"""SPEC-015 D-M3-72: the minor findings M-1 to M-4 of the module 3 review (2026-11-06, e5ae4d4f), fixed.

factura_v30 does not reach any of them (HAPPO with one rollout thread, MAAC in grid mode, SPEC-015 D-M3-31 and
D-M3-9); they are latent defects of other configurations of the same code, fixed after the review of 2026-12-15:

* M-1: the HAPPO probe adapter (more than one rollout thread) is closed after its action map is read, and the CSV
  cache is written atomically, so a cut never leaves a truncated pickle under the final name.
* M-2: the discrete action map of the non-grid modes names the local index MAAC emits next to the table row.
* M-3: a non-grid discrete mode that leaves an agent without a move of its own equipment is refused when the adapter
  is built (shared mode; cartesian mode with an even number of bins has no zero level, so not even the no-op).
* M-4: step_discrete refuses an index outside the agent's valid rows instead of wrapping it with a modulo.
"""
import pickle
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
CAMPAIGN = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
SCHEMA = REPO/CAMPAIGN['dataset_root']/'splits/train_2023/schema.json'
KWARGS = dict(schema_path=str(SCHEMA), scenario='E1', seed=0, episode_time_steps=24, action_bins=3)

pytestmark = pytest.mark.skipif(not SCHEMA.is_file(), reason='the campaign dataset is not built in this checkout')


def _common():
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    import citylearn_v3_training_common as common
    return common


@pytest.fixture(scope='module')
def axis_env():
    return _common().CityLearnMAACVecEnv(algorithm='MAAC', discrete_action_mode='axis', **KWARGS)


# M-1: probe adapter closed, cache written atomically


class _Probe:
    closed = 0

    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.adapter = self

    agents = ('Building_0',)

    def continuous_action_map(self):
        return {'Building_0': [{'index': 0, 'equipment': 'cooling_device', 'inert': False}]}

    def close(self):
        type(self).closed += 1


def test_m1_the_probe_adapter_is_closed_after_reading_its_map():
    common = _common()
    _Probe.closed = 0
    action_map, agents = common.probe_continuous_action_map(object(), {'schema_path': 'x'}, factory=_Probe)
    assert agents == ['Building_0'] and action_map['Building_0'][0]['equipment'] == 'cooling_device'
    assert _Probe.closed == 1


def test_m1_an_in_process_adapter_is_used_and_not_closed():
    common = _common()
    _Probe.closed = 0
    live = _Probe()
    action_map, agents = common.probe_continuous_action_map(live, {}, factory=None)
    assert agents == ['Building_0'] and _Probe.closed == 0


def test_m1_the_csv_cache_is_never_left_truncated_under_its_final_name(tmp_path, monkeypatch):
    common = _common()
    monkeypatch.setattr(common, '_CSV_CACHE_DIR', tmp_path)
    schema = tmp_path/'schema.json'
    schema.write_text('{"buildings": {}}', encoding='utf-8')
    data = tmp_path/'weather.csv'
    data.write_text('a,b\n1,2\n', encoding='utf-8')
    real_dump = pickle.dump

    def cut(obj, handle, *args, **kwargs):
        handle.write(b'\x80\x05trunc')
        raise OSError('session cut while writing the cache')

    import pandas as pd
    monkeypatch.setattr(common.pickle, 'dump', cut)
    with common._csv_read_cache(str(schema)):
        pd.read_csv(data)
    assert list(tmp_path.glob('citylearn_csv_*.pkl')) == []           # nothing truncated under the final name
    assert list(tmp_path.glob('*.tmp*')) == []                       # and no partial file left behind
    monkeypatch.setattr(common.pickle, 'dump', real_dump)
    with common._csv_read_cache(str(schema)):
        pd.read_csv(data)
    (cache,) = tmp_path.glob('citylearn_csv_*.pkl')
    assert str(data) in pickle.loads(cache.read_bytes())
    assert cache.with_suffix('.meta.json').is_file()


# M-2: the map names the local index


def test_m2_the_axis_map_names_the_local_index_maac_emits(axis_env):
    for index, agent in enumerate(axis_env.adapter.agents):
        entries = axis_env.adapter.discrete_action_map()[agent]
        assert [e['local_index'] for e in entries] == list(range(len(entries)))
        for entry in entries:
            one_hot = np.eye(len(entries))[entry['local_index']]
            assert axis_env.global_discrete_index(index, one_hot) == entry['index']


# M-3: modes without a move of the agent's own equipment are refused


@pytest.mark.parametrize('mode, bins', [('shared', 3), ('cartesian', 2)])
def test_m3_a_mode_that_leaves_an_agent_without_its_own_moves_is_refused(mode, bins):
    common = _common()
    kwargs = {**KWARGS, 'action_bins': bins}
    with pytest.raises(ValueError, match='no discrete action that moves only its own equipment'):
        common.CityLearnMAACVecEnv(algorithm='MAAC', discrete_action_mode=mode, **kwargs)


# M-4: step_discrete refuses an index outside the agent's rows


def test_m4_an_index_outside_the_agent_rows_is_refused(axis_env):
    adapter = axis_env.adapter
    small = min(adapter.agents, key=lambda a: len(adapter.discrete_action_rows_by_agent[a]))
    rows = adapter.discrete_action_rows_by_agent[small]
    invalid = next(r for r in range(adapter.n_discrete_actions) if r not in rows)
    for index in (invalid, adapter.n_discrete_actions, adapter.n_discrete_actions + rows[-1], -1):
        with pytest.raises(ValueError, match='not a valid discrete action'):
            adapter.discrete_to_continuous(small, index)
    for row in rows:
        assert adapter.discrete_to_continuous(small, row).shape == (adapter.action_dims[small],)


def test_m1_the_happo_launcher_releases_the_probe_before_training():
    source = (SCRIPTS/'train_citylearn_v3_happo.py').read_text(encoding='utf-8')
    opened = source.index('open_action_map_adapter(report_candidate')
    released = source.index('release_map_adapter()', opened)
    assert 'finally:' in source[opened:released]
    tail = source[source.index('del map_adapter', released):]
    assert 'map_adapter' not in tail.replace('del map_adapter', '', 1)
