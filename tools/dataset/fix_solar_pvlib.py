# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-9: PV with pvlib SAPM (the roof bound and the sizing are in size_der_microgrids.py, SPEC-016 D-V6-73)
#   P-017-6: PV altitude = measured site elevation 115.02 m
#   D-V6-119: PVWatts v5 system losses on DC; the series is per kW of the simulated array (no padding inflation)
"""
fix_solar_pvlib.py
==================
The pvlib ModelChain SAPM chain of the dataset builder: the Sandia module and inverter selection and the hourly AC
output of an array (``calc_solar_pvlib``), used by size_der_microgrids.py and build_fresh_campaign_dataset.py.

Physics: AOI losses, spectral correction, temperature derating and inverter clipping. The place, the elevation and
the years come from the site (SPEC-017 FR-017.1). The tool no longer rewrites a dataset: the standalone pipeline,
its per-building area tables and its default dataset served the retired package dataset and were deleted on
2026-12-06 (SPEC-016 D-V6-117); each building's roof comes from its row of building.csv in the builder.
"""

import logging
import math

import pandas as pd
import pvlib

import buildingcsv_inputs  # noqa: F401  (puts the repo root on sys.path)
from uc3m.application.dataset.site import load_default_site  # noqa: E402  (SPEC-017 FR-017.1)

# ─── Site configuration (SPEC-017 FR-017.1: place, elevation and years come from the site) ──
_SITE = load_default_site()
LAT, LON, ALT = _SITE.latitude, _SITE.longitude, _SITE.elevation_m
TZ = _SITE.time_zone_name
LOCATION = pvlib.location.Location(latitude=LAT, longitude=LON, tz=TZ, altitude=ALT)
TEMP_PARAMS = pvlib.temperature.TEMPERATURE_MODEL_PARAMETERS["sapm"]["open_rack_glass_glass"]
MODULES_PER_STRING = 15  # Voc_string < 1000 V (IEC 61730): 15×64.60V=969V ≤ 1000V

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("fix_solar")


# ═══════════════════════════════════════════════════════════════════════════════
# 1. MODULE AND INVERTER (Sandia database of pvlib)
# ═══════════════════════════════════════════════════════════════════════════════

def select_sandia_module() -> tuple[str, dict]:
    """Selecciona el mejor módulo de SandiaMod para clima tropical Iquitos."""
    mods = pvlib.pvsystem.retrieve_sam("SandiaMod")
    if mods.shape[0] < mods.shape[1]:
        mods = mods.T  # pvlib 0.13: shape (params × modules) → transpose

    mods["Pmp_stc"]   = mods["Vmpo"] * mods["Impo"]
    mods["eta_stc"]   = mods["Pmp_stc"] / (mods["Area"] * 1000)
    mods["abs_Bvoco"] = mods["Bvoco"].abs()

    cands = mods[
        ~mods.index.str.contains("CPV", case=False, na=False) &
        (mods["eta_stc"] >= 0.15) &
        (mods["Area"].between(1.5, 2.6)) &
        (mods["Pmp_stc"] >= 250)
    ].sort_values(by=["eta_stc", "abs_Bvoco"], ascending=[False, True])

    if cands.empty:
        raise RuntimeError("No se encontraron módulos Sandia con los criterios dados")

    best_key = cands.index[0]
    params   = mods.loc[best_key].to_dict()
    pmp = params["Vmpo"] * params["Impo"]
    log.info(
        f"Módulo seleccionado: {best_key} | "
        f"Pmp={pmp:.0f}W Area={params['Area']:.3f}m² "
        f"η={pmp/(params['Area']*1000):.1%} |Bvoco|={abs(params['Bvoco']):.5f}"
    )
    return best_key, params


def select_sandia_inverter(pdc_kw: float) -> tuple[str, dict, int]:
    """
    Selecciona inversor Sandia y calcula n_inverters paralelos.

    Estrategia:
    1. Busca inversores con Pdco ∈ [pdc_kw × 0.5, pdc_kw × 1.5] (rango ±50%)
    2. Entre los candidatos, prioriza el de mayor Pdco (minimiza clipping)
    3. Si no hay candidatos, escala hacia abajo y usa n_inverters > 1

    Retorna (key, params_dict, n_inverters)
    """
    invs = pvlib.pvsystem.retrieve_sam("SandiaInverter")
    if invs.shape[0] < invs.shape[1]:
        invs = invs.T
    for col in ("Pdco", "Paco"):
        invs[col] = pd.to_numeric(invs[col], errors="coerce")
    invs = invs.dropna(subset=["Pdco", "Paco"])

    pdc_w = pdc_kw * 1000

    # Rango estrecho: inversor unitario que cubra sin clipping severo
    cands = invs[
        (invs["Pdco"] >= pdc_w * 0.5) &
        (invs["Pdco"] <= pdc_w * 1.5)
    ].copy()

    n_inverters = 1

    if cands.empty:
        # Fallback: usa el inversor de mayor Pdco disponible (≤ pdc_kw)
        # y determina cuántos en paralelo se necesitan
        smaller = invs[invs["Pdco"] <= pdc_w].copy()
        if smaller.empty:
            smaller = invs.copy()
        best_single = smaller.nlargest(1, "Pdco")
        cands = best_single
        unit_pdco = best_single["Pdco"].iloc[0]
        n_inverters = max(1, math.ceil(pdc_w / unit_pdco))
        log.warning(
            f"  Sin inversor único para {pdc_kw:.0f} kW → "
            f"{n_inverters}× inversor {unit_pdco/1000:.0f} kW en paralelo"
        )

    # Entre los candidatos: mayor Pdco primero (evita clipping), luego mayor eta
    cands["eta_inv"] = cands["Paco"] / cands["Pdco"]
    best_key = cands.sort_values(
        ["Pdco", "eta_inv"], ascending=[False, False]
    ).index[0]
    params = invs.loc[best_key].to_dict()

    eff = params["Paco"] / params["Pdco"]
    log.info(
        f"  Inversor: {best_key} | "
        f"Pdc0={params['Pdco']/1000:.1f} kW η={eff:.1%} × {n_inverters} unidades"
    )
    return best_key, params, n_inverters


