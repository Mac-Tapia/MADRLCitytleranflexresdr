# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.2: minimum data of each building (measured monthly bills, roofed area, parking area, air-conditioning)
#   FR-019.2: the checklist runs before the dataset is built and names the building and the datum that is missing
"""SPEC-019 D-19.2 and FR-019.2: data checklist of a site's buildings, run before building its dataset.

Minimum data per building (D-19.2):

* measured monthly bills: energy in the peak block and outside it, maximum demand (or the load factor it is
  derived from, ``E / (LF x hours)`` as SPEC-016 D-V6-103 does) for at least one measured month;
* roofed area, parking area and the air-conditioning equipment of the inventory.

A building without measured bills is rejected. Its schedule is inferred from its bills (SPEC-016 D-V6-76), so no
schedule and no building type is required; a schedule declared by the entity replaces the inferred one.

The dataset reader (``tools/dataset/buildingcsv_inputs.py``) turns an empty area into 0.0 without a message; this
checklist is the step before it that names every gap. It reads the project's inventory format (``building.csv``:
one row per building) and one bill file per building (``<ID>.csv``, ``;`` separated, decimal comma), the format of
the Iquitos inputs; another site may pass its own column names. No site value lives in this module.
"""
from __future__ import annotations

import csv
import math
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

DECISION = 'D-19.2'

# Inventory columns of the project's building.csv (read by tools/dataset/buildingcsv_inputs.load_building_inventory).
INVENTORY_COLUMNS = {
    'id': 'ID_Edificio',
    'roofed_area_m2': 'Area_Techada_m2',
    'parking_area_m2': 'Area_Estacionamiento_m2',
    'large_cooling_systems': 'Sistemas_Refrigeracion_Grandes',
    'split_units': 'Cant_Est_Unidades_Autonomas_Split',
}
# Bill columns, matched after normalisation (accents and separators removed, case folded) as
# uc3m/application/dataset/construction.parse_billing_csv does. The year is the column after the month.
BILL_COLUMNS = {
    'month': 'mes',
    'peak_kwh': 'energiaactivahorapunta',
    'offpeak_kwh': 'energiaactivafuerapunta',
    'load_factor': 'factorcarga',
}
MAX_DEMAND_COLUMNS = ('maximademanda', 'demandamaxima', 'maximademandakw', 'demandamaximakw')
MONTHS = {'ene': 1, 'feb': 2, 'mar': 3, 'abr': 4, 'may': 5, 'jun': 6, 'jul': 7, 'ago': 8, 'set': 9, 'sep': 9,
          'oct': 10, 'nov': 11, 'dic': 12}

ERROR = 'error'
WARNING = 'warning'


@dataclass(frozen=True)
class Finding:
    """One gap: the building, the datum and what is wrong with it."""
    building: str
    datum: str
    message: str
    severity: str = ERROR

    def __str__(self):
        return f'[{self.severity}] {self.building}: {self.datum}: {self.message}'


@dataclass(frozen=True)
class ChecklistReport:
    buildings: Tuple[str, ...]
    findings: Tuple[Finding, ...]
    measured_months: Mapping[str, int] = field(default_factory=dict)

    @property
    def errors(self) -> Tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == ERROR)

    @property
    def warnings(self) -> Tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.severity == WARNING)

    @property
    def ok(self) -> bool:
        return not self.errors

    @property
    def rejected(self) -> Tuple[str, ...]:
        return tuple(sorted({f.building for f in self.errors}))


def normalize(text: str) -> str:
    text = unicodedata.normalize('NFKD', str(text or '')).encode('ascii', 'ignore').decode('ascii')
    return ''.join(ch for ch in text.casefold() if ch.isalnum())


