# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-9: PV with pvlib SAPM, roof area x 0.63 and PV/load <= 1.0 (the PV/load bound: v5 only since D-V6-73)
#   D-V6-73: v6 PV sized by the roof (modules on covered area x 0.63), LP kept as an audit, gate pv_roof_sized
#   D-V6-76: no building type; each building's schedule is inferred from its own bills (gate
#            schedule_reproduces_bill, audit/building_operation.json), one occupancy density, one COP, 24 C
#   D-V6-81: a bill fit that fails with no public source passes only as a limitation the owner declared per building
#   D-V6-106: carbon intensity of each year measured from the fuel and production of the Iquitos plants
#   D-V6-107: PEN/USD of each month from the BCRP series PN01210PM
#   D-V6-108: controllable DHW storage (StorageTank) where the building has a DHW heater
#   D-V6-109: the site is only its buildings; no retired building, synthetic bill or v5 EV pilot is built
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
    (uc3m.application.dataset.construction); only the site's own bills are read (D-V6-109);
  - prices: billed amounts are in PEN and are converted to USD with the official
    monthly rate of the BCRP (series PN01210PM, D-V6-107), never relabelled.

Campaign v2 realism design (owner decisions 2026-11-01), amended by SPEC-016 D-V6-76
(owner 2026-12-05): no building type; one operation registry for every module
(configs/dataset/building_operation.yaml: each building's own schedule, inferred
from its own bills and refit here on the raw bills); heat pumps
calibrated with CityLearn's own COP and frozen in the schema; TOU blocks scaled to
the printed total; the measured carbon factor of each year of the isolated grid
(D-V6-106); rooftop PV and BESS (all buildings grid-connected, no curtailment); the
EV fleet of SPEC-016 D-V6-45 in every building; a controllable DHW tank where a
building has a DHW heater (D-V6-108); bills closed against a no-control CityLearn
simulation of the train split. Only the v6 dataset is built (D-V6-76, D-V6-109).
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
# SPEC-016 D-V6-107: monthly PEN/USD of the Central Reserve Bank of Peru (BCRP), series PN01210PM.
FX_SERIES = 'PN01210PM'
FX_SERIES_NAME = 'Tipo de cambio - promedio del periodo (S/ por US$) - Bancario - Promedio'
FX_URL = 'https://estadisticas.bcrp.gob.pe/estadisticas/series/api/PN01210PM/json/{first}-1/{last}-12'
FX_FILE = 'bcrp_pn01210pm.json'
FX_ATTEMPTS, FX_TIMEOUT_S = 5, 120
SPANISH_MONTHS = {'ene': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'may': 5, 'jun': 6, 'jul': 7, 'ago': 8, 'sep': 9,
                  'set': 9, 'oct': 10, 'nov': 11, 'dic': 12}
NASA_FILL = -999.0
MAX_FILLED_GAP_HOURS = 3
BUILDINGCSV = ROOT/'CityLearn/data/buildingcsv'
MICROGRIDS = ROOT/'external/MicroGrids/MicroGrids'
BILLING_CURRENCY = 'PEN'  # Peruvian distributor bills (Electro Oriente, MT3)
PEAK_TO_OFFPEAK_RATIO_ASSUMPTION = 0.38/0.26


def _rel(path: Path) -> str:
    return Path(path).resolve().relative_to(ROOT).as_posix()


def _write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str), encoding='utf-8')


# ── raw sources ──────────────────────────────────────────────────────────────

def _inventory_number(label) -> int:
    """Index of a building.csv ID, the dataset code (``Building_0`` -> 0, D-V6-118)."""
    return int(str(label).split('_')[1])


def filter_inventory(source: Path, target: Path, buildings) -> dict:
    """SPEC-016 D-V6-109: copy only the rows of the site's buildings from the surveyed inventory.

    Writes ``target`` with the header and the rows of ``buildings`` (byte for byte, original order) and returns the
    source sha256, the copy's sha256 and the numbers kept and dropped. A site building missing from the inventory
    raises."""
    import csv
    import hashlib
    content = Path(source).read_bytes()
    text = content.decode('utf-8-sig')
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.split(newline)
    header = lines[0]
    at = [cn._key(h) for h in next(csv.reader([header]))].index(cn._key('ID_Edificio'))
    kept, dropped, rows = [], [], []
    for line in lines[1:]:
        if not line.strip():
            continue
        number = _inventory_number(next(csv.reader([line]))[at])
        if number in buildings:
            kept.append(number)
            rows.append(line)
        else:
            dropped.append(number)
    missing = sorted(set(buildings) - set(kept))
    if missing:
        raise ValueError(f'{source}: no inventory row for site buildings {missing}')
    written = (newline.join([header, *rows]) + newline).encode('utf-8')
    Path(target).write_bytes(written)
    return {'source_sha256': hashlib.sha256(content).hexdigest(), 'sha256': hashlib.sha256(written).hexdigest(),
            'kept': kept, 'dropped': dropped}


def stage_billing(raw_dir: Path):
    """Copy the bills of the site's buildings and their rows of the inventory (SPEC-016 D-V6-109: only the site)."""
    target = raw_dir/'buildingcsv'
    target.mkdir(parents=True)
    entries = []
    for building in BUILDINGS:
        source = BUILDINGCSV/f'Building_{building}.csv'
        copy = target/source.name
        shutil.copyfile(source, copy)
        entries.append({'path': _rel(copy), 'source_type': 'measured_billing', 'source_uri': _rel(source),
                         'obtained_at': 'repository copy', 'available_at': 'monthly, after each billing period',
                         'license_or_access_note': 'owner-provided distributor bills',
                         'notes': f'billed amounts in {BILLING_CURRENCY}'})
    inventory = target/'building.csv'
    source = BUILDINGCSV/'building.csv'
    filtered = filter_inventory(source, inventory, BUILDINGS)
    entries.append({'path': _rel(inventory), 'source_type': 'building_inventory', 'source_uri': _rel(source),
                    'obtained_at': 'repository copy, filtered', 'available_at': 'static',
                    'license_or_access_note': 'owner-provided inventory',
                    'notes': (f'SPEC-016 D-V6-109: only the rows of the site buildings {filtered["kept"]} of '
                              f'{_rel(source)} (source sha256 {filtered["source_sha256"]}); '
                              f'{len(filtered["dropped"])} surveyed buildings outside the site not copied')})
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


def parse_bcrp_monthly(content: bytes, years=None) -> dict:
    """SPEC-016 D-V6-107: {(year, month): PEN per USD} of a BCRP API response of series PN01210PM.

    The response must name the series (bank average of the period, S/ per US$); every month of ``years`` must have a
    numeric value. Nothing is typed or filled: a missing or non-numeric month raises."""
    payload = json.loads(content)
    names = [row.get('name') for row in ((payload.get('config') or {}).get('series') or [])]
    if names != [FX_SERIES_NAME]:
        raise ValueError(f'not the BCRP series {FX_SERIES} ({FX_SERIES_NAME!r}): {names}')
    rates = {}
    for row in payload.get('periods') or []:
        label, _, year = str(row['name']).partition('.')
        month = SPANISH_MONTHS.get(label.strip().casefold()[:3])
        if month is None or not year.strip().isdigit():
            raise ValueError(f'BCRP {FX_SERIES}: period {row["name"]!r} is not a month')
        try:
            value = float(row['values'][0])
        except (TypeError, ValueError, IndexError):
            raise ValueError(f'BCRP {FX_SERIES} {row["name"]}: no numeric value {row.get("values")}') from None
        if not value > 0:
            raise ValueError(f'BCRP {FX_SERIES} {row["name"]}: rate {value} is not positive')
        rates[(int(year), month)] = value
    wanted = [(y, m) for y in (YEARS if years is None else years) for m in range(1, 13)]
    missing = [f'{y}-{m:02d}' for y, m in wanted if (y, m) not in rates]
    if missing:
        raise ValueError(f'official PEN/USD rate missing for {missing}')
    return {key: rates[key] for key in wanted}


def fx_by_month_label(fx: dict) -> dict:
    """{'YYYY-MM': rate} of the monthly rates, for JSON files (D-V6-107)."""
    return {f'{y}-{m:02d}': rate for (y, m), rate in sorted(fx.items())}


def stage_exchange_rate(raw_dir: Path, fx_from: Path = None, *, get=None, sleep=time.sleep):
    """SPEC-016 D-V6-107: monthly PEN/USD of the BCRP series PN01210PM (bank average of the period, S/ per US$).

    Downloads the series once (``FX_ATTEMPTS`` tries, ``FX_TIMEOUT_S`` each) into raw/fx/bcrp_pn01210pm.json, or copies
    a response of the same URL from ``fx_from`` byte for byte after checking it is that series; the provenance entry
    carries the file's sha256. Returns ({(year, month): rate}, entry)."""
    import hashlib
    fx_url = FX_URL.format(first=min(YEARS), last=max(YEARS))
    path = raw_dir/'fx'/FX_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    if fx_from is not None:
        content = Path(fx_from).read_bytes()
        obtained = datetime.fromtimestamp(Path(fx_from).stat().st_mtime, timezone.utc).isoformat()
        origin = f'copied from {_rel_or_abs(Path(fx_from))}, a response of the same URL'
    else:
        get = get or requests.get
        for attempt in range(1, FX_ATTEMPTS + 1):
            try:
                response = get(fx_url, timeout=FX_TIMEOUT_S)
                response.raise_for_status()
                break
            except (requests.Timeout, requests.ConnectionError, requests.HTTPError) as error:
                if attempt == FX_ATTEMPTS:
                    raise
                print(f'BCRP exchange rate: attempt {attempt} failed ({type(error).__name__}); '
                      f'retrying in {30*attempt} s', flush=True)
                sleep(30*attempt)
        content = response.content
        obtained = datetime.now(timezone.utc).isoformat()
        origin = 'downloaded by this build'
    rates = parse_bcrp_monthly(content)
    path.write_bytes(content)
    entry = {'path': _rel(path), 'source_type': 'official_statistic', 'source_uri': fx_url,
             'obtained_at': obtained, 'available_at': 'monthly average',
             'license_or_access_note': 'Banco Central de Reserva del Peru (BCRP), public statistics API',
             'notes': (f'SPEC-016 D-V6-107: series {FX_SERIES} "{FX_SERIES_NAME}", PEN per USD of each month; '
                       f'{origin}; sha256 {hashlib.sha256(content).hexdigest()}')}
    return rates, entry


# ── monthly targets ──────────────────────────────────────────────────────────

