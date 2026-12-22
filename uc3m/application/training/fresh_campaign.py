"""The fresh campaign: strict configuration, treatment DAG and completion rules.

One use case for every stage (pilot, hpo, confirm, sensitivity). Weights come
from the single scenario catalog; sensitivity extremes are derived from it by
the design rule, never typed as a second table, and reach the reward through a
generated, hashed catalog. Hyperparameters map only to flags the native
launcher parses; native clamps are applied here so the effective value is the
one passed and recorded. Confirm and sensitivity run the configuration frozen
on validation (configuration_freezes.json), never native defaults. A treatment
is complete only from attempt evidence: a salvaged, interrupted or shortened
trajectory, runtime weights different from the treatment, or constraint terms
dominating the weighted axes never promote. Preparing the DAG neither trains
nor probes a GPU.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import yaml

from uc3m.application.configuration import load_scenario_catalog
from uc3m.application.training.integrity import campaign_inputs, verify_campaign_inputs
from uc3m.application.training.preflight import source_snapshot
from uc3m.domain.campaigns import ALGORITHMS, SCENARIOS, STAGES, ConfigurationFreeze, canonical_hash
from uc3m.domain.objectives import CANONICAL_AXES

CAMPAIGN_KEYS = {'schema_version', 'campaign_id', 'storage_alias', 'dataset_root', 'scenario_catalog', 'training_phases',
                 'algorithm_config', 'kpi_catalog', 'algorithms', 'scenarios', 'seeds', 'splits', 'stages',
                 'supervision', 'resource_authorization', 'bill_tariffs',
                 # SPEC-018 D-18.6: evaluation.step_trace_stages, the stages that keep the per-step evaluation trace
                 'evaluation'}
EVALUATION_KEYS = {'step_trace_stages'}
# retain_final_checkpoint (SPEC-015 D-M3-19, factura_v18): a verified attempt of the stage keeps its last episode
# checkpoint under <artifacts>/retained/ so a later R can continue it instead of training it again.
# episodes_by_algorithm (SPEC-015 D-M3-56, owner 2026-12-08, pilot only): episodes of the named algorithms instead of
# the stage's; the factura_v26 pilot left HAPPO undecided after 3 episodes while MAAC and MATD3 learned.
STAGE_KEYS = {'episodes', 'episode_time_steps', 'seeds', 'scenarios', 'grid', 'dominance', 'secondary_to_residual',
              'promotion', 'retain_final_checkpoint', 'episodes_by_algorithm'}
PROMOTION_KEYS = {'from', 'eta'}
SUPERVISION_KEYS = {'max_constraint_dominance_ratio'}
ALGORITHM_KEYS = {'mapping', 'fixed_flags', 'fixed', 'native_clamps', 'declared_limitations', 'optimizer_owners',
                  # measured_peaks: the factura_v17 measurements each reservation is bound to (SPEC-015 D-M3-16)
                  'hyperparameter_grid_override', 'uncounted_warmup_episodes', 'measured_peaks',
                  'runtime_requirements', 'phase_buffer',
                  # SPEC-015 D-M3-21: RAM a replay adds per episode, to grow the pilot's measured peak
                  'ram_growth_gib_per_episode'}
OWNER_KEYS = {'per_agent', 'shared'}
CLAMP_KEYS = {'max', 'when_episode_time_steps_at_least'}
HYPERPARAMETERS = ('learning_rate', 'hidden_dimension', 'gamma')
PROTECTED_FLAGS = {'--schema-path', '--scenario', '--seed', '--episodes', '--episode-time-steps',
                   '--num-env-steps', '--output-dir', '--no-resume', '--resume'}
NUM_ENV_STEPS_BACKENDS = {'HAPPO', 'MATD3'}
# Reward axis keys of CityLearnV3MADRLRewardFunction, in canonical axis order.
REWARD_AXIS_KEYS = ('flex', 'carbon', 'cost')
FREEZES_FILE = 'configuration_freezes.json'
WEIGHT_TOLERANCE = 1e-9


def _strict(mapping, allowed, where):
    unknown = set(mapping) - set(allowed)
    if unknown:
        raise ValueError(f'{where}: unknown keys {sorted(unknown)}')


def load_algorithm_config(path: Path) -> Mapping[str, object]:
    payload = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    _strict(payload, {'schema_version', 'runtime_flags', 'hyperparameter_grid', 'algorithms'}, str(path))
    if set(payload.get('runtime_flags') or []) - {'--cuda'}:
        raise ValueError('runtime_flags admits only --cuda')
    _strict(payload['hyperparameter_grid'], HYPERPARAMETERS, 'hyperparameter_grid')
    if set(payload['algorithms']) != set(ALGORITHMS):
        raise ValueError(f'algorithm config must cover exactly {", ".join(ALGORITHMS)}')
    for name, row in payload['algorithms'].items():
        _strict(row, ALGORITHM_KEYS, name)
        if set(row['mapping']) != set(HYPERPARAMETERS):
            raise ValueError(f'{name}: every hyperparameter needs a native flag mapping')
        _strict(row.get('fixed') or {}, row.get('fixed_flags') or {}, f'{name}.fixed')
        if set(row.get('fixed_flags') or {}) - set(row.get('fixed') or {}):
            raise ValueError(f'{name}: a declared fixed flag has no value')
        override = row.get('hyperparameter_grid_override') or {}
        _strict(override, HYPERPARAMETERS, f'{name}.hyperparameter_grid_override')
        for hyper, values in override.items():
            if not values or set(values) - set(payload['hyperparameter_grid'][hyper]):
                raise ValueError(f'{name}.hyperparameter_grid_override.{hyper} must be a non-empty subset of the grid')
        warmup = row.get('uncounted_warmup_episodes', 0)
        if type(warmup) is not int or warmup < 0:
            raise ValueError(f'{name}.uncounted_warmup_episodes must be a non-negative integer')
        clamps = row.get('native_clamps') or {}
        _strict(clamps, HYPERPARAMETERS, f'{name}.native_clamps')
        for hyper, clamp in clamps.items():
            _strict(clamp, CLAMP_KEYS, f'{name}.native_clamps.{hyper}')
            if set(clamp) != CLAMP_KEYS:
                raise ValueError(f'{name}.native_clamps.{hyper} needs {sorted(CLAMP_KEYS)}')
    return payload


def _check_promotion(stages: Mapping[str, Mapping[str, object]], seeds: Mapping[str, Sequence[int]] = None,
                     scenarios: Sequence[str] = None) -> None:
    """SPEC-015 D-M3-12 (factura_v16): a grid stage may train only the candidates an earlier, shorter grid stage promotes.

    Successive halving (Jamieson and Talwalkar 2016; Li et al. 2018, Hyperband; Li et al. 2020, ASHA) with
    one rung: ``from`` names the screening stage (fewer episodes, same horizon) and ``eta`` the reduction
    factor; the best ceil(n/eta) candidates of each algorithm go on. SPEC-015 D-M3-24 (factura_v21, owner
    2026-12-03): the screen may train a subset of the seeds and scenarios of the promoted stage (low-fidelity
    screening, Li et al. 2018); the promoted stage keeps every seed and scenario.
    """
    def resolved(stage, key):
        value = stage.get(key)
        if key == 'seeds' and isinstance(value, str):
            return set((seeds or {}).get(value) or [value])
        return set(value if value is not None else (scenarios or []) if key == 'scenarios' else [])
    for name, stage in stages.items():
        promotion = stage.get('promotion')
        if promotion is None:
            continue
        _strict(promotion, PROMOTION_KEYS, f'stages.{name}.promotion')
        source = promotion['from']
        if not stage.get('grid') or source not in stages or not stages[source].get('grid'):
            raise ValueError(f'stages.{name}.promotion: both {name} and {source} must be grid stages')
        if STAGES.index(source) >= STAGES.index(name):   # the domain order of the stages, not the YAML order
            raise ValueError(f'stages.{name}.promotion: {source} must come before {name}')
        eta = promotion['eta']
        if isinstance(eta, bool) or not isinstance(eta, int) or eta < 2:
            raise ValueError(f'stages.{name}.promotion.eta must be an integer >= 2')
        first, second = stages[source], stage
        if (not resolved(first, 'seeds') or not resolved(first, 'seeds') <= resolved(second, 'seeds')
                or not resolved(first, 'scenarios') <= resolved(second, 'scenarios')
                or int(first['episode_time_steps']) != int(second['episode_time_steps'])
                or int(first['episodes']) >= int(second['episodes'])):
            raise ValueError(f'stages.{name}.promotion: {source} needs a subset of the seeds and scenarios, the '
                             f'same horizon and fewer episodes')
    if sum(1 for stage in stages.values() if stage.get('promotion')) > 1:
        raise ValueError('one promotion per campaign')


# SPEC-015 D-M3-56: per-algorithm pilot episodes, declared and checked when the campaign is read.
def _check_episodes_by_algorithm(name, stage, algorithms) -> None:
    episodes = stage.get('episodes_by_algorithm')
    if episodes is None:
        return
    if name != 'pilot':
        raise ValueError(f'stages.{name}.episodes_by_algorithm: only the pilot may train algorithms for different '
                         f'episodes (the tuning and confirmatory stages compare them at the same R)')
    if not isinstance(episodes, Mapping) or not episodes:
        raise ValueError(f'stages.{name}.episodes_by_algorithm must map algorithms to episodes')
    for algorithm, value in episodes.items():
        if algorithm not in algorithms:
            raise ValueError(f'stages.{name}.episodes_by_algorithm: {algorithm} is not an algorithm of the campaign')
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f'stages.{name}.episodes_by_algorithm.{algorithm} must be a positive integer')


def stage_episodes(stage: Mapping[str, object], algorithm: str) -> int:
    """Episodes ``algorithm`` trains in ``stage`` (SPEC-015 D-M3-56: ``episodes_by_algorithm`` overrides)."""
    return int((stage.get('episodes_by_algorithm') or {}).get(algorithm, stage['episodes']))


def load_campaign_config(path: Path, project_root: Path) -> Mapping[str, object]:
    payload = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    _strict(payload, CAMPAIGN_KEYS, str(path))
    if payload['schema_version'] != 1:
        raise ValueError('unsupported campaign schema_version')
    if set(payload['stages']) - set(STAGES):
        raise ValueError(f'stages must be members of {STAGES}')
    for name, stage in payload['stages'].items():
        _strict(stage, STAGE_KEYS, f'stages.{name}')
        if not isinstance(stage.get('retain_final_checkpoint', False), bool):
            raise ValueError(f'stages.{name}.retain_final_checkpoint must be true or false')
        _check_episodes_by_algorithm(name, stage, payload.get('algorithms') or [])
    if 'evaluation' in payload:
        _strict(payload['evaluation'] or {}, EVALUATION_KEYS, 'evaluation')
        # SPEC-018 D-18.6, second audit L-1: one rule for every reader (an empty section is the default) and the
        # listed stages must be stages of this campaign, so a trace stage the campaign never runs is an error.
        from uc3m.application.evaluation.step_trace import resolve_trace_stages
        resolve_trace_stages(payload['evaluation'], f'{path}: evaluation.step_trace_stages',
                             campaign_stages=list(payload['stages']))
    _check_promotion(payload['stages'], payload.get('seeds') or {}, payload.get('scenarios') or [])
    if set(payload['algorithms']) - set(ALGORITHMS) or set(payload['scenarios']) - set(SCENARIOS):
        raise ValueError('unknown algorithm or scenario')
    supervision = payload.get('supervision')
    if not isinstance(supervision, Mapping) or set(supervision) != SUPERVISION_KEYS:
        raise ValueError(f'supervision must declare exactly {sorted(SUPERVISION_KEYS)}')
    ratio = float(supervision['max_constraint_dominance_ratio'])
    if not (math.isfinite(ratio) and ratio > 0):
        raise ValueError('max_constraint_dominance_ratio must be a positive finite number')
    from uc3m.application.training.phases import validate_phases
    payload['training_phases'] = validate_phases(payload.get('training_phases'), payload['algorithms'])
    root = Path(project_root)
    payload = dict(payload, _path=str(Path(path).resolve()), _root=str(root.resolve()))
    payload['_algorithm_config'] = load_algorithm_config(root/payload['algorithm_config'])
    return payload


def effective_hyperparameters(algorithm: str, hyperparameters: Optional[Mapping[str, float]],
                              algorithm_config: Mapping[str, object], episode_time_steps: int):
    """Apply the native launcher clamps; returns (effective values, applied clamps)."""
    if hyperparameters is None:
        return None, {}
    _strict(hyperparameters, HYPERPARAMETERS, f'{algorithm} hyperparameters')
    clamps = algorithm_config['algorithms'][algorithm].get('native_clamps') or {}
    effective, applied = dict(hyperparameters), {}
    for name, clamp in clamps.items():
        if int(episode_time_steps) >= int(clamp['when_episode_time_steps_at_least']) \
                and effective[name] > clamp['max']:
            applied[name] = {'requested': effective[name], 'effective': clamp['max']}
            effective[name] = clamp['max']
    return effective, applied


def resolve_native_arguments(algorithm: str, hyperparameters: Optional[Mapping[str, float]],
                             algorithm_config: Mapping[str, object], extra: Sequence[str] = ()) -> List[str]:
    protected = [a for a in extra if a.split('=', 1)[0] in PROTECTED_FLAGS]
    if protected:
        raise ValueError(f'treatment identity flags cannot be overridden: {protected}')
    row = algorithm_config['algorithms'][algorithm]
    arguments: List[str] = []
    if hyperparameters is not None:
        _strict(hyperparameters, HYPERPARAMETERS, f'{algorithm} hyperparameters')
        for name in HYPERPARAMETERS:
            for flag in row['mapping'][name]:
                arguments += [flag, str(hyperparameters[name])]
    for name, value in (row.get('fixed') or {}).items():
        arguments += [row['fixed_flags'][name], str(value)]
    return arguments + list(algorithm_config.get('runtime_flags') or []) + list(extra)


def sensitivity_weights(base: Tuple[float, float, float], dominance: float, ratio: Sequence[int]):
    """Dominant axis gets p; the rest keeps the base secondary:residual order, split 5:3."""
    order = sorted(range(3), key=lambda i: -base[i])
    secondary, residual = ratio
    rest = 1.0 - dominance
    weights = [0.0, 0.0, 0.0]
    weights[order[0]] = dominance
    weights[order[1]] = rest*secondary/(secondary + residual)
    weights[order[2]] = rest*residual/(secondary + residual)
    return tuple(weights)


@dataclass(frozen=True)
class Treatment:
    stage: str
    algorithm: str
    scenario: str
    seed: int
    candidate: Optional[str]
    weights: Tuple[float, float, float]
    episodes: int
    episode_time_steps: int
    hyperparameters: Optional[Mapping[str, float]]
    native_arguments: Tuple[str, ...]
    schema_path: str
    tariff_policy: str
    constraint_policy: str
    dataset_hash: str
    requires: Tuple[str, ...] = ()
    identity_arguments: Tuple[str, ...] = ()
    effective_hyperparameters: Optional[Mapping[str, float]] = None
    native_clamps: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    hyperparameter_source: str = 'native_default'

    @property
    def treatment_id(self) -> str:
        parts = [self.stage, self.algorithm.lower(), self.scenario.lower()]
        if self.candidate:
            parts.append(self.candidate)
        return '/'.join(parts + [f'seed_{self.seed}'])

    @property
    def env_steps(self) -> int:
        return self.episodes*self.episode_time_steps

    def as_dict(self):
        return {'treatment_id': self.treatment_id, 'stage': self.stage, 'algorithm': self.algorithm,
                'scenario': self.scenario, 'seed': self.seed, 'candidate': self.candidate,
                'weights': list(self.weights), 'episodes': self.episodes,
                'episode_time_steps': self.episode_time_steps,
                'hyperparameters': dict(self.hyperparameters) if self.hyperparameters else None,
                'effective_hyperparameters': (dict(self.effective_hyperparameters)
                                              if self.effective_hyperparameters else None),
                'native_clamps': {k: dict(v) for k, v in self.native_clamps.items()},
                'hyperparameter_source': self.hyperparameter_source,
                'identity_arguments': list(self.identity_arguments),
                'native_arguments': list(self.native_arguments), 'schema_path': self.schema_path,
                'tariff_policy': self.tariff_policy, 'constraint_policy': self.constraint_policy,
                'dataset_hash': self.dataset_hash, 'requires': list(self.requires)}


@dataclass
class CampaignDag:
    config: Mapping[str, object]
    treatments: List[Treatment] = field(default_factory=list)
    candidates: Mapping[str, Mapping[str, float]] = field(default_factory=dict)
    # stage -> algorithm -> kept candidate -> grid candidates it stands for.
    collapsed_candidates: Dict[str, Dict[str, Dict[str, List[str]]]] = field(default_factory=dict)
    # algorithm -> kept candidate -> effective hyperparameters (HPO stage).
    candidates_by_algorithm: Dict[str, Dict[str, Mapping[str, float]]] = field(default_factory=dict)

    def budget(self) -> Dict[str, Dict[str, int]]:
        """Treatments, training episodes and steps per stage, plus the uncounted warm-up episodes.

        ``episodes`` and ``env_steps`` are the training budget every backend is held to. A backend whose
        author runner fills its replay with random-action episodes before training (MATD3,
        ``uncounted_warmup_episodes`` of native.yaml) simulates them on top; ``simulated_env_steps`` is the
        whole simulation the stage costs (owner 2026-11-29: keep the author's 5, declare it and count it).
        """
        algorithms = self.config['_algorithm_config']['algorithms'] if '_algorithm_config' in self.config else {}
        stages = self.config.get('stages') or {}
        out: Dict[str, Dict[str, int]] = {}
        for t in self.treatments:
            row = out.setdefault(t.stage, {'treatments': 0, 'episodes': 0, 'env_steps': 0,
                                           'warmup_episodes': 0, 'simulated_env_steps': 0})
            promotion = (stages.get(t.stage) or {}).get('promotion')
            if promotion is not None:
                # factura_v16: only the promoted candidates train (ceil(n/eta) of n per algorithm).
                row.setdefault('grid_treatments', 0)
                row['grid_treatments'] += 1
                row['promotion'] = {'from': promotion['from'], 'eta': int(promotion['eta'])}
                if t.candidate not in self.promoted_budget_candidates(t.stage, t.algorithm, int(promotion['eta'])):
                    continue
            warmup = int((algorithms.get(t.algorithm) or {}).get('uncounted_warmup_episodes', 0))
            row['treatments'] += 1
            row['episodes'] += t.episodes
            row['env_steps'] += t.env_steps
            row['warmup_episodes'] += warmup
            row['simulated_env_steps'] += t.env_steps + warmup*t.episode_time_steps
        return out

    def promoted_budget_candidates(self, stage: str, algorithm: str, eta: int) -> List[str]:
        """The first ceil(n/eta) candidate labels: stands in for the promoted ones, which equal them in number."""
        labels = sorted((self.collapsed_candidates.get(stage) or {}).get(algorithm) or {},
                        key=lambda label: int(label[1:]) if label[1:].isdigit() else label)
        return labels[:promoted_count(len(labels), eta)]


def promoted_count(candidates: int, eta: int) -> int:
    """Successive halving keeps ceil(n/eta) of n candidates, never fewer than one."""
    return max(1, math.ceil(int(candidates)/int(eta))) if candidates else 0


def algorithm_candidates(algorithm, candidates, algorithm_config):
    """SPEC-015 D-M3-8: the grid candidates an algorithm searches (its override narrows the shared grid)."""
    override = algorithm_config['algorithms'][algorithm].get('hyperparameter_grid_override') or {}
    return {label: hyper for label, hyper in candidates.items()
            if all(hyper[name] in values for name, values in override.items())}


def single_candidate_arguments(algorithm, algorithm_config) -> List[str]:
    """The network width of a pilot attempt of an algorithm that searches a single width (SPEC-015 D-M3-8).

    The pilot has no grid values; an algorithm whose override narrows hidden_dimension to one value runs
    with it, every other one runs with its native default (no current backend narrows it).
    """
    row = algorithm_config['algorithms'][algorithm]
    values = (row.get('hyperparameter_grid_override') or {}).get('hidden_dimension') or ()
    if len(values) != 1:
        return []
    return [token for flag in row['mapping']['hidden_dimension'] for token in (flag, str(values[0]))]


def _distinct_candidates(algorithm, candidates, algorithm_config, episode_time_steps):
    """Merge grid candidates whose effective native configuration is identical."""
    kept: Dict[str, Tuple[Mapping[str, float], Mapping[str, float], dict]] = {}
    members: Dict[str, List[str]] = {}
    by_effective: Dict[Tuple, str] = {}
    for label, hyper in candidates.items():
        effective, clamps = effective_hyperparameters(algorithm, hyper, algorithm_config, episode_time_steps)
        key = tuple(sorted(effective.items()))
        if key in by_effective:
            members[by_effective[key]].append(label)
            continue
        by_effective[key] = label
        kept[label] = (hyper, effective, clamps)
        members[label] = [label]
    return kept, members


def build_dag(config: Mapping[str, object], project_root: Path) -> CampaignDag:
    root = Path(project_root)
    catalog = load_scenario_catalog(root/config['scenario_catalog'])
    acceptance = json.loads((root/config['dataset_root']/'dataset_acceptance.json').read_text(encoding='utf-8'))
    if not acceptance.get('dataset_verified'):
        raise ValueError('the campaign dataset is not verified')
    schema = f"{config['dataset_root']}/splits/train_2023/schema.json"
    algorithm_config = config['_algorithm_config']
    grid = algorithm_config['hyperparameter_grid']
    candidates = {f'c{i}': dict(zip(HYPERPARAMETERS, values)) for i, values in enumerate(
        itertools.product(*(grid[name] for name in HYPERPARAMETERS)), 1)}
    dag = CampaignDag(config, candidates=candidates)
    seeds = config['seeds']
    for stage_name, stage in config['stages'].items():
        stage_seeds = seeds[stage['seeds']] if isinstance(stage['seeds'], str) else stage['seeds']
        scenarios = stage.get('scenarios') or config['scenarios']
        steps = int(stage['episode_time_steps'])
        for algorithm in config['algorithms']:
            episodes = stage_episodes(stage, algorithm)
            if stage.get('grid'):
                kept, members = _distinct_candidates(algorithm, algorithm_candidates(algorithm, candidates,
                                                                                    algorithm_config),
                                                     algorithm_config, steps)
                dag.collapsed_candidates.setdefault(stage_name, {})[algorithm] = members
                dag.candidates_by_algorithm[algorithm] = {label: dict(v[1]) for label, v in kept.items()}
                variants = [(label, hyper, None) for label, (hyper, _, _) in kept.items()]
            elif stage_name == 'sensitivity':
                variants = [(f'p{int(round(p*100)):03d}', None, p) for p in stage['dominance']]
            else:
                variants = [(None, None, None)]
            for scenario in scenarios:
                definition = catalog[scenario]
                base = tuple(float(definition.objective_policy.weights[axis]) for axis in CANONICAL_AXES)
                for label, hyper, dominance in variants:
                    weights = base if dominance is None else sensitivity_weights(
                        base, dominance, stage['secondary_to_residual'])
                    effective, clamps = effective_hyperparameters(algorithm, hyper, algorithm_config, steps)
                    for seed in stage_seeds:
                        if stage.get('grid'):
                            requires = ('hpo_promotion',) if stage.get('promotion') else ()
                        else:
                            requires = () if stage_name == 'pilot' else ('configuration_freeze',)
                        if stage_name == 'sensitivity':
                            requires += ('derived_scenario_catalog',)
                        identity = ['--schema-path', schema, '--scenario', scenario, '--seed', str(seed),
                                    '--episodes', str(episodes),
                                    '--episode-time-steps', str(steps),
                                    '--artifact-profile', 'efficient']
                        if algorithm in NUM_ENV_STEPS_BACKENDS:
                            identity += ['--num-env-steps', str(episodes*steps)]
                        native = identity + resolve_native_arguments(algorithm, effective, algorithm_config)
                        single = single_candidate_arguments(algorithm, algorithm_config) if stage_name == 'pilot' else []
                        native += single
                        source = ('grid' if hyper is not None else
                                  'configuration_freeze' if 'configuration_freeze' in requires else
                                  'pilot_declared_candidate' if single else 'native_default')
                        dag.treatments.append(Treatment(
                            stage_name, algorithm, scenario, int(seed), label, weights, episodes,
                            steps, hyper, tuple(native), schema,
                            definition.tariff_policy.policy_id, definition.constraint_policy.policy_id,
                            acceptance['dataset_hash'], requires, tuple(identity), effective, clamps, source))
    return dag


def expected_optimizer_owners(algorithm: str, algorithm_config: Mapping[str, object], *,
                              n_agents: int) -> Tuple[str, ...]:
    """Optimizers an accepted attempt of ``algorithm`` must show updating (native.yaml)."""
    row = algorithm_config['algorithms'][algorithm]
    owners = row.get('optimizer_owners')
    if not isinstance(owners, Mapping) or set(owners) != OWNER_KEYS:
        raise ValueError(f'{algorithm}: optimizer_owners must declare exactly {sorted(OWNER_KEYS)}')
    if isinstance(n_agents, bool) or not isinstance(n_agents, int) or n_agents <= 0:
        raise ValueError('n_agents must be a positive integer')
    expanded = tuple(name.format(i=i) for i in range(n_agents) for name in owners['per_agent'])
    result = expanded + tuple(str(name) for name in owners['shared'])
    if not result or len(set(result)) != len(result):
        raise ValueError(f'{algorithm}: optimizer_owners expand to an empty or repeated set')
    return result


def schema_agent_count(project_root: Path, manifest: Mapping[str, object]) -> int:
    """Buildings included in the training split schema: one agent per building."""
    inputs = manifest['inputs']
    record = inputs.get('split:train_2023') or next(
        value for name, value in sorted(inputs.items()) if name.startswith('split:'))
    schema = json.loads((Path(project_root)/record['path']/'schema.json').read_text(encoding='utf-8'))
    return sum(1 for building in schema['buildings'].values() if building.get('include', True))


def attempt_completion(evidence: Optional[Mapping[str, object]], *, target_episodes: int,
                       episode_time_steps: int, expected_weights: Optional[Sequence[float]] = None,
                       max_constraint_dominance_ratio: Optional[float] = None,
                       attempt_root: Optional[Path] = None, campaign_id: Optional[str] = None,
                       attempt_id: Optional[str] = None, treatment_id: Optional[str] = None,
                       seed: Optional[int] = None, expected_owners: Optional[Sequence[str]] = None
                       ) -> Dict[str, object]:
    """training_complete only for a verified, unsalvaged attempt that walked the whole target.

    With ``expected_weights`` the axis weights the reward read at runtime must equal
    the treatment weights; with ``max_constraint_dominance_ratio`` the supervision
    summary must show the EV/BESS terms do not dominate the weighted axes. With the
    attempt binding (root, campaign, attempt, treatment, seed and the declared
    optimizer owners) the single evidence rule
    ``fresh_acceptance.attempt_evidence_reasons`` decides identity, real updates,
    changed parameters and the checkpoint bundle; run_stage always passes it.
    Without it only the metadata checks below run (never used to promote).
    """
    if not evidence:
        return {'training_complete': False, 'reasons': ['no_evidence']}
    reasons = []
    if evidence.get('salvage'):
        reasons.append('completed_with_salvage')
    if evidence.get('exit_code') != 0 or not evidence.get('verified'):
        reasons.append('interrupted_or_failed')
    if int(evidence.get('env_steps') or 0) < target_episodes*episode_time_steps:
        reasons.append('trajectory_shorter_than_target')
    completed = evidence.get('completed_episodes')
    if type(completed) is not int or completed < target_episodes:
        reasons.append('completed_episodes_shorter_than_target')
    if expected_owners is not None:
        from uc3m.application.training.fresh_acceptance import attempt_evidence_reasons
        reasons.extend(attempt_evidence_reasons(
            evidence, Path(attempt_root), campaign_id=campaign_id, attempt_id=attempt_id,
            treatment_id=treatment_id, seed=seed, expected_owners=expected_owners))
    else:
        if not evidence.get('successful_optimizer_updates_by_owner'):
            reasons.append('no_observed_updates')
        if not evidence.get('checkpoint_files'):
            reasons.append('no_checkpoint')
    if expected_weights is not None:
        runtime = evidence.get('effective_axis_weights')
        if not isinstance(runtime, Mapping) or set(runtime) != set(REWARD_AXIS_KEYS):
            reasons.append('effective_weights_unrecorded')
        elif any(abs(float(runtime[key]) - float(value)) > WEIGHT_TOLERANCE
                 for key, value in zip(REWARD_AXIS_KEYS, expected_weights)):
            reasons.append('effective_weights_mismatch')
    if max_constraint_dominance_ratio is not None:
        supervision = evidence.get('supervision')
        ratio = supervision.get('constraint_dominance_ratio') if isinstance(supervision, Mapping) else None
        if ratio is None or not math.isfinite(float(ratio)) or float(ratio) < 0:
            reasons.append('supervision_unrecorded')
        elif float(ratio) > float(max_constraint_dominance_ratio):
            reasons.append('constraint_terms_dominate_weighted_axes')
    return {'training_complete': not reasons, 'reasons': reasons}


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def catalog_sha256(catalog_path: Path) -> str:
    """Hash of a scenario catalog together with the objective policies file it references."""
    catalog_path = Path(catalog_path)
    payload = yaml.safe_load(catalog_path.read_text(encoding='utf-8'))
    policies = catalog_path.parent/payload['objective_policies_file']
    digest = hashlib.sha256()
    for path in (catalog_path, policies):
        digest.update(path.name.encode('utf-8') + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def require_frozen_dataset(dataset_root: Path) -> None:
    """SPEC-016 D-V6-120: a campaign is prepared only on a verified dataset whose splits, train-only normalizer and v3
    device check were written by the project (the builder runs split_campaign.py itself). Checked before anything is
    written, so a refused prepare leaves no partial campaign behind."""
    dataset_root = Path(dataset_root)
    acceptance = dataset_root/'dataset_acceptance.json'
    if not acceptance.is_file() or not json.loads(acceptance.read_text(encoding='utf-8')).get('dataset_verified'):
        raise ValueError(f'{dataset_root}: the dataset is not verified (dataset_acceptance.json)')
    missing = [name for name in ('split_manifest.json', 'normalizer.json', 'split_smoke.json', 'v3_device_check.json')
               if not (dataset_root/name).is_file()]
    if missing:
        raise ValueError(f'{dataset_root}: splits not frozen by the project, missing {missing} '
                         '(tools/dataset/split_campaign.py, run by the builder)')
    check = json.loads((dataset_root/'v3_device_check.json').read_text(encoding='utf-8'))
    if not check.get('ok'):
        raise ValueError(f'{dataset_root}: v3 device check failed: {check.get("problems")}')


def prepare_campaign(config_path: Path, project_root: Path, *, artifact_root: Optional[Path] = None):
    """Write the campaign and stage manifests; nothing is trained and no GPU is probed."""
    root = Path(project_root)
    config = load_campaign_config(config_path, root)
    dag = build_dag(config, root)
    if 'pilot' in config['stages']:
        # Audit A1/M1 (2026-12-04): a pilot whose shape cannot estimate the episode noise (fewer than 2 seeds per
        # algorithm, or fewer than 2 training episodes) could never pass its learning gate; refused before training.
        # SPEC-015 D-M3-36 (a): refuse a pilot that cannot decide its gate.
        from uc3m.application.training.pilot_gate import pilot_shape_reasons
        shape = pilot_shape_reasons([t.as_dict() for t in dag.treatments if t.stage == 'pilot'])
        if shape:
            raise ValueError('the pilot cannot decide its learning gate (SPEC-015 D-M3-24(6)): ' + ', '.join(shape))
    require_frozen_dataset(root/config['dataset_root'])
    artifact_root = Path(artifact_root or root/'outputs/campaigns'/config['storage_alias'])
    # Restoring from an empty Drive folder leaves an empty root: nothing was prepared there yet.
    if artifact_root.exists() and any(artifact_root.iterdir()):
        raise FileExistsError(f'{artifact_root} already exists; a prepared campaign is never overwritten')
    (artifact_root/'stages').mkdir(parents=True)
    stages = {}
    for stage in config['stages']:
        rows = [t.as_dict() for t in dag.treatments if t.stage == stage]
        path = artifact_root/'stages'/f'{stage}.json'
        path.write_bytes((json.dumps({'stage': stage, 'treatments': rows}, indent=2)).encode('utf-8'))
        stages[stage] = {'path': f'stages/{stage}.json', 'sha256': _sha256(path), 'treatments': len(rows)}
    normalizer = root/config['dataset_root']/'normalizer.json'
    from uc3m.application.evaluation.endpoint_applicability import classify_endpoint_applicability
    applicability = classify_endpoint_applicability(root/config['dataset_root'], root,
        tariff_policy=load_scenario_catalog(root/config['scenario_catalog'])['E3'].tariff_policy)
    identity = {'config_sha256': _sha256(config['_path']),
                'algorithm_config_sha256': _sha256(root/config['algorithm_config']),
                'scenario_catalog_sha256': _sha256(root/config['scenario_catalog']),
                'dataset_hash': dag.treatments[0].dataset_hash,
                'normalizer_sha256': _sha256(normalizer) if normalizer.is_file() else None,
                'source_sha256': source_snapshot(root, scope='fresh')}
    inputs = campaign_inputs(config, root)
    from uc3m.application.training.integrity import _file_sha256
    for index, price in enumerate(applicability['price_files']):
        path = root/price['path']
        if _file_sha256(path) != price['sha256']:
            raise ValueError('price changed while applicability was being frozen')
        inputs[f'endpoint_price:{index}'] = {'kind': 'file', 'path': price['path'], 'sha256': price['sha256']}
    identity['input_manifest_sha256'] = canonical_hash(inputs)
    if inputs['dataset']['sha256'] != identity['dataset_hash']:
        raise ValueError('the dataset tree does not match the hash its acceptance recorded')
    algorithms = config['_algorithm_config']['algorithms']
    identity['algorithm_contract_sha256'] = canonical_hash(config['_algorithm_config'])
    identity['endpoint_applicability_sha256'] = canonical_hash(applicability)
    identity['supervision_sha256'] = canonical_hash(config['supervision'])
    from uc3m.application.training.gate_report import git_head, test_source_digest
    n_agents = schema_agent_count(root, {'inputs': inputs})
    owners = {name: list(expected_optimizer_owners(name, config['_algorithm_config'], n_agents=n_agents))
              for name in config['algorithms']}
    layout = yaml.safe_load((root/'governance/repository_layout.yaml').read_text(encoding='utf-8'))
    input_policy = {'retired_roots': list((layout.get('retired_historical_roots') or {}).values())
                    + list(layout.get('forbidden_input_roots') or [])}
    identity.update(optimizer_owners_sha256=canonical_hash(owners), source_git_head=git_head(root),
                    test_source_sha256=test_source_digest(root), stage_plan_sha256=canonical_hash(stages),
                    input_policy_sha256=canonical_hash(input_policy))
    manifest = {'schema_version': 1, 'campaign_id': config['campaign_id'], 'storage_alias': config['storage_alias'],
                'status': 'planned', 'spec_hash': canonical_hash(identity), 'identity': identity,
                'inputs': inputs, 'optimizer_owners': owners, 'input_policy': input_policy,
                'algorithm_contract': config['_algorithm_config'],
                'endpoint_applicability': applicability,
                'scenario_catalog': config['scenario_catalog'], 'algorithm_config': config['algorithm_config'],
                'supervision': dict(config['supervision']),
                'training_phases': [list(phase) for phase in config['training_phases']],
                'budget': dag.budget(), 'hpo_candidates': dag.candidates,
                'hpo_candidates_by_algorithm': dag.candidates_by_algorithm,
                'collapsed_candidates': dag.collapsed_candidates,
                'promotion': next(({'stage': name, 'from': stage['promotion']['from'],
                                    'eta': int(stage['promotion']['eta'])}
                                   for name, stage in config['stages'].items() if stage.get('promotion')), None),
                'declared_limitations': {name: list(row.get('declared_limitations') or [])
                                         for name, row in algorithms.items()},
                'stages': stages,
                'launch_authorized': {s: True for s in config['resource_authorization'].get('authorized_stages', [])},
                'resume': 'exact at episode boundaries (SPEC-015 D-M3-14): an attempt cut before its completion '
                          'continues from its last verified episode checkpoint; a finished attempt never resumes',
                'prepared_at': datetime.now(timezone.utc).isoformat()}
    (artifact_root/'campaign_manifest.json').write_bytes((json.dumps(manifest, indent=2)).encode('utf-8'))
    # Ownership claim checked by fresh_policy before any attempt directory is created.
    (artifact_root/'campaign.json').write_bytes((json.dumps({
        'schema_version': 1, 'campaign_id': config['campaign_id'], 'storage_alias': config['storage_alias'],
        'spec_hash': manifest['spec_hash'], 'status': 'planned', 'scientific_acceptance': False}, indent=2)).encode('utf-8'))
    return manifest


# --- Configuration freeze ---------------------------------------------------------------------------

def freeze_configuration(campaign_id: str, algorithm: str, hyperparameters: Mapping[str, float],
                         validation_manifest_hashes: Sequence[str], *, selection_rule: str,
                         candidates: Sequence[str] = (), reason: str = '') -> ConfigurationFreeze:
    hyper = dict(hyperparameters)
    _strict(hyper, HYPERPARAMETERS, f'{algorithm} frozen hyperparameters')
    if set(hyper) != set(HYPERPARAMETERS):
        raise ValueError(f'{algorithm}: a freeze must set {HYPERPARAMETERS}')
    return ConfigurationFreeze(campaign_id, algorithm, ConfigurationFreeze.config_hash_for(algorithm, hyper),
                               tuple(validation_manifest_hashes), selection_rule,
                               datetime.now(timezone.utc).isoformat(), tuple(candidates), reason, hyper)


def _is_candidate(manifest, freeze: ConfigurationFreeze) -> bool:
    candidates = (manifest.get('hpo_candidates_by_algorithm') or {}).get(freeze.algorithm) or {}
    return dict(freeze.hyperparameters) in [dict(v) for v in candidates.values()]


def _freeze_publication_rows(manifest, freezes: Sequence[ConfigurationFreeze]) -> Dict[str, dict]:
    """Validate selection inputs before publishing either member of the pair."""
    by_algorithm = {}
    for freeze in freezes:
        # Recheck the domain contract rather than trusting an arbitrary row-like object.
        freeze = ConfigurationFreeze.from_dict(freeze.as_dict())
        if freeze.campaign_id != manifest['campaign_id']:
            raise ValueError(f'{freeze.algorithm}: freeze belongs to another campaign')
        if freeze.algorithm in by_algorithm:
            raise ValueError(f'{freeze.algorithm}: one freeze per algorithm')
        if set(freeze.hyperparameters) != set(HYPERPARAMETERS):
            raise ValueError(f'{freeze.algorithm}: frozen hyperparameters must set {HYPERPARAMETERS}')
        if not _is_candidate(manifest, freeze):
            raise ValueError(f'{freeze.algorithm}: frozen hyperparameters are not an HPO candidate of this campaign')
        labels = (manifest.get('hpo_candidates_by_algorithm') or {}).get(freeze.algorithm) or {}
        if len(set(freeze.candidates)) != len(freeze.candidates) or set(freeze.candidates) - set(labels):
            raise ValueError(f'{freeze.algorithm}: invalid HPO candidate labels')
        if not isinstance(freeze.selection_rule, str) or not freeze.selection_rule.strip():
            raise ValueError(f'{freeze.algorithm}: a freeze needs a nonempty selection rule')
        if not isinstance(freeze.frozen_at, str) or not freeze.frozen_at.strip():
            raise ValueError(f'{freeze.algorithm}: a freeze needs its original frozen_at')
        by_algorithm[freeze.algorithm] = {**freeze.as_dict(), 'freeze_hash': freeze.freeze_hash()}
    if not by_algorithm:
        raise ValueError('configuration freeze publication requires a nonempty selection')
    return by_algorithm


def _freeze_selection(rows):
    # frozen_at contributes to freeze_hash. A retry may have a fresh timestamp,
    # but it cannot change any selection/evidence or replace the original bytes.
    return {algorithm: {key: value for key, value in row.items()
                        if key not in ('frozen_at', 'freeze_hash')}
            for algorithm, row in rows.items()}


def write_configuration_freezes(manifest_path: Path, freezes: Sequence[ConfigurationFreeze]) -> Dict[str, object]:
    """Atomically publish an immutable freeze and recover its manifest link on retry.

    The pair is serialized by an OS-owned lock. A crash after freeze publication
    leaves a verified orphan; only the identical selection may bind that orphan.
    """
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.training.lock import run_lock
    from uc3m.application.training.persistence import write_json_atomic

    manifest_path = Path(manifest_path)
    manifest_path = contained_path(manifest_path.parent, manifest_path.name)
    target = contained_path(manifest_path.parent, FREEZES_FILE)
    lock_path = contained_path(manifest_path.parent, '.configuration_freezes.lock')
    with _PUBLICATION_LOCK, run_lock(lock_path):
        # Read after acquiring the lock so no stale manifest replaces a peer's update.
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        requested = _freeze_publication_rows(manifest, freezes)
        registered = 'configuration_freezes' in manifest
        if registered and not target.is_file():
            raise PermissionError('registered configuration freeze is missing; not recreated')
        if target.exists():
            try:
                payload = json.loads(target.read_text(encoding='utf-8'))
                if (set(payload) != {'schema_version', 'campaign_id', 'freezes'}
                        or payload['schema_version'] != 1 or payload['campaign_id'] != manifest['campaign_id']
                        or not isinstance(payload['freezes'], dict)):
                    raise ValueError('invalid freeze publication identity')
                stored = _freeze_publication_rows(manifest, [ConfigurationFreeze.from_dict(row)
                                                            for row in payload['freezes'].values()])
                if stored != payload['freezes']:
                    raise ValueError('stored content or freeze_hash does not verify')
            except (OSError, KeyError, TypeError, ValueError, AttributeError) as exc:
                raise PermissionError(f'configuration freeze is invalid; preserved: {exc}') from exc
            if registered and manifest['configuration_freezes'] != {
                    'path': FREEZES_FILE, 'sha256': _sha256(target),
                    'freeze_hashes': {name: row['freeze_hash'] for name, row in stored.items()}}:
                raise PermissionError('registered configuration freeze content or digest changed; preserved')
            # SPEC-018 D-18.29: each algorithm is frozen when its own HPO ends; a frozen one is never rewritten.
            shared = set(stored) & set(requested)
            if _freeze_selection({n: stored[n] for n in shared}) != _freeze_selection({n: requested[n] for n in shared}):
                raise FileExistsError('configuration freeze already holds different selection or evidence')
            added = {name: row for name, row in requested.items() if name not in stored}
            if added:
                stored = dict(sorted({**stored, **added}.items()))
                write_json_atomic(target, {'schema_version': 1, 'campaign_id': manifest['campaign_id'],
                                           'freezes': stored})
        else:
            payload = {'schema_version': 1, 'campaign_id': manifest['campaign_id'], 'freezes': requested}
            write_json_atomic(target, payload)
            stored = requested
        record = {'path': FREEZES_FILE, 'sha256': _sha256(target),
                  'freeze_hashes': {name: row['freeze_hash'] for name, row in stored.items()}}
        if manifest.get('configuration_freezes') != record:
            manifest['configuration_freezes'] = record
            write_json_atomic(manifest_path, manifest)
        return record


def _current_manifest(artifacts: Path, manifest: Mapping[str, object], key: str) -> Mapping[str, object]:
    """``manifest``, or the one on disk when another chain registered a newer ``key`` since it was read.

    SPEC-018 D-18.29: the promotion and the freezes grow one algorithm at a time while other chains hold an older
    copy of the manifest; the file and its digest are still verified against the registered record, now the latest
    one of the same campaign (never a foreign or edited record: the campaign id must match).
    """
    record = manifest.get(key)
    try:
        path = Path(artifacts)/'campaign_manifest.json'
        current = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return manifest
    if current.get('campaign_id') != manifest.get('campaign_id') or current.get(key) == record:
        return manifest
    return {**dict(manifest), key: current.get(key)}


def load_configuration_freezes(artifacts: Path, manifest: Mapping[str, object]) -> Dict[str, ConfigurationFreeze]:
    """Verified freezes by algorithm; any missing, tampered or foreign freeze is refused."""
    from uc3m.application.dataset.provenance import contained_path
    with _PUBLICATION_LOCK:
        manifest = _current_manifest(artifacts, manifest, 'configuration_freezes')
        record = manifest.get('configuration_freezes')
        if not isinstance(record, Mapping) or not {'path', 'sha256', 'freeze_hashes'} <= set(record):
            raise PermissionError('no configuration freeze recorded in the campaign manifest')
        path = contained_path(Path(artifacts), record['path'])
        if not path.is_file() or _sha256(path) != record['sha256']:
            raise PermissionError('configuration freeze file missing or modified after it was recorded')
        payload = json.loads(path.read_text(encoding='utf-8'))
    out = {}
    for algorithm, row in (payload.get('freezes') or {}).items():
        try:
            freeze = ConfigurationFreeze.from_dict(row)
        except (KeyError, TypeError, ValueError) as invalid:
            raise PermissionError(f'{algorithm}: invalid configuration freeze ({invalid})') from invalid
        if (freeze.algorithm != algorithm or freeze.campaign_id != manifest['campaign_id']
                or freeze.freeze_hash() != row.get('freeze_hash')
                or record['freeze_hashes'].get(algorithm) != row.get('freeze_hash')
                or not _is_candidate(manifest, freeze)):
            raise PermissionError(f'{algorithm}: configuration freeze does not verify')
        out[algorithm] = freeze
    return out


# --- Successive-halving promotion (factura_v16) ---------------------------------------------------

PROMOTION_FILE = 'hpo_promotion.json'
PROMOTION_ENTRY_KEYS = {'algorithm', 'eta', 'planned_candidates', 'promoted', 'ranking', 'infeasible',
                        'evaluation_manifest_sha256'}


def promotion_stage(manifest: Mapping[str, object]):
    """(stage, source, eta) of the campaign's promotion, or None (from the hashed stage plan in the manifest)."""
    promotion = manifest.get('promotion')
    if not promotion:
        return None
    return promotion['stage'], promotion['from'], int(promotion['eta'])


_PUBLICATION_LOCK = threading.RLock()   # SPEC-018 D-18.29: the chains of one process publish in turn


def write_hpo_promotion(manifest_path: Path, entries: Sequence[Mapping[str, object]]) -> Dict[str, object]:
    """Publish the promoted candidates of the given algorithms; a published algorithm is never rewritten.

    SPEC-018 D-18.29: each algorithm is promoted when its own screening ends, so the file grows one algorithm at a
    time; an entry for an algorithm already published must be identical, and the manifest records the new digest
    only after it verified the previous one.
    """
    from uc3m.application.dataset.provenance import contained_path
    from uc3m.application.training.lock import run_lock
    from uc3m.application.training.persistence import write_json_atomic
    manifest_path = Path(manifest_path)
    target = contained_path(manifest_path.parent, PROMOTION_FILE)
    with _PUBLICATION_LOCK, run_lock(contained_path(manifest_path.parent, '.hpo_promotion.lock')):
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
        plan = promotion_stage(manifest)
        if plan is None:
            raise PermissionError('this campaign declares no promotion')
        stage, source, eta = plan
        by_algorithm = {}
        for entry in entries:
            entry = dict(entry)
            if set(entry) != PROMOTION_ENTRY_KEYS or entry['eta'] != eta or entry['algorithm'] in by_algorithm:
                raise ValueError(f"invalid promotion entry for {entry.get('algorithm')}")
            if not entry['promoted'] or set(entry['promoted']) - set(entry['planned_candidates']):
                raise ValueError(f"{entry['algorithm']}: promoted candidates must be planned and nonempty")
            by_algorithm[entry['algorithm']] = entry
        if not by_algorithm or set(by_algorithm) - set(manifest.get('optimizer_owners') or ()):
            raise ValueError('a promotion names algorithms of the campaign')
        registered = manifest.get('hpo_promotion')
        published = {}
        if target.exists():
            if registered is not None and registered != {'path': PROMOTION_FILE, 'sha256': _sha256(target)}:
                raise PermissionError('registered promotion content or digest changed; preserved')
            stored = json.loads(target.read_text(encoding='utf-8'))
            if ({k: v for k, v in stored.items() if k != 'promotions'}
                    != {'schema_version': 1, 'campaign_id': manifest['campaign_id'], 'stage': stage, 'from': source,
                        'eta': eta}):
                raise FileExistsError('the promotion is already published for another plan')
            published = dict(stored.get('promotions') or {})
        elif registered is not None:
            raise PermissionError('registered promotion is missing; not recreated')
        for name, entry in by_algorithm.items():
            if name in published and published[name] != entry:
                raise FileExistsError(f'the promotion of {name} is already published with a different content')
        merged = {**published, **by_algorithm}
        payload = {'schema_version': 1, 'campaign_id': manifest['campaign_id'], 'stage': stage, 'from': source,
                   'eta': eta, 'promotions': dict(sorted(merged.items()))}
        if merged != published or not target.exists():
            write_json_atomic(target, payload)
        record = {'path': PROMOTION_FILE, 'sha256': _sha256(target)}
        if registered != record:
            manifest['hpo_promotion'] = record
            write_json_atomic(manifest_path, manifest)
        return record


def load_hpo_promotion(artifacts: Path, manifest: Mapping[str, object]) -> Dict[str, List[str]]:
    """Promoted candidate labels by algorithm; a missing, modified or foreign promotion is refused."""
    from uc3m.application.dataset.provenance import contained_path
    with _PUBLICATION_LOCK:
        manifest = _current_manifest(artifacts, manifest, 'hpo_promotion')
        record = manifest.get('hpo_promotion')
        if not isinstance(record, Mapping) or set(record) != {'path', 'sha256'}:
            raise PermissionError('no promotion of the screening stage recorded in the campaign manifest')
        path = contained_path(Path(artifacts), record['path'])
        if not path.is_file() or _sha256(path) != record['sha256']:
            raise PermissionError('promotion file missing or modified after it was recorded')
        payload = json.loads(path.read_text(encoding='utf-8'))
    plan = promotion_stage(manifest)
    if (plan is None or payload.get('campaign_id') != manifest['campaign_id']
            or (payload.get('stage'), payload.get('from'), payload.get('eta')) != plan):
        raise PermissionError('promotion does not belong to this campaign plan')
    return {algorithm: list(entry['promoted']) for algorithm, entry in payload['promotions'].items()}


def promoted_rows(rows: Sequence[Mapping[str, object]], promotion: Mapping[str, Sequence[str]]) -> List[dict]:
    """The treatments of the promoted candidates only, in stage order."""
    return [dict(row) for row in rows if row['candidate'] in set(promotion.get(row['algorithm']) or ())]


# --- Derived scenario catalog (sensitivity) ---------------------------------------------------------

def write_derived_scenario_catalog(base_catalog: Path, scenario: str, weights: Sequence[float], label: str,
                                   out_dir: Path) -> Dict[str, object]:
    """Generate a one-scenario catalog with the derived weights; same tariff and constraints."""
    base_catalog = Path(base_catalog)
    base = yaml.safe_load(base_catalog.read_text(encoding='utf-8'))
    policy_id = f'{scenario}_{label}'
    policies = {'schema_version': 1, 'axis_order': [axis.value for axis in CANONICAL_AXES],
                'policies': {policy_id: {'method': 'compensatory_hierarchical_weighted_sum',
                                         'weights': {axis.value: float(w) for axis, w in zip(CANONICAL_AXES, weights)}}}}
    catalog = {'schema_version': 1, 'objective_policies_file': 'objective_policies.yaml',
               'tariff_policies': base['tariff_policies'], 'constraint_policies': base['constraint_policies'],
               'scenarios': {scenario: dict(base['scenarios'][scenario], objective_policy=policy_id,
                                            study_kind='weights_only')}}
    files = {'objective_policies.yaml': yaml.safe_dump(policies, sort_keys=False),
             'scenarios.yaml': yaml.safe_dump(catalog, sort_keys=False)}
    out_dir = Path(out_dir)
    if out_dir.exists():
        for name, text in files.items():
            if not (out_dir/name).is_file() or (out_dir/name).read_text(encoding='utf-8') != text:
                raise FileExistsError(f'{out_dir} holds a different derived catalog')
    else:
        out_dir.mkdir(parents=True)
        for name, text in files.items():
            (out_dir/name).write_bytes((text).encode('utf-8'))
    loaded = load_scenario_catalog(out_dir/'scenarios.yaml')[scenario].objective_policy
    if any(abs(loaded.weights[axis] - float(w)) > 1e-12 for axis, w in zip(CANONICAL_AXES, weights)):
        raise ValueError(f'derived catalog {out_dir} does not reproduce the treatment weights')
    digest = catalog_sha256(out_dir/'scenarios.yaml')
    (out_dir/'derivation.json').write_bytes((json.dumps({
        'scenario': scenario, 'label': label, 'objective_policy_id': policy_id, 'weights': list(weights),
        'axis_order': [axis.value for axis in CANONICAL_AXES], 'base_catalog_sha256': catalog_sha256(base_catalog),
        'catalog_sha256': digest, 'rule': 'dominance p, rest split secondary:residual 5:3'}, indent=2)).encode('utf-8'))
    return {'path': out_dir/'scenarios.yaml', 'sha256': digest}


# --- Stage execution -------------------------------------------------------------------------------

def _treatment_key(treatment: Mapping[str, object], manifest: Mapping[str, object]):
    from uc3m.domain.campaigns import treatment_key_from_resolved
    return treatment_key_from_resolved(treatment, manifest)


def _materialize(row, manifest, artifacts: Path, root: Path, algorithm_config, freezes, stage, initial=None):
    """Resolve what an attempt really runs: frozen hyperparameters, initial weights and the reward's catalog."""
    row = dict(row)
    if 'configuration_freeze' in row['requires']:
        freeze = freezes.get(row['algorithm'])
        if freeze is None:
            raise PermissionError(f"{row['treatment_id']}: no configuration freeze for {row['algorithm']}")
        hyper = dict(freeze.hyperparameters)
        effective, clamps = effective_hyperparameters(row['algorithm'], hyper, algorithm_config,
                                                      row['episode_time_steps'])
        row.update(hyperparameters=hyper, effective_hyperparameters=effective, native_clamps=clamps,
                   hyperparameter_source='configuration_freeze', configuration_freeze_hash=freeze.freeze_hash(),
                   native_arguments=list(row['identity_arguments']) + resolve_native_arguments(
                       row['algorithm'], effective, algorithm_config))
        # SPEC-015 D-M3-69: the attempt starts from the retained weights of the frozen HPO configuration
        record = (initial or {}).get(row['treatment_id'])
        if record is not None:
            from uc3m.application.training.initial_weights import INIT_FLAG
            row.update(initial_weights=dict(record),
                       native_arguments=list(row['native_arguments']) + [INIT_FLAG, str(record['argument'])])
    if 'derived_scenario_catalog' in row['requires']:
        out_dir = artifacts/'stages'/f'{stage}_catalogs'/f"{row['scenario']}_{row['candidate']}"
        try:
            derived = write_derived_scenario_catalog(root/manifest['scenario_catalog'], row['scenario'],
                                                     row['weights'], row['candidate'], out_dir)
        except (ValueError, FileExistsError) as invalid:
            raise PermissionError(f"{row['treatment_id']}: derived scenario catalog refused ({invalid})") from invalid
        row.update(scenario_catalog=Path(derived['path']).relative_to(artifacts).as_posix(),
                   scenario_catalog_path=str(derived['path']), scenario_catalog_sha256=derived['sha256'])
    else:
        base = root/manifest['scenario_catalog']
        row.update(scenario_catalog=manifest['scenario_catalog'], scenario_catalog_path=str(base),
                   scenario_catalog_sha256=catalog_sha256(base))
    return row


# SPEC-015 D-M3-69 (owner 2026-12-08, «continuar los pesos») let confirm and sensitivity continue the HPO weights.
# SPEC-015 D-M3-71 (owner 2026-12-15, campaign factura_v30) ends it: every confirm and sensitivity seed trains from
# scratch, so the 12 confirm seeds are independent replicas. The D-M3-69 path stays for an explicit owner choice.
CONTINUE_HPO_WEIGHTS = False


def _initial_weights(manifest_path: Path, rows, freezes) -> Dict[str, Dict[str, object]]:
    """treatment_id -> initial weights record of every frozen-configuration row (D-M3-69); refuses a missing one."""
    if not CONTINUE_HPO_WEIGHTS:
        return {}
    from uc3m.application.training import initial_weights as iw
    # The frozen candidate is the manifest candidate with the frozen hyperparameters (the same rule as
    # _is_candidate); the free-text reason of a freeze is never parsed for it.
    manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    chosen = {}
    for algorithm, freeze in freezes.items():
        candidates = (manifest.get('hpo_candidates_by_algorithm') or {}).get(algorithm) or {}
        labels = sorted(label for label, hyper in candidates.items()
                        if dict(hyper) == dict(freeze.hyperparameters))
        chosen[algorithm] = labels[0] if labels else None
    sources = iw.hpo_sources(manifest_path, chosen)
    frozen = [row for row in rows if 'configuration_freeze' in row['requires']]
    seeds: Dict[tuple, list] = {}
    for row in frozen:
        seeds.setdefault((row['algorithm'], row['scenario']), []).append(int(row['seed']))
    out = {}
    for row in frozen:
        available = sources.get((row['algorithm'], row['scenario'])) or {}
        if not available:
            raise PermissionError(f"{row['treatment_id']}: no retained HPO weights of the frozen candidate "
                                  f"{chosen.get(row['algorithm'])} in {row['scenario']} (SPEC-015 D-M3-69)")
        source_seed = iw.assign(seeds[(row['algorithm'], row['scenario'])], list(available), int(row['seed']))
        out[row['treatment_id']] = iw.initial_weights_record(Path(manifest_path).parent, available[source_seed],
                                                             source_seed)
    return out


def _persisted_evidence(attempt_root: Path, returned) -> Optional[Mapping[str, object]]:
    """learning_evidence.json written in the attempt, only if it equals what the learner returned."""
    path = Path(attempt_root)/'learning_evidence.json'
    if returned is None or not path.is_file() or path.is_symlink():
        return None
    try:
        persisted = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if persisted != json.loads(json.dumps(returned, default=str)):
        return None
    return persisted


def _prior_attempts(roots, key, artifacts: Path) -> List[Dict[str, object]]:
    """Earlier attempts of this exact treatment identity, as recorded in each attempt folder.

    An attempt without completion.json was interrupted; an attempt whose attempt.json names
    another treatment identity is never counted as complete.
    """
    from uc3m.application.training.fresh_policy import _existing_attempts, attempt_base
    base = attempt_base(roots, key)
    records = []
    for name in _existing_attempts(base):
        root = base/name
        try:
            record = json.loads((root/'attempt.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        completion_path = root/'completion.json'
        decision = (json.loads(completion_path.read_text(encoding='utf-8')) if completion_path.is_file()
                    else {'training_complete': False, 'reasons': ['interrupted_without_completion']})
        if record.get('treatment') != key.as_dict():
            decision = {'training_complete': False, 'reasons': ['attempt_of_another_identity']}
        elif (completion_path.is_file() and decision.get('training_complete') is not True
              and disk_full_end(root, decision) and has_verified_checkpoint(root)):
            # SPEC-018 D-18.35: a full disk is an interruption, not a result; it continues from its checkpoint.
            decision = {'training_complete': False, 'reasons': ['interrupted_without_completion']}
        records.append({'attempt_id': record.get('attempt_id', name), 'path': root.relative_to(artifacts).as_posix(),
                        'training_complete': decision.get('training_complete') is True,
                        'reasons': list(decision.get('reasons') or [])})
    return records


# SPEC-018 D-18.35 (factura_v31, 2026-12-18): the Colab disk filled and every running attempt ended with an error that
# says nothing about its training. Its failed decision would have made the relaunch start it from episode 0.
DISK_FULL_MARKS = ('No space left on device', '[Errno 28]', 'PytorchStreamWriter failed writing')
DISK_FULL_FREE_BYTES = 2**30
DISK_FULL_FOLDER = 'disk_full'     # where a reopened attempt keeps the files of that end (drive_sync.REOPENED)


class DiskFull(RuntimeError):
    """The attempt ended because the disk was full; it has no completion.json and a relaunch continues it."""


def disk_full_end(attempt_root: Path, decision: Optional[Mapping[str, object]] = None) -> bool:
    """Whether the attempt ended because the disk was full, by what its child recorded.

    The child's error or salvage reason names it, or the log does. A full disk may also refuse the evidence and the
    log: then there is no readable evidence, and either the recorded decision says so or the disk is full right now.
    """
    import shutil
    root = Path(attempt_root)
    try:
        evidence = json.loads((root/'learning_evidence.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        evidence = None
    if isinstance(evidence, dict):
        if evidence.get('verified') is True:
            return False
        text = f"{evidence.get('error') or ''}\n{evidence.get('salvage') or ''}"
        return any(mark in text for mark in DISK_FULL_MARKS)
    try:
        with open(root/'child.log', 'rb') as stream:
            stream.seek(max(0, (root/'child.log').stat().st_size - 65536))
            log = stream.read().decode('utf-8', 'replace')
    except OSError:
        log = ''
    if any(mark in log for mark in DISK_FULL_MARKS):
        return True
    if decision is not None:
        return list(decision.get('reasons') or []) == ['evidence_not_persisted']
    return shutil.disk_usage(root).free < DISK_FULL_FREE_BYTES


def has_verified_checkpoint(attempt_root: Path) -> bool:
    from uc3m.application.training.drive_sync import verified_checkpoint
    return verified_checkpoint(attempt_root)


def reopen_disk_full(attempt_root: Path) -> None:
    """Set the files of a disk-full end aside (kept as evidence) so the attempt is in progress again."""
    root = Path(attempt_root)
    names = [n for n in ('learning_evidence.json', 'exit_check.json', 'completion.json') if (root/n).is_file()]
    if 'completion.json' not in names:
        return
    number = 1
    while (root/DISK_FULL_FOLDER/f'{number:02d}').exists():
        number += 1
    folder = root/DISK_FULL_FOLDER/f'{number:02d}'
    folder.mkdir(parents=True)
    for name in names:     # completion.json last: until it moves, the attempt is still the one recorded
        os.replace(root/name, folder/name)


# SPEC-015 D-M3-23: in the tuning stages a candidate is expected to be infeasible. An attempt that ran its whole
# target and was refused only by a scientific criterion of the attempt (supervision dominance, no or too few
# successful updates, unchanged parameters) is a result, not a failure: the candidate is infeasible
# (fresh_tuning._feasible), the treatment is settled and never trained again, and the stage moves on. Any other
# reason (an interruption, a crash, a short trajectory, missing evidence) is a failure that a new attempt retries.
SETTLING_STAGES = ('hpo_screen', 'hpo')
SETTLING_REASONS = frozenset({'constraint_terms_dominate_weighted_axes'})
SETTLING_REASON_PREFIXES = ('no_successful_update:', 'low_success_ratio:', 'parameters_unchanged:')


def settled_by_criterion(decision: Mapping[str, object], stage: str) -> bool:
    """Whether an attempt decision settles its treatment as infeasible in ``stage`` (SPEC-015 D-M3-23)."""
    reasons = list(decision.get('reasons') or [])
    return (stage in SETTLING_STAGES and decision.get('training_complete') is not True and bool(reasons)
            and all(isinstance(r, str) and (r in SETTLING_REASONS or r.startswith(SETTLING_REASON_PREFIXES))
                    for r in reasons))


def verified_evidence(attempt_root: Path) -> bool:
    """The attempt's child wrote a verified learning_evidence.json (its training is over)."""
    from uc3m.application.training.checkpoint_release import verified_evidence as verified
    return verified(attempt_root)


def resumable_attempt(attempts: Sequence[Mapping[str, object]], artifacts: Path) -> Optional[Mapping[str, object]]:
    """The latest attempt cut before its completion that holds an episode checkpoint (SPEC-015 D-M3-14).

    Only an attempt without completion.json qualifies (a session that ended, an interrupt): an attempt that
    finished with a decision, even a failed one, is never continued. WP-BACK hallazgo 1: nor is one whose child
    already wrote verified evidence (a cut between the evidence and completion.json); run_stage completes it.
    """
    for attempt in reversed(list(attempts)):
        if attempt.get('training_complete') or attempt.get('reasons') != ['interrupted_without_completion']:
            continue
        root = Path(artifacts)/str(attempt['path'])
        if verified_evidence(root):
            return None
        if any((root/'native').glob('**/resume/manifest.json')):
            return attempt
        # Nothing to continue here: an earlier cut attempt may hold a checkpoint (SPEC-018 D-18.35: the retry of an
        # attempt that met the full disk ended before its first episode).
    return None


# SPEC-015 D-M3-43 (with WP-ALG D-M3-35): the run and code fingerprints of a checkpoint refuse an exact resume when
# the code, the environment or the dataset changed. The attempt is then not resumable: its completion.json records
# the cause, the treatment gets no other attempt in this launch (no retry loop) and a relaunch starts from episode 0.
NOT_RESUMABLE_REASONS = ('resume_refused', 'resume_checkpoint_unusable')


def attempt_resume_refusal(attempt_root: Path) -> Optional[Dict[str, object]]:
    """The recorded cause when the attempt's child refused or could not use its exact resume, else None."""
    path = Path(attempt_root)/'learning_evidence.json'
    try:
        evidence = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    except (OSError, ValueError):
        return None
    reasons = evidence.get('reasons') if isinstance(evidence, dict) else None
    found = [r for r in NOT_RESUMABLE_REASONS if isinstance(reasons, list) and r in reasons]
    if not found:
        return None
    detail = evidence.get('resume_refusal')
    if detail is None:
        detail = (str(evidence.get('error') or '').strip().splitlines() or ['unrecorded'])[-1]
    return {'reason': found[0], 'detail': str(detail)}


def verified_without_completion(attempts: Sequence[Mapping[str, object]],
                                artifacts: Path) -> Optional[Mapping[str, object]]:
    """The latest attempt cut after its verified evidence and before its completion.json (WP-BACK hallazgo 1)."""
    for attempt in reversed(list(attempts)):
        if attempt.get('training_complete') or attempt.get('reasons') != ['interrupted_without_completion']:
            continue
        return attempt if verified_evidence(Path(artifacts)/str(attempt['path'])) else None
    return None


def release_after_completion(learner, row, attempt_root: Path) -> None:
    """Free (or retain) the checkpoints of a verified attempt once its completion.json is written (hallazgo 1).

    ``learner.release(row, attempt_root)`` is the learner's release (the CLI's native learner); a learner without
    one keeps the checkpoints. A failed release is recorded beside the evidence and never fails the treatment.
    """
    release = getattr(learner, 'release', None)
    from uc3m.application.training import checkpoint_release as cr
    if release is None or not cr.pending_release(attempt_root):
        return
    try:
        release(row, attempt_root)
    except Exception as exc:  # noqa: BLE001 - recorded, the decision is already final
        cr.record_release_error(attempt_root, exc)


# SPEC-015 D-M3-21: an attempt killed from outside (the kernel's OOM killer, a kill -9) is an interruption,
# not a result. It continues from its last episode checkpoint in its own folder, after a pause, up to
# KILL_RESUMES times in one launch; it never receives a completion.json for that end, so the Drive sync
# keeps its checkpoint and a relaunch continues it again (D-M3-14).
KILL_RESUMES = 3
KILL_BACKOFF_SECONDS = 60.0
INTERRUPTIONS = 'interruptions.jsonl'


def learn_through_kills(learner, row, attempt_root: Path, *, resumes: int = None,
                        backoff_seconds: float = None, sleep=None):
    """Run ``learner`` on the attempt; continue it from its checkpoint when it is killed from outside."""
    import time
    from uc3m.application.training.interruption import ChildKilled
    resumes = KILL_RESUMES if resumes is None else int(resumes)
    backoff_seconds = KILL_BACKOFF_SECONDS if backoff_seconds is None else float(backoff_seconds)
    # WP-BACK hallazgo 8: the pause wakes as soon as the launches are cancelled (an interrupt during a 60 s sleep
    # used to wait it out and then relaunch). ``learner.wait_cancelled(seconds) -> bool`` is the CLI's wait.
    wait = getattr(learner, 'wait_cancelled', None)
    if sleep is not None:
        def wait(seconds, _sleep=sleep):
            _sleep(seconds)
            return False
    elif wait is None:
        def wait(seconds):
            time.sleep(seconds)
            return False
    kills = 0
    while True:
        try:
            return learner(row, attempt_root)
        except ChildKilled as killed:
            kills += 1
            checkpoint = any(Path(attempt_root).glob('native/**/resume/manifest.json'))
            entry = {'at': datetime.now(timezone.utc).isoformat(), 'exit_code': killed.code,
                     'evidence': killed.evidence, 'kill': kills, 'checkpoint': checkpoint,
                     'action': 'resume_from_checkpoint' if checkpoint and kills <= resumes else 'left_interrupted'}
            with (Path(attempt_root)/INTERRUPTIONS).open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(entry) + '\n')
            if entry['action'] != 'resume_from_checkpoint':
                raise
            if wait(backoff_seconds):
                with (Path(attempt_root)/INTERRUPTIONS).open('a', encoding='utf-8') as stream:
                    stream.write(json.dumps({'at': datetime.now(timezone.utc).isoformat(), 'kill': kills,
                                             'action': 'cancelled_during_backoff'}) + '\n')
                raise


# The registry (treatments.json) and attempt numbering are guarded by a non-blocking file
# lock meant for separate processes; threads of one stage serialize on this lock instead.
_ATTEMPT_LOCK = threading.Lock()


def _apply_frozen_buffer(row: Mapping[str, object], buffer: Mapping[str, object]) -> Dict[str, object]:
    """Replace the value of the buffer flag the native arguments already carry (never append it twice)."""
    row = dict(row)
    arguments = list(row['native_arguments'])
    flag = str(buffer['flag'])
    if arguments.count(flag) != 1:
        raise ValueError(f"{row['treatment_id']}: {flag} must appear exactly once to apply the phase buffer")
    arguments[arguments.index(flag) + 1] = str(int(buffer['effective']))
    row.update(native_arguments=arguments, phase_buffer=dict(buffer), phase_buffer_sha256=canonical_hash(buffer))
    return row


# SPEC-015 D-M3-36 (c): run_stage verifies the bound gate before hpo_screen and hpo.
def verify_pilot_gate(artifacts: Path, manifest: Mapping, algorithm: Optional[str] = None) -> Tuple[bool, Optional[str]]:
    """The campaign's pilot gate, or (SPEC-018 D-18.29) one algorithm's."""
    from uc3m.application.training.pilot_gate import verify_pilot_gate as verify
    return verify(artifacts, manifest) if algorithm is None else verify(artifacts, manifest, algorithm)


def run_stage(manifest_path: Path, stage: str, learner, project_root: Path, *, authorized: bool,
              max_attempts: int = 1, workers=1, execution: Optional[Mapping[str, Mapping]] = None,
              pool=None, algorithms: Optional[Sequence[str]] = None) -> Dict[str, object]:
    """Run every treatment of a stage through the injected learner (SPEC-015 D-M3-14).

    SPEC-018 D-18.29: with ``algorithms`` only their treatments run (one chain of the campaign); the stage result
    keeps the treatments of the other algorithms already recorded, and the promotion or freeze each needs is its own.

    A new attempt starts at episode 0; an attempt cut before its completion resumes from its last complete
    episode checkpoint; a failed attempt is repeated as a new attempt from episode 0.

    learner(treatment, attempt_root) -> evidence mapping (see attempt_completion).
    A failed attempt is kept as evidence; a retry is a new, empty attempt, at most ``max_attempts``
    in one launch. In a tuning stage an attempt refused only by a scientific criterion settles its
    treatment as infeasible (D-M3-23). Treatments run by the phases recorded in the manifest
    (phases.run_phases): in parallel inside a phase up to ``workers`` (one int, or one limit per
    phase from phases.worker_limit); without ``pool`` a phase starts only when the previous one is done.

    Buffers sized to the parallel share are frozen per stage in stages/<stage>_budget.json
    (written by the CLI on the first launch): they replace the native buffer value and are
    part of the treatment identity. ``execution`` (per algorithm: torch threads, CUDA memory
    fraction, worker RAM/VRAM share) is recorded with the attempt but is not identity, so a
    relaunch on other hardware still reuses the verified attempts. ``pool`` (each algorithm's
    reservation, the measured capacity and the stage concurrency, owner 2026-11-29) runs every phase in
    one pool: phase 1 enters first and, as attempts end, the freed reservation goes to a phase-1 attempt
    that fits or else to the lightest phase-2 one (phases.run_phases).
    """
    from uc3m.application.training.phases import group_by_phase, run_phases, validate_phases
    from uc3m.application.training import fresh_policy
    from uc3m.application.training.fresh_policy import CampaignRoots, create_attempt
    manifest_path = Path(manifest_path)
    root = Path(project_root)
    integrity = verify_campaign_inputs(manifest_path, root)
    if not integrity.accepted:
        raise PermissionError(f"campaign inputs refused: {', '.join(integrity.reasons)}")
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    artifacts = manifest_path.parent
    from uc3m.application.training.attempt_trust import load_trust_contract
    trust = load_trust_contract(artifacts, manifest['campaign_id'])
    if trust.reasons:
        raise PermissionError('campaign contract refused: ' + ', '.join(trust.reasons))
    stage_path = artifacts/manifest['stages'][stage]['path']
    if _sha256(stage_path) != manifest['stages'][stage]['sha256']:
        raise PermissionError(f'{stage} manifest was modified after preparation')
    rows = json.loads(stage_path.read_text(encoding='utf-8'))['treatments']
    plan_rows = list(rows)
    scope = None if algorithms is None else {str(a) for a in algorithms}
    if scope is not None:
        rows = [row for row in rows if row['algorithm'] in scope]
    if any('hpo_promotion' in row['requires'] for row in rows):
        # factura_v16: only the candidates the screening stage promoted train this stage.
        promotion = load_hpo_promotion(artifacts, manifest)
        missing = sorted({row['algorithm'] for row in rows} - set(promotion))
        if missing:
            raise PermissionError(f'{stage} needs the promotion of {missing} (SPEC-018 D-18.29: each algorithm '
                                  'is promoted when its own screening ends)')
        rows = promoted_rows(rows, promotion)
    freezes = {}
    if any('configuration_freeze' in row['requires'] for row in rows):
        try:
            freezes = load_configuration_freezes(artifacts, manifest)
        except PermissionError as refused:
            raise PermissionError(f'{stage} needs the configuration freeze selected on validation: {refused}')
        missing = sorted({row['algorithm'] for row in rows} - set(freezes))
        if missing:
            raise PermissionError(f'{stage} needs the configuration freeze of {missing} selected on validation')
    from uc3m.application.training.pilot_gate import GATED_STAGES
    if stage in GATED_STAGES:
        # Audit M3 (2026-12-04): no tuning stage trains without a passed pilot gate bound to this campaign and to
        # the sha256 of the pilot attempts it judged; the CLI checks it too, this is the guard for any other caller.
        # SPEC-018 D-18.29: a chain needs its own algorithm's gate (the combined gate is read when it has none).
        for name in (sorted(scope) if scope is not None else [None]):
            passed, reason = (verify_pilot_gate(artifacts, manifest) if name is None
                              else verify_pilot_gate(artifacts, manifest, name))
            if not passed:
                raise PermissionError(f'{stage} needs a finished pilot (a decided, bound learning gate; '
                                      f'SPEC-015 D-M3-67): {reason}')
    if not authorized:
        raise PermissionError(f'{stage} is not authorized for execution on the available resources')
    supervision = manifest.get('supervision')
    if not isinstance(supervision, Mapping) or 'max_constraint_dominance_ratio' not in supervision:
        raise PermissionError('campaign manifest declares no supervision criterion')
    algorithm_config_path = root/manifest['algorithm_config']
    if _sha256(algorithm_config_path) != manifest['identity']['algorithm_config_sha256']:
        raise PermissionError('algorithm config changed after the campaign was prepared')
    algorithm_config = load_algorithm_config(algorithm_config_path)
    initial = _initial_weights(manifest_path, rows, freezes) if freezes else {}
    rows = [_materialize(row, manifest, artifacts, root, algorithm_config, freezes, stage, initial) for row in rows]
    budget_path = artifacts/'stages'/f'{stage}_budget.json'
    budget_sha256 = None
    if budget_path.is_file():
        budget_sha256 = _sha256(budget_path)
        buffers = json.loads(budget_path.read_text(encoding='utf-8')).get('buffers') or {}
        rows = [_apply_frozen_buffer(row, buffers[row['algorithm']]) if row['algorithm'] in buffers else row
                for row in rows]
    if execution:
        rows = [dict(row, execution=dict(execution.get(row['algorithm']) or {})) for row in rows]
    n_agents = schema_agent_count(root, manifest)
    roots = CampaignRoots(manifest['campaign_id'], root/'data/campaigns'/manifest['storage_alias'],
                          artifacts, manifest['spec_hash'], manifest['storage_alias'])
    from uc3m.application.training.fresh_acceptance import treatment_trust_reasons
    declared = manifest.get('training_phases') or ()
    # The campaign phases cover all its algorithms; a stage (e.g. sensitivity) may hold only some.
    phases = validate_phases(declared, [a for phase in declared for a in phase])

    def run_treatment(row):
        key = _treatment_key(row, manifest)
        decision = {'training_complete': False, 'reasons': ['not_attempted']}
        # A relaunched stage (e.g. a new Colab session after a disconnect) keeps every earlier
        # attempt. A treatment whose complete attempt still passes the single trust rule is
        # reused as is; an attempt cut before its completion resumes from its last episode checkpoint
        # (D-M3-14), and any other treatment gets a new attempt from episode 0.
        with _ATTEMPT_LOCK:
            attempts = _prior_attempts(roots, key, artifacts)
        reused = (any(a['training_complete'] for a in attempts)
                  and not treatment_trust_reasons(artifacts, manifest['campaign_id'],
                                                  {'treatment_id': row['treatment_id'], 'attempts': attempts}))
        if reused:
            decision = {'training_complete': True, 'reasons': []}
        settled = not reused and any(settled_by_criterion(a, stage) for a in attempts)
        if settled:
            decision = next(a for a in reversed(attempts) if settled_by_criterion(a, stage))
        def complete(attempt_root, attempt_id, persisted, refused=None):
            if refused is not None:   # SPEC-015 D-M3-43: not resumable, with its recorded cause
                decision = {'training_complete': False, 'reasons': [refused['reason']], 'resume_refusal': refused}
            elif persisted is None:
                decision = {'training_complete': False, 'reasons': ['evidence_not_persisted']}
            else:
                decision = attempt_completion(
                    persisted, target_episodes=row['episodes'], episode_time_steps=row['episode_time_steps'],
                    expected_weights=row['weights'],
                    max_constraint_dominance_ratio=float(supervision['max_constraint_dominance_ratio']),
                    attempt_root=attempt_root, campaign_id=manifest['campaign_id'], attempt_id=attempt_id,
                    treatment_id=key.treatment_id, seed=key.seed,
                    expected_owners=expected_optimizer_owners(row['algorithm'], algorithm_config, n_agents=n_agents))
            (attempt_root/'resolved_treatment.json').write_bytes((json.dumps(row, indent=2)).encode('utf-8'))
            # completion.json is published last and atomically: its presence marks a finished
            # attempt for the Drive sync, which must never copy a half-written decision.
            fresh_policy.write_json_atomic(attempt_root/'completion.json', decision)
            # WP-BACK hallazgo 1: only now, with the decision on disk, the checkpoints of a verified attempt go.
            release_after_completion(learner, row, attempt_root)
            return decision

        if reused:
            # A cut between a completion.json and its release left the checkpoints of a verified attempt.
            for attempt in attempts:
                if attempt['training_complete']:
                    release_after_completion(learner, row, artifacts/attempt['path'])
        # WP-BACK hallazgo 1: an attempt cut after its child wrote verified evidence and before completion.json is
        # completed from that evidence (the decision is recomputed), never resumed nor replaced by a new attempt.
        finished = None if reused or settled else verified_without_completion(attempts, artifacts)
        if finished is not None:
            attempt_root = artifacts/finished['path']
            try:
                persisted = json.loads((attempt_root/'learning_evidence.json').read_text(encoding='utf-8'))
            except (OSError, ValueError):
                persisted = None
            decision = complete(attempt_root, finished['attempt_id'], persisted)
            attempts = [a for a in attempts if a['path'] != finished['path']] + [
                {'attempt_id': finished['attempt_id'], 'path': finished['path'], **decision}]
            settled = settled_by_criterion(decision, stage)
            reused = False
        done = reused or settled or (finished is not None and decision['training_complete'])
        # SPEC-015 D-M3-14: an attempt cut before its completion (a Colab session that ended) with an episode
        # checkpoint continues in its own folder, from its last completed episode; any other gets a new attempt.
        resumable = None if done or finished is not None else resumable_attempt(attempts, artifacts)
        check_cancelled = getattr(learner, 'check_cancelled', None)
        refused = None
        for index in range(0 if done else max_attempts):
            if index == 0 and resumable is not None:
                attempt_root, attempt_id = artifacts/resumable['path'], resumable['attempt_id']
                attempts = [a for a in attempts if a['path'] != resumable['path']]
                reopen_disk_full(attempt_root)
            else:
                # WP-BACK hallazgo 8: a cancelled launch creates no empty try_NN.
                if check_cancelled is not None:
                    check_cancelled()
                with _ATTEMPT_LOCK:
                    identity, attempt_root = create_attempt(roots, key)
                attempt_id = identity.attempt_id
                if row.get('phase_buffer') is not None:
                    from uc3m.application.training.budget_evidence import persist_buffer_proof
                    persist_buffer_proof(attempt_root, row, manifest, budget_path)
            returned = learn_through_kills(learner, row, attempt_root)
            # Only the evidence the child process persisted inside the attempt counts; a value
            # returned in memory proves nothing and is never written here.
            refused = attempt_resume_refusal(attempt_root)
            if refused is None and disk_full_end(attempt_root):
                # SPEC-018 D-18.35: no completion.json and no fresh retry on a full disk; a relaunch continues it.
                raise DiskFull(f"disk_full: {attempt_root.name} of {row['treatment_id']} keeps its last checkpoint")
            decision = complete(attempt_root, attempt_id, _persisted_evidence(attempt_root, returned), refused)
            attempts.append({'attempt_id': attempt_id, 'path': attempt_root.relative_to(artifacts).as_posix(),
                             **decision})
            # SPEC-015 D-M3-43: a refused resume ends the treatment in this launch; the owner sees its cause.
            if decision['training_complete'] or settled_by_criterion(decision, stage) or refused is not None:
                break
        return {'treatment_id': row['treatment_id'], 'attempts': attempts,
                'configuration_freeze_hash': row.get('configuration_freeze_hash'),
                'scenario_catalog_sha256': row['scenario_catalog_sha256'],
                'reused_verified_attempt': reused,
                'training_complete': decision['training_complete'],
                'settled_by_criterion': settled_by_criterion(decision, stage),
                **({'resume_refused': refused} if refused is not None else {})}

    groups = group_by_phase(rows, phases)
    limits = [int(workers)]*len(groups) if isinstance(workers, int) else [int(w) for w in workers]
    if len(limits) != len(groups):
        raise ValueError('one worker limit per training phase is required')
    # Phases without treatments in this stage are skipped, not run with a zero limit.
    kept = [(group, limit) for group, limit in zip(groups, limits) if group['treatments']]
    if pool is not None and pool.get('shared') is not None:
        # SPEC-018 D-18.29: an attempt cut by a disconnect resumes before a new attempt of its chain starts.
        priority = {}
        for row in rows:
            with _ATTEMPT_LOCK:
                prior = _prior_attempts(roots, _treatment_key(row, manifest), artifacts)
            priority[row['treatment_id']] = (not any(a['training_complete'] for a in prior)
                                             and resumable_attempt(prior, artifacts) is not None)
        # SPEC-018 D-18.39: the measured seconds per episode of this algorithm orders the chains by pending work.
        algorithms_here = {str(row['algorithm']) for row in rows}
        pace = (measured_episode_seconds(artifacts, next(iter(algorithms_here)))
                if len(algorithms_here) == 1 else None)
        pool = dict(pool, stage=stage, priority=priority, pace=pace,
                    disk_used=lambda row: _unfinished_bytes(artifacts, roots, _treatment_key(row, manifest)))
    report = run_phases([group for group, _ in kept], run_treatment, workers=[limit for _, limit in kept],
                        pool=pool)
    ran = {entry['treatment_id']: entry for phase in report['phases'] for entry in phase['results']}
    outcome = []
    for row in rows:  # stage order; treatments of phases that never started have no attempt
        entry = ran.get(row['treatment_id'])
        if entry is None or 'attempts' not in entry:
            with _ATTEMPT_LOCK:
                prior = _prior_attempts(roots, _treatment_key(row, manifest), artifacts)
            entry = {'treatment_id': row['treatment_id'], 'attempts': prior,
                     'configuration_freeze_hash': row.get('configuration_freeze_hash'),
                     'scenario_catalog_sha256': row['scenario_catalog_sha256'], 'reused_verified_attempt': False,
                     'training_complete': False, 'settled_by_criterion': False,
                     **({'error': ran[row['treatment_id']]['error']} if row['treatment_id'] in ran else {})}
        outcome.append(entry)
    completed = sum(1 for t in outcome if t['training_complete'])
    settled_count = sum(1 for t in outcome if t.get('settled_by_criterion'))
    failed = sum(1 for t in outcome for a in t['attempts'] if not a['training_complete'])
    # SPEC-015 D-M3-23: a tuning stage whose treatments are all complete or settled as infeasible is done.
    status = ('insufficient_resources' if report['status'] == 'insufficient_resources'
              else 'training_complete' if completed == len(rows)
              else 'training_settled' if completed + settled_count == len(rows) else 'incomplete')
    result = {'campaign_id': manifest['campaign_id'], 'stage': stage, 'planned_treatments': len(rows),
              'completed_treatments': completed, 'settled_treatments': settled_count,
              'failed_attempts': failed, 'treatments': outcome,
              'phases': [{'algorithms': phase['algorithms'], 'workers': phase['workers'], 'failed': phase['failed']}
                         for phase in report['phases']],
              'stopped_at_phase': report['stopped_at_phase'], 'status': status, 'budget_sha256': budget_sha256,
              'finished_at': datetime.now(timezone.utc).isoformat()}
    # Buffers are frozen per stage; parallelism and execution parameters are refit per runtime,
    # so every launch is kept in the result to show how they varied between sessions.
    result_path = artifacts/'stages'/f'{stage}_result.json'
    from uc3m.application.training.lock import run_lock
    with _RESULT_LOCK, run_lock(artifacts/'stages'/f'.{stage}_result.lock'):
        previous = json.loads(result_path.read_text(encoding='utf-8')) if result_path.is_file() else {}
        result['execution_may_vary_between_launches'] = True
        launch = {'finished_at': result['finished_at'], 'workers': [phase['workers'] for phase in result['phases']],
                  'execution': {name: dict(values) for name, values in (execution or {}).items()},
                  'budget_sha256': budget_sha256, 'status': status}
        if scope is not None:
            launch['algorithms'] = sorted(scope)
        result['launch_history'] = list(previous.get('launch_history') or []) + [launch]
        written = result if scope is None else merged_stage_result(previous, result, plan_rows, scope)
        fresh_policy.write_json_atomic(result_path, written)
    return result


_RESULT_LOCK = threading.Lock()


def measured_episode_seconds(artifacts: Path, algorithm: str) -> Optional[float]:
    """Wall seconds per training episode of ``algorithm``'s finished attempts in this campaign (SPEC-018 D-18.39).

    Read from what every finished attempt already records: ``segment_durations.jsonl`` (one wall clock per process
    run, resumed segments included) and the episodes of ``resolved_treatment.json``. Only the order of entry of the
    shared pool uses it; None when the campaign has no finished attempt of the algorithm yet.
    """
    seconds = episodes = 0.0
    for stage in STAGES:
        base = Path(artifacts)/stage/str(algorithm).lower()
        if not base.is_dir():
            continue
        # pilot/<alg>/<scenario>/<seed>/try_k and <stage>/<alg>/<scenario>/<candidate>/<seed>/try_k
        for completion in [*base.glob('*/*/try_*/completion.json'), *base.glob('*/*/*/try_*/completion.json')]:
            attempt = completion.parent
            try:
                if json.loads(completion.read_text(encoding='utf-8')).get('training_complete') is not True:
                    continue
                count = float(json.loads((attempt/'resolved_treatment.json').read_text(encoding='utf-8'))['episodes'])
                wall = sum(float(json.loads(line)['wall_clock_s'])
                           for line in (attempt/'segment_durations.jsonl').read_text(encoding='utf-8').splitlines()
                           if line.strip())
            except (OSError, ValueError, KeyError, TypeError):
                continue
            if count > 0 and wall > 0:
                seconds, episodes = seconds + wall, episodes + count
    return seconds/episodes if episodes else None


def _unfinished_bytes(artifacts: Path, roots, key) -> int:
    """Local bytes of the unfinished attempts of a treatment (what a running attempt already wrote; D-18.35)."""
    from uc3m.application.training.fresh_policy import attempt_base
    total = 0
    with _ATTEMPT_LOCK:
        base = attempt_base(roots, key)
    for attempt in base.glob('try_*'):
        if (attempt/'completion.json').is_file():
            continue
        for path in attempt.rglob('*'):
            try:
                total += path.stat().st_size if path.is_file() else 0
            except OSError:
                continue
    return total


def merged_stage_result(previous: Mapping[str, object], result: Mapping[str, object], plan_rows, scope) -> dict:
    """The stage result of every algorithm: ``result`` for the algorithms in ``scope``, the rest as recorded.

    SPEC-018 D-18.29: each chain records its own treatments; the status of the stage is complete only when every
    planned algorithm is (a promoted stage counts the recorded treatments of each algorithm).
    """
    ids = {t['treatment_id'] for t in result['treatments']}
    lowered = {str(name).lower() for name in scope}

    def algorithm_of(treatment) -> str:
        parts = str(treatment.get('treatment_id') or '').split('/')
        return parts[1] if len(parts) > 1 else ''

    kept = [t for t in (previous.get('treatments') or [])
            if t.get('treatment_id') not in ids and algorithm_of(t) not in lowered]
    treatments = kept + list(result['treatments'])
    by_algorithm = dict(previous.get('by_algorithm') or {})
    for name in scope:
        by_algorithm[name] = {key: result[key] for key in ('planned_treatments', 'completed_treatments',
                                                           'settled_treatments', 'failed_attempts', 'status',
                                                           'finished_at', 'budget_sha256')}
    planned = sorted({row['algorithm'] for row in plan_rows})
    statuses = [by_algorithm.get(name, {}).get('status') for name in planned]
    status = ('training_complete' if all(s == 'training_complete' for s in statuses)
              else 'training_settled' if all(s in ('training_complete', 'training_settled') for s in statuses)
              else 'incomplete')
    return {**dict(result), 'treatments': treatments, 'by_algorithm': by_algorithm, 'status': status,
            'planned_treatments': sum(int(by_algorithm.get(n, {}).get('planned_treatments') or 0) for n in planned),
            'completed_treatments': sum(1 for t in treatments if t.get('training_complete')),
            'settled_treatments': sum(1 for t in treatments if t.get('settled_by_criterion')),
            'failed_attempts': sum(1 for t in treatments for a in t.get('attempts') or []
                                   if not a.get('training_complete'))}
