"""Per-step trace of the frozen evaluation (owner decision 2026-12-04, D-18.6 of SPEC-018, provisional).

Real short episodes (48 steps of train_2023 of the configured campaign dataset, scenario E1, seeds 901 and 902) run
the CityLearn RBC as the evaluated controller, the RBC baseline and the no-control reference through evaluate_frozen.
Nothing is trained. Only the stages of evaluation.step_trace_stages keep the trace (default confirm and
sensitivity): the same evaluation as a 'confirm' attempt writes it, as an 'hpo' attempt writes none, and both
write the same kpi_report.json byte for byte.

The adapter interface of WP-ALG (CityLearnV3BackendAdapter.step_env_units and _last_sent_actions, SPEC-015
D-M3-42) is in the CityLearn working tree (CityLearn/scripts/citylearn_v3_training_common.py, not yet committed
in the fork). These tests use the real one: ``wp_alg_interface`` installs no stand-in, it fails when the interface
is missing. test_step_trace_rbc_units.py checks the reference units on it without any substitute.
"""
import hashlib
import inspect
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
CAMPAIGN = REPO/CONFIG['dataset_root']
SCENARIO_CATALOG = REPO/CONFIG['scenario_catalog']
SPLIT = 'train_2023'
STEPS = 48
SEED, SECOND_SEED = 901, 902
CANDIDATES = ('rbc_control', 'rbc', 'no_storage_reference')
TRACED_STAGE, UNTRACED_STAGE = 'confirm', 'hpo'
_CACHE = {}


def _adapter_class():
    from uc3m.adapters.citylearn.policy_inference import _common
    return _common().CityLearnV3BackendAdapter


def require_wp_alg_interface():
    """The WP-ALG adapter interface the recorder reads (audit M4): no stand-in, a missing one is an error."""
    adapter = _adapter_class()
    missing = [name for name in ('step_env_units', '_remember_sent_actions')
               if not callable(getattr(adapter, name, None))]
    if '_last_sent_actions' not in inspect.getsource(adapter._remember_sent_actions if not missing else adapter):
        missing.append('_last_sent_actions')
    if missing:
        pytest.fail(f'CityLearnV3BackendAdapter lacks the WP-ALG interface {missing} (SPEC-015 D-M3-42)')


@pytest.fixture(scope='module', autouse=True)
def wp_alg_interface():
    require_wp_alg_interface()
    yield


def _control_policy():
    from uc3m.adapters.citylearn.policy_inference import RbcPolicy

    class RbcAsControl(RbcPolicy):
        """The CityLearn RBC under another name: an evaluated controller that needs no training."""
        name = 'rbc_control'

    policy = RbcAsControl()
    policy.scenario_catalog_path = SCENARIO_CATALOG   # evaluate_frozen passes it to the three runs
    return policy


def _evaluate(root: Path, stage: str, seed: int = SEED):
    """evaluate_frozen of a real 48-step episode of an attempt of ``stage``.

    Returns (diagnostics folder, the three runs, their policies, CityLearn's EV metrics of each run per building).
    """
    from citylearn.internal.kpi import CityLearnKPIService
    from uc3m.adapters.citylearn import policy_inference as pi
    from uc3m.adapters.citylearn.frozen_adapters import citylearn_frozen_adapters
    from uc3m.application.evaluation import frozen_evaluation
    attempt = root/f'{stage}_{seed}'
    attempt.mkdir(parents=True)
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    trusted = SimpleNamespace(manifest={}, resolved={'algorithm': 'rbc_control', 'scenario': 'E1', 'stage': stage},
                              record={'seed': seed, 'treatment_id': f'step_trace_test_{seed}'},
                              evidence={'campaign_id': CONFIG['campaign_id']})
    runs, policies, ev_metrics = [], [], []
    original_physical = pi._physical_trace

    def physical(core, *args, **kwargs):     # the KPI's own departures, read from the same simulated core
        service = CityLearnKPIService(core)
        ev_metrics.append({b.name: service._compute_ev_metrics(b) for b in core.buildings})
        return original_physical(core, *args, **kwargs)

    def run_episode(split_dir, policy, *args, **kwargs):
        run = pi.run_frozen_episode(split_dir, policy, *args, **kwargs)  # evaluate_frozen decides record_step_trace
        runs.append(run)
        policies.append(policy)
        return run
    adapters = SimpleNamespace(**vars(citylearn_frozen_adapters()))
    adapters.load_native_policy = lambda *_: _control_policy()
    adapters.run_frozen_episode = run_episode
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(frozen_evaluation, 'read_trusted_attempt', lambda _: trusted)
        patch.setattr(pi, '_physical_trace', physical)
        result = frozen_evaluation.evaluate_frozen(attempt, SPLIT, CAMPAIGN, steps=STEPS, adapters=adapters,
                                                   step_trace_stages=('confirm', 'sensitivity'))
    return SimpleNamespace(folder=Path(result['folder']), runs=runs, policies=policies, ev=ev_metrics)


