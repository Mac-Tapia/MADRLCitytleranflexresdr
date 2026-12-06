"""Figure data of the step traces (tutorial 8.6) from the real 48-step evaluations of test_step_trace.

Two real seeds (901 and 902) of the same controller check the mean and the min-max band between seeds and the
median seed. No value is invented: the reductions are recomputed here from the verified trace files and must match.
"""
import json
import shutil
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import yaml

from tests.fresh_training.test_step_trace import (SECOND_SEED, SEED, SPLIT, STEPS, real_evaluation,  # noqa: F401
                                                  wp_alg_interface)

REPO = Path(__file__).resolve().parents[2]
SEEDS = (SEED, SECOND_SEED)


@pytest.fixture(scope='module')
def evaluated(tmp_path_factory):
    traced, untraced, second = real_evaluation(tmp_path_factory.mktemp('step_trace'))
    return {'folders': {SEED: traced.folder, SECOND_SEED: second.folder}, 'untraced': untraced.folder}


@pytest.fixture(scope='module')
def data(evaluated):
    from uc3m.application.evaluation.step_trace import figure_data
    return figure_data([{'algorithm': 'rbc_control', 'seed': seed, 'folder': evaluated['folders'][seed]}
                        for seed in SEEDS], split=SPLIT)


def _traces(evaluated, candidate):
    from uc3m.application.evaluation.step_trace import read_step_trace
    return [read_step_trace(evaluated['folders'][seed], candidate) for seed in SEEDS]


def _district(trace):
    return np.sum([trace.series(b, 'net_power').astype(float) for b in trace.buildings], axis=0)


def _assert_band(band, series):
    stack = np.vstack([np.asarray(s, dtype=float) for s in series])
    np.testing.assert_allclose(band['mean'], stack.mean(axis=0))
    np.testing.assert_allclose(band['min'], stack.min(axis=0))
    np.testing.assert_allclose(band['max'], stack.max(axis=0))


def test_figure_data_reduces_two_real_seeds(evaluated, data):
    from uc3m.application.evaluation.step_trace import departures
    assert data['status'] == 'ok' and data['labels'] == ['rbc_control', 'RBC', 'Sin control']
    assert all(week['partial'] and week['length'] == STEPS for week in data['weeks'].values())
    references = _traces(evaluated, 'no_storage_reference')
    candidate = data['candidates']['Sin control']
    assert candidate['seeds'] == list(SEEDS)
    districts = [_district(t) for t in references]
    _assert_band(candidate['district_week']['peak'], districts)
    _assert_band(candidate['duration_curve'], [np.sort(d)[::-1] for d in districts])
    for building in references[0].buildings:
        _assert_band(candidate['bess_soc_week']['typical'][building],
                     [t.series(building, 'bess_soc') for t in references])
        _assert_band(candidate['daily_profile'][building],
                     [t.series(building, 'net_power').astype(float).reshape(2, 24).mean(axis=0) for t in references])
        g2v = [sum(float(np.clip(t.series(building, 'ev_power', c), 0, None).sum())
                   for c in t.static['chargers'][building]) for t in references]
        assert candidate['ev_energy_kwh'][building]['g2v'] == pytest.approx(np.mean(g2v))
        gap = np.concatenate([(t.series(building, 'indoor_temperature').astype(float)
                               - t.series(building, 'cooling_set_point').astype(float))[t.series(building,
                                                                                                'occupant_count') > 0]
                              for t in references])
        stats = candidate['comfort_gap'][building]
        assert (stats is None) == (gap.size == 0)
        if stats:
            assert stats['med'] == pytest.approx(float(np.percentile(gap, 50))) and stats['n'] == gap.size
    pooled = {}
    for trace in references:
        for building in trace.buildings:
            for charger, info in trace.static['chargers'][building].items():
                soc, required = departures(trace, building, charger)
                pooled.setdefault(info['label'], []).append(np.vstack([soc, required]))
    for label, rows in pooled.items():
        soc, required = np.hstack(rows)
        row = candidate['ev_departures'][label]
        assert row['departures'] == soc.size
        if soc.size:
            assert row['share_meeting_required'] == pytest.approx(float(np.mean(soc >= required - 1e-6)))
    assert sum(r['departures'] for r in candidate['ev_departures'].values()) > 0
    assert data['weeks']['peak']['peak_block'] == [float(v) for v in references[0].series(references[0].buildings[0],
                                                                                          'peak_block')]


