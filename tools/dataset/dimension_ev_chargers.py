"""
dimension_ev_chargers.py  v3.1
================================
Dimensionamiento de cargadores EV para el dataset CityLearn Iquitos 2023-2025.

CRITERIO VIGENTE: escenario EV Iquitos por edificio, tipo y concurrencia.
  El dataset no declara una flota electrica historica medida. La demanda EV se
  modela como escenario de tesis derivado de movilidad local: motos, mototaxis
  y camionetas por tipo de edificio, horario de operacion, concurrencia, area
  EV-ready y limite fisico de tomas.

  Resultado esperado:
    - cada edificio tiene tomas EV segun su flujo y tipo predominante;
    - CityLearn controla tomas/loadpoints, no equipos fisicos completos;
    - cada equipo fisico Mode 3 agrupa 2 tomas simultaneas;
    - cada toma usa un pool de EVs para que cada sesion cargue segun SOC de
      llegada y SOC requerido de salida.

REFERENCIAS DE MODELADO:
  - IEC 61851-1 (2019): sistema conductivo de carga EV, modo 3 AC.
  - MTC Peru: estadisticas de parque vehicular, incluyendo vehiculos menores.
  - BID: Iquitos como sistema electrico aislado con restricciones de suministro.
"""

import math
import json
import logging
import sys
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buildingcsv_inputs import load_building_inventory  # noqa: E402
from size_bess_optimal import BUILDING_OPERATION_WINDOWS  # noqa: E402
from uc3m.application.dataset.site import load_default_site  # noqa: E402  (SPEC-017 FR-017.1)
from site_time import hourly_index  # noqa: E402

_SITE = load_default_site()

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "CityLearn" / "data" / "datasets" / "citylearn_iquitos_2023_2025"
OUT_DIR = ROOT / "outputs" / "dataset_audit"
EV_AUDIT_CSV = OUT_DIR / "ev_charger_sizing_audit.csv"
EV_AUDIT_JSON = OUT_DIR / "ev_charger_sizing_audit.json"
EV_DATASET_LOG = BASE / "ev_charger_sizing_log.json"
EV_AUDIT_MD = ROOT / "docs" / "vehiculos.md"


def configure(dataset_dir: Path, audit_dir: Path) -> None:
    """Write the dataset and every EV audit file under explicit campaign roots."""
    global BASE, OUT_DIR, EV_AUDIT_CSV, EV_AUDIT_JSON, EV_DATASET_LOG, EV_AUDIT_MD
    BASE = Path(dataset_dir)
    OUT_DIR = Path(audit_dir)
    EV_AUDIT_CSV = OUT_DIR / "ev_charger_sizing_audit.csv"
    EV_AUDIT_JSON = OUT_DIR / "ev_charger_sizing_audit.json"
    EV_DATASET_LOG = BASE / "ev_charger_sizing_log.json"
    EV_AUDIT_MD = OUT_DIR / "ev_charger_sizing_audit.md"
YEARS   = list(_SITE.years)
TOTAL_H = len(hourly_index(YEARS, _SITE.time_zone_name))   # Iquitos 2023-2025: 26 304 h

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 1 — Especificaciones EV para escenario Iquitos 2023-2025
# ══════════════════════════════════════════════════════════════════════════════

EV_SPEC = {
    'moto_lineal': {
        # Moto lineal electrica de escenario: representa carga AC ligera por
        # flujo de motos del edificio, no un censo historico de motos EV.
        'charger_kw':    3.0,
        'bat_kwh':       4.0,
        'ev_label':      'Moto_Lineal_Electrica',
        'dwell_h':       1.5,      # permanencia media en el lugar [h]
        'session_h_mu':  1.33,     # 80 min Mode 3 — validado con batería 4 kWh @ 3 kW
        'session_h_sig': 0.2,
        'soc_arr_mu':    30,       # SOC al llegar [%] — uso intensivo diario en Iquitos
        'soc_arr_sig':   12,
        'soc_req_mu':    85,       # SOC requerido al partir [%]
        'soc_req_sig':   6,
        'min_kw_frac':   0.10,     # mínimo 10% de potencia nominal (IEC 61851 6A)
    },
    'mototaxi': {
        # Mototaxi electrica de escenario: se modela por flujo local de
        # mototaxis/motokars, sin afirmar flota electrica actual medida.
        'charger_kw':    4.0,      # alineado con EV_CONFIG/schema real Iquitos
        'bat_kwh':       6.0,      # alineado con EV_CONFIG/schema real Iquitos
        'ev_label':      'Mototaxi_Electrica',
        'dwell_h':       1.5,      # mototaxi hace parada breve para cargar entre turnos
        'session_h_mu':  1.20,     # 1.2 h Mode 3 — declarado usuario, consistente con spec
        'session_h_sig': 0.2,
        'soc_arr_mu':    35,       # SOC al llegar [%] — mototaxi comercial, llega bajo
        'soc_arr_sig':   12,
        'soc_req_mu':    82,       # SOC requerido al partir [%]
        'soc_req_sig':   6,
        'min_kw_frac':   0.10,
    },
    'camioneta': {
        # Camioneta electrica institucional/logistica de escenario.
        'charger_kw':    7.4,      # sin cambio — estándar L2 AC LatAm
        'bat_kwh':       40.0,     # alineado con EV_CONFIG/schema (era 47.0)
        'ev_label':      'Camioneta_Electrica',
        'dwell_h':       4.0,      # camioneta carga en ~2h pero permanece más tiempo
        'session_h_mu':  2.00,     # 2.0 h Mode 3 (50→85% SOC) — validado con 40 kWh @ 7.4 kW
        'session_h_sig': 0.4,
        'soc_arr_mu':    35,
        'soc_arr_sig':   12,
        'soc_req_mu':    85,
        'soc_req_sig':   5,
        'min_kw_frac':   0.13,     # mínimo 13% = ~1 kW (no cortar sesión)
    },
}

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 2 — Contexto edificio Iquitos y dimensionamiento por tipo/concurrencia
# ══════════════════════════════════════════════════════════════════════════════

BUILDING_NAMES = {
    1:  'Electro Oriente S.A.',
    2:  'Municipalidad Distrital San Juan Bautista',
    3:  'Aeropuerto Internacional de Iquitos',
    4:  'Hipermercados Tottus Oriente',
    5:  'Hotel Plaza S.A.',
    6:  'Mall Aventura Iquitos',
    7:  'UNAP Facultad de Biologia',
    8:  'PNP Escuela Tecnica Superior Iquitos',
    9:  'Gobierno Regional Loreto COER',
    10: 'Gobierno Regional de Loreto',
    11: 'Hospital Regional de Loreto',
    12: 'Seguro Social de Salud EsSalud',
    13: 'UNAP Facultad de Ciencias Economicas',
    14: 'Autoridad Portuaria Nacional Iquitos',
    15: 'DREL Colegio Nacional de Iquitos',
    16: 'SIMA Iquitos S.R.Ltda',
    17: 'Asociacion Civil Selva Amazonica',
}

BUILDING_DATA = {
    1:  {'motos': 20,  'mototaxis':   5, 'camionetas':  5, 'facility_h':  8, 'bldg_type': 'institucional',  'remote': False},
    2:  {'motos': 80,  'mototaxis':  30, 'camionetas':  2, 'facility_h': 10, 'bldg_type': 'deportivo',      'remote': False},
    3:  {'motos': 40,  'mototaxis': 180, 'camionetas':  8, 'facility_h': 16, 'bldg_type': 'transporte_24h', 'remote': False},
    4:  {'motos': 150, 'mototaxis':  60, 'camionetas':  3, 'facility_h': 14, 'bldg_type': 'retail',         'remote': False},
    5:  {'motos':  8,  'mototaxis':  15, 'camionetas':  4, 'facility_h': 24, 'bldg_type': 'hotelero',       'remote': False},
    6:  {'motos': 930, 'mototaxis': 150, 'camionetas': 20, 'facility_h': 11, 'bldg_type': 'mall',           'remote': False},
    7:  {'motos': 500, 'mototaxis': 200, 'camionetas': 10, 'facility_h': 10, 'bldg_type': 'universitario',  'remote': True},
    8:  {'motos': 150, 'mototaxis':  60, 'camionetas': 15, 'facility_h': 10, 'bldg_type': 'militar',        'remote': True},
    9:  {'motos': 120, 'mototaxis':  40, 'camionetas':  2, 'facility_h':  6, 'bldg_type': 'deportivo',      'remote': False},
    10: {'motos':  25, 'mototaxis':   8, 'camionetas': 15, 'facility_h':  8, 'bldg_type': 'administrativo', 'remote': False},
    11: {'motos':  80, 'mototaxis':  40, 'camionetas': 10, 'facility_h': 24, 'bldg_type': 'salud',          'remote': False},
    12: {'motos':  60, 'mototaxis':  30, 'camionetas':  8, 'facility_h': 24, 'bldg_type': 'salud',          'remote': False},
    13: {'motos': 200, 'mototaxis':  80, 'camionetas':  3, 'facility_h': 10, 'bldg_type': 'universitario',  'remote': False},
    14: {'motos':  20, 'mototaxis':  15, 'camionetas': 10, 'facility_h': 16, 'bldg_type': 'portuario',      'remote': False},
    15: {'motos': 100, 'mototaxis':  50, 'camionetas':  2, 'facility_h':  8, 'bldg_type': 'educacion',      'remote': False},
    16: {'motos': 180, 'mototaxis':  70, 'camionetas':  2, 'facility_h':  8, 'bldg_type': 'educacion',      'remote': False},
    17: {'motos': 220, 'mototaxis':  90, 'camionetas':  3, 'facility_h': 10, 'bldg_type': 'educacion',      'remote': False},
}

