"""SPEC-018 D-18.40: a finished confirm/sensitivity attempt is trusted whatever the order of its fixed flags.

Owner, 23 December 2026: «sí, corrige todo, sube a github y publica el zip». The restore of factura_v31 rejected the 11
finished MAAC confirm attempts of E1 with ``planned_native_arguments_mismatch``: each attempt launched with the fixed
flags in the order of configs/algorithms/native.yaml, while the trust check rebuilt them from the campaign manifest,
written with sorted keys. Same flag-value pairs, other order. Everything else must still match exactly.
"""
from __future__ import annotations

import fnmatch
import json
import sys
from pathlib import Path

import pytest

from uc3m.application.training.attempt_trust import same_launch_arguments
from uc3m.application.training.fresh_campaign import load_algorithm_config, resolve_native_arguments
from uc3m.application.training.integrity import AMENDABLE_SOURCE_FILES

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT/'configs/algorithms/native.yaml'
IDENTITY = ['--schema-path', 'data/campaigns/iquitos_v6_trial31/splits/train_2023/schema.json', '--scenario', 'E1',
            '--seed', '1001', '--episodes', '20', '--episode-time-steps', '8760', '--artifact-profile', 'efficient']
FROZEN = {'learning_rate': 0.001, 'hidden_dimension': 128, 'gamma': 0.999}


def _launch_and_manifest(algorithm):
    """What the attempt launched with (config in memory) and what the trust check rebuilds (manifest on disk)."""
    config = load_algorithm_config(CONFIG)
    manifest = json.loads(json.dumps(config, sort_keys=True))   # persistence.write_json_atomic sorts the keys
    launched = IDENTITY + resolve_native_arguments(algorithm, FROZEN, config)
    rebuilt = IDENTITY + resolve_native_arguments(algorithm, FROZEN, manifest)
    return launched, rebuilt, set(config['algorithms'][algorithm]['fixed_flags'].values())


@pytest.mark.parametrize('algorithm', ['HAPPO', 'MATD3', 'MAAC'])
def test_the_launched_order_is_trusted_against_the_sorted_manifest(algorithm):
    launched, rebuilt, fixed = _launch_and_manifest(algorithm)
    assert sorted(launched) == sorted(rebuilt)
    assert same_launch_arguments(launched, rebuilt, fixed)


@pytest.mark.parametrize('algorithm', ['HAPPO', 'MATD3', 'MAAC'])
def test_every_algorithm_launches_its_fixed_flags_unsorted_and_they_pair_unambiguously(algorithm):
    """All three would have been refused in confirm and sensitivity. Pairing is safe: no fixed flag is a hyperparameter
    or runtime flag, and no fixed value is itself a flag."""
    config = load_algorithm_config(CONFIG)
    row = config['algorithms'][algorithm]
    assert list(row['fixed']) != sorted(row['fixed'])
    fixed = set(row['fixed_flags'].values())
    others = {flag for flags in row['mapping'].values() for flag in flags} | set(config.get('runtime_flags') or [])
    assert not fixed & others
    assert not {str(value) for value in row['fixed'].values()} & (fixed | others)


def test_maac_reproduces_the_rejection_of_the_23_december_restore():
    """The MAAC fixed flags are not alphabetical in native.yaml: before D-18.40 the lists differed."""
    launched, rebuilt, _ = _launch_and_manifest('MAAC')
    assert launched != rebuilt
    assert launched[launched.index('--buffer-length')+2] == '--steps-per-update'
    assert rebuilt[rebuilt.index('--buffer-length')+2] == '--discrete-action-mode'


def test_without_fixed_flags_only_the_identical_list_is_trusted():
    launched, rebuilt, _ = _launch_and_manifest('MAAC')
    assert same_launch_arguments(launched, list(launched), set())
    assert not same_launch_arguments(launched, rebuilt, set())


def _swap(arguments, a, b):
    out = list(arguments)
    i, j = out.index(a), out.index(b)
    out[i], out[j] = out[j], out[i]
    return out


@pytest.mark.parametrize('change', ['value', 'hyperparameter', 'identity', 'moved_out', 'extra', 'dropped_value',
                                    'runtime_flag'])
def test_any_other_difference_is_still_refused(change):
    launched, rebuilt, fixed = _launch_and_manifest('MAAC')
    other = list(launched)
    if change == 'value':                      # a fixed flag with another value
        other[other.index('--batch-size')+1] = '512'
    elif change == 'hyperparameter':           # a frozen hyperparameter is not a fixed flag
        other[other.index('--gamma')+1] = '0.99'
    elif change == 'identity':
        other[other.index('--seed')+1] = '1002'
    elif change == 'moved_out':                # a fixed pair moved in front of the hyperparameters
        k = other.index('--batch-size')
        pair = other[k:k+2]
        del other[k:k+2]
        h = other.index('--pi-lr')
        other[h:h] = pair
    elif change == 'extra':
        other += ['--batch-size', '1024']
    elif change == 'dropped_value':
        k = other.index('--num-updates')
        del other[k+1]
        other.append('4')
    elif change == 'runtime_flag':
        other = _swap(other, '--cuda', '--hidden-size')
    assert not same_launch_arguments(other, rebuilt, fixed)


def _code_fingerprint_patterns():
    sys.path.insert(0, str(ROOT/'CityLearn/scripts'))
    try:
        from episode_resume import CODE_GROUPS
    finally:
        sys.path.pop(0)
    return [pattern for groups in CODE_GROUPS.values() for patterns in groups.values() for pattern in patterns]


def test_the_change_is_amendable_and_outside_the_resume_fingerprint():
    """The trust check re-reads attempts and never trains: every cut attempt still resumes from its episode."""
    patterns = _code_fingerprint_patterns()
    for path in ('uc3m/application/training/attempt_trust.py', 'uc3m/application/training/integrity.py'):
        assert path in AMENDABLE_SOURCE_FILES
        assert not any(fnmatch.fnmatch(path, pattern) for pattern in patterns), path
