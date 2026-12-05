"""WP-BACK, interface with WP-ALG M5 (SPEC-015 D-M3-33(6), D-M3-44): the frozen evaluation refuses a model trained
under other action semantics.

``results.json`` carries ``hyperparameters.action_semantics_version``; the evaluation maps a policy output to the
simulator action with the current semantics (``madrl.action_semantics.v2``), so a model without that version, or
with another (v1 until factura_v21), is refused before any network is rebuilt.
"""
import importlib
import sys
from pathlib import Path

import pytest

from uc3m.adapters.citylearn import policy_inference as pi

REPO = Path(__file__).resolve().parents[2]


def _results(version=None, **extra):
    hyper = {'gamma': 0.99, **extra}
    if version is not None:
        hyper['action_semantics_version'] = version
    return {'algorithm': 'MATD3', 'hyperparameters': hyper}


def test_the_required_version_is_the_one_the_trainers_write():
    scripts = str(REPO/'CityLearn/scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    common = importlib.import_module('citylearn_v3_training_common')
    assert pi.ACTION_SEMANTICS_VERSION == common.ACTION_SEMANTICS_VERSION == 'madrl.action_semantics.v2'


def test_a_model_with_the_current_semantics_is_accepted():
    pi.check_action_semantics(_results('madrl.action_semantics.v2'), 'MATD3')


@pytest.mark.parametrize('version', [None, 'madrl.action_semantics.v1', '', 2])
def test_a_model_with_other_or_no_semantics_is_refused(version):
    with pytest.raises(pi.FrozenPolicyRejected, match='action semantics'):
        pi.check_action_semantics(_results(version), 'MATD3')


def test_the_check_is_part_of_loading_the_native_policy():
    """Static binding only (a real load needs a trained attempt): load_native_policy calls the check."""
    assert 'check_action_semantics' in pi.load_native_policy.__code__.co_names
