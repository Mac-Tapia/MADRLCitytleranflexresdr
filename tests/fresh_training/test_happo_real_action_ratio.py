"""HAPPO keeps the author's joint ratio (action_aggregation 'prod') over the real equipment only.

The continuous actions are padded to the largest equipment count (D03). With the product over all
44 padded outputs, the inert ones add noise to every ratio and the sequential HAPPO factor of the
later agents collapsed: in a 2 x 168-step pilot 7 actors of the site before D-V6-62 ended with unchanged parameters
(owner decision 2026-11-29: mask the padded outputs instead of falling back to 'mean').
"""
import sys
import types
from pathlib import Path

import pytest
import torch

REPO = Path(__file__).resolve().parents[2]
HARL = REPO/'external/HARL'


@pytest.fixture(scope='module')
def happo():
    sys.path.insert(0, str(HARL)) if str(HARL) not in sys.path else None
    from harl.algorithms.actors.happo import HAPPO
    return HAPPO


def _actor(happo, mask):
    actor = types.SimpleNamespace(tpdv=dict(dtype=torch.float32, device=torch.device('cpu')), real_action_mask=None)
    happo.set_real_action_mask(actor, mask)
    return actor


def test_padded_outputs_leave_the_product_ratio(happo):
    torch.manual_seed(0)
    actor = _actor(happo, [1.0, 1.0, 0.0, 0.0])
    old, new = torch.randn(5, 4), torch.randn(5, 4)
    ratio = torch.prod(torch.exp(happo.log_ratio(actor, new, old)), dim=-1)
    real = torch.prod(torch.exp(new[:, :2] - old[:, :2]), dim=-1)
    assert torch.allclose(ratio, real)


def test_without_a_mask_every_dimension_counts(happo):
    actor = _actor(happo, None)
    old, new = torch.zeros(2, 3), torch.ones(2, 3)
    assert torch.equal(happo.log_ratio(actor, new, old), torch.ones(2, 3))


def test_the_runner_factor_uses_the_masked_ratio():
    runner = (HARL/'harl/runners/on_policy_ha_runner.py').read_text(encoding='utf-8')
    actor = (HARL/'harl/algorithms/actors/happo.py').read_text(encoding='utf-8')
    assert 'self.actor[agent_id].log_ratio(new_actions_logprob, old_actions_logprob)' in runner
    assert 'torch.exp(self.log_ratio(action_log_probs, old_action_log_probs_batch))' in actor


def test_the_launcher_gives_each_actor_its_real_equipment():
    sys.path.insert(0, str(REPO/'CityLearn/scripts')) if str(REPO/'CityLearn/scripts') not in sys.path else None
    from train_citylearn_v3_happo import apply_real_action_masks
    received = []
    actors = [types.SimpleNamespace(set_real_action_mask=received.append) for _ in range(2)]
    action_map = {'b1': [{'inert': False}, {'inert': True}], 'b2': [{'inert': False}, {'inert': False}]}
    counts = apply_real_action_masks(types.SimpleNamespace(actor=actors), action_map, ['b1', 'b2'])
    assert received == [[1.0, 0.0], [1.0, 1.0]] and counts == {'b1': 1, 'b2': 2}
    with pytest.raises(ValueError):
        apply_real_action_masks(types.SimpleNamespace(actor=actors[:1]), action_map, ['b1', 'b2'])
