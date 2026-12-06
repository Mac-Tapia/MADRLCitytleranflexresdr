"""Acceptance gates of the EV layer of iquitos_v6 (SPEC-016), checked on the dataset the build wrote.

Decisions checked here (governance/decision_traceability.yaml):
  D-V6-89: every building of the site has at least one EV and the minimum dual-socket charger (pilot minimum)
  D-V6-88: the installed sockets never exceed the charging points (PC) the declared use allows (D-V6-85)
  D-V6-88/90: every class with EVs in a building has a socket of its class (the online queue serves a class only on
           its own sockets; audit 2026-12-05)
  D-V6-90: the schema runs the online queue and every building with sockets has its arrivals table
  D-V6-97: every EV class carries its energy per km and the tailpipe CO2 of the combustion vehicle it replaces

Each gate returns its verdict and the buildings or classes that fail it, so that the acceptance names the cause.
"""
from __future__ import annotations

from pathlib import Path
from typing import Mapping

CLASSES = ('moto', 'mototaxi', 'pickup')


def _sockets(entry: Mapping) -> int:
    return len(entry.get('chargers') or {})


def pilot_minimum_gate(fleet: Mapping[str, Mapping], *, min_vehicles: int, min_sockets: int) -> dict:
    """D-V6-89: at least ``min_vehicles`` EVs and ``min_sockets`` sockets in every building of the fleet audit
    (audit/ev_fleet_v6.json; the gate ev_fleet_written ties its sockets to the chargers of the schema)."""
    failing = {b: {'vehicles': int(row['vehicles']), 'sockets': int(row['chargers'])} for b, row in fleet.items()
               if int(row['vehicles']) < min_vehicles or int(row['chargers']) < min_sockets}
    return {'passed': bool(fleet) and not failing, 'failing': failing}


def sockets_within_charging_points_gate(fleet: Mapping[str, Mapping]) -> dict:
    """D-V6-88 and D-V6-85: installed sockets <= the PC of the building (audit/ev_fleet_v6.json rows)."""
    failing = {b: {'sockets': int(row['chargers']), 'charging_points': int(row['ev_pilot']['charging_points'])}
               for b, row in fleet.items() if int(row['chargers']) > int(row['ev_pilot']['charging_points'])}
    return {'passed': not failing, 'failing': failing}


def every_class_has_a_socket_gate(fleet: Mapping[str, Mapping]) -> dict:
    """D-V6-88/90: a class with EVs in a building has at least one socket of its class (audit/ev_fleet_v6.json rows
    ``fleet`` and ``class_chargers``); otherwise its sessions could never be served."""
    failing = {b: [c for c, n in (row.get('fleet') or {}).items()
                   if int(n) > 0 and int((row.get('class_chargers') or {}).get(c, 0)) < 1]
               for b, row in fleet.items()}
    failing = {b: classes for b, classes in failing.items() if classes}
    return {'passed': not failing, 'failing': failing}


def online_queue_gate(schema: Mapping, dataset_dir: Path) -> dict:
    """D-V6-90: ``electric_vehicle_queue: online`` and an existing arrivals table in every building with sockets."""
    failing = {}
    for name, entry in schema['buildings'].items():
        if not _sockets(entry):
            continue
        table = entry.get('electric_vehicle_arrivals')
        if not table or not (Path(dataset_dir)/table).is_file():
            failing[name] = table or 'missing'
    passed = schema.get('electric_vehicle_queue') == 'online' and not failing
    return {'passed': passed, 'queue': schema.get('electric_vehicle_queue'), 'failing': failing}


def direct_co2_factors_gate(schema: Mapping, classes=CLASSES) -> dict:
    """D-V6-97: positive kwh_per_km and non-negative tailpipe_co2_kg_per_km for every EV class in the schema."""
    declared = schema.get('electric_vehicle_classes') or {}
    failing = [c for c in classes
               if float((declared.get(c) or {}).get('kwh_per_km') or 0.0) <= 0.0
               or float((declared.get(c) or {}).get('tailpipe_co2_kg_per_km', -1.0)) < 0.0]
    return {'passed': not failing, 'failing': failing}


def ev_layer_gates(schema: Mapping, fleet: Mapping[str, Mapping], dataset_dir: Path, *, min_vehicles: int,
                   min_sockets: int) -> dict[str, dict]:
    """All EV-layer gates by name, as the build writes them to audit/ev_layer_gates.json."""
    return {'ev_pilot_minimum': pilot_minimum_gate(fleet, min_vehicles=min_vehicles, min_sockets=min_sockets),
            'ev_sockets_within_charging_points': sockets_within_charging_points_gate(fleet),
            'ev_every_class_has_a_socket': every_class_has_a_socket_gate(fleet),
            'ev_online_queue_written': online_queue_gate(schema, dataset_dir),
            'ev_direct_co2_factors': direct_co2_factors_gate(schema)}