IQUITOS_CURRENT_CONTEXT = {
    'fleet_assumption': (
        'No se declara una flota electrica historica medida. El dataset modela un '
        'escenario EV de tesis para Iquitos, derivado del tipo de edificio, vehiculo '
        'predominante, flujo diario, concurrencia y area EV-ready.'
    ),
    'mass_ev_adoption': 'scenario_not_historical_current_fleet',
    'charger_unit_in_citylearn': 'toma/loadpoint controlable',
    'physical_mode3_mapping': '2 tomas simultaneas por equipo fisico Mode 3',
}

EXTERNAL_CONTEXT_SOURCES = {
    'minem_ds_036_2023_em': {
        'url': 'https://www.gob.pe/institucion/minem/normas-legales/5325447-036-2023-em',
        'use': 'marco regulatorio peruano para infraestructura de carga de movilidad electrica',
    },
    'mtc_parque_vehicular': {
        'url': 'https://www.gob.pe/institucion/mtc/informes-publicaciones/344892-estadistica-servicios-de-transporte-terrestre-por-carretera-parque-automotor',
        'use': 'estadistica oficial de parque vehicular terrestre como contexto de movilidad',
    },
    'electromaps_peru': {
        'url': 'https://www.electromaps.com/es/puntos-carga/peru',
        'use': 'listado publico de puntos de carga usado como contraste de presencia visible de infraestructura',
    },
    'eafo_recharging_systems': {
        'url': 'https://alternative-fuels-observatory.ec.europa.eu/general-information/recharging-systems',
        'use': 'referencia publica para distinguir estacion, punto de recarga y conector',
    },
    'emsd_ev_charging_facilities': {
        'url': 'https://www.emsd.gov.hk/filemanager/en/content_444/Guidelines_for_EV_charging_facilities.pdf',
        'use': 'guia tecnica publica sobre modos de carga EV y uso de Mode 3 con EVSE dedicado',
    },
}

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 3 — Parámetros PDF por tipo EV
# Factores de demanda del escenario.
#
# PE = penetracion electrica del flujo vehicular que entra al escenario EV de
# tesis. No es un censo historico de EV existentes en Iquitos.
# FC = factor de concurrencia: fraccion de EV del escenario que coincide en la
# ventana critica de carga del edificio.
#
# La cantidad de tomas no equivale a la cantidad de EV cargando: las tomas son
# infraestructura limitada y los EV aparecen por sesiones segun SOC.
# ══════════════════════════════════════════════════════════════════════════════

SCENARIO_EV_FACTORS = {
    'moto_lineal': {'pe': 0.50, 'fc': 0.466, 'utilization': 0.70},
    'mototaxi':    {'pe': 0.70, 'fc': 0.577, 'utilization': 0.70},
    'camioneta':   {'pe': 0.65, 'fc': 0.822, 'utilization': 0.75},
}

# Huella bruta por plaza con maniobra/circulacion local.
# No es area de bateria; es area de estacionamiento reservada por cargador.
PARKING_STALL_AREA_M2 = {
    'moto_lineal': 2.5,
    'mototaxi': 7.5,
    'camioneta': 25.0,
}

# Porcentaje del estacionamiento que puede reservarse como EV-ready sin
# bloquear la operacion normal. Edificios remotos/criticos elevan este valor.
EV_READY_SHARE_BY_TYPE = {
    'institucional': 0.18,
    'deportivo': 0.18,
    'transporte_24h': 0.22,
    'retail': 0.20,
    'hotelero': 0.18,
    'mall': 0.22,
    'universitario': 0.26,
    'militar': 0.24,
    'administrativo': 0.18,
    'salud': 0.24,
    'portuario': 0.18,
    'educacion': 0.22,
    'utility_office': 0.06,
    'municipal_office': 0.00,
    'airport': 0.08,
    'hotel': 0.00,
    'university_remote': 0.08,
    'military_school': 0.00,
    'emergency_office': 0.08,
    'government_office': 0.06,
    'hospital': 0.08,
    'healthcare': 0.08,
    'university': 0.06,
    'port': 0.08,
    'school': 0.00,
    'industrial': 0.08,
    'laboratory': 0.08,
}
REMOTE_EV_READY_BONUS = 0.08
MAX_EV_READY_SHARE = 0.35

# EVCC modela loadpoints AC con corriente minima/maxima y fases.
# Para el dataset se adopta IEC 61851 modo 3, toma AC controlada por CityLearn.
MODE3_VOLTAGE_V = 230
MODE3_MIN_CURRENT_A = 6
MODE3_MIN_POWER_KW = round(MODE3_VOLTAGE_V * MODE3_MIN_CURRENT_A / 1000.0, 3)
MODE3_SOCKET_COUNT = 2
MODE3_CONNECTOR_STANDARD = "IEC_62196_Type_2_socket"
MODE3_EQUIPMENT_LABEL = "Mode_3_AC_dual_socket"
EV_POOL_SIZE_PER_CHARGER = 10
V2G_EV_TYPES = {"camioneta", "v2g"}

LAST_SUMMARY_ROWS = []

def _is_v2g_ev_type(ev_type: str) -> bool:
    return str(ev_type).strip().lower() in V2G_EV_TYPES

def _max_discharging_power_kw(ev_type: str, charger_kw: float) -> float:
    return float(charger_kw) if _is_v2g_ev_type(ev_type) else 0.0

# Parametros para edificios REMOTOS (>5 km del centro, sin cargadores
# alternativos): se incrementa FC por publico cautivo y retorno largo.
REMOTE_SCENARIO_EV_FACTORS = {
    'moto_lineal': {'pe': 0.50, 'fc': 0.932, 'utilization': 0.72},
    'mototaxi':    {'pe': 0.70, 'fc': 0.963, 'utilization': 0.72},
    'camioneta':   {'pe': 0.65, 'fc': 0.822, 'utilization': 0.75},
}

CHARGER_EFFICIENCY_FOR_SIZING = 0.95


def _charge_hours_from_soc(ev_type):
    """Mode 3 socket occupation from SOC delta, battery and charger power."""
    spec = EV_SPEC[ev_type]
    soc_delta = max(0.0, (spec['soc_req_mu'] - spec['soc_arr_mu']) / 100.0)
    energy_kwh = soc_delta * spec['bat_kwh']
    return energy_kwh / max(spec['charger_kw'] * CHARGER_EFFICIENCY_FOR_SIZING, 1e-6)


def _sizing_factors(ev_type, remote=False):
    if remote and ev_type in REMOTE_SCENARIO_EV_FACTORS:
        return REMOTE_SCENARIO_EV_FACTORS[ev_type]
    return SCENARIO_EV_FACTORS[ev_type]


def calc_stalls(n_daily, ev_type, facility_h, remote=False, return_details=False):
    """
    PE + FC + SOC + Ley de Little:
      N_EV_dia      = N_vehiculos_dia * PE
      N_concurrente = N_EV_dia * FC * min(t_carga_SOC, horario) / horario
      tomas         = ceil(N_concurrente / utilizacion_objetivo)

    t_carga_SOC se calcula con SOC requerido, SOC de llegada, bateria y
    potencia Mode 3; por tanto la toma no equivale a un EV fijo.
    """
    if n_daily <= 0:
        empty = {
            'n_daily': n_daily,
            'pe': 0.0,
            'fc': 0.0,
            'ev_daily_scenario': 0.0,
            'soc_charge_h': 0.0,
            'concurrent_charging': 0.0,
            'utilization': 0.0,
            'stalls': 0,
        }
        return empty if return_details else 0

    params = _sizing_factors(ev_type, remote=remote)
    charge_h = min(_charge_hours_from_soc(ev_type), facility_h)
    ev_daily = n_daily * params['pe']
    concurrent = ev_daily * params['fc'] * charge_h / facility_h
    stalls = max(1, math.ceil(concurrent / params['utilization']))

    details = {
        'n_daily': n_daily,
        'pe': params['pe'],
        'fc': params['fc'],
        'ev_daily_scenario': ev_daily,
        'soc_charge_h': charge_h,
        'concurrent_charging': concurrent,
        'utilization': params['utilization'],
        'stalls': stalls,
    }
    return details if return_details else stalls


def _ev_ready_share(bldg_type, remote=False):
    share = EV_READY_SHARE_BY_TYPE.get(bldg_type, 0.18)
    if remote:
        share += REMOTE_EV_READY_BONUS
    return min(share, MAX_EV_READY_SHARE)


def _parking_area_required(counts):
    return sum(counts.get(ev_type, 0) * area for ev_type, area in PARKING_STALL_AREA_M2.items())


def _cap_counts_to_parking_area(raw_counts, area_budget_m2, priority_order):
    """
    Reduce charger counts only if the EV-ready parking area is exceeded.

    The removal order protects the building-specific priority EV types. For
    example hospitals and logistics keep camioneta chargers before motos.

    If the computed outlet count cannot fit the EV-ready area, the count is
    reduced while preserving the priority order for that building type.
    """
    counts = dict(raw_counts)
    if area_budget_m2 <= 0.0:
        return {key: 0 for key in counts}, any(value > 0 for value in counts.values())

    capped = False
    removable_order = [ev for ev in ('camioneta', 'mototaxi', 'moto_lineal') if ev not in priority_order]
    removable_order += [ev for ev in reversed(priority_order) if ev not in removable_order]

    while _parking_area_required(counts) > area_budget_m2 and sum(counts.values()) > 0:
        reduced = False
        for ev_type in removable_order:
            if counts.get(ev_type, 0) > 1:
                counts[ev_type] -= 1
                capped = True
                reduced = True
                break
        if not reduced:
            # All types are at 1 — stop reducing; minimum guarantee kicks in
            break
        if not reduced:
            break

    # Minimum guarantee: restore to 1 any type that had daily arrivals but was zeroed out
    for ev_type, raw_n in raw_counts.items():
        if raw_n >= 1 and counts.get(ev_type, 0) < 1:
            counts[ev_type] = 1
            capped = True  # still flag as capped (area limit was binding)

    return counts, capped