def real_evaluation(root: Path):
    """Seed 901 as a traced and as an untraced stage, and seed 902 traced, once per session (9 real episodes of
    48 steps); shared with test_step_trace_figures."""
    if 'traced' not in _CACHE:
        _CACHE['traced'] = _evaluate(root, TRACED_STAGE)
        _CACHE['untraced'] = _evaluate(root, UNTRACED_STAGE)
        _CACHE['second_seed'] = _evaluate(root, TRACED_STAGE, SECOND_SEED)
    return _CACHE['traced'], _CACHE['untraced'], _CACHE['second_seed']


@pytest.fixture(scope='module')
def evaluations(tmp_path_factory):
    return real_evaluation(tmp_path_factory.mktemp('step_trace'))


def _schema():
    return json.loads((CAMPAIGN/'splits'/SPLIT/'schema.json').read_text(encoding='utf-8'))


def test_the_trace_never_changes_a_kpi_and_only_listed_stages_keep_it(evaluations):
    from uc3m.application.evaluation.step_trace import NOT_RECORDED
    traced, untraced, _ = evaluations
    assert (traced.folder/'kpi_report.json').read_bytes() == (untraced.folder/'kpi_report.json').read_bytes()
    assert (traced.folder/'frozen_runs.json').read_bytes() == (untraced.folder/'frozen_runs.json').read_bytes()
    assert all(run.step_trace is not None for run in traced.runs)            # confirm: recorded
    assert all(run.step_trace is None for run in untraced.runs)              # hpo: not even recorded
    assert len(list(traced.folder.glob('step_trace_*'))) == 6 and not list(untraced.folder.glob('step_trace_*'))
    manifest = json.loads((untraced.folder/'evaluation_manifest.json').read_text(encoding='utf-8'))
    assert manifest['step_traces'] == NOT_RECORDED == 'not_recorded_for_stage'
    assert set(manifest['files']) == {'kpi_report.json', 'frozen_runs.json'}


def test_a_misspelt_or_empty_stage_list_is_an_error_and_unknown_stages_keep_the_trace():
    from uc3m.application.evaluation.step_trace import stage_keeps_trace, validate_trace_stages
    from uc3m.domain.campaigns import STAGES
    assert validate_trace_stages(['confirm', 'sensitivity']) == ('confirm', 'sensitivity')
    for bad, message in (([], 'empty'), (['confim'], 'unknown stages'), (['confirm', 'confirm'], 'repeats'),
                         ('confirm', 'list of stage names'), ([None], 'unknown stages')):
        with pytest.raises(ValueError, match=message):
            validate_trace_stages(bad)
    stages = ('confirm', 'sensitivity')
    assert [stage_keeps_trace(s, stages) for s in STAGES] == [s in stages for s in STAGES]
    assert stage_keeps_trace(None, stages) and stage_keeps_trace('custom_stage', stages)


def test_evaluate_frozen_refuses_a_misspelt_list_before_running(tmp_path, monkeypatch):
    from uc3m.application.evaluation.frozen_evaluation import evaluate_frozen
    attempt, root, adapters = _synthetic_full_split(tmp_path, monkeypatch, stage='confirm')
    adapters.run_frozen_episode = lambda *a, **k: pytest.fail('ran an episode with a misspelt stage list')
    with pytest.raises(ValueError, match='unknown stages'):
        evaluate_frozen(attempt, 'validation_2024', root, adapters=adapters, step_trace_stages=('confirm', 'sensitivty'))
    with pytest.raises(ValueError, match='empty'):
        evaluate_frozen(attempt, 'validation_2024', root, adapters=adapters, step_trace_stages=())
    assert not (attempt/'evaluation').exists()


