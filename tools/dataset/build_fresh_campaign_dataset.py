# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-9: PV with pvlib SAPM, roof area x 0.63 and PV/load <= 1.0 (the PV/load bound: v5 only since D-V6-73)
#   D-V6-73: v6 PV sized by the roof (modules on covered area x 0.63), LP kept as an audit, gate pv_roof_sized
#   D-V6-76: no building type; each building's schedule is inferred from its own bills (gate
#            schedule_reproduces_bill, audit/building_operation.json), one occupancy density, one COP, 24 C
#   D-V6-81: a bill fit that fails with no public source passes only as a limitation the owner declared per building
"""Build the dataset of a fresh campaign from primary sources only (T2).

Writes everything under data/campaigns/<storage_alias>/:
  raw/       copies of the approved bills and inventory, new weather and FX downloads
  dataset/   CityLearn files (Building_X.csv, chargers, weather, pricing, schema.json)
  audit/     calibration and DER sizing audit files
  provenance.json, quality_flags.csv, dataset_build_manifest.json, dataset_acceptance.json

Nothing is read from the prior hourly dataset, outputs/ or .cache/. Differences
from the earlier generation chain, each a defect for a fresh campaign:
  - weather: NASA POWER requested in UTC and converted to America/Lima for each
    observed year (the earlier request was UTC indexed as local time, 5 h shift,
    and the PV step used a repeated typical year);
  - monthly targets: missing months completed without crossing years
    (uc3m.application.dataset.construction); B_01.csv is project-generated and
    is not used as a measurement;
  - prices: billed amounts are in PEN and are converted to USD with the official
    annual rate of the World Bank (PA.NUS.FCRF), never relabelled.

Campaign v2 realism design (owner decisions 2026-11-01), amended by SPEC-016 D-V6-76
(owner 2026-12-05): no building type; one operation registry for every module
(configs/dataset/building_operation.yaml: each building's own schedule, inferred
from its own bills and refit here on the raw bills); heat pumps
calibrated with CityLearn's own COP and frozen in the schema; controlled machines
inside the bills; TOU blocks scaled to the printed total; one constant carbon
factor; rooftop PV and BESS sized by the MicroGrids LP on pvlib AC per kWp (all
buildings grid-connected, export credited at the purchase price, no curtailment);
EV only as a 2-motorcycle pilot at B01 (v5; v6 writes the EV fleet of SPEC-016
D-V6-45 in every building); bills closed against a no-control CityLearn simulation
of the train split.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
for path in (ROOT, TOOLS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import requests  # noqa: E402
import yaml  # noqa: E402

from uc3m.application.dataset import construction as cn  # noqa: E402
from uc3m.application.dataset import provenance as pv  # noqa: E402
from uc3m.application.dataset import tariff_crosscheck as tc  # noqa: E402
from uc3m.application.dataset import weather_correction as wc  # noqa: E402
from uc3m.application.dataset import operation as op  # noqa: E402   SPEC-016 D-V6-76
from uc3m.application.dataset.holidays import load_holiday_config, site_holidays  # noqa: E402
from uc3m.application.dataset.site import load_default_site, site_buildings  # noqa: E402
from site_time import hourly_index  # noqa: E402
import building_ids as bi  # noqa: E402   SPEC-016 D-V6-74
from uc3m.application.training.preflight import hash_files  # noqa: E402

BUSBAR_CSV = ROOT/'data/tariffs/osinergmin/busbar_electro_oriente.csv'
# SPEC-017 FR-017.2: years, place and building set come from the site configuration and its building registry.
SITE = load_default_site()
YEARS = SITE.years
BUILDINGS = site_buildings(yaml.safe_load((ROOT/SITE.files['building_operation']).read_text(encoding='utf-8')))
LAT, LON, TZ = SITE.latitude, SITE.longitude, SITE.time_zone_name
NASA_PARAMETERS = 'T2M,RH2M,ALLSKY_SFC_SW_DWN,ALLSKY_SFC_SW_DIFF,ALLSKY_SFC_SW_DNI,WS10M'
NASA_URL = ('https://power.larc.nasa.gov/api/temporal/hourly/point?parameters={p}&community=RE'
            '&longitude={lon}&latitude={lat}&start={start}&end={end}&format=JSON&time-standard=UTC')
FX_URL = 'https://api.worldbank.org/v2/country/PER/indicator/PA.NUS.FCRF?format=json&date={first}:{last}'
NASA_FILL = -999.0
MAX_FILLED_GAP_HOURS = 3
BUILDINGCSV = ROOT/'CityLearn/data/buildingcsv'
MICROGRIDS = ROOT/'external/MicroGrids/MicroGrids'
GENERATED_BILLS = {1: 'tools/dataset/generate_b01_billing.py'}
# B01 primary source: measured monthly energy in the study workbook (sheet 8.ELOR).
REPORT_SOURCE = ROOT/'docs/thesis/resultados_preliminares.xlsx'
# D-V6-58: the bills of B11 are supply 0104005T; the same sheet book names 0104007T for the same hospital.
SECOND_SUPPLIES = {11: ('6.H.REGIONAL', '0104007T')}
REPORT_SHEET = '8.ELOR'
# Owner decision 2026-11-01: B01 has no 2023 measurement and same-year Office
# peers do not represent a utility plant; 2023 follows the original B01 method
# (2024 measured monthly profile x 0.98) and is flagged as declared leakage.
DECLARED_BACKCASTS = {b: rule for b, rule in
                      {1: cn.DeclaredBackcast(year=2023, from_year=2024, scale=0.98,
                                              reason='original tools/dataset/generate_b01_billing.py method')}.items()
                      if b in BUILDINGS}   # D-V6-62: only for a building of the site
BILLING_CURRENCY = 'PEN'  # Peruvian distributor bills (Electro Oriente, MT3)
PEAK_TO_OFFPEAK_RATIO_ASSUMPTION = 0.38/0.26


def _rel(path: Path) -> str:
    return Path(path).resolve().relative_to(ROOT).as_posix()


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding='utf-8')


# ── raw sources ──────────────────────────────────────────────────────────────

def stage_billing(raw_dir: Path):
    target = raw_dir/'buildingcsv'
    target.mkdir(parents=True)
    entries = []
    for building in BUILDINGS:
        source = BUILDINGCSV/f'B_{building:02d}.csv'
        copy = target/source.name
        shutil.copyfile(source, copy)
        generated = GENERATED_BILLS.get(building)
        entries.append({'path': _rel(copy), 'source_type': 'project_generated_billing' if generated else 'measured_billing',
                        'generated_by': generated, 'source_uri': _rel(source), 'obtained_at': 'repository copy',
                        'available_at': 'monthly, after each billing period',
                        'license_or_access_note': 'owner-provided distributor bills',
                        'notes': f'billed amounts in {BILLING_CURRENCY}'})
    report = raw_dir/'thesis'/REPORT_SOURCE.name
    report.parent.mkdir(parents=True)
    shutil.copyfile(REPORT_SOURCE, report)
    entries.append({'path': _rel(report), 'source_type': 'measured_report_table', 'source_uri': _rel(REPORT_SOURCE),
                    'obtained_at': 'repository copy', 'available_at': 'monthly',
                    'license_or_access_note': 'owner-provided study workbook',
                    'notes': f'sheet {REPORT_SHEET}: B01 monthly active energy EA [kWh], 2024-01..2025-10, no TOU split'
                             + ('' if 1 in BUILDINGS else
                                '; B01 is not in this site (SPEC-016 D-V6-62): this sheet is copied as a raw source, not used')})
    inventory = target/'building.csv'
    shutil.copyfile(BUILDINGCSV/'building.csv', inventory)
    entries.append({'path': _rel(inventory), 'source_type': 'building_inventory', 'source_uri': _rel(BUILDINGCSV/'building.csv'),
                    'obtained_at': 'repository copy', 'available_at': 'static',
                    'license_or_access_note': 'owner-provided inventory'})
    return entries


def _nasa_year(year: int, raw_dir: Path):
    url = NASA_URL.format(p=NASA_PARAMETERS, lon=LON, lat=LAT, start=f'{year}0101', end=f'{year+1}0101')
    response = requests.get(url, timeout=300)
    response.raise_for_status()
    path = raw_dir/'weather'/f'nasa_power_{year}_utc.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    parameters = response.json()['properties']['parameter']
    keys = list(parameters['T2M'].keys())
    if any(set(parameters[name]) != set(keys) for name in parameters):
        raise ValueError(f'NASA POWER {year}: parameters do not cover the same hours')
    stamps = pd.to_datetime(keys, format='%Y%m%d%H', utc=True)
    frame = pd.DataFrame({name: [parameters[name][key] for key in keys] for name in parameters}, index=stamps)
    local = frame.tz_convert(TZ)
    local = local[local.index.year == year]
    expected = hourly_index((year,), TZ)
    if not local.index.equals(expected):
        raise ValueError(f'NASA POWER {year}: local hourly index is not complete')
    gaps = {}
    for column in local.columns:
        missing = local[column] <= NASA_FILL + 1e-9
        if missing.any():
            runs = (missing != missing.shift()).cumsum()[missing].value_counts()
            if runs.max() > MAX_FILLED_GAP_HOURS:
                raise ValueError(f'NASA POWER {year} {column}: gap of {runs.max()} h exceeds {MAX_FILLED_GAP_HOURS} h')
            local.loc[missing, column] = np.nan
            local[column] = local[column].interpolate(limit_direction='both')
            gaps[column] = int(missing.sum())
    weather = pd.DataFrame({'GHI': local['ALLSKY_SFC_SW_DWN'].clip(lower=0), 'DHI': local['ALLSKY_SFC_SW_DIFF'].clip(lower=0),
                            'DNI': local['ALLSKY_SFC_SW_DNI'].clip(lower=0), 'T2M': local['T2M'],
                            'RH2M': local['RH2M'], 'WS': local['WS10M'].clip(lower=0)}, index=expected)
    weather.to_parquet(raw_dir/'weather'/f'{year}.parquet')
    entry = {'path': _rel(path), 'source_type': 'weather_reanalysis', 'source_uri': url,
             'obtained_at': datetime.now(timezone.utc).isoformat(), 'available_at': 'observed hour (reanalysis)',
             'license_or_access_note': 'NASA POWER, public; https://power.larc.nasa.gov',
             'notes': f'UTC converted to {TZ}; filled hours (<= {MAX_FILLED_GAP_HOURS} h gaps): {gaps}'}
    return weather, entry, gaps


def stage_weather(raw_dir: Path):
    frames, entries, gaps = {}, [], {}
    table = wc.load_table() if wc.TABLE.is_file() else None
    for year in YEARS:
        frames[year], entry, gaps[year] = _nasa_year(year, raw_dir)
        if table is not None:   # D-V6-59: the open station record of Iquitos corrects the daily cycle
            frames[year] = wc.correct_weather(frames[year], table['deltas_c_month_hour'])
            entry['notes'] = f"{entry.get('notes', '')} Corrected by month and hour with {table['source']}.".strip()
        entries.append(entry)
    return frames, entries, gaps


def stage_exchange_rate(raw_dir: Path, fx_from: Path = None):
    fx_url = FX_URL.format(first=min(YEARS), last=max(YEARS))
    path = raw_dir/'fx'/'worldbank_pa_nus_fcrf_per.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    if fx_from is not None:
        # Owner 2026-12-03: when the World Bank API stalls, reuse the official response an earlier build downloaded
        # from the same URL (copied byte for byte, its own sha256 and origin recorded); never a typed value.
        content = Path(fx_from).read_bytes()
        payload = json.loads(content)
        if not (isinstance(payload, list) and len(payload) == 2
                and all(row['indicator']['id'] == 'PA.NUS.FCRF' and row['countryiso3code'] == 'PER'
                        for row in payload[1])):
            raise ValueError(f'{fx_from} is not a World Bank PA.NUS.FCRF response for Peru')
        path.write_bytes(content)
        rates = {int(row['date']): float(row['value']) for row in payload[1] if row['value'] is not None}
        missing = [y for y in YEARS if y not in rates]
        if missing:
            raise ValueError(f'official PEN/USD rate missing for {missing}')
        import hashlib
        entry = {'path': _rel(path), 'source_type': 'official_statistic', 'source_uri': fx_url,
                 'obtained_at': datetime.fromtimestamp(Path(fx_from).stat().st_mtime, timezone.utc).isoformat(),
                 'available_at': 'annual average', 'license_or_access_note': 'World Bank WDI, CC BY 4.0',
                 'notes': (f'PA.NUS.FCRF official exchange rate, PEN per USD, period average. Copied from {_rel(Path(fx_from))} '
                           f'(sha256 {hashlib.sha256(content).hexdigest()}, World Bank lastupdated '
                           f"{payload[0].get('lastupdated')}), downloaded from the same URL by an earlier build; "
                           'the API did not answer on 2026-12-03.')}
        return {y: rates[y] for y in YEARS}, entry
    # The World Bank API sometimes stalls (2026-12-03: two read timeouts of 120 s); retry the same request a few
    # times before failing. The rates still come only from the official source.
    for attempt in range(1, 6):
        try:
            response = requests.get(fx_url, timeout=120)
            response.raise_for_status()
            break
        except (requests.Timeout, requests.ConnectionError) as error:
            if attempt == 5:
                raise
            print(f'World Bank exchange rate: attempt {attempt} failed ({type(error).__name__}); '
                  f'retrying in {30*attempt} s', flush=True)
            time.sleep(30*attempt)
    path = raw_dir/'fx'/'worldbank_pa_nus_fcrf_per.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(response.content)
    rates = {int(row['date']): float(row['value']) for row in response.json()[1] if row['value'] is not None}
    missing = [y for y in YEARS if y not in rates]
    if missing:
        raise ValueError(f'official PEN/USD rate missing for {missing}')
    entry = {'path': _rel(path), 'source_type': 'official_statistic', 'source_uri': fx_url,
             'obtained_at': datetime.now(timezone.utc).isoformat(), 'available_at': 'annual average',
             'license_or_access_note': 'World Bank WDI, CC BY 4.0',
             'notes': 'PA.NUS.FCRF official exchange rate, PEN per USD, period average'}
    return {y: rates[y] for y in YEARS}, entry


# ── monthly targets ──────────────────────────────────────────────────────────

def read_inventory(raw_dir: Path):
    """Floor area from building.csv; no use type is read (SPEC-016 D-V6-76)."""
    frame = pd.read_csv(raw_dir/'buildingcsv'/'building.csv')
    # D-V6-62: building.csv lists every surveyed building; the site keeps only those of its registry.
    return {int(str(row.ID_Edificio).split('_')[1]): {'area_m2': float(row.Area_Techada_m2)}
            for row in frame.itertuples(index=False) if int(str(row.ID_Edificio).split('_')[1]) in BUILDINGS}


def read_tariffs(raw_dir: Path):
    tariffs = {}
    for building in BUILDINGS:
        if building in GENERATED_BILLS:
            continue
        # Column located by header (B_09 has a spare column) and ties broken by name, so
        # the label never depends on hash-randomized set ordering.
        lines = cn._read_text(raw_dir/'buildingcsv'/f'B_{building:02d}.csv').splitlines()
        header = [cn._key(h) for h in lines[0].split(';')]
        at = header.index('tarifa')
        values = [line.split(';')[at].strip() for line in lines[1:]
                  if line.count(';') >= at and line.split(';')[at].strip()]
        tariffs[building] = min(sorted(set(values)), key=lambda v: -values.count(v)) if values else 'MT3'
    return tariffs


def monthly_targets(raw_dir: Path):
    records = []
    for building in BUILDINGS:
        if building in GENERATED_BILLS:
            continue
        rows = cn.parse_billing_csv(raw_dir/'buildingcsv'/f'B_{building:02d}.csv', building,
                                    scale_tou_to_printed_total=True)
        records.extend(r for r in rows if r.year in YEARS)
    inventory = read_inventory(raw_dir)
    sheet = pd.read_excel(raw_dir/'thesis'/REPORT_SOURCE.name, sheet_name=REPORT_SHEET, header=None)
    report_rows = [(int(row[1]), int(row[2]), float(row[3])) for row in sheet.itertuples(index=False, name=None)
                   if str(row[0]).strip() == 'CONSUMOS ELOR' and int(row[1]) in YEARS]
    if 1 in BUILDINGS:   # D-V6-62: the B01 energy of sheet 8.ELOR only when B01 is in the site
        records.extend(cn.energy_only_records(1, report_rows, records, inventory,
                                              source_label=f'resultados_preliminares:{REPORT_SHEET}'))
    targets = cn.complete_monthly_targets(records, inventory, years=YEARS, buildings=BUILDINGS,
                                          declared_backcasts=DECLARED_BACKCASTS)
    for building, (sheet_name, code) in SECOND_SUPPLIES.items():
        if building not in BUILDINGS:   # D-V6-62: B11 and its projected second supply are out of the site
            continue
        targets = cn.add_second_supply(targets, building, second_supply_rows(raw_dir, sheet_name, code),
                                       source_label=f'resultados_preliminares:{sheet_name}')
    # The bills keep describing their own supply: records still validate tariffs against what was billed.
    return records, targets


def second_supply_rows(raw_dir: Path, sheet_name: str, code: str):
    """(year, month) -> (kWh, kW) of a supply of a building, from the sheet that names it by its code."""
    sheet = pd.read_excel(raw_dir/'thesis'/REPORT_SOURCE.name, sheet_name=sheet_name, header=None)
    rows = {}
    for row in sheet.itertuples(index=False, name=None):
        if code in str(row[0]) and int(row[1]) in YEARS:
            rows[(int(row[1]), int(row[2]))] = (float(row[3]), float(row[4]))
    if not rows:
        raise ValueError(f'{sheet_name}: no rows of supply {code}')
    return rows


def measurements_frame(targets, tariffs, raw_dir: Path, fx):
    """Calibration input; billed amounts are converted to USD so no PEN value is relabelled."""
    rows = []
    for t in targets:
        rows.append({'building_id': t.building_id, 'year': t.year, 'month': t.month,
                     'source_name': f'Building_{t.building_id}', 'energia_punta_kwh': t.peak_kwh,
                     'energia_fuera_punta_kwh': t.offpeak_kwh, 'energia_total_kwh': t.energy_kwh,
                     'raw_energia_punta_kwh': t.peak_kwh, 'raw_energia_fuera_punta_kwh': t.offpeak_kwh,
                     'raw_split_total_kwh': t.energy_kwh, 'energia_reactiva_kvarh': 0.0,
                     'factor_carga': t.load_factor if t.load_factor is not None else 0.0,
                     'total_facturado': t.billed_amount/fx[t.year] if t.billed_amount is not None else 0.0,
                     'reported_total_energia_activa': t.energy_kwh, 'reported_total_delta_kwh': 0.0,
                     'reported_total_delta_pct': 0.0, 'active_energy_source': 'fresh_monthly_target',
                     'measurement_quality_flag': '|'.join((t.provenance,) + t.flags),
                     'tarifa': tariffs.get(t.building_id, 'MT3'),
                     'source_file': _rel(raw_dir/'buildingcsv'/f'B_{t.building_id:02d}.csv'),
                     'line_number': 0, 'record_type': 'measured' if t.provenance == 'measured' else 'forecast',
                     'forecast_method': '' if t.provenance == 'measured' else t.method,
                     'forecast_scale_factor': np.nan,
                     'forecast_reference_months': ';'.join(t.inputs)})
    return pd.DataFrame(rows).sort_values(['building_id', 'year', 'month']).reset_index(drop=True)


# ── exogenous signals ────────────────────────────────────────────────────────

def hourly_pricing_usd(index: pd.DatetimeIndex, measured, fx):
    """District price per month from that month's measured bills, PEN -> USD."""
    monthly = {}
    for record in measured:
        if record.billed_amount is None or record.billed_amount <= 0 or 'partial_month_suspect' in record.flags:
            continue
        entry = monthly.setdefault((record.year, record.month), [0.0, 0.0, 0.0])
        entry[0] += record.billed_amount
        entry[1] += record.energy_kwh
        entry[2] += record.peak_kwh
    price = np.empty(len(index))
    audit = []
    for (year, month), (amount, energy, peak) in sorted(monthly.items()):
        mask = (index.year == year) & (index.month == month)
        average_usd = amount/energy/fx[year]
        share = peak/energy
        offpeak = average_usd/(PEAK_TO_OFFPEAK_RATIO_ASSUMPTION*share + (1 - share))
        peak_price = offpeak*PEAK_TO_OFFPEAK_RATIO_ASSUMPTION
        price[mask] = np.where(np.isin(index.hour[mask], list(cn.PEAK_HOURS)), peak_price, offpeak)
        audit.append({'year': year, 'month': month, 'billed_pen': amount, 'energy_kwh': energy,
                      'pen_per_usd': fx[year], 'average_usd_per_kwh': average_usd,
                      'peak_usd_per_kwh': peak_price, 'offpeak_usd_per_kwh': offpeak})
    months = {(t.year, t.month) for t in index}
    if months - set(monthly):
        raise ValueError(f'no usable bill for months {sorted(months - set(monthly))}')

    def shifted(values, k):
        out = np.empty_like(values)
        out[:-k], out[-k:] = values[k:], values[-1]
        return out
    frame = pd.DataFrame({'electricity_pricing': price})
    for k in (1, 2, 3):  # kept for schema compatibility; T3 removes predicted fields from observations
        frame[f'electricity_pricing_predicted_{k}'] = shifted(price, k)
    return frame, audit