def _priority_order_for_building(bldg_type, vehicle_predominant):
    text = f"{bldg_type} {vehicle_predominant}".lower()
    if any(token in text for token in ('salud', 'hospital', 'ambulance', 'medical', 'critical', 'industrial', 'portuario', 'cargo', 'truck', 'pickup')):
        return ['camioneta', 'mototaxi', 'moto_lineal']
    if any(token in text for token in ('transporte', 'mall', 'retail', 'motokar', 'mototaxi', 'taxis')):
        return ['mototaxi', 'moto_lineal', 'camioneta']
    return ['moto_lineal', 'mototaxi', 'camioneta']


def _counts_to_ev_list(counts):
    ev_list = []
    for ev_type in ('moto_lineal', 'mototaxi', 'camioneta'):
        ev_list.extend([ev_type] * int(counts.get(ev_type, 0)))
    return ev_list


def _phase_assignments(ev_list):
    phase_totals = {'L1': 0.0, 'L2': 0.0, 'L3': 0.0}
    phases = []
    for ev_type in ev_list:
        phase = min(phase_totals, key=lambda key: (phase_totals[key], key))
        phases.append(phase)
        phase_totals[phase] += EV_SPEC[ev_type]['charger_kw']
    return phases, phase_totals

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 4 — Perfiles de llegada por (tipo EV, tipo edificio)
# Basados en ACN-Data (Caltech) para workplace/university +
# adaptación contextual Iquitos (mototaxi 24h, moto comercio)
# ══════════════════════════════════════════════════════════════════════════════

# Formato: (arr_mu, arr_sig, ses_h_mu, ses_h_sig, prob_wd, prob_we)
# arr_mu/sig = hora media y desv. estándar de llegada
# ses_h = duración de sesión de carga [h]
# prob_wd/we = probabilidad sesión en día laboral / fin de semana

ARRIVAL_PROFILE = {
    # ── Mall (B6 y similares) ────────────────────────────────────────────
    ('moto_lineal', 'mall'):        (13.5, 2.0, 1.2, 0.3, 0.60, 0.82),
    ('mototaxi',    'mall'):        (12.0, 2.5, 1.8, 0.4, 0.65, 0.78),
    ('camioneta',   'mall'):        (10.0, 1.5, 5.0, 1.0, 0.72, 0.85),
    # ── Deportivo (B2, B9) ───────────────────────────────────────────────
    ('moto_lineal', 'deportivo'):   (16.0, 2.0, 1.5, 0.4, 0.40, 0.78),
    ('mototaxi',    'deportivo'):   (17.0, 2.0, 2.0, 0.5, 0.35, 0.75),
    ('camioneta',   'deportivo'):   (15.0, 1.5, 3.0, 0.6, 0.38, 0.70),
    # ── Transporte 24h (B3 aeropuerto) ───────────────────────────────────
    ('moto_lineal', 'transporte_24h'): (10.0, 3.5, 1.2, 0.3, 0.72, 0.72),
    ('mototaxi',    'transporte_24h'): ( 9.0, 3.0, 2.0, 0.5, 0.88, 0.88),
    ('camioneta',   'transporte_24h'): ( 7.0, 1.5, 6.0, 1.0, 0.90, 0.88),
    # ── Retail hiperbodega (B4) ───────────────────────────────────────────
    ('moto_lineal', 'retail'):      (12.5, 2.0, 1.2, 0.3, 0.62, 0.80),
    ('mototaxi',    'retail'):      (13.0, 2.5, 1.8, 0.4, 0.58, 0.78),
    ('camioneta',   'retail'):      (10.0, 1.5, 3.0, 0.6, 0.62, 0.70),
    # ── Hotelero 24h (B5) ────────────────────────────────────────────────
    ('moto_lineal', 'hotelero'):    ( 8.0, 1.5, 8.0, 1.0, 0.65, 0.62),
    ('mototaxi',    'hotelero'):    (20.5, 1.2, 2.0, 0.4, 0.68, 0.75),
    ('camioneta',   'hotelero'):    (20.0, 1.5,10.0, 1.5, 0.65, 0.78),
    # ── Universitario (B7, B13) ACN-Data Caltech proxy ───────────────────
    ('moto_lineal', 'universitario'): (8.0, 1.0, 7.5, 0.8, 0.72, 0.08),
    ('mototaxi',    'universitario'): (8.5, 1.2, 6.5, 0.9, 0.68, 0.05),
    ('camioneta',   'universitario'): (8.0, 0.5, 7.8, 0.6, 0.82, 0.05),
    # ── Militar (B8) ─────────────────────────────────────────────────────
    ('moto_lineal', 'militar'):     ( 7.0, 0.5, 8.0, 0.5, 0.85, 0.28),
    ('mototaxi',    'militar'):     ( 7.2, 0.6, 7.5, 0.6, 0.80, 0.25),
    ('camioneta',   'militar'):     ( 7.0, 0.3, 8.5, 0.4, 0.88, 0.30),
    # ── Administrativo (B10) ─────────────────────────────────────────────
    ('moto_lineal', 'administrativo'): (8.0, 0.6, 7.0, 0.5, 0.82, 0.00),
    ('mototaxi',    'administrativo'): (8.5, 0.8, 6.5, 0.6, 0.78, 0.00),
    ('camioneta',   'administrativo'): (7.8, 0.4, 7.2, 0.4, 0.85, 0.00),
    # ── Salud 24h (B11, B12) Saarinen et al. 2022 proxy ─────────────────
    ('moto_lineal', 'salud'):       ( 7.5, 1.0, 8.0, 0.8, 0.88, 0.85),
    ('mototaxi',    'salud'):       ( 8.0, 1.2, 7.5, 0.8, 0.85, 0.82),
    ('camioneta',   'salud'):       ( 7.0, 0.5, 8.0, 0.5, 0.92, 0.90),  # 3 turnos 24h
    # ── Portuario 24h (B14) ──────────────────────────────────────────────
    ('moto_lineal', 'portuario'):   ( 6.5, 1.5, 1.5, 0.3, 0.78, 0.65),
    ('mototaxi',    'portuario'):   ( 7.0, 2.0, 2.0, 0.5, 0.80, 0.68),
    ('camioneta',   'portuario'):   ( 6.5, 1.5, 7.5, 0.8, 0.88, 0.72),  # 3 turnos
    # ── Educación (B15-B17) ──────────────────────────────────────────────
    ('moto_lineal', 'educacion'):   ( 7.0, 0.8, 7.0, 0.6, 0.75, 0.00),
    ('mototaxi',    'educacion'):   ( 7.5, 0.9, 6.5, 0.7, 0.72, 0.00),
    ('camioneta',   'educacion'):   ( 7.5, 0.5, 6.0, 0.5, 0.78, 0.00),
    # ── Institucional (B1) ────────────────────────────────────────────────
    ('moto_lineal', 'institucional'): (8.0, 0.6, 8.0, 0.5, 0.88, 0.00),
    ('mototaxi',    'institucional'): (8.5, 0.8, 7.0, 0.6, 0.82, 0.00),
    ('camioneta',   'institucional'): (7.5, 0.4, 8.5, 0.4, 0.88, 0.00),
}

def get_profile(ev_type, bldg_type):
    key = (ev_type, bldg_type)
    if key in ARRIVAL_PROFILE:
        arr_mu, arr_sig, ses_mu, ses_sig, p_wd, p_we = ARRIVAL_PROFILE[key]
    else:
        # fallback genérico
        spec = EV_SPEC[ev_type]
        arr_mu, arr_sig = 9.0, 1.5
        ses_mu, ses_sig = spec['session_h_mu'], spec['session_h_sig']
        p_wd, p_we = 0.75, 0.25
    return {
        'arr_mu': arr_mu, 'arr_sig': arr_sig,
        'ses_mu': ses_mu, 'ses_sig': ses_sig,
        'prob_wd': p_wd, 'prob_we': p_we,
    }

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 5 — Generación del CSV por cargador (lógica de sesiones EV)
# ══════════════════════════════════════════════════════════════════════════════

def _make_index():
    """Hourly local index of the site's years (Iquitos: 2023-2025, 26 304 rows)."""
    return hourly_index(_SITE.years, _SITE.time_zone_name)

FULL_INDEX = _make_index()

def _find_row(ts):
    """Posición (entero) del timestamp ts en FULL_INDEX."""
    try:
        return FULL_INDEX.get_loc(ts)
    except KeyError:
        return None

def _charging_window_for_building(bldg_id: int) -> tuple[tuple[int, ...], tuple[int, ...], str]:
    """Return BESS/EV synchronized active hours and pandas day-of-week values."""
    hours, day_types, label = BUILDING_OPERATION_WINDOWS.get(
        bldg_id,
        (tuple(range(24)), tuple(range(1, 8)), "fallback_24h"),
    )
    # BUILDING_OPERATION_WINDOWS uses CityLearn day_type 1..7; pandas uses 0..6.
    pandas_dows = tuple(int(day_type) - 1 for day_type in day_types)
    return tuple(int(hour) for hour in hours), pandas_dows, label

def _charger_ev_id(bldg_id: int, charger_idx: int, ev_type: str) -> str:
    """Stable base EV id assigned to one controllable socket."""
    return f"EV_B{bldg_id:02d}_C{charger_idx:03d}_{EV_SPEC[ev_type]['ev_label']}"