@pytest.mark.parametrize('stage', [None, 'custom_stage', 'sensitivity'])
def test_unknown_and_listed_stages_require_the_trace(tmp_path, monkeypatch, stage):
    """An attempt of no known stage (or without one) keeps the trace like a listed stage: a full-split run
    without it is refused before any KPI or file."""
    from uc3m.application.evaluation.frozen_evaluation import evaluate_frozen
    attempt, root, adapters = _synthetic_full_split(tmp_path, monkeypatch, stage=stage)
    seen = []
    run = adapters.run_frozen_episode
    adapters.run_frozen_episode = lambda *a, **k: seen.append(k['record_step_trace']) or run(*a, **k)
    with pytest.raises(RuntimeError, match='no step trace'):
        evaluate_frozen(attempt, 'validation_2024', root, adapters=adapters)
    assert seen == [True, True, True] and not (attempt/'evaluation').exists()


def test_step_trace_stages_come_from_the_configuration(tmp_path):
    from uc3m.application.evaluation.step_trace import step_trace_stages
    # The coordinator's rule: confirm and sensitivity (the key may still be absent: then the same default).
    assert step_trace_stages() == ('confirm', 'sensitivity')
    path = tmp_path/'experiment.yaml'
    path.write_text('campaign_id: x\n', encoding='utf-8')
    assert step_trace_stages(path) == ('confirm', 'sensitivity')
    path.write_text('evaluation: {step_trace_stages: [sensitivity]}\n', encoding='utf-8')
    assert step_trace_stages(path) == ('sensitivity',)
    for text, message in (('evaluation: {step_trace_stages: confirm}\n', 'list of stage names'),
                          ('evaluation: {step_trace_stages: []}\n', 'empty'),
                          ('evaluation: {step_trace_stages: [confirm, sensitivty]}\n', 'unknown stages')):
        path.write_text(text, encoding='utf-8')
        with pytest.raises(ValueError, match=message):
            step_trace_stages(path)


def test_every_candidate_trace_is_written_with_its_schema_and_sha256(evaluations):
    from uc3m.application.evaluation.step_trace import read_step_trace
    folder = evaluations[0].folder
    manifest = json.loads((folder/'evaluation_manifest.json').read_text(encoding='utf-8'))
    entries = manifest['step_traces']
    assert {role: entry['candidate'] for role, entry in entries.items()} == dict(zip(
        ('control', 'baseline', 'no_control'), CANDIDATES))
    for entry in entries.values():
        data, schema = folder/entry['file'], folder/entry['schema_file']
        assert entry['file'] == f"step_trace_{entry['candidate']}.npz"
        assert hashlib.sha256(data.read_bytes()).hexdigest() == entry['sha256']
        assert hashlib.sha256(schema.read_bytes()).hexdigest() == entry['schema_sha256']
        columns = json.loads(schema.read_text(encoding='utf-8'))['columns']
        assert all(column['unit'] and column['quantity'] for column in columns)
        with np.load(data, allow_pickle=False) as arrays:
            assert {arrays[c['key']].dtype for c in columns} == {np.dtype('float32')}
            assert {arrays[c['key']].shape for c in columns} == {(STEPS,)}
    trace = read_step_trace(folder, 'no_storage_reference')
    assert trace.steps == STEPS and trace.split == SPLIT and trace.candidate == 'no_storage_reference'
    assert trace.seconds_per_step == 3600
    assert list(trace.buildings) == [n for n, b in _schema()['buildings'].items() if b.get('include', True)]


