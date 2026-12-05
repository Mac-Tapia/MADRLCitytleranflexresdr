import torch
import numpy as np
from torch.distributions import OneHotCategorical
from offpolicy.algorithms.base.mlp_policy import MLPPolicy
from offpolicy.algorithms.maddpg.algorithm.actor_critic import MADDPG_Actor, MADDPG_Critic
from offpolicy.algorithms.matd3.algorithm.actor_critic import MATD3_Actor, MATD3_Critic
from offpolicy.utils.util import is_discrete, is_multidiscrete, get_dim_from_space, DecayThenFlatSchedule, soft_update, hard_update, \
    gumbel_softmax, onehot_from_logits, gaussian_noise, avail_choose, to_numpy


class MADDPGPolicy(MLPPolicy):
    """
    MADDPG/MATD3 Policy Class to wrap actor/critic and compute actions. See parent class for details.
    :param config: (dict) contains information about hyperparameters and algorithm configuration
    :param policy_config: (dict) contains information specific to the policy (obs dim, act dim, etc)
    :param target_noise: (int) std of target smoothing noise to add for MATD3 (applies only for continuous actions)
    :param td3: (bool) whether to use MATD3 or MADDPG.
    :param train: (bool) whether the policy will be trained.
    """
    def __init__(self, config, policy_config, target_noise=None, td3=False, train=True):
        self.config = config
        self.device = config['device']
        self.args = self.config["args"]
        self.tau = self.args.tau
        self.lr = self.args.lr
        self.opti_eps = self.args.opti_eps
        self.weight_decay = self.args.weight_decay

        self.central_obs_dim, self.central_act_dim = policy_config[ "cent_obs_dim"], policy_config["cent_act_dim"]
        self.obs_space = policy_config["obs_space"]
        self.obs_dim = get_dim_from_space(self.obs_space)
        self.act_space = policy_config["act_space"]
        self.discrete = is_discrete(self.act_space)
        self.multidiscrete = is_multidiscrete(self.act_space)

        self.act_dim = get_dim_from_space(self.act_space)
        self.output_dim = sum(self.act_dim) if isinstance(self.act_dim, np.ndarray) else self.act_dim
        self.target_noise = target_noise
        # MADRLCitytleranflexresdr WP-ALG (owner 2026-12-04, declared author departures, continuous Box only):
        # TD3 (Fujimoto et al. 2018, ICML, eq. 14 and Algorithm 1) bounds the deterministic action with tanh, clips the
        # target smoothing noise to +-c (c = 0.5) and clips the target and exploration actions to the action bounds.
        # The author's head was linear and its clip was commented out.
        self.target_noise_clip = float(getattr(self.args, 'target_action_noise_clip', 0.5))
        self._bounded = (not self.discrete and hasattr(self.act_space, 'low')
                         and np.all(np.isfinite(self.act_space.low)) and np.all(np.isfinite(self.act_space.high)))
        if self._bounded:
            self._act_low = torch.as_tensor(np.asarray(self.act_space.low, dtype=np.float32).reshape(-1))
            self._act_high = torch.as_tensor(np.asarray(self.act_space.high, dtype=np.float32).reshape(-1))
        # WP-ALG (D03): outputs with no equipment are 0 in every action, so the replay and the centralized critic never
        # see noise on them (HAPPO already leaves them out of its ratio).
        mask = policy_config.get('real_action_mask') if isinstance(policy_config, dict) else None
        self.real_action_mask = None if mask is None or self.discrete else \
            torch.as_tensor(np.asarray(mask, dtype=np.float32).reshape(-1))
        self._reset_rollout_diagnostics()

        actor_class = MATD3_Actor if td3 else MADDPG_Actor
        critic_class = MATD3_Critic if td3 else MADDPG_Critic

        self.actor = actor_class(self.args, self.obs_dim, self.act_dim, self.device)
        self.critic = critic_class(self.args, self.central_obs_dim, self.central_act_dim, self.device)

        self.target_actor = actor_class(self.args, self.obs_dim, self.act_dim, self.device)
        self.target_critic = critic_class(self.args, self.central_obs_dim, self.central_act_dim, self.device)

        # sync the target weights
        self.target_actor.load_state_dict(self.actor.state_dict())
        self.target_critic.load_state_dict(self.critic.state_dict())

        if train:
            self.actor_optimizer = torch.optim.Adam(self.actor.parameters(), lr=self.lr, eps=self.opti_eps, weight_decay=self.weight_decay)
            self.critic_optimizer = torch.optim.Adam(self.critic.parameters(), lr=self.lr, eps=self.opti_eps, weight_decay=self.weight_decay)

            if self.discrete:
                # eps greedy exploration
                self.exploration = DecayThenFlatSchedule(self.args.epsilon_start, self.args.epsilon_finish,
                                                         self.args.epsilon_anneal_time, decay="linear")


    def get_actions(self, obs, available_actions=None, t_env=None, explore=False, use_target=False, use_gumbel=False):
        """See parent class."""
        batch_size = obs.shape[0]
        eps = None
        if use_target:
            actor_out = self.target_actor(obs)
        else:
            actor_out = self.actor(obs)

        if self.discrete:
            if self.multidiscrete:
                if use_gumbel or (use_target and self.target_noise is not None):
                    onehot_actions = list(map(lambda a: gumbel_softmax(a, hard=True, device=self.device), actor_out))
                    actions = torch.cat(onehot_actions, dim=-1)
                elif explore:
                    onehot_actions = list(map(lambda a: gumbel_softmax(a, hard=True, device=self.device), actor_out))
                    onehot_actions = torch.cat(onehot_actions, dim=-1)
                    # eps greedy exploration
                    eps = self.exploration.eval(t_env)
                    rand_numbers = np.random.rand(batch_size, 1)
                    take_random = (rand_numbers < eps).astype(int).reshape(-1, 1)
                    # random actions sample uniformly from action space
                    random_actions = [OneHotCategorical(logits=torch.ones(batch_size, self.act_dim[i])).sample() for i in range(len(self.act_dim))]
                    random_actions = torch.cat(random_actions, dim=1)
                    actions = (1 - take_random) * to_numpy(onehot_actions) + take_random * to_numpy(random_actions)
                else:
                    onehot_actions = list(map(onehot_from_logits, actor_out))
                    actions = torch.cat(onehot_actions, dim=-1)
  
            else:
                if use_gumbel or (use_target and self.target_noise is not None):
                    actions = gumbel_softmax(actor_out, available_actions, hard=True, device=self.device)  # gumbel has a gradient 
                elif explore:
                    onehot_actions = gumbel_softmax(actor_out, available_actions, hard=True, device=self.device)  # gumbel has a gradient                    
                    # eps greedy exploration
                    eps = self.exploration.eval(t_env)
                    rand_numbers = np.random.rand(batch_size, 1)
                    # random actions sample uniformly from action space
                    logits = avail_choose(torch.ones(batch_size, self.act_dim), available_actions)
                    random_actions = OneHotCategorical(logits=logits).sample().numpy()
                    take_random = (rand_numbers < eps).astype(int)
                    actions = (1 - take_random) * to_numpy(onehot_actions) + take_random * random_actions
                else:
                    actions = onehot_from_logits(actor_out, available_actions)  # no gradient

        else:
            raw_out = actor_out
            actor_out = self._squash(raw_out)
            # WP-ALG audit B1: noise std and clip are fractions of the half-range (high - low) / 2 of each output, as
            # the TD3 code scales them by max_action; 1 for the [-1, 1] Box the CityLearn launchers declare.
            half = self._half_range_like(actor_out)
            if explore:
                actions = gaussian_noise(
                    actor_out.shape,
                    self.args.act_noise_std,
                    device=actor_out.device,
                    dtype=actor_out.dtype,
                ) * half + actor_out
                self._record_rollout(raw_out, actor_out, actions)
            elif use_target and self.target_noise is not None:
                assert isinstance(self.target_noise, float)
                # WP-ALG: target policy smoothing with clipped noise (TD3 eq. 14).
                noise = gaussian_noise(
                    actor_out.shape,
                    self.target_noise,
                    device=actor_out.device,
                    dtype=actor_out.dtype,
                ).clamp(-self.target_noise_clip, self.target_noise_clip) * half
                actions = noise + actor_out
            else:
                actions = actor_out
            # WP-ALG: clip the actions at the bounds of the action space (the author's line was commented out).
            actions = self._clip(actions)
            actions = self._mask(actions)

        return actions, eps

    def _bounds_like(self, x):
        return self._act_low.to(device=x.device, dtype=x.dtype), self._act_high.to(device=x.device, dtype=x.dtype)

    # D-M3-29(3): noise scaled by the half-range, as max_action in TD3.
    def _half_range_like(self, x):
        if not self._bounded:
            return 1.0
        low, high = self._bounds_like(x)
        return 0.5 * (high - low)

    def _squash(self, raw):
        """tanh of the linear head mapped onto [low, high] (tanh itself for the [-1, 1] box)."""
        if not self._bounded:
            return raw
        low, high = self._bounds_like(raw)
        return low + (torch.tanh(raw) + 1.0) * 0.5 * (high - low)

    def _clip(self, actions):
        if not self._bounded:
            return actions
        low, high = self._bounds_like(actions)
        return torch.max(torch.min(actions, high), low)

    def _mask(self, actions):
        if self.real_action_mask is None:
            return actions
        if torch.is_tensor(actions):
            return actions * self.real_action_mask.to(device=actions.device, dtype=actions.dtype)
        return actions * self.real_action_mask.numpy()

    def _reset_rollout_diagnostics(self):
        self._diag = {'steps': 0, 'preactivation_norm_sum': 0.0, 'saturated': 0.0, 'out_of_bounds': 0.0,
                      'entries': 0.0}

    @torch.no_grad()
    def _record_rollout(self, raw, squashed, noisy):
        """WP-ALG item 9: evidence of the rollout actions (no random draw, no effect on training)."""
        mask = None if self.real_action_mask is None else self.real_action_mask.to(raw.device, raw.dtype)
        weight = torch.ones_like(raw) if mask is None else mask.expand_as(raw)
        self._diag['steps'] += int(raw.shape[0])
        self._diag['preactivation_norm_sum'] += float(torch.linalg.norm(raw * weight, dim=-1).sum())
        self._diag['entries'] += float(weight.sum())
        if self._bounded:
            low, high = self._bounds_like(raw)
            half = 0.5 * (high - low)
            centered = (squashed - (low + half)) / half
            self._diag['saturated'] += float(((centered.abs() > 0.99).float() * weight).sum())
            outside = (noisy < low) | (noisy > high)
            self._diag['out_of_bounds'] += float((outside.float() * weight).sum())

    def pop_rollout_diagnostics(self):
        """Means over the exploration actions since the last call (one training episode), then reset."""
        d = self._diag
        entries = d['entries'] or 1.0
        out = {'steps': int(d['steps']),
               'actor_preactivation_norm_mean': (d['preactivation_norm_sum'] / d['steps']) if d['steps'] else None,
               'actor_saturation_fraction': (d['saturated'] / entries) if d['steps'] and self._bounded else None,
               'exploration_out_of_bounds_fraction': (d['out_of_bounds'] / entries)
               if d['steps'] and self._bounded else None}
        self._reset_rollout_diagnostics()
        return out

    def get_random_actions(self, obs, available_actions=None):
        """See parent class."""
        batch_size = obs.shape[0]

        if self.discrete:
            if self.multidiscrete:
                random_actions = [OneHotCategorical(logits=torch.ones(batch_size, self.act_dim[i])).sample().numpy() for i in
                                    range(len(self.act_dim))]
                random_actions = np.concatenate(random_actions, axis=-1)
            else:
                if available_actions is not None:
                    logits = avail_choose(torch.ones(batch_size, self.act_dim), available_actions)
                    random_actions = OneHotCategorical(logits=logits).sample().numpy()
                else:
                    random_actions = OneHotCategorical(logits=torch.ones(batch_size, self.act_dim)).sample().numpy()
        else:
            random_actions = np.random.uniform(self.act_space.low, self.act_space.high, size=(batch_size, self.act_dim))
            random_actions = self._mask(random_actions)   # WP-ALG (D03): padded outputs stay 0 in the warm-up too

        return random_actions

    def soft_target_updates(self):
        """Polyal update the target networks."""
        # polyak updates to target networks
        soft_update(self.target_critic, self.critic, self.args.tau)
        soft_update(self.target_actor, self.actor, self.args.tau)

    def hard_target_updates(self):
        """Copy the live networks into the target networks."""
        # polyak updates to target networks
        hard_update(self.target_critic, self.critic)
        hard_update(self.target_actor, self.actor)
