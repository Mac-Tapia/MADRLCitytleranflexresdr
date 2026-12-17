"""WP-ALG (owner authorization 2026-12-04): HAPPO takes several PPO iterations per simulated year.

Item 4: with ``--rollout-fragments-per-episode F`` the HARL rollout is episode_time_steps / F steps; the critic
bootstraps between fragments (HARL ``compute`` on the last share_obs, mask 1) and the end of the year is a time
limit (``bad_transition``, use_proper_time_limits). Episode counting, per-episode evidence and the exact resume at
the episode boundary (D-M3-14) stay per environment episode: only every F-th ``after_update`` closes an episode.
Item 9: every episode records the std and the Gaussian entropy of each actor over its real equipment.
"""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO/'CityLearn/scripts'
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(REPO))

import episode_resume as er  # noqa: E402
import happo_exact_resume as hx  # noqa: E402


def test_the_rollout_tiles_the_episode():
    assert hx.rollout_length(8760, 12) == 730
    assert hx.rollout_length(8760, 1) == 8760
    with pytest.raises(ValueError):
        hx.rollout_length(8760, 7)
    with pytest.raises(ValueError):
        hx.rollout_length(48, 0)


def test_fragments_that_do_not_tile_the_episode_fail_unless_a_smoke_run_asks():
    """Audit B4: 12 fragments of a 40-step episode used to become 10 silently; now only an explicit smoke flag reduces."""
    assert hx.effective_fragments(8760, 12) == 12
    assert hx.effective_fragments(48, 12) == 12
    for steps in (40, 13, 7):
        with pytest.raises(ValueError, match='does not divide'):
            hx.effective_fragments(steps, 12)
    assert hx.effective_fragments(40, 12, allow_reduction=True) == 10
    assert hx.effective_fragments(7, 12, allow_reduction=True) == 7
    assert hx.effective_fragments(13, 12, allow_reduction=True) == 1


def test_the_launcher_refuses_a_fragmentation_that_does_not_tile_the_episode(tmp_path):
    contract = pytest.importorskip('tests.contract.test_exact_resume_happo')
    if not contract.SCHEMA.is_file():
        pytest.skip('campaign split schema not present')
    import os
    import subprocess
    env = {k: v for k, v in os.environ.items() if k != hx.SMOKE_FRAGMENTS_ENV}
    command = [sys.executable, str(SCRIPTS/'train_citylearn_v3_happo.py'), '--schema-path', str(contract.SCHEMA),
               '--scenario', 'E1', '--seed', '901', '--episodes', '1', '--episode-time-steps', '40',
               '--rollout-fragments-per-episode', '12', '--output-dir', str(tmp_path/'out'), '--no-resume']
    run = subprocess.run(command, cwd=REPO, env=env, capture_output=True, text=True, timeout=600)
    assert run.returncode != 0
    assert 'does not divide the 40-step episode' in run.stderr + run.stdout


def test_the_campaign_runs_forty_iterations_per_year(monkeypatch):
    """Behaviour: the campaign's own argument builder (uc3m fresh_campaign, read only) turns native.yaml into the HAPPO
    command line, the launcher parses it, and its fragment rule gives 40 rollouts of 219 steps per 8760-step year (D-M3-74; 12 of 730 until factura_v30)."""
    import importlib.util
    from uc3m.application.training.fresh_campaign import load_algorithm_config, resolve_native_arguments
    config = load_algorithm_config(REPO/'configs/algorithms/native.yaml')
    native = resolve_native_arguments('HAPPO', None, config)
    spec = importlib.util.spec_from_file_location('happo_launcher_fragments', SCRIPTS/'train_citylearn_v3_happo.py')
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    # SPEC-016 D-V6-117: the launcher has no default schema, so the campaign always passes one
    monkeypatch.setattr(sys, 'argv', ['train_citylearn_v3_happo.py', '--schema-path', 'schema.json', '--scenario', 'E1',
                                      '--episode-time-steps', '8760'] + native)
    args = launcher.parse_args()
    fragments = hx.effective_fragments(args.episode_time_steps, args.rollout_fragments_per_episode)
    assert fragments == 40
    assert hx.rollout_length(args.episode_time_steps, fragments) == 219


