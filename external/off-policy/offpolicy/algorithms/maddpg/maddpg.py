import torch
import numpy as np
import copy
import itertools
from offpolicy.utils.util import huber_loss, mse_loss, to_torch
from offpolicy.utils.popart import PopArt
from offpolicy.algorithms.base.trainer import Trainer

class MADDPG(Trainer):
    def __init__(self, args, num_agents, policies, policy_mapping_fn, device=None, actor_update_interval=1):
        """
        Trainer class for MADDPG. See parent class for more information.
        :param actor_update_interval: (int) number of critic updates to perform between every update to the actor.
        """
        self.args = args
        self.use_popart = self.args.use_popart
        self.use_value_active_masks = self.args.use_value_active_masks
        self.use_per = self.args.use_per
        self.per_eps = self.args.per_eps
        self.use_huber_loss = self.args.use_huber_loss
        self.huber_delta = self.args.huber_delta
        self.tpdv = dict(dtype=torch.float32, device=device)

        self.num_agents = num_agents
        self.policies = policies
        self.policy_mapping_fn = policy_mapping_fn
        self.policy_ids = sorted(list(self.policies.keys()))
        self.policy_agents = {policy_id: sorted(
            [agent_id for agent_id in range(self.num_agents) if self.policy_mapping_fn(agent_id) == policy_id]) for policy_id in
            self.policies.keys()}
        if self.use_popart:
            # MADRLCitytleranflexresdr WP-ALG audit B3: the author's PopArt branches read a p_id that is never defined
            # in shared/cent_train_policy_on_batch (NameError at the first update); refuse the flag at construction.
            # D-M3-29(6): unsupported author branch fails explicitly.
            raise NotImplementedError('use_popart is not supported: the author PopArt branches of MADDPG/MATD3 read '
                                      'an undefined p_id (external/off-policy maddpg.py)')
        self.num_updates = {p_id : 0 for p_id in self.policy_ids}
        self.use_same_share_obs = self.args.use_same_share_obs
        self.actor_update_interval = actor_update_interval
        self._actor_update_masks = {}

    def actor_update_mask(self, update_policy_id, replace_ind_start, batch_size):
        """MADRLCitytleranflexresdr SPEC-015 D-M3-52: the actor-update mask of shared_train_policy_on_batch (1 where the
        centralized action comes from the updated policy's actor, 0 where it comes from the buffer), built as the
        author built it and kept per (policy, start index, batch size) on the training device."""
        key = (update_policy_id, replace_ind_start, batch_size)
        cached = self._actor_update_masks.get(key)
        if cached is not None:
            return cached
        update_policy = self.policies[update_policy_id]
        num_update_agents = len(self.policy_agents[update_policy_id])
        mask_temp = []
        for p_id in self.policy_ids:
            if isinstance(self.policies[p_id].act_dim, np.ndarray):
                # multidiscrete case
                sum_act_dim = int(sum(self.policies[p_id].act_dim))
            else:
                sum_act_dim = self.policies[p_id].act_dim
            for _ in self.policy_agents[p_id]:
                mask_temp.append(np.zeros(sum_act_dim, dtype=np.float32))
        masks = []
        # need to iterate through agents, but only formulate masks at each step
        for i in range(num_update_agents):
            curr_mask_temp = copy.deepcopy(mask_temp)
            # set the mask to 1 at locations where the action should come from the actor output
            if isinstance(update_policy.act_dim, np.ndarray):
                # multidiscrete case
                sum_act_dim = int(sum(update_policy.act_dim))
            else:
                sum_act_dim = update_policy.act_dim
            curr_mask_temp[replace_ind_start + i] = np.ones(sum_act_dim, dtype=np.float32)
            curr_mask_vec = np.concatenate(curr_mask_temp)
            # expand this mask into the proper size
            masks.append(np.tile(curr_mask_vec, (batch_size, 1)))
        mask = to_torch(np.concatenate(masks)).to(**self.tpdv)
        self._actor_update_masks[key] = mask
        return mask

    # @profile
    def get_update_info(self, update_policy_id, obs_batch, act_batch, nobs_batch, navail_act_batch):
        """
        Form centralized observation and action info for current and next timestep.
        :param update_policy_id: (str) id of policy being updated.
        :param obs_batch: (np.ndarray) batch of observation sequences sampled from buffer.
        :param act_batch: (np.ndarray) batch of action sequences sampled from buffer.
        :param avail_act_batch: (np.ndarray) batch of available action sequences sampled from buffer. None if environment does not limit actions.

        :return cent_act: (list) list of action sequences corresponding to each agent.
        :return replace_ind_start: (int) index of act_sequences from which to replace actions for actor update.
        :return cent_nact: (np.ndarray) batch of centralize next step actions.
        """
        cent_act = []
        cent_nact = []
        replace_ind_start = None

        # iterate through policies to get the target acts and other centralized info
        ind = 0
        for p_id in self.policy_ids:
            # D-M3-52: the batch size from the next observations, which the partial sample keeps for every policy
            # (the same draw as obs_batch: [agents, batch, dim]).
            batch_size = nobs_batch[p_id].shape[1]
            policy = self.policies[p_id]
            if p_id == update_policy_id:
                replace_ind_start = ind
            num_pol_agents = len(self.policy_agents[p_id])
            cent_act.append(list(act_batch[p_id]))

            combined_nobs_batch = np.concatenate(nobs_batch[p_id], axis=0)
            if navail_act_batch[p_id] is not None:
                combined_navail_act_batch = np.concatenate(navail_act_batch[p_id], axis=0)
            else:
                combined_navail_act_batch = None
            # use target actor to get next step actions
            with torch.no_grad():
                pol_nact, _ = policy.get_actions(combined_nobs_batch, combined_navail_act_batch, use_target=True)
                # MADRLCitytleranflexresdr SPEC-015 D-M3-52: the target actions stay on the training device. The
                # author moved each policy's batch to the CPU (.cpu(), a device synchronization) and back for the
                # target critic, 14 times per update; split and cat copy the same values on either device.
                ind_agent_nacts = pol_nact.split(split_size=batch_size, dim=0)
            # cat to form the centralized next step actions
            cent_nact.append(torch.cat(ind_agent_nacts, dim=-1))

            ind += num_pol_agents

        cent_act = list(itertools.chain.from_iterable(cent_act))
        cent_nact = torch.cat(cent_nact, dim=-1)

        return cent_act, replace_ind_start, cent_nact

    def train_policy_on_batch(self, update_policy_id, batch):
        """See parent class."""
        if self.use_same_share_obs:
            return self.shared_train_policy_on_batch(update_policy_id, batch)
        else:
            return self.cent_train_policy_on_batch(update_policy_id, batch)

    def shared_train_policy_on_batch(self, update_policy_id, batch):
        """Training function when all agents share the same centralized observation. See train_policy_on_batch."""
        obs_batch, cent_obs_batch, \
        act_batch, rew_batch, \
        nobs_batch, cent_nobs_batch, \
        dones_batch, dones_env_batch, valid_transition_batch,\
        avail_act_batch, navail_act_batch, \
        importance_weights, idxes = batch

        train_info = {}
        update_actor = self.num_updates[update_policy_id] % self.actor_update_interval == 0
        cent_act, replace_ind_start, cent_nact = self.get_update_info(update_policy_id, obs_batch, act_batch, nobs_batch, navail_act_batch)

        cent_obs = cent_obs_batch[update_policy_id]
        cent_nobs = cent_nobs_batch[update_policy_id]
        rewards = rew_batch[update_policy_id][0]
        dones_env = dones_env_batch[update_policy_id]

        update_policy = self.policies[update_policy_id]
        batch_size = cent_obs.shape[0]

        # critic update
        with torch.no_grad():
            next_step_Qs = update_policy.target_critic(cent_nobs, cent_nact)

        next_step_Q = torch.cat(next_step_Qs, dim=-1)
        # take min to prevent overestimation bias
        next_step_Q, _ = torch.min(next_step_Q, dim=-1, keepdim=True)

        rewards = to_torch(rewards).to(**self.tpdv).view(-1, 1)
        dones_env = to_torch(dones_env).to(**self.tpdv).view(-1, 1)

        if self.use_popart:
            # D-M3-29(6): unsupported author branch fails explicitly.
            raise NotImplementedError('use_popart is not supported (WP-ALG audit B3)')
        target_Qs = rewards + self.args.gamma * (1 - dones_env) * next_step_Q

        predicted_Qs = update_policy.critic(cent_obs, np.concatenate(cent_act, axis=-1))

        update_policy.critic_optimizer.zero_grad()

        # detach the targets
        errors = [target_Qs.detach() - predicted_Q for predicted_Q in predicted_Qs]
        if self.use_per:
            importance_weights = to_torch(importance_weights).to(**self.tpdv)
            if self.use_huber_loss:
                critic_loss = [huber_loss(error, self.huber_delta).flatten() for error in errors]
            else:
                critic_loss = [mse_loss(error).flatten() for error in errors]
            # weight each loss element by their importance sample weight
            critic_loss = [(loss * importance_weights).mean() for loss in critic_loss]
            critic_loss = torch.stack(critic_loss).sum(dim=0)
            # new priorities are TD error
            new_priorities = np.stack([error.abs().cpu().detach().numpy().flatten() for error in errors]).mean(axis=0) + self.per_eps
        else:
            if self.use_huber_loss:
                critic_loss = [huber_loss(error, self.huber_delta).mean() for error in errors]
            else:
                critic_loss = [mse_loss(error).mean() for error in errors]
            critic_loss = torch.stack(critic_loss).sum(dim=0)
            new_priorities = None

        critic_loss.backward()

        critic_grad_norm = torch.nn.utils.clip_grad_norm_(update_policy.critic.parameters(),
                                                                 self.args.max_grad_norm)
        update_policy.critic_optimizer.step()

        train_info['critic_loss'] = critic_loss
        train_info['critic_grad_norm'] = critic_grad_norm

        if update_actor:
            # actor update
            # need to zero the critic gradient and the actor gradient since the gradients first flow through critic before getting to actor during backprop
            # freeze Q-networks
            for p in update_policy.critic.parameters():
                p.requires_grad = False

            num_update_agents = len(self.policy_agents[update_policy_id])
            # MADRLCitytleranflexresdr SPEC-015 D-M3-52: the mask depends only on the policy, its agents and the batch
            # size; it is built once (actor_update_mask, the author's construction) instead of at every actor update.
            mask = self.actor_update_mask(update_policy_id, replace_ind_start, batch_size)
            valid_trans_mask = []
            for i in range(num_update_agents):
                # agent valid transitions
                agent_valid_trans_batch = to_torch(valid_transition_batch[update_policy_id][i]).to(**self.tpdv)
                valid_trans_mask.append(agent_valid_trans_batch)
            valid_trans_mask = torch.cat(valid_trans_mask, dim=0)
            pol_agents_obs_batch = np.concatenate(obs_batch[update_policy_id], axis=0)
            if avail_act_batch[update_policy_id] is not None:
                pol_agents_avail_act_batch = np.concatenate(avail_act_batch[update_policy_id], axis=0)
            else:
                pol_agents_avail_act_batch = None
            # get all actions from actor
            pol_acts, _ = update_policy.get_actions(pol_agents_obs_batch, pol_agents_avail_act_batch, use_gumbel=True)
            # separate into individual agent batches
            agent_actor_batches = pol_acts.split(split_size=batch_size, dim=0)

            cent_act = list(map(lambda arr: to_torch(arr).to(**self.tpdv), cent_act))

            # D-M3-52: a new list (the author deep-copied the tensors); only its entries are replaced, never modified.
            actor_cent_acts = list(cent_act)
            for i in range(num_update_agents):
                actor_cent_acts[replace_ind_start + i] = agent_actor_batches[i]

            actor_cent_acts = torch.cat(actor_cent_acts, dim=-1).repeat((num_update_agents, 1))
            # convert buffer acts to torch, formulate centralized buffer action and repeat as done above
            buffer_cent_acts = torch.cat(cent_act, dim=-1).repeat(num_update_agents, 1)

            # also repeat cent obs
            stacked_cent_obs = np.tile(cent_obs, (num_update_agents, 1))

            # combine the buffer cent acts with actor cent acts and pass into buffer
            actor_update_cent_acts = mask * actor_cent_acts + (1 - mask) * buffer_cent_acts
            actor_Qs = update_policy.critic(stacked_cent_obs, actor_update_cent_acts)
            # use only the first Q output for actor loss
            actor_Qs = actor_Qs[0]
            actor_Qs = actor_Qs * valid_trans_mask
            actor_loss = -(actor_Qs).sum() / (valid_trans_mask).sum()

            update_policy.critic_optimizer.zero_grad()
            update_policy.actor_optimizer.zero_grad()
            actor_loss.backward()

            actor_grad_norm = torch.nn.utils.clip_grad_norm_(update_policy.actor.parameters(),
                                                                    self.args.max_grad_norm)
            update_policy.actor_optimizer.step()

            for p in update_policy.critic.parameters():
                p.requires_grad = True

            train_info['actor_loss'] = actor_loss
            train_info['actor_grad_norm'] = actor_grad_norm

        # MADRLCitytleranflexresdr WP-ALG (owner 2026-12-04, declared author departure): the author never advanced
        # num_updates here (r_maddpg.py does), so MATD3 updated its actor after every critic update. TD3 delays the
        # actor and the targets to every actor_update_interval critic updates (Fujimoto et al. 2018, Algorithm 1).
        train_info['update_actor'] = update_actor
        self.num_updates[update_policy_id] += 1

        return train_info, new_priorities, idxes

    def cent_train_policy_on_batch(self, update_policy_id, batch):
        """Training function when each agent has its own centralized observation. See train_policy_on_batch."""
        # MADRLCitytleranflexresdr WP-ALG audit B3: the author's version fails on the list of Q heads of MATD3_Critic
        # (``.reshape`` of a list) and its PopArt branch reads an undefined p_id. The project trains with
        # use_same_share_obs True (shared_train_policy_on_batch); this branch refuses explicitly.
        # D-M3-29(6): unsupported author branch fails explicitly.
        raise NotImplementedError('cent_train_policy_on_batch (use_same_share_obs False) is not supported: the author '
                                  'branch is broken for MATD3 (external/off-policy maddpg.py, WP-ALG audit B3)')
        obs_batch, cent_obs_batch, \
        act_batch, rew_batch, \
        nobs_batch, cent_nobs_batch, \
        dones_batch, dones_env_batch, valid_transition_batch,\
        avail_act_batch, navail_act_batch, \
        importance_weights, idxes = batch

        train_info = {}

        update_actor = self.num_updates[update_policy_id] % self.actor_update_interval == 0

        cent_act, replace_ind_start, cent_nact = self.get_update_info(
            update_policy_id, obs_batch, act_batch, nobs_batch, navail_act_batch)

        cent_obs = cent_obs_batch[update_policy_id]
        cent_nobs = cent_nobs_batch[update_policy_id]
        rewards = rew_batch[update_policy_id][0]
        dones_env = dones_env_batch[update_policy_id]
        dones = dones_batch[update_policy_id]
        valid_trans = valid_transition_batch[update_policy_id]

        update_policy = self.policies[update_policy_id]
        batch_size = obs_batch[update_policy_id].shape[1]

        num_update_agents = len(self.policy_agents[update_policy_id])

        all_agent_cent_obs = np.concatenate(cent_obs, axis=0)
        all_agent_cent_nobs = np.concatenate(cent_nobs, axis=0)
        # since this is the same for each agent, just repeat when stacking
        cent_act_buffer = np.concatenate(cent_act, axis=-1)
        all_agent_cent_act_buffer = np.tile(cent_act_buffer, (num_update_agents, 1))
        all_agent_cent_nact = np.tile(cent_nact, (num_update_agents, 1))
        all_env_dones = np.tile(dones_env, (num_update_agents, 1))
        all_agent_rewards = np.tile(rewards, (num_update_agents, 1))

        # critic update
        update_policy.critic_optimizer.zero_grad()
        all_agent_rewards = to_torch(all_agent_rewards).to(**self.tpdv).reshape(-1, 1)
        all_env_dones = to_torch(all_env_dones).to(**self.tpdv).reshape(-1, 1)
        all_agent_valid_trans = to_torch(valid_trans).to(**self.tpdv).reshape(-1, 1)
        # critic update
        with torch.no_grad():
            next_step_Q = update_policy.target_critic(all_agent_cent_nobs, all_agent_cent_nact).reshape(-1, 1)
        if self.use_popart:
            # D-M3-29(6): unsupported author branch fails explicitly.
            raise NotImplementedError('use_popart is not supported (WP-ALG audit B3)')
        target_Qs = all_agent_rewards + self.args.gamma * (1 - all_env_dones) * next_step_Q
        predicted_Qs = update_policy.critic(all_agent_cent_obs, all_agent_cent_act_buffer).reshape(-1, 1)

        error = target_Qs.detach() - predicted_Qs
        if self.use_per:
            agent_importance_weights = np.tile(importance_weights, num_update_agents)
            agent_importance_weights = to_torch(agent_importance_weights).to(**self.tpdv)
            if self.use_huber_loss:
                critic_loss = huber_loss(error, self.huber_delta).flatten()
            else:
                critic_loss = mse_loss(error).flatten()
            # weight each loss element by their importance sample weight
            critic_loss = critic_loss * agent_importance_weights
            if self.use_value_active_masks:
                critic_loss = (critic_loss.view(-1, 1) * (all_agent_valid_trans)).sum() / (all_agent_valid_trans).sum()
            else:
                critic_loss = critic_loss.mean()
            # new priorities are TD error
            agent_new_priorities = error.abs().cpu().detach().numpy().flatten()
            new_priorities = np.mean(np.split(agent_new_priorities, num_update_agents), axis=0) + self.per_eps
        else:
            if self.use_huber_loss:
                critic_loss = huber_loss(error, self.huber_delta)
            else:
                critic_loss = mse_loss(error)

            if self.use_value_active_masks:
                critic_loss = (critic_loss * (all_agent_valid_trans)).sum() / (all_agent_valid_trans).sum()
            else:
                critic_loss = critic_loss.mean()
            new_priorities = None

        critic_loss.backward()
        critic_grad_norm = torch.nn.utils.clip_grad_norm_(update_policy.critic.parameters(),
                                                                 self.args.max_grad_norm)
        update_policy.critic_optimizer.step()

        train_info['critic_loss'] = critic_loss
        train_info['critic_grad_norm'] = critic_grad_norm

        # actor update
        if update_actor:
            for p in update_policy.critic.parameters():
                p.requires_grad = False

            num_update_agents = len(self.policy_agents[update_policy_id])
            mask_temp = []
            for p_id in self.policy_ids:
                if isinstance(self.policies[p_id].act_dim, np.ndarray):
                    # multidiscrete case
                    sum_act_dim = int(sum(self.policies[p_id].act_dim))
                else:
                    sum_act_dim = self.policies[p_id].act_dim
                for _ in self.policy_agents[p_id]:
                    mask_temp.append(np.zeros(sum_act_dim, dtype=np.float32))

            masks = []
            valid_trans_mask = []
            # need to iterate through agents, but only formulate masks at each step
            for i in range(num_update_agents):
                curr_mask_temp = copy.deepcopy(mask_temp)
                # set the mask to 1 at locations where the action should come from the actor output
                if isinstance(update_policy.act_dim, np.ndarray):
                    # multidiscrete case
                    sum_act_dim = int(sum(update_policy.act_dim))
                else:
                    sum_act_dim = update_policy.act_dim
                curr_mask_temp[replace_ind_start + i] = np.ones(sum_act_dim, dtype=np.float32)
                curr_mask_vec = np.concatenate(curr_mask_temp)
                # expand this mask into the proper size
                curr_mask = np.tile(curr_mask_vec, (batch_size, 1))
                masks.append(curr_mask)

                # agent valid transitions
                agent_valid_trans_batch = to_torch(valid_transition_batch[update_policy_id][i]).to(**self.tpdv)
                valid_trans_mask.append(agent_valid_trans_batch)
            # cat to form into tensors
            mask = to_torch(np.concatenate(masks)).to(**self.tpdv)
            valid_trans_mask = torch.cat(valid_trans_mask, dim=0)

            pol_agents_obs_batch = np.concatenate(obs_batch[update_policy_id], axis=0)
            if avail_act_batch[update_policy_id] is not None:
                pol_agents_avail_act_batch = np.concatenate(avail_act_batch[update_policy_id], axis=0)
            else:
                pol_agents_avail_act_batch = None
            # get all actions from actor
            pol_acts, _ = update_policy.get_actions(pol_agents_obs_batch, pol_agents_avail_act_batch, use_gumbel=True)
            # separate into individual agent batches
            agent_actor_batches = pol_acts.split(split_size=batch_size, dim=0)
            # cat along final dim to formulate centralized action and stack copies of the batch
            cent_act = list(map(lambda arr: to_torch(arr).to(**self.tpdv), cent_act))
            actor_cent_acts = copy.deepcopy(cent_act)
            for i in range(num_update_agents):
                actor_cent_acts[replace_ind_start + i] = agent_actor_batches[i]

            actor_cent_acts = torch.cat(actor_cent_acts, dim=-1).repeat((num_update_agents, 1))

            # combine the buffer cent acts with actor cent acts and pass into buffer
            actor_update_cent_acts = mask * actor_cent_acts + (1 - mask) * to_torch(all_agent_cent_act_buffer).to(**self.tpdv)
            actor_Qs = update_policy.critic(all_agent_cent_obs, actor_update_cent_acts)
            # actor_loss = -actor_Qs.mean()
            actor_Qs = actor_Qs * valid_trans_mask
            actor_loss = -(actor_Qs).sum() / (valid_trans_mask).sum()

            update_policy.critic_optimizer.zero_grad()
            update_policy.actor_optimizer.zero_grad()
            actor_loss.backward()

            actor_grad_norm = torch.nn.utils.clip_grad_norm_(update_policy.actor.parameters(),
                                                                    self.args.max_grad_norm)
            update_policy.actor_optimizer.step()

            for p in update_policy.critic.parameters():
                p.requires_grad = True

            train_info['actor_loss'] = actor_loss
            train_info['actor_grad_norm'] = actor_grad_norm

        # WP-ALG: same delayed-actor counter as shared_train_policy_on_batch (TD3, Fujimoto et al. 2018).
        train_info['update_actor'] = update_actor
        self.num_updates[update_policy_id] += 1

        return train_info, new_priorities, idxes

    def prep_training(self):
        """See parent class."""
        for policy in self.policies.values():
            policy.actor.train()
            policy.critic.train()
            policy.target_actor.train()
            policy.target_critic.train()

    def prep_rollout(self):
        """See parent class."""
        for policy in self.policies.values():
            policy.actor.eval()
            policy.critic.eval()
            policy.target_actor.eval()
            policy.target_critic.eval()
