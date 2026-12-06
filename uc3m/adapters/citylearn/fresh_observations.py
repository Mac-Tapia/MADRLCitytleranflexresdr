"""CityLearn side of the T3 temporal contract: frozen observation limits.

CityLearn estimates observation bounds from the simulation window of the
schema it loads. A validation or test environment would therefore refit the
scaler on held-out data. ``frozen_observation_limits`` replaces that estimate,
for the duration of a block, with the bounds fitted once on the training
split; an observation without a frozen bound fails instead of being refit.
The dependency itself is never edited.
"""
from __future__ import annotations

import contextlib
from dataclasses import replace
import json
import math
from pathlib import Path
from typing import Dict, Mapping

from uc3m.application.dataset.splits import FUTURE_MARKER, NormalizerSpec, SPLITS


def v3_env(schema_path, **kwargs):
    """The CityLearn v3 simulator of a schema, the one the three MADRL train on (SPEC-016 D-V6-115).

    Every frozen limit, design draw and split smoke goes through the single v3 constructor, so the batteries carry
    their datasheet curves (D-V6-114) and every v3 adjustment applies; a bare CityLearnEnv is CityLearn v2.
    """
    from citylearn.dec_pomdp import make_citylearn_v3_simulator
    return make_citylearn_v3_simulator(schema_path, **kwargs)


def _limits_by_building(split_dir: Path, periodic: bool):
    env = v3_env(Path(split_dir)/'schema.json')
    try:
        rows = {}
        for building in env.buildings:
            # CityLearn also asks for every catalog observation (include_all=True) when
            # it builds its spaces, so the frozen table covers active and inactive ones.
            low, high = building.estimate_observation_space_limits(include_all=True, periodic_normalization=periodic)
            rows[building.name] = {name: (float(low[name]), float(high[name])) for name in low}
        return rows
    finally:
        close = getattr(env, 'close', None)
        if callable(close):
            close()


DESIGN_SEED = 0  # one declared draw of unset device parameters, reused by every treatment
DEVICE_ATTRIBUTES = ('nominal_power', 'efficiency', 'target_cooling_temperature', 'target_heating_temperature')


def design_device_sizes(dataset_dir: Path, design_seed: int = DESIGN_SEED):
    """The campaign's fixed physical design, drawn once on the built dataset.

    CityLearn autosizes devices on the loaded window and samples unset device
    parameters (heat pump efficiency, target temperatures) from the env seed.
    Freezing them makes the system identical in every split and every seed.
    Parameters the schema already declares (campaign v2: the heat-pump efficiency
    and target temperature the bills were calibrated with) are kept exactly; a
    runtime value that differs from the declared one is an error, not a redraw.
    """
    schema = json.loads((Path(dataset_dir)/'schema.json').read_text(encoding='utf-8'))
    env = v3_env(Path(dataset_dir)/'schema.json', random_seed=design_seed)
    env.reset()
    sizes = {}
    for building in env.buildings:
        config = schema['buildings'][building.name]
        row = {}
        for name in ('cooling_device', 'heating_device', 'dhw_device'):
            device = getattr(building, name, None)
            if not isinstance(config.get(name), dict) or device is None or device.nominal_power is None:
                continue
            row[name] = {attr: float(getattr(device, attr)) for attr in DEVICE_ATTRIBUTES
                         if getattr(device, attr, None) is not None}
            declared = dict(config[name].get('attributes') or {})
            for attr in DEVICE_ATTRIBUTES:
                if attr == 'nominal_power' or declared.get(attr) is None:
                    continue
                if not math.isclose(row[name].get(attr, math.nan), float(declared[attr]), rel_tol=0, abs_tol=1e-12):
                    raise ValueError(f'{building.name}.{name}.{attr}: runtime {row[name].get(attr)} differs '
                                     f'from the calibration value {declared[attr]} in schema.json')
                row[name][attr] = float(declared[attr])
        if row:
            sizes[building.name] = row
    return sizes


def citylearn_limits(split_dir: Path):
    """Raw-unit bounds as CityLearn estimates them on this split's window only."""
    return _limits_by_building(split_dir, periodic=False)


def citylearn_periodic_limits(split_dir: Path):
    return _limits_by_building(split_dir, periodic=True)