def read_inventory(raw_dir: Path):
    """Floor area from building.csv; no use type is read (SPEC-016 D-V6-76)."""
    frame = pd.read_csv(raw_dir/'buildingcsv'/'building.csv')
    # D-V6-62: building.csv lists every surveyed building; the site keeps only those of its registry.
    return {int(str(row.ID_Edificio).split('_')[1]): {'area_m2': float(row.Area_Techada_m2)}
            for row in frame.itertuples(index=False) if int(str(row.ID_Edificio).split('_')[1]) in BUILDINGS}


def read_tariffs(raw_dir: Path):
    """Most frequent tariff label of each site building's own bills; a building whose bills name none raises
    (SPEC-016 D-V6-109: no assumed tariff)."""
    tariffs = {}
    for building in BUILDINGS:
        # Column located by header (Building_6 has a spare column) and ties broken by name, so
        # the label never depends on hash-randomized set ordering.
        lines = cn._read_text(raw_dir/'buildingcsv'/f'Building_{building}.csv').splitlines()
        header = [cn._key(h) for h in lines[0].split(';')]
        at = header.index('tarifa')
        values = [line.split(';')[at].strip() for line in lines[1:]
                  if line.count(';') >= at and line.split(';')[at].strip()]
        if not values:
            raise ValueError(f'Building_{building}.csv names no tariff (SPEC-016 D-V6-109: no assumed tariff)')
        tariffs[building] = min(sorted(set(values)), key=lambda v: -values.count(v))
    return tariffs


def monthly_targets(raw_dir: Path):
    """Monthly targets from the site's own bills only (SPEC-016 D-V6-109: no report sheet, backcast or second
    supply of a building outside the site)."""
    records = []
    for building in BUILDINGS:
        rows = cn.parse_billing_csv(raw_dir/'buildingcsv'/f'Building_{building}.csv', building,
                                    scale_tou_to_printed_total=True)
        records.extend(r for r in rows if r.year in YEARS)
    inventory = read_inventory(raw_dir)
    targets = cn.complete_monthly_targets(records, inventory, years=YEARS, buildings=BUILDINGS)
    return records, targets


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
                     # D-V6-107: the PEN/USD rate of the bill's own month
                     'total_facturado': t.billed_amount/fx[(t.year, t.month)] if t.billed_amount is not None else 0.0,
                     'reported_total_energia_activa': t.energy_kwh, 'reported_total_delta_kwh': 0.0,
                     'reported_total_delta_pct': 0.0, 'active_energy_source': 'fresh_monthly_target',
                     'measurement_quality_flag': '|'.join((t.provenance,) + t.flags),
                     'tarifa': tariffs[t.building_id],   # D-V6-109: the bill's own tariff, none assumed
                     'source_file': _rel(raw_dir/'buildingcsv'/f'Building_{t.building_id}.csv'),
                     'line_number': 0, 'record_type': 'measured' if t.provenance == 'measured' else 'forecast',
                     'forecast_method': '' if t.provenance == 'measured' else t.method,
                     'forecast_scale_factor': np.nan,
                     'forecast_reference_months': ';'.join(t.inputs)})
    return pd.DataFrame(rows).sort_values(['building_id', 'year', 'month']).reset_index(drop=True)


# ── exogenous signals ────────────────────────────────────────────────────────