def test_the_trace_holds_every_requested_quantity_per_building(evaluations):
    from uc3m.application.evaluation.step_trace import EV_CLASS_LABELS, read_step_trace
    traced = evaluations[0]
    schema = _schema()
    by_name = {run.policy: run for run in traced.runs}
    for candidate in CANDIDATES:
        trace = read_step_trace(traced.folder, candidate)
        run = by_name[candidate]
        for building in trace.buildings:
            for quantity in ('net_power', 'bess_soc', 'non_shiftable_load', 'pv_generation', 'cooling_electricity',
                             'indoor_temperature', 'cooling_set_point', 'occupant_count', 'peak_block'):
                assert trace.series(building, quantity).shape == (STEPS,), (candidate, building, quantity)
            assert set(np.unique(trace.series(building, 'peak_block'))) <= {0.0, 1.0}   # never NaN
            # The trace repeats the KPI trace exactly (float32) and never invents a series.
            np.testing.assert_allclose(trace.series(building, 'net_power'),
                                       np.asarray(run.trace.series_by_building[building]['net_power'], np.float32))
            assert np.all(trace.series(building, 'pv_generation') >= 0)
            soc = trace.series(building, 'bess_soc')
            assert np.all((soc >= 0) & (soc <= 1))
            chargers = trace.static['chargers'][building]
            declared = schema['buildings'][building].get('chargers') or {}
            assert set(chargers) == set(declared)
            for charger, info in chargers.items():
                assert info['vehicle_class'] == declared[charger]['hardware']['vehicle_class']
                assert info['label'] == EV_CLASS_LABELS[info['vehicle_class']]
                power = trace.series(building, 'ev_power', charger)
                ev_soc = trace.series(building, 'ev_soc', charger)
                connected = np.isfinite(ev_soc)
                assert np.all(power[~connected] == 0)
                assert np.all((ev_soc[connected] >= 0) & (ev_soc[connected] <= 1))
                if declared[charger]['attributes'].get('max_discharging_power', 0) <= 0:
                    assert np.all(power >= 0), (building, charger)       # motos and mototaxis: G2V only
                assert set(np.unique(trace.series(building, 'ev_departure', charger))) <= {0.0, 1.0}
                assert np.all(np.isfinite(trace.series(building, 'ev_charger_state', charger)))
            names = trace.static['action_names'][building]
            assert names[:2] == ['electrical_storage', 'cooling_device']
            for name in names:
                for kind in ('action_requested', 'action_sent', 'action_applied'):
                    assert trace.series(building, kind, name).shape == (STEPS,)
        if candidate == 'no_storage_reference':   # the battery is never dispatched
            for building in trace.buildings:
                assert np.all(trace.series(building, 'action_requested', 'electrical_storage') == 0)
                assert np.all(trace.series(building, 'action_applied', 'electrical_storage') == 0)
                # Undispatched, the SOC moves only by the datasheet standby loss from its initial value (SPEC-016
                # D-V6-138: it starts at the floor 1 - DoD, so the loss is visible; at SOC 0 it was a constant 0).
                attributes = schema['buildings'][building]['electrical_storage']['attributes']
                expected = attributes['initial_soc']*(1.0 - attributes['loss_coefficient'])**np.arange(1, STEPS + 1)
                np.testing.assert_allclose(trace.series(building, 'bess_soc'), expected, rtol=1e-5, atol=1e-7)
        # The per-step reward terms add up to the evaluated episode totals (FR-002.5 ledger).
        for term, total in run.reward_terms['totals'].items():
            summed = sum(float(np.sum(trace.series(b, 'reward_term', term), dtype=np.float64))
                         for b in trace.buildings)
            assert summed == pytest.approx(total, rel=1e-4, abs=1e-3), (candidate, term)
        assert trace.district('carbon_intensity').shape == (STEPS,)
        assert trace.district('outdoor_temperature').shape == (STEPS,)


def test_reference_actions_are_recorded_as_the_rbc_asked_and_sent_unscaled(evaluations):
    """Audit C1: action_requested of a reference is the RBC's own action; action_sent is the action the adapter
    handed to CityLearnDecPOMDPEnv.step (_last_sent_actions), the same action within the channel bounds."""
    from uc3m.application.evaluation.step_trace import read_step_trace
    traced = evaluations[0]
    for policy in traced.policies:
        trace = read_step_trace(traced.folder, policy.name)
        assert len(policy.history) == STEPS
        adapter = policy.adapter
        for index, agent in enumerate(adapter.agents):
            building = trace.buildings[index]
            space = adapter._act_spaces[agent]
            low, high = np.asarray(space.low, np.float64).reshape(-1), np.asarray(space.high, np.float64).reshape(-1)
            asked = np.asarray([step['actions'][index] for step in policy.history], dtype=np.float64)
            for k, name in enumerate(trace.static['action_names'][building]):
                np.testing.assert_allclose(trace.series(building, 'action_requested', name), asked[:, k].astype(
                    np.float32), err_msg=f'{policy.name} {building} {name}')
                np.testing.assert_allclose(trace.series(building, 'action_sent', name),
                                           np.clip(asked[:, k], low[k], high[k]).astype(np.float32), atol=1e-6,
                                           err_msg=f'{policy.name} {building} {name}')
        last = {agent: np.asarray(value, np.float32) for agent, value in adapter._last_sent_actions.items()}
        for index, agent in enumerate(adapter.agents):
            building = trace.buildings[index]
            sent = [trace.series(building, 'action_sent', n)[-1] for n in trace.static['action_names'][building]]
            np.testing.assert_array_equal(np.asarray(sent, np.float32), last[agent])