# ═══════════════════════════════════════════════════════════════════════════════
# 2. CÁLCULO SOLAR CON PVLIB MODELCHAIN SAPM
# ═══════════════════════════════════════════════════════════════════════════════

def calc_solar_pvlib(
    weather_full: pd.DataFrame,
    n_modules: int,
    modules_per_string: int,
    module_params: dict,
    inverter_params: dict,
    n_inverters: int,
    bldg_id,
    pdc_kw: float,
    dc_losses_pct: float = 0.0,
) -> pd.Series:
    """
    Calcula generación AC horaria (W por kW DC instalado) con pvlib ModelChain SAPM.

    Física aplicada:
    - AOI losses: penalización por ángulo de incidencia (coseno + reflexión AR)
    - Spectral correction: AM y AOI para módulo c-Si
    - Temperature derating: celdas más calientes → menor Voc y Vmp
    - Pérdidas del sistema en DC (SPEC-016 D-V6-119): ``dc_losses_pct`` [%] de PVWatts v5 (suciedad, sombra,
      desajuste, cableado, conexiones, LID, placa, disponibilidad), aplicadas a la potencia DC antes del inversor
    - Inverter clipping: limita potencia a Paco cuando Pdc > Pdc0
    - n_inverters > 1: modela cada inversor con su fracción del array y escala linealmente

    La serie se normaliza por los kW DC del arreglo realmente simulado (cadenas completas de
    ``modules_per_string`` por inversor), no por ``pdc_kw``: si la última cadena se completa con módulos de más,
    la generación por kW no se infla (SPEC-016 D-V6-119). ``pdc_kw`` queda solo como dato del registro.
    """
    n_strings_total = max(1, math.ceil(n_modules / modules_per_string))
    # Strings asignados a cada inversor en paralelo
    n_strings_per_inv = max(1, math.ceil(n_strings_total / n_inverters))

    array = pvlib.pvsystem.Array(
        mount=pvlib.pvsystem.FixedMount(surface_tilt=5, surface_azimuth=0),
        module_parameters=module_params,
        temperature_model_parameters=TEMP_PARAMS,
        modules_per_string=modules_per_string,
        strings=n_strings_per_inv,
    )
    system = pvlib.pvsystem.PVSystem(arrays=[array], inverter_parameters=inverter_params)
    mc = pvlib.modelchain.ModelChain(
        system, LOCATION, aoi_model="sapm", spectral_model="sapm"
    )

    weather = weather_full.rename(columns={
        "GHI": "ghi", "DHI": "dhi", "DNI": "dni",
        "T2M": "temp_air", "WS": "wind_speed",
    })[["ghi", "dhi", "dni", "temp_air", "wind_speed"]]

    mc.run_model(weather)

    label = f"Building_{bldg_id}" if bldg_id is not None else f"arreglo de {n_modules} módulos"
    dc = mc.results.dc
    if dc is None:
        raise RuntimeError(f"{label}: ModelChain no produjo resultados DC")
    # SPEC-016 D-V6-119: system losses on the DC power, then the Sandia inverter of the array (pvlib semantics of
    # losses_model='pvwatts', applied to p_mp only so that v_mp, which drives the inverter efficiency, is kept).
    factor = 1.0 - float(dc_losses_pct)/100.0
    if not 0.0 < factor <= 1.0:
        raise ValueError(f"dc_losses_pct must be in [0, 100): {dc_losses_pct}")
    ac_raw = pvlib.inverter.sandia(dc["v_mp"], dc["p_mp"]*factor, inverter_params)
    # Escalar por n_inverters (generacion aditiva) y normalizar segun CityLearn:
    # solar_generation debe estar en W/kW; schema.pv.nominal_power escala a kWh.
    ac_unit = (ac_raw / 1000.0).clip(lower=0.0).fillna(0.0)
    ac_kw = ac_unit * n_inverters
    module_kw = float(module_params["Vmpo"]*module_params["Impo"])/1000.0
    modelled_kw = n_strings_per_inv*modules_per_string*n_inverters*module_kw
    solar_per_kw = (ac_kw / max(modelled_kw, 1e-9) * 1000.0).rename("solar_generation")

    nonzero = int((solar_per_kw > 0).sum())
    pmax = solar_per_kw.max()
    pmean = solar_per_kw[solar_per_kw > 0].mean() if nonzero > 0 else 0.0
    log.info(
        f"  {label}: {n_modules} módulos ({n_strings_per_inv*modules_per_string*n_inverters} simulados) | "
        f"{n_inverters} inv. | pérdidas DC {dc_losses_pct:.2f} % | "
        f"{nonzero} h no-cero | max={pmax:.1f} W/kW | mean_solar={pmean:.2f} W/kW"
    )
    return solar_per_kw
