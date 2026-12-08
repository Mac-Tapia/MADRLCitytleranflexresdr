"""SPEC-016 D-V6-65 and D-V6-129 (total audit 2026-12-08, critical): a thermal bound declaration covers only its declared side.

thermal_bounds_gate checked the parameter name alone: Building_0 and Building_9 of iquitos_v6_trial27, calibrated at
the LOW envelope bound (1.0 W/m2K), passed with the owner's declaration of the HIGH bound (9.0 W/m2K).
"""
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'dataset'))

import build_fresh_campaign_dataset as builder  # noqa: E402


def test_a_high_declaration_does_not_cover_a_low_calibration():
    entry = {'parameters': ['envelope_w_m2k', 'solar_aperture_fraction'], 'value': 9.0, 'bound': 'high',
             'solar_aperture_fraction_record': {'bound': 'high'}}
    assert builder.declared_side_matches(entry, 'envelope_w_m2k', 'high') is True
    assert builder.declared_side_matches(entry, 'envelope_w_m2k', 'low') is False
    assert builder.declared_side_matches(entry, 'solar_aperture_fraction', 'high') is True
    assert builder.declared_side_matches(entry, 'solar_aperture_fraction', 'low') is False
    assert builder.declared_side_matches(entry, 'thermal_mass', 'high') is False
    assert builder.declared_side_matches(entry, 'envelope_w_m2k', None) is True


def test_the_gate_refuses_the_opposite_side(tmp_path):
    decisions = tmp_path/'decisions.yaml'
    decisions.write_text('buildings:\n  0: {parameters: [envelope_w_m2k], value: 9.0, bound: high, bound_value: 9.0}\n',
                         encoding='utf-8')
    low = {'0': {'statistics': {'at_bound_side': {'envelope_w_m2k': 'low'}}}}
    high = {'0': {'statistics': {'at_bound_side': {'envelope_w_m2k': 'high'}}}}
    assert builder.thermal_bounds_gate(low, tmp_path, decisions) is False
    report = json.loads((tmp_path/'thermal_bounds_gate.json').read_text(encoding='utf-8'))
    assert report['undeclared'] == {'0': ['envelope_w_m2k']} and report['passed'] is False
    assert builder.thermal_bounds_gate(high, tmp_path, decisions) is True
