"""Rewards of the pilot learning gate (SPEC-015 D-M3-24(6), owner decision 2026-12-04).

    python -m uc3m.adapters.citylearn.no_control_reward --policy no_control \
        --schema-path <dataset>/splits/train_2023/schema.json --scenario E1 --seed 901 --scenario-catalog <catalog> \
        [--steps 8760]
    python -m uc3m.adapters.citylearn.no_control_reward --policy final_checkpoint --algorithm MATD3 \
        --attempt-root <attempt> --schema-path ... --scenario E1 --seed 901 --scenario-catalog <catalog> [--steps N]

``no_control`` runs the ``no_storage_reference`` policy of the frozen evaluator (``NoStorageReferencePolicy``: EV
and machines as the CityLearn RBC, the battery never dispatched, cooling as billed; the no-control reference of
SPEC-015 D-M3-28 I5). ``final_checkpoint`` reloads the verified final checkpoint of a pilot attempt
(``load_native_policy``: no fallback policy) and acts deterministically. Both run ``run_frozen_episode`` on the split
of the schema with the same scenario, seed, horizon and frozen normalizer, and print one JSON line with the mean
reward per agent and step: the sum of the reconciled reward terms over steps and agents divided by ``steps x
agents``, the quantity ``reward_terms_mean.total`` of a training episode averages. The launcher runs this module
in a child process (``process_tree.run_child``) so CityLearn and torch stay out of the CLI.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Optional

POLICIES = ('no_control', 'final_checkpoint')


def reward_per_agent_step(frozen) -> Dict[str, Any]:
    terms = frozen.reward_terms
    agents = len(frozen.contract['agents'])
    taken = int(terms['steps'])
    if taken <= 0 or agents <= 0:
        raise ValueError('the frozen episode took no step')
    total = math.fsum(float(v) for v in terms['totals'].values())
    # SPEC-015 D-M3-58 (factura_v26 pilot, 2026-12-08): each term per agent and step, the quantity
    # reward_terms_mean of a training episode, so the gate explains a gap term by term.
    by_term = {str(k): float(v)/(taken*agents) for k, v in terms['totals'].items()}
    return {'reward_mean': total/(taken*agents), 'steps_taken': taken, 'agents': agents,
            'max_reconciliation_error': terms.get('max_reconciliation_error'), 'reward_terms_mean': by_term}


def run_kpis(frozen) -> Dict[str, float]:
    """SPEC-015 D-M3-58: the scalar KPIs of the evaluated episode (citylearn.v3.objectives all_values)."""
    values = ((getattr(frozen, 'citylearn_v3_report', None) or {}).get('all_values') or {})
    out = {}
    for name, value in values.items():
        try:
            number = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(number):
            out[str(name)] = number
    return out


def frozen_reward(schema_path: Path, *, policy: str, scenario: str, seed: int, scenario_catalog: Path,
                  steps: Optional[int] = None, algorithm: Optional[str] = None, attempt_root: Optional[Path] = None,
                  run=None, policy_factory=None) -> Dict[str, Any]:
    if policy not in POLICIES:
        raise ValueError(f'unknown policy {policy!r}; expected one of {POLICIES}')
    split_dir = Path(schema_path).parent
    campaign_root = split_dir.parent.parent          # <dataset>/splits/<split>/schema.json
    if run is None:
        from uc3m.adapters.citylearn.policy_inference import run_frozen_episode as run
    if policy_factory is None:
        if policy == 'no_control':
            from uc3m.adapters.citylearn.policy_inference import NoStorageReferencePolicy as policy_factory
        else:
            if not algorithm or attempt_root is None:
                raise ValueError('final_checkpoint needs --algorithm and --attempt-root')
            from uc3m.adapters.citylearn.policy_inference import load_native_policy

            def policy_factory():
                return load_native_policy(str(algorithm).upper(), Path(attempt_root))
    frozen = run(split_dir, policy_factory(), campaign_root, steps=steps, seed=seed, scenario=scenario,
                 scenario_catalog=Path(scenario_catalog), record_step_trace=False)
    if policy == 'final_checkpoint' and int(getattr(frozen, 'training_updates', 0) or 0) != 0:
        raise ValueError('the evaluated policy took an optimizer step')
    contract = getattr(frozen, 'contract', None) or {}
    return {**reward_per_agent_step(frozen), 'kpis': run_kpis(frozen),
            'normalizer_sha256': contract.get('normalizer_sha256'), 'split_sha256': contract.get('split_sha256'),
            'split': split_dir.name, 'policy': policy,
            'evaluated_policy': getattr(frozen, 'policy', None), 'scenario': scenario, 'seed': seed,
            'deterministic': True, **({'algorithm': algorithm} if algorithm else {})}


def no_control_reward(schema_path: Path, *, scenario: str, seed: int, scenario_catalog: Path,
                      steps: Optional[int] = None, run=None, policy_factory=None) -> Dict[str, Any]:
    return frozen_reward(schema_path, policy='no_control', scenario=scenario, seed=seed,
                         scenario_catalog=scenario_catalog, steps=steps, run=run, policy_factory=policy_factory)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or '').splitlines()[0])
    parser.add_argument('--policy', choices=POLICIES, default='no_control')
    parser.add_argument('--schema-path', type=Path, required=True)
    parser.add_argument('--scenario', required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--scenario-catalog', type=Path, required=True)
    parser.add_argument('--steps', type=int, default=None)
    parser.add_argument('--algorithm', default=None)
    parser.add_argument('--attempt-root', type=Path, default=None)
    args = parser.parse_args(argv)
    from uc3m.adapters.process_tree import exit_with_parent
    exit_with_parent()      # started by run_child: this tree ends if the launcher disappears
    value = frozen_reward(args.schema_path, policy=args.policy, scenario=args.scenario, seed=args.seed,
                          scenario_catalog=args.scenario_catalog, steps=args.steps, algorithm=args.algorithm,
                          attempt_root=args.attempt_root)
    print(json.dumps(value))
    return 0


if __name__ == '__main__':
    sys.exit(main())
