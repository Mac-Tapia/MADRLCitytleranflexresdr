# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-74: the dataset buildings are Building_0 .. Building_<n-1> in inventory order, each with its original_id
"""SPEC-016 D-V6-74 (owner, 2026-12-04): dataset building names 0..n-1, the inventory ID kept for traceability.

The sources (inventory, bills, thermal decisions, every per-building input) keep the inventory ID (B02, B03, ...).
The written dataset names its buildings Building_0 .. Building_<n-1> in inventory order, which is the index the
agents use, and every building of the schema carries ``original_id`` ("B02"). audit/building_id_map.json holds
the map dataset name -> original ID; its sha256 goes into the build manifest.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable, Mapping

DECISION = 'SPEC-016 D-V6-74 (owner, 2026-12-04)'
MAP_FILE = 'building_id_map.json'


def original_label(original: int) -> str:
    """Inventory ID of a building as written in the sources: B02, B17."""
    return f'B{int(original):02d}'


def label_number(label: str) -> int:
    """B02 -> 2."""
    text = str(label)
    if not (text.startswith('B') and text[1:].isdigit()):
        raise ValueError(f'{label!r} is not an inventory building ID (B<nn>)')
    return int(text[1:])


def id_map(buildings: Iterable[int]) -> dict:
    """{dataset name: original ID} in inventory order (the order of ``buildings``)."""
    originals = [int(b) for b in buildings]
    if len(set(originals)) != len(originals):
        raise ValueError(f'repeated building IDs in {originals}')
    return {f'Building_{k}': original_label(b) for k, b in enumerate(originals)}


def map_document(buildings: Iterable[int]) -> dict:
    mapping = id_map(buildings)
    return {'decision': DECISION, 'order': 'inventory order (ID_Edificio of raw/buildingcsv/building.csv)',
            'note': 'dataset name -> original inventory ID; sources and audits keyed by number use the original ID',
            'map': mapping}


def write_map(audit_dir: Path, buildings: Iterable[int]) -> tuple:
    """Write audit/building_id_map.json; returns (path, sha256 of its bytes)."""
    path = Path(audit_dir)/MAP_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(map_document(buildings), indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    path.write_bytes(payload)
    return path, hashlib.sha256(payload).hexdigest()


def originals_by_name(schema: Mapping) -> dict:
    """{dataset name: original number}. A schema without original_id (trial14 and earlier) names buildings by it."""
    out = {}
    for name, config in (schema.get('buildings') or {}).items():
        label = (config or {}).get('original_id')
        out[name] = label_number(label) if label is not None else int(str(name).rsplit('_', 1)[1])
    return out


def dataset_name(schema: Mapping, original: int) -> str:
    """Schema key of the building whose inventory ID is ``original``."""
    for name, number in originals_by_name(schema).items():
        if number == int(original):
            return name
    raise KeyError(f'{original_label(original)} is not in the schema')


def _rename(directory: Path, renames: Mapping[str, str]) -> None:
    """Rename files in two steps so that Building_2 -> Building_0 never overwrites a file still to be renamed."""
    staged = {}
    for old, new in renames.items():
        if old == new:
            continue
        temporary = directory/f'.renumber_{old}'
        (directory/old).rename(temporary)
        staged[temporary] = directory/new
    for temporary, target in staged.items():
        if target.exists():
            raise FileExistsError(f'{target.name} exists before the renumbering wrote it')
        temporary.rename(target)


def renumber_dataset(dataset_dir: Path, buildings: Iterable[int]) -> dict:
    """D-V6-74: rename the schema buildings and their per-building files; returns {new name: original label}.

    Per-building files named after the building (Building_<b>.csv, pricing_<b>.csv, bill_tariff_Building_<b>.csv)
    take the new name. Charger and EV identifiers already carry the inventory ID (B02_pickup_unit_01_socket_1,
    B02_pickup_01) and stay as they are: they are unique and traceable.
    """
    dataset_dir = Path(dataset_dir)
    schema_path = dataset_dir/'schema.json'
    schema = json.loads(schema_path.read_text(encoding='utf-8'))
    originals = [int(b) for b in buildings]
    mapping = id_map(originals)
    old_buildings = schema['buildings']
    if set(old_buildings) != {f'Building_{b}' for b in originals}:
        raise ValueError(f'schema buildings {sorted(old_buildings)} differ from the site {originals}')
    files = {}
    renamed = {}
    for k, original in enumerate(originals):
        new = f'Building_{k}'
        config = dict(old_buildings[f'Building_{original}'])
        for key, old_file, new_file in (('energy_simulation', f'Building_{original}.csv', f'Building_{k}.csv'),
                                        ('pricing', f'pricing_{original}.csv', f'pricing_{k}.csv'),
                                        ('bill_tariff', f'bill_tariff_Building_{original}.csv',
                                         f'bill_tariff_Building_{k}.csv')):
            if key not in config:
                continue
            if config[key] != old_file:
                raise ValueError(f'{original_label(original)}: {key} is {config[key]!r}, expected {old_file!r}')
            files[old_file] = new_file
            config[key] = new_file
        config['original_id'] = original_label(original)
        renamed[new] = config
    _rename(dataset_dir, files)
    schema['buildings'] = renamed
    schema_path.write_text(json.dumps(schema, indent=2, ensure_ascii=False), encoding='utf-8')
    metadata_path = dataset_dir/'building_metadata.json'
    if metadata_path.exists():
        metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
        metadata['building_id_map'] = mapping
        metadata['building_id_note'] = (f'{DECISION}: building_types and other per-building keys of this file are '
                                        'original inventory numbers; building_id_map gives the dataset name')
        metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False), encoding='utf-8')
    return mapping


__all__ = ['DECISION', 'MAP_FILE', 'original_label', 'label_number', 'id_map', 'map_document', 'write_map',
           'originals_by_name', 'dataset_name', 'renumber_dataset']
