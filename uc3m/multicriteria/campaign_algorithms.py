"""The algorithms of the configured campaign, read from ``configs/experiments/iquitos.yaml``.

SPEC-015 D-M3-26 fixes the thesis to the three MADRL listed there; D-M3-28 (m9) makes every
algorithm list of the multicriteria and evaluation tools read that list instead of typing it.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Tuple

import yaml

CAMPAIGN_CONFIG = Path(__file__).resolve().parents[2]/'configs/experiments/iquitos.yaml'


@lru_cache(maxsize=None)
def configured_algorithms(path: Path = CAMPAIGN_CONFIG) -> Tuple[str, ...]:
    """``algorithms`` of the campaign configuration, in its order; refused if missing or repeated."""
    payload = yaml.safe_load(Path(path).read_text(encoding='utf-8')) or {}
    algorithms = payload.get('algorithms')
    if (not isinstance(algorithms, list) or len(algorithms) < 2
            or not all(isinstance(a, str) and a for a in algorithms) or len(set(algorithms)) != len(algorithms)):
        raise ValueError(f'{path}: algorithms must list at least two distinct algorithm names')
    return tuple(algorithms)