def test_the_median_seed_and_the_masked_ev_actions_of_fig_8b(evaluated, data):
    from uc3m.application.evaluation.step_trace import _equipment
    controls = dict(zip(SEEDS, _traces(evaluated, 'rbc_control')))
    energy = {seed: float(_district(trace).sum()) for seed, trace in controls.items()}
    control = data['candidates']['rbc_control']
    assert control['median_seed'] == sorted(SEEDS, key=lambda s: (energy[s], s))[0]   # lower median of two
    trace = controls[control['median_seed']]
    masked = 0
    for building in data['representative_buildings']:
        chargers = trace.static['chargers'][building]
        expected = {}
        for name in trace.static['action_names'][building]:
            kind = _equipment(name, chargers)
            if kind is None:
                continue
            sent = trace.series(building, 'action_sent', name).astype(float)
            if kind.startswith('VE '):          # audit B4: only hours with a connected EV
                connected = np.isfinite(trace.series(building, 'ev_soc', name[len('electric_vehicle_storage_'):]))
                masked += int(np.sum(~connected))
                sent = np.where(connected, sent, np.nan)
            expected.setdefault(kind, []).append(sent)
        for kind, rows in expected.items():
            stack = np.vstack(rows)
            empty = np.all(np.isnan(stack), axis=0)
            got = control['actions_peak_week'][building][kind]
            assert [v is None for v in got] == list(empty), (building, kind)
            mean = np.nanmean(np.where(empty, 0.0, stack), axis=0) if not empty.all() else None
            if mean is not None:
                np.testing.assert_allclose([v for v in got if v is not None], mean[~empty])
    assert masked > 0      # the masking is exercised by real idle sockets


def test_levels_count_every_controlled_equipment_once(data):
    control = data['candidates']['rbc_control']
    assert set(control['level_share']) <= set(data['levels'])
    for kind, share in control['level_share'].items():
        if share is not None:
            assert len(share) == len(data['levels'][kind]) == 5 and sum(share) == pytest.approx(1.0)
    assert set(control['actions_peak_week']) == set(data['representative_buildings'])
    capacities = [data['bess'][b]['capacity_kwh'] for b in data['buildings']]
    assert data['bess'][data['representative_buildings'][0]]['capacity_kwh'] == max(capacities)
    assert 'level_share' not in data['candidates']['RBC']


def test_the_same_policy_gives_the_same_figure_data(data):
    """The evaluated RBC and the RBC baseline are the same deterministic controller: same reductions."""
    control, baseline = data['candidates']['rbc_control'], data['candidates']['RBC']
    for key in ('seeds', 'district_week', 'bess_soc_week', 'duration_curve', 'daily_profile', 'ev_energy_kwh',
                'comfort_gap', 'ev_departures'):
        assert control[key] == baseline[key], key


def _rewrite(folder, candidate, change):
    """Rewrite one verified trace of a copied evaluation folder through ``change`` and record its new sha256."""
    from uc3m.application.evaluation.step_trace import read_step_trace, write_step_trace
    trace = change(read_step_trace(folder, candidate))
    for suffix in ('.npz', '.schema.json'):
        (folder/f'step_trace_{candidate}{suffix}').unlink()
    entry = write_step_trace(folder, trace)
    manifest_path = folder/'evaluation_manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    role = next(r for r, e in manifest['step_traces'].items() if e['candidate'] == candidate)
    manifest['step_traces'][role] = entry
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')


def test_references_count_once_per_seed_and_must_be_equal(evaluated, tmp_path):
    """Audit M7: the RBC and the no-control trace depend only on (scenario, seed, split)."""
    from uc3m.application.evaluation.step_trace import StepTraceCorrupt, figure_data
    folders = evaluated['folders']
    data = figure_data([{'algorithm': 'A', 'seed': SEED, 'folder': folders[SEED]},
                        {'algorithm': 'B', 'seed': SEED, 'folder': folders[SEED]},
                        {'algorithm': 'A', 'seed': SECOND_SEED, 'folder': folders[SECOND_SEED]}], split=SPLIT)
    assert data['labels'] == ['A', 'B', 'RBC', 'Sin control'] and data['reference_copies_checked'] == 2
    assert data['candidates']['RBC']['seeds'] == list(SEEDS) == data['candidates']['Sin control']['seeds']
    assert data['candidates']['A']['seeds'] == list(SEEDS) and data['candidates']['B']['seeds'] == [SEED]
    copy = tmp_path/'copy'
    shutil.copytree(folders[SEED], copy)

    def other_soc(trace):
        columns = dict(trace.columns)
        name = f'{trace.buildings[0]}/bess_soc'
        columns[name] = columns[name] + np.float32(0.01)
        return replace(trace, columns=columns)
    _rewrite(copy, 'rbc', other_soc)
    with pytest.raises(StepTraceCorrupt, match='differs'):
        figure_data([{'algorithm': 'A', 'seed': SEED, 'folder': folders[SEED]},
                     {'algorithm': 'B', 'seed': SEED, 'folder': copy}], split=SPLIT)


