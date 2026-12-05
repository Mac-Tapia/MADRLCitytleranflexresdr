"""SPEC-019 D-19.3(c) (owner 2026-12-05): the declared use of each building describes the sample, nothing else.

The applied case is a sample of buildings of different uses (offices, commerce, health, education,
industry...). Their use, as the site inventory declares it (``Tipo_Uso_CityLearn`` of
``building.csv``), is reported in the thesis to show that diversity. No dataset module, schedule,
norm or policy reads it (SPEC-016 D-V6-76): each building keeps its own schedule inferred from its
bills, so the method stays universal for any building of a future concession.

The rows follow the campaign dataset (``audit/building_id_map.json``), so any number of buildings works.
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path
from typing import Dict, List

DECISION = 'D-19.3'
USE_COLUMN = 'Tipo_Uso_CityLearn'
SOURCE = 'inventario del sitio (building.csv, columna Tipo_Uso_CityLearn): uso declarado, solo descriptivo'


def _key(identifier: str) -> str:
    """B_02, B02 and B2 name the same inventory building (separators and leading zeros ignored)."""
    text = str(identifier).replace('_', '').replace('-', '').strip().upper()
    return re.sub(r'(?<=\D)0+(?=\d)', '', text)


def _area(value) -> object:
    """Roofed area in m2 from the inventory (decimal point or comma); None when absent or not a number."""
    text = str(value or '').strip().replace(',', '.')
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _order(item):
    """Dataset order: Building_<k> by k; any other name after them, by name."""
    tail = item[0].rsplit('_', 1)[-1]
    return (0, int(tail), item[0]) if tail.isdigit() else (1, 0, item[0])


def describe_sample(dataset_root: Path, inventory_csv: Path) -> List[Dict[str, object]]:
    """One row per building of the campaign dataset with its declared use, in dataset order."""
    mapping = json.loads((Path(dataset_root)/'audit'/'building_id_map.json').read_text(encoding='utf-8'))['map']
    inventory = {}
    with open(inventory_csv, encoding='utf-8-sig', newline='') as handle:
        for row in csv.DictReader(handle):
            key = _key(row['ID_Edificio'])
            if key in inventory:
                raise ValueError(f"{inventory_csv}: inventory ID {row['ID_Edificio']} appears twice")
            inventory[key] = row
    rows = []
    for dataset_name, original in sorted(mapping.items(), key=_order):
        row = inventory.get(_key(original))
        if row is None:
            raise ValueError(f'{dataset_name} ({original}) is not in the inventory {inventory_csv}')
        rows.append({'building': dataset_name, 'original_id': original, 'name': row.get('Nombre_Edificio'),
                     'declared_use': (row.get(USE_COLUMN) or '').strip() or None,
                     'roofed_area_m2': _area(row.get('Area_Techada_m2'))})
    return rows


def sample_markdown(rows: List[Dict[str, object]]) -> str:
    """Table for the thesis (Cap. 3): the diversity of the sample, with its source."""
    uses = sorted({str(r['declared_use']) for r in rows if r['declared_use']})
    lines = [f'Muestra de {len(rows)} edificios con {len(uses)} usos declarados distintos. Fuente: {SOURCE}. '
             'El uso no entra en el dataset ni en el modelo; cada edificio tiene su horario inferido de sus facturas.',
             '', '| Edificio | ID original | Nombre | Uso declarado | Área techada (m²) |', '|---|---|---|---|---|']
    for r in rows:
        area = '' if r['roofed_area_m2'] is None else f"{r['roofed_area_m2']:,.0f}".replace(',', ' ')
        lines.append(f"| {r['building']} | {r['original_id']} | {r['name']} | {r['declared_use'] or 'sin dato'} | {area} |")
    return '\n'.join(lines) + '\n'
