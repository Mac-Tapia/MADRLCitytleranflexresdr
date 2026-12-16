# Decisions implemented here (governance/decision_traceability.yaml):
#   D-M3-26: the thesis compares exactly three MADRL (HAPPO, MATD3, MAAC); the retired algorithm appears nowhere active
"""SPEC-015 D-M3-26 (owner, 2026-12-03 and 2026-12-15): the retired MADRL is named nowhere active.

The owner asked that no file, test or check carry the retired algorithm's name. The checks that keep it out compare
the SHA-256 of every word with the digest below, so the name itself is written in no active file. Words are runs of
letters, so an identifier such as ``two_phase_<name>`` or a path ``train_citylearn_v3_<name>.py`` is caught too.
"""
from __future__ import annotations

import hashlib
import re
from typing import Iterable, List

THESIS_ALGORITHMS = ('HAPPO', 'MATD3', 'MAAC')
# SHA-256 of the lower-case name of the algorithm retired by SPEC-015 D-M3-26.
RETIRED_ALGORITHM_SHA256 = frozenset({'01e45a42702a91dac2c731933abdc41c2b8e6d4a6b2c23286d92fd5373fc8c42'})
_WORD = re.compile(r'[A-Za-z]+')


def is_retired_algorithm(word: str) -> bool:
    return hashlib.sha256(word.lower().encode('utf-8')).hexdigest() in RETIRED_ALGORITHM_SHA256


def retired_algorithm_mentions(text: str) -> List[str]:
    """Every word of ``text`` that names the retired algorithm (empty when it is absent)."""
    return [word for word in _WORD.findall(text or '') if is_retired_algorithm(word)]


def names_retired_algorithm(values: Iterable[str]) -> bool:
    return any(retired_algorithm_mentions(str(value)) for value in values)