# ── official tariff (campaign v3, Osinergmin pliegos for sector Iquitos) ─────

PEAK_EDGE_MARGIN_AFTER_SETTLING = 0.02   # D-V6-60: settling the cooling can move a peak a little after the reshape
PEAK_BLOCK_HOURS = tuple(sorted(cn.PEAK_HOURS))  # 18:00-23:00, the bills' peak block
B01_SYNTHETIC_PATH = ROOT/'configs/dataset/b01_synthetic_bill.yaml'
# D-V6-46: one tariff for the bill, the price and the bill table (the former constant MT2 was a transcription error)
B01_TARIFF_ASSUMPTION = yaml.safe_load(B01_SYNTHETIC_PATH.read_text(encoding='utf-8'))['tariff']['value']
EV_V6_PATH = ROOT/'configs/dataset/ev_v6.yaml'
EV_PILOT_BY_USE_PATH = ROOT/'configs/dataset/ev_pilot_by_use.yaml'   # D-V6-85: PC by declared use (the PE is per class, D-V6-94)
BATTERY_CATALOG_PATH = ROOT/'CityLearn/data/misc/battery_choices.yaml'
DATASET_GATES_PATH = ROOT/'configs/dataset/dataset_gates.yaml'
HVAC_NORMS_PATH = ROOT/'configs/dataset/hvac_norms.yaml'


def reuse_sheets(target_dir: Path, tariffs_from: Path, start) -> list:
    """Owner 2026-12-05: when the Osinergmin page does not answer (504), reuse the sheets an earlier build downloaded
    from the same page, copied byte for byte; each must still name the IQUITOS sector and the date of its file name,
    and the set must reach back to the sheet in force on ``start``. Never a typed value."""
    import hashlib
    import osinergmin_pliegos as op
    from datetime import date
    files = sorted(Path(tariffs_from).glob('pliego_iquitos_*.html'))
    if not files:
        raise ValueError(f'{tariffs_from} holds no pliego_iquitos_*.html sheet')
    target_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for source in files:
        valid_from = date.fromisoformat(source.stem.rsplit('_', 1)[1])
        content = source.read_bytes()
        text = op.decode(content)
        if op._selected(text, 'DDLSE') != op.SECTOR or op.parse_date(op._selected(text, 'DDLFecha')) != valid_from:
            raise ValueError(f'{source} is not the IQUITOS sheet of {valid_from}')
        path = target_dir/source.name
        path.write_bytes(content)
        entries.append({'path': path, 'valid_from': valid_from.isoformat(), 'source_uri': op.URL,
                        'obtained_at': datetime.fromtimestamp(source.stat().st_mtime, timezone.utc).isoformat(),
                        'copied_from': f'{_rel(source)} (sha256 {hashlib.sha256(content).hexdigest()})'})
    if min(date.fromisoformat(e['valid_from']) for e in entries) > start:
        raise ValueError(f'{tariffs_from}: no sheet in force on {start}')
    return entries


def stage_tariffs(raw_dir: Path, tariffs_from: Path = None):
    """Download every IQUITOS sheet in force during 2023-2025 (raw, verbatim) and parse it; with ``tariffs_from``,
    copy the sheets an earlier build downloaded (owner 2026-12-05, Osinergmin 504)."""
    import osinergmin_pliegos as op
    from datetime import date
    if tariffs_from is not None:
        entries = reuse_sheets(raw_dir/'osinergmin', Path(tariffs_from), date(YEARS[0], 1, 1))
    else:
        entries = op.fetch_sheets(raw_dir/'osinergmin', date(YEARS[0], 1, 1), date(YEARS[-1], 12, 31))
    sheets, sources = {}, []
    for entry in entries:
        valid_from = date.fromisoformat(entry['valid_from'])
        sheets[valid_from] = op.parse_sheet(Path(entry['path']).read_bytes())
        sources.append({'path': _rel(entry['path']), 'source_type': 'official_tariff_sheet',
                        'source_uri': entry['source_uri'], 'obtained_at': entry['obtained_at'],
                        'available_at': f'in force from {entry["valid_from"]}',
                        'license_or_access_note': 'Osinergmin, Pliego Tarifario Maximo del Servicio Publico de '
                                                  'Electricidad, public web page (form postback)',
                        'notes': 'response labels ' + json.dumps(op.sheet_labels(Path(entry['path']).read_bytes()))
                                 + '; values without IGV'
                                 + (f"; copied from {entry['copied_from']}, downloaded from the same page by an "
                                    'earlier build; the page answered 504 on 2026-12-05' if 'copied_from' in entry
                                    else '')})
    return sheets, sources


def bill_details(raw_dir: Path):
    """Tariff label and reactive energy of every measured month, by header."""
    details = {}
    for building in BUILDINGS:
        if building in GENERATED_BILLS:
            continue
        lines = cn._read_text(raw_dir/'buildingcsv'/f'B_{building:02d}.csv').splitlines()
        header = [cn._key(h) for h in lines[0].split(';')]
        at = {name: header.index(name) for name in ('mes', 'tarifa', 'energiareactiva')}
        for line in lines[1:]:
            parts = line.split(';')
            if len(parts) <= max(at.values()) or not parts[at['mes']].strip() or not parts[at['mes'] + 1].strip():
                continue
            month = cn.MONTHS.get(parts[at['mes']].strip().casefold()[:3])
            year = int(parts[at['mes'] + 1].strip())
            details[(building, year, month)] = {'tariff': parts[at['tarifa']].strip(),
                                                'reactive_kvarh': cn._number(parts[at['energiareactiva']]) or 0.0}
    return details


def building_tariff(building, year, month, details, modes):
    row = details.get((building, year, month))
    if row and row['tariff']:
        return row['tariff'], 'bill'
    if building in modes:
        return modes[building], 'building_mode'
    return B01_TARIFF_ASSUMPTION, 'assumption'


def demand_rate_pen_kw(charges) -> float:
    """Peak-block capacity charge [PEN/kW-month]: HP generation + HP distribution (MT2/BT2) or
    the present-in-peak generation + distribution rates (MT3/MT4/BT3/BT4)."""
    if 'gen_hp_pen_kw' in charges:
        return charges['gen_hp_pen_kw'] + charges['dist_hp_pen_kw']
    if 'gen_present_peak_pen_kw' in charges:
        return charges['gen_present_peak_pen_kw'] + charges['dist_present_peak_pen_kw']
    return 0.0


def energy_rate_ctm(charges) -> np.ndarray:
    """One hourly rate per month: a sheet with a real peak/off-peak difference is refused (SPEC-013)."""
    rate = charges.get('energy_ctm_kwh', charges.get('energy_peak_ctm_kwh'))
    if not np.isclose(rate, charges.get('energy_offpeak_ctm_kwh', rate), rtol=0.0, atol=1e-9):
        raise ValueError(f'time-of-use energy charge is not modeled: {charges}')
    return rate


def tariff_signals(index: pd.DatetimeIndex, sheets, details, modes, fx):
    """Per building: hourly energy price [USD/kWh] and monthly peak-block demand charge [USD/kW-month].

    Each month uses the building's tariff of that month and the charges weighted by the
    days each sheet is in force (sheets change on the 4th of many months). Without IGV.
    """
    import osinergmin_pliegos as op
    out = {}
    for building in BUILDINGS:
        price = np.empty(len(index))
        demand, labels = {}, {}
        for (year, month) in sorted({(t.year, t.month) for t in index}):
            tariff, basis = building_tariff(building, year, month, details, modes)
            charges = op.weighted_charges(sheets, year, month, tariff)
            mask = (index.year == year) & (index.month == month)
            price[mask] = energy_rate_ctm(charges)/100.0/fx[year]
            demand[(year, month)] = demand_rate_pen_kw(charges)/fx[year]
            labels[(year, month)] = {'tariff': tariff, 'basis': basis,
                                     'sheets': op.month_coverage(sheets, year, month)}
        out[building] = {'energy_usd_kwh': price, 'demand_usd_kw_month': demand, 'tariff_by_month': labels}
    return out


EXPORT_TARIFF_PATH = Path(__file__).resolve().parent/'export_tariff_periods.yaml'
EXPORT_SETTLEMENT = 'export_tariff_series'   # SPEC-016 D-V6-69; trial14 and earlier: net_billing_at_hourly_purchase_price


def export_price_usd_kwh(index: pd.DatetimeIndex, fx, path: Path = EXPORT_TARIFF_PATH):
    """SPEC-016 D-V6-69: export price per hour [USD/kWh] = PEMP of Electro Oriente MT in force (ctm S/kWh) / 100 /
    PEN-per-USD of the hour's year; hours outside every declared period take the declared fallback.

    Returns (prices, audit) with the hours covered by each resolution and by the fallback."""
    table = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    for row in [*table['periods'], table['fallback']]:
        if not str(row.get('source') or '').strip():
            raise ValueError(f'{path}: export price {row.get("resolution")!r} has no source')
    pen = np.full(len(index), float(table['fallback']['pemp_ctm_pen_kwh'])/100.0)
    covered = np.zeros(len(index), dtype=bool)
    audit = {'decision': table['decision'], 'column': table['column'], 'periods': [], 'file': _rel(Path(path))}
    naive = index.tz_localize(None) if index.tz is not None else index
    for row in table['periods']:
        start, end = (pd.Timestamp(d) for d in row['in_force'])
        mask = (naive >= start) & (naive < end + pd.Timedelta(days=1))
        pen[mask] = float(row['pemp_ctm_pen_kwh'])/100.0
        covered |= mask
        audit['periods'].append({'resolution': row['resolution'], 'in_force': row['in_force'],
                                 'pemp_ctm_pen_kwh': row['pemp_ctm_pen_kwh'], 'hours': int(mask.sum())})
    audit['fallback'] = {**table['fallback'], 'hours': int((~covered).sum())}
    rate = np.array([float(fx[int(y)]) for y in index.year])
    audit['usd_kwh_by_year'] = {int(y): sorted({round(v, 6) for v in (pen/rate)[index.year == y]})
                                for y in sorted(set(index.year))}
    return pen/rate, audit


def pricing_frame(price: np.ndarray, export_price: np.ndarray = None) -> pd.DataFrame:
    def shifted(values, k):
        result = np.empty_like(values)
        result[:-k], result[-k:] = values[k:], values[-1]
        return result
    frame = pd.DataFrame({'electricity_pricing': price})
    for k in (1, 2, 3):  # kept for schema compatibility; the splits deactivate predicted fields
        frame[f'electricity_pricing_predicted_{k}'] = shifted(price, k)
    if export_price is not None:      # D-V6-69: read by CityLearn (citylearn/v3/export_tariff.py), not observed
        frame['electricity_export_pricing'] = np.asarray(export_price, dtype=float)
    return frame


# D-V6-57: in a file with a shifted printed total the billed amount cannot be tied to its month.
EXCLUDED_BILL_FLAGS = ('partial_month_suspect', 'printed_total_implausible', 'printed_total_column_shifted')
PLAUSIBLE_RECONSTRUCTION_RATIO = (0.2, 5.0)  # recomputed/billed outside this: partial or mis-keyed bill


def _share_within(pred, billed, tolerance):
    error = np.abs(np.asarray(pred)/np.asarray(billed) - 1.0)
    return float((error <= tolerance).mean())


def tariff_bill_validation(measured, details, sheets, raw_dir: Path = None):
    """Recompute every measured bill from the official sheet, decompose the error and test hypotheses.

    Excluded from the statistics, with the reason: months flagged partial_month_suspect or
    printed_total_implausible, and months whose recomputed/billed ratio is outside 0.2..5.
    The capacity (demand) component is validated separately by a per-building regression
    billed = a*energy + b*capacity; it counts as validated only if every building's 90 %
    bootstrap interval of b contains 1.18 (IGV on the sheet charge) and excludes 0.
    """
    import statistics
    import osinergmin_pliegos as op
    rows = []
    for record in measured:
        detail = details.get((record.building_id, record.year, record.month))
        if detail is None or not record.billed_amount or not record.load_factor:
            continue
        bill = op.reconstruct_bill(tariff=detail['tariff'], year=record.year, month=record.month,
                                   peak_kwh=record.peak_kwh, offpeak_kwh=record.offpeak_kwh,
                                   reactive_kvarh=detail['reactive_kvarh'], load_factor=record.load_factor,
                                   sheets=sheets)
        ratio = bill['total_with_igv_pen']/record.billed_amount
        reason = next((f'flag {f}' for f in EXCLUDED_BILL_FLAGS if f in record.flags), None)
        if reason is None and not PLAUSIBLE_RECONSTRUCTION_RATIO[0] < ratio < PLAUSIBLE_RECONSTRUCTION_RATIO[1]:
            reason = f'recomputed/billed = {ratio:.2f} outside 0.2..5 (partial or mis-keyed bill)'
        rows.append({'building': record.building_id, 'year': record.year, 'month': record.month,
                     'tariff': detail['tariff'], 'billed_pen': record.billed_amount, **bill,
                     'error_with_igv': ratio - 1.0,
                     'error_without_igv': bill['subtotal_without_igv_pen']/record.billed_amount - 1.0,
                     'flags': list(record.flags), 'excluded_reason': reason})
    used = [r for r in rows if r['excluded_reason'] is None]
    billed = np.array([r['billed_pen'] for r in used])
    energy = np.array([r['energy_pen'] for r in used])
    capacity = np.array([r['capacity_pen'] for r in used])
    rest = np.array([r['fixed_pen'] + r['reactive_pen'] for r in used])
    sheet = energy + capacity + rest

    def variant(pred):
        return {'median_error': float(np.median(pred/billed - 1.0)),
                'share_within_10pct': _share_within(pred, billed, 0.10),
                'share_within_20pct': _share_within(pred, billed, 0.20)}
    history = {(r['building'], r['year'], r['month']): r['pmax_kw'] for r in rows}
    averaged = []
    for r in used:  # (c) capacity billed on the mean of the two highest Pmax of the last six months
        months = [(r['year'] - (1 if r['month'] - k < 1 else 0), (r['month'] - k - 1) % 12 + 1) for k in range(6)]
        values = sorted((history[(r['building'],) + m] for m in months if (r['building'],) + m in history),
                        reverse=True)
        averaged.append(r['capacity_pen']*float(np.mean(values[:2]))/r['pmax_kw'])
    hypotheses = {
        'baseline_sheet_with_igv': variant(sheet*1.18),
        'a_no_igv': variant(sheet),
        'b_capacity_half_of_E_over_LF_h': variant((energy + 0.5*capacity + rest)*1.18),
        'b_no_capacity_charge': variant((energy + rest)*1.18),
        'c_capacity_on_mean_of_two_highest_of_six_months': variant((energy + np.array(averaged) + rest)*1.18),
        'd_charges_outside_the_sheet': 'not testable: bills carry only TotalFacturado (no line items); extra charges '
                                       'would raise the bill, but with IGV the recomputed bill is already above it',
        'e_sector': 'confirmed from the response: DDLSE=IQUITOS, LBSector=2, LBInter=AISL in every sheet'}
    rng = np.random.default_rng(0)
    capacity_fit, validated = {}, bool(used)  # nothing usable is not a validation
    for building in sorted({r['building'] for r in used}):
        sel = [i for i, r in enumerate(used) if r['building'] == building]
        X = np.column_stack([energy[sel], capacity[sel]])
        coef, *_ = np.linalg.lstsq(X, billed[sel], rcond=None)
        boot = []
        for _ in range(500):
            k = rng.integers(0, len(sel), len(sel))
            boot.append(np.linalg.lstsq(X[k], billed[sel][k], rcond=None)[0][1])
        low, high = float(np.percentile(boot, 5)), float(np.percentile(boot, 95))
        ok = low <= 1.18 <= high and low > 0
        validated = validated and ok
        capacity_fit[str(building)] = {'energy_coefficient': float(coef[0]), 'capacity_coefficient': float(coef[1]),
                                       'capacity_coefficient_90pct': [low, high],
                                       'corr_energy_capacity': float(np.corrcoef(energy[sel], capacity[sel])[0, 1]),
                                       'consistent_with_sheet': ok}
    summary = {}
    for building in sorted({r['building'] for r in used}):
        mine = [r for r in used if r['building'] == building]
        errors = [r['error_with_igv'] for r in mine]
        ratio = [1.0/(1.0 + e) for e in errors]
        summary[str(building)] = {
            'months': len(mine),
            'excluded': sum(1 for r in rows if r['building'] == building and r['excluded_reason']),
            'tariffs': sorted({r['tariff'] for r in mine}),
            'median_error_with_igv': statistics.median(errors),
            'median_abs_error_with_igv': statistics.median(abs(e) for e in errors),
            'median_error_without_igv': statistics.median(r['error_without_igv'] for r in mine),
            'billed_over_recomputed_iqr': [float(np.percentile(ratio, 25)), float(np.percentile(ratio, 75))],
            'min_error_with_igv': min(errors), 'max_error_with_igv': max(errors)}
    sectors, definitions = {}, {}
    if raw_dir is not None:
        for path in sorted((raw_dir/'osinergmin').glob('pliego_iquitos_*.html')):
            payload = path.read_bytes()
            sectors[path.name] = op.sheet_labels(payload)
            for key, snippets in op.definitions_found(payload).items():
                definitions[key] = definitions.get(key, 0) + len(snippets)
    return {'method': 'fixed + energy (kWh x sheet charge) + capacity (Pmax = E/(LF*hours) x peak-block or '
                      'present-in-peak rate) + reactive (> 30 % of active), sheets weighted by days in force; IGV 18 %',
            'peak_block_hours_assumption': 'HP 18:00-23:00 every day (not defined in the downloaded sheets)',
            'present_in_peak_rule_assumption': '(E_peak/peak hours)/Pmax >= 0.5 (not defined in the downloaded sheets)',
            'definitions_search_in_sheets': {'keywords': list(op.DEFINITION_KEYWORDS), 'matches': definitions,
                                             'note': 'only charge labels match ("presentes en punta"); no peak-hour '
                                                     'block or qualification rule is printed'},
            'sheet_labels': sectors, 'months_total': len(rows), 'months_used': len(used),
            'excluded': [{k: r[k] for k in ('building', 'year', 'month', 'excluded_reason')}
                         for r in rows if r['excluded_reason']],
            'hypotheses': hypotheses,
            'conclusion': 'no single hypothesis closes the error: without IGV the bills are under-predicted, with IGV '
                          'over-predicted; billed/recomputed is stable for most MT buildings (systematic bias) and '
                          'its cause cannot be identified from bills without line items',
            'capacity_component': {
                'per_building_fit': capacity_fit, 'validated': validated,
                'status': 'validated' if validated else 'unverified',
                'note': '' if validated else 'energy and capacity are collinear within many buildings; the demand charge '
                                             'used for BESS sizing is the sheet value and is NOT verified against the bills'},
            'rows': rows, 'summary': summary}