def test_figure_data_refuses_steps_that_are_not_hourly(evaluated, tmp_path):
    from uc3m.application.evaluation.step_trace import StepTraceCorrupt, figure_data
    copy = tmp_path/'copy'
    shutil.copytree(evaluated['folders'][SEED], copy)
    for candidate in ('rbc_control', 'rbc', 'no_storage_reference'):
        _rewrite(copy, candidate, lambda trace: replace(trace, seconds_per_step=900))
    with pytest.raises(StepTraceCorrupt, match='hourly steps'):
        figure_data([{'algorithm': 'A', 'seed': SEED, 'folder': copy}], split=SPLIT)


def test_figure_data_never_draws_without_traces(evaluated, tmp_path):
    from uc3m.application.evaluation.step_trace import (StepTraceMissing, campaign_figure_data, figure_data,
                                                        step_trace_stages)
    assert figure_data([], split=SPLIT)['status'] == 'no_trace'
    with pytest.raises(StepTraceMissing):
        figure_data([{'algorithm': 'rbc_control', 'seed': SEED, 'folder': evaluated['untraced']}], split=SPLIT)
    manifest = tmp_path/'campaign_manifest.json'
    assert campaign_figure_data(manifest, 'confirm', 'test_2025', 'E1')['status'] == 'campaign_not_prepared'
    # SPEC-018 D-18.6: a known stage outside evaluation.step_trace_stages never has a trace to draw; a stage the
    # campaign does not know is not refused as untraced (its attempts keep the trace).
    # Without a campaign manifest the stages come from the repository configuration, declared as a fallback.
    stages = list(step_trace_stages())
    for stage in ('pilot', 'hpo_screen', 'hpo'):
        assert campaign_figure_data(manifest, stage, 'validation_2024', 'E1') == {
            'status': 'stage_not_traced', 'stage': stage, 'trace_stages': stages,
            'trace_stages_source': 'repository_fallback:iquitos.yaml', 'missing': []}
    assert campaign_figure_data(manifest, 'custom_stage', 'validation_2024', 'E1')['status'] == 'campaign_not_prepared'


def _report(folder):
    return json.loads((Path(folder)/'kpi_report.json').read_text(encoding='utf-8'))


def test_reference_gain_table_counts_each_seed_once_and_the_undefined_gains(evaluated):
    """Audit M7 and B6 on the two real reports: a repeated report counts once, a conflicting copy is an error, and
    an undefined gain is counted, never averaged."""
    import copy
    from uc3m.application.evaluation.step_trace import reference_gain_table
    reports = [_report(evaluated['folders'][seed]) for seed in SEEDS]
    rows = reference_gain_table(reports + [reports[0]])
    expected = {}
    for report in reports:
        for reference, gains in report['axis_gains_by_reference'].items():
            for axis, value in gains.items():
                expected.setdefault((reference, axis), []).append(value)
    assert {(r['reference'], r['axis']) for r in rows} == set(expected)
    for row in rows:
        values = [v for v in expected[(row['reference'], row['axis'])] if v is not None]
        assert row['split'] == SPLIT and row['seeds'] == len(values)
        assert row['undefined'] == len(expected[(row['reference'], row['axis'])]) - len(values)
        assert row['mean_gain'] == (pytest.approx(float(np.mean(values))) if values else None)
    conflicting = copy.deepcopy(reports[0])
    reference = next(iter(conflicting['axis_gains_by_reference']))
    axis = next(iter(conflicting['axis_gains_by_reference'][reference]))
    conflicting['axis_gains_by_reference'][reference][axis] = 123.0
    with pytest.raises(ValueError, match='different gains'):
        reference_gain_table(reports + [conflicting])
    undefined = copy.deepcopy(reports[0])
    undefined['context']['seed'] = 903
    undefined['axis_gains_by_reference'][reference][axis] = None
    row = next(r for r in reference_gain_table(reports + [undefined])
               if (r['reference'], r['axis']) == (reference, axis))
    assert row['undefined'] == 1 + sum(v is None for v in expected[(reference, axis)])


def _attempt(tmp_path, evidence, supervision):
    root = tmp_path/'attempt'
    root.mkdir(exist_ok=True)
    (root/'learning_evidence.json').write_text(json.dumps(evidence), encoding='utf-8')
    (root/'supervision.json').write_text(json.dumps({'supervision': {'episodes_detail': supervision}}),
                                         encoding='utf-8')
    return root


