"""Chargers and vehicles of iquitos_v6 from verified sources (SPEC-016 D-V6-6 and D-V6-21, FR-016.5).

Decisions implemented here (governance/decision_traceability.yaml):
  D-V6-82: every class charges on the same mode 3 dual-socket wallbox (ev_v6.yaml); the vehicle limits the power
  D-V6-83: EVs = spaces x cited peak parking occupancy x penetration
  D-V6-85: EV pilot by the declared use: PC charging points (configs/dataset/ev_pilot_by_use.yaml)
  D-V6-89: every building of the site has at least one EV and one dual-socket charger (pilot minimum)
  D-V6-94: PE per class, the same in every building (pickup 5 % cited, NDC ECM30; moto and mototaxi 1 %, owner
           assumption); the use sets the PC only
  D-V6-95: class shares of the Iquitos fleet replace the 80/20 split by predominant type
  D-V6-136: one city-wide composition, the MTC 2023 registry quoted by the PDM Iquitos 2025-2045

Spaces = parking area / area per space (RNE A.010 dimensions with half the aisle); charging points (PC) by the
declared use (D-V6-85, configs/dataset/ev_pilot_by_use.yaml); EVs = concurrent vehicles x class share x class PE
(D-V6-83/94/95), with at least one EV and one dual-socket charger in every building (D-V6-89). Heavy-vehicle buildings count their
parking as light spaces and leave the heavy fleet out of electrification, declared.

D-V6-23: three classes, electric motorcycles, mototaxis and V2G pickups, in every building, split by the class shares
of the Iquitos fleet (D-V6-95, which replaces the 80/20 split by predominant type of D-V6-26), with largest-remainder
rounding. Only the pickups discharge to the building.

D-V6-76 (owner 2026-12-05): no building has a use type. The spaces are the parking area of the inventory over the
smallest A.010 area of the space class (a declared bound, no public/private choice by type), and the coincidence cap
of D.S. 036-2023-EM art. 13.3.1 is the table with its largest first threshold (a declared bound, no type row).

D-V6-83 (owner 2026-12-05): the EVs count the vehicles parked at the same time, spaces x the peak occupancy of
the parking (practical capacity, cited), not every space. D-V6-82: every class charges on the same mode 3
dual-socket wallbox (configs/dataset/ev_v6.yaml).

D-V6-85 (owner 2026-12-05): Iquitos has no EV today, so the EV layer is a pilot whose charging points (PC, EPBD 2024
art. 14(1)) follow the use the inventory declares for the building; its PE is the one per class (D-V6-94). Only this EV layer reads that
use; schedules, HVAC norms and loads stay without a type (D-V6-76).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

import yaml

CLASSES = ('moto', 'mototaxi', 'pickup')


REPO = Path(__file__).resolve().parents[3]


def load_ev_rules(path: Path) -> dict:
    """ev_v6.yaml with its D-V6-85 pilot file merged under ``pilot`` (the file path is repo-relative)."""
    rules = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    reference = rules.get('pilot_by_use')
    if reference:
        rules['pilot'] = yaml.safe_load((REPO/reference['file']).read_text(encoding='utf-8'))
    return rules


def _group(use: str, groups: Mapping, kind: str) -> tuple[str, Mapping]:
    matches = [(name, g) for name, g in groups.items() if use in g['uses']]
    if len(matches) != 1:
        raise ValueError(f'D-V6-85: declared use {use!r} must be in exactly one {kind} group of the EV pilot, '
                         f'found {[m[0] for m in matches]}; the owner maps it in configs/dataset/ev_pilot_by_use.yaml')
    return matches[0]


def class_penetration(rules: Mapping) -> dict[str, float]:
    """D-V6-94 (owner 2026-12-05, replaces the PE steps by use of D-V6-85): the PE of each class, the same in every
    building (pickup 5 %, cited, NDC ECM30; moto and mototaxi 1 %, owner assumption: no target exists for L-category
    vehicles, configs/dataset/ev_v6.yaml)."""
    return {c: float(rules['classes'][c]['penetration']['value']) for c in CLASSES}


def pilot_charging_points(use: str, rules: Mapping) -> tuple[str, Mapping]:
    """D-V6-85: the PC rule (one point per ``per_spaces`` spaces above ``minimum_spaces``) of the declared use."""
    return _group(use, rules['pilot']['charging_point_groups'], 'charging-point')


def named_classes(vehicle_type: str, rules: Mapping) -> list[str]:
    """Classes named by the predominant type, in order (D-V6-24); the token map is site configuration."""
    tokens = rules['vehicle_type_tokens']
    named: list[str] = []
    for token in str(vehicle_type).split('_'):
        kind = tokens.get(token)
        if kind and kind not in named:
            named.append(kind)
    return named


def space_class(vehicle_type: str, rules: Mapping) -> str:
    """Parking space of the first named class: a motorcycle space, or a car space for pickups."""
    named = named_classes(vehicle_type, rules)
    return 'moto' if named and named[0] in ('moto', 'mototaxi') else 'car'


def class_weights(vehicle_type: str, rules: Mapping) -> dict[str, float]:
    """D-V6-95 (owner 2026-12-05, replaces the 80/20 split by predominant type of D-V6-26): the share of each class in
    the land vehicle fleet of Iquitos, the same in every building (D-V6-136: the city is uniform, MTC 2023 registry of
    the PDM Iquitos 2025-2045); ``vehicle_type`` no longer weighs."""
    composition = {c: float(rules['fleet_split']['composition'][c]) for c in CLASSES}
    total = sum(composition.values())
    if total <= 0:
        raise ValueError('fleet_split.composition must add up to a positive share')
    return {c: composition[c]/total for c in CLASSES}


def _largest_remainder(raw: Mapping[str, float], total: int) -> dict[str, int]:
    counts = {c: int(raw[c]) for c in CLASSES}
    for kind in sorted(CLASSES, key=lambda c: -(raw[c] - counts[c]))[:total - sum(counts.values())]:
        counts[kind] += 1
    return counts


def fleet_split(vehicle_type: str, vehicles: int, rules: Mapping) -> dict[str, int]:
    weights = class_weights(vehicle_type, rules)
    return _largest_remainder({c: weights[c]*vehicles for c in CLASSES}, vehicles)


def concurrent_vehicles(spaces: int, rules: Mapping) -> float:
    """D-V6-83: the vehicles parked at the same time, spaces x the peak occupancy of the parking (practical
    capacity, cited), one value for every building."""
    occupancy = float(rules['parking_occupancy']['peak']['value'])
    if not 0.0 < occupancy <= 1.0:
        raise ValueError(f'peak parking occupancy must be in (0, 1], got {occupancy}')
    return spaces*occupancy


def penetrated_fleet(vehicle_type: str, spaces: int, rules: Mapping,
                     penetration: Mapping[str, float] = None) -> dict[str, int]:
    """D-V6-27 (3), D-V6-83, D-V6-94 and D-V6-95: EVs = sum over classes of the concurrent vehicles (spaces x peak
    occupancy) x the class's share of the Iquitos fleet x the class's penetration factor (D-V6-94).

    The total is rounded once and split by weight x PE (largest remainder); with one PE for every class
    this is the D-V6-26 split of round(PE x spaces x occupancy).
    """
    weights = class_weights(vehicle_type, rules)
    penetration = class_penetration(rules) if penetration is None else penetration
    shares = {c: weights[c]*float(penetration[c]) for c in CLASSES}
    total, vehicles = sum(shares.values()), int(round(concurrent_vehicles(spaces, rules)*sum(shares.values())))
    return _largest_remainder({c: shares[c]/total*vehicles if total else 0.0 for c in CLASSES}, vehicles)


def charger_split(chargers: int, fleet: Mapping[str, int]) -> dict[str, int]:
    """P-V6-14: chargers per class in proportion to its EVs, one per class with EVs first when they suffice."""
    with_ev = [c for c in CLASSES if fleet.get(c, 0) > 0]
    total = sum(fleet.get(c, 0) for c in CLASSES)
    if chargers <= 0 or total == 0:
        return {c: 0 for c in CLASSES}
    base = {c: (1 if c in with_ev else 0) for c in CLASSES} if chargers >= len(with_ev) else {c: 0 for c in CLASSES}
    rest = chargers - sum(base.values())
    extra = _largest_remainder({c: rest*fleet.get(c, 0)/total for c in CLASSES}, rest)
    return {c: base[c] + extra[c] for c in CLASSES}


@dataclass(frozen=True)
class EvPlan:
    space_class: str
    spaces: int
    chargers: int
    vehicles: int
    fleet: Mapping[str, int]
    note: str = ''
    class_chargers: Mapping[str, int] = None
    use: str = ''                       # D-V6-85: declared use of the inventory, read by the EV pilot only
    penetration_group: str = ''
    penetration: Mapping[str, float] = None
    charging_point_group: str = ''


def space_area_m2(kind: str, rules: Mapping) -> float:
    """D-V6-76: the smallest A.010 area of the space class, the declared bound of the spaces a parking can hold."""
    areas = [float(entry['value']) for name, entry in rules['space_m2'].items() if name.split('_')[0] == kind]
    if not areas:
        raise ValueError(f'no A.010 space area for class {kind!r}')
    return min(areas)


def ev_plan(*, parking_m2: float, vehicle_type: str, use: str, rules: Mapping) -> EvPlan:
    if parking_m2 < 0:
        raise ValueError(f'parking area must be non-negative, got {parking_m2}')
    kind = space_class(vehicle_type, rules)
    spaces = int(parking_m2//space_area_m2(kind, rules))
    pe_group, penetration = '', class_penetration(rules)        # D-V6-94: the use type no longer changes the PE
    pc_group, points = pilot_charging_points(use, rules)
    chargers = spaces//int(points['per_spaces']) if spaces > int(points['minimum_spaces']) else 0
    fleet = penetrated_fleet(vehicle_type, spaces, rules, penetration)
    # D-V6-89 (owner 2026-12-05, replaces P-V6-5 'no charging point, no EV'): every building has EVs and sockets. A low PE that rounds to no EV gives one EV of the
    # first class the predominant type names (pickup if none), and the PC is at least one dual-socket charger.
    minimum = int(rules['pilot_minimum']['sockets'])
    chargers = max(chargers, minimum)
    if not sum(fleet.values()):
        fleet = {c: 0 for c in CLASSES}
        fleet[(named_classes(vehicle_type, rules) or ['pickup'])[0]] = int(rules['pilot_minimum']['vehicles'])
    note = 'heavy vehicles excluded from electrification; light spaces only' \
        if vehicle_type in rules['heavy_vehicle_types'] else ''
    return EvPlan(space_class=kind, spaces=spaces, chargers=chargers, vehicles=sum(fleet.values()), fleet=fleet,
                  note=note, class_chargers=charger_split(chargers, fleet), use=use, penetration_group=pe_group,
                  penetration=penetration, charging_point_group=pc_group)


def coincidence_cap_kw(installed_kw: float, rules: Mapping) -> float:
    """Combined charging power allowed in a building (D-V6-27 FC, D.S. 036-2023-EM art. 13.3.1), as the declared
    bound of D-V6-76: the table with its largest first threshold, without assigning the building to a row."""
    table = rules['demand_factor']
    first, upper = max(float(v) for v in table['first_thresholds_kw']), float(table['upper_threshold_kw'])
    power = max(float(installed_kw), 0.0)
    return (min(power, first) + table['middle_factor']*max(min(power, upper) - first, 0.0)
            + table['upper_factor']*max(power - upper, 0.0))


def district_ev_plan(inventory: Mapping[int, object], rules: Mapping) -> dict[int, EvPlan]:
    return {bid: ev_plan(parking_m2=b.area_estacionamiento_m2, vehicle_type=b.tipo_vehiculo_predominante,
                         use=b.ev_pilot_use, rules=rules)
            for bid, b in inventory.items()}