def test_departures_of_the_trace_are_those_of_the_kpi(evaluations):
    """Audit M2: the ev_departure flags count exactly the departures of ev_departure_success_rate."""
    from citylearn.internal.kpi import CityLearnKPIService
    from uc3m.application.evaluation.step_trace import departures, read_step_trace
    total = 0
    for evaluation in (evaluations[0], evaluations[2]):
        for run, kpi in zip(evaluation.runs, evaluation.ev):
            trace = read_step_trace(evaluation.folder, run.policy)
            for building in trace.buildings:
                found = met = 0
                for charger in trace.static['chargers'][building]:
                    soc, required = departures(trace, building, charger)
                    found += soc.size
                    # SPEC-016 D-V6-126: a departure is met within the KPI's own tolerance
                    met += int(np.sum(np.maximum(required - soc, 0.0) <= CityLearnKPIService.EV_DEPARTURE_MET_TOLERANCE))
                assert found == kpi[building]['departures_total'], (run.policy, building)
                assert met == kpi[building]['departures_met'], (run.policy, building)
                total += found
    assert total > 0      # the 48 real steps hold departures: the comparison is not vacuous


class _Vehicle:
    def __init__(self, soc):
        self.battery = SimpleNamespace(soc=list(soc))


def _charger(states, required, connected, power=None):
    return SimpleNamespace(
        electricity_consumption=list(power or [1.0]*len(states)),
        charger_simulation=SimpleNamespace(electric_vehicle_charger_state=list(states),
                                           electric_vehicle_required_soc_departure=list(required)),
        past_connected_evs=list(connected))


def _kpi_departures(charger, t_final):
    from citylearn.internal.kpi import CityLearnKPIService
    building = SimpleNamespace(time_step=t_final, electric_vehicle_chargers=[charger])
    metrics = CityLearnKPIService(SimpleNamespace())._compute_ev_metrics(building)
    return metrics['departures_total'], metrics['departures_met']


@pytest.mark.parametrize('case', ['back_to_back', 'back_to_back_no_gap', 'truncated_open', 'truncated_closed',
                                  'percent_target'])