# ── campaign v2 design inputs ────────────────────────────────────────────────

REGISTRY_PATH = ROOT/SITE.files['building_operation']   # SPEC-016 D-V6-76: the operation registry, no types
HOLIDAYS_PATH = ROOT/SITE.files['holidays']
SITE_CONFIG_PATH = Path(os.environ.get('UC3M_SITE_CONFIG') or ROOT/'configs/sites/iquitos.yaml')
ECONOMICS_PATH = ROOT/'configs/dataset/der_economics.yaml'
EV_PILOT_PATH = ROOT/'configs/dataset/ev_pilot.yaml'
EMISSIONS_PATH = ROOT/'configs/dataset/grid_emissions.yaml'
BESS_RULE_PATH = ROOT/'configs/dataset/bess_design_rule.yaml'
THERMAL_COMFORT_BAND_C = 2.0  # D-V6-53: CityLearn EnergySimulation.DEFUALT_COMFORT_BAND, above the 24 C set point
BESS_RULE_MIN_DELIVERED = 0.9  # of shaved_kw, every building and month: gate on the battery as sized
DHW_HEATER_EFFICIENCY = 0.85  # distill_building_loads.COP_ACS_DEF, the value the bills are closed with
DESIGN_YEAR = 2023  # DER sizing uses the training year only
CITYLEARN_BALANCE_RTOL = 0.005  # monthly energy, no-control CityLearn simulation vs bill
SENSITIVITY_SCALES = (0.7, 1.3)


def load_registry():
    import yaml
    return yaml.safe_load(REGISTRY_PATH.read_text(encoding='utf-8'))


# ── own schedule of every building (SPEC-016 D-V6-76) ────────────────────────

def bill_months(targets, building):
    """Measured months of one building usable for the schedule fit: not flagged partial or implausible, with a load
    factor in (0, 1] (the same exclusions as the peak contrast, D-V6-47)."""
    from uc3m.application.dataset import peak_contrast as pc
    return [op.BillMonth(t.year, t.month, t.energy_kwh, t.peak_kwh, t.load_factor) for t in targets
            if t.building_id == building and t.provenance == 'measured' and t.load_factor
            and 0 < t.load_factor <= 1 and not any(f in t.flags for f in pc.EXCLUDED_FLAGS)]


def schedule_criteria():
    gates = yaml.safe_load(DATASET_GATES_PATH.read_text(encoding='utf-8'))['schedule_reproduces_bill']
    return {'cv_rmse_max': float(gates['cv_rmse_max']['value']), 'nmbe_abs_max': float(gates['nmbe_abs_max']['value'])}


def infer_operations(targets, registry, holidays, buildings=None):
    """D-V6-76 (1): the schedule of every building refit on the campaign's raw bills. Returns {building: FitResult}."""
    fit_cfg = registry['schedule_fit']
    floor = float(fit_cfg['base_floor_share']['value'])
    return {b: op.fit_schedule(bill_months(targets, b), space=fit_cfg, holidays=holidays,
                               peak_hours=frozenset(PEAK_BLOCK_HOURS), floor=floor, criteria=schedule_criteria(),
                               constraints=public_constraints(registry, b), closed_periods=public_closures(registry, b))
            for b in (BUILDINGS if buildings is None else buildings)}


def public_closures(registry, building):
    """D-V6-79: the closed periods of a building's own public calendar, as ((from, to), ...)."""
    calendar = (registry['buildings'][building].get('public_source') or {}).get('calendar') or {}
    return tuple((p['from'], p['to']) for p in calendar.get('closed_periods') or ())


def public_constraints(registry, building):
    """D-V6-77: what the public sources of a building state of its schedule (partial data), or None."""
    return ((registry['buildings'][building].get('public_source') or {}).get('constraints')) or None


def resolve_operations(registry, fits):
    """The schedule each building runs: an owner-declared block as written, an inferred block only if the refit on
    the raw bills chose the same schedule (otherwise the registry is stale: rerun fit_building_operation.py)."""
    operations, stale = {}, []
    for b in BUILDINGS:
        block = registry['buildings'][b]['operation']
        schedule = op.OperatingSchedule.from_block(block)
        declared = block.get('declared_by') in op.DECLARED_BY      # D-V6-77: owner or a public source, as written
        if not declared and schedule.key() != fits[b].chosen.key():
            stale.append(f'B{b:02d}: registry {schedule.as_dict()} != refit {fits[b].chosen.as_dict()}')
        operations[b] = schedule
    if stale:
        raise SystemExit('the operation registry does not match the refit on the raw bills (D-V6-76); run '
                         'tools/dataset/fit_building_operation.py --write and review:\n' + '\n'.join(stale))
    return operations


def schedule_gate_by_building(audit, contrast):
    """schedule_reproduces_bill per building (D-V6-76, D-V6-77).

    An inferred schedule is the one whose 1/floor profile best reproduces the bills, so it is judged by that fit
    (FEMP/G14 monthly criteria). A schedule declared by the owner or a public source is not guessed from the bills:
    the distiller gives every month its billed peak-block and off-peak energy whatever the schedule (energy_balance_rule
    of distill_building_loads), so what the bills can still refute is the monthly maximum demand of the generated
    hourly load, checked as the peak contrast does (D-V6-47/48): no month above (1 + threshold) x the bill-implied
    peak. The 1/floor proxy error of a declared schedule is reported, never used: a flat open-hour profile cannot
    represent a round-the-clock building whose cooling follows the weather.

    D-V6-81 (owner, 2026-12-05): an inferred schedule that no schedule of the hypothesis space lets reproduce the
    bills, and that no public source gives, passes only as a limitation the owner declared for that building
    (bill_fit_limitation of the registry). Its fit error stays recorded and its generated peak must still pass the
    peak contrast. A limitation declared for a building whose fit passes, or whose schedule is declared, is stale
    and stops the build. The bills are never altered to pass.
    """
    rows = {}
    outside = {}
    for row in contrast['summary'].get('outside') or []:
        outside.setdefault(int(row['building_id']), []).append(f"{row['year']}-{row['month']:02d}")
    stale = []
    for name, row in audit['buildings'].items():
        number = int(''.join(ch for ch in str(row['original_id']) if ch.isdigit()))   # B02 -> 2 (building_id)
        months = outside.get(number, [])
        limitation = row.get('bill_fit_limitation')
        if row.get('declared_by') in op.DECLARED_BY:
            if limitation:
                stale.append(f"{row['original_id']}: schedule declared by {row['declared_by']}")
            rows[name] = {'original_id': row['original_id'], 'declared_by': row['declared_by'],
                          'check': 'generated hourly peak vs bill-implied peak (peak_contrast, D-V6-47/48)',
                          'months_above_threshold': months, 'passed': not months,
                          'proxy_fit_error_reported_only': row['fit_error']}
        elif limitation:
            if row['passes_schedule_gate']:
                stale.append(f"{row['original_id']}: its bill fit passes")
            rows[name] = {'original_id': row['original_id'], 'declared_by': None,
                          'check': ('declared limitation (D-V6-81): the 1/floor fit fails, reported; generated '
                                    'hourly peak vs bill-implied peak (peak_contrast, D-V6-47/48)'),
                          'fit_passed': False, 'fit_error': row['fit_error'], 'limitation': limitation,
                          'months_above_threshold': months, 'passed': not months}
        else:
            rows[name] = {'original_id': row['original_id'], 'declared_by': None,
                          'check': '1/floor profile fit to the bills (FEMP M&V 4.0 Table 4-2)',
                          'passed': bool(row['passes_schedule_gate'])}
    if stale:
        raise SystemExit('stale bill_fit_limitation in the operation registry (D-V6-81): ' + '; '.join(stale))
    return {'decision': 'SPEC-016 D-V6-76, D-V6-77, D-V6-81', 'buildings': rows,
            'declared_limitations': sorted(row['original_id'] for row in rows.values() if row.get('limitation')),
            'peak_contrast_status': contrast['summary'].get('status')}


def operation_audit(registry, fits, operations, holidays, months_by_building):
    """audit/building_operation.json (D-V6-76): the schedule of every Building_n with its original_id, origin,
    method, fit error, alternatives and ambiguity; the readers of the dataset take the schedules from here."""
    import hashlib
    floor = float(registry['schedule_fit']['base_floor_share']['value'])
    criteria = schedule_criteria()
    peak = frozenset(PEAK_BLOCK_HOURS)
    rows = {}
    for k, b in enumerate(BUILDINGS):
        block = registry['buildings'][b]['operation']
        months = months_by_building[b]

        def error_of(s, months=months):
            return op.rounded_metrics(op.schedule_metrics(s, months, holidays=holidays, peak_hours=peak, floor=floor))
        error = error_of(operations[b])
        rows[f'Building_{k}'] = {
            'original_id': bi.original_label(b), **operations[b].as_dict(),
            'origin': block['origin'], 'declared_by': block.get('declared_by'), 'method': block.get('method'),
            'public_source': registry['buildings'][b].get('public_source'),
            'bill_fit_limitation': registry['buildings'][b].get('bill_fit_limitation'),     # D-V6-81
            'fit_error': error, 'passes_schedule_gate': op.meets(error, criteria),
            'fit': op.fit_record(fits[b], error_of=error_of)}
    return {'decision': 'SPEC-016 D-V6-76 (owner, 2026-12-05)', 'registry': _rel(REGISTRY_PATH),
            'registry_sha256': hashlib.sha256(REGISTRY_PATH.read_bytes()).hexdigest(),
            'site': SITE.name, 'peak_block_hours': list(PEAK_BLOCK_HOURS), 'holidays_file': _rel(HOLIDAYS_PATH),
            'base_floor_share': floor, 'criteria': criteria,
            'criteria_source': 'configs/dataset/dataset_gates.yaml schedule_reproduces_bill (FEMP M&V 4.0 Table 4-2)',
            'hypothesis_space': {key: registry['schedule_fit'][key] for key in ('open_hours', 'open_day_patterns',
                                                                                'holidays_open')},
            'selection': registry['schedule_fit']['selection']['note'],
            'rule_of_days': 'per calendar day: the hours after midnight of an overnight schedule belong to the day '
                            'they fall on; a holiday on an open weekday is open only if holidays_open',
            'buildings': rows}


def machine_baseline(frame: pd.DataFrame) -> np.ndarray:
    """As-billed machine load: each cycle starts at the first hour of its window.

    This is what CityLearn simulates when the washing-machine action is positive at
    every step (start at the window start), i.e. the no-control baseline.
    """
    start = frame['wm_start_time_step'].to_numpy(int)
    out = np.zeros(len(frame))
    for i in np.where(start == np.arange(len(frame)))[0]:
        profile = [float(x) for x in str(frame['load_profile'].iloc[i]).strip('[]').split(',') if x.strip()]
        for k, value in enumerate(profile):
            if i + k < len(out):
                out[i + k] += value
    return out


def as_billed_load(out: Path, building: int, schema, t_out) -> dict:
    """Hourly electricity of every bill component as CityLearn computes it."""
    import distill_building_loads as dl
    name = bi.dataset_name(schema, building)            # SPEC-016 D-V6-74: by original ID
    config = schema['buildings'][name]
    frame = pd.read_csv(out/config.get('energy_simulation', f'{name}.csv'))
    attributes = config['cooling_device']['attributes']
    cop = dl.citylearn_cooling_cop(t_out, attributes['efficiency'], attributes['target_cooling_temperature'])
    dhw = config.get('dhw_device')
    dhw_eff = float(dhw['attributes']['efficiency']) if dhw else DHW_HEATER_EFFICIENCY
    machine_csv = out/f'Washing_Machine_{building}.csv'
    # iquitos_v6 has no washing machines (their energy is base load, SPEC-016 D-V6-1)
    machine = machine_baseline(pd.read_csv(machine_csv)) if machine_csv.exists() else np.zeros(len(frame))
    parts = {'non_shiftable': frame['non_shiftable_load'].to_numpy(float),
             'cooling': frame['cooling_demand'].to_numpy(float)/cop,
             'dhw': frame['dhw_demand'].to_numpy(float)/dhw_eff, 'machines': machine}
    parts['total'] = sum(parts.values())
    return parts


def building_prices_usd(measured, fx, price_audit, year=DESIGN_YEAR):
    """Each building's own billed USD/kWh of the design year; district average where it has no bill."""
    district_energy = sum(r['energy_kwh'] for r in price_audit if r['year'] == year)
    district = sum(r['average_usd_per_kwh']*r['energy_kwh'] for r in price_audit if r['year'] == year)/district_energy
    prices = {}
    for building in BUILDINGS:
        rows = [r for r in measured if r.building_id == building and r.year == year and r.billed_amount
                and r.billed_amount > 0 and 'partial_month_suspect' not in r.flags]
        if rows:
            prices[building] = {'value': sum(r.billed_amount for r in rows)/sum(r.energy_kwh for r in rows)/fx[year],
                                'origin': 'derived', 'source': f'B_{building:02d}.csv TotalFacturado/kWh {year}, '
                                'World Bank PEN/USD', 'months': len(rows)}
        else:
            prices[building] = {'value': district, 'origin': 'derived', 'months': 0,
                                'source': f'district {year} billed average (building has no {year} bill amounts)'}
    return prices


# ── generation (injected port of the construction use case) ─────────────────

