"""L2-003: Friedman blocks of the seed aggregator pair by seed identity, never by list position.

SPEC-015 D-M3-28 (m8) retired scripts/run_madrl_nonparametric_battery.py, whose loaders these tests
covered; seed alignment of the single engine is tested in tests/fresh_training/test_statistical_corrections_d_m3_28.py.
"""
import pandas as pd


def test_aggregator_friedman_pairs_blocks_by_seed_not_position(tmp_path):
    from tools.eval.aggregate_multiseed_seed_kpis import write_seed_unit_poh
    rows = [dict(scenario="E1", algorithm=algo, seed=seed, has_kpis=True, score=seed*10.0)
            for algo, seeds in (("HAPPO", (0, 1, 2, 3)), ("MAAC", (0, 1, 2, 3)), ("MATD3", (1, 2, 3)))
            for seed in seeds]
    write_seed_unit_poh(tmp_path, rows)
    decisions = pd.read_csv(tmp_path / "decisiones_problemas_objetivos_hipotesis_seed.csv")
    row = decisions[decisions.scenario == "E1"].iloc[0]
    assert row.n_seeds == 3
    # Same score on each common seed, so there is no difference. By position MATD3 would look ahead.
    assert not float(row.friedman_chi2) > 1.0