def test_the_departure_rule_matches_the_kpi(case):
    """Audit M2 on CityLearnKPIService itself: back-to-back connections, a truncated episode with a connection
    still open (no departure) or closing at its last step, and a target given in percent."""
    from uc3m.adapters.citylearn.policy_inference import _charger_series
    first, second = _Vehicle([0.5, 0.6, 0.7, 0.8, 0.9, 0.9, 0.9, 0.9]), _Vehicle([0.2, 0.3, 0.4, 0.5, 0.6, 0.6, 0.6, 0.6])
    if case == 'back_to_back':      # the first EV leaves at 2 and the second arrives at 3 (state 0 in between)
        charger = _charger([1, 1, 1, 0, 1, 1, 0, 0], [0.7]*3 + [-1] + [0.5]*2 + [-1, -1],
                           [first, first, first, None, second, second, None, None])
        taken, t_final, expected = 8, 7, [2, 5]
    elif case == 'back_to_back_no_gap':  # the second EV takes the socket the next hour: the state never leaves 1,
        # so, like the KPI, only the last departure counts (the old connected-mask rule agreed by chance here)
        charger = _charger([1, 1, 1, 1, 1, 0, 0, 0], [0.7]*5 + [-1]*3, [first, first, second, second, second,
                                                                        None, None, None])
        taken, t_final, expected = 8, 7, [4]
    elif case == 'truncated_open':  # the episode stops at 4 while the EV stays connected: no departure
        charger = _charger([1, 1, 1, 1, 1, 1, 0, 0], [0.8]*6 + [-1, -1], [first]*6 + [None, None])
        taken, t_final, expected = 5, 4, []
    elif case == 'truncated_closed':  # the EV leaves right after the last step of the episode: one departure
        charger = _charger([1, 1, 1, 1, 1, 0, 0, 0], [0.8]*5 + [-1]*3, [first]*5 + [None]*3)
        taken, t_final, expected = 5, 4, [4]
    else:                             # 90 (percent) is the target 0.9, as _normalize_soc_target reads it
        charger = _charger([1, 1, 1, 0, 0, 0, 0, 0], [90]*3 + [-1]*5, [first]*3 + [None]*5)
        taken, t_final, expected = 8, 7, [2]
    _, state, soc, required, departure = _charger_series(charger, taken, t_final)
    assert list(np.flatnonzero(departure)) == expected
    np.testing.assert_array_equal(state, np.asarray(charger.charger_simulation.electric_vehicle_charger_state[:taken],
                                                    dtype=np.float64))
    flag = departure == 1
    met = int(np.sum(np.maximum(required[flag] - soc[flag], 0.0) <= 1e-6))
    assert (len(expected), met) == _kpi_departures(charger, t_final)
    if case == 'percent_target':
        assert required[2] == pytest.approx(0.9)


def test_size_is_recorded_and_documented_the_same_way(evaluations):
    """Audit M3: the manifest records the real bytes and columns; the estimate is written once, the same way,
    in the module, the tutorial and the draft (no superseded 1.5 GB figure)."""
    from uc3m.application.evaluation import step_trace
    folder = evaluations[0].folder
    manifest = json.loads((folder/'evaluation_manifest.json').read_text(encoding='utf-8'))
    for entry in manifest['step_traces'].values():
        stored = (folder/entry['file']).stat().st_size
        columns = json.loads((folder/entry['schema_file']).read_text(encoding='utf-8'))['columns']
        assert entry['bytes'] == stored and entry['columns'] == len(columns) and entry['steps'] == STEPS
    notebook = json.loads((REPO/'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb').read_text(encoding='utf-8'))
    markdown = next(''.join(c['source']) for c in notebook['cells'] if c.get('id') == 'trace_figures_86_md')
    draft = (REPO/'specs/015-modulo3-algoritmos/D-M3-46-traza-por-paso.md').read_text(encoding='utf-8')
    for text, separator in ((step_trace.__doc__, '.'), (markdown, ','), (draft, ',')):
        assert f'5{separator}4 GB' in text and '7-9 GB' in text and '720 B' in text
        assert f'1{separator}5 GB' not in text
    assert 'por medir' in markdown and 'por medir' in draft and 'to be measured' in step_trace.__doc__