def make_generator(weather_frames, measured, targets, tariffs, fx, raw_dir: Path, audit_dir: Path, log, design):
    import generate_iquitos_dataset as gen
    import distill_building_loads as dl

    registry = design['registry']
    import build_v6_parts as v6
    from uc3m.application.dataset import hvac_capacity as hc
    set_point = float(hc.load_hvac_norms(HVAC_NORMS_PATH)['indoor_design']['t_c'])   # D-V6-76 (4): 24 C for all
    calendar_index = hourly_index(YEARS, TZ)
    holidays = design['holidays']
    operations = design['operations']
    open_masks = {b: v6.operating_mask(calendar_index, operations[b], holidays) for b in BUILDINGS}
    design['open_masks'] = open_masks
    dl.configure_operation(open_masks, set_point)

    def generate(request: cn.GeneratorRequest) -> None:
        out = request.output_dir
        weather_full = pd.concat([weather_frames[y] for y in YEARS])
        floor = float(registry['schedule_fit']['base_floor_share']['value'])
        for building in request.buildings:   # D-V6-76: each building starts from its own schedule, no type
            dhw = (registry['buildings'][building].get('dhw') or {})
            frame = v6.initial_frame(calendar_index, weather_full, open_hours=open_masks[building], holidays=holidays,
                                     holidays_open=operations[building].holidays_open, set_point_c=set_point,
                                     dhw_kwh_thermal_day=float(dhw.get('daily_kwh_thermal', 0.0)), floor=floor)
            frame.to_csv(out/f'Building_{building}.csv', index=False, float_format='%.6f')
        sfg = gen.SupportFilesGenerator()
        sfg.build_weather_csv(weather_frames).to_csv(out/'weather.csv', index=False, float_format='%.6f')
        ci_value, ci_derivation = gen.constant_carbon_intensity(EMISSIONS_PATH)
        design['carbon'] = ci_derivation
        sfg.build_constant_carbon_intensity(len(weather_full), ci_value).to_csv(
            out/'carbon_intensity.csv', index=False, float_format='%.9f')
        _, price_audit = hourly_pricing_usd(weather_full.index, measured, fx)  # bill-average audit only
        signals = design['tariff_signals']
        export_price, design['export_tariff'] = export_price_usd_kwh(weather_full.index, fx)   # D-V6-69
        _write_json(audit_dir/'export_tariff.json', design['export_tariff'])
        for building in request.buildings:  # official tariff: each building's own energy charge per hour
            pricing_frame(signals[building]['energy_usd_kwh'], export_price).to_csv(
                out/f'pricing_{building}.csv', index=False, float_format='%.9f')
        schema = gen.SchemaBuilder().build({}, {b: 0.0 for b in request.buildings}, {})
        # D-V6-62: SchemaBuilder writes every building of its constants table; the site keeps only its own.
        site = {f'Building_{b}' for b in request.buildings}
        schema['buildings'] = {key: value for key, value in schema['buildings'].items() if key in site}
        # D-V6-69: the export price is the column electricity_export_pricing of every pricing CSV, with its source.
        schema['export_tariff'] = {
            'mode': 'series', 'column': 'electricity_export_pricing', 'unit': 'USD/kWh',
            'kind': 'design assumption without a legal basis in force (draft DG regulation, RM 439-2024-MINEM/DM)',
            'series_source': (f"{design['export_tariff']['decision']}; {design['export_tariff']['file']} "
                              f"(Osinergmin PEMP Electro Oriente MT: 048-2025-OS/CD 30.71 and 070-2026-OS/CD 33.35 "
                              f"ctm S/kWh; fallback 33.35 for hours without an obtained resolution), "
                              f"PEN->USD World Bank annual")}
        chilled = float(registry['chilled_water_target_c']['value'])
        reference = (float(registry['reference_outdoor_temperature_c']) - chilled)/(chilled + 273.15)
        cop_design = float(registry['cooling_cop_design']['value'])   # D-V6-76 (4): one design COP for all
        for building in request.buildings:
            config = schema['buildings'][f'Building_{building}']
            config['cooling_device']['attributes'] = {'efficiency': round(cop_design*reference, 6),
                                                      'target_cooling_temperature': chilled}
            # D-V6-76 (4): hot water only where the operation registry declares it (no building type)
            dhw = registry['buildings'][building].get('dhw')
            config.pop('dhw_device', None)
            if dhw:
                config['dhw_device'] = {'type': 'citylearn.energy_model.ElectricHeater', 'autosize': False,
                                        'attributes': {'nominal_power': float(dhw['nominal_power_kw']),
                                                       'efficiency': DHW_HEATER_EFFICIENCY}}
            config.pop('electrical_storage', None)
            config.pop('chargers', None)
            config['pricing'] = f'pricing_{building}.csv'
        schema['electric_vehicles_def'] = {}
        # Net billing (user decision): with the community market off CityLearn keeps
        # cost = net x electricity_pricing[t], so an export hour is credited at that hour's
        # purchase price. No local peer market exists in Iquitos, so none is simulated.
        # SPEC-016 D-V6-69: no community market; the export is settled at the export_tariff series of the schema
        # (column electricity_export_pricing). net_billing_at_hourly_purchase_price is the rule of datasets without
        # export_tariff (trial14 and earlier).
        schema['community_market'] = {'enabled': False, 'export_settlement': EXPORT_SETTLEMENT}
        _write_json(out/'schema.json', schema)
        if design['version'] == 'v6':
            schema = json.loads((out/'schema.json').read_text(encoding='utf-8'))
            design['v6_removed_machines'] = v6.remove_washing_machines(out, schema)
            _write_json(out/'schema.json', schema)
            log('base files, constant carbon factor and schema written (v6: no washing machines)')
        else:
            import sync_controlled_machines as scm
            scm.configure(out)
            scm.sync_controlled_machines(out, out/'schema.json')
            log('base files, constant carbon factor, machines and schema written')

        frame = measurements_frame(targets, tariffs, raw_dir, fx)
        inventory = dl.load_building_inventory(raw_dir/'buildingcsv')
        schema = dl.load_schema(out)
        t_out = dl.load_weather(out)
        if design['version'] == 'v6':
            from uc3m.application.dataset import hvac_capacity as hc
            physical = v6.distill_v6(out, schema, pd.read_csv(out/'weather.csv'),
                                     norms=hc.load_hvac_norms(HVAC_NORMS_PATH), measurements=frame,
                                     buildings=request.buildings, inventory=inventory)
            _write_json(out/'schema.json', schema)
            design['v6_capped_blocks'] = v6.capped_block_flags(physical)
            _write_json(audit_dir/'cooling_capped_blocks.json', design['v6_capped_blocks'])
            reports = {b: result.report for b, result in physical.items()}
            # FR-016.8 and D-V6-47: months outside the peak threshold get their base reshaped (block energy kept)
            import yaml
            threshold = float(yaml.safe_load(DATASET_GATES_PATH.read_text(encoding='utf-8'))
                              ['peak_contrast']['threshold']['value'])
            design['peak_threshold'] = threshold

            def _rest_kw(b):
                parts = as_billed_load(out, b, schema, t_out)
                return parts['total'] - parts['non_shiftable']

            def _cooling_cop(b):   # D-V6-55: hourly COP of the building's cooling device
                attributes = schema['buildings'][f'Building_{b}']['cooling_device']['attributes']
                return dl.citylearn_cooling_cop(t_out, attributes['efficiency'],
                                                attributes['target_cooling_temperature'])
            # D-V6-60: first the zone and cooling of each building (its own schedule, D-V6-76); then the peaks, settling the cooling after
            limits = yaml.safe_load(DATASET_GATES_PATH.read_text(encoding='utf-8'))['indoor_temperature']
            hvac_norms = hc.load_hvac_norms(HVAC_NORMS_PATH)
            weather_now = pd.read_csv(out/'weather.csv')

            def _peak_caps(b):
                return v6.bill_peak_caps(targets, b, years=calendar_index.year.to_numpy(), months=calendar_index.month.to_numpy(),
                                         threshold=threshold, margin=PEAK_EDGE_MARGIN_AFTER_SETTLING)

            def _hold(fit_zone):
                return v6.hold_temperature_by_schedule(
                    out, schema, weather_now, buildings=request.buildings, operating=open_masks, set_point_c=set_point,
                    cooling_cop=_cooling_cop, max_set_point_c=limits['high_c']['value'],
                    natural_ach=hvac_norms['natural_ventilation_ach']['value'],
                    height=hvac_norms['ceiling_height_m']['value'], peak_hours=set(PEAK_BLOCK_HOURS), fit_zone=fit_zone,
                    peak_caps=_peak_caps)
            design['v6_thermal_hold'] = _hold(True)
            _write_json(out/'schema.json', schema)
            _write_json(audit_dir/'thermal_hold_by_schedule.json', design['v6_thermal_hold'])
            for _ in range(3):
                design['v6_redistilled'] = v6.redistill_peaks(out, buildings=request.buildings, targets=targets,
                                                              threshold=threshold, peak_hours=set(PEAK_BLOCK_HOURS),
                                                              other_kw=_rest_kw, cooling_cop=_cooling_cop,
                                                              years=hourly_index(YEARS, TZ).year.to_numpy(),
                                                              edge_margin=PEAK_EDGE_MARGIN_AFTER_SETTLING)
                _hold(False)
            _write_json(out/'schema.json', schema)
            _write_json(audit_dir/'peak_redistillation.json', design['v6_redistilled'])
            # D-V6-53: 5R1C calibration of every building and its indoor temperature on the final loads
            _write_json(audit_dir/'thermal_calibration.json',
                        {str(b): r.thermal['calibration'] for b, r in physical.items() if r.thermal})
            design['v6_thermal'] = v6.write_indoor_temperature(out, schema, pd.read_csv(out/'weather.csv'),
                                                               buildings=request.buildings,
                                                               band_c=THERMAL_COMFORT_BAND_C,
                                                               comfort_limit_c=limits['high_c']['value'])
            _write_json(audit_dir/'thermal_indoor_temperature.json', design['v6_thermal'])
        else:
            reports = {b: dl.calibrate_building(bldg_id=b, schema=schema, t_out=t_out, dataset_dir=out,
                                                inventory=inventory, measurements=frame,
                                                machine_elec=machine_baseline(pd.read_csv(out/f'Washing_Machine_{b}.csv')))
                       for b in request.buildings}
        dl.write_outputs(reports, inventory, frame, out, audit_dir/'distillation_report.csv')
        # write_outputs rebuilds a bill-average pricing.csv; the campaign price is the official tariff.
        (out/'pricing.csv').unlink(missing_ok=True)
        _write_json(audit_dir/'pricing_bill_average_audit.json', price_audit)
        metadata = json.loads((out/'building_metadata.json').read_text(encoding='utf-8'))
        # D-V6-76: no building type in the metadata; the schedule of each building is in audit/building_operation.json
        # The schedules are copied inside the dataset (so dataset_hash covers them) with the sha256 of the full audit.
        import hashlib
        operation_keys = ('original_id', 'open_h', 'close_h', 'open_days', 'holidays_open', 'origin',
                          'passes_schedule_gate')
        metadata['building_operation'] = {
            'decision': 'SPEC-016 D-V6-76', 'audit': 'audit/building_operation.json',
            'audit_sha256': hashlib.sha256((audit_dir/'building_operation.json').read_bytes()).hexdigest(),
            'registry': _rel(REGISTRY_PATH),
            'buildings': {name: {key: row[key] for key in operation_keys}
                          for name, row in design['operation_audit']['buildings'].items()}}
        _write_json(out/'building_metadata.json', metadata)
        log('loads calibrated with CityLearn heat-pump COP and machines inside the bills')

        if design['version'] == 'v6':  # the EV queue first: the dual-function BESS sizes on its charging (D-V6-30)
            write_v6_fleet_and_bills(out, audit_dir, request.buildings, inventory, measured, targets, raw_dir, design,
                                     log)
        design['der'] = size_der(out, audit_dir, weather_frames, inventory, measured, fx, price_audit, request,
                                 design, log)
        import fix_schema_cooling as fsc
        fsc.configure(out)
        fsc.main()
        ev_written = ('v6 EV fleet' if design['version'] == 'v6'
                      else 'B01 EV pilot' if 1 in request.buildings else 'no EV (B01 not in the site)')
        log(f'PV and BESS (MicroGrids), {ev_written} and cooling autosize margin written')
        if design['version'] == 'v6':
            # SPEC-016 D-V6-74 (owner, 2026-12-04): the dataset names its buildings 0..n-1 in inventory order, each
            # with its original_id; everything after this point (orphans, CSV audit, balance, CityLearn gates) runs
            # on the renumbered dataset.
            mapping = bi.renumber_dataset(out, request.buildings)
            log(f'buildings renumbered (D-V6-74): {mapping}')
        clean_orphans(out, audit_dir)
        import audit_citylearn_csv_integrity as integrity
        _write_json(audit_dir/'csv_integrity_manifest.json', integrity.audit(out))
        log('orphans moved out of the dataset and CSV integrity audited')

    return generate


class _Rate:
    def __init__(self, energy_usd_kwh, demand_usd_kw_month):
        self.energy_usd_kwh, self.demand_usd_kw_month = energy_usd_kwh, demand_usd_kw_month


def v6_bill_rates(signals, buildings, index):
    """(building, year, month) -> energy and demand rates of the official sheets, as the price signal uses."""
    rates = {}
    for building in buildings:
        energy = signals[building]['energy_usd_kwh']
        for (year, month), demand in signals[building]['demand_usd_kw_month'].items():
            first = int(np.argmax((index.year == year) & (index.month == month)))
            rates[(int(building), year, month)] = _Rate(float(energy[first]), float(demand))
    return rates


def add_bidirectional_pickups(plans):
    """SPEC-016 D-V6-63 (owner, 2026-12-04): every building has G2V and V2G. A building whose plan has vehicles
    but no pickup receives pickups = max(1, round(m x its EVs)), m = median pickup share of the EVs of the
    buildings that do have pickups in the same build (design assumption, not a measured fleet). The added
    pickups are the existing class (battery, charger, efficiencies and trips of configs/dataset/ev_v6.yaml)."""
    from dataclasses import replace as _replace

    import numpy as _np
    shares = [p.fleet.get('pickup', 0)/p.vehicles for p in plans.values() if p.vehicles and p.fleet.get('pickup', 0)]
    if not shares:
        return plans, {}
    median = float(_np.median(shares))
    added, out = {}, {}
    for b, plan in plans.items():
        if plan.vehicles and not plan.fleet.get('pickup', 0):
            k = max(1, int(round(median*plan.vehicles)))
            fleet = {**plan.fleet, 'pickup': k}
            plan = _replace(plan, fleet=fleet, vehicles=sum(fleet.values()))
            added[int(b)] = {'pickups': k, 'existing_evs': plan.vehicles - k, 'median_pickup_share': median,
                             'rule': 'max(1, round(median pickup share x EVs)), SPEC-016 D-V6-63'}
        out[b] = plan
    return out, added


def write_v6_fleet_and_bills(out, audit_dir, buildings, inventory, measured, targets, raw_dir, design, log):
    """SPEC-016 v6: EV queue fleet (D-V6-27 to D-V6-35), bill tariff files (D-V6-8), synthetic B01 bill (D-V6-36)."""
    from datetime import date as _date
    from datetime import timedelta as _timedelta

    import write_b01_synthetic_bill as wb
    import write_ev_v6 as wv
    from uc3m.application.dataset import b01_synthetic as bs
    from uc3m.application.dataset import bill_tariff as bt
    from uc3m.application.dataset import ev_sizing as es

    schema = json.loads((out/'schema.json').read_text(encoding='utf-8'))
    rules = es.load_ev_rules(EV_V6_PATH)
    plans = {b: plan for b, plan in es.district_ev_plan(inventory, rules).items() if b in buildings}
    plans, design['v2g_added_pickups'] = add_bidirectional_pickups(plans)
    first, last = _date(min(YEARS), 1, 1), _date(max(YEARS), 12, 31)
    days = [first + _timedelta(days=d) for d in range((last - first).days + 1)]
    fleet = wv.write_ev_fleet(out, schema, plans=plans, operations=design['operations'], rules=rules, days=days,
                              holidays=design['holidays'])
    _write_json(out/'schema.json', schema)
    design['ev_planned_kwh_h'] = {b: row.pop('planned_kwh_h') for b, row in fleet.items()}
    _write_json(audit_dir/'ev_fleet_v6.json', {str(b): row for b, row in fleet.items()})

    index = hourly_index(YEARS, TZ)
    written = bt.write_bill_tariff_files(out, v6_bill_rates(design['tariff_signals'], buildings, index),
                                         buildings=buildings, year=index.year.to_numpy(),
                                         month=index.month.to_numpy(), hour=index.hour.to_numpy())
    bt.declare_bill_tariff_files(schema, written)          # FR-016.7: the split copies referenced files only
    _write_json(out/'schema.json', schema)

    rules_b01 = design['b01_rules']
    if int(rules_b01['building_id']) not in buildings:   # D-V6-62: no synthetic bill for a building outside the site
        log(f'v6: {sum(r["chargers"] for r in fleet.values())} chargers, {sum(r["vehicles"] for r in fleet.values())} '
            'EVs and bill tariff files written; no synthetic bill (D-V6-62)')
        return
    details = bill_details(raw_dir)
    months = bs.synthetic_months([t for t in targets if t.building_id == rules_b01['building_id']], measured,
                                 peers=tuple(rules_b01['peers']['value']),
                                 reactive={k: v['reactive_kvarh'] for k, v in details.items()},
                                 bounds=tuple(rules_b01['load_factor_bounds']['value']))
    _, b01_audit = wb.write_synthetic_bill(raw_dir/'buildingcsv'/'B_01_synthetic.csv', months,
                                           sheets=design['sheets'], tariff=rules_b01['tariff']['value'])
    _write_json(audit_dir/'b01_synthetic_bill.json', b01_audit)
    design['b01_synthetic'] = months
    log(f'v6: {sum(r["chargers"] for r in fleet.values())} chargers, {sum(r["vehicles"] for r in fleet.values())} '
        'EVs, bill tariff files and synthetic B01 bill written')


def v6_peak_contrast(out, schema, t_out, targets, design):
    """FR-016.8: generated hourly peak of each building against its bill-implied peak (owner threshold pending)."""
    from dataclasses import replace

    from uc3m.application.dataset import peak_contrast as pc
    index = hourly_index(YEARS, TZ)
    train = index.year == YEARS[0]
    hourly = {b: as_billed_load(out, b, schema, t_out)['total'][:int(train.sum())] for b in BUILDINGS}
    b01 = {(m.year, m.month): m for m in design.get('b01_synthetic', [])}
    rows = []
    for t in targets:
        if t.year != YEARS[0]:
            continue
        if t.building_id == 1 and (t.year, t.month) in b01:
            t = replace(t, provenance='synthetic', load_factor=b01[(t.year, t.month)].load_factor)
        rows.append(t)
    contrast = pc.peak_contrast(hourly, index.month.to_numpy()[train], rows)
    return {'rows': contrast, 'summary': pc.summarize(contrast, threshold=design.get('peak_threshold'))}


