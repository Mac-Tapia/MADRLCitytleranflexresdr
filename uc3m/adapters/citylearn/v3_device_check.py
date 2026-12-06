"""Every agent controls only devices that exist, and every device answers its action (SPEC-016 D-V6-120).

Run on the frozen splits by tools/dataset/split_campaign.py, which writes ``v3_device_check.json`` next to
``split_smoke.json`` and refuses the splits when a problem is found, so the campaign is checked by the project and
not by hand. Not training: a fixed probe through the CityLearn v3 simulator the three MADRL train on.

Static checks, on every split and for any site:
  * a storage action (electrical_storage, dhw_storage, cooling_storage, heating_storage) exists if and only if the
    building has that storage with capacity > 0;
  * every charger of the schema has its electric_vehicle_storage action;
  * the PV nominal power of the simulator is the one of the schema.
Dynamic probe, on the training split: storages are asked to charge (+1) for the first half of the probe and to
discharge (-1) for the second half, cooling at half power and chargers at full power. Each battery and each thermal
tank must rise during the first half; each building with PV must generate; each building with chargers must charge
some EV within the probe (one week by default, so that weekends and holidays do not hide a charger); observations
and rewards must stay finite.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, List, Mapping

import numpy as np

from uc3m.adapters.citylearn.fresh_observations import SPLITS, v3_env

STORAGES = (('electrical_storage', 'electrical_storage'), ('dhw_storage', 'dhw_storage'),
            ('cooling_storage', 'cooling_storage'), ('heating_storage', 'heating_storage'))
EV_PREFIX = 'electric_vehicle_storage_'
DECISION = 'SPEC-016 D-V6-120'


def _capacity(building, attribute: str) -> float:
    device = getattr(building, attribute, None)
    return float(getattr(device, 'capacity', 0.0) or 0.0) if device is not None else 0.0


def static_problems(env, schema: Mapping) -> List[str]:
    """Actions present only for devices that exist; one action per charger; PV as declared."""
    problems = []
    for building, actions in zip(env.buildings, env.action_names):
        declared = schema['buildings'][building.name]
        for action, attribute in STORAGES:
            has_device = _capacity(building, attribute) > 0
            if (action in actions) != has_device:
                problems.append(f'{building.name}: action {action} {"missing" if has_device else "present"} with '
                                f'{attribute} capacity {_capacity(building, attribute)}')
        for charger in (declared.get('chargers') or {}):
            if f'{EV_PREFIX}{charger}' not in actions:
                problems.append(f'{building.name}: charger {charger} has no action')
        want = float(((declared.get('pv') or {}).get('attributes') or {}).get('nominal_power') or 0.0)
        got = float(getattr(building.pv, 'nominal_power', 0.0) or 0.0)
        if not math.isclose(want, got, rel_tol=1e-9, abs_tol=1e-9):
            problems.append(f'{building.name}: PV nominal power {got} kW in the simulator, {want} kW in the schema')
    return problems


def _probe_action(name: str, charging: bool) -> float:
    if name.startswith(EV_PREFIX):
        return 1.0
    if name == 'cooling_device':
        return 0.5
    if name in {a for a, _ in STORAGES}:
        return 1.0 if charging else -1.0
    return 0.0


def dynamic_problems(env, steps: int) -> List[str]:
    """Fixed charge-then-discharge probe of ``steps`` hours from the first hour of the split."""
    problems = []
    env.reset()
    half = steps//2
    finite = True
    for t in range(steps):
        actions = [[_probe_action(n, t < half) for n in names] for names in env.action_names]
        result = env.step(actions)
        observations, rewards = result[0], result[1]
        finite = finite and all(math.isfinite(float(v)) for agent in observations for v in agent) \
            and all(math.isfinite(float(r)) for r in np.ravel(rewards))
        if bool(result[2]) or (len(result) > 4 and bool(result[3])):
            break
    if not finite:
        problems.append('non-finite observation or reward in the probe')
    for building in env.buildings:
        for action, attribute in STORAGES:
            if _capacity(building, attribute) > 0 and action in building.active_actions:
                soc = np.asarray(getattr(building, attribute).soc[:half + 1], dtype=float)
                if not np.nanmax(soc) > float(soc[0]) + 1e-6:
                    problems.append(f'{building.name}: {attribute} SOC does not rise with a charge action')
        if float(getattr(building.pv, 'nominal_power', 0.0) or 0.0) > 0 \
                and not np.abs(np.asarray(building.solar_generation[:steps], dtype=float)).sum() > 0:
            problems.append(f'{building.name}: no PV generation in {steps} h')
        chargers = building.electric_vehicle_chargers or []
        if chargers and not sum(float(np.nansum(np.asarray(c.electricity_consumption[:steps], dtype=float)))
                                for c in chargers) > 0:
            problems.append(f'{building.name}: no charger draws energy at full action in {steps} h')
        if 'cooling_device' in building.active_actions \
                and not np.asarray(building.cooling_electricity_consumption[:steps], dtype=float).sum() > 0:
            problems.append(f'{building.name}: the cooling device draws nothing at half power in {steps} h')
    return problems


def check_splits(campaign_root: Path, probe_steps: int = 168) -> Dict[str, object]:
    """The report written to ``v3_device_check.json``; ``ok`` is False when any problem is found."""
    import json
    root = Path(campaign_root)
    report: Dict[str, object] = {'decision': DECISION, 'probe_steps': probe_steps, 'splits': {}}
    problems: List[str] = []
    for split_id, _, _, _ in SPLITS:
        schema_path = root/'splits'/split_id/'schema.json'
        schema = json.loads(schema_path.read_text(encoding='utf-8'))
        env = v3_env(schema_path)
        found = static_problems(env, schema)
        if split_id == 'train_2023':
            found += dynamic_problems(env, probe_steps)
        report['splits'][split_id] = {
            'agents': len(env.buildings),
            'actions': {b.name: list(a) for b, a in zip(env.buildings, env.action_names)},
            'problems': found}
        problems += [f'{split_id}: {p}' for p in found]
    report['problems'] = problems
    report['ok'] = not problems
    return report


__all__ = ['check_splits', 'static_problems', 'dynamic_problems', 'DECISION']
