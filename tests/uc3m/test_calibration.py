"""
Tests unitarios para tools/dataset/distill_building_loads.py — calibración de cargas.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Importar las funciones de calibración directamente
sys.path.insert(0, str(ROOT / "tools" / "dataset"))
from distill_building_loads import (  # noqa: E402
    compute_cop_array,
    compute_managed_energy,
    build_month_year_index,
    forecast_missing_measurements,
    T_TARGET,
    COP_CLIP_LOW,
    COP_CLIP_HIGH,
    MEDIDAS_REALES,
    BUILDINGS_WITH_DATA,
)
from buildingcsv_inputs import load_building_inventory, load_monthly_measurements  # noqa: E402

# The 14 buildings of the site, Building_0..13 (SPEC-016 D-V6-62, D-V6-118).
SITE = list(range(14))


class TestComputeCOPArray:
    """Tests para la función compute_cop_array (COP Carnot variable)."""

    def test_cop_at_setpoint_plus_one(self):
        """COP clipeado cuando T_out = T_target + 1 → raw muy alto → COP_CLIP_HIGH."""
        # denom = max(T_target+1 - T_target, 0.5) = 1.0
        # COP_raw = (8.5 + 273.15) * 0.193858 / 1.0 ≈ 54.6 → clipeado a COP_CLIP_HIGH
        eta = 0.193858
        t_out = np.array([T_TARGET + 1.0])
        cop = compute_cop_array(t_out, eta)
        raw = (T_TARGET + 273.15) * eta / 1.0
        expected = float(np.clip(raw, COP_CLIP_LOW, COP_CLIP_HIGH))
        assert cop[0] == pytest.approx(expected, rel=1e-6)

    def test_cop_clipped_low(self):
        """T_out muy alta → COP se clipea a COP_CLIP_LOW = 1.5."""
        eta = 0.173087
        t_out = np.array([100.0])   # temperatura imposible → COP muy bajo
        cop = compute_cop_array(t_out, eta)
        assert cop[0] == pytest.approx(COP_CLIP_LOW, rel=1e-6)

    def test_cop_clipped_high(self):
        """T_out = T_target → denom = 0.5 → COP alto → clipea a COP_CLIP_HIGH."""
        eta = 0.193858
        t_out = np.array([T_TARGET])   # denom = max(0, 0.5) = 0.5
        cop = compute_cop_array(t_out, eta)
        expected_raw = (T_TARGET + 273.15) * eta / 0.5
        if expected_raw > COP_CLIP_HIGH:
            assert cop[0] == pytest.approx(COP_CLIP_HIGH, rel=1e-6)
        else:
            assert cop[0] == pytest.approx(expected_raw, rel=1e-6)

    def test_cop_typical_iquitos(self):
        """Para T_out=28°C (Iquitos típico) el COP está en [2.0, 3.5]."""
        eta = 0.193858
        t_out = np.array([28.0])
        cop = compute_cop_array(t_out, eta)
        assert COP_CLIP_LOW <= cop[0] <= COP_CLIP_HIGH
        assert 2.0 <= cop[0] <= 3.5

    def test_cop_array_shape(self):
        """compute_cop_array preserva la forma del array de entrada."""
        eta = 0.193858
        t_out = np.random.uniform(20, 35, 8760)
        cop = compute_cop_array(t_out, eta)
        assert cop.shape == (8760,)

    def test_cop_all_positive(self):
        """COP siempre positivo para cualquier T_out razonable."""
        eta = 0.193858
        t_out = np.linspace(15.0, 45.0, 200)
        cop = compute_cop_array(t_out, eta)
        assert np.all(cop > 0)


class TestComputeManagedEnergy:
    """Tests para compute_managed_energy."""

    def test_pure_cooling_no_dhw(self):
        """Sin DHW, E_gest = cooling_demand / COP."""
        n = 10
        df = pd.DataFrame({
            "cooling_demand": np.ones(n) * 10.0,   # kWh_thermal/h
            "dhw_demand":     np.zeros(n),
        })
        cop_act = np.ones(n) * 2.5
        cop_acs = 0.85
        e_gest = compute_managed_energy(df, cop_act, cop_acs)
        expected = 10.0 / 2.5   # = 4.0 kWh_elec/h
        assert np.allclose(e_gest, expected)

    def test_pure_dhw_no_cooling(self):
        """Sin cooling, E_gest = dhw_demand / COP_ACS."""
        n = 10
        df = pd.DataFrame({
            "cooling_demand": np.zeros(n),
            "dhw_demand":     np.ones(n) * 50.0,
        })
        cop_act = np.ones(n) * 2.5
        cop_acs = 0.85
        e_gest = compute_managed_energy(df, cop_act, cop_acs)
        expected = 50.0 / 0.85
        assert np.allclose(e_gest, expected)

    def test_both_cooling_and_dhw(self):
        """E_gest = cd/COP + dw/COP_ACS cuando ambos son > 0."""
        n = 5
        df = pd.DataFrame({
            "cooling_demand": np.ones(n) * 10.0,
            "dhw_demand":     np.ones(n) * 5.0,
        })
        cop_act = np.ones(n) * 2.0
        cop_acs = 0.85
        e_gest = compute_managed_energy(df, cop_act, cop_acs)
        expected = 10.0 / 2.0 + 5.0 / 0.85
        assert np.allclose(e_gest, expected)

    def test_missing_columns_defaults_to_zero(self):
        """Si falta cooling_demand o dhw_demand, E_gest = 0."""
        n = 5
        df = pd.DataFrame({"other_col": np.ones(n)})
        cop_act = np.ones(n) * 2.5
        cop_acs = 0.85
        e_gest = compute_managed_energy(df, cop_act, cop_acs)
        assert np.allclose(e_gest, 0.0)

    def test_nonnegative_output(self):
        """E_gest siempre ≥ 0."""
        n = 100
        df = pd.DataFrame({
            "cooling_demand": np.abs(np.random.randn(n)),
            "dhw_demand":     np.abs(np.random.randn(n)),
        })
        cop_act = np.random.uniform(1.5, 5.0, n)
        e_gest = compute_managed_energy(df, cop_act, 0.85)
        assert np.all(e_gest >= 0)


class TestBuildMonthYearIndex:
    """Tests para build_month_year_index."""

    def test_years_assigned_correctly(self):
        """2023=filas 0–8759, 2024=8760–17543, 2025=17544–26303."""
        months = list(range(1, 13)) * (26304 // 12)
        if len(months) < 26304:
            months += [1] * (26304 - len(months))
        df = pd.DataFrame({"month": months[:26304], "cooling_demand": 0.0, "non_shiftable_load": 0.0})
        df = build_month_year_index(df)
        assert (df["_year"][:8760] == 2023).all()
        assert (df["_year"][8760:8760 + 8784] == 2024).all()
        assert (df["_year"][8760 + 8784:] == 2025).all()

    def test_month_column_preserved(self):
        """La columna _month es igual a month original."""
        months = np.tile(np.arange(1, 13), 26304 // 12 + 1)[:26304]
        df = pd.DataFrame({"month": months, "cooling_demand": 0.0})
        df_out = build_month_year_index(df)
        assert np.array_equal(
            df_out["_month"].to_numpy(),
            df_out["month"].to_numpy(),
        )

    def test_total_rows_preserved(self):
        """build_month_year_index no cambia el número de filas."""
        n = 26304
        df = pd.DataFrame({"month": np.tile(np.arange(1, 13), n // 12 + 1)[:n]})
        df_out = build_month_year_index(df)
        assert len(df_out) == n


class TestBuildingCsvInputs:
    """Tests para los insumos buildingcsv usados por la destilacion."""

    def test_inventory_source_of_truth(self):
        inventory = load_building_inventory()
        # SPEC-016 D-V6-62/D-V6-117: the inventory holds exactly the 14 site buildings
        assert sorted(inventory) == SITE
        assert inventory[0].name == "MUNICIPALIDAD DISTRITAL DE SAN JUAN BAUTISTA"
        assert inventory[3].area_techada_m2 == pytest.approx(1141.89)
        assert inventory[13].sistemas_refrigeracion_grandes == "Scientific Ultra-Freezers (-80C)"

    def test_monthly_parser_ignores_the_blank_rows_of_building_2(self):
        measurements = load_monthly_measurements()
        rows = measurements[measurements["building_id"] == 2]
        assert len(rows) == 36
        assert rows["energia_total_kwh"].sum() == pytest.approx(4_047_486.86, abs=0.01)

    def test_monthly_parser_handles_the_blank_column_of_building_6(self):
        measurements = load_monthly_measurements()
        jan = measurements[
            (measurements["building_id"] == 6)
            & (measurements["year"] == 2023)
            & (measurements["month"] == 1)
        ].iloc[0]
        assert jan["energia_punta_kwh"] == pytest.approx(562.0909)
        assert jan["energia_fuera_punta_kwh"] == pytest.approx(2352.4543)
        assert jan["energia_total_kwh"] == pytest.approx(2914.5452)

class TestMedidasReales:
    """Tests de configuración del dict MEDIDAS_REALES."""

    def test_all_buildings_present(self):
        """MEDIDAS_REALES tiene exactamente los 14 edificios del sitio."""
        assert sorted(MEDIDAS_REALES.keys()) == SITE

    def test_buildings_with_data_list(self):
        """BUILDINGS_WITH_DATA == sorted(MEDIDAS_REALES.keys())."""
        assert BUILDINGS_WITH_DATA == sorted(MEDIDAS_REALES.keys())

    def test_all_values_positive(self):
        """Todas las mediciones son > 0 kWh/mes."""
        for bldg_id, years in MEDIDAS_REALES.items():
            for year, months in years.items():
                for month, kwh in months.items():
                    assert kwh > 0, f"B{bldg_id} {year}-{month:02d}: kWh={kwh}"

    def test_three_years_per_building_when_available(self):
        """Cada edificio del sitio tiene datos 2023-2025."""
        for bldg_id, years in MEDIDAS_REALES.items():
            assert 2023 in years, f"B{bldg_id} sin datos 2023"
            assert 2024 in years, f"B{bldg_id} sin datos 2024"
            assert 2025 in years, f"B{bldg_id} sin datos 2025"

    def test_completed_month_counts(self):
        """La destilacion completa los 14 edificios del sitio a 36 meses."""
        for bldg_id, years in MEDIDAS_REALES.items():
            count = sum(len(months) for months in years.values())
            assert count == 36, f"B{bldg_id}: {count} meses"
