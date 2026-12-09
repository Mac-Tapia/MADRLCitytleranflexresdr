"""SPEC-015 D-M3-60 (owner 2026-12-08, «sí, con margen 0»): the rule that stops the campaign before confirm.

At the freeze, confirm and sensitivity are allowed only if at least one frozen configuration beats the no-control
reference on validation_2024: the mean over its hpo validation rows of the mean of the three axis gains against
no_storage_reference must exceed 0. A missing or non-finite gain fails closed, and the CLI refuses confirm and
sensitivity (exit 4) without a rule that says "passed": true.
"""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from uc3m.application import pipeline
from uc3m.application.evaluation import results_catalog
from uc3m.application.training import cli


def _campaign(tmp_path, gains_by_attempt):
    """One hpo attempt per (algorithm, candidate, seed) with its validation gains against the no-control reference."""
    attempts, reports = [], {}
    for (algorithm, candidate, seed), gains in gains_by_attempt.items():
        root = tmp_path/f'hpo/{algorithm.lower()}/{candidate}/seed_{seed}'
        root.mkdir(parents=True)
        (root/'resolved_treatment.json').write_text(json.dumps({'candidate': candidate}), encoding='utf-8')
        attempts.append(SimpleNamespace(stage='hpo', algorithm=algorithm, attempt_root=root, accepted=True))
        reports[str(root)] = None if gains is None else {'axis_gains_by_reference': {'no_storage_reference': gains}}
    (tmp_path/'stages').mkdir()
    manifest = tmp_path/'campaign_manifest.json'
    manifest.write_text('{}', encoding='utf-8')
    return manifest, attempts, reports


def _freeze(algorithm, chosen):
    return SimpleNamespace(algorithm=algorithm, reason=json.dumps({'chosen': chosen}))


def _gains(value):
    return {'flexibility': value, 'co2_emissions': value, 'energy_cost': value}


@pytest.fixture
def patch(monkeypatch):
    def apply(attempts, reports):
        monkeypatch.setattr(results_catalog, 'discover_attempts', lambda manifest, accepted_only=True: attempts)
        monkeypatch.setattr(results_catalog, 'read_evaluation_report',
                            lambda attempt, split, require_full_split=True:
                            None if reports[str(attempt.attempt_root)] is None else (reports[str(attempt.attempt_root)], None))
    return apply


def test_one_algorithm_above_the_reference_lets_confirm_run(tmp_path, patch):
    manifest, attempts, reports = _campaign(tmp_path, {
        ('MAAC', 'c01', 901): _gains(0.02), ('MAAC', 'c01', 902): _gains(-0.01),     # mean +0.005 > 0
        ('MAAC', 'c02', 901): _gains(-0.5),                                           # not the chosen candidate
        ('MATD3', 'c03', 901): _gains(-0.03)})
    patch(attempts, reports)
    result = pipeline.stop_rule_before_confirm(manifest, [_freeze('MAAC', 'c01'), _freeze('MATD3', 'c03')])
    assert result['passed'] is True and result['margin'] == 0.0
    assert result['algorithms']['MAAC']['rows'] == 2 and result['algorithms']['MAAC']['beats_no_control'] is True
    assert result['algorithms']['MATD3']['beats_no_control'] is False
    assert json.loads((tmp_path/'stages'/pipeline.STOP_RULE_FILE).read_text(encoding='utf-8')) == result


def test_none_above_the_reference_or_a_missing_gain_fails_closed(tmp_path, patch):
    manifest, attempts, reports = _campaign(tmp_path, {
        ('MAAC', 'c01', 901): _gains(0.0),                                            # equal is not above (margin 0)
        ('HAPPO', 'c01', 901): _gains(0.3), ('HAPPO', 'c01', 902): None,              # an unevaluated row
        ('MATD3', 'c01', 901): {'flexibility': 0.4, 'co2_emissions': float('nan'), 'energy_cost': 0.4}})
    patch(attempts, reports)
    result = pipeline.stop_rule_before_confirm(manifest, [_freeze('MAAC', 'c01'), _freeze('HAPPO', 'c01'),
                                                          _freeze('MATD3', 'c01')])
    assert result['passed'] is False
    assert all(row['beats_no_control'] is False for row in result['algorithms'].values())
    assert result['algorithms']['HAPPO']['mean_gain_vs_no_control'] is None


# SPEC-015 D-M3-68 (owner 2026-12-08): the rule is informative; a decided rule that did not pass lets confirm run,
# a missing or unreadable one (the HPO is not frozen) does not.
@pytest.mark.parametrize('content, expected', [(None, False), ('{"passed": false}', True), ('not json', False),
                                               ('{"passed": true}', True), ('{}', False)])
def test_the_cli_refuses_confirm_only_without_a_decided_rule(tmp_path, content, expected):
    (tmp_path/'stages').mkdir()
    if content is not None:
        (tmp_path/'stages'/pipeline.STOP_RULE_FILE).write_text(content, encoding='utf-8')
    passed, reason = cli.stop_rule_passed(tmp_path)
    assert passed is expected and (reason == '') is expected
    assert cli.STOP_RULE_STAGES == ('confirm', 'sensitivity')
    source = Path(cli.__file__).read_text(encoding='utf-8')
    assert "'status': 'stop_rule_not_passed'" in source and 'return 4' in source