def size_der(out: Path, audit_dir: Path, weather_frames, inventory, measured, fx, price_audit, request, design, log):
    import fix_solar_pvlib as fs
    import size_der_microgrids as sd
    economics = design['economics']
    schema = json.loads((out/'schema.json').read_text(encoding='utf-8'))
    import distill_building_loads as dl
    t_out = dl.load_weather(out)
    _, module = fs.select_sandia_module()
    module_kwp = float(module['Vmpo']*module['Impo']/1000.0)
    weather_design = weather_frames[DESIGN_YEAR]
    reference_modules = int(round(100.0/module_kwp))
    per_kwp = sd.pv_ac_w_per_kw(weather_design, reference_modules, module).to_numpy(float)/1000.0  # kWh per kWp
    signals = design['tariff_signals']
    usable = float(economics['pv']['usable_area_fraction']['value'])
    index_2023 = pd.date_range(f'{DESIGN_YEAR}-01-01', periods=8760, freq='h')
    peak_flag = np.isin(index_2023.hour, PEAK_BLOCK_HOURS).astype(int)
    workroot = audit_dir/'microgrids_runs'
    base, scaled = {}, {s: {} for s in SENSITIVITY_SCALES}
    rows = {}
    weather_full = pd.concat([weather_frames[y] for y in YEARS])
    # SPEC-016 D-V6-73 (owner, 2026-12-04): v6 sizes the PV by the roof, the modules that fit on the covered area x
    # usable_area_fraction, with no load bound; the surplus charges the BESS or is exported at the D-V6-69 export
    # tariff. The LP is solved under the roof bound and kept only as an audit (pv_kwp_lp). v5 keeps PV/load <= 1.0.
    roof_sized = design['version'] == 'v6'
    max_ratio = None if roof_sized else float(economics['pv']['max_pv_to_load_ratio']['value'])
    for building in request.buildings:
        load = as_billed_load(out, building, schema, t_out)['total'][:8760]
        roof = sd.roof_bound_kwp(inventory[building].area_techada_m2, module, usable)
        roof_count = sd.roof_modules(inventory[building].area_techada_m2, module, usable)
        load_bound = None if roof_sized else sd.load_bound_kwp(load.sum(), per_kwp[:8760], max_ratio)
        pv_bound = roof if roof_sized else min(roof, load_bound)
        energy = signals[building]['energy_usd_kwh'][:8760]
        tariff = {'energy_price': energy, 'period_month': index_2023.month.to_numpy(), 'peak_period': peak_flag,
                  'demand_charge': {m: signals[building]['demand_usd_kw_month'][(DESIGN_YEAR, m)] for m in range(1, 13)}}
        price = float(energy.mean())
        lp = sd.solve_microgrids(load, per_kwp, price, pv_bound, economics, workroot/f'B{building:02d}', tariff=tariff)
        if lp['termination_condition'] != 'optimal':
            raise RuntimeError(f'B{building:02d}: MicroGrids LP {lp["termination_condition"]}')
        base[building] = lp
        for scale in SENSITIVITY_SCALES:
            scaled[scale][building] = sd.solve_microgrids(load, per_kwp, price, pv_bound, economics,
                                                          workroot/f'B{building:02d}_capex{scale:.2f}', capex_scale=scale,
                                                          tariff=tariff)
        # The demand charge is not verified against the bills (audit/tariff_bill_validation.json):
        # the same LP without it shows how much of the BESS/PV decision depends on it.
        no_demand = sd.solve_microgrids(load, per_kwp, price, pv_bound, economics, workroot/f'B{building:02d}_nodemand',
                                        tariff={**tariff, 'demand_charge': {m: 0.0 for m in range(1, 13)}})
        n_lp, _ = sd.round_pv(lp['pv_kwp'], module, pv_bound)
        if roof_sized:
            n_modules = roof_count
        else:
            # Fitted with each real array's own inverter: the LP bound used a reference array's yield.
            n_modules = sd.fit_pv_modules(
                n_lp, load.sum(),
                lambda n: float(sd.pv_ac_w_per_kw(weather_design, n, module).to_numpy(float).sum())*n*module_kwp/1000.0,
                max_ratio)
        kwp = n_modules*module_kwp
        if n_modules:
            solar = sd.pv_ac_w_per_kw(weather_full, n_modules, module).to_numpy(float)
        else:
            solar = np.zeros(len(weather_full))
        frame = pd.read_csv(out/f'Building_{building}.csv')
        frame['solar_generation'] = solar
        frame.to_csv(out/f'Building_{building}.csv', index=False, float_format='%.6f')
        pv_2023 = solar[:8760]*kwp/1000.0
        block_peaks = {str(m): float(max(0.0, (load - pv_2023)[(index_2023.month == m) & (peak_flag == 1)].max()))
                       for m in range(1, 13)}
        rule = design.get('bess_rule')
        rule_size = None
        v6_size = None
        if design['version'] == 'v6':
            import build_v6_parts as v6
            from uc3m.application.dataset import bess_sizing as bs
            ev_kwh = np.asarray(design['ev_planned_kwh_h'][building], dtype=float)[:8760]
            v6_size = v6.size_v6_bess(load, pv_2023, ev_kwh, peak_flag == 1,
                                      model=bs.select_catalog_model(bs.load_battery_catalog(BATTERY_CATALOG_PATH)),
                                      shift_fraction=float(rule['shave_fraction_of_peak_block']['value']),
                                      ev_charging_power_kw=float(ev_kwh.max()) if len(ev_kwh) else 0.0)
            bess = v6_size.capacity_kwh
            rule_size = {'capacity_kwh': bess, 'shaved_kw': v6_size.shaved_kw, 'nominal_power_kw': v6_size.nominal_power_kw,
                         'sizing_function': v6_size.sizing_function, 'units': v6_size.units, 'model': v6_size.model.name,
                         'decision': 'D-V6-30 dual-function BESS (surplus + EV, peak shave and shift)'}
        elif rule:
            rule_size = sd.bess_design_rule(max(block_peaks.values()), len(PEAK_BLOCK_HOURS), economics, rule)
            bess = rule_size['capacity_kwh']
        else:
            bess = sd.round_bess(lp['bess_kwh'])
        check = sd.prosumpy_check(load, pv_2023, bess, economics)
        config = schema['buildings'][f'Building_{building}']
        config['pv'] = {'type': 'citylearn.energy_model.PV', 'autosize': False, 'attributes': {'nominal_power': kwp}}
        bess_cfg = economics['bess']
        if bess > 0:
            config['electrical_storage'] = {'type': 'citylearn.energy_model.Battery', 'autosize': False, 'attributes': {
                'capacity': bess, 'nominal_power': round(bess/float(bess_cfg['max_discharge_time_h']['value']), 3),
                'efficiency': float(bess_cfg['charge_efficiency']['value'])*float(bess_cfg['discharge_efficiency']['value']),
                'depth_of_discharge': 1.0 - float(bess_cfg['minimum_soc_fraction']['value']),
                'initial_soc': float(bess_cfg['minimum_soc_fraction']['value']), 'loss_coefficient': 0.0,
                'capacity_loss_coefficient': 1e-5}}
            if rule:
                config['electrical_storage']['attributes'].update(sd.bess_rule_curves(
                    config['electrical_storage']['attributes']['efficiency'], rule))
            if v6_size is not None:   # the catalog model's own parameters (D-V6-30)
                config['electrical_storage']['attributes'].update(v6.bess_attributes(v6_size))
        else:
            config.pop('electrical_storage', None)
        annual_load = float(load.sum())
        rows[str(building)] = {
            'termination_condition': lp['termination_condition'], 'solve_seconds': lp['solve_seconds'],
            'price_usd_per_kwh': price,
            'price_source': {'source': 'Osinergmin sheets, sector IQUITOS, energy charge of the building tariff per '
                                       'month (without IGV), World Bank PEN/USD',
                             'tariff_by_month_2023': {f'{m:02d}': signals[building]['tariff_by_month'][(DESIGN_YEAR, m)]
                                                      for m in range(1, 13)}},
            'demand_charge_usd_kw_month_2023': {str(m): tariff['demand_charge'][m] for m in range(1, 13)},
            'roof_bound_kwp': roof, 'usable_area_fraction': usable,
            'roof_bound_basis': f'Area_Techada_m2 x {usable} (user decision: covered area used as available roof)',
            'pv_sizing_rule': 'roof' if roof_sized else 'lp_load_bounded',
            'pv_sizing_decision': 'SPEC-016 D-V6-73' if roof_sized else 'SPEC-014 D-M2-1',
            'pv_modules_roof': roof_count,
            # v6: the installed array is the roof; the LP optimum under the same bound is only an audit
            'roof_bound_binding': True if roof_sized else lp['pv_kwp'] >= roof - 1e-3,
            'lp_at_roof_bound': lp['pv_kwp'] >= roof - 1e-3,
            'load_bound_kwp': load_bound, 'max_pv_to_load_ratio': max_ratio,
            'binding_pv_bound': 'area' if roof_sized else sd.binding_pv_bound(lp['pv_kwp'], roof, load_bound),
            'pv_kwp_lp': lp['pv_kwp'], 'pv_modules_lp': n_lp, 'pv_modules': n_modules, 'pv_kwp': kwp, 'module_kwp': module_kwp,
            'bess_kwh_lp': lp['bess_kwh'], 'bess_kwh': bess,
            # v6: the catalog model's nominal power, the one in the schema; the shaving check normalizes with it
            'bess_kw': (round(v6_size.nominal_power_kw, 3) if v6_size is not None else
                        round(bess/float(bess_cfg['max_discharge_time_h']['value']), 3)) if bess else 0.0,
            'annual_load_kwh_2023': annual_load, 'peak_load_kw_2023': float(load.max()),
            'annual_pv_kwh_2023': float(pv_2023.sum()),
            'pv_to_load_ratio_2023': float(pv_2023.sum())/annual_load if annual_load else None,
            # hourly PV above the building load in 2023, before the BESS and the EVs take any of it
            'pv_surplus_over_load_kwh_2023': float(np.clip(pv_2023 - load, 0.0, None).sum()),
            'lp': {k: v for k, v in lp.items() if k not in ('solver', 'battery_net_out_kwh_series')},
            'demand_charge_status': design['tariff_validation']['capacity_component']['status'],
            'without_demand_charge': {k: no_demand.get(k) for k in ('termination_condition', 'pv_kwp', 'bess_kwh',
                                                                    'npc_usd')},
            'no_bess_monthly_peak_block_max_kw': block_peaks,
            'prosumpy': check}
        if rule_size:
            rows[str(building)]['bess_rule'] = rule_size
        bound_text = f'LP {lp["pv_kwp"]:.0f}' if roof_sized else f'load {load_bound:.0f}'
        log(f'B{building:02d}: PV {kwp:.1f} kWp (area {roof:.0f}, {bound_text}), BESS {bess:.1f} kWh, '
            f'PV/load {rows[str(building)]["pv_to_load_ratio_2023"]:.2f}')
    _write_json(out/'schema.json', schema)
    threshold = float(economics['sensitivity']['material_change_threshold_relative'])
    report = {'solver': os.environ.get('MICROGRIDS_SOLVER', sd.DEFAULT_SOLVER), 'design_year': DESIGN_YEAR,
              'bess_sizing': design['bess_rule']['rule'] if design.get('bess_rule') else 'microgrids_lp',
              'module': {k: module[k] for k in ('Vmpo', 'Impo', 'Area')}, 'reference_array_modules': reference_modules,
              'economics': economics, 'buildings': rows,
              'sensitivity': {'capex_relative_change': [round(s - 1.0, 2) for s in SENSITIVITY_SCALES],
                              **sd.sensitivity(base, scaled, threshold)},
              'formulation': 'external/MicroGrids LP (Model_Creation + Constraints) with the export term '
                             '(CHANGES.md#exportacion-red) and the hourly price + monthly peak-block demand '
                             'charge (CHANGES.md#tarifa-horaria-demanda)',
              'tariff': 'Osinergmin pliegos, sector IQUITOS, energy charge per hour and peak-block (18:00-23:00) '
                        'demand charge per month, without IGV; export credited at the energy charge'}
    _write_json(audit_dir/'der_sizing_microgrids.json', report)
    shutil.rmtree(workroot, ignore_errors=True)
    return report


def clean_orphans(out: Path, audit_dir: Path) -> None:
    """Original step: files not referenced by schema.json leave the dataset."""
    import clean_dataset_orphans as orphans
    _write_json(audit_dir/'orphaned_dataset_files_manifest.json',
                orphans.clean_dataset_orphans(out, audit_dir/'orphaned_dataset_files'))


def balance_checks(out: Path, targets):
    """Hourly closure of every billed component, with CityLearn's own COP and the machine baseline."""
    import distill_building_loads as dl
    schema = dl.load_schema(out)
    t_out = dl.load_weather(out)
    index = pd.date_range('2023-01-01', periods=len(t_out), freq='h', tz=TZ)
    stamps = [stamp.isoformat() for stamp in index]
    hourly = {b: list(zip(stamps, as_billed_load(out, b, schema, t_out)['total'].tolist())) for b in BUILDINGS}
    return cn.check_monthly_balance(hourly, targets)


def citylearn_balance(campaign_root: Path, targets, log):
    """No-control CityLearn simulation of the train split against the bills.

    No-control: battery and EV actions 0, washing machines started at the first hour
    of their window (the as-billed behaviour). Compared quantity per building and
    month: cooling + heating + DHW + non-shiftable + washing-machine electricity,
    i.e. net consumption without PV, BESS and EV.
    """
    from citylearn.citylearn import CityLearnEnv
    from uc3m.adapters.citylearn import fresh_observations as fo
    from uc3m.application.dataset import splits as sp
    dataset = campaign_root/'dataset'
    scratch = campaign_root/'audit'/'_balance_split'
    if scratch.exists():
        shutil.rmtree(scratch)
    sizes = fo.design_device_sizes(dataset)
    sp.materialize_splits(dataset, scratch, campaign_id='balance_check', fixed_devices=sizes)
    env = CityLearnEnv(str(scratch/'train_2023'/'schema.json'))
    env.reset()
    names = env.action_names
    from citylearn.v3.thermal import as_billed_cooling_action
    started = time.perf_counter()
    done = False
    while not done:   # D-V6-53: the air conditioning delivers the data's cooling, as billed
        actions = [[1.0 if 'washing_machine' in n else (as_billed_cooling_action(b) if n == 'cooling_device' else 0.0)
                    for n in agent] for b, agent in zip(env.buildings, names)]
        result = env.step(actions)
        done = bool(result[2]) if len(result) < 5 else bool(result[2] or result[3])
    elapsed = time.perf_counter() - started
    index = pd.date_range('2023-01-01', periods=8760, freq='h', tz=TZ)
    by_target = {(t.building_id, t.month): t for t in targets if t.year == 2023}
    report = {'split': 'train_2023', 'tolerance_relative': CITYLEARN_BALANCE_RTOL, 'simulation_seconds': round(elapsed, 1),
              'controller': 'no-control: storage/EV actions 0, washing machines start at window start',
              'compared_quantity': 'cooling+heating+dhw+non_shiftable+washing_machines electricity (no PV/BESS/EV)',
              'unsimulated_hours_note': 'CityLearn records time_steps - 1 transitions; the last train hour '
                                        '(2023-12-31 23:00) is not simulated, so December is compared on the '
                                        'simulated hours with the bill pro-rated by hours',
              'buildings': {}, 'peak_check': {}}
    originals = bi.originals_by_name(json.loads((dataset/'schema.json').read_text(encoding='utf-8')))   # D-V6-74
    for building in env.buildings:
        b = originals[building.name]
        series = sum(np.asarray(getattr(building, name), dtype=float)[:8760] for name in (
            'cooling_electricity_consumption', 'heating_electricity_consumption', 'dhw_electricity_consumption',
            'non_shiftable_load_electricity_consumption', 'washing_machines_electricity_consumption'))
        simulated_hours = len(series)  # CityLearn steps T-1 transitions: the final hour is not simulated
        months, peaks = [], []
        for month in range(1, 13):
            mask = (index.month == month)[:simulated_hours]
            simulated = float(series[mask].sum())
            target = by_target[(b, month)]
            hours = int(mask.sum())
            expected = target.energy_kwh*hours/int((index.month == month).sum())
            error = (simulated - expected)/expected
            months.append({'month': month, 'bill_kwh': target.energy_kwh, 'simulated_hours': hours,
                           'bill_kwh_for_simulated_hours': expected, 'citylearn_kwh': simulated,
                           'relative_error': error, 'relative_error_vs_full_bill': (simulated - target.energy_kwh)/target.energy_kwh,
                           'provenance': target.provenance})
            if target.load_factor and target.load_factor > 0 and target.provenance == 'measured':
                implied = target.energy_kwh/(target.load_factor*int(mask.sum()))
                peaks.append({'month': month, 'load_factor': target.load_factor, 'bill_implied_pmax_kw': implied,
                              'hourly_peak_kw': float(series[mask].max()),
                              'ratio_hourly_to_implied': float(series[mask].max())/implied})
        worst = max(abs(m['relative_error']) for m in months)
        report['buildings'][str(b)] = {'dataset_building': building.name, 'original_id': bi.original_label(b),
                                       'months': months, 'max_relative_error': worst,
                                       'passed': worst <= CITYLEARN_BALANCE_RTOL}
        ratios = [p['ratio_hourly_to_implied'] for p in peaks]
        report['peak_check'][str(b)] = {'months': peaks, 'ratio_min': min(ratios) if ratios else None,
                                        'ratio_max': max(ratios) if ratios else None}
    close = getattr(env, 'close', None)
    if callable(close):
        close()
    shutil.rmtree(scratch, ignore_errors=True)
    log(f'CityLearn no-control balance: {sum(r["passed"] for r in report["buildings"].values())}/{len(BUILDINGS)} within '
        f'{CITYLEARN_BALANCE_RTOL:.1%} ({elapsed:.0f} s)')
    return report


def delivered_fraction_worst_month(no_control: dict, rule: dict, shaved_kw: float) -> float:
    """Worst month of the shaving the battery delivers over what that month can shave: min(shaved_kw, the
    no-control peak-block import). A month whose whole peak-block import is below shaved_kw and goes to 0 delivers
    all it can (B02 in April 2023, 6.0 of 6.8 kW, read as 0.88 before 2026-11-08)."""
    fractions = []
    for month, peak in no_control.items():
        possible = min(float(shaved_kw), max(float(peak), 0.0))
        if possible <= 1e-9:
            continue
        fractions.append(min(1.0, (float(peak) - float(rule[month]))/possible))
    return min(fractions) if fractions else 1.0


def citylearn_peak_shaving(campaign_root: Path, der, log, design_rule=None):
    """CityLearn train-split check of every sized BESS: no control vs a peak-shaving rule.

    Rule: in the peak block (18:00-23:00) discharge what the no-control run imports above
    the monthly target (the LP's peak-block maximum, or the no-control maximum minus
    shaved_kw under a declared design rule); from 00:00 to 06:00 recharge evenly up to the
    state-of-charge ceiling; otherwise idle. CityLearn scales actions by nominal power.
    The rule knows the no-control series in advance: this checks what the battery can do,
    it is not a usable control policy. Recorded: monthly peak-block maximum import with
    and without the battery.
    """
    sized = {b: row for b, row in der['buildings'].items() if row['bess_kwh'] > 0}
    if not sized:
        log('peak-shaving check: no BESS sized by the LP in any building (nothing to verify)')
        return {'status': 'no_bess_sized', 'buildings': {}}
    from citylearn.citylearn import CityLearnEnv
    from uc3m.adapters.citylearn import fresh_observations as fo
    from uc3m.application.dataset import splits as sp
    dataset = campaign_root/'dataset'
    scratch = campaign_root/'audit'/'_peak_split'
    if scratch.exists():
        shutil.rmtree(scratch)
    sp.materialize_splits(dataset, scratch, campaign_id='peak_check', fixed_devices=fo.design_device_sizes(dataset))
    # der rows are keyed by the original inventory number (SPEC-016 D-V6-74)
    originals = {name: str(b) for name, b in
                 bi.originals_by_name(json.loads((dataset/'schema.json').read_text(encoding='utf-8'))).items()}
    index = pd.date_range(f'{DESIGN_YEAR}-01-01', periods=8760, freq='h')
    results, uncontrolled = {}, {}
    ceiling = float(design_rule['soc_ceiling']['value']) if design_rule else 1.0

    def month_target(key, month):
        block = (index[:len(uncontrolled[key])].month == month) & np.isin(index[:len(uncontrolled[key])].hour, PEAK_BLOCK_HOURS)
        if 'bess_rule' in sized[key]:
            return max(0.0, float(uncontrolled[key][block].max()) - sized[key]['bess_rule']['shaved_kw'])
        targets = sized[key]['lp']['monthly_peak_block_max_kw']
        return targets[str(month)] if str(month) in targets else targets[month]

    for mode in ('no_control', 'rule'):
        env = CityLearnEnv(str(scratch/'train_2023'/'schema.json'))
        env.reset()
        done = False
        while not done:
            t = env.time_step
            actions = []
            for building, names in zip(env.buildings, env.action_names):
                row = []
                for name in names:
                    value = 1.0 if 'washing_machine' in name else 0.0
                    if name == 'cooling_device':           # D-V6-53: as billed
                        from citylearn.v3.thermal import as_billed_cooling_action
                        value = as_billed_cooling_action(building)
                    key = originals[building.name]
                    if name == 'electrical_storage' and mode == 'rule' and key in sized:
                        capacity, nominal = sized[key]['bess_kwh'], sized[key]['bess_kw']
                        hour, month = index[t].hour, index[t].month
                        if hour in PEAK_BLOCK_HOURS:
                            value = -min(1.0, max(0.0, uncontrolled[key][t] - month_target(key, month))/nominal)
                        elif hour < 6:
                            storage = building.electrical_storage
                            soc = float(storage.soc[t - 1]) if t else float(storage.soc[0])
                            needed = max(0.0, ceiling - soc)*capacity/float(storage.round_trip_efficiency)
                            value = min(1.0, needed/(6 - hour)/nominal)
                    row.append(value)
                actions.append(row)
            result = env.step(actions)
            done = bool(result[2]) if len(result) < 5 else bool(result[2] or result[3])
        for building in env.buildings:
            key = originals[building.name]
            if key not in sized:
                continue
            results.setdefault(key, {})['dataset_building'] = building.name
            net = np.asarray(building.net_electricity_consumption, dtype=float)
            if mode == 'no_control':
                uncontrolled[key] = net
            hours = index[:len(net)]
            peaks = {str(m): float(net[(hours.month == m) & np.isin(hours.hour, PEAK_BLOCK_HOURS)].max())
                     for m in range(1, 13)}
            results.setdefault(key, {})[mode] = peaks
    shutil.rmtree(scratch, ignore_errors=True)
    for key, row in results.items():
        row['reduction_kw'] = {m: row['no_control'][m] - row['rule'][m] for m in row['no_control']}
        if 'bess_rule' in sized[key]:
            row['shaved_kw'] = sized[key]['bess_rule']['shaved_kw']
            row['delivered_fraction_worst_month'] = delivered_fraction_worst_month(row['no_control'], row['rule'],
                                                                                  row['shaved_kw'])
    log(f'peak-shaving check on {len(results)} BESS buildings')
    return {'status': 'checked', 'rule': citylearn_peak_shaving.__doc__.split('\n\n')[1].strip(), 'buildings': results}


