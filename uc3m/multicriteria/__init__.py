"""Multicriteria MADRL algorithm selection (TOPSIS + AHP).

Implements the six evaluation dimensions, empirical consolidation helpers,
statistical tests, and the TOPSIS/AHP decision pipeline; it compares the
algorithms it receives under energy flexibility, CO2 and cost objectives.

``ALGORITHMS`` (HAPPO, MAAC, MATD3, the three MADRL of the thesis, SPEC-015 D-M3-26)
and the TOPSIS/AHP selection pipeline come from the v4 channel (historical as of 2026-12-03). The current
evaluation of factura_v21 (uc3m/application/evaluation/fresh_analysis.py) only
reuses ``stats_tests`` (whose OG synthesis calls ``topsis``); its algorithms come from the campaign
configuration (SPEC-015 D-M3-26).
"""

from __future__ import annotations

from uc3m.multicriteria.ahp import (
    DEFAULT_AHP_PAIRWISE,
    ahp_priority_weights,
    ahp_rank_alternatives,
    consistency_ratio,
)
from uc3m.multicriteria.criteria import (
    CRITERION_SPECS,
    DEFAULT_CRITERION_WEIGHTS,
    ALGORITHMS,  # the three MADRL of the thesis; the current campaign reads its own algorithms
    MetricAggregate,
    SelectionCriterion,
    aggregate_seed_values,
    compute_dimension_metrics,
    mean_std_report,
)
from uc3m.multicriteria.pipeline import (
    ILLUSTRATIVE_DECISION_MATRIX,
    run_selection_pipeline,
)
from uc3m.multicriteria.stats_tests import (
    run_full_methodology_battery,
    run_oe_battery,
    run_og_battery,
)
from uc3m.multicriteria.topsis import topsis_rank

__all__ = [
    "ALGORITHMS",
    "CRITERION_SPECS",
    "DEFAULT_AHP_PAIRWISE",
    "DEFAULT_CRITERION_WEIGHTS",
    "ILLUSTRATIVE_DECISION_MATRIX",
    "MetricAggregate",
    "SelectionCriterion",
    "aggregate_seed_values",
    "ahp_priority_weights",
    "ahp_rank_alternatives",
    "compute_dimension_metrics",
    "consistency_ratio",
    "mean_std_report",
    "run_full_methodology_battery",
    "run_oe_battery",
    "run_og_battery",
    "run_selection_pipeline",
    "topsis_rank",
]