@contextlib.contextmanager
def frozen_observation_limits(spec: NormalizerSpec, building_class=None):
    """Serve training-split bounds to every Building built inside the block."""
    if building_class is None:
        from citylearn.building import Building as building_class
    original = building_class.estimate_observation_space_limits

    def frozen(self, include_all=None, periodic_normalization=None):
        low, high = original(self, include_all=include_all, periodic_normalization=periodic_normalization)
        table = spec.periodic_bounds if periodic_normalization and spec.periodic_bounds else spec.bounds
        if self.name not in table:
            raise KeyError(f'{self.name}: no frozen observation bounds fitted on train')
        frozen_rows = table[self.name]
        missing = [name for name in low if name not in frozen_rows]
        if missing:
            raise KeyError(f'{self.name}: observations without frozen train bounds: {missing}')
        return ({name: frozen_rows[name][0] for name in low}, {name: frozen_rows[name][1] for name in high})

    building_class.estimate_observation_space_limits = frozen
    # SPEC-016 D-V6-101: the v3 reward references and bill bounds fitted on train hold in every split.
    references = contextlib.nullcontext()
    if spec.v3_references:
        from citylearn.v3.reward import frozen_baseline_references
        references = frozen_baseline_references(spec.v3_references)
    try:
        with references:
            yield
    finally:
        building_class.estimate_observation_space_limits = original


def fit_v3_references(split_dir: Path, spec: NormalizerSpec, scenario_catalog=None, scenario: str = 'E1',
                      grid_connection=None):
    """SPEC-016 D-V6-101: v3 reward references and bill bounds of the training split's uncontrolled run, over its
    full window, under its frozen bounds and recorded tariff; JSON-ready (lists and floats). SPEC-016 D-V6-103: with
    ``grid_connection`` (uc3m.application.dataset.grid_connection.connection_limits) the reward's dso_excess reference
    is fitted against those limits and the references carry them (``grid_connection``), with their derivation."""
    from citylearn.v3.environment import make_citylearn_v3_env
    from citylearn.v3.reward import grid_connection_limits
    from uc3m.adapters.citylearn.tariff import recorded_tariff
    spec = replace(spec, v3_references={})          # fit afresh, never from references already in the spec
    with recorded_tariff(scenario_catalog, scenario), frozen_observation_limits(spec), \
            grid_connection_limits(grid_connection):
        env = make_citylearn_v3_env(schema_path=Path(split_dir)/'schema.json', scenario=scenario, seed=0,
                                    normalize_observations=True)
        try:
            core = env.env
            while not hasattr(core, 'reward_function') and hasattr(core, 'env'):
                core = core.env
            refs = json.loads(json.dumps(dict(core.reward_function._baseline_refs or {}), default=float))
            bill = getattr(env, '_bill', None)
            if bill is not None:
                refs['bill_export_bound'] = [float(v) for v in bill.export_bound]
                refs['bill_demand_bound'] = [float(v) for v in bill.demand_bound]
                # SPEC-016 D-V6-110 (audit 2026-12-05, I2): the bounds of the month block peak and of the pending
                # demand charge, also fitted on train (Kapoor & Narayanan 2023, leakage L1.2)
                refs['bill_peak_bound'] = [float(v) for v in bill.peak_bound]
                refs['bill_debt_bound'] = [float(v) for v in getattr(env, '_debt_high', None) or []]
            refs.pop('frozen_from', None)
            if grid_connection:
                refs['grid_connection_source'] = json.loads(json.dumps(grid_connection, default=float))
            return refs
        finally:
            env.close()


def load_normalizer(path: Path) -> NormalizerSpec:
    return NormalizerSpec.from_dict(json.loads(Path(path).read_text(encoding='utf-8')))


def smoke_splits(campaign_root: Path, steps: int = 24) -> Dict[str, Mapping[str, object]]:
    """Reset and step each frozen split with a do-nothing action; not training."""
    root = Path(campaign_root)
    spec = load_normalizer(root/'normalizer.json')
    report = {}
    for split_id, _, _, _ in SPLITS:
        schema = root/'splits'/split_id/'schema.json'
        with frozen_observation_limits(spec):
            env = v3_env(schema)
            observations = env.reset()
            observations = observations[0] if isinstance(observations, tuple) else observations
            names = [n for agent in env.observation_names for n in agent]
            finite = all(math.isfinite(float(v)) for agent in observations for v in agent)
            done, taken = False, 0
            while not done and taken < steps:
                zero = [[0.0]*space.shape[0] for space in env.action_space]
                result = env.step(zero)
                observations = result[0]
                done = bool(result[2]) if len(result) < 5 else bool(result[2] or result[3])
                finite = finite and all(math.isfinite(float(v)) for agent in observations for v in agent)
                taken += 1
            report[split_id] = {'reset_ok': True, 'steps': taken, 'finite': finite,
                                'predicted_fields_observed': sorted({n for n in names if FUTURE_MARKER in n}),
                                'time_steps': env.time_steps}
    return report