def _q(name, value, origin, *, scope='district', unit='', source='', reason='', assumption=None, **extra):
    entry = {'name': name, 'scope': scope, 'value': value, 'unit': unit, 'origin': origin,
             'assumption': bool(assumption if assumption is not None else origin == 'assumption')}
    if source:
        entry['source'] = source
    if reason:
        entry['reason'] = reason
    entry.update(extra)
    return entry


def _from_config(name, entry, scope='district', unit=''):
    origin = entry.get('origin') or {'repository_example': 'cited', 'design_rule': 'design_rule',
                                     'assumption_pending_user_verification': 'assumption'}.get(entry.get('status'), 'assumption')
    if origin == 'cited' and entry.get('status') == 'repository_example':
        reason = 'upstream MicroGrids example value, not Iquitos data; to be verified by the user'
        return _q(name, entry['value'], 'assumption', scope=scope, unit=unit, source=entry.get('source', ''),
                  reason=reason, status=entry.get('status'))
    return _q(name, entry.get('value'), origin, scope=scope, unit=unit, source=entry.get('source', ''),
              reason=entry.get('reason', '') or ('see ' + entry.get('reference_to_verify', 'config')),
              assumption=entry.get('assumption'), status=entry.get('status'))


def provenance_quantities(design, targets, campaign_root):
    registry, economics = design['registry'], design['economics']
    q = []
    measured = sum(t.provenance == 'measured' for t in targets)
    q.append(_q('monthly_energy_targets', {'measured': measured, 'modeled': len(targets) - measured}, 'measured',
                unit='kWh/month', source='raw/buildingcsv/B_XX.csv and raw/thesis/resultados_preliminares.xlsx',
                method='measured bills; missing months modeled without crossing years (quality_flags.csv)'))
    q.append(_q('tou_scaling_rule', 'scale TOU blocks to the printed total when they differ by >2 % '
                '(ratio 0.5..2), else keep registers; a shifted printed-total column is never used',
                'user_decision', reason='owner decisions 2026-11-01 (d) and 2026-11-08 (D-V6-57)'))
    q.append(_q('weather', 'NASA POWER hourly', 'model', source='raw/weather/nasa_power_<year>_utc.json',
                unit='reanalysis', reason='reanalysis, not a local station'))
    q.append(_q('pen_per_usd', 'World Bank PA.NUS.FCRF', 'measured', source='raw/fx/worldbank_pa_nus_fcrf_per.json'))
    for entry in design['tariff_sources']:
        q.append(_q('tariff_sheet', entry['available_at'], 'cited', source=entry['source_uri'],
                    reason=entry['notes'], valid_from=entry['available_at'].split()[-1],
                    obtained_at=entry['obtained_at'], raw_file=entry['path']))
    searched = design['tariff_validation']['definitions_search_in_sheets']
    q.append(_q('tariff_peak_block_hours', list(PEAK_BLOCK_HOURS), 'assumption',
                reason='HP block 18:00-23:00, the block of the bills TOU registers; not defined in any of the '
                       f'{len(design["tariff_sources"])} downloaded Osinergmin sheets (keyword search: '
                       f'{searched["matches"]}); source in the tariff-options norm still to be obtained',
                searched_keywords=searched['keywords']))
    q.append(_q('tariff_present_in_peak_rule', '(E_peak/peak hours)/Pmax >= 0.5', 'assumption',
                reason='qualification of MT3/MT4/BT3/BT4 users; not defined in the downloaded sheets (only the '
                       'charge labels "presentes en punta" appear); Osinergmin tariff-options norm, to be verified'))
    capacity = design['tariff_validation']['capacity_component']
    q.append(_q('demand_charge_validation', capacity['status'], 'derived', source='audit/tariff_bill_validation.json',
                reason=capacity['note'] or 'per-building capacity coefficient consistent with the sheet x IGV'))
    q.append(_q('tariff_bill_exclusions', len(design['tariff_validation']['excluded']), 'derived',
                source='audit/tariff_bill_validation.json',
                reason='months flagged partial_month_suspect/printed_total_implausible or with recomputed/billed '
                       'outside 0.2..5 are excluded from the validation statistics, each with its reason'))
    q.append(_q('tariff_without_igv', True, 'design_rule',
                reason='CityLearn prices and MicroGrids costs use the sheet values without IGV (18 %)'))
    if 1 in BUILDINGS:   # D-V6-62
        q.append(_q('b01_tariff', B01_TARIFF_ASSUMPTION, 'assumption', scope='B01',
                    reason='no B01 bill; label of the project-generated B_01.csv'))
    q.append(_q('demand_charge_rule', 'monthly max grid import in 18:00-23:00 x (HP generation + HP distribution) '
                'for MT2/BT2 or (present-in-peak generation + distribution) for MT3/MT4/BT3/BT4', 'design_rule',
                reason='user decision: block tariff + demand; the multi-month distribution averaging '
                       'and off-peak qualification are not modeled'))
    summary = design['tariff_validation']['summary']
    q.append(_q('tariff_bill_validation', {b: round(r['median_abs_error_with_igv'], 4) for b, r in summary.items()},
                'derived', source='audit/tariff_bill_validation.json',
                reason='median absolute error of the recomputed bill (with IGV) vs TotalFacturado per building'))
    q.append(_q('pv_usable_area_rule', economics['pv']['usable_area_fraction']['value'], 'user_decision',
                source=economics['pv']['usable_area_fraction']['source'],
                reason='área techada usada como techo disponible (Area_Techada_m2 x 0.63, base generator rule)'))
    carbon = dict(design['carbon'])
    q.append(_q('carbon_intensity', carbon['value'], 'model', unit='kgCO2/kWh', source=_rel(EMISSIONS_PATH),
                reason=carbon['reason'], assumption=True, formula=carbon['formula'], inputs=carbon['inputs']))
    import yaml
    emissions = yaml.safe_load(EMISSIONS_PATH.read_text(encoding='utf-8'))
    for key in ('fuel', 'fuel_co2_emission_factor_kg_per_tj', 'net_thermal_efficiency'):
        q.append(_from_config(key, emissions[key]))
    q.append(_q('chilled_water_target_c', registry['chilled_water_target_c']['value'], 'assumption', unit='C',
                reason=registry['chilled_water_target_c']['reason']))
    schema = json.loads((Path(campaign_root)/'dataset'/'schema.json').read_text(encoding='utf-8'))
    dhw = '/'.join(f'B{b:02d}' for b in dhw_buildings(schema)) or 'no building of the site'
    q.append(_q('dhw_heater_efficiency', DHW_HEATER_EFFICIENCY, 'assumption',
                reason=f'distill_building_loads.COP_ACS_DEF; written as ElectricHeater efficiency for {dhw}'))
    cop = registry['cooling_cop_design']
    chilled = registry['chilled_water_target_c']['value']
    eta = round(cop['value']*(registry['reference_outdoor_temperature_c'] - chilled)/(chilled + 273.15), 6)
    reference_c = registry['reference_outdoor_temperature_c']
    q.append(_q('cooling_cop_design', cop['value'], 'cited' if cop['origin'] == 'cited' else 'assumption',
                reason=cop['reason'], source=cop.get('source') or _rel(REGISTRY_PATH), status=cop['origin']))
    q.append(_q('cooling_efficiency', eta, 'model', assumption=True,
                reason=f'eta = COP_design {cop["value"]} x ({reference_c} - {chilled})/({chilled} + 273.15), one value '
                       'for every building (SPEC-016 D-V6-76 (4), D-V6-78)',
                formula='CityLearn HeatPump cop = eta (T_target+273.15)/(T_out - T_target)'))
    norms = yaml.safe_load(HVAC_NORMS_PATH.read_text(encoding='utf-8'))
    occupancy = norms['occupancy']
    q.append(_q('occupancy_density', {k: occupancy[k] for k in ('rd', 'rp', 'ra')}, 'assumption',
                unit='people/100 m2; l/s per person; l/s per m2', source=occupancy['source'], status=occupancy['origin'],
                reason='SPEC-016 D-V6-76 (2): one density per area for every building, modulated by its own schedule; '
                       'the citation is pending the owner (every density of EM.030 Table 01 is a row of a space type)'))
    q.append(_q('cooling_set_point_c', norms['indoor_design']['t_c'], 'cited', unit='C',
                source=norms['indoor_design']['source'], reason='SPEC-016 D-V6-76 (4): 24 C for every building'))
    operation_audit_path = Path(campaign_root)/'audit'/'building_operation.json'
    operations = json.loads(operation_audit_path.read_text(encoding='utf-8'))['buildings']
    for name, row in operations.items():
        q.append(_q('operation', {k: row[k] for k in ('open_h', 'close_h', 'open_days', 'holidays_open')},
                    'assumption', scope=row['original_id'], source='audit/building_operation.json',
                    reason=f"SPEC-016 D-V6-76 (1): {row['method']}; fit error {row['fit_error']}",
                    dataset_building=name, passes_schedule_gate=row['passes_schedule_gate']))
    for b, row in registry['buildings'].items():
        if row.get('dhw'):
            q.append(_q('dhw_kwh_thermal_day', row['dhw']['daily_kwh_thermal'], 'assumption', scope=f'B{int(b):02d}',
                        unit='kWh/day', reason=row['dhw']['reason'], status=row['dhw']['origin'],
                        nominal_power_kw=row['dhw']['nominal_power_kw']))
    for group, names in (('pv', ('capex_usd_per_wp', 'om_fraction_of_capex_per_year', 'lifetime_years')),
                         ('bess', ('capex_usd_per_wh', 'om_fraction_of_capex_per_year', 'replacement_year',
                                   'charge_efficiency', 'discharge_efficiency', 'minimum_soc_fraction',
                                   'max_charge_time_h', 'max_discharge_time_h')),
                         ('project', ('discount_rate', 'project_years', 'fraction_funded_by_loan'))):
        for name in names:
            q.append(_from_config(f'{group}_{name}', economics[group][name]))
    rule = design.get('bess_rule')
    if rule:
        q.append(_q('bess_design_rule', rule['rule'], 'user_decision', source=rule['source'],
                    reason=' '.join(rule['formula'].split())))
        q.append(_from_config('bess_shave_fraction_of_peak_block', rule['shave_fraction_of_peak_block']))
    export = economics['export']
    q.append(_q('export_credit_rule', {'price_ratio_to_purchase': export['price_ratio_to_purchase'],
                                       'curtailment_allowed': export['curtailment_allowed']},
                'user_decision', source=export['source'], reason=' '.join(export['reason'].split())))
    q.append(_q('export_settlement_citylearn', EXPORT_SETTLEMENT, 'user_decision',
                source=('SPEC-016 D-V6-69 (owner 2026-12-04); tools/dataset/export_tariff_periods.yaml; schema.json '
                        'export_tariff and community_market.enabled = false'),
                reason='imported energy at the building purchase price of each hour, exported energy at the export '
                       'price series electricity_export_pricing (generation component: Osinergmin PEMP of Electro '
                       'Oriente MT, 048-2025-OS/CD and 070-2026-OS/CD), never at the purchase price; a design '
                       'assumption without a legal basis in force (draft DG regulation RM 439-2024-MINEM/DM, art. '
                       '13.2.c). CityLearn settles it in citylearn/building.py update_variables through '
                       'citylearn/v3/export_tariff.py; no local peer market is simulated because none is documented '
                       'for Iquitos. Datasets without export_tariff (trial14 and earlier) kept '
                       'net_billing_at_hourly_purchase_price'))
    q.append(_q('grid_supply_mapping', economics['grid_supply_mapping']['description'], 'design_rule',
                reason='MicroGrids generator stands for the public grid'))
    for b, row in design['der']['buildings'].items():
        scope = f'B{int(b):02d}'
        q.append(_q('pv_kwp', row['pv_kwp'], 'model', scope=scope, unit='kWp', assumption=True,
                    source='audit/der_sizing_microgrids.json',
                    reason='MicroGrids LP optimum on pvlib AC per kWp and the 2023 as-billed load; depends on '
                           'assumed economics; upper bound = covered built area (not a roof survey)'))
        if rule:
            q.append(_q('bess_kwh', row['bess_kwh'], 'design_rule', scope=scope, unit='kWh', assumption=True,
                        source=_rel(BESS_RULE_PATH), reason='declared peak-block shaving rule, not an economic '
                        f'optimum; the LP optimum was {row["bess_kwh_lp"]:.1f} kWh; capability checked in CityLearn '
                        '(audit/bess_peak_shaving_check.json)'))
        else:
            q.append(_q('bess_kwh', row['bess_kwh'], 'model', scope=scope, unit='kWh', assumption=True,
                        source='audit/der_sizing_microgrids.json', reason='MicroGrids LP optimum; verified with prosumpy'))
        q.append(_q('energy_price_usd_per_kwh', row['price_usd_per_kwh'], 'derived', scope=scope,
                    source=row['price_source']['source']))
    q.extend(ev_provenance_quantities(design['version'], BUILDINGS, _ev_fleet(campaign_root, design['version'])))
    return q


def _ev_fleet(campaign_root, version):
    """The v6 fleet the builder wrote (audit/ev_fleet_v6.json); None for v5."""
    path = Path(campaign_root)/'audit'/'ev_fleet_v6.json'
    return json.loads(path.read_text(encoding='utf-8')) if version == 'v6' else None


def quality_flags(targets, weather_gaps, bess_method='MicroGrids LP, verified with prosumpy dispatch_max_sc', *,
                  version='v5', buildings=None, fleet=None):
    buildings = tuple(BUILDINGS if buildings is None else buildings)
    ev_status, ev_method = ev_sessions_flag(version, buildings, fleet)
    if version == 'v6':
        machines = ('controlled_machines', 'removed', 'SPEC-016 D-V6-1: no shiftable machine; its energy stays in '
                                                      'the non-shiftable load')
        demand = ('demand_charge', 'cited', 'peak-block (18:00-23:00) capacity charge of the sheet; written to '
                                            'bill_tariff_Building_<b>.csv for the v3 layer (SPEC-016 D-V6-8, '
                                            'FR-016.7) and used by the MicroGrids sizing')
    else:
        machines = ('controlled_machines', 'modeled', 'registry cycle energy, subtracted from the bill')
        demand = ('demand_charge', 'cited', 'peak-block (18:00-23:00) capacity charge of the sheet; used by '
                                            'the MicroGrids sizing, not by CityLearn')
    rows = [{'scope': f'B{t.building_id:02d}', 'period': f'{t.year}-{t.month:02d}', 'variable': 'monthly_energy',
             'status': t.provenance, 'method': t.method, 'fit_scope': t.fit_scope,
             'flags': '|'.join(t.flags), 'inputs': '|'.join(t.inputs)} for t in targets]
    for year, gaps in weather_gaps.items():
        for column, count in gaps.items():
            rows.append({'scope': 'district', 'period': str(year), 'variable': column, 'status': 'interpolated',
                         'method': f'linear, gaps <= {MAX_FILLED_GAP_HOURS} h', 'fit_scope': 'same_year',
                         'flags': f'{count} hours', 'inputs': 'NASA POWER'})
    modeled_layers = [('pv_generation', 'modeled', 'pvlib ModelChain SAPM on observed-year NASA POWER; kWp from the MicroGrids LP'),
                      ('bess_sizing', 'modeled', bess_method),
                      ('ev_sessions', ev_status, ev_method),
                      machines,
                      ('carbon_intensity', 'modeled', 'constant IPCC 2006 gas/diesel oil factor / assumed efficiency'),
                      ('electricity_pricing', 'cited', 'Osinergmin sheets sector IQUITOS, energy charge of each '
                                                       'building tariff (peak = off-peak in Iquitos), no IGV, '
                                                       'World Bank annual PEN/USD'),
                      demand]
    rows.extend({'scope': 'district', 'period': '2023-2025', 'variable': name, 'status': status,
                 'method': method, 'fit_scope': 'documented_assumption', 'flags': '', 'inputs': ''}
                for name, status, method in modeled_layers)
    return pd.DataFrame(rows)


THERMAL_BOUND_DECISIONS_PATH = Path(__file__).resolve().parent/'thermal_bound_decisions.yaml'


def _rel_or_abs(path: Path) -> str:
    try:
        return _rel(path)
    except ValueError:
        return str(path)


def thermal_bounds_gate(calibration: dict, audit_dir: Path, decisions_path: Path = None) -> bool:
    """SPEC-016 D-V6-65: True when every 5R1C parameter at a calibration bound is a physical limit or declared.

    Writes audit/thermal_bounds_gate.json with the bounds, their sources, each hit and its classification."""
    import distill_building_loads as dl

    decisions_path = Path(decisions_path or THERMAL_BOUND_DECISIONS_PATH)
    bounds, sources = dl.load_thermal_bounds()
    declared = ((yaml.safe_load(decisions_path.read_text(encoding='utf-8')) or {}).get('buildings') or {}
                if decisions_path.exists() else {})
    declared = {str(k): v for k, v in declared.items()}
    hits, physical, undeclared = {}, {}, {}
    for building, row in calibration.items():
        statistics = row.get('statistics', {})
        sides = statistics.get('at_bound_side') or {name: None for name in statistics.get('at_bound', [])}
        if not sides:
            continue
        hits[building] = sides
        for name, side in sides.items():
            if side is not None and (sources.get(name) or {}).get('physical_side') == side:
                physical.setdefault(building, []).append(name)
            elif name not in ((declared.get(str(building)) or {}).get('parameters') or []):
                undeclared.setdefault(building, []).append(name)
    _write_json(audit_dir/'thermal_bounds_gate.json', {
        'bounds': {k: list(v) for k, v in bounds.items()}, 'bounds_sources': sources,
        'at_bound': hits, 'physical_limit': physical, 'declared': {b: declared[b] for b in hits if b in declared},
        'undeclared': undeclared, 'decisions_file': _rel_or_abs(decisions_path), 'passed': not undeclared})
    return not undeclared


def bess_rule_applies(args) -> bool:
    """The BESS is sized by the declared rule (flag, or always in v6 by D-V6-30); then its peak-shaving gate runs."""
    return bool(args.bess_design_rule) or args.dataset_version == 'v6'