def parse_number(text) -> Optional[float]:
    """Decimal comma or point; thousands point when a comma is present. Empty or non-numeric gives None."""
    text = str(text if text is not None else '').strip().replace('\xa0', '').replace(' ', '')
    if not text:
        return None
    if ',' in text:
        text = text.replace('.', '').replace(',', '.')
    try:
        value = float(text)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def check_inventory_row(building: str, row: Mapping[str, object],
                        columns: Mapping[str, str] = INVENTORY_COLUMNS) -> List[Finding]:
    """D-19.2 inventory data of one building: roofed area > 0, parking area >= 0, air-conditioning declared."""
    out = []
    roof = parse_number(row.get(columns['roofed_area_m2']))
    if roof is None:
        out.append(Finding(building, columns['roofed_area_m2'], 'roofed area missing (D-19.2)'))
    elif roof <= 0:
        out.append(Finding(building, columns['roofed_area_m2'], f'roofed area must be > 0 m2, got {roof}'))
    parking = parse_number(row.get(columns['parking_area_m2']))
    if parking is None:
        out.append(Finding(building, columns['parking_area_m2'],
                           'parking area missing; declare 0 when the building has no parking (D-19.2)'))
    elif parking < 0:
        out.append(Finding(building, columns['parking_area_m2'], f'parking area must be >= 0 m2, got {parking}'))
    large = str(row.get(columns['large_cooling_systems']) or '').strip()
    if not large:
        out.append(Finding(building, columns['large_cooling_systems'],
                           'large air-conditioning systems not declared (write None when there are none, D-19.2)'))
    split = parse_number(row.get(columns['split_units']))
    if split is None:
        out.append(Finding(building, columns['split_units'], 'number of split units missing (D-19.2)'))
    elif split < 0 or split != int(split):
        out.append(Finding(building, columns['split_units'], f'number of split units must be an integer >= 0, '
                                                              f'got {split}'))
    return out


def check_bills(building: str, rows: Optional[Sequence[Mapping[str, object]]]) -> Tuple[List[Finding], int]:
    """D-19.2 bills of one building. ``rows`` are dicts with month, year, peak_kwh, offpeak_kwh and load_factor or
    max_demand_kw; None means the building has no bill file. Returns the findings and the measured months."""
    if rows is None:
        return [Finding(building, 'bills', 'no measured bills: the building is rejected (D-19.2)')], 0
    out, measured = [], 0
    no_demand, bad_lf, incomplete = [], [], []
    for row in rows:
        month = row.get('month')
        label = f'{row.get("year")}-{month:02d}' if isinstance(month, int) else f'{row.get("year")}-?'
        peak, offpeak = row.get('peak_kwh'), row.get('offpeak_kwh')
        if not isinstance(month, int) or row.get('year') is None or peak is None or offpeak is None or peak < 0 or offpeak < 0 or peak + offpeak <= 0:
            incomplete.append(label)
            continue
        measured += 1
        demand, lf = row.get('max_demand_kw'), row.get('load_factor')
        if demand is not None and demand > 0:
            continue
        if lf is None:
            no_demand.append(label)
        elif not 0 < lf <= 1:
            bad_lf.append(label)
    if incomplete:
        out.append(Finding(building, 'peak / off-peak energy',
                           f'months without both energies: {incomplete}', WARNING))
    if no_demand:
        out.append(Finding(building, 'maximum demand / load factor',
                           f'months without maximum demand or load factor: {no_demand}', WARNING))
    if bad_lf:
        out.append(Finding(building, 'load factor', f'load factor outside (0, 1] in {bad_lf}; those months '
                                                         'give no maximum demand', WARNING))
    usable = measured - len(no_demand) - len(bad_lf)
    if measured == 0:
        out.append(Finding(building, 'bills', 'no month with measured peak and off-peak energy: the building is '
                                                 'rejected (D-19.2)'))
    elif usable <= 0:
        out.append(Finding(building, 'maximum demand / load factor',
                           'no measured month gives the maximum demand (D-19.2): the building is rejected'))
    return out, measured


def read_inventory(path: Path, columns: Mapping[str, str] = INVENTORY_COLUMNS) -> Dict[str, Mapping[str, str]]:
    """Rows of building.csv keyed by the building id; a missing column is an error for every building."""
    with Path(path).open('r', encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in columns.values() if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f'{path}: inventory columns missing {missing} (D-19.2)')
        rows = {}
        for row in reader:
            building = str(row.get(columns['id']) or '').strip()
            if not building:
                continue
            if building in rows:
                raise ValueError(f'{path}: building {building} appears twice in the inventory')
            rows[building] = row
    return rows


def _read_text(path: Path) -> str:
    raw = Path(path).read_bytes()
    for encoding in ('utf-8-sig', 'cp1252'):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f'{path}: unsupported text encoding')