def test_a_missing_or_corrupt_trace_is_a_clear_error(evaluations, tmp_path):
    from uc3m.application.evaluation.step_trace import StepTraceCorrupt, StepTraceMissing, read_step_trace
    folder, untraced = evaluations[0].folder, evaluations[1].folder
    with pytest.raises(StepTraceMissing, match='its stage does not keep the step trace'):
        read_step_trace(untraced, 'rbc')
    with pytest.raises(StepTraceMissing, match='no step trace'):
        read_step_trace(folder, 'HAPPO')
    copy = tmp_path/'copy'
    shutil.copytree(folder, copy)
    (copy/'step_trace_rbc.npz').unlink()
    with pytest.raises(StepTraceMissing, match='step_trace_rbc.npz'):
        read_step_trace(copy, 'rbc')
    data = bytearray((copy/'step_trace_no_storage_reference.npz').read_bytes())
    data[len(data)//2] ^= 0xFF
    (copy/'step_trace_no_storage_reference.npz').write_bytes(bytes(data))
    with pytest.raises(StepTraceCorrupt, match='sha256'):
        read_step_trace(copy, 'no_storage_reference')
    schema = copy/'step_trace_rbc_control.schema.json'
    schema.write_text(schema.read_text(encoding='utf-8').replace('"kW"', '"MW"', 1), encoding='utf-8')
    with pytest.raises(StepTraceCorrupt, match='sha256'):
        read_step_trace(copy, 'rbc_control')
    with pytest.raises(FileNotFoundError):
        read_step_trace(tmp_path/'nothing', 'rbc')
    # Audit finding 11: an unreadable manifest or a step_traces of another type is a StepTraceCorrupt, not a raw error.
    manifest = copy/'evaluation_manifest.json'
    manifest.write_text('{"step_traces": [1, 2]}', encoding='utf-8')
    with pytest.raises(StepTraceCorrupt, match='neither'):
        read_step_trace(copy, 'rbc')
    manifest.write_text('{not json', encoding='utf-8')
    with pytest.raises(StepTraceCorrupt, match='cannot be read'):
        read_step_trace(copy, 'rbc')


def _synthetic_full_split(tmp_path, monkeypatch, stage='confirm'):
    """Only to check that a full-split evaluation refuses a run without trace before any KPI or file."""
    from dataclasses import replace
    from uc3m.adapters.citylearn.frozen_adapters import citylearn_frozen_adapters
    from uc3m.adapters.citylearn.policy_inference import FrozenRun
    from uc3m.application.evaluation import frozen_evaluation
    from uc3m.application.evaluation.kpi_contract import PhysicalTrace
    hours = 8784
    root = tmp_path/'dataset'
    (root/'splits/validation_2024').mkdir(parents=True)
    (root/'splits/validation_2024/schema.json').write_text(
        json.dumps({'buildings': {'Building_1': {'include': True}}}), encoding='utf-8')
    attempt = tmp_path/'attempt'
    attempt.mkdir()
    (attempt/'attempt.json').write_text('{}', encoding='utf-8')
    stamps = tuple((datetime(2024, 1, 1) + timedelta(hours=h)).isoformat() for h in range(hours))
    trace = PhysicalTrace(stamps, 3600, ('Building_1',), {'Building_1': {'net_power': (1.0,)*hours}},
                          {'carbon_intensity': (0.5,)*hours}, {'net_power': 'kW', 'carbon_intensity': 'kgCO2/kWh'},
                          'USD', 'refusal check', 'a'*64)
    run = FrozenRun('control', 'validation_2024', trace, hours, 0, 'b'*64, 0, 0, 0)
    resolved = {'algorithm': 'HAPPO', 'scenario': 'E1', **({} if stage is None else {'stage': stage})}
    trusted = SimpleNamespace(manifest={}, resolved=resolved,
                              record={'seed': 901, 'treatment_id': 'treatment'}, evidence={'campaign_id': 'fixture'})
    monkeypatch.setattr(frozen_evaluation, 'read_trusted_attempt', lambda _: trusted)
    adapters = SimpleNamespace(**vars(citylearn_frozen_adapters()))
    adapters.load_native_policy = lambda *_: 'control'
    adapters.rbc_policy = lambda: 'rbc'
    adapters.no_control_policy = lambda: 'no_storage_reference'
    adapters.run_frozen_episode = lambda _split, policy, *_a, **_k: replace(run, policy=policy)
    return attempt, root, adapters


def test_a_full_split_evaluation_without_trace_is_refused(tmp_path, monkeypatch):
    from uc3m.application.evaluation.frozen_evaluation import evaluate_frozen
    attempt, root, adapters = _synthetic_full_split(tmp_path, monkeypatch)
    with pytest.raises(RuntimeError, match='no step trace'):
        evaluate_frozen(attempt, 'validation_2024', root, adapters=adapters)
    assert not (attempt/'evaluation').exists()


def test_candidate_names_are_safe_file_names():
    from uc3m.application.evaluation.step_trace import trace_file_name
    assert trace_file_name('HAPPO') == 'step_trace_HAPPO.npz'
    for bad in ('../x', 'a/b', '', 'a b'):
        with pytest.raises(ValueError):
            trace_file_name(bad)


def test_run_frozen_episode_records_the_trace_by_default():
    from uc3m.adapters.citylearn.policy_inference import run_frozen_episode
    assert inspect.signature(run_frozen_episode).parameters['record_step_trace'].default is True


def test_the_recorder_reads_the_sent_action_from_the_adapter():
    """Audit M4: action_sent is the adapter's _last_sent_actions; the recorder never recomputes the grid."""
    from uc3m.adapters.citylearn.policy_inference import _StepTraceRecorder
    recorder = object.__new__(_StepTraceRecorder)
    recorder.agents, recorder.names, recorder.horizon, recorder.policy = ['a'], {'a': ['x', 'y']}, 2, None
    recorder.requested, recorder.sent, recorder.applied = ({'a': np.full((2, 2), np.nan)} for _ in range(3))
    recorder.terms = {'a': {}}
    recorder.dec = SimpleNamespace(applied_actions=lambda agent: [0.1, 0.2])
    row = SimpleNamespace(axis_contributions={'flex': -1.0}, service_terms={})
    recorder.adapter = SimpleNamespace(_last_requested_actions={'a': [0.3, 0.7]},
                                       action_grid=SimpleNamespace(round=lambda *a: pytest.fail('grid recomputed')))
    with pytest.raises(RuntimeError, match='_last_sent_actions'):
        recorder.record(0, [row])
    recorder.adapter._last_sent_actions = {'a': np.array([0.25, 1.0])}
    recorder.record(0, [row])
    np.testing.assert_array_equal(recorder.requested['a'][0], [0.3, 0.7])
    np.testing.assert_array_equal(recorder.sent['a'][0], [0.25, 1.0])
    recorder.policy = SimpleNamespace(last_requested_actions={'a': np.array([0.0, 0.5])})   # a reference
    recorder.record(1, [row])
    np.testing.assert_array_equal(recorder.requested['a'][1], [0.0, 0.5])


def test_peak_block_reads_the_episode_rows_and_requires_the_bill_tariff(tmp_path):
    """Audit B1: the rows of the episode, from its first one; no bill tariff is an error, never NaN."""
    from uc3m.adapters.citylearn.policy_inference import _bill_peak_block
    (tmp_path/'bill.csv').write_text('peak_block,x\n' + ''.join(f'{h % 3 == 0:d},0\n' for h in range(10)),
                                     encoding='utf-8')
    declared = {'bill_tariff': 'bill.csv'}
    np.testing.assert_array_equal(_bill_peak_block(tmp_path, 'Building_0', declared, 0, 4), [1, 0, 0, 1])
    np.testing.assert_array_equal(_bill_peak_block(tmp_path, 'Building_0', declared, 2, 4), [0, 1, 0, 0])
    with pytest.raises(ValueError, match='bill tariff rows'):
        _bill_peak_block(tmp_path, 'Building_0', declared, 8, 4)
    with pytest.raises(ValueError, match='declares no bill_tariff'):
        _bill_peak_block(tmp_path, 'Building_0', {}, 0, 4)


def test_the_trace_refuses_steps_that_are_not_hourly():
    """Audit B2: kWh per step = mean kW only holds for one-hour steps."""
    from uc3m.adapters.citylearn.policy_inference import _step_trace
    with pytest.raises(ValueError, match='hourly steps'):
        _step_trace(None, None, None, 4, 'rbc', Path('train_2023'), Path('campaign'), 900)


def test_the_auxiliary_reference_runs_keep_no_trace(tmp_path, monkeypatch):
    """Audit B7: the no-control reward of the pilot gate and the dataset baseline comparison never record it."""
    from uc3m.adapters.citylearn import policy_inference as pi
    from uc3m.adapters.citylearn.no_control_reward import frozen_reward
    seen = {}

    def run(split_dir, policy, campaign_root, **kwargs):
        seen.update(kwargs)
        return SimpleNamespace(policy='p', training_updates=0, contract={'agents': ['a']},
                               reward_terms={'steps': 1, 'totals': {'flex': -1.0}})
    frozen_reward(tmp_path/'dataset/splits/train_2023/schema.json', policy='no_control', scenario='E1', seed=901,
                  scenario_catalog='c.yaml', steps=1, run=run, policy_factory=lambda: 'reference')
    assert seen['record_step_trace'] is False
    import tools.dataset.compare_campaign_baselines as baselines
    calls = []

    def stop(*args, **kwargs):
        calls.append(kwargs)
        raise StopIteration
    monkeypatch.setattr(pi, 'run_frozen_episode', stop)
    with pytest.raises(StopIteration):
        baselines._run_campaign('fixture', 'train_2023', 901, print)
    assert calls[0]['record_step_trace'] is False