def main(argv=None):
    import hashlib
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--storage-alias', required=True)
    parser.add_argument('--fx-from', default=None,
                        help='World Bank PA.NUS.FCRF response already downloaded by an earlier build (raw/fx/...json); '
                             'used instead of the API, with its origin and sha256 in the provenance')
    parser.add_argument('--tariffs-from', default=None,
                        help='raw/osinergmin folder of an earlier build: its IQUITOS sheets are copied instead of '
                             'downloaded (owner 2026-12-05, page answered 504), each checked and with its sha256')
    parser.add_argument('--bess-design-rule', action='store_true',
                        help=f'size every BESS with {BESS_RULE_PATH.name} instead of the MicroGrids LP optimum')
    parser.add_argument('--dataset-version', choices=('v6',), default='v6',
                        help='v6: SPEC-016 pieces (physical distillation, no washing machines, EV queue fleet, '
                             'bill tariff files, peak contrast). v5 needed the building-type registry that SPEC-016 '
                             'D-V6-76 removed; it is no longer built')
    args = parser.parse_args(argv)
    from uc3m.application.training.layout import storage_label
    campaign_root = ROOT/'data/campaigns'/storage_label(args.storage_alias)
    if campaign_root.parent.resolve() != ROOT.resolve()/'data'/'campaigns':
        raise SystemExit('data/campaigns resolves outside the repository; nothing written')
    if campaign_root.exists():
        raise SystemExit(f'{_rel(campaign_root)} already exists; choose a new campaign alias')
    raw_dir, audit_dir = campaign_root/'raw', campaign_root/'audit'
    raw_dir.mkdir(parents=True)
    log = lambda message: print(f'[{datetime.now().strftime("%H:%M:%S")}] {message}', flush=True)  # noqa: E731
    import size_der_microgrids as sd
    design = {'registry': load_registry(), 'economics': sd.load_economics(ECONOMICS_PATH),
              'version': args.dataset_version}
    if args.dataset_version == 'v6':
        global B01_TARIFF_ASSUMPTION
        import yaml
        design['b01_rules'] = yaml.safe_load(B01_SYNTHETIC_PATH.read_text(encoding='utf-8'))
        B01_TARIFF_ASSUMPTION = design['b01_rules']['tariff']['value']  # P-V6-19: one tariff for bill and price
    # The EV design read by this version: the v6 fleet (SPEC-016) or the v5 B01 pilot.
    # Every configuration file the build reads, so that config_hash and generator_hash change with any of them.
    # v6 also reads ev_pilot.yaml (battery and charger inherited by D-V6-34) and the battery catalog of the BESS rule.
    design_inputs = [REGISTRY_PATH, ECONOMICS_PATH, EV_V6_PATH if args.dataset_version == 'v6' else EV_PILOT_PATH,
                     EMISSIONS_PATH, B01_SYNTHETIC_PATH, DATASET_GATES_PATH, HVAC_NORMS_PATH, HOLIDAYS_PATH,
                     SITE_CONFIG_PATH]
    if args.dataset_version == 'v6':
        design_inputs += [EV_PILOT_PATH, BATTERY_CATALOG_PATH, EV_PILOT_BY_USE_PATH]
    limitations = site_limitations(args.dataset_version, BUILDINGS)
    bess_parameter = 'MicroGrids LP with hourly tariff and peak-block demand charge; prosumpy and CityLearn peak-shaving checks'
    bess_method = 'MicroGrids LP, verified with prosumpy dispatch_max_sc'
    if bess_rule_applies(args):  # v6: D-V6-30 uses the rule's shave fraction
        import yaml
        design['bess_rule'] = yaml.safe_load(BESS_RULE_PATH.read_text(encoding='utf-8'))
        design_inputs.append(BESS_RULE_PATH)
        fraction = design['bess_rule']['shave_fraction_of_peak_block']['value']
        bess_parameter = (f'declared rule {design["bess_rule"]["rule"]}: shave {fraction} of each building peak-block '
                          'import; prosumpy and CityLearn peak-shaving checks')
        bess_method = f'declared rule {design["bess_rule"]["rule"]} ({fraction} of the peak block), not an LP optimum'
        limitations = [text.replace('PV and BESS are a declared design scenario sized by the MicroGrids LP',
                                    'PV is a declared design scenario sized by the MicroGrids LP') for text in limitations]
        limitations.append(f'BESS replaces the MicroGrids optimum with a declared design rule ({fraction} of each '
                           'building peak-block import, owner decision 2026-11-02): it is a scenario, not an economic '
                           'optimum and larger than what the LP chose. The percentage and the formula are project '
                           'design choices, not taken from the literature. Battery curves are fixed at the midpoints '
                           'of the CityLearn default draw, not a measured product.')

    entries = stage_billing(raw_dir)
    weather, weather_entries, weather_gaps = stage_weather(raw_dir)
    fx, fx_entry = stage_exchange_rate(raw_dir, Path(args.fx_from) if args.fx_from else None)
    sheets, tariff_entries = stage_tariffs(raw_dir, Path(args.tariffs_from) if args.tariffs_from else None)
    design['sheets'] = sheets
    design['tariff_sources'] = tariff_entries
    sources = pv.audit_raw_sources(entries + weather_entries + [fx_entry] + tariff_entries, root=ROOT)
    provenance = {**sources.as_dict(), 'campaign_id': args.campaign_id, 'billing_currency': BILLING_CURRENCY,
                  'external_modules': EXTERNAL_MODULES,
                  'dataset_currency': 'USD', 'pen_per_usd': fx, 'time_zone': TZ,
                  'design_inputs': [_rel(p) for p in design_inputs],
                  'excluded_inputs': ['CityLearn/data/datasets/citylearn_iquitos_2023_2025', 'outputs/', '.cache/weather'],
                  'limitations': limitations}
    _write_json(campaign_root/'provenance.json', provenance)
    log(f'{len(sources.sources)} raw sources audited')

    measured, targets = monthly_targets(raw_dir)
    # SPEC-016 D-V6-76: each building's schedule, refit on the raw bills of this campaign and checked against the
    # registry, before any hourly file is generated.
    design['holidays'] = frozenset(site_holidays(YEARS, load_holiday_config(HOLIDAYS_PATH)))
    months_by_building = {b: bill_months(targets, b) for b in BUILDINGS}
    fits = infer_operations(targets, design['registry'], design['holidays'])
    design['operations'] = resolve_operations(design['registry'], fits)
    audit_dir.mkdir(parents=True, exist_ok=True)
    design['operation_audit'] = operation_audit(design['registry'], fits, design['operations'], design['holidays'],
                                                months_by_building)
    _write_json(audit_dir/'building_operation.json', design['operation_audit'])
    log('building schedules inferred from the bills (D-V6-76): ' + ', '.join(
        f"{row['original_id']} {row['open_h']:02d}-{row['close_h']:02d} {len(row['open_days'])}d"
        f"{'+hol' if row['holidays_open'] else ''}{'' if row['passes_schedule_gate'] else ' FAIL'}"
        for row in design['operation_audit']['buildings'].values()))
    # Once the targets exist, the limitation on modeled months states whether any month is modeled.
    modeled = sum(t.provenance == 'modeled' for t in targets)
    if modeled == 0:
        limitations = [MEASURED_MONTHS_LIMITATION if text == MODELED_MONTHS_LIMITATION else text for text in limitations]
    provenance['limitations'] = limitations
    tariffs = read_tariffs(raw_dir)
    import osinergmin_pliegos as op
    details = bill_details(raw_dir)
    full_index = hourly_index(YEARS, TZ)
    design['tariff_signals'] = tariff_signals(full_index, sheets, details, tariffs, fx)
    coverage = {f'{y}-{m:02d}': op.sheet_for_month(sheets, y, m).isoformat() for y in YEARS for m in range(1, 13)}
    validation = tariff_bill_validation(measured, details, sheets, raw_dir)
    validation['sheet_in_force_on_day_1'] = coverage
    _write_json(audit_dir/'tariff_bill_validation.json', validation)
    busbar_report = tc.tariff_crosscheck_audit(BUSBAR_CSV, sheets)
    _write_json(audit_dir/'tariff_crosscheck.json', busbar_report)
    design['tariff_validation'] = validation
    log(f'{len(sheets)} Osinergmin sheets; {len(validation["rows"])} bills recomputed')
    generator_hash = hash_files(ROOT, [ROOT/'tools/dataset'/name for name in (
        'build_fresh_campaign_dataset.py', 'generate_iquitos_dataset.py', 'distill_building_loads.py',
        'buildingcsv_inputs.py', 'fix_solar_pvlib.py', 'dimension_ev_chargers.py', 'sync_controlled_machines.py',
        'fix_schema_cooling.py', 'size_der_microgrids.py', 'osinergmin_pliegos.py', 'building_ids.py',
        'build_v6_parts.py', 'write_ev_v6.py')]
        + [ROOT/'uc3m/application/dataset'/name for name in ('construction.py', 'operation.py', 'holidays.py',
                                                             'hvac_capacity.py', 'ev_queue.py', 'ev_sizing.py',
                                                             'site.py')]
        + design_inputs
        + [MICROGRIDS/name for name in ('Model_Creation.py', 'Constraints.py', 'Initialize.py', 'Model_Resolution.py')],
        normalize_newlines=True)
    # SPEC-016 D-V6-74: map dataset name -> original ID, fixed by the inventory order before the build
    id_map_record = None
    if design['version'] == 'v6':
        map_path, map_sha = bi.write_map(audit_dir, BUILDINGS)
        id_map_record = {'path': map_path.relative_to(campaign_root).as_posix(), 'sha256': map_sha,
                         'decision': bi.DECISION}
    config = cn.DatasetBuildConfig(campaign_id=args.campaign_id, years=YEARS, buildings=BUILDINGS,
                                   generation_seed=0, currency='USD', time_zone=TZ, parameters={
                                       'seed_policy': 'fixed per building id in the generators',
                                       'pv_capacity': pv_capacity_parameter(design['version']),
                                       'bess': bess_parameter,
                                       'ev': ev_parameter(args.dataset_version, BUILDINGS),
                                       'carbon': 'constant (configs/dataset/grid_emissions.yaml)',
                                       'tou_rule': 'scale to printed total (0.5..2), else keep registers; '
                                                   'registers when the printed column is shifted (D-V6-57)',
                                       'weather': 'NASA POWER hourly UTC->America/Lima, observed years',
                                       'pricing': 'Osinergmin sheets sector IQUITOS, energy charge of each '
                                                  'building tariff per month, no IGV, PEN->USD (World Bank annual)',
                                       'peak_to_offpeak_ratio': PEAK_TO_OFFPEAK_RATIO_ASSUMPTION,
                                       'building_operation': {
                                           'rule': 'own schedule of every building inferred from its bills, no '
                                                   'building type (SPEC-016 D-V6-76)',
                                           'audit': 'audit/building_operation.json',
                                           'audit_sha256': hashlib.sha256(
                                               (audit_dir/'building_operation.json').read_bytes()).hexdigest()},
                                       'external_modules': EXTERNAL_MODULES,
                                       **({'building_id_map': id_map_record} if id_map_record else {})})
    manifest = cn.build_dataset(sources, config, campaign_root/'dataset', project_root=ROOT,
                                generator=make_generator(weather, measured, targets, tariffs, fx,
                                                         raw_dir, audit_dir, log, design),
                                targets=targets, generator_hash=generator_hash,
                                balance=balance_checks, limitations=limitations)
    if id_map_record:   # D-V6-74: the map's sha256 in the build manifest (also inside its config_hash)
        manifest_path = campaign_root/'dataset_build_manifest.json'
        written = json.loads(manifest_path.read_text(encoding='utf-8'))
        written['building_id_map'] = id_map_record
        manifest_path.write_bytes(json.dumps(written, indent=2).encode('utf-8'))
    quality_flags(targets, weather_gaps, bess_method, version=design['version'], buildings=BUILDINGS,
                  fleet=_ev_fleet(campaign_root, design['version'])).to_csv(campaign_root/'quality_flags.csv', index=False)
    failed = [c for c in manifest.balance_checks if not c['passed']]
    simulated = citylearn_balance(campaign_root, targets, log)
    _write_json(audit_dir/'citylearn_balance.json', simulated)
    shaving = citylearn_peak_shaving(campaign_root, design['der'], log, design.get('bess_rule'))
    _write_json(audit_dir/'bess_peak_shaving_check.json', shaving)
    provenance['quantities'] = provenance_quantities(design, targets, campaign_root)
    _write_json(campaign_root/'provenance.json', provenance)
    schema = json.loads((campaign_root/'dataset'/'schema.json').read_text(encoding='utf-8'))
    gates = {'hourly_balance': not failed,
             'citylearn_balance': all(r['passed'] for r in simulated['buildings'].values()),
             'microgrids_optimal': all(r['termination_condition'] == 'optimal'
                                       for r in design['der']['buildings'].values()),
             'ev_pilot_only': ev_pilot_only_gate(schema, BUILDINGS),   # v5 only; v6 replaces it below
             'tariff_history_complete': len(coverage) == 36,
             'tariff_crosscheck': tc.tariff_crosscheck_gate(busbar_report),
             'pv_to_load_bounded': sd.pv_to_load_gate(design['der']['buildings'],
                                                      design['economics']['pv']['max_pv_to_load_ratio']['value']),
             'csv_integrity': json.loads((audit_dir/'csv_integrity_manifest.json').read_text(encoding='utf-8'))['status'] == 'ok',
             'bess_verified': shaving['status'] in ('no_bess_sized', 'checked')}
    # SPEC-017 FR-017.4: the dataset only counts as created if the CityLearn v3 layer loads it, meets the
    # backend contract and every registered MADRL backend's own adapter steps on it.
    from citylearn.v3.backend_contract import operational_gate
    operational = operational_gate(campaign_root/'dataset'/'schema.json', steps=2, seed=0)
    _write_json(audit_dir/'v3_operational_gate.json',
                {'passed': operational.passed, 'failures': operational.failures, 'backends': operational.backends,
                 'n_agents': operational.contract.n_agents if operational.contract else 0})
    gates['v3_operational'] = operational.passed
    pending_decisions = {}
    if design['version'] == 'v6':
        # v6 replaces the B01 pilot with the EV queue fleet: every building has the chargers of its plan.
        fleet = json.loads((audit_dir/'ev_fleet_v6.json').read_text(encoding='utf-8'))
        gates.pop('ev_pilot_only')
        # SPEC-016 D-V6-73: PV sized by the roof; PV/load <= 1.0 (SPEC-014 D-M2-1) no longer applies to v6
        gates.pop('pv_to_load_bounded')
        gates['pv_roof_sized'] = sd.pv_roof_sized_gate(design['der']['buildings'])
        gates['ev_fleet_written'] = all(len(schema['buildings'][bi.dataset_name(schema, b)].get('chargers', {}))
                                        == fleet[str(b)]['chargers'] for b in BUILDINGS)
        # SPEC-016 D-V6-88, D-V6-89, D-V6-90 and D-V6-97: the EV layer of the pilot, checked on what was written
        from uc3m.application.dataset import ev_gates as eg
        from uc3m.application.dataset import ev_sizing as es
        minimum = es.load_ev_rules(EV_V6_PATH)['pilot_minimum']
        ev_layer = eg.ev_layer_gates(schema, fleet, campaign_root/'dataset', min_vehicles=int(minimum['vehicles']),
                                     min_sockets=int(minimum['sockets']))
        _write_json(audit_dir/'ev_layer_gates.json', ev_layer)
        gates.update({name: bool(row['passed']) for name, row in ev_layer.items()})
        import distill_building_loads as dl
        contrast = v6_peak_contrast(campaign_root/'dataset', schema, dl.load_weather(campaign_root/'dataset'),
                                    targets, design)
        _write_json(audit_dir/'peak_contrast.json', contrast)
        # FR-016.8 and D-V6-47: every measured month of the design year inside the threshold after re-distillation
        gates['peak_contrast'] = bool(contrast['summary']['passed'])
        # D-V6-60: the owner's range in the operating hours of each building function
        import build_v6_parts as v6
        limits = yaml.safe_load(DATASET_GATES_PATH.read_text(encoding='utf-8'))['indoor_temperature']
        indoor = v6.indoor_temperature_gate(campaign_root/'dataset', schema, buildings=BUILDINGS, operating=design['open_masks'],
                                            low_c=limits['low_c']['value'], high_c=limits['high_c']['value'],
                                            outdoor_c=pd.read_csv(campaign_root/'dataset'/'weather.csv')['outdoor_dry_bulb_temperature'].to_numpy(dtype=float),
                                            off_hours_excess_c=limits['off_hours_excess_c']['value'])
        _write_json(audit_dir/'indoor_temperature_gate.json', indoor)
        gates['indoor_temperature_in_range'] = bool(indoor['passed'])
        # Audit 2026-12-04 (SPEC-016 D-V6-65): the 5R1C was fitted inside the declared bounds with their citation
        # (tools/dataset/thermal_envelope_bounds.yaml). A parameter at a bound that the file marks as physical
        # (conditioned fraction 1.0, aperture 0.0) is a physical limit; any other bound hit needs a declaration per
        # building in tools/dataset/thermal_bound_decisions.yaml. None is invented by the build.
        calibration = json.loads((audit_dir/'thermal_calibration.json').read_text(encoding='utf-8'))
        gates['thermal_bounds_decided'] = thermal_bounds_gate(calibration, audit_dir)
        # SPEC-016 D-V6-76: the schedule of every building reproduces its own bills (FEMP/G14 monthly criteria)
        schedule_gate = schedule_gate_by_building(design['operation_audit'], contrast)
        _write_json(audit_dir/'schedule_gate.json', schedule_gate)
        gates['schedule_reproduces_bill'] = all(row['passed'] for row in schedule_gate['buildings'].values())
        if schedule_gate['declared_limitations']:          # D-V6-81: named in the acceptance, never hidden
            limitations.append('Declared limitation (SPEC-016 D-V6-81, owner 2026-12-05): the schedules of '
                               + ', '.join(schedule_gate['declared_limitations']) + ' do not reproduce their '
                               'monthly peak-block energy within FEMP M&V 4.0 Table 4-2 and no public source gives '
                               'them; they are the best bill fit, their error is in audit/schedule_gate.json and '
                               'their generated peak passes the peak contrast.')
        pending_decisions.update(pending_owner_decisions(design['registry']))
        gates['every_building_g2v_and_v2g'] = all(
            any(c['hardware'].get('direction') == 'unidirectional' for c in schema['buildings'][name].get('chargers', {}).values())
            and any(c['hardware'].get('direction') != 'unidirectional' for c in schema['buildings'][name].get('chargers', {}).values())
            for name in schema['buildings'])
    if bess_rule_applies(args):          # a v6 build without the flag dropped this gate (trial6, 2026-11-07)
        gates['bess_rule_shaves_peak'] = (
            shaving['status'] == 'checked' and len(shaving['buildings']) == len(BUILDINGS)
            and all(row['delivered_fraction_worst_month'] >= BESS_RULE_MIN_DELIVERED
                    for row in shaving['buildings'].values()))
    acceptance = {'campaign_id': args.campaign_id, 'dataset_hash': manifest.dataset_hash,
                  'source_manifest_hash': sources.manifest_hash, 'balance_checks': len(manifest.balance_checks),
                  'balance_failures': failed[:50], 'balance_failure_count': len(failed),
                  'modeled_monthly_targets': sum(t.provenance == 'modeled' for t in targets),
                  'measured_monthly_targets': sum(t.provenance == 'measured' for t in targets),
                  'gates': gates, 'dataset_verified': all(gates.values()), 'limitations': limitations,
                  'dataset_version': design['version'], 'pending_owner_decisions': pending_decisions,
                  **({'building_id_map': id_map_record} if id_map_record else {}),
                  'checked_at': datetime.now(timezone.utc).isoformat()}
    _write_json(campaign_root/'dataset_acceptance.json', acceptance)
    log(f'dataset_hash={manifest.dataset_hash} gates={gates} dataset_verified={acceptance["dataset_verified"]}')
    return 0 if acceptance['dataset_verified'] else 3


