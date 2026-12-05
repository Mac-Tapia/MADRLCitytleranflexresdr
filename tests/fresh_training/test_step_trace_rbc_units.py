"""Regression of the WP-TRACE audit C1 (SPEC-018 D-18.6): the references act in the channel units.

The RBC (and the no-control reference) build their actions in the units of each channel: the air conditioning
as billed (citylearn.v3.thermal.as_billed_cooling_action) and an EV socket at 0 when it should stay idle. Sent
through step_continuous, which now maps a [-1, 1] policy output onto the channel bounds (WP-ALG D-M3-33(1)), the
air conditioning would run at 50 % or more and an idle moto socket would charge at 50 %.

Real 48-step episode of train_2023 (scenario E1, seed 901), nothing trained, no stand-in adapter: it runs on the
WP-ALG CityLearnV3BackendAdapter.step_env_units of the CityLearn working tree (SPEC-015 D-M3-42, the actions sent
in the channel units as HEAD did; not yet committed in the fork) and fails if the references go back to
step_continuous.
"""
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[2]
CONFIG = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
CAMPAIGN = REPO/CONFIG['dataset_root']
STEPS = 48


def _probe(base):
    class Probe(base):
        """The reference unchanged; it only keeps the as-billed cooling of each step and what reached _step."""

        def build_env(self, *args, **kwargs):
            adapter = super().build_env(*args, **kwargs)
            self.expected, self.sent = [], []
            original = adapter._step

            def step(action_dict):
                self.sent.append({agent: np.asarray(value, dtype=np.float64).copy()
                                  for agent, value in action_dict.items()})
                return original(action_dict)
            adapter._step = step
            return adapter

        def act(self, observations, deterministic=True):
            from citylearn.v3.thermal import as_billed_cooling_action
            actions = super().act(observations, deterministic)
            self.expected.append([as_billed_cooling_action(b) for b in self._core.buildings])
            return actions
    return Probe()


def test_the_references_send_their_actions_in_the_channel_units():
    from uc3m.adapters.citylearn.policy_inference import NoStorageReferencePolicy, RbcPolicy, run_frozen_episode
    for base in (RbcPolicy, NoStorageReferencePolicy):
        policy = _probe(base)
        run = run_frozen_episode(CAMPAIGN/'splits/train_2023', policy, CAMPAIGN, steps=STEPS, seed=901,
                                 scenario='E1', scenario_catalog=REPO/CONFIG['scenario_catalog'],
                                 record_step_trace=False)
        assert run.completed_steps == STEPS and len(policy.sent) == STEPS
        adapter = policy.adapter
        for t, (sent, asked, billed) in enumerate(zip(policy.sent, policy.history, policy.expected)):
            for index, agent in enumerate(adapter.agents):
                names = list(adapter.action_names_by_agent[agent])
                space = adapter._act_spaces[agent]
                low = np.asarray(space.low, dtype=np.float64).reshape(-1)
                high = np.asarray(space.high, dtype=np.float64).reshape(-1)
                # Every channel reaches the simulator as the reference asked (within its bounds), never rescaled.
                np.testing.assert_allclose(sent[agent], np.clip(asked['actions'][index], low, high), atol=1e-6,
                                           err_msg=f'{policy.name} step {t} {agent} {names}')
                cooling = names.index('cooling_device')
                assert sent[agent][cooling] == np.float32(np.clip(billed[index], low[cooling], high[cooling])), \
                    (policy.name, t, agent)
