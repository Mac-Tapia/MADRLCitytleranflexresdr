"""Smoke tests for the inherited 17-building CityLearn v3 Iquitos dataset schema.

HISTORICAL (2026-12-03): these tests validate the structural integrity of the inherited
dataset `CityLearn/data/datasets/citylearn_iquitos_2023_2025/schema.json` (17 buildings,
canal v4) without depending on a CityLearn v3 runtime install. It is not the current
campaign dataset: factura_v21 trains on the `dataset_root` of
`configs/experiments/iquitos.yaml` (iquitos_v6_trial14, 14 buildings, SPEC-016 D-V6-62),
whose agent count is checked by tools/ops/fresh_workflow.py.
"""
from __future__ import annotations

from pathlib import Path


def test_schema_file_exists(schema_path: Path) -> None:
    assert schema_path.is_file(), f"Missing schema at {schema_path}"


def test_schema_has_buildings(schema: dict) -> None:
    buildings = schema.get("buildings")
    assert isinstance(buildings, dict)
    assert len(buildings) == 17, "Expected the 17 buildings of the inherited dataset citylearn_iquitos_2023_2025"


def test_schema_building_csvs_exist(schema: dict, dataset_dir: Path) -> None:
    buildings = schema.get("buildings", {})
    missing = []
    for name, cfg in buildings.items():
        energy_simulation = cfg.get("energy_simulation")
        if energy_simulation and not (dataset_dir / energy_simulation).is_file():
            missing.append((name, energy_simulation))
    assert not missing, f"Missing referenced building CSV files: {missing}"


def test_schema_observations_and_actions_present(schema: dict) -> None:
    assert "observations" in schema
    assert "actions" in schema