def _charger_ev_pool_id(bldg_id: int, charger_idx: int, ev_type: str, pool_idx: int) -> str:
    """Stable CityLearn EV id for one vehicle in a charger-local pool."""
    return f"{_charger_ev_id(bldg_id, charger_idx, ev_type)}_P{pool_idx:02d}"

def _charger_ev_pool_ids(bldg_id: int, charger_idx: int, ev_type: str) -> list[str]:
    return [
        _charger_ev_pool_id(bldg_id, charger_idx, ev_type, pool_idx)
        for pool_idx in range(1, EV_POOL_SIZE_PER_CHARGER + 1)
    ]

def _ev_definition(ev_type: str) -> dict:
    """Build CityLearn electric_vehicles_def entry from the audited EV spec."""
    spec = EV_SPEC[ev_type]
    initial_soc = float(spec["soc_arr_mu"]) / 100.0
    return {
        "include": True,
        "battery": {
            "type": "citylearn.energy_model.Battery",
            "autosize": False,
            "attributes": {
                "capacity": float(spec["bat_kwh"]),
                "nominal_power": float(spec["bat_kwh"]),
                "initial_soc": initial_soc,
                "depth_of_discharge": 0.85 if ev_type == "camioneta" else 0.80,
                "efficiency": 0.94 if ev_type == "camioneta" else 0.92,
                "capacity_loss_coefficient": 1e-5,
            },
        },
    }

def _session_start_count(states: pd.Series) -> int:
    """Count charging sessions from 2/3 -> 1 transitions."""
    active = states.astype(int).eq(1)
    return int((active & ~active.shift(fill_value=False)).sum())

def generate_charger_csv(bldg_id, charger_idx, ev_type, bldg_type, seed):
    """
    Genera el DataFrame de 6 columnas para un cargador EV.

    state=1: EV conectado y cargando (countdown departure)
    state=2: señal predictiva incoming (1h antes de la llegada)
    state=3: EV fuera/commuting, sin control del cargador

    SOC en porcentaje [0-100] — CityLearn ChargerSimulation divide por 100 internamente.
    """
    spec    = EV_SPEC[ev_type]
    profile = dict(get_profile(ev_type, bldg_type))
    rng     = np.random.default_rng(seed)
    ev_pool = _charger_ev_pool_ids(bldg_id, charger_idx, ev_type)
    session_counter = 0
    active_hours, active_dows, window_label = _charging_window_for_building(bldg_id)
    if not active_hours:
        raise ValueError(f"B{bldg_id}: ventana EV/BESS sin horas activas")
    window_start = min(active_hours)
    window_end = max(active_hours)

    n_rows  = len(FULL_INDEX)
    state   = np.full(n_rows, 3, dtype=int)
    ev_id   = np.full(n_rows, "NONE", dtype=object)
    dep_cdwn= np.full(n_rows, -1.0)     # CityLearn sentinel: sin salida activa
    req_soc = np.full(n_rows, -0.1)     # CityLearn sentinel: sin SOC objetivo
    arr_eta = np.full(n_rows, -1.0)     # CityLearn sentinel: sin llegada estimada
    arr_soc = np.full(n_rows, -0.1)     # CityLearn sentinel: sin SOC estimado

    dates = pd.date_range(f'{min(_SITE.years)}-01-01', f'{max(_SITE.years)}-12-31', freq='D', tz=_SITE.time_zone_name)

    for dt in dates:
        dow = dt.dayofweek   # 0=lun…6=dom
        if dow not in active_dows:
            continue
        prob = profile['prob_wd'] if dow < 5 else profile['prob_we']
        if rng.random() > prob:
            continue

        # Hora de llegada con ruido gaussiano, limitada al horario real del edificio.
        # La sesion completa queda dentro de la ventana para que PV/EV/BESS usen
        # el mismo cierre operativo por edificio.
        arr_upper = max(window_start, window_end)
        arr_h_f = float(np.clip(rng.normal(profile['arr_mu'], profile['arr_sig']), window_start, arr_upper))
        arr_h   = int(arr_h_f)

        # Duración de sesión
        ses_h = max(0.5, rng.normal(profile['ses_mu'], profile['ses_sig']))
        dep_h = arr_h + math.ceil(ses_h)
        dep_h = min(dep_h, window_end)

        if dep_h <= arr_h:
            if arr_h < window_end:
                dep_h = arr_h + 1
            else:
                arr_h = max(window_start, window_end - 1)
                dep_h = window_end

        # SOC al llegar y requerido
        soc_a = float(np.clip(rng.normal(spec['soc_arr_mu'],  spec['soc_arr_sig']),  5, 85))
        soc_r = float(np.clip(rng.normal(spec['soc_req_mu'],  spec['soc_req_sig']),  60, 100))
        ev_name = ev_pool[session_counter % len(ev_pool)]
        session_counter += 1

        # Marcar state=1 durante la sesión
        for h in range(arr_h, dep_h + 1):
            ts = dt + pd.Timedelta(hours=h)
            pos = _find_row(ts)
            if pos is None or pos >= n_rows:
                continue
            countdown = dep_h - h   # horas restantes para salir
            state[pos]   = 1
            ev_id[pos]   = ev_name
            dep_cdwn[pos]= float(countdown)
            req_soc[pos] = soc_r
            arr_soc[pos] = soc_a

        # Marcar state=2 (1h antes de la sesión). Si la llegada cae al inicio
        # del día, la fila previa real es la última hora del día anterior.
        pre_h = arr_h - 1
        ts_pre = dt + pd.Timedelta(hours=pre_h) if pre_h >= 0 else dt - pd.Timedelta(hours=1)
        pos_pre = _find_row(ts_pre)
        if pos_pre is not None and 0 <= pos_pre < n_rows and state[pos_pre] == 3:
            state[pos_pre]   = 2
            ev_id[pos_pre]   = ev_name
            arr_eta[pos_pre] = float(arr_h)
            arr_soc[pos_pre] = soc_a

    return pd.DataFrame({
        'electric_vehicle_charger_state':          state,
        'electric_vehicle_id':                     ev_id,
        'electric_vehicle_departure_time':          dep_cdwn,
        'electric_vehicle_required_soc_departure':  req_soc,
        'electric_vehicle_estimated_arrival_time':  arr_eta,
        'electric_vehicle_estimated_soc_arrival':   arr_soc,
    }, index=FULL_INDEX)

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 6 — Dimensionamiento y configuración de cargadores por edificio
# ══════════════════════════════════════════════════════════════════════════════

