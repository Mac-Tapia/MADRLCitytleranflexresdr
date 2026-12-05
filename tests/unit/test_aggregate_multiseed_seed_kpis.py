"""WP-BACK hallazgo 14 (2026-12-04): the historical seed aggregator no longer hides errors nor decides on its own.

* an unreadable results.json is reported per row (``status: unreadable``), never read as an empty result;
* a scope whose seeds were scored on different metrics (fallback keys) gets no contrast;
* the Friedman p that decides is the within-seed permutation p of SPEC-015 D-M3-28 (m3); the asymptotic one is
  information only.
"""
import pandas as pd
import pytest

from tools.eval import aggregate_multiseed_seed_kpis as agg


def test_an_unreadable_results_file_is_reported(tmp_path, monkeypatch):
    broken = tmp_path/'results.json'
    broken.write_text('{"OE1": 0.', encoding='utf-8')
    monkeypatch.setattr(agg, '_job_results_path', lambda root, algo, scen, seed: broken)
    rows = agg.collect_seed_scores(tmp_path, seeds=[0], algorithms=['HAPPO'], scenarios=['E1'])
    assert rows[0]['status'] == 'unreadable' and rows[0]['has_kpis'] is False and 'JSONDecodeError' in rows[0]['error']


def _rows(source_for=lambda algo, seed: 'OE1'):
    scores = {'HAPPO': [0.9, 0.8, 0.85, 0.95], 'MATD3': [0.5, 0.4, 0.45, 0.55], 'MAAC': [0.1, 0.2, 0.15, 0.05]}
    return [dict(scenario='E1', algorithm=algo, seed=seed, has_kpis=True, score=values[seed],
                 score_source=source_for(algo, seed))
            for algo, values in scores.items() for seed in range(4)]


def test_the_friedman_decision_uses_the_permutation_p(tmp_path):
    agg.write_seed_unit_poh(tmp_path, _rows())
    decisions = pd.read_csv(tmp_path/'decisiones_problemas_objetivos_hipotesis_seed.csv')
    row = decisions[decisions.scenario == 'E1'].iloc[0]
    from uc3m.multicriteria.stats_tests import friedman_permutation_p
    import numpy as np
    matrix = np.column_stack([[0.9, 0.8, 0.85, 0.95], [0.1, 0.2, 0.15, 0.05], [0.5, 0.4, 0.45, 0.55]])
    assert row.friedman_p == pytest.approx(friedman_permutation_p(matrix), rel=1e-12)
    assert row.friedman_p_method == 'permutation_within_seed_20000_seed_7002'
    assert row.friedman_p != row.friedman_p_asymptotic


def test_scores_from_different_metrics_are_not_contrasted(tmp_path):
    mixed = _rows(lambda algo, seed: 'kpis.reward_mean' if (algo, seed) == ('MAAC', 2) else 'OE1')
    agg.write_seed_unit_poh(tmp_path, mixed)
    decisions = pd.read_csv(tmp_path/'decisiones_problemas_objetivos_hipotesis_seed.csv')
    row = decisions[decisions.scenario == 'E1'].iloc[0]
    assert 'métricas mezcladas' in row.hypothesis_decision
    omnibus = tmp_path/'pruebas_omnibus_problemas_objetivos_seed.csv'
    assert omnibus.read_text(encoding='utf-8').strip() == ''


# --- audit M9 (2026-12-04) -----------------------------------------------------------------------------------------

def test_kruskal_wallis_is_information_only_with_paired_seeds(tmp_path):
    agg.write_seed_unit_poh(tmp_path, _rows())
    omnibus = pd.read_csv(tmp_path/'pruebas_omnibus_problemas_objetivos_seed.csv')
    kruskal = omnibus[omnibus.method == 'Kruskal-Wallis'].iloc[0]
    assert kruskal.p_value < 0.05                       # it would have "rejected equality" before
    assert kruskal.informative_only == True and kruskal.decision.startswith('solo informativo')  # noqa: E712
    assert pd.isna(kruskal.significant)
    friedman = omnibus[omnibus.method.str.startswith('Friedman')].iloc[0]
    assert friedman.informative_only == False  # noqa: E712


def test_a_scope_without_every_campaign_algorithm_is_not_contrasted(tmp_path):
    rows = [r for r in _rows() if r['algorithm'] != 'MAAC']
    agg.write_seed_unit_poh(tmp_path, rows)
    decisions = pd.read_csv(tmp_path/'decisiones_problemas_objetivos_hipotesis_seed.csv')
    assert 'faltan algoritmos' in decisions[decisions.scenario == 'E1'].iloc[0].hypothesis_decision
    assert (tmp_path/'pruebas_omnibus_problemas_objetivos_seed.csv').read_text(encoding='utf-8').strip() == ''


def test_main_fails_on_unreadable_results_or_incomplete_coverage(tmp_path, monkeypatch):
    broken = tmp_path/'results.json'
    broken.write_text('{"OE1": 0.', encoding='utf-8')
    monkeypatch.setattr(agg, '_job_results_path', lambda root, algo, scen, seed: broken)
    assert agg.main(['--output-root', str(tmp_path), '--seeds', '0', '--out-dir', str(tmp_path/'out')]) != 0
    good = tmp_path/'good.json'
    good.write_text('{"OE1": 0.5, "OE2": 0.5, "OE3": 0.5}', encoding='utf-8')
    monkeypatch.setattr(agg, '_job_results_path', lambda root, algo, scen, seed: good)
    assert agg.main(['--output-root', str(tmp_path), '--seeds', '0', '--out-dir', str(tmp_path/'out')]) == 0
    missing = tmp_path/'none.json'
    monkeypatch.setattr(agg, '_job_results_path', lambda root, algo, scen, seed: missing)
    assert agg.main(['--output-root', str(tmp_path), '--seeds', '0', '--out-dir', str(tmp_path/'out')]) != 0