def hourly_pricing_usd(index: pd.DatetimeIndex, measured, fx):
    """District price per month from that month's measured bills, PEN -> USD at that month's rate (D-V6-107)."""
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
        average_usd = amount/energy/fx[(year, month)]
        share = peak/energy
        offpeak = average_usd/(PEAK_TO_OFFPEAK_RATIO_ASSUMPTION*share + (1 - share))
        peak_price = offpeak*PEAK_TO_OFFPEAK_RATIO_ASSUMPTION
        price[mask] = np.where(np.isin(index.hour[mask], list(cn.PEAK_HOURS)), peak_price, offpeak)
        audit.append({'year': year, 'month': month, 'billed_pen': amount, 'energy_kwh': energy,
                      'pen_per_usd': fx[(year, month)], 'average_usd_per_kwh': average_usd,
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
        lines = cn._read_text(raw_dir/'buildingcsv'/f'Building_{building}.csv').splitlines()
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
    """Tariff of a building's month: its bill's, else the most frequent of its own bills. SPEC-016 D-V6-109: a
    building with neither raises; no tariff is assumed."""
    row = details.get((building, year, month))
    if row and row['tariff']:
        return row['tariff'], 'bill'
    if building in modes:
        return modes[building], 'building_mode'
    raise ValueError(f'Building_{building} {year}-{month:02d}: no bill tariff (SPEC-016 D-V6-109: no assumed tariff)')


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
            # D-V6-107: each month's charges at that month's PEN/USD rate
            price[mask] = energy_rate_ctm(charges)/100.0/fx[(year, month)]
            demand[(year, month)] = demand_rate_pen_kw(charges)/fx[(year, month)]
            labels[(year, month)] = {'tariff': tariff, 'basis': basis,
                                     'sheets': op.month_coverage(sheets, year, month)}
        out[building] = {'energy_usd_kwh': price, 'demand_usd_kw_month': demand, 'tariff_by_month': labels}
    return out


EXPORT_TARIFF_PATH = Path(__file__).resolve().parent/'export_tariff_periods.yaml'
EXPORT_SETTLEMENT = 'export_tariff_series'   # SPEC-016 D-V6-69; trial14 and earlier: net_billing_at_hourly_purchase_price


def export_price_usd_kwh(index: pd.DatetimeIndex, fx, path: Path = EXPORT_TARIFF_PATH, busbar: Path = None):
    """SPEC-016 D-V6-69, D-V6-121: export price per hour [USD/kWh] = effective busbar price of Electro Oriente MT of
    the monthly Osinergmin sheet (PBA) in force in that hour (ctm S/kWh; peak column in the 18:00-23:00 block, off-peak
    column otherwise) / 100 / PEN-per-USD of the hour's month (D-V6-107). No fallback: an hour before the first sheet
    or a sheet without a price stops the build.

    Returns (prices, audit): every sheet used with its hours and prices, the yearly mean, minimum and maximum in
    ctm S/kWh and USD/kWh, and the busbar price before compensation (the system's avoided cost, never paid)."""
    table = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if not str(table.get('source') or '').strip():
        raise ValueError(f'{path}: the export price has no source')
    busbar = Path(busbar) if busbar is not None else ROOT/table['busbar_table']
    sheets = pd.read_csv(busbar, parse_dates=['valid_from']).sort_values('valid_from').reset_index(drop=True)
    columns = [table['peak_column'], table['offpeak_column'], *table['reference_columns']]
    if sheets[columns].isna().any().any():
        raise ValueError(f'{busbar}: a busbar sheet has no price in {columns}')
    naive = index.tz_localize(None) if index.tz is not None else index
    row = np.searchsorted(sheets['valid_from'].values, naive.values, side='right') - 1
    if (row < 0).any():
        raise ValueError(f'{busbar}: no busbar sheet in force at {naive[row < 0][0]} (first sheet '
                         f'{sheets["valid_from"].iloc[0].date()})')
    peak = np.isin(naive.hour, PEAK_BLOCK_HOURS)

    def hourly(peak_column, offpeak_column):
        return np.where(peak, sheets[peak_column].to_numpy(float)[row], sheets[offpeak_column].to_numpy(float)[row])
    ctm = hourly(table['peak_column'], table['offpeak_column'])
    reference = hourly(*table['reference_columns'])
    rate = np.array([float(fx[(int(y), int(m))]) for y, m in zip(index.year, index.month)])   # D-V6-107
    usd = ctm/100.0/rate
    used = sorted(set(row.tolist()))
    def shown(p):
        try:
            return _rel(Path(p))
        except ValueError:   # a fixture outside the repository
            return Path(p).as_posix()
    audit = {'decision': table['decision'], 'column': table['column'], 'file': shown(path),
             'busbar_table': shown(busbar), 'source': ' '.join(str(table['source']).split()),
             'peak_block_hours': list(PEAK_BLOCK_HOURS),
             'sheets': [{'valid_from': str(sheets['valid_from'].iloc[i].date()),
                         'resolutions': str(sheets['resolutions'].iloc[i]),
                         'effective_peak_ctm_pen_kwh': float(sheets[table['peak_column']].iloc[i]),
                         'effective_offpeak_ctm_pen_kwh': float(sheets[table['offpeak_column']].iloc[i]),
                         'busbar_before_compensation_ctm_pen_kwh': float(sheets[table['reference_columns'][0]].iloc[i]),
                         'hours': int((row == i).sum())} for i in used],
             'resolution_checks': table.get('resolution_checks') or []}

    def stats(values, mask):
        return {'mean': round(float(values[mask].mean()), 6), 'min': round(float(values[mask].min()), 6),
                'max': round(float(values[mask].max()), 6)}
    audit['by_year'] = {int(y): {'effective_ctm_pen_kwh': stats(ctm, index.year == y),
                                 'usd_kwh': stats(usd, index.year == y),
                                 'before_compensation_ctm_pen_kwh': stats(reference, index.year == y)}
                        for y in sorted(set(index.year))}
    return usd, audit


def export_credit(export_price, energy_price) -> np.ndarray:
    """SPEC-016 D-V6-121(e), D-V6-69: the credit of an exported kWh is the effective busbar price, never above the
    purchase energy price of the same building and hour. In 2023 some monthly sheets put the effective busbar price
    above the building's energy charge; paying more for a kWh sold than for a kWh bought would make the sizing LP buy
    and resell grid energy without bound and pay arbitrage the hourly net settlement of the bill does not give."""
    export_price = np.asarray(export_price, dtype=float)
    energy_price = np.asarray(energy_price, dtype=float)
    if export_price.shape != energy_price.shape:
        raise ValueError(f'export price {export_price.shape} and energy price {energy_price.shape} differ')
    return np.minimum(export_price, energy_price)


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
EMISSIONS_PATH = ROOT/'configs/dataset/grid_emissions.yaml'
THERMAL_COMFORT_BAND_C = 2.0  # D-V6-53: CityLearn EnergySimulation.DEFUALT_COMFORT_BAND, above the 24 C set point
BESS_MIN_DELIVERED = 0.9  # of shaved_kw, every building with BESS and month: gate on the battery as sized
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
            stale.append(f'Building_{b}: registry {schedule.as_dict()} != refit {fits[b].chosen.as_dict()}')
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
    hourly load, checked as the peak contrast does (D-V6-47/48/105): no month above (1 + upper) x the bill-implied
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
        number = int(''.join(ch for ch in str(row['original_id']) if ch.isdigit()))   # Building_0 -> 0 (building_id, D-V6-118)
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


def _schedule_fit_label(row) -> str:
    """Log label of a schedule's 1/floor proxy fit (D-V6-76/80/81); the gate itself is audit/schedule_gate.json.

    The proxy only ranks the schedules: the distiller gives every month its billed energies whatever the schedule,
    and the generated peak is gated by the peak contrast (D-V6-105). A declared schedule's proxy is reported only;
    an inferred one outside FEMP passes only as the owner's declared limitation (D-V6-81).
    """
    if row['passes_schedule_gate']:
        return ' proxy-fit-ok'
    if row.get('declared_by'):
        return f" schedule-declared-by-{row['declared_by']}"
    return ' proxy-fit-outside-FEMP-declared-D-V6-81' if row.get('bill_fit_limitation') else ' proxy-fit-outside-FEMP'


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
    """Each building's own billed USD/kWh of the design year (each bill at its month's rate, D-V6-107); district
    average where it has no bill."""
    district_energy = sum(r['energy_kwh'] for r in price_audit if r['year'] == year)
    district = sum(r['average_usd_per_kwh']*r['energy_kwh'] for r in price_audit if r['year'] == year)/district_energy
    prices = {}
    for building in BUILDINGS:
        rows = [r for r in measured if r.building_id == building and r.year == year and r.billed_amount
                and r.billed_amount > 0 and 'partial_month_suspect' not in r.flags]
        if rows:
            usd = sum(r.billed_amount/fx[(r.year, r.month)] for r in rows)
            prices[building] = {'value': usd/sum(r.energy_kwh for r in rows),
                                'origin': 'derived', 'source': f'Building_{building}.csv TotalFacturado/kWh {year}, '
                                f'BCRP {FX_SERIES} monthly PEN/USD', 'months': len(rows)}
        else:
            prices[building] = {'value': district, 'origin': 'derived', 'months': 0,
                                'source': f'district {year} billed average (building has no {year} bill amounts)'}
    return prices


# ── generation (injected port of the construction use case) ─────────────────

def make_generator(weather_frames, measured, targets, tariffs, fx, raw_dir: Path, audit_dir: Path, log, design):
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
        v6.weather_frame(weather_full).to_csv(out/'weather.csv', index=False, float_format='%.6f')
        # SPEC-016 D-V6-106: the measured factor of the isolated grid for the year of each hour
        from uc3m.application.dataset import grid_carbon as gc
        factors = gc.yearly_carbon_intensity(gc.load_grid_emissions(EMISSIONS_PATH), YEARS)
        design['carbon'] = {'decision': gc.DECISION, 'formula': gc.FORMULA, 'by_year': factors}
        pd.DataFrame({'carbon_intensity': gc.hourly_carbon_intensity(weather_full.index.year, factors)}).to_csv(
            out/'carbon_intensity.csv', index=False, float_format='%.9f')
        _, price_audit = hourly_pricing_usd(weather_full.index, measured, fx)  # bill-average audit only
        signals = design['tariff_signals']
        export_price, design['export_tariff'] = export_price_usd_kwh(weather_full.index, fx)   # D-V6-69
        capped = {}
        for building in request.buildings:  # official tariff: each building's own energy charge per hour
            energy = signals[building]['energy_usd_kwh']
            credit = export_credit(export_price, energy)          # D-V6-121(e): never above the purchase price
            capped[f'Building_{building}'] = int((credit < export_price).sum())
            pricing_frame(energy, credit).to_csv(out/f'pricing_{building}.csv', index=False, float_format='%.9f')
        design['export_tariff']['capped_at_purchase_price_hours'] = capped
        _write_json(audit_dir/'export_tariff.json', design['export_tariff'])
        # SPEC-016 D-V6-117: the skeleton holds the site's buildings only; no legacy building table is read.
        schema = v6.site_schema(request.buildings, n_hours=len(calendar_index))
        # D-V6-69: the export price is the column electricity_export_pricing of every pricing CSV, with its source.
        schema['export_tariff'] = {
            'mode': 'series', 'column': 'electricity_export_pricing', 'unit': 'USD/kWh',
            'kind': 'design assumption without a legal basis in force (draft DG regulation, RM 439-2024-MINEM/DM)',
            'series_source': (f"{design['export_tariff']['decision']}; {design['export_tariff']['file']} "
                              f"(effective busbar price of Electro Oriente MT of the monthly Osinergmin sheet in "
                              f"force, {design['export_tariff']['busbar_table']}, D-V6-121, capped at the "
                              f"building's purchase energy price of the hour, D-V6-121(e)), "
                              f"PEN->USD BCRP {FX_SERIES} monthly (D-V6-107)")}
        chilled = float(registry['chilled_water_target_c']['value'])
        reference = (float(registry['reference_outdoor_temperature_c']) - chilled)/(chilled + 273.15)
        cop_design = float(registry['cooling_cop_design']['value'])   # D-V6-76 (4): one design COP for all
        for building in request.buildings:
            config = schema['buildings'][f'Building_{building}']
            config['cooling_device']['attributes'] = {'efficiency': round(cop_design*reference, 6),
                                                      'target_cooling_temperature': chilled}
            # D-V6-76 (4): hot water only where the operation registry declares it (no building type)
            dhw = registry['buildings'][building].get('dhw')
            if dhw:
                config['dhw_device'] = {'type': 'citylearn.energy_model.ElectricHeater', 'autosize': False,
                                        'attributes': {'nominal_power': float(dhw['nominal_power_kw']),
                                                       'efficiency': DHW_HEATER_EFFICIENCY}}
        # Net billing (user decision): with the community market off CityLearn keeps
        # cost = net x electricity_pricing[t], so an export hour is credited at that hour's
        # purchase price. No local peer market exists in Iquitos, so none is simulated.
        # SPEC-016 D-V6-69: no community market; the export is settled at the export_tariff series of the schema
        # (column electricity_export_pricing). net_billing_at_hourly_purchase_price is the rule of datasets without
        # export_tariff (trial14 and earlier).
        schema['community_market'] = {'enabled': False, 'export_settlement': EXPORT_SETTLEMENT}
        _write_json(out/'schema.json', schema)
        log('base files, measured carbon factor per year and schema of the site buildings written (D-V6-117)')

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
            contrast_rule = yaml.safe_load(DATASET_GATES_PATH.read_text(encoding='utf-8'))['peak_contrast']
            design['peak_threshold'] = float(contrast_rule['threshold']['value'])      # reporting band below
            # SPEC-016 D-V6-105: an hourly peak never above the 15-minute bill maximum (upper threshold 0)
            threshold = float(contrast_rule['upper_threshold']['value'])
            design['peak_upper_threshold'] = threshold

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
        log('loads calibrated with the CityLearn v3 heat-pump COP and machines inside the bills')
        if design['version'] == 'v6':   # SPEC-016 D-V6-108: the DHW tank sized on the final DHW demand
            schema = json.loads((out/'schema.json').read_text(encoding='utf-8'))
            design['dhw_storage'] = add_dhw_storage(out, schema, request.buildings,
                                                    hourly_index(YEARS, TZ).year.to_numpy())
            _write_json(out/'schema.json', schema)
            _write_json(audit_dir/'dhw_storage.json', design['dhw_storage'])
            log(f"DHW storage (D-V6-108): {design['dhw_storage']['buildings'] or 'no building with a DHW heater'}")

        if design['version'] == 'v6':  # the EV queue first: the dual-function BESS sizes on its charging (D-V6-30)
            write_v6_fleet_and_bills(out, audit_dir, request.buildings, inventory, design, log)
        design['der'] = size_der(out, audit_dir, weather_frames, inventory, measured, fx, price_audit, request,
                                 design, log)
        # FR-016.3: the cooling power stays the distilled capacity / design COP (distill_v6, autosize off). The
        # former fix_schema_cooling step turned autosize back on here, so CityLearn resized the air conditioning
        # from the modelled demand and the splits froze that size (deleted 2026-12-06, SPEC-016 D-V6-117).
        log('PV and BESS (MicroGrids) and v6 EV fleet written')
        if design['version'] == 'v6':
            # SPEC-016 D-V6-74, D-V6-118 (owner, 2026-12-04, 2026-12-06): one building code, Building_0..n-1, in the
            # sources and the dataset; the renumbering is the identity and checks that the schema names the site's
            # buildings in inventory order. Every schema building carries its inventory name (Nombre_Edificio).
            mapping = bi.renumber_dataset(out, request.buildings)
            schema_path = out/'schema.json'
            named = json.loads(schema_path.read_text(encoding='utf-8'))
            for name in named['buildings']:
                named['buildings'][name]['name'] = inventory[bi.label_number(name)].name
            schema_path.write_text(json.dumps(named, indent=2, ensure_ascii=False), encoding='utf-8')
            log(f'buildings checked and named (D-V6-74, D-V6-118): {sorted(mapping, key=bi.label_number)}')
            # the sizing audit names each row with its dataset building too (owner 2026-12-06): only the site buildings
            dataset_name = {original: name for name, original in mapping.items()}
            for row in design['der']['buildings'].values():
                row['dataset_building'] = dataset_name[row['original_id']]
            _write_json(audit_dir/'der_sizing_microgrids.json', design['der'])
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


def write_v6_fleet_and_bills(out, audit_dir, buildings, inventory, design, log):
    """SPEC-016 v6: EV queue fleet (D-V6-27 to D-V6-35) and bill tariff files (D-V6-8). D-V6-109: no synthetic
    bill is written; every site building has its own bills."""
    from datetime import date as _date
    from datetime import timedelta as _timedelta

    import write_ev_v6 as wv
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
    log(f'v6: {sum(r["chargers"] for r in fleet.values())} chargers, {sum(r["vehicles"] for r in fleet.values())} '
        'EVs and bill tariff files written')


def dhw_storage_rule(path: Path = None) -> dict:
    """SPEC-016 D-V6-108: the DHW tank rule of the operation registry (hours of the maximum hourly DHW demand,
    standby loss), with its sources."""
    registry = yaml.safe_load(Path(path or REGISTRY_PATH).read_text(encoding='utf-8'))
    rule = registry['dhw_storage']
    for key in ('hours_of_maximum_demand', 'loss_coefficient'):
        if not str(rule[key].get('source') or '').strip():
            raise ValueError(f'dhw_storage.{key} has no source (D-V6-108)')
    return rule


def add_dhw_storage(out: Path, schema: dict, buildings, hour_years, design_year: int = DESIGN_YEAR,
                    rule: dict = None) -> dict:
    """SPEC-016 D-V6-108: a controllable DHW tank (citylearn.energy_model.StorageTank) in every building of the
    schema with a DHW heater, and the 'dhw_storage' action for it.

    Capacity = hours x the maximum hourly dhw_demand of the design year, CityLearn's own convention
    (StorageTank.autosize: capacity = max(demand) x safety_factor; Nweye et al. 2022, Energy and AI 10:100202:
    storage capacities as multiples of the hours they can meet the maximum demand). It is fixed in the schema
    (autosize false) so every split simulates the same tank. A building without a DHW heater gets no tank and the
    action is inactive for it. The schema is edited in place; returns the audit."""
    rule = rule or dhw_storage_rule()
    hours = float(rule['hours_of_maximum_demand']['value'])
    loss = float(rule['loss_coefficient']['value'])
    years = np.asarray(hour_years)
    rows = {}
    for building in buildings:
        name = f'Building_{building}'
        config = schema['buildings'][name]
        config.pop('dhw_storage', None)
        if not config.get('dhw_device'):
            continue
        frame = pd.read_csv(out/config.get('energy_simulation', f'{name}.csv'))
        demand = frame['dhw_demand'].to_numpy(float)[years[:len(frame)] == design_year]
        peak = float(demand.max()) if len(demand) else 0.0
        if peak <= 0.0:
            raise ValueError(f'{name}: a DHW heater without DHW demand in {design_year} (D-V6-108)')
        capacity = round(hours*peak, 6)
        config['dhw_storage'] = {'type': 'citylearn.energy_model.StorageTank', 'autosize': False,
                                 'attributes': {'capacity': capacity, 'loss_coefficient': loss}}
        rows[name] = {'original_building': int(building), 'max_hourly_dhw_demand_kwh': peak,
                      'hours_of_maximum_demand': hours, 'capacity_kwh': capacity, 'loss_coefficient': loss,
                      'heater_nominal_power_kw': float(config['dhw_device']['attributes']['nominal_power'])}
    schema.setdefault('actions', {})['dhw_storage'] = {'active': bool(rows)}
    schema.setdefault('observations', {})['dhw_storage_soc'] = {'active': bool(rows), 'shared_in_central_agent': False}
    for name, config in schema['buildings'].items():
        inactive = [a for a in (config.get('inactive_actions') or []) if a != 'dhw_storage']
        inactive_obs = [o for o in (config.get('inactive_observations') or []) if o != 'dhw_storage_soc']
        if rows and name not in rows:
            inactive.append('dhw_storage')
            inactive_obs.append('dhw_storage_soc')
        config['inactive_actions'] = inactive
        if inactive_obs or 'inactive_observations' in config:
            config['inactive_observations'] = inactive_obs
    return {'decision': 'SPEC-016 D-V6-108', 'design_year': design_year,
            'rule': 'capacity = hours_of_maximum_demand x max hourly dhw_demand of the design year',
            'sources': {k: rule[k] for k in ('hours_of_maximum_demand', 'loss_coefficient')},
            'buildings': rows}


def v6_peak_contrast(out, schema, t_out, targets, design):
    """FR-016.8: generated hourly peak of each building against its bill-implied peak (owner threshold pending)."""
    from uc3m.application.dataset import peak_contrast as pc
    index = hourly_index(YEARS, TZ)
    train = index.year == YEARS[0]
    hourly = {b: as_billed_load(out, b, schema, t_out)['total'][:int(train.sum())] for b in BUILDINGS}
    rows = [t for t in targets if t.year == YEARS[0]]   # D-V6-109: no synthetic month, only the site's bills
    contrast = pc.peak_contrast(hourly, index.month.to_numpy()[train], rows)
    return {'rows': contrast, 'summary': pc.summarize(contrast, threshold=design.get('peak_threshold'),
                                                       upper=design.get('peak_upper_threshold'))}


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
    # SPEC-016 D-V6-121: the LP credits PV and BESS exports with the hourly series the simulation pays (the effective
    # busbar price in force), not with the purchase price; the same series pays the V2G discharge in CityLearn.
    export_2023, _ = export_price_usd_kwh(index_2023, fx)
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
        tariff = {'energy_price': energy, 'export_price': export_credit(export_2023, energy),
                  'period_month': index_2023.month.to_numpy(), 'peak_period': peak_flag,
                  'demand_charge': {m: signals[building]['demand_usd_kw_month'][(DESIGN_YEAR, m)] for m in range(1, 13)}}
        price = float(energy.mean())
        lp = sd.solve_microgrids(load, per_kwp, price, pv_bound, economics, workroot/f'Building_{building}', tariff=tariff)
        if lp['termination_condition'] != 'optimal':
            raise RuntimeError(f'Building_{building}: MicroGrids LP {lp["termination_condition"]}')
        base[building] = lp
        for scale in SENSITIVITY_SCALES:
            scaled[scale][building] = sd.solve_microgrids(load, per_kwp, price, pv_bound, economics,
                                                          workroot/f'Building_{building}_capex{scale:.2f}', capex_scale=scale,
                                                          tariff=tariff)
        # The demand charge is not verified against the bills (audit/tariff_bill_validation.json):
        # the same LP without it shows how much of the BESS/PV decision depends on it.
        no_demand = sd.solve_microgrids(load, per_kwp, price, pv_bound, economics, workroot/f'Building_{building}_nodemand',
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
            solar = sd.pv_ac_w_per_kw(weather_full, n_modules, module, building=building).to_numpy(float)
        else:
            solar = np.zeros(len(weather_full))
        frame = pd.read_csv(out/f'Building_{building}.csv')
        frame['solar_generation'] = solar
        frame.to_csv(out/f'Building_{building}.csv', index=False, float_format='%.6f')
        pv_2023 = solar[:8760]*kwp/1000.0
        block_peaks = {str(m): float(max(0.0, (load - pv_2023)[(index_2023.month == m) & (peak_flag == 1)].max()))
                       for m in range(1, 13)}
        catalog_size = None
        v6_size = None
        if design['version'] == 'v6':
            import build_v6_parts as v6
            from uc3m.application.dataset import bess_sizing as bs
            # SPEC-016 D-V6-116: the LP optimum of this building for the catalog battery, in whole catalog modules
            v6_size = bs.size_bess_lp(lp['bess_kwh'], design['bess_model'])
            lp_units = v6_size.units
            # SPEC-016 D-V6-130 (owner 2026-12-08): at least the battery that carries the PV surplus of the day
            # through the night (EV first, then the loads), never smaller than the LP optimum
            ev_2023 = np.asarray(design.get('ev_planned_kwh_h', {}).get(building, np.zeros(8760)), dtype=float)[:8760]
            v6_size = bs.size_bess_night(pv_2023, load, ev_2023, design['bess_model'], v6_size)
            bess = v6_size.capacity_kwh
            annual = float(load.sum())
            catalog_size = {'capacity_kwh': bess, 'nominal_power_kw': v6_size.nominal_power_kw, 'units': v6_size.units,
                            'model': v6_size.model.name, 'lp_bess_kwh': float(lp['bess_kwh']),
                            'lp_max_discharge_kw': float(lp.get('bess_max_discharge_kw') or 0.0),
                            'sizing_function': v6_size.sizing_function,
                            'capacity_days_of_consumption': bess/(annual/365.0) if annual > 0 else None,
                            'lp_units': lp_units, 'night_required_kwh': v6_size.required_kwh
                            if v6_size.sizing_function == 'night_coverage' else None,
                            'decision': 'SPEC-016 D-V6-116 BESS = MicroGrids LP optimum with the catalog battery, '
                                        'raised to the design night when larger (D-V6-130)'}
        else:
            bess = sd.round_bess(lp['bess_kwh'])
        check = sd.prosumpy_check(load, pv_2023, bess, economics)
        config = schema['buildings'][f'Building_{building}']
        config['pv'] = {'type': 'citylearn.energy_model.PV', 'autosize': False, 'attributes': {'nominal_power': kwp}}
        if design['version'] == 'v6':
            # SPEC-016 D-V6-131 (owner 2026-12-08): the BESS charges from the grid only in the building's valley
            # hours, the lowest of its own hourly profile (2023, every load of the bill), outside the peak block
            from citylearn.v3 import dispatch as dispatch_rule
            # in the convention of the building's own ``hour`` column (the clock hour 0-23 here), the one the
            # environment reads; the peak block is in the same convention (build_v6_parts uses frame['hour'] too)
            hour_column = frame['hour'].to_numpy(dtype=int)[:8760]
            profile = pd.Series(np.asarray(load, dtype=float)).groupby(hour_column).mean()
            valley = dispatch_rule.valley_hours(profile.to_dict(), excluded=PEAK_BLOCK_HOURS)
            config['dispatch_rule'] = {
                'valley_hours': valley, 'valley_hours_convention': "values of the building CSV 'hour' column",
                'valley_source': f'8 hours of lowest mean demand of Building_{building} in {DESIGN_YEAR} (billed '
                                 'loads by hour of day), outside the 18:00-23:00 peak block (D-V6-131)'}
            # SPEC-016 D-V6-133 (owner 2026-12-15): the pickup may export above its floor only in the bills' peak
            # block, in the same 'hour' convention as the valley hours; outside it, V2B never exports
            schema['dispatch_rule'] = {'mode': dispatch_rule.RULE, 'source': dispatch_rule.SOURCE,
                                       'peak_hours': list(PEAK_BLOCK_HOURS),
                                       'peak_hours_convention': "values of the building CSV 'hour' column",
                                       'peak_source': "the bills' 18:00-23:00 peak block (PEAK_BLOCK_HOURS, D-V6-133)"}
        bess_cfg = economics['bess']
        if bess > 0:
            config['electrical_storage'] = {'type': 'citylearn.energy_model.Battery', 'autosize': False, 'attributes': {
                'capacity': bess, 'nominal_power': round(bess/float(bess_cfg['max_discharge_time_h']['value']), 3),
                'efficiency': float(bess_cfg['charge_efficiency']['value'])*float(bess_cfg['discharge_efficiency']['value']),
                'depth_of_discharge': 1.0 - float(bess_cfg['minimum_soc_fraction']['value']),
                'initial_soc': float(bess_cfg['minimum_soc_fraction']['value']), 'loss_coefficient': 0.0,
                'capacity_loss_coefficient': 1e-5}}
            if v6_size is not None:   # the catalog model's own parameters and datasheet curves (D-V6-30, D-V6-114)
                config['electrical_storage']['attributes'].update(v6.bess_attributes(v6_size))
        else:
            config.pop('electrical_storage', None)
        # SPEC-016 D-V6-120: without a battery the building has no BESS action and no BESS SOC observation; CityLearn
        # would otherwise build a 0 kWh battery and hand the agent an action that controls nothing.
        no_bess = bess <= 0
        for key, item in (('inactive_actions', 'electrical_storage'), ('inactive_observations', 'electrical_storage_soc')):
            kept = [x for x in (config.get(key) or []) if x != item]
            config[key] = kept + [item] if no_bess else kept
        annual_load = float(load.sum())
        rows[str(building)] = {
            'termination_condition': lp['termination_condition'], 'solve_seconds': lp['solve_seconds'],
            'price_usd_per_kwh': price,
            'price_source': {'source': 'Osinergmin sheets, sector IQUITOS, energy charge of the building tariff per '
                                       f'month (without IGV), BCRP {FX_SERIES} monthly PEN/USD',
                             'tariff_by_month_2023': {f'{m:02d}': signals[building]['tariff_by_month'][(DESIGN_YEAR, m)]
                                                      for m in range(1, 13)}},
            'demand_charge_usd_kw_month_2023': {str(m): tariff['demand_charge'][m] for m in range(1, 13)},
            'roof_bound_kwp': roof, 'usable_area_fraction': usable,
            'pv_system_losses_pct': sd.pv_system_losses_pct(economics), 'pv_losses_decision': 'SPEC-016 D-V6-119',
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
            'bess_kw': round(v6_size.nominal_power_kw, 3) if v6_size is not None and bess else 0.0,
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
        rows[str(building)]['original_id'] = bi.original_label(building)   # the dataset code (D-V6-74, D-V6-118)
        if catalog_size:
            rows[str(building)]['bess_catalog'] = catalog_size
        bound_text = f'LP {lp["pv_kwp"]:.0f}' if roof_sized else f'load {load_bound:.0f}'
        log(f'Building_{building}: PV {kwp:.1f} kWp (area {roof:.0f}, {bound_text}), BESS {bess:.1f} kWh, '
            f'PV/load {rows[str(building)]["pv_to_load_ratio_2023"]:.2f}')
    _write_json(out/'schema.json', schema)
    threshold = float(economics['sensitivity']['material_change_threshold_relative'])
    report = {'solver': os.environ.get('MICROGRIDS_SOLVER', sd.DEFAULT_SOLVER), 'design_year': DESIGN_YEAR,
              'bess_sizing': 'max(microgrids_lp_catalog_battery, night_coverage) (SPEC-016 D-V6-116, D-V6-130)' if design['version'] == 'v6'
                             else 'microgrids_lp',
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


def v3_simulation_env(schema_path: Path):
    """The CityLearn environment the dataset checks simulate: the same one the three MADRL train on.

    SPEC-016 D-V6-115 (owner 2026-12-06): every simulation of the builder goes through the single CityLearn v3
    simulator constructor, so the batteries carry their datasheet curves (D-V6-114) and every v3 adjustment applies; a
    bare CityLearnEnv is CityLearn v2 and would check a different environment from the one trained on.
    """
    from citylearn.dec_pomdp import make_citylearn_v3_simulator
    return make_citylearn_v3_simulator(schema_path)


def citylearn_balance(campaign_root: Path, targets, log):
    """No-control CityLearn simulation of the train split against the bills.

    No-control: battery and EV actions 0, washing machines started at the first hour
    of their window (the as-billed behaviour). Compared quantity per building and
    month: cooling + heating + DHW + non-shiftable + washing-machine electricity,
    i.e. net consumption without PV, BESS and EV.
    """
    from uc3m.adapters.citylearn import fresh_observations as fo
    from uc3m.application.dataset import splits as sp
    dataset = campaign_root/'dataset'
    scratch = campaign_root/'audit'/'_balance_split'
    if scratch.exists():
        shutil.rmtree(scratch)
    sizes = fo.design_device_sizes(dataset)
    sp.materialize_splits(dataset, scratch, campaign_id='balance_check', fixed_devices=sizes)
    env = v3_simulation_env(scratch/'train_2023'/'schema.json')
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
              'unsimulated_hours_note': 'CityLearn v3 records time_steps - 1 transitions; the last train hour '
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
    log(f'CityLearn v3 no-control balance: {sum(r["passed"] for r in report["buildings"].values())}/{len(BUILDINGS)} within '
        f'{CITYLEARN_BALANCE_RTOL:.1%} ({elapsed:.0f} s)')
    return report


def delivered_fraction_worst_month(no_control: dict, rule: dict, shaved_kw: float) -> float:
    """Worst month of the shaving the battery delivers over what that month can shave: min(shaved_kw, the
    no-control peak-block import). A month whose whole peak-block import is below shaved_kw and goes to 0 delivers
    all it can (Building_0 in April 2023, 6.0 of 6.8 kW, read as 0.88 before 2026-11-08)."""
    fractions = []
    for month, peak in no_control.items():
        possible = min(float(shaved_kw), max(float(peak), 0.0))
        if possible <= 1e-9:
            continue
        fractions.append(min(1.0, (float(peak) - float(rule[month]))/possible))
    return min(fractions) if fractions else 1.0


def simulated_shave_kw(net_kwh_h, *, capacity_kwh: float, power_kw: float, depth_of_discharge: float,
                       soc_ceiling: float, index: pd.DatetimeIndex, power_efficiency_curve,
                       capacity_power_curve) -> float:
    """SPEC-016 D-V6-116 (gate): the flat shave the sized battery sustains on the CityLearn v3 import.

    The gate checks the battery in the environment the MADRL train on: the shave it sustains on the simulated
    no-control import (sustained_shave_kw, area above the monthly threshold, Oudalov et al. 2007), with the energy
    capacity x (SOC ceiling - (1 - depth of discharge)) x sqrt(lowest round trip of its curve) (CityLearn applies the
    square root each way) and the power nominal x its capacity-power curve at the SOC ceiling, where every peak
    block starts. With the datasheet curves (D-V6-114) both are the module's own values.
    """
    from uc3m.application.dataset import bess_sizing as bs
    net = np.clip(np.asarray(net_kwh_h, dtype=float), 0.0, None)
    hours = index[:len(net) - len(net) % 24]
    block = np.isin(hours.hour, PEAK_BLOCK_HOURS)
    days = np.where(block, net[:len(hours)], 0.0).reshape(-1, 24)
    efficiency = np.asarray(power_efficiency_curve, dtype=float)
    power = np.asarray(capacity_power_curve, dtype=float)
    one_way = float(np.sqrt(efficiency[1].min()))
    deliverable = capacity_kwh*max(soc_ceiling - (1.0 - depth_of_discharge), 0.0)*one_way
    available_kw = power_kw*float(np.interp(soc_ceiling, power[0], power[1]))
    return bs.sustained_shave_kw(days, month_of_day=hours.month.to_numpy().reshape(-1, 24)[:, 0],
                                 deliverable_kwh=deliverable, power_kw=available_kw)


def valley_run_left(building, t: int) -> int:
    """Valley hours left in the run that contains step ``t`` (0 outside the valley), by the building's ``hour`` column
    and its ``dispatch_rule.valley_hours`` (SPEC-016 D-V6-131); without a dispatch rule the valley is 00:00-06:00,
    the recharge window of D-V6-116."""
    rule = getattr(building, '_dispatch_rule', None) or {}
    hours = building.energy_simulation.hour
    valley = set(int(h) for h in rule.get('valley_hours') or range(6))
    left = 0
    while t + left < len(hours) and int(hours[t + left]) in valley and left < 24:
        left += 1
    return left


def citylearn_peak_shaving(campaign_root: Path, der, log):
    """CityLearn v3 train-split check of every sized BESS: no control vs a peak-shaving dispatch.

    Rule: in the peak block (18:00-23:00) discharge what the no-control run imports above
    the monthly target (the no-control maximum minus the shave the sized battery sustains on that
    import, simulated_shave_kw); in the building's valley hours (D-V6-131) recharge evenly up to a full battery; otherwise idle. CityLearn scales actions by nominal power.
    The rule knows the no-control series in advance: this checks what the battery can do,
    it is not a usable control policy. Recorded: monthly peak-block maximum import with
    and without the battery.
    """
    sized = {b: row for b, row in der['buildings'].items() if row['bess_kwh'] > 0}
    if not sized:
        log('peak-shaving check: no BESS sized by the LP in any building (nothing to verify)')
        return {'status': 'no_bess_sized', 'buildings': {}}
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
    ceiling = 1.0   # datasheet battery: the whole depth of discharge is usable (D-V6-114)
    simulated = {}

    def month_target(key, month):
        block = (index[:len(uncontrolled[key])].month == month) & np.isin(index[:len(uncontrolled[key])].hour, PEAK_BLOCK_HOURS)
        return max(0.0, float(uncontrolled[key][block].max()) - simulated[key])

    for mode in ('no_control', 'rule'):
        env = v3_simulation_env(scratch/'train_2023'/'schema.json')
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
                        elif valley_run_left(building, t) > 0:
                            # SPEC-016 D-V6-131: the grid recharges the BESS only in the building's valley hours
                            storage = building.electrical_storage
                            soc = float(storage.soc[t - 1]) if t else float(storage.soc[0])
                            needed = max(0.0, ceiling - soc)*capacity/float(storage.round_trip_efficiency)
                            value = min(1.0, needed/valley_run_left(building, t)/nominal)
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
                storage = building.electrical_storage
                simulated[key] = simulated_shave_kw(
                    net, capacity_kwh=sized[key]['bess_kwh'], power_kw=sized[key]['bess_kw'],
                    depth_of_discharge=float(storage.depth_of_discharge), soc_ceiling=ceiling, index=index,
                    power_efficiency_curve=storage.power_efficiency_curve,
                    capacity_power_curve=storage.capacity_power_curve)
            hours = index[:len(net)]
            peaks = {str(m): float(net[(hours.month == m) & np.isin(hours.hour, PEAK_BLOCK_HOURS)].max())
                     for m in range(1, 13)}
            results.setdefault(key, {})[mode] = peaks
    shutil.rmtree(scratch, ignore_errors=True)
    for key, row in results.items():
        row['reduction_kw'] = {m: row['no_control'][m] - row['rule'][m] for m in row['no_control']}
        row['shaved_kw'] = simulated[key]                                     # on the simulated import (gated)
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
    # a 'cited' status stays cited (D-V6-122: the PV capex of the Milagros plant budget is no assumption)
    origin = entry.get('origin') or {'repository_example': 'cited', 'design_rule': 'design_rule', 'cited': 'cited',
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
                unit='kWh/month', source='raw/buildingcsv/Building_<k>.csv of the site buildings (D-V6-109, D-V6-118)',
                method='measured bills; missing months modeled without crossing years (quality_flags.csv)'))
    q.append(_q('tou_scaling_rule', 'scale TOU blocks to the printed total when they differ by >2 % '
                '(ratio 0.5..2), else keep registers; a shifted printed-total column is never used',
                'user_decision', reason='owner decisions 2026-11-01 (d) and 2026-11-08 (D-V6-57)'))
    q.append(_q('weather', 'NASA POWER hourly', 'model', source='raw/weather/nasa_power_<year>_utc.json',
                unit='reanalysis', reason='reanalysis, not a local station'))
    # D-V6-107: the BCRP monthly rate, one value per month
    q.append(_q('pen_per_usd', fx_by_month_label(design['fx']), 'measured', unit='PEN/USD',
                source=f'raw/fx/{FX_FILE} (BCRP {FX_SERIES}: {FX_SERIES_NAME})'))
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
                reason='CityLearn v3 prices and MicroGrids costs use the sheet values without IGV (18 %)'))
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
    # SPEC-016 D-V6-106: the measured factor of each year (a year without a record repeats one, as an assumption)
    from uc3m.application.dataset import grid_carbon as gc
    emissions = gc.load_grid_emissions(EMISSIONS_PATH)
    for year, row in sorted(design['carbon']['by_year'].items()):
        extra = {'same_as': row['same_as']} if 'same_as' in row else {}
        q.append(_q('carbon_intensity', row['value'], row['origin'], scope='district', unit='kgCO2/kWh',
                    source=f"{_rel(EMISSIONS_PATH)} (MINEM Anuario Estadistico de Electricidad, Anexos 7 and 9)",
                    reason=row.get('reason') or f'{gc.DECISION}: fuel of the Iquitos plants over their production',
                    period=str(year), formula=gc.FORMULA, fuel_gal=row['fuel_gal'],
                    production_mwh=row['production_mwh'], co2_kg=row['co2_kg'], **extra))
    for key, entry in gc.config_quantities(emissions):
        q.append(_from_config(key, entry))
    q.append(_q('chilled_water_target_c', registry['chilled_water_target_c']['value'], 'assumption', unit='C',
                reason=registry['chilled_water_target_c']['reason']))
    schema = json.loads((Path(campaign_root)/'dataset'/'schema.json').read_text(encoding='utf-8'))
    dhw = '/'.join(f'Building_{b}' for b in dhw_buildings(schema)) or 'no building of the site'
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
                formula='CityLearn v3 HeatPump cop = eta (T_target+273.15)/(T_out - T_target)'))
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
            q.append(_q('dhw_kwh_thermal_day', row['dhw']['daily_kwh_thermal'], 'assumption', scope=f'Building_{int(b)}',
                        unit='kWh/day', reason=row['dhw']['reason'], status=row['dhw']['origin'],
                        nominal_power_kw=row['dhw']['nominal_power_kw']))
    for group, names in (('pv', ('capex_usd_per_wp', 'om_fraction_of_capex_per_year', 'lifetime_years')),
                         ('bess', ('capex_usd_per_wh', 'om_fraction_of_capex_per_year', 'replacement_year',
                                   'charge_efficiency', 'discharge_efficiency', 'minimum_soc_fraction',
                                   'max_charge_time_h', 'max_discharge_time_h', 'pack_usd_per_kwh',
                                   'pcs_usd_per_kw')),
                         ('project', ('discount_rate', 'project_years', 'fraction_funded_by_loan'))):
        for name in names:
            q.append(_from_config(f'{group}_{name}', economics[group][name]))
    if design.get('bess_model') is not None:
        q.append(_q('bess_sizing_v6', 'microgrids_lp_catalog_battery', 'user_decision',
                    source='SPEC-016 D-V6-116 (owner 2026-12-06: the BESS is the optimum of the cloned MicroGrids LP, '
                           'adapted to the CityLearn v3 battery; no design rule)',
                    reason=f'LP net present cost optimum for {design["bess_model"].name} (round trip, depth of '
                           'discharge and kW/kWh of the catalog), rounded to whole catalog modules'))
    export = economics['export']
    q.append(_q('export_credit_rule', {'sizing_lp_export_price': 'hourly effective busbar price (D-V6-121)',
                                       'curtailment_allowed': export['curtailment_allowed']},
                'user_decision', source=' '.join(str(export['source']).split()),
                reason=' '.join(export['reason'].split())))
    tariff_audit = design.get('export_tariff') or {}
    for year, row in sorted((tariff_audit.get('by_year') or {}).items()):
        q.append(_q('export_price_effective_busbar', row['effective_ctm_pen_kwh'], 'cited', scope=str(year),
                    unit='ctm S/kWh (mean, min, max)', source=tariff_audit.get('source', ''),
                    reason=('effective busbar price of Electro Oriente MT of the monthly Osinergmin sheet in force, '
                            'paid to every exported kWh: PV, BESS and V2G (D-V6-121); before compensation '
                            f"{row['before_compensation_ctm_pen_kwh']['mean']} ctm S/kWh (avoided cost, not paid)")))
    q.append(_q('export_settlement_citylearn', EXPORT_SETTLEMENT, 'user_decision',
                source=('SPEC-016 D-V6-69, D-V6-121; tools/dataset/export_tariff_periods.yaml; '
                        'data/tariffs/osinergmin/busbar_electro_oriente.csv; schema.json export_tariff and '
                        'community_market.enabled = false'),
                reason='imported energy at the building purchase price of each hour, exported energy at the export '
                       'price series electricity_export_pricing (generation component: effective busbar price of '
                       'Electro Oriente MT of the monthly Osinergmin sheet in force), never at the purchase price; '
                       'the same price pays the PV surplus, the BESS discharge and the V2G discharge of the vans, '
                       'because the building net is settled; a design '
                       'assumption without a legal basis in force (draft DG regulation RM 439-2024-MINEM/DM, art. '
                       '13.2.c). CityLearn settles it in citylearn/building.py update_variables through '
                       'citylearn/v3/export_tariff.py; no local peer market is simulated because none is documented '
                       'for Iquitos. Datasets without export_tariff (trial14 and earlier) kept '
                       'net_billing_at_hourly_purchase_price'))
    q.append(_q('grid_supply_mapping', economics['grid_supply_mapping']['description'], 'design_rule',
                reason='MicroGrids generator stands for the public grid'))
    for b, row in design['der']['buildings'].items():
        scope = f'Building_{int(b)}'
        q.append(_q('pv_kwp', row['pv_kwp'], 'model', scope=scope, unit='kWp', assumption=True,
                    source='audit/der_sizing_microgrids.json',
                    reason='MicroGrids LP optimum on pvlib AC per kWp and the 2023 as-billed load; depends on '
                           'assumed economics; upper bound = covered built area (not a roof survey)'))
        q.append(_q('bess_kwh', row['bess_kwh'], 'model', scope=scope, unit='kWh', assumption=True,
                    source='audit/der_sizing_microgrids.json',
                    reason=f'MicroGrids LP optimum {row["bess_kwh_lp"]:.1f} kWh in whole catalog modules (D-V6-116); '
                           'verified with prosumpy and in CityLearn v3 (audit/bess_peak_shaving_check.json)'))
        q.append(_q('energy_price_usd_per_kwh', row['price_usd_per_kwh'], 'derived', scope=scope,
                    source=row['price_source']['source']))
    q.extend(ev_provenance_quantities(design['version'], BUILDINGS, _ev_fleet(campaign_root, design['version'])))
    return q