MODELED_MONTHS_LIMITATION = ('Missing months are modeled within the same year; hourly shapes are generated from '
                             'each building\'s own schedule inferred from its bills (SPEC-016 D-V6-76), not measured.')
MEASURED_MONTHS_LIMITATION = ('Every monthly target is measured (no modeled month); hourly shapes are generated from '
                              'each building\'s own schedule inferred from its bills (SPEC-016 D-V6-76: no building '
                              'type; audit/building_operation.json gives each schedule, its fit error and its '
                              'alternatives), not measured.')


# Cloned modules the build uses and what for (coordinator, 2026-12-05): declared in provenance.json and the build
# config of every dataset.
EXTERNAL_MODULES = {
    'pvlib': 'PV generation: SAPM ModelChain in tools/dataset/fix_solar_pvlib.py and size_der_microgrids.py',
    'external/MicroGrids': 'LP that sizes PV and BESS under the roof bound; kept as an audit in v6 '
                           '(audit/der_sizing_microgrids.json pv_kwp_lp, bess_kwh_lp)',
    'external/prosumpy': 'verification of the sized BESS with dispatch_max_sc (der_sizing_microgrids.json prosumpy)',
    'external/evcc': 'reference only for the charger loadpoint (minimum/maximum current and phases, '
                     'configs/dataset/ev_v6.yaml min_current_a); not a sizing engine',
}


def pending_owner_decisions(registry):
    """Values of the build that wait for the owner (origin assumption_pending_user_verification), by name."""
    pending = {}
    norms = yaml.safe_load(HVAC_NORMS_PATH.read_text(encoding='utf-8'))
    if norms['occupancy'].get('origin') == 'assumption_pending_user_verification':
        pending['occupancy_density'] = ('SPEC-016 D-V6-76 (2): one density per area for every building; the repository '
                                        'cites none that is not a row of a space type (EM.030 Table 01); provisional '
                                        f"row {norms['occupancy']['row']!r}")
    if registry['cooling_cop_design'].get('origin') == 'assumption_pending_user_verification':
        pending['cooling_cop_design'] = ('SPEC-016 D-V6-76 (4): one design COP cited from a norm; no norm with a COP '
                                         f"is cited in the repository; provisional {registry['cooling_cop_design']['value']}")
    for b, row in registry['buildings'].items():
        if (row.get('dhw') or {}).get('origin') == 'assumption_pending_user_verification':
            pending[f'dhw_B{int(b):02d}'] = 'SPEC-016 D-V6-76 (4): hot water declared without an inventory datum'
    return pending
NO_DEMAND_CHARGE_LIMITATION = 'CityLearn has no demand charge: the peak-block demand charge only enters the MicroGrids sizing.'
V6_DEMAND_CHARGE_LIMITATION = ('CityLearn core prices energy only. In v6 the peak-block demand charge of each building '
                               'is written to bill_tariff_Building_<b>.csv (SPEC-016 D-V6-8, FR-016.7) and read by the '
                               'v3 layer (citylearn/v3/bill.py, reward term cost_peak_billing); it also enters the '
                               'MicroGrids sizing. Multi-month demand averaging is not modeled.')
MACHINES_LIMITATION = 'Controlled machine energy, cooling design COP and schedules are assumptions carried from the earlier tools.'
V6_MACHINES_LIMITATION = ('One cooling design COP for every building (an assumption pending the owner\'s norm, SPEC-016 '
                          'D-V6-76); schedules inferred from each building\'s bills, not measured. v6 has no '
                          'controlled machine: SPEC-016 D-V6-1 leaves its energy in the non-shiftable load.')
NO_EV_LIMITATION = 'EV: none; the v5 EV pilot building (B01) is not in the site, so no building has an EV or a charger.'
EV_PILOT_LIMITATION = 'EV: only a declared 2-motorcycle pilot at B01; all other buildings have no EV and no charger.'
EV_V6_LIMITATION = ('EV (v6, SPEC-016 D-V6-27 to D-V6-35 and D-V6-45): a declared queue fleet with chargers in every '
                    'building, sized by configs/dataset/ev_v6.yaml; motorcycles and mototaxis charge grid-to-vehicle '
                    'only and pickups are bidirectional (V2L/V2B); arrivals and energy needs are modeled, not measured.')
PV_LIMITATION = (
    'PV and BESS are a declared design scenario sized by the MicroGrids LP with assumed economics and the '
    'official tariff; in the sizing LP export is credited at the energy charge (net billing, not available in '
    'Iquitos today), while the simulation of a dataset that declares export_tariff pays it the export price '
    '(SPEC-016 D-V6-69: Osinergmin PEMP of Electro Oriente MT, a design assumption without a legal basis in force); '
    'nothing is curtailed; the PV bound is the lower of the covered built area x 0.63 (user decision), not a roof '
    'survey, and the capacity at PV/load = 1.0 (SPEC-014, a project criterion with no norm behind it).')
V6_PV_LIMITATION = (
    'PV (SPEC-016 D-V6-73, owner decision 2026-12-04) fills the roof of every building: the modules that fit on the '
    'covered built area x 0.63 (user decision), not a roof survey, with no PV/load bound; the surplus charges the BESS '
    'or is exported and paid the export price (SPEC-016 D-V6-69: Osinergmin PEMP of Electro Oriente MT, a design '
    'assumption without a legal basis in force); nothing is curtailed. The MicroGrids LP (assumed economics, official '
    'tariff, export credited at the energy charge) is kept only as an audit of the economic optimum under the roof '
    'bound (audit/der_sizing_microgrids.json pv_kwp_lp). The BESS follows the v6 rule (D-V6-30) on that PV. '
    'Arrays above 200 kW exceed the distributed-generation cap of the draft regulation prepublished by '
    'RM 439-2024-MINEM/DM (25 Nov 2024: the lower of the contracted power and 10 kW single-phase LV or 200 kW '
    'three-phase LV/MV, as reported by Garrigues and PPU; the draft text itself was not retrieved), a draft not in '
    'force; those buildings are a design scenario beyond it.')
LIMITATIONS = [
    'B01: measured monthly energy only for 2024-01..2025-10 (study workbook, sheet 8.ELOR) with the peak split '
    'from same-year Office peers; 2025-11/12 are modeled from B01 2025 months. B_01.csv is project-generated '
    'and excluded.',
    'B01 2023 (training year) is a declared backcast: 2024 measured monthly profile x 0.98 (original method). '
    'It uses validation-year information; its months carry cross_year_leakage_declared and a sensitivity '
    'excluding modeled buildings is required.',
    MODELED_MONTHS_LIMITATION,
    'TOU registers differing from the printed total by >2 % are scaled to the printed total (owner rule); printed '
    'totals outside 0.5..2 x the registers are treated as transcription errors and the registers kept (flagged).',
    'Weather is NASA POWER reanalysis for one grid point, not a local station.',
    'PEN/USD uses the annual official average (World Bank); monthly variation is not represented.',
    'Prices are the official Osinergmin sheets (sector IQUITOS, without IGV); recomputed bills differ from '
    'TotalFacturado (audit/tariff_bill_validation.json) because public lighting, rural-electrification '
    'contributions and multi-month demand averaging are not reproducible from a bill.',
    NO_DEMAND_CHARGE_LIMITATION,
    'Carbon intensity is one constant: IPCC 2006 gas/diesel oil factor over an assumed 0.40 plant efficiency.',
    PV_LIMITATION,
    EV_PILOT_LIMITATION,
    MACHINES_LIMITATION,
]


def site_limitations(version, buildings, *, modeled_months=None):
    """Manifest limitations that apply to this site, dataset version and (once known) its monthly targets."""
    limitations = list(LIMITATIONS)
    if 1 not in buildings:
        # SPEC-016 D-V6-62: without B01 its energy-only months and its backcast are not in the dataset.
        limitations = [text for text in limitations if not text.startswith('B01')]
        if version != 'v6':   # the v5 pilot lives only at B01
            limitations = [NO_EV_LIMITATION if text == EV_PILOT_LIMITATION else text for text in limitations]
    if modeled_months == 0:
        limitations = [MEASURED_MONTHS_LIMITATION if text == MODELED_MONTHS_LIMITATION else text
                       for text in limitations]
    if version == 'v6':
        # SPEC-016 v6 replaces the B01 pilot by the EV fleet (D-V6-27 to D-V6-35, D-V6-45) written by
        # write_v6_fleet_and_bills; the v5 limitation would contradict the schema of every v6 building.
        limitations = [EV_V6_LIMITATION if text == EV_PILOT_LIMITATION else text for text in limitations]
        # v6 ships the demand charge in the dataset (D-V6-8) and removes the shiftable machine (D-V6-1).
        # D-V6-73 sizes the PV by the roof.
        v6_texts = {NO_DEMAND_CHARGE_LIMITATION: V6_DEMAND_CHARGE_LIMITATION, MACHINES_LIMITATION: V6_MACHINES_LIMITATION,
                    PV_LIMITATION: V6_PV_LIMITATION}
        limitations = [v6_texts.get(text, text) for text in limitations]
    return limitations


def pv_capacity_parameter(version):
    """Build-config description of the PV sizing actually applied."""
    if version == 'v6':
        return ('roof (SPEC-016 D-V6-73): modules that fit on the covered built area x 0.63, pvlib SAPM; '
                'MicroGrids LP under the same bound kept as an audit (pv_kwp_lp)')
    return ('MicroGrids LP (export credited, no curtailment) on pvlib SAPM AC per kWp, bound = min(covered built '
            'area x 0.63, capacity at the declared PV/load ratio)')


def ev_parameter(version, buildings):
    """Build-config description of the EV layer actually written."""
    if version == 'v6':
        return 'queue fleet in every building (SPEC-016 D-V6-27 to D-V6-35, D-V6-45; configs/dataset/ev_v6.yaml)'
    if 1 in buildings:
        return 'B01 pilot only (configs/dataset/ev_pilot.yaml)'
    return 'none (the v5 B01 pilot building is not in the site)'


def ev_pilot_only_gate(schema, buildings, pilot_building=1, pilot_chargers=2):
    """v5 gate: chargers only at the pilot building, and exactly the pilot's chargers when it is in the site."""
    chargers = {key: len(row.get('chargers') or {}) for key, row in schema['buildings'].items()}
    others_empty = all(count == 0 for key, count in chargers.items() if key != f'Building_{pilot_building}')
    if pilot_building not in buildings:
        return others_empty and chargers.get(f'Building_{pilot_building}', 0) == 0
    return others_empty and chargers.get(f'Building_{pilot_building}', 0) == pilot_chargers


def dhw_buildings(schema):
    """Buildings whose schema has a DHW heater (the ElectricHeater written by the generator)."""
    originals = bi.originals_by_name(schema)        # original inventory numbers (SPEC-016 D-V6-74)
    return sorted(originals[key] for key, row in schema['buildings'].items() if 'dhw_device' in row)


_EV_UNITS = {'battery_kwh': 'kWh', 'charge_kw': 'kW', 'discharge_kw': 'kW', 'kwh_per_km': 'kWh/km',
             'km_per_day': 'km/day', 'min_current_a': 'A', 'supply_voltage_v': 'V'}


def _ev_v6_entry(name, entry, unit=''):
    """One ev_v6.yaml entry as a provenance quantity; pending assumptions keep their status."""
    origin = entry.get('origin', 'assumption')
    extra = {}
    if origin == 'assumption_pending_user_verification':
        origin, extra['status'] = 'assumption', 'assumption_pending_user_verification'
    source = entry.get('source') or entry.get('note', '')
    if 'D-V6-34' in source:   # carried from the v5 pilot until datasheets per class exist
        extra.update(inherited_by='D-V6-34', inherited_from=_rel(EV_PILOT_PATH))
    if origin == 'assumption':
        # An assumption must say why it was taken: ev_v6.yaml writes that justification in its note/source text.
        extra.update(assumption=True, reason=entry.get('reason') or source or f'declared in {_rel(EV_V6_PATH)}')
    return _q(name, entry['value'], origin, unit=unit, source=source, **extra)


def ev_provenance_quantities(version, buildings, fleet=None):
    """EV quantities of the layer actually written: v6 fleet (SPEC-016) or the v5 B01 pilot."""
    q = []
    if version == 'v6':
        rules = yaml.safe_load(EV_V6_PATH.read_text(encoding='utf-8'))
        for cls, row in rules['classes'].items():
            for key in ('battery_kwh', 'charge_kw', 'discharge_kw', 'kwh_per_km', 'km_per_day'):
                q.append(_ev_v6_entry(f'ev_{cls}_{key}', row[key], _EV_UNITS[key]))
            charging = row['charging']
            q.append(_q(f'ev_{cls}_charging', {k: charging[k] for k in ('mode', 'direction', 'category')},
                        charging['origin'], source=charging['source']))
        for key, entry in rules['battery_and_charger'].items():
            if isinstance(entry, dict):
                q.append(_ev_v6_entry(f'ev_{key}', entry, _EV_UNITS.get(key, '')))
        q.append(_ev_v6_entry('ev_sockets_per_unit', rules['charging_unit']['sockets_per_unit']))
        # D-V6-94: the official PE of each class; D-V6-95: the class shares of the Iquitos fleet
        for cls, row in rules['classes'].items():
            q.append(_ev_v6_entry(f'ev_{cls}_penetration', row['penetration'], 'fraction'))
            # D-V6-97: tailpipe CO2 of the combustion vehicle the EV of the class replaces
            q.append(_ev_v6_entry(f'ev_{cls}_tailpipe_co2_kg_per_km', row['tailpipe_co2_kg_per_km'], 'kgCO2/km'))
        for key, entry in rules['fuel_co2'].items():
            q.append(_ev_v6_entry(f'ev_fuel_co2_{key}', entry, 'kgCO2/L'))
        composition = rules['fleet_split']
        q.append(_q('ev_fleet_composition', dict(composition['composition']), composition['origin'],
                    source=composition['source']))
        # D-V6-85: the EV pilot's PC by declared use, one quantity per group (the use no longer sets the PE)
        pilot = yaml.safe_load((ROOT/rules['pilot_by_use']['file']).read_text(encoding='utf-8'))
        for name, group in pilot['charging_point_groups'].items():
            q.append(_q(f'ev_pilot_charging_points_{name}', {'per_spaces': group['per_spaces'],
                                                             'minimum_spaces': group['minimum_spaces']},
                        group['origin'], source=group['source'], uses=list(group['uses'])))
        reason = (f'SPEC-016 D-V6-27 to D-V6-43 rules of {_rel(EV_V6_PATH)} on the building inventory; '
                  'inputs include the PE per class (D-V6-94: pickup cited, NDC ECM30; moto and mototaxi owner assumption), '
                  'the Iquitos class shares (D-V6-95, CONAM 2006 land counts) and assumptions pending owner verification (daily km)')
        for building in sorted(int(b) for b in (fleet or {})):
            if building not in buildings:
                continue
            row, scope = fleet[str(building)], f'B{building:02d}'
            q.append(_q('ev_chargers', row['chargers'], 'derived', scope=scope, source='audit/ev_fleet_v6.json',
                        reason=reason, assumption=True, class_chargers=row.get('class_chargers')))
            q.append(_q('ev_vehicles', row['vehicles'], 'derived', scope=scope, source='audit/ev_fleet_v6.json',
                        reason=reason, assumption=True, fleet=row.get('fleet')))
            for key in ('installed_kw', 'coincidence_cap_kw'):
                q.append(_q(f'ev_{key}', row[key], 'derived', scope=scope, unit='kW', source='audit/ev_fleet_v6.json',
                            reason=reason, assumption=True))
        return q
    if 1 not in buildings:
        return [_q('ev_vehicles', 0, 'user_decision',
                   reason='v5 has EV only as the B01 pilot (configs/dataset/ev_pilot.yaml) and B01 is not in the site')]
    pilot = yaml.safe_load(EV_PILOT_PATH.read_text(encoding='utf-8'))['pilot']
    q.append(_q('ev_battery_kwh', pilot['battery_kwh']['value'], 'cited', scope='B01', unit='kWh',
                source=pilot['battery_kwh']['source']))
    q.append(_q('ev_vehicle_count', pilot['vehicle_count']['value'], 'design_rule', scope='B01',
                reason=pilot['vehicle_count']['reason']))
    for key in ('min_current_a', 'max_current_a'):
        q.append(_q(f'ev_charger_{key}', pilot['charger'][key]['value'], 'cited', scope='B01', unit='A',
                    source=pilot['charger'][key]['source']))
    q.append(_q('ev_charger_voltage_v', pilot['charger']['voltage_v']['value'], 'design_rule', scope='B01', unit='V',
                reason=pilot['charger']['voltage_v']['reason'], assumption=True))
    for key, entry in pilot['operation'].items():
        q.append(_q(f'ev_{key}', entry['value'], 'assumption', scope='B01', reason=entry['reason']))
    for key in ('battery_nominal_power_kw', 'battery_efficiency', 'battery_depth_of_discharge'):
        q.append(_q(f'ev_{key}', pilot[key]['value'], 'assumption', scope='B01', reason=pilot[key]['reason']))
    q.append(_q('ev_outside_b01', 0, 'user_decision', reason='Iquitos has no public charging stations and no mass EV fleet'))
    return q


def ev_sessions_flag(version, buildings, fleet=None):
    """(status, method) of the ev_sessions row of quality_flags.csv."""
    if version == 'v6':
        rows = [row for b, row in (fleet or {}).items() if int(b) in buildings]
        return ('modeled', f'queue fleet of SPEC-016 D-V6-27 to D-V6-35 ({_rel(EV_V6_PATH)}): '
                           f'{sum(r["vehicles"] for r in rows)} EVs and {sum(r["chargers"] for r in rows)} charger '
                           f'sockets in {len(rows)} buildings; arrivals and energy needs drawn, not measured')
    if 1 in buildings:
        return 'modeled', 'B01 pilot only: 2 service motorcycles, overnight depot charging'
    return 'not_modeled', 'no EV: the v5 pilot building B01 is not in the site'


if __name__ == '__main__':
    raise SystemExit(main())
