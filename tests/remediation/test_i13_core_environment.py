"""Native CityLearn regressions for optional wrappers and legacy RBC."""
from pathlib import Path
import sys

import numpy as np
import pytest
import yaml


ROOT = Path.cwd()
SCHEMA = ROOT/yaml.safe_load((ROOT/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))['dataset_root']/'splits/validation_2024/schema.json'


@pytest.mark.parametrize('steps', [24, 48])
def test_legacy_rbc_completes_requested_native_horizon(steps):
    from uc3m.adapters.citylearn.rbc_baseline import run_rbc_baseline
    result = run_rbc_baseline(SCHEMA, episode_time_steps=steps)
    assert result['_meta']['total_steps'] == steps
    assert result['_meta']['terminated'] or result['_meta']['truncated']
    assert any(not k.startswith('_') for k in result)