def _ev_fleet(campaign_root, version):
    """The v6 fleet the builder wrote (audit/ev_fleet_v6.json); only v6 is built (D-V6-109)."""
    _only_v6(version)
    return json.loads((Path(campaign_root)/'audit'/'ev_fleet_v6.json').read_text(encoding='utf-8'))


def quality_flags(targets, weather_gaps, bess_method='MicroGrids LP, verified with prosumpy dispatch_max_sc', *,
                  version='v6', buildings=None, fleet=None):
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
    rows = [{'scope': f'Building_{t.building_id}', 'period': f'{t.year}-{t.month:02d}', 'variable': 'monthly_energy',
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
                      ('electricity_pricing', 'cited', 'Osinergmin sheets sector IQUITOS, energy charge of each '
                                                       'building tariff (peak = off-peak in Iquitos), no IGV, '
                                                       f'BCRP {FX_SERIES} monthly PEN/USD (D-V6-107)'),
                      ('pen_per_usd', 'measured', f'BCRP {FX_SERIES} "{FX_SERIES_NAME}", the rate of each month '
                                                  '(SPEC-016 D-V6-107)'),
                      demand]
    rows.extend({'scope': 'district', 'period': '2023-2025', 'variable': name, 'status': status,
                 'method': method, 'fit_scope': 'documented_assumption', 'flags': '', 'inputs': ''}
                for name, status, method in modeled_layers)
    rows.extend(carbon_flag_rows())
    return pd.DataFrame(rows)


def carbon_flag_rows(path: Path = None):
    """SPEC-016 D-V6-106: one quality row per year of the carbon factor, measured or a declared repeated year."""
    from uc3m.application.dataset import grid_carbon as gc
    factors = gc.yearly_carbon_intensity(gc.load_grid_emissions(path or EMISSIONS_PATH), YEARS)
    rows = []
    for year, row in sorted(factors.items()):
        if row['origin'] == 'measured':
            method = (f"{row['value']:.4f} kgCO2/kWh: fuel of the Iquitos plants (MINEM Anexo 9) over their "
                      'production (Anexo 7), IPCC 2006 factors')
        else:
            method = f"{row['value']:.4f} kgCO2/kWh: the {row['same_as']} factor repeated; {row['reason']}"
        rows.append({'scope': 'district', 'period': str(year), 'variable': 'carbon_intensity',
                     'status': row['origin'], 'method': method,
                     'fit_scope': 'same_year' if row['origin'] == 'measured' else 'documented_assumption',
                     'flags': '' if row['origin'] == 'measured' else f"same_as_{row['same_as']}",
                     'inputs': _rel(Path(path or EMISSIONS_PATH))})
    return rows


THERMAL_BOUND_DECISIONS_PATH = Path(__file__).resolve().parent/'thermal_bound_decisions.yaml'


def _rel_or_abs(path: Path) -> str:
    try:
        return _rel(path)
    except ValueError:
        return str(path)


# Total audit 2026-12-08 (critical, SPEC-016 D-V6-65, D-V6-129): a declaration covers a bound only on its declared side. The
# gate checked the parameter name alone, so Building_0 and Building_9 calibrated at the LOW envelope bound (1.0)
# passed with the owner's declaration of the HIGH bound (9.0).
def declared_side_matches(entry: dict, name: str, side) -> bool:
    """Whether ``entry`` declares parameter ``name`` at the bound ``side`` ('low'/'high'; None when unknown)."""
    if name not in (entry.get('parameters') or []):
        return False
    record = entry.get(f'{name}_record') or entry
    return side is None or record.get('bound') == side


def dispatch_rule_gate(schema: dict, peak_hours=PEAK_BLOCK_HOURS) -> dict:
    """SPEC-016 D-V6-131/D-V6-133 (gate): the dispatch flow the environment reads is the one decided.

    The root ``dispatch_rule`` names the current rule (``citylearn.v3.dispatch.RULE``) and the bills' peak block;
    every building carries 8 valley hours outside that block, and every BESS starts its episode at or above its
    recommended floor 1 - DoD (D-V6-138). Returns the checks and ``passed``."""
    from citylearn.v3 import dispatch as dispatch_rule
    root = schema.get('dispatch_rule') or {}
    peak = sorted(int(h) for h in peak_hours)
    buildings = {}
    for name, config in schema['buildings'].items():
        valley = [int(h) for h in ((config.get('dispatch_rule') or {}).get('valley_hours') or ())]
        storage = (config.get('electrical_storage') or {}).get('attributes') or {}
        floor = None if not storage else 1.0 - float(storage.get('depth_of_discharge', 1.0))
        initial = None if not storage else float(storage.get('initial_soc') or 0.0)
        buildings[name] = {'valley_hours': valley, 'bess_initial_soc': initial, 'bess_floor_soc': floor,
                           'passed': len(valley) == 8 and not set(valley) & set(peak)
                           and (floor is None or initial >= floor - 1e-9)}
    checks = {'mode': root.get('mode'), 'expected_mode': dispatch_rule.RULE,
              'peak_hours': root.get('peak_hours'), 'expected_peak_hours': peak, 'buildings': buildings}
    checks['passed'] = bool(root.get('mode') == dispatch_rule.RULE
                            and sorted(int(h) for h in (root.get('peak_hours') or ())) == peak
                            and all(row['passed'] for row in buildings.values()))
    return checks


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
            elif not declared_side_matches(declared.get(str(building)) or {}, name, side):
                undeclared.setdefault(building, []).append(name)
    _write_json(audit_dir/'thermal_bounds_gate.json', {
        'bounds': {k: list(v) for k, v in bounds.items()}, 'bounds_sources': sources,
        'at_bound': hits, 'physical_limit': physical, 'declared': {b: declared[b] for b in hits if b in declared},
        'undeclared': undeclared, 'decisions_file': _rel_or_abs(decisions_path), 'passed': not undeclared})
    return not undeclared


# SPEC-016 D-V6-129 (total audit 2026-12-08, high): trial27's generator_hash matched no commit, so the published code
# could not be shown to have built the dataset. The build refuses uncommitted changes in the paths it hashes and
# records the revision (with its submodules) in the build manifest.
# Audit 2026-12-15 (D-V6-138): the build also reads CityLearn (the battery catalog's depth of discharge and the dispatch
# rule of citylearn.v3.dispatch), so the CityLearn submodule must be at its committed revision and is recorded too.
PROVENANCE_PATHS = ('tools/dataset', 'uc3m/application/dataset', 'configs/dataset', 'external/MicroGrids', 'CityLearn')
PROVENANCE_SUBMODULES = ('external/MicroGrids', 'CityLearn')


def committed_revision(root=None, paths=PROVENANCE_PATHS, *, allow_dirty=False) -> dict:
    """git HEAD, submodule revisions and whether ``paths`` have uncommitted changes; raises when they do."""
    import subprocess
    root = Path(root or ROOT)
    def git(*args, check=True):
        return subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True, check=check).stdout
    dirty = [line for line in git('status', '--porcelain', '--', *paths).splitlines() if line.strip()]
    if dirty and not allow_dirty:
        raise RuntimeError('the dataset build needs a committed tree; uncommitted changes in '
                           f'{list(paths)}: {dirty[:10]}')
    return {'git_head': git('rev-parse', 'HEAD').strip(), 'dirty_paths': dirty,
            'submodules': git('submodule', 'status', '--', *PROVENANCE_SUBMODULES, check=False).strip()}