def build_legacy_scenario_charger_config(return_summary=False):
    """
    LEGACY (campaign iquitos_v1 only): mass-adoption scenario with PE/FC flows.
    Retained so v1 analyses can be reproduced; it is not a realistic Iquitos design
    (no public charging stations, no mass EV fleet). Use build_charger_config.

    Construye tomas Mode 3 por edificio usando flujos EV de escenario,
    tipo de vehiculo, horario operativo, concurrencia y area EV-ready.

    Retorna: dict {bldg_id: [(ev_type, stall_idx), ...]}
    """
    global LAST_SUMMARY_ROWS

    config = {}
    summary_rows = []
    inventory = load_building_inventory()

    for bid, bdata in BUILDING_DATA.items():
        fh        = bdata['facility_h']
        btype     = bdata['bldg_type']
        remote    = bdata.get('remote', False)
        meta      = inventory.get(bid)
        parking_area = float(meta.area_estacionamiento_m2) if meta is not None else 0.0
        vehicle_predominant = meta.tipo_vehiculo_predominante if meta is not None else ''
        ev_ready_share = _ev_ready_share(btype, remote=remote)
        ev_area_budget = parking_area * ev_ready_share
        priority_order = _priority_order_for_building(btype, vehicle_predominant)

        sizing_details = {
            'moto_lineal': calc_stalls(bdata['motos'], 'moto_lineal', fh, remote=remote, return_details=True),
            'mototaxi': calc_stalls(bdata['mototaxis'], 'mototaxi', fh, remote=remote, return_details=True),
            'camioneta': calc_stalls(bdata['camionetas'], 'camioneta', fh, remote=remote, return_details=True),
        }
        raw_counts = {
            ev_type: int(details['stalls'])
            for ev_type, details in sizing_details.items()
        }
        final_counts, parking_capped = _cap_counts_to_parking_area(raw_counts, ev_area_budget, priority_order)
        chargers = _counts_to_ev_list(final_counts)
        ev_area_required = _parking_area_required(final_counts)

        config[bid] = chargers

        n_moto  = sum(1 for e in chargers if e == 'moto_lineal')
        n_moto2 = sum(1 for e in chargers if e == 'mototaxi')
        n_cam   = sum(1 for e in chargers if e == 'camioneta')
        kw_list = [EV_SPEC[e]['charger_kw'] for e in chargers]
        physical_mode3_units = math.ceil(len(chargers) / MODE3_SOCKET_COUNT)
        summary_rows.append({
            'B': bid,
            'name': BUILDING_NAMES.get(bid, f'Building_{bid}'),
            'type': btype,
            'motos_daily': bdata['motos'], 'mototaxis_daily': bdata['mototaxis'],
            'camionetas_daily': bdata['camionetas'],
            'parking_area_m2': parking_area,
            'vehicle_predominant': vehicle_predominant,
            'ev_ready_share': ev_ready_share,
            'ev_area_budget_m2': ev_area_budget,
            'ev_area_required_m2': ev_area_required,
            'ev_area_utilization_pct': ev_area_required / ev_area_budget * 100.0 if ev_area_budget > 0 else 0.0,
            'parking_capped': parking_capped,
            'current_ev_fleet_assumption': IQUITOS_CURRENT_CONTEXT['fleet_assumption'],
            'sizing_policy': 'dimensionado por tipo de edificio, flujo EV de escenario, concurrencia y area EV-ready',
            'raw_moto_stalls': raw_counts['moto_lineal'],
            'raw_mototaxi_stalls': raw_counts['mototaxi'],
            'raw_cam_stalls': raw_counts['camioneta'],
            'moto_pe': sizing_details['moto_lineal']['pe'],
            'mototaxi_pe': sizing_details['mototaxi']['pe'],
            'camioneta_pe': sizing_details['camioneta']['pe'],
            'moto_fc': sizing_details['moto_lineal']['fc'],
            'mototaxi_fc': sizing_details['mototaxi']['fc'],
            'camioneta_fc': sizing_details['camioneta']['fc'],
            'moto_soc_charge_h': sizing_details['moto_lineal']['soc_charge_h'],
            'mototaxi_soc_charge_h': sizing_details['mototaxi']['soc_charge_h'],
            'camioneta_soc_charge_h': sizing_details['camioneta']['soc_charge_h'],
            'moto_ev_daily_scenario': sizing_details['moto_lineal']['ev_daily_scenario'],
            'mototaxi_ev_daily_scenario': sizing_details['mototaxi']['ev_daily_scenario'],
            'camioneta_ev_daily_scenario': sizing_details['camioneta']['ev_daily_scenario'],
            'moto_concurrent_charging': sizing_details['moto_lineal']['concurrent_charging'],
            'mototaxi_concurrent_charging': sizing_details['mototaxi']['concurrent_charging'],
            'camioneta_concurrent_charging': sizing_details['camioneta']['concurrent_charging'],
            'n_moto_stalls': n_moto, 'n_mototaxi_stalls': n_moto2, 'n_cam_stalls': n_cam,
            'total_chargers': len(chargers),
            'ev_pool_size_per_charger': EV_POOL_SIZE_PER_CHARGER,
            'electric_vehicle_pool_count': len(chargers) * EV_POOL_SIZE_PER_CHARGER,
            'mode3_physical_units': physical_mode3_units,
            'mode3_socket_count': physical_mode3_units * MODE3_SOCKET_COUNT,
            'mode3_spare_sockets': physical_mode3_units * MODE3_SOCKET_COUNT - len(chargers),
            'total_kw': sum(kw_list),
            'remote': bdata.get('remote', False),
        })

    log.info("\n%s", _format_summary_table(summary_rows))
    LAST_SUMMARY_ROWS = summary_rows
    if return_summary:
        return config, summary_rows
    return config

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 6b — Diseño v5 (campaña iquitos_v2): piloto B01
# Sustituido en v6 (iquitos_v6) por la flota de colas de SPEC-016 D-V6-27..35
# (configs/dataset/ev_v6.yaml, tools/dataset/write_ev_v6.py), escrita por
# build_fresh_campaign_dataset.write_v6_fleet_and_bills; v6 no usa esta sección.
# En v5, Iquitos no tiene estaciones de carga ni flota EV masiva: cero EV y cero
# tomas en todos los edificios salvo un piloto en B01 (configs/dataset/ev_pilot.yaml).
# D-V6-34 hereda de ese piloto la batería y el cargador de las tres clases v6.
# ══════════════════════════════════════════════════════════════════════════════

PILOT_CONFIG_PATH = ROOT / "configs" / "dataset" / "ev_pilot.yaml"
PILOT_EV_TYPE = "service_motorcycle"
BUILDING_TYPES: dict = {}  # canonical registry types (configs/dataset/building_types.yaml)
_PILOT: dict = {}


def configure_building_types(registry: dict) -> None:
    BUILDING_TYPES.clear()
    BUILDING_TYPES.update({int(b): row["canonical_type"] for b, row in registry["buildings"].items()})


def load_pilot_config(path: Path = None) -> dict:
    import yaml
    return yaml.safe_load(Path(path or PILOT_CONFIG_PATH).read_text(encoding="utf-8"))["pilot"]


def _value(entry):
    return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def pilot_charger_power_kw(pilot: dict) -> tuple[float, float]:
    """evcc loadpoint semantics: power = voltage x current x phases, current in [min, max]."""
    charger = pilot["charger"]
    volts, phases = float(_value(charger["voltage_v"])), int(_value(charger["phases"]))
    return (volts*float(_value(charger["min_current_a"]))*phases/1000.0,
            volts*float(_value(charger["max_current_a"]))*phases/1000.0)


def pilot_ev_id(vehicle_index: int) -> str:
    return f"EV_B01_SM{vehicle_index:02d}"


def pilot_daily_energy_kwh(pilot: dict) -> float:
    operation = pilot["operation"]
    return float(_value(operation["km_per_day"]))*float(_value(operation["kwh_per_km"]))


