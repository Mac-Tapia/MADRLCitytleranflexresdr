"""Algorithm-specific checkpoint bundles and numeric KPI acceptance."""
import math
from collections.abc import Mapping

from uc3m.domain.evidence import finite_kpis  # noqa: F401  (re-exported for existing callers)


# Folders under a native output that never hold the trained model: the episode checkpoints of SPEC-015 D-M3-14
# (resume/state_ep_NNNNN.pt and its replay) and the per-attempt CSV cache. A MAAC bundle is any *.pt, so without
# this filter a newer resume state could be chosen as the model (audit 2026-12-04), and the bundle would change
# when the release removes it.
# SPEC-015 D-M3-38: the model bundle never picks resume/ or native_cache/ files.
NON_MODEL_DIRS = frozenset({'resume', 'native_cache'})


def _model_file(root, path) -> bool:
    return not (NON_MODEL_DIRS & set(path.relative_to(root).parts[:-1]))


def checkpoint_bundle(root, algorithm, agents):
    import torch
    candidates = []
    if algorithm == 'HAPPO':
        for first in (p for p in root.rglob('actor_agent0.pt') if _model_file(root, p)):
            parent = first.parent
            candidates.append([parent/f'actor_agent{i}.pt' for i in range(agents)]
                              + [parent/'critic_agent.pt', parent/'value_normalizer.pt'])
    elif algorithm == 'MATD3':
        for first in (p for p in root.rglob('policy_0/actor.pt') if _model_file(root, p)):
            parent = first.parent.parent
            candidates.append([parent/f'policy_{i}'/name for i in range(agents)
                               for name in ('actor.pt', 'critic.pt')])
    elif algorithm == 'MAAC':
        candidates = [[path] for path in root.rglob('*.pt') if _model_file(root, path)]

    def finite_tree(value):
        if torch.is_tensor(value):
            return bool(torch.isfinite(value).all())
        if isinstance(value, Mapping):
            return all(finite_tree(item) for item in value.values())
        if isinstance(value, (list, tuple)):
            return all(finite_tree(item) for item in value)
        if isinstance(value, float):
            return math.isfinite(value)
        return True

    for bundle in sorted(candidates, key=lambda items: max(
            (path.stat().st_mtime for path in items if path.is_file()), default=0), reverse=True):
        if not all(path.is_file() for path in bundle):
            continue
        try:
            payloads = [torch.load(path, map_location='cpu', weights_only=False) for path in bundle]
            if not all(isinstance(payload, Mapping) and payload and finite_tree(payload)
                       for payload in payloads):
                continue
            if algorithm == 'MAAC':
                saved = payloads[0]
                if (len(saved.get('agent_params', [])) != agents
                        or not {'init_dict', 'critic_params'} <= set(saved)):
                    continue
            return tuple(bundle)
        except (OSError, RuntimeError, ValueError, TypeError, EOFError, KeyError):
            continue
    return ()