def main(argv=None):
    import hashlib
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--storage-alias', required=True)
    parser.add_argument('--fx-from', default=None,
                        help=f'BCRP {FX_SERIES} response already downloaded from the same URL (D-V6-107); checked '
                             'to be that series and used instead of the API, with its origin and sha256 in the provenance')
    parser.add_argument('--tariffs-from', default=None,
                        help='raw/osinergmin folder of an earlier build: its IQUITOS sheets are copied instead of '
                             'downloaded (owner 2026-12-05, page answered 504), each checked and with its sha256')
    parser.add_argument('--dataset-version', choices=('v6',), default='v6',
                        help='v6: SPEC-016 pieces (physical distillation, no washing machines, EV queue fleet, '
                             'bill tariff files, peak contrast). v5 needed the building-type registry that SPEC-016 '
                             'D-V6-76 removed; it is no longer built')
    parser.add_argument('--allow-dirty', action='store_true',
                        help='build from uncommitted code (never for a campaign dataset; recorded in the manifest)')
    args = parser.parse_args(argv)
    revision = committed_revision(allow_dirty=args.allow_dirty)   # D-V6-129, before any work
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
    # Every configuration file the build reads, so that config_hash and generator_hash change with any of them.
    # D-V6-109: no synthetic-bill file; D-V6-118: the battery and charger values of D-V6-34 live in ev_v6.yaml.
    design_inputs = [REGISTRY_PATH, ECONOMICS_PATH, EV_V6_PATH, EMISSIONS_PATH, DATASET_GATES_PATH, HVAC_NORMS_PATH,
                     HOLIDAYS_PATH, SITE_CONFIG_PATH, BATTERY_CATALOG_PATH, EV_PILOT_BY_USE_PATH]
    limitations = site_limitations(args.dataset_version, BUILDINGS)
    # SPEC-016 D-V6-116 (owner 2026-12-06): the BESS of every building is the MicroGrids LP optimum (net present cost
    # with its own hourly tariff, peak-block demand charge and export) for the catalog battery the schema installs,
    # in catalog units; no design rule. The LP receives that battery's round trip, depth of discharge and kW/kWh and
    # the cited investment (der_economics.yaml), so the optimum is the one of the battery CityLearn v3 simulates.
    from uc3m.application.dataset import bess_sizing as bs
    design['bess_model'] = bs.select_catalog_model(bs.load_battery_catalog(BATTERY_CATALOG_PATH))
    design['economics'] = sd.catalog_bess_economics(design['economics'], design['bess_model'])
    bess_parameter = ('MicroGrids LP optimum (D-V6-116) with the catalog battery, hourly tariff and peak-block demand '
                      'charge; prosumpy and CityLearn v3 peak-shaving checks')
    bess_method = f'MicroGrids LP optimum with the catalog battery {design["bess_model"].name} in parallel units ' \
                  '(D-V6-116), verified with prosumpy dispatch_max_sc and the CityLearn v3 simulation'
    limitations.append(
        'BESS (SPEC-016 D-V6-116, owner 2026-12-06) is the MicroGrids LP optimum of each building for the catalog '
        f'battery {design["bess_model"].name} (round trip {design["bess_model"].efficiency}, depth of discharge '
        f'{design["bess_model"].depth_of_discharge}, {design["bess_model"].capacity_kwh} kWh / '
        f'{design["bess_model"].nominal_power_kw} kW per module, datasheet curves D-V6-114), rounded to whole modules; '
        'a building whose optimum is below one module has no battery. The investment is pack + power conversion from '
        'NREL ATB 2024 (2022 USD) without balance of system, EPC and soft costs: a lower bound of the installed cost.')

    entries = stage_billing(raw_dir)
    weather, weather_entries, weather_gaps = stage_weather(raw_dir)
    fx, fx_entry = stage_exchange_rate(raw_dir, Path(args.fx_from) if args.fx_from else None)
    design['fx'] = fx
    sheets, tariff_entries = stage_tariffs(raw_dir, Path(args.tariffs_from) if args.tariffs_from else None)
    design['sheets'] = sheets
    design['tariff_sources'] = tariff_entries
    sources = pv.audit_raw_sources(entries + weather_entries + [fx_entry] + tariff_entries, root=ROOT)
    provenance = {**sources.as_dict(), 'campaign_id': args.campaign_id, 'billing_currency': BILLING_CURRENCY,
                  'external_modules': EXTERNAL_MODULES,
                  'dataset_currency': 'USD', 'pen_per_usd': fx_by_month_label(fx), 'time_zone': TZ,   # D-V6-107
                  'design_inputs': [_rel(p) for p in design_inputs],
                  'excluded_inputs': ['outputs/', '.cache/weather'],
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
        f"{'+hol' if row['holidays_open'] else ''}{_schedule_fit_label(row)}"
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
    # SPEC-016 D-V6-117: the hash covers every module the build imports (no legacy generator is imported) and the
    # whole dataset application layer, so a change in any of them (e.g. bess_sizing, D-V6-116) changes the hash.
    generator_hash = hash_files(ROOT, [ROOT/'tools/dataset'/name for name in (
        'build_fresh_campaign_dataset.py', 'distill_building_loads.py', 'buildingcsv_inputs.py',
        'fix_solar_pvlib.py', 'size_der_microgrids.py', 'osinergmin_pliegos.py',
        'building_ids.py', 'build_v6_parts.py', 'write_ev_v6.py', 'site_time.py',
        'audit_citylearn_csv_integrity.py')]
        + sorted((ROOT/'uc3m/application/dataset').glob('*.py'))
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
                                       'carbon': 'measured per year, isolated Iquitos grid (SPEC-016 D-V6-106, '
                                                 'configs/dataset/grid_emissions.yaml)',
                                       'tou_rule': 'scale to printed total (0.5..2), else keep registers; '
                                                   'registers when the printed column is shifted (D-V6-57)',
                                       'weather': 'NASA POWER hourly UTC->America/Lima, observed years',
                                       'pricing': 'Osinergmin sheets sector IQUITOS, energy charge of each '
                                                  f'building tariff per month, no IGV, PEN->USD (BCRP {FX_SERIES} '
                                                  'monthly, D-V6-107)',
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
    manifest_path = campaign_root/'dataset_build_manifest.json'   # D-V6-129: the revision that built it
    written = json.loads(manifest_path.read_text(encoding='utf-8'))
    written['source_revision'] = revision
    manifest_path.write_bytes(json.dumps(written, indent=2).encode('utf-8'))
    quality_flags(targets, weather_gaps, bess_method, version=design['version'], buildings=BUILDINGS,
                  fleet=_ev_fleet(campaign_root, design['version'])).to_csv(campaign_root/'quality_flags.csv', index=False)
    failed = [c for c in manifest.balance_checks if not c['passed']]
    simulated = citylearn_balance(campaign_root, targets, log)
    _write_json(audit_dir/'citylearn_balance.json', simulated)
    shaving = citylearn_peak_shaving(campaign_root, design['der'], log)
    _write_json(audit_dir/'bess_peak_shaving_check.json', shaving)
    provenance['quantities'] = provenance_quantities(design, targets, campaign_root)
    _write_json(campaign_root/'provenance.json', provenance)
    schema = json.loads((campaign_root/'dataset'/'schema.json').read_text(encoding='utf-8'))
    gates = {'hourly_balance': not failed,
             'citylearn_balance': all(r['passed'] for r in simulated['buildings'].values()),
             'microgrids_optimal': all(r['termination_condition'] == 'optimal'
                                       for r in design['der']['buildings'].values()),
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
        # The EV queue fleet: every building has the chargers of its plan (D-V6-45).
        fleet = json.loads((audit_dir/'ev_fleet_v6.json').read_text(encoding='utf-8'))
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
        # SPEC-016 D-V6-133: the written dispatch rule allows V2G only in the peak block, with valleys outside it
        dispatch_gate = dispatch_rule_gate(schema)
        _write_json(audit_dir/'dispatch_rule_gate.json', dispatch_gate)
        gates['dispatch_rule_peak_v2g'] = dispatch_gate['passed']
        gates['every_building_g2v_and_v2g'] = all(
            any(c['hardware'].get('direction') == 'unidirectional' for c in schema['buildings'][name].get('chargers', {}).values())
            and any(c['hardware'].get('direction') != 'unidirectional' for c in schema['buildings'][name].get('chargers', {}).values())
            for name in schema['buildings'])
    # SPEC-016 D-V6-116: every building with a BESS delivers in CityLearn v3 the shave its size sustains
    with_bess = {b for b, row in design['der']['buildings'].items() if row['bess_kwh'] > 0}
    gates['bess_shaves_peak'] = shaving['status'] == 'no_bess_sized' and not with_bess or (
        shaving['status'] == 'checked' and set(shaving['buildings']) == with_bess
        and all(row['delivered_fraction_worst_month'] >= BESS_MIN_DELIVERED for row in shaving['buildings'].values()))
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
    if not acceptance['dataset_verified']:
        return 3
    # SPEC-016 D-V6-120: the project, not an operator, freezes the splits and the train-only normalizer of a verified
    # dataset and checks every agent's devices through the v3 simulator (split_campaign.py, v3_device_check.json).
    import split_campaign
    status = split_campaign.main(['--storage-alias', args.storage_alias])
    log(f'splits frozen and v3 devices checked: {"ok" if status == 0 else f"FAILED (exit {status})"}')
    if status != 0:
        return status
    # SPEC-016 D-V6-120 (c): the files the project derives from the configured campaign are rewritten by the build,
    # never by hand: the per-building bill rate table (evaluation) and the measured Dec-POMDP tuple (thesis).
    configured = yaml.safe_load((ROOT/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']
    if (ROOT/configured).resolve() == campaign_root.resolve():
        import build_bill_tariffs
        build_bill_tariffs.main(['--raw-dir', str(raw_dir)])
        sys.path.insert(0, str(ROOT/'tools/thesis'))
        import dec_pomdp_tuple
        dec_pomdp_tuple.main([])
        log('bill rate table and Dec-POMDP tuple rewritten for the configured campaign')
        # SPEC-016 D-V6-124: a new dataset changes the construction table, figures and tuple of the thesis and the
        # article; both Word files are rebuilt here when their stamp no longer matches, never by hand.
        import build_thesis_docx
        stale = build_thesis_docx.refresh()
        log('thesis and article: ' + ('rebuilt (' + '; '.join(stale) + ')' if stale else 'already current'))
    else:
        log(f'{_rel(campaign_root)} is not the configured dataset_root ({configured}): derived tables left as they are')
    return 0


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
            pending[f'dhw_Building_{int(b)}'] = 'SPEC-016 D-V6-76 (4): hot water declared without an inventory datum'
    return pending
NO_DEMAND_CHARGE_LIMITATION = 'CityLearn has no demand charge: the peak-block demand charge only enters the MicroGrids sizing.'
V6_DEMAND_CHARGE_LIMITATION = ('The CityLearn v3 simulator core prices energy only. In v6 the peak-block demand charge of each building '
                               'is written to bill_tariff_Building_<b>.csv (SPEC-016 D-V6-8, FR-016.7) and read by the '
                               'v3 layer (citylearn/v3/bill.py, reward term cost_peak_billing); it also enters the '
                               'MicroGrids sizing. Multi-month demand averaging is not modeled.')
MACHINES_LIMITATION = 'Controlled machine energy, cooling design COP and schedules are assumptions carried from the earlier tools.'
V6_MACHINES_LIMITATION = ('One cooling design COP for every building (an assumption pending the owner\'s norm, SPEC-016 '
                          'D-V6-76); schedules inferred from each building\'s bills, not measured. v6 has no '
                          'controlled machine: SPEC-016 D-V6-1 leaves its energy in the non-shiftable load.')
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
    'bound (audit/der_sizing_microgrids.json pv_kwp_lp). The BESS follows the v6 energy-balance rule (D-V6-104) on that PV. '
    'Arrays above 200 kW exceed the distributed-generation cap of the draft regulation prepublished by '
    'RM 439-2024-MINEM/DM (25 Nov 2024: the lower of the contracted power and 10 kW single-phase LV or 200 kW '
    'three-phase LV/MV, as reported by Garrigues and PPU; the draft text itself was not retrieved), a draft not in '
    'force; those buildings are a design scenario beyond it.')
# SPEC-016 D-V6-106: the carbon factor of each year, measured where MINEM published the plant records.
CARBON_LIMITATION = ('Carbon intensity is one factor per year of the isolated Iquitos grid (SPEC-016 D-V6-106): the CO2 '
                     'of the residual and diesel fuel its plants burned (MINEM Anuario Estadistico de Electricidad, '
                     'Anexo 9; IPCC 2006 emission factors and calorific values; assumed densities) over their '
                     'production (Anexo 7, not stated as gross or net), measured for 2023 and 2024; 2025 repeats 2024 '
                     'because MINEM has not published it. No hourly dispatch variation is represented.')
# SPEC-016 D-V6-107: the PEN/USD of each month.
FX_LIMITATION = (f'PEN/USD is the BCRP monthly bank average (series {FX_SERIES}, SPEC-016 D-V6-107): every hour of a '
                 'month uses that month\'s rate; daily variation is not represented.')
LIMITATIONS = [
    MODELED_MONTHS_LIMITATION,
    'TOU registers differing from the printed total by >2 % are scaled to the printed total (owner rule); printed '
    'totals outside 0.5..2 x the registers are treated as transcription errors and the registers kept (flagged).',
    'Weather is NASA POWER reanalysis for one grid point, not a local station.',
    FX_LIMITATION,
    'Prices are the official Osinergmin sheets (sector IQUITOS, without IGV); recomputed bills differ from '
    'TotalFacturado (audit/tariff_bill_validation.json) because public lighting, rural-electrification '
    'contributions and multi-month demand averaging are not reproducible from a bill.',
    NO_DEMAND_CHARGE_LIMITATION,
    CARBON_LIMITATION,
    PV_LIMITATION,
    EV_V6_LIMITATION,
    MACHINES_LIMITATION,
]


def _only_v6(version):
    """SPEC-016 D-V6-76 and D-V6-109: only the v6 dataset is built; v5 needed the building types and the retired EV pilot."""
    if version != 'v6':
        raise ValueError(f'dataset version {version!r} is no longer built (SPEC-016 D-V6-76, D-V6-109); use v6')


def site_limitations(version, buildings, *, modeled_months=None):
    """Manifest limitations of the v6 dataset of this site and (once known) its monthly targets (D-V6-109: no
    retired building or v5 pilot text)."""
    _only_v6(version)
    limitations = list(LIMITATIONS)
    if modeled_months == 0:
        limitations = [MEASURED_MONTHS_LIMITATION if text == MODELED_MONTHS_LIMITATION else text
                       for text in limitations]
    # v6 ships the demand charge in the dataset (D-V6-8) and removes the shiftable machine (D-V6-1).
    # D-V6-73 sizes the PV by the roof.
    v6_texts = {NO_DEMAND_CHARGE_LIMITATION: V6_DEMAND_CHARGE_LIMITATION, MACHINES_LIMITATION: V6_MACHINES_LIMITATION,
                PV_LIMITATION: V6_PV_LIMITATION}
    return [v6_texts.get(text, text) for text in limitations]


def pv_capacity_parameter(version):
    """Build-config description of the PV sizing actually applied."""
    if version == 'v6':
        return ('roof (SPEC-016 D-V6-73): modules that fit on the covered built area x 0.63, pvlib SAPM; '
                'MicroGrids LP under the same bound kept as an audit (pv_kwp_lp)')
    return ('MicroGrids LP (export credited, no curtailment) on pvlib SAPM AC per kWp, bound = min(covered built '
            'area x 0.63, capacity at the declared PV/load ratio)')


def ev_parameter(version, buildings):
    """Build-config description of the EV layer actually written (v6 only, D-V6-109)."""
    _only_v6(version)
    return 'queue fleet in every building (SPEC-016 D-V6-27 to D-V6-35, D-V6-45; configs/dataset/ev_v6.yaml)'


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
    if origin == 'assumption':
        # An assumption must say why it was taken: ev_v6.yaml writes that justification in its note/source text.
        extra.update(assumption=True, reason=entry.get('reason') or source or f'declared in {_rel(EV_V6_PATH)}')
    return _q(name, entry['value'], origin, unit=unit, source=source, **extra)


def ev_provenance_quantities(version, buildings, fleet=None):
    """EV quantities of the v6 fleet actually written (SPEC-016; D-V6-109: no v5 pilot)."""
    _only_v6(version)
    q = []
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
    # D-V6-123: fossil volume share of each fuel; the schema tailpipe factor is the class value times it
    for fuel, entry in rules['fuel_fossil_share'].items():
        q.append(_ev_v6_entry(f'ev_fuel_fossil_share_{fuel}', entry, 'fraction'))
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
        row, scope = fleet[str(building)], f'Building_{building}'
        q.append(_q('ev_chargers', row['chargers'], 'derived', scope=scope, source='audit/ev_fleet_v6.json',
                    reason=reason, assumption=True, class_chargers=row.get('class_chargers')))
        q.append(_q('ev_vehicles', row['vehicles'], 'derived', scope=scope, source='audit/ev_fleet_v6.json',
                    reason=reason, assumption=True, fleet=row.get('fleet')))
        for key in ('installed_kw', 'coincidence_cap_kw'):
            q.append(_q(f'ev_{key}', row[key], 'derived', scope=scope, unit='kW', source='audit/ev_fleet_v6.json',
                        reason=reason, assumption=True))
    return q


def ev_sessions_flag(version, buildings, fleet=None):
    """(status, method) of the ev_sessions row of quality_flags.csv (v6 fleet only, D-V6-109)."""
    _only_v6(version)
    rows = [row for b, row in (fleet or {}).items() if int(b) in buildings]
    return ('modeled', f'queue fleet of SPEC-016 D-V6-27 to D-V6-35 ({_rel(EV_V6_PATH)}): '
                       f'{sum(r["vehicles"] for r in rows)} EVs and {sum(r["chargers"] for r in rows)} charger '
                       f'sockets in {len(rows)} buildings; arrivals and energy needs drawn, not measured')


if __name__ == '__main__':
    raise SystemExit(main())
