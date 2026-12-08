"""Total audit 2026-12-08 (high): the CityLearn fork's tests run in the complete gate, and every one of them that
governance/decision_traceability.yaml cites as evidence exists in the tree."""
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]


def test_the_gate_runs_the_citylearn_tests():
    script = (REPO/'scripts/quality/run_fresh_training_gates.ps1').read_text(encoding='utf-8')
    assert "Join-Path $root 'CityLearn'" in script and '-m pytest tests' in script
    assert 'Gate rejected: CityLearn/tests' in script


def test_every_cited_citylearn_test_exists():
    trace = yaml.safe_load((REPO/'governance/decision_traceability.yaml').read_text(encoding='utf-8'))
    cited = {path for entry in (trace.get('decisions') or trace).values() if isinstance(entry, dict)
             for path in entry.get('evidence') or [] if str(path).startswith('CityLearn/tests/')}
    assert cited, 'no CityLearn test is cited'
    missing = sorted(p for p in cited if not (REPO/p).is_file())
    assert missing == [], missing
