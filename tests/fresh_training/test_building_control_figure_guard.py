"""tools/figures/building_control.py is historical (N = 17, the earlier algorithm set, unified_comparable_v4): it must
not overwrite the current docs/architecture/control.svg (N = 14, MAAC; D-M3-26 and D-V6-62) unless the caller
names an explicit --output."""
import hashlib
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'tools'/'figures'))
import building_control as bc  # noqa: E402

CONTROL_SVG = ROOT/'docs'/'architecture'/'control.svg'


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None


def test_without_output_it_refuses_and_leaves_the_current_figure_untouched():
    before = _digest(CONTROL_SVG)
    with pytest.raises(SystemExit) as stop:
        bc.main([])
    assert stop.value.code == 2
    assert _digest(CONTROL_SVG) == before


def test_explicit_output_writes_the_historical_figure_elsewhere(tmp_path):
    before = _digest(CONTROL_SVG)
    out = tmp_path/'control_v4.svg'
    with pytest.raises(SystemExit) as stop:
        bc.main(['--output', str(out), '--no-png'])
    assert stop.value.code == 0
    assert 'N=17' in out.read_text(encoding='utf-8')
    assert _digest(CONTROL_SVG) == before
