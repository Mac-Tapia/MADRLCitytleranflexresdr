# Decisions implemented here (governance/decision_traceability.yaml):
#   D-M3-21: an attempt killed from outside is an interruption, never a result
"""The interruption of an attempt killed from outside (SPEC-015 D-M3-21).

The launcher (the CLI composition root) raises ChildKilled when the attempt's process ended by SIGKILL or the
kernel log reports an OOM kill of a process of its tree; run_stage then writes no completion.json for that end
and continues the attempt from its last episode checkpoint (D-M3-14).
"""
from __future__ import annotations

from typing import Sequence


class ChildKilled(RuntimeError):
    """The attempt's child (or a process of its tree) was killed from outside, e.g. by the OOM killer."""

    def __init__(self, code: int, evidence: Sequence[str] = ()):
        self.code = int(code)
        self.evidence = list(evidence)
        super().__init__(f'training child killed from outside (exit code {code}): {self.evidence[:3]}')