def generate_depot_charger_csv(pilot: dict, vehicle_index: int) -> pd.DataFrame:
    """Overnight depot sessions of one dedicated vehicle on one socket.

    Each working day the vehicle arrives at the depot hour and stays connected
    until the departure hour of the next working day (weekends included), so the
    window wraps midnight. Sessions never cross a year boundary: the last one of a
    year departs at 23:00 on 31 December, so each physical split is self-contained.
    """
    operation = pilot["operation"]
    arrival_h = int(_value(operation["depot_arrival_hour"]))
    departure_h = int(_value(operation["depot_departure_hour"]))
    working = set(int(d) for d in _value(operation["working_days"]))
    capacity = float(_value(pilot["battery_kwh"]))
    required = float(_value(operation["required_departure_soc"]))
    arrival_soc = required - pilot_daily_energy_kwh(pilot)/capacity
    if not 0.0 < arrival_soc < required:
        raise ValueError(f"pilot daily energy does not fit the battery: arrival SOC {arrival_soc:.3f}")
    n_rows = len(FULL_INDEX)
    state = np.full(n_rows, 3, dtype=int)
    ev_id = np.full(n_rows, "NONE", dtype=object)
    dep_cdwn = np.full(n_rows, -1.0)
    req_soc = np.full(n_rows, -0.1)
    arr_eta = np.full(n_rows, -1.0)
    arr_soc = np.full(n_rows, -0.1)
    name = pilot_ev_id(vehicle_index)
    start = 0
    for year in YEARS:
        hours = len(hourly_index((year,), _SITE.time_zone_name))
        days = pd.date_range(f"{year}-01-01", periods=hours // 24, freq="D")
        work_days = [i for i, day in enumerate(days) if day.dayofweek in working]
        for k, day in enumerate(work_days):
            arrive = start + day*24 + arrival_h
            leave = start + work_days[k + 1]*24 + departure_h if k + 1 < len(work_days) else start + hours - 1
            if arrive >= start + hours:
                continue
            leave = min(leave, start + hours - 1)
            for pos in range(arrive, leave + 1):
                state[pos] = 1
                ev_id[pos] = name
                dep_cdwn[pos] = float(leave - pos)
                req_soc[pos] = required*100.0
                arr_soc[pos] = arrival_soc*100.0
            pre = arrive - 1
            if pre >= start and state[pre] == 3:
                state[pre] = 2
                ev_id[pre] = name
                arr_eta[pre] = 1.0  # hours until arrival
                arr_soc[pre] = arrival_soc*100.0
        start += hours
    return pd.DataFrame({
        'electric_vehicle_charger_state': state,
        'electric_vehicle_id': ev_id,
        'electric_vehicle_departure_time': dep_cdwn,
        'electric_vehicle_required_soc_departure': req_soc,
        'electric_vehicle_estimated_arrival_time': arr_eta,
        'electric_vehicle_estimated_soc_arrival': arr_soc,
    }, index=FULL_INDEX)


def build_charger_config(return_summary=False, pilot: dict = None):
    """Canonical EV sizing: zero sockets everywhere except the B01 pilot sockets."""
    global LAST_SUMMARY_ROWS
    pilot = pilot or load_pilot_config()
    pilot_building = int(pilot["building_id"])
    vehicles = int(_value(pilot["vehicle_count"]))
    sockets = int(_value(pilot["charger"]["physical_units"]))*int(_value(pilot["charger"]["sockets_per_unit"]))
    if sockets != vehicles:
        raise ValueError(f"pilot: {sockets} sockets for {vehicles} vehicles; one dedicated socket per vehicle")
    _, max_kw = pilot_charger_power_kw(pilot)
    config, rows = {}, []
    for bid in sorted(BUILDING_NAMES):
        chargers = [PILOT_EV_TYPE]*vehicles if bid == pilot_building else []
        config[bid] = chargers
        rows.append({'B': bid, 'name': BUILDING_NAMES[bid],
                     'type': BUILDING_TYPES.get(bid, ''), 'total_chargers': len(chargers),
                     'n_moto_stalls': 0, 'n_mototaxi_stalls': 0, 'n_cam_stalls': 0,
                     'n_service_motorcycle_sockets': len(chargers),
                     'electric_vehicle_pool_count': len(chargers),
                     'mode3_physical_units': int(_value(pilot["charger"]["physical_units"])) if chargers else 0,
                     'total_kw': round(len(chargers)*max_kw, 3),
                     'sizing_policy': 'B01 pilot (configs/dataset/ev_pilot.yaml)' if chargers
                     else 'no EV: Iquitos has no public charging and no EV fleet'})
    LAST_SUMMARY_ROWS = rows
    return (config, rows) if return_summary else config


def pilot_ev_definition(pilot: dict) -> dict:
    _, max_kw = pilot_charger_power_kw(pilot)
    nominal = _value(pilot["battery_nominal_power_kw"])
    required = float(_value(pilot["operation"]["required_departure_soc"]))
    return {"include": True, "battery": {
        "type": "citylearn.energy_model.Battery", "autosize": False,
        "attributes": {"capacity": float(_value(pilot["battery_kwh"])),
                       "nominal_power": float(max_kw if nominal is None else nominal),
                       "initial_soc": round(required - pilot_daily_energy_kwh(pilot)/float(_value(pilot["battery_kwh"])), 6),
                       "depth_of_discharge": float(_value(pilot["battery_depth_of_discharge"])),
                       "efficiency": float(_value(pilot["battery_efficiency"])),
                       "capacity_loss_coefficient": 1e-5}}}


def update_schema_pilot(schema_path: Path, pilot: dict) -> dict:
    schema = json.loads(Path(schema_path).read_text(encoding="utf-8"))
    min_kw, max_kw = pilot_charger_power_kw(pilot)
    charger = pilot["charger"]
    vehicles = int(_value(pilot["vehicle_count"]))
    schema["electric_vehicles_def"] = {pilot_ev_id(i): pilot_ev_definition(pilot) for i in range(1, vehicles + 1)}
    for key, building in schema["buildings"].items():
        building.pop("chargers", None)
        building.pop("electrical_service", None)
    building = schema["buildings"][f"Building_{int(pilot['building_id'])}"]
    building["chargers"] = {}
    for i in range(1, vehicles + 1):
        name = f"charger_{int(pilot['building_id'])}_{i}"
        building["chargers"][name] = {
            "type": "citylearn.electric_vehicle_charger.Charger", "charger_simulation": f"{name}.csv",
            "autosize": False,
            "hardware": {"charging_mode": charger["mode"], "equipment_type": MODE3_EQUIPMENT_LABEL,
                         "connector_standard": MODE3_CONNECTOR_STANDARD,
                         "physical_charger_id": "mode3_B01_01",
                         "socket_count_per_physical_unit": int(_value(charger["sockets_per_unit"])),
                         "outlet_index": i, "ev_type": PILOT_EV_TYPE, "electric_vehicle_id": pilot_ev_id(i),
                         "electric_vehicle_pool_size": 1, "phases": int(_value(charger["phases"])),
                         "phase_connection": "L1", "voltage_v": float(_value(charger["voltage_v"])),
                         "min_current_a": float(_value(charger["min_current_a"])),
                         "max_current_a": float(_value(charger["max_current_a"])),
                         "v2g_capable": False, "power_flow_direction": "charge_only",
                         "v2g_max_export_power_kw": 0.0},
            "attributes": {"nominal_power": round(max_kw, 6), "efficiency": float(_value(charger["efficiency"])),
                           "charger_type": 3, "max_charging_power": round(max_kw, 6),
                           "min_charging_power": round(min_kw, 6), "max_discharging_power": 0.0,
                           "min_discharging_power": 0.0, "phase_connection": "L1"}}
    Path(schema_path).write_text(json.dumps(schema, indent=2, ensure_ascii=False), encoding="utf-8")
    return schema


def write_pilot(dataset_dir: Path, audit_dir: Path, pilot: dict = None) -> dict:
    """Write the pilot charger files and schema entries; return the audit record."""
    pilot = pilot or load_pilot_config()
    for path in Path(dataset_dir).glob("charger_*.csv"):
        path.unlink()
    config, rows = build_charger_config(return_summary=True, pilot=pilot)
    sessions = {}
    for bid, chargers in config.items():
        for i, _ in enumerate(chargers, start=1):
            frame = generate_depot_charger_csv(pilot, i)
            frame.to_csv(Path(dataset_dir)/f"charger_{bid}_{i}.csv", index=False)
            sessions[f"charger_{bid}_{i}"] = _session_start_count(frame["electric_vehicle_charger_state"])
    update_schema_pilot(Path(dataset_dir)/"schema.json", pilot)
    min_kw, max_kw = pilot_charger_power_kw(pilot)
    audit = {"rule": "zero EV and zero chargers except the B01 pilot", "pilot": pilot,
             "charger_power_kw": {"min": min_kw, "max": max_kw},
             "daily_energy_kwh_per_vehicle": pilot_daily_energy_kwh(pilot), "sessions": sessions,
             "buildings": {str(r["B"]): {"building_type": r["type"], "chargers": r["total_chargers"],
                                         "vehicles": r["electric_vehicle_pool_count"]} for r in rows}}
    Path(audit_dir).mkdir(parents=True, exist_ok=True)
    (Path(audit_dir)/"ev_pilot.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False, default=str),
                                                 encoding="utf-8")
    return audit


def _format_summary_table(rows):
    lines = []
    W = 100
    hdr = (f"{'B':>3} {'Edificio':<24} {'Tipo':<18} {'EV_ML':>6} {'EV_MT':>6} {'EV_CV':>5}"
           f" | {'ML':>4} {'MT':>4} {'CV':>4} {'Tomas':>5} {'Eq':>3} {'kW':>7} {'Est%':>5} {'R':>1}")
    lines.append("=" * W)
    lines.append("DIMENSIONAMIENTO CARGADORES IQUITOS (escenario por edificio, tipo y concurrencia)")
    lines.append(
        "  ML=Moto_Lineal "
        f"{EV_SPEC['moto_lineal']['charger_kw']:.1f}kW | "
        "MT=Mototaxi "
        f"{EV_SPEC['mototaxi']['charger_kw']:.1f}kW | "
        "CV=Camioneta "
        f"{EV_SPEC['camioneta']['charger_kw']:.1f}kW | "
        "Eq=Modo3 doble toma | EV_* = flujos diarios de escenario por edificio"
    )
    lines.append("=" * W)
    lines.append(hdr)
    lines.append("-" * W)
    total_ch = 0
    for r in rows:
        total_ch += r['total_chargers']
        name  = r['name'][:24]
        flag  = '*' if r.get('remote') else ' '
        lines.append(
            f"{r['B']:>3} {name:<24} {r['type']:<18} {r['motos_daily']:>6} {r['mototaxis_daily']:>6} "
            f"{r['camionetas_daily']:>4} | {r['n_moto_stalls']:>4} {r['n_mototaxi_stalls']:>4} "
            f"{r['n_cam_stalls']:>4} {r['total_chargers']:>5} {r['mode3_physical_units']:>3} {r['total_kw']:>7.1f} "
            f"{r['ev_area_utilization_pct']:>4.0f}% {flag}"
        )
    lines.append("-" * W)
    total_units = sum(r['mode3_physical_units'] for r in rows)
    lines.append(f"  TOTAL: {total_ch} tomas controlables | {total_units} equipos fisicos modo 3 doble toma | * = remoto")
    lines.append("=" * W)
    return "\n".join(lines)


def write_ev_sizing_audit(summary_rows):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(summary_rows)
    if not df.empty:
        df = df[[
            'B', 'name', 'type', 'remote',
            'parking_area_m2', 'vehicle_predominant', 'ev_ready_share',
            'ev_area_budget_m2', 'ev_area_required_m2', 'ev_area_utilization_pct',
            'current_ev_fleet_assumption', 'sizing_policy',
            'motos_daily', 'mototaxis_daily', 'camionetas_daily',
            'raw_moto_stalls', 'raw_mototaxi_stalls', 'raw_cam_stalls',
            'moto_pe', 'mototaxi_pe', 'camioneta_pe',
            'moto_fc', 'mototaxi_fc', 'camioneta_fc',
            'moto_soc_charge_h', 'mototaxi_soc_charge_h', 'camioneta_soc_charge_h',
            'moto_ev_daily_scenario', 'mototaxi_ev_daily_scenario', 'camioneta_ev_daily_scenario',
            'moto_concurrent_charging', 'mototaxi_concurrent_charging', 'camioneta_concurrent_charging',
            'n_moto_stalls', 'n_mototaxi_stalls', 'n_cam_stalls',
            'total_chargers', 'ev_pool_size_per_charger', 'electric_vehicle_pool_count',
            'mode3_physical_units', 'mode3_socket_count',
            'mode3_spare_sockets', 'total_kw', 'parking_capped',
        ]]
    df.to_csv(EV_AUDIT_CSV, index=False)
    payload = {
        'method': {
            'arrival_model': 'PE + FC + SOC-based charge duration + Little Law by building and EV type',
            'current_context': IQUITOS_CURRENT_CONTEXT,
            'external_context_sources': EXTERNAL_CONTEXT_SOURCES,
            'citylearn_charger_unit': 'one charger_X_Y.csv equals one controllable Mode 3 socket/loadpoint',
            'sockets_per_physical_mode3_unit': MODE3_SOCKET_COUNT,
            'ev_pool_size_per_charger': EV_POOL_SIZE_PER_CHARGER,
            'demand_factors': {
                'PE': 'penetracion electrica del flujo vehicular que entra al escenario EV de tesis',
                'FC': 'factor de concurrencia aplicado al flujo EV de escenario dentro de la ventana critica',
                'charge_duration': 'calculada desde SOC requerido - SOC llegada, capacidad de bateria y potencia Mode 3',
                'base': SCENARIO_EV_FACTORS,
                'remote': REMOTE_SCENARIO_EV_FACTORS,
            },
            'ev_types': {
                key: {
                    'charger_kw': value['charger_kw'],
                    'battery_kwh': value['bat_kwh'],
                    'dwell_h': value['dwell_h'],
                    'soc_arrival_mean_pct': value['soc_arr_mu'],
                    'soc_required_mean_pct': value['soc_req_mu'],
                    'soc_charge_h': round(_charge_hours_from_soc(key), 3),
                }
                for key, value in EV_SPEC.items()
            },
            'parking_model': {
                'source': 'CityLearn/data/buildingcsv/building.csv',
                'stall_area_m2': PARKING_STALL_AREA_M2,
                'ev_ready_share_by_type': EV_READY_SHARE_BY_TYPE,
                'remote_ev_ready_bonus': REMOTE_EV_READY_BONUS,
                'max_ev_ready_share': MAX_EV_READY_SHARE,
            },
            'charger_hardware_model': {
                'external_review': 'external/evcc used as charger-control reference: loadpoint, min/max current, phases, OCPP/device templates. It is not a parking dimensioning engine.',
                'external_folder_review': {
                    'evcc': 'charger/loadpoint controller reference: AC current limits, phase handling, OCPP and device templates',
                    'MicroGrids': 'microgrid PV/BESS optimization reference, not EVSE parking or charger-count sizing',
                    'prosumpy': 'PV self-consumption and battery dispatch reference, not EVSE parking or charger-count sizing',
                    'HARL_MAAC_MARL_MATD3': 'MADRL/MARL algorithm backends, not DER or EVSE physical sizing engines',
                },
                'web_review': 'Mode 3 is AC charging through dedicated EVSE/socket with control/protection. Public charging references distinguish station/equipment from recharging points/connectors; CityLearn therefore models each controllable socket/loadpoint.',
                'citylearn_mapping': 'one schema charger = one controllable socket/loadpoint; two sockets are grouped by physical_charger_id metadata',
                'mode': 'IEC_61851_Mode_3_AC',
                'connector_standard': MODE3_CONNECTOR_STANDARD,
                'sockets_per_physical_unit': MODE3_SOCKET_COUNT,
                'voltage_v': MODE3_VOLTAGE_V,
                'min_current_a': MODE3_MIN_CURRENT_A,
                'min_power_kw': MODE3_MIN_POWER_KW,
                'phase_assignment': 'greedy balance across L1/L2/L3 by outlet nominal power',
            },
        },
        'rows': summary_rows,
    }
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    EV_AUDIT_JSON.write_text(text, encoding='utf-8')
    EV_DATASET_LOG.write_text(text, encoding='utf-8')
    EV_AUDIT_MD.parent.mkdir(parents=True, exist_ok=True)
    EV_AUDIT_MD.write_text(_build_ev_audit_markdown(summary_rows), encoding='utf-8')
    log.info("  Auditoria EV escrita: %s", EV_AUDIT_CSV)
    log.info("  Log EV dataset escrito: %s", EV_DATASET_LOG)
    log.info("  Informe EV escrito: %s", EV_AUDIT_MD)


def _build_ev_audit_markdown(summary_rows):
    total_outlets = sum(int(row['total_chargers']) for row in summary_rows)
    total_units = sum(int(row['mode3_physical_units']) for row in summary_rows)
    total_spares = sum(int(row['mode3_spare_sockets']) for row in summary_rows)
    total_ev_pool = sum(int(row.get('electric_vehicle_pool_count', 0)) for row in summary_rows)
    total_kw = sum(float(row['total_kw']) for row in summary_rows)
    capped_count = sum(1 for row in summary_rows if row['parking_capped'])

    lines = [
        "# Informe de auditoria EV - Iquitos CityLearn V3",
        "",
        "## Resultado ejecutivo",
        "",
        "El dataset queda dimensionado como escenario EV de tesis para Iquitos por edificio, tipo de vehiculo y concurrencia. En CityLearn cada `charger_X_Y` representa una toma o loadpoint controlable Mode 3; el equipo fisico real agrupa dos tomas simultaneas mediante `physical_charger_id` y `socket_count_per_physical_unit = 2`. Los EV no son 1:1 con tomas: cada toma usa un pool de vehiculos para que cada sesion cargue segun `estimated_soc_arrival` y `required_soc_departure`.",
        "",
        f"- Tomas controlables CityLearn: {total_outlets}",
        f"- Equipos fisicos modo 3 de dos tomas: {total_units}",
        f"- Tomas de reserva por equipos con una toma libre: {total_spares}",
        f"- EVs simulados en pool: {total_ev_pool}",
        f"- Potencia EV nominal total: {total_kw:.1f} kW",
        f"- Edificios recortados por limite de estacionamiento: {capped_count}",
        "",
        "## Contexto externo usado",
        "",
        "La actualizacion no interpreta el marco normativo peruano como evidencia de una flota electrica historica medida en Iquitos. El Decreto Supremo 036-2023-EM se usa como marco habilitante de infraestructura; la estadistica MTC de parque vehicular se usa como fuente oficial de contexto; y el listado publico Electromaps Peru se usa como contraste de infraestructura visible. El dataset modela un escenario EV reproducible para entrenamiento, no un censo de EV actuales.",
        "",
        "| Fuente | Uso en el modelo | URL |",
        "|---|---|---|",
        "| MINEM DS 036-2023-EM | Marco regulatorio de infraestructura de carga | https://www.gob.pe/institucion/minem/normas-legales/5325447-036-2023-em |",
        "| MTC parque vehicular | Contexto oficial de movilidad terrestre | https://www.gob.pe/institucion/mtc/informes-publicaciones/344892-estadistica-servicios-de-transporte-terrestre-por-carretera-parque-automotor |",
        "| Electromaps Peru | Contraste publico de puntos de carga visibles | https://www.electromaps.com/es/puntos-carga/peru |",
        "| EAFO Recharging Systems | Diferencia estacion/punto/conector de recarga | https://alternative-fuels-observatory.ec.europa.eu/general-information/recharging-systems |",
        "| EMSD EV charging facilities | Guia publica de modos de carga EV y Mode 3 con EVSE dedicado | https://www.emsd.gov.hk/filemanager/en/content_444/Guidelines_for_EV_charging_facilities.pdf |",
        "",
        "## Revision web de cargadores Mode 3",
        "",
        "La revision tecnica confirma que Mode 3 corresponde a carga AC por EVSE dedicado con control y protecciones, no a una relacion fija un cargador-un vehiculo durante todo el horizonte. Las referencias publicas de infraestructura separan estacion/equipo fisico, punto de recarga y conector/toma. Por eso el dataset modela `charger_X_Y` como toma/loadpoint controlable; un equipo fisico Mode 3 agrupa dos tomas simultaneas, y cada toma atiende sesiones de EV segun SOC de llegada y SOC requerido.",
        "",
        "## Revision de `external/evcc` y carpeta `external`",
        "",
        "Se reviso `external/evcc` como referencia tecnica de control de carga, no como motor de dimensionamiento de parqueo. EVCC modela loadpoints AC, corriente minima/maxima, fases, OCPP y plantillas de equipos, pero no calcula el numero de cargadores por edificio. Por eso el dimensionamiento vigente usa una politica local de escenario por tipo de edificio, concurrencia y area disponible, sin asumir demanda EV historica medida.",
        "",
        "Tambien se reviso la estructura restante de `external/`: `MicroGrids` y `prosumpy` son referencias de optimizacion/dispatch PV+BESS; `HARL`, `MAAC`, `MARL`, `MARLlib`, `MATD3implementation` y `off-policy` son backends de aprendizaje. Ninguno contiene un modelo local de dimensionamiento de cargadores por motos, mototaxis, camionetas, parqueo y afluencia de Iquitos, por lo que no se usan directamente para calcular las tomas EV.",
        "",
        "Parametros adoptados desde la logica de control tipo EVCC/IEC:",
        "",
        "- Modo de carga: IEC 61851 modo 3 AC",
        f"- Conector/toma: {MODE3_CONNECTOR_STANDARD}",
        f"- Tension nominal monofasica: {MODE3_VOLTAGE_V} V",
        f"- Corriente minima por toma: {MODE3_MIN_CURRENT_A} A",
        f"- Potencia minima de control por toma: {MODE3_MIN_POWER_KW:.2f} kW",
        "- Balance de fases: asignacion L1/L2/L3 por potencia nominal de cada toma",
        "- V2G: habilitado solo para camionetas institucionales/logisticas (`max_discharging_power = 7.4 kW`); motos y mototaxis quedan solo carga.",
        "",
        "## Metodo de dimensionamiento",
        "",
        "El numero de tomas por edificio se calcula con PE + FC + duracion de carga por SOC + Ley de Little:",
        "",
        "- `N_EV_dia = flujo_vehicular_diario * PE`.",
        "- `t_carga_SOC = ((SOC_requerido - SOC_llegada) * bateria_kWh) / (potencia_toma_kW * eficiencia)`.",
        "- `N_concurrente = N_EV_dia * FC * min(t_carga_SOC, horario_operativo) / horario_operativo`.",
        "- `tomas = ceil(N_concurrente / utilizacion_objetivo)` por tipo EV.",
        "- Cada edificio se calcula por moto lineal, mototaxi y camioneta; luego se limita por area EV-ready.",
        "",
        "Luego se valida que el area EV-ready no exceda el estacionamiento disponible del edificio. Cada equipo fisico Mode 3 contiene 2 tomas, pero el dimensionamiento CityLearn se mantiene por toma porque ambas pueden cargar simultaneamente.",
        "",
        "## Factores PE/FC usados",
        "",
        "| Tipo EV | PE base | FC base | PE remoto | FC remoto | t_carga_SOC |",
        "|---|---:|---:|---:|---:|---:|",
        f"| Moto lineal electrica | {SCENARIO_EV_FACTORS['moto_lineal']['pe']:.3f} | {SCENARIO_EV_FACTORS['moto_lineal']['fc']:.3f} | {REMOTE_SCENARIO_EV_FACTORS['moto_lineal']['pe']:.3f} | {REMOTE_SCENARIO_EV_FACTORS['moto_lineal']['fc']:.3f} | {_charge_hours_from_soc('moto_lineal'):.2f} h |",
        f"| Mototaxi electrica | {SCENARIO_EV_FACTORS['mototaxi']['pe']:.3f} | {SCENARIO_EV_FACTORS['mototaxi']['fc']:.3f} | {REMOTE_SCENARIO_EV_FACTORS['mototaxi']['pe']:.3f} | {REMOTE_SCENARIO_EV_FACTORS['mototaxi']['fc']:.3f} | {_charge_hours_from_soc('mototaxi'):.2f} h |",
        f"| Camioneta electrica | {SCENARIO_EV_FACTORS['camioneta']['pe']:.3f} | {SCENARIO_EV_FACTORS['camioneta']['fc']:.3f} | {REMOTE_SCENARIO_EV_FACTORS['camioneta']['pe']:.3f} | {REMOTE_SCENARIO_EV_FACTORS['camioneta']['fc']:.3f} | {_charge_hours_from_soc('camioneta'):.2f} h |",
        "",
        "## Tipos EV usados",
        "",
        "| Tipo EV | Potencia toma | Potencia descarga V2G | Bateria | Uso local |",
        "|---|---:|---:|---:|---|",
        f"| Moto lineal electrica | {EV_SPEC['moto_lineal']['charger_kw']:.1f} kW | {_max_discharging_power_kw('moto_lineal', EV_SPEC['moto_lineal']['charger_kw']):.1f} kW | {EV_SPEC['moto_lineal']['bat_kwh']:.1f} kWh | Escenario EV por flujo de motos del edificio |",
        f"| Mototaxi electrica | {EV_SPEC['mototaxi']['charger_kw']:.1f} kW | {_max_discharging_power_kw('mototaxi', EV_SPEC['mototaxi']['charger_kw']):.1f} kW | {EV_SPEC['mototaxi']['bat_kwh']:.1f} kWh | Escenario EV por flujo de mototaxis/motokars |",
        f"| Camioneta electrica V2G | {EV_SPEC['camioneta']['charger_kw']:.1f} kW | {_max_discharging_power_kw('camioneta', EV_SPEC['camioneta']['charger_kw']):.1f} kW | {EV_SPEC['camioneta']['bat_kwh']:.1f} kWh | Escenario EV institucional/logistico con control bidireccional |",
        "",
        "## Dimensionamiento final por edificio",
        "",
        "| ID | Edificio | Tipo | Estac. m2 | Politica | ML | MT | CV | Tomas | Equipos modo 3 | Reserva | kW | Uso EV-ready | Recorte |",
        "|---|---|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    for row in summary_rows:
        capped = "si" if row['parking_capped'] else "no"
        lines.append(
            f"| B{int(row['B']):02d} | {row['name']} | {row['type']} | "
            f"{float(row['parking_area_m2']):.0f} | {row['sizing_policy']} | "
            f"{int(row['n_moto_stalls'])} | {int(row['n_mototaxi_stalls'])} | {int(row['n_cam_stalls'])} | "
            f"{int(row['total_chargers'])} | {int(row['mode3_physical_units'])} | {int(row['mode3_spare_sockets'])} | "
            f"{float(row['total_kw']):.1f} | {float(row['ev_area_utilization_pct']):.1f}% | {capped} |"
        )

    lines.extend([
        "",
        "## Archivos modificados para entrenamiento",
        "",
        "- `CityLearn/data/datasets/citylearn_iquitos_2023_2025/schema.json`: cargadores modo 3, dos tomas por equipo fisico, balance de fases y metadatos de hardware.",
        "- `CityLearn/data/datasets/citylearn_iquitos_2023_2025/charger_*.csv`: perfiles horarios de conexion, salida, SOC requerido y llegada estimada.",
        "- `CityLearn/data/datasets/citylearn_iquitos_2023_2025/ev_charger_sizing_log.json`: log reproducible dentro del dataset.",
        "- `outputs/dataset_audit/ev_charger_sizing_audit.csv`: tabla auditable del calculo.",
        "- `outputs/dataset_audit/ev_charger_sizing_audit.json`: parametros y resultados completos del modelo.",
        "",
        "## Criterio de control MADRL",
        "",
        "Cada edificio conserva sus tomas como recursos controlables dentro del entorno CityLearn. A nivel global, el algoritmo MADRL aprende politicas coordinadas para reducir costo, picos, emisiones y uso ineficiente de energia. A nivel de edificio, el agente decide acciones sobre bateria, carga flexible y cargadores EV observando demanda, PV, estado de carga, precio, emisiones y disponibilidad local. Las tomas EV no se dimensionan como cargas fijas: quedan expuestas como loadpoints controlables para que el entrenamiento pueda desplazar carga dentro de las restricciones de llegada, salida y SOC requerido.",
        "",
        "## Validacion esperada",
        "",
        "Antes de entrenar debe verificarse que el schema cargue con `CityLearnEnv`, que existan todos los CSV de cargadores, que cada CSV tenga 26 304 filas y que cada cargador tenga `charger_type = 3`, fase L1/L2/L3 y metadatos modo 3.",
        "",
    ])
    return "\n".join(lines)

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 7 — Actualización del schema.json
# ══════════════════════════════════════════════════════════════════════════════

def update_schema(charger_config, schema_path):
    with open(schema_path) as f:
        schema = json.load(f)

    # CityLearn v3 requires every electric_vehicle_id in charger CSVs to exist
    # here. Chargers are the limited infrastructure; EVs are a rotating pool
    # per socket so each session can use its own SOC arrival/required target.
    schema['electric_vehicles_def'] = {
        ev_id: _ev_definition(ev_type)
        for bid, ev_list in charger_config.items()
        for idx, ev_type in enumerate(ev_list, start=1)
        for ev_id in _charger_ev_pool_ids(bid, idx, ev_type)
    }

    # Actualizar cargadores por edificio
    buildings = schema['buildings']
    for bid, ev_list in charger_config.items():
        bkey = f'Building_{bid}'
        if bkey not in buildings:
            continue

        new_chargers = {}
        phase_assignments, phase_totals = _phase_assignments(ev_list)
        for idx, ev_type in enumerate(ev_list, start=1):
            cname = f'charger_{bid}_{idx}'
            spec  = EV_SPEC[ev_type]
            kw    = spec['charger_kw']
            max_discharge_kw = _max_discharging_power_kw(ev_type, kw)
            physical_idx = math.ceil(idx / MODE3_SOCKET_COUNT)
            outlet_idx = 1 if idx % MODE3_SOCKET_COUNT == 1 else 2
            physical_id = f'mode3_B{bid:02d}_{physical_idx:02d}'
            phase_connection = phase_assignments[idx - 1]
            new_chargers[cname] = {
                'type': 'citylearn.electric_vehicle_charger.Charger',
                'charger_simulation': f'{cname}.csv',
                'autosize': False,
                'hardware': {
                    'charging_mode': 'IEC_61851_Mode_3_AC',
                    'equipment_type': MODE3_EQUIPMENT_LABEL,
                    'connector_standard': MODE3_CONNECTOR_STANDARD,
                    'physical_charger_id': physical_id,
                    'socket_count_per_physical_unit': MODE3_SOCKET_COUNT,
                    'outlet_index': outlet_idx,
                    'ev_type': ev_type,
                    'electric_vehicle_pool_prefix': _charger_ev_id(bid, idx, ev_type),
                    'electric_vehicle_pool_size': EV_POOL_SIZE_PER_CHARGER,
                    'electric_vehicle_id': _charger_ev_pool_id(bid, idx, ev_type, 1),
                    'phase_connection': phase_connection,
                    'voltage_v': MODE3_VOLTAGE_V,
                    'min_current_a': MODE3_MIN_CURRENT_A,
                    'nominal_current_a': round(kw * 1000.0 / MODE3_VOLTAGE_V, 2),
                    'v2g_capable': _is_v2g_ev_type(ev_type),
                    'power_flow_direction': 'bidirectional_v2g' if _is_v2g_ev_type(ev_type) else 'charge_only',
                    'v2g_max_export_power_kw': round(max_discharge_kw, 3),
                },
                'attributes': {
                    'nominal_power':         kw,
                    'efficiency':            0.95,
                    'charger_type':          3,
                    'max_charging_power':    kw,
                    'min_charging_power':    min(kw, MODE3_MIN_POWER_KW),
                    'max_discharging_power': max_discharge_kw,
                    'min_discharging_power': 0.0,
                    'phase_connection':      phase_connection,
                }
            }
        buildings[bkey]['chargers'] = new_chargers
        buildings[bkey]['electrical_service'] = {
            'mode': 'three_phase',
            'default_split': 'balanced',
            'ev_charger_phase_nominal_power_kw': {k: round(v, 3) for k, v in phase_totals.items()},
            'observations': {
                'headroom': False,
                'headroom_export': False,
                'violation': False,
                'phase_encoding': False,
            },
        }

    with open(schema_path, 'w', encoding='utf-8') as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)

    log.info("  schema.json actualizado: %d EV defs Iquitos + %d cargadores",
             len(schema['electric_vehicles_def']), sum(len(v) for v in charger_config.values()))


def clean_existing_charger_csvs():
    """Remove stale charger CSVs before writing the current Iquitos sizing."""
    removed = 0
    for path in BASE.glob('charger_*.csv'):
        path.unlink()
        removed += 1
    if removed:
        log.info("  charger_*.csv obsoletos eliminados antes de regenerar: %d", removed)

# ══════════════════════════════════════════════════════════════════════════════
# SECCIÓN 8 — Pipeline principal
# ══════════════════════════════════════════════════════════════════════════════

def main():
    """Write the canonical EV design (B01 pilot only) into the configured dataset."""
    audit = write_pilot(BASE, OUT_DIR)
    log.info("EV pilot: %s", json.dumps(audit["buildings"]["1"]))
    return audit


if __name__ == '__main__':
    main()