def read_bills(path: Path) -> Tuple[List[dict], List[str]]:
    """Monthly rows of one bill file and the D-19.2 columns it lacks (empty list when complete)."""
    lines = _read_text(path).splitlines()
    reader = csv.reader(lines, delimiter=';')
    header = [normalize(h) for h in next(reader, [])]
    index = {name: header.index(key) for name, key in BILL_COLUMNS.items() if key in header}
    demand_at = next((header.index(k) for k in MAX_DEMAND_COLUMNS if k in header), None)
    missing = [BILL_COLUMNS[k] for k in ('month', 'peak_kwh', 'offpeak_kwh') if k not in index]
    if 'load_factor' not in index and demand_at is None:
        missing.append('factorcarga or maximademanda')
    if missing:
        return [], missing
    year_at = index['month'] + 1
    rows = []
    for raw in reader:
        if len(raw) <= max(index.values()) or not raw[index['month']].strip():
            continue
        month = MONTHS.get(normalize(raw[index['month']])[:3])
        year = parse_number(raw[year_at]) if len(raw) > year_at else None
        rows.append({'month': month, 'year': None if year is None else int(year),
                     'peak_kwh': parse_number(raw[index['peak_kwh']]),
                     'offpeak_kwh': parse_number(raw[index['offpeak_kwh']]),
                     'load_factor': parse_number(raw[index['load_factor']]) if 'load_factor' in index else None,
                     'max_demand_kw': parse_number(raw[demand_at]) if demand_at is not None else None})
    return rows, []


def check_site_data(inventory: Mapping[str, Mapping[str, object]],
                    bills: Mapping[str, Optional[Sequence[Mapping[str, object]]]], *,
                    columns: Mapping[str, str] = INVENTORY_COLUMNS,
                    declared_schedules: Optional[Mapping[str, object]] = None) -> ChecklistReport:
    """FR-019.2: every building of the inventory and every bill file, checked before the dataset is built.

    ``bills`` maps a building to its bill rows (None when the file is absent). A bill without an inventory row is an
    error too: the building cannot enter without its inventory data (SPEC-016 D-V6-117)."""
    findings, months = [], {}
    for building in sorted(inventory, key=_natural):
        findings += check_inventory_row(building, inventory[building], columns)
        rows = bills.get(building)
        bill_findings, months[building] = check_bills(building, rows)
        findings += bill_findings
    for building in sorted(set(bills) - set(inventory), key=_natural):
        findings.append(Finding(building, 'inventory', 'bill file without an inventory row: the building has '
                                                        'no roofed area, parking or air-conditioning (D-19.2)'))
    for building in sorted(set(declared_schedules or {}) - set(inventory), key=_natural):
        findings.append(Finding(building, 'declared schedule', 'schedule declared for a building that is not in '
                                                               'the inventory'))
    return ChecklistReport(tuple(sorted(set(inventory) | set(bills), key=_natural)), tuple(findings), months)


def check_folder(folder: Path, *, inventory_name: str = 'building.csv',
                 columns: Mapping[str, str] = INVENTORY_COLUMNS) -> ChecklistReport:
    """FR-019.2 on a folder with the inventory and one ``<ID>.csv`` bill file per building."""
    folder = Path(folder)
    inventory_path = folder/inventory_name
    if not inventory_path.is_file():
        finding = Finding('<site>', inventory_name, f'inventory not found in {folder} (D-19.2)')
        return ChecklistReport((), (finding,), {})
    inventory = read_inventory(inventory_path, columns)
    bills, extra = {}, []
    for building in inventory:
        path = folder/f'{building}.csv'
        if not path.is_file():
            bills[building] = None
            continue
        rows, missing = read_bills(path)
        if missing:
            extra.append(Finding(building, ', '.join(missing), f'bill file {path.name} lacks the columns'))
            bills[building] = []
        else:
            bills[building] = rows
    for path in sorted(folder.glob('*.csv')):
        if path.name != inventory_name and path.stem not in inventory:
            bills[path.stem] = read_bills(path)[0]
    report = check_site_data(inventory, bills, columns=columns)
    return ChecklistReport(report.buildings, tuple(extra) + report.findings, report.measured_months)


def format_report(report: ChecklistReport) -> str:
    lines = [f'D-19.2 data checklist: {len(report.buildings)} buildings, {len(report.errors)} errors, '
             f'{len(report.warnings)} warnings']
    lines += [f'  {finding}' for finding in report.findings]
    lines.append('  result: ' + ('ready to build' if report.ok else
                                 f'rejected {list(report.rejected)}; do not build'))
    return '\n'.join(lines)


def _natural(name: str):
    digits = ''.join(ch for ch in name if ch.isdigit())
    return (name.rstrip('0123456789'), int(digits) if digits else -1, name)
