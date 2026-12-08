"""Total audit 2026-12-08 (high): the seed figure of the thesis keeps one endpoint per series (one panel per axis)."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'thesis'))

import build_thesis_docx as builder  # noqa: E402


def test_each_series_holds_one_axis():
    rows = [{'algorithm': 'MAAC', 'scenario': 'E1', 'endpoint': axis, 'value': value}
            for axis, value in (('flexibility', 0.1), ('co2_emissions', 5.0), ('energy_cost', -2.0))]
    series = builder.axis_series(rows, ['flexibility', 'co2_emissions', 'energy_cost'])
    assert series == {'flexibility': {'MAAC E1': [0.1]}, 'co2_emissions': {'MAAC E1': [5.0]},
                      'energy_cost': {'MAAC E1': [-2.0]}}