def test_supervision_is_verified_and_resumed_episodes_count_once(tmp_path):
    """Audit B5 (layout of native_entrypoint.py: supervision.json beside learning_evidence.json). Phases, internal
    evaluations, variants and the sha256 of supervision.json (audit M-4): test_step_trace_campaign.py."""
    from uc3m.application.evaluation.step_trace import _supervision_episodes
    tags = {'training_phase': 'train', 'evaluation': False}
    detail = [{'episode': 0, 'steps': 8, 'reward_terms_mean': {'flex': -1.0}, **tags},
              {'episode': 1, 'steps': 8, 'reward_terms_mean': {'flex': -0.9}, **tags},
              {'episode': 1, 'steps': 8, 'reward_terms_mean': {'flex': -0.8}, **tags},     # rerun after a resume
              {'episode': 2, 'steps': 8, 'reward_terms_mean': {'flex': -0.7}, **tags}]
    root = _attempt(tmp_path, {'verified': True, 'trajectory_episode_steps': [8, 8, 8, 8]}, detail)
    episodes, dropped, excluded, integrity = _supervision_episodes(root)
    assert dropped == 1 and [e['episode'] for e in episodes] == [0, 1, 2]
    assert excluded == {} and integrity == 'not_verified_no_sha256'       # no supervision_sha256 recorded
    assert episodes[1]['reward_terms_mean'] == {'flex': -0.8}             # the record the training continued from
    _attempt(tmp_path, {'verified': True, 'trajectory_episode_steps': [8, 8, 8]}, detail)
    with pytest.raises(ValueError, match='does not match'):
        _supervision_episodes(root)
    _attempt(tmp_path, {'verified': False, 'trajectory_episode_steps': [8, 8, 8, 8]}, detail)
    with pytest.raises(ValueError, match='not verified'):
        _supervision_episodes(root)
    (root/'supervision.json').write_text('{broken', encoding='utf-8')
    with pytest.raises(ValueError, match='cannot be read'):
        _supervision_episodes(root)


def _tutorial_cell(prefix):
    notebook = json.loads((REPO/'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb').read_text(encoding='utf-8'))
    return next(''.join(c['source']) for c in notebook['cells']
                if c['cell_type'] == 'code' and ''.join(c['source']).startswith(prefix))


def test_tutorial_8_6_draws_every_figure_from_real_traces_with_labelled_axes(data, tmp_path, capsys):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    config = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
    namespace = {'PROJECT_ROOT': REPO, 'CONFIG': config, 'MANIFEST_PATH': tmp_path/'campaign_manifest.json'}
    exec(compile(_tutorial_cell('# ── 8.0  Funciones de figuras'), 'cell 8.0', 'exec'), namespace)
    plt.close('all')
    exec(compile(_tutorial_cell('# ── 8.6  Figuras 6-10'), 'cell 8.6', 'exec'), namespace)
    assert 'Sin traza por paso de confirm en test_2025 (E1): campaign_not_prepared' in capsys.readouterr().out
    assert plt.get_fignums() == [] and 'TRACE_FIGURES' not in namespace
    figures = namespace['draw_trace_figures'](data, tmp_path/'figures')
    assert set(figures) == {'fig6_soc_bess_typical', 'fig6_soc_bess_peak', 'fig7a_carga_distrito',
                            'fig7b_perfil_diario_edificios', 'fig8a_niveles_por_equipo', 'fig8b_acciones_semana_pico',
                            'fig9_ve_soc_y_energia', 'fig10a_confort_horas_ocupadas', 'fig10b_semana_calida'}
    assert sorted(p.stem for p in (tmp_path/'figures').glob('*.png')) == sorted(figures)
    soc = figures['fig6_soc_bess_peak']
    assert sum(panel.get_visible() for panel in soc.axes) == len(data['buildings'])
    # Audit Building_7: every visible panel has both axis labels, its own or the figure's.
    for name, fig in figures.items():
        shared_x = fig._supxlabel.get_text() if getattr(fig, '_supxlabel', None) else ''
        shared_y = fig._supylabel.get_text() if getattr(fig, '_supylabel', None) else ''
        for panel in fig.axes:
            if panel.get_visible():
                assert panel.get_xlabel() or shared_x, (name, panel.get_title())
                assert panel.get_ylabel() or shared_y, (name, panel.get_title())
    plt.close('all')


def test_representative_buildings_are_taken_among_the_buildings_with_a_bess():
    """SPEC-016 D-V6-120: a building without BESS is never the 'smallest BESS' of figures 6 to 10."""
    from uc3m.application.evaluation.step_trace import representative_buildings
    static = {'bess': {'Building_0': {'capacity_kwh': 300.0}, 'Building_7': {'capacity_kwh': 0.0},
                       'Building_9': {'capacity_kwh': 50.0}, 'Building_12': {'capacity_kwh': 0.0},
                       'Building_3': {'capacity_kwh': 120.0}}}
    buildings = ['Building_0', 'Building_3', 'Building_7', 'Building_9', 'Building_12']
    assert representative_buildings(static, buildings) == ['Building_0', 'Building_3', 'Building_9']
    assert representative_buildings({'bess': {}}, ['Building_7', 'Building_12']) == ['Building_7', 'Building_12']