def test_only_every_fth_update_closes_and_checkpoints_an_episode(monkeypatch, tmp_path):
    saved = []
    monkeypatch.setattr(hx, 'single_adapter', lambda runner: object())
    monkeypatch.setattr(hx, '_tracker_state', lambda adapter: {})
    monkeypatch.setattr(hx, '_carry_state', lambda runner: {})
    monkeypatch.setattr(hx, '_adapter_state', lambda adapter: {})
    monkeypatch.setattr(hx, 'modules_of', lambda runner: {})
    monkeypatch.setattr(hx, 'harl_optimizer_specs', lambda runner: [])
    monkeypatch.setattr(hx.episode_resume, 'save_episode_checkpoint',
                        lambda output, **kw: saved.append(kw['episode']))
    calls = []
    runner = type('R', (), {})()
    runner.after_update = lambda: calls.append(1)
    hx.install_episode_checkpoints(runner, tmp_path, start_episode=2, target_episodes=5, fingerprint={},
                                   fragments_per_episode=4, code_fingerprint={'backend': 'x'})
    for _ in range(12):
        runner.after_update()
    assert len(calls) == 12 and saved == [3, 4, 5]


def test_the_resumed_schedule_counts_harl_iterations(monkeypatch):
    monkeypatch.setattr(hx, 'single_adapter', lambda runner: object())
    monkeypatch.setattr(hx, 'modules_of', lambda runner: {})
    seen = []

    class _Owner:
        def lr_decay(self, episode, episodes):
            seen.append((episode, episodes))

    runner = type('R', (), {})()
    runner.actor, runner.critic, runner.logger = [_Owner()], _Owner(), None
    runner.warmup = lambda: None
    hx.install_exact_resume(runner, {'counters': {}, 'episode': 2, 'modules': {}}, fragments_per_episode=12)
    runner.actor[0].lr_decay(1, 36)
    assert seen[-1] == (1 + 24, 36 + 24)


# ---- real short run: exact resume with fragments -------------------------------------------------------------

def test_happo_with_fragments_resumes_exactly_and_records_its_spread(tmp_path):
    contract = pytest.importorskip('tests.contract.test_exact_resume_happo')
    if not contract.SCHEMA.is_file():
        pytest.skip('campaign split schema not present')
    extra = ('--rollout-fragments-per-episode', '4')
    run_a = contract._launch(tmp_path/'a', '--no-resume', *extra)
    assert run_a.returncode == 0, run_a.stdout[-4000:] + run_a.stderr[-4000:]
    job_a = contract._job(tmp_path/'a')
    assert er.checkpoint_episode(job_a) == contract.EPISODES

    cut = contract._launch(tmp_path/'b', '--no-resume', *extra, stop_after=contract.CUT)
    assert cut.returncode == er.INTERRUPTED_EXIT_CODE, cut.stdout[-4000:] + cut.stderr[-4000:]
    job_b = contract._job(tmp_path/'b')
    er.rewind_artifacts_to_checkpoint(job_b)
    resumed = contract._launch(tmp_path/'b', '--resume-exact', *extra)
    assert resumed.returncode == 0, resumed.stdout[-4000:] + resumed.stderr[-4000:]

    state_a, state_b = contract._state(job_a, contract.EPISODES), contract._state(job_b, contract.EPISODES)
    for key in ('modules', 'optimizer_states', 'rng_states'):
        contract._assert_identical(state_a[key], state_b[key], key)
    for key in ('episode', 'tracker', 'rollout_carry', 'adapter'):
        contract._assert_identical(state_a['counters'][key], state_b['counters'][key], key)

    results = json.loads((job_a/'results.json').read_text(encoding='utf-8'))['hyperparameters']
    assert results['ppo_rollout_length'] == contract.STEPS//4 and results['ppo_iterations_per_episode'] == 4
    rows_a = [json.loads(x) for x in (job_a/'data'/'algorithm_diagnostics.jsonl').read_text().splitlines()]
    rows_b = [json.loads(x) for x in (job_b/'data'/'algorithm_diagnostics.jsonl').read_text().splitlines()]
    assert [r['training_episode'] for r in rows_a] == [1, 2, 3] and {r['phase'] for r in rows_a} == {'train'}
    assert rows_a == rows_b
    assert all(0.0 < r['policy_std_mean'] < 1.0 and r['policy_entropy_mean'] is not None for r in rows_a)
    progress = (job_a/'checkpoints'/'logs'/'progress.txt')
    if progress.is_file():
        assert progress.read_text(encoding='utf-8').strip()
