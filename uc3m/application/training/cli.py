"""The only training entrypoint: the fresh campaign CLI (composition root).

    python -m uc3m.application.training.cli --config configs/experiments/iquitos.yaml --stage prepare
    python -m uc3m.application.training.cli --config ... --stage pilot --execute

Without --execute nothing is trained: the DAG and manifests are prepared or
reported. --execute runs a stage through the native entrypoint only when the
campaign config authorizes that stage on the available resources. A new attempt
starts from zero; an attempt cut before its completion (a Colab session that ended)
continues from its last verified episode checkpoint (SPEC-015 D-M3-14). There is no
resume flag to pass: the native entrypoint decides from the attempt's own checkpoint.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from uc3m.application.training import fresh_campaign as fc
from uc3m.application.training.integrity import verify_campaign_inputs
# Re-exported: the notebooks and tests read the pilot gate through the CLI module.
from uc3m.application.training.pilot_gate import (GATED_STAGES, PILOT_GATE_BLOCKS, PILOT_GATE_FILE,  # noqa: F401
                                                  RELATIVE_SCALE_FRACTION, gate_file,
                                                  ensure_pilot_evaluations, pilot_learning_gate,
                                                  read_pilot_gate, verify_pilot_gate, write_pilot_gate)
from uc3m.application.training.pilot_gate import last_json_line as _last_json_line

from uc3m.domain.campaigns import STAGES as CAMPAIGN_STAGES

STAGES = ('prepare',) + CAMPAIGN_STAGES


def _artifact_root(project_root: Path, config) -> Path:
    return project_root/'outputs/campaigns'/config['storage_alias']


PROCESS_TREE_PIDS = 'process_tree_pids.json'   # written by native_entrypoint.TreeMemoryPeak
SIGKILL_EXIT = -9
LAUNCH_ATTEMPTS = 2   # SPEC-015 D-M3-23: attempts per treatment in one launch (a failure gets one fresh retry)


EXIT_CHECK = 'exit_check.json'   # WP-BACK hallazgo 5: how a failed child's end was classified


def killed_from_outside(code: int, attempt_root: Path, *, dmesg=None, oom_kills=None) -> None:
    """Raise ChildKilled when the attempt was killed from outside instead of ending on its own (D-M3-21).

    Three signs, any suffices: the child itself ended by SIGKILL (the OOM killer's and an operator's
    ``kill -9``), the kernel log reports an OOM kill of a PID of the attempt's process tree (HAPPO's
    environment child dies and its trainer then exits with an error), or (WP-BACK hallazgo 5, for a runtime whose
    kernel log is not readable) the container cgroup's ``oom_kill`` counter rose while the attempt ran
    (``oom_kills = (before, after)``). The counter covers the container, so a failure during another attempt's
    OOM kill is also continued from its checkpoint: an interruption is resumed, never mistaken for a result.
    Any other end, including another signal, is the attempt's own result. Every failed end is recorded in
    ``exit_check.json`` with whether the kernel log was readable.
    """
    from uc3m.adapters.process_tree import kernel_oom_report
    from uc3m.application.training.interruption import ChildKilled
    if code == 0:
        return
    evidence = ['child ended by SIGKILL'] if code == SIGKILL_EXIT else []
    pids_path = Path(attempt_root)/PROCESS_TREE_PIDS
    try:
        pids = json.loads(pids_path.read_text(encoding='utf-8')) if pids_path.is_file() else []
    except (OSError, ValueError):
        pids = []
    report = kernel_oom_report(pids, dmesg=dmesg)
    evidence += report['lines']
    before, after = oom_kills if oom_kills is not None else (None, None)
    if before is not None and after is not None and int(after) > int(before):
        evidence.append(f'cgroup memory.events oom_kill rose from {before} to {after} while the attempt ran')
    try:
        from uc3m.application.training.fresh_policy import write_json_atomic
        write_json_atomic(Path(attempt_root)/EXIT_CHECK, {
            'exit_code': code, 'checked_at': datetime.now(timezone.utc).isoformat(),
            'dmesg_readable': report['dmesg_readable'], 'cgroup_oom_kill': [before, after],
            'killed_from_outside': bool(evidence), 'evidence': evidence})
    except OSError:
        pass
    if evidence:
        raise ChildKilled(code, evidence)


# WP-BACK hallazgo 1: the entrypoint leaves the checkpoints of a verified attempt to run_stage, which releases them
# right after completion.json (fresh_campaign.release_after_completion through ``learn.release``).
NATIVE_RELEASE_FLAGS = ('--defer-checkpoint-release',)


# SPEC-015 D-M3-36 (d) and D-M3-47: the composition root launches the pilot children under the process tree.
def run_pilot_child(project_root: Path, request: dict) -> dict:
    """One reference or evaluation in a child process started by ``process_tree.run_child`` (cancellable tree)."""
    import tempfile
    from uc3m.adapters.process_tree import run_child
    from uc3m.application.training.pilot_gate import pilot_child_command, pilot_child_value
    command, env = pilot_child_command(project_root, request)
    with tempfile.TemporaryFile(mode='w+', encoding='utf-8') as output:
        code = run_child(command, cwd=project_root, env=env, stdout=output)
        output.seek(0)
        text = output.read()
    return pilot_child_value(request, code, text)


def native_learner(project_root: Path, campaign_id: str, dataset_root: Path, *, artifacts: Path = None,
                   retaining_stages=()):
    """Adapter wiring: one child process of the native entrypoint per attempt.

    The reward reads its axis weights from UC3M_SCENARIO_CATALOG, which points to
    the catalog run_stage resolved for this treatment (the single catalog, or the
    generated, hashed catalog of a sensitivity extreme). A treatment without a
    resolved catalog is refused instead of falling back to a default table.

    SPEC-015 D-M3-19 (factura_v18): an attempt of a stage in ``retaining_stages`` keeps its last episode
    checkpoint under ``<artifacts>/retained/<attempt path>`` (synced once to Drive), so a later, larger R can
    continue it exactly instead of training it again.
    """
    def retained_target(treatment, attempt_root):
        if treatment.get('stage') not in set(retaining_stages):
            return None
        if artifacts is None:
            raise ValueError('a retaining stage needs the artifact root')
        relative = Path(attempt_root).resolve().relative_to(Path(artifacts).resolve())
        return Path(artifacts)/'retained'/relative

    def learn(treatment, attempt_root):
        scenario_catalog = treatment.get('scenario_catalog_path')
        if not scenario_catalog or not Path(scenario_catalog).is_file():
            raise PermissionError(f"{treatment['treatment_id']}: no resolved scenario catalog")
        from uc3m.application.training.fresh_policy import read_attempt
        attempt_id = read_attempt(attempt_root)['attempt_id']
        command = [sys.executable, '-B', '-m', 'uc3m.adapters.algorithms.native_entrypoint',
                   '--algorithm', treatment['algorithm'], '--campaign-id', campaign_id,
                   '--attempt-id', attempt_id, '--attempt-root', str(attempt_root),
                   '--normalizer', str(dataset_root/'normalizer.json')]
        target = retained_target(treatment, attempt_root)
        if target is not None:
            command += ['--retain-final-checkpoint', str(target)]
        command += list(NATIVE_RELEASE_FLAGS) + ['--'] + list(treatment['native_arguments'])
        env = dict(os.environ, UC3M_SCENARIO_CATALOG=str(scenario_catalog),
                   PYTHONPATH=os.pathsep.join([str(project_root), str(project_root/'CityLearn'),
                                               os.environ.get('PYTHONPATH', '')]))
        # Execution share of this parallel worker (not identity): the native entrypoint checks
        # resources against it, limits torch threads and the CUDA memory fraction.
        for name, value in _execution_env(treatment.get('execution') or {}).items():
            env[name] = value
        # The attempt is a cancellable process tree (SPEC-003 FR-003.5): it ends with this CLI,
        # and a cancelled attempt raises instead of being recorded as an ordinary exit.
        from uc3m.adapters.process_tree import cgroup_oom_kill_count, run_child
        # A resumed attempt appends to its log: the lines of the session that was cut stay readable.
        before = cgroup_oom_kill_count()
        with (Path(attempt_root)/'child.log').open('a', encoding='utf-8') as log:
            code = run_child(command, cwd=project_root, env=env, stdout=log, stderr=subprocess.STDOUT)
        killed_from_outside(code, attempt_root, oom_kills=(before, cgroup_oom_kill_count()))
        evidence = Path(attempt_root)/'learning_evidence.json'
        try:
            return json.loads(evidence.read_text(encoding='utf-8')) if evidence.is_file() else None
        except (OSError, ValueError):
            # A truncated file (full disk, a cut write) is missing evidence, never an exception that
            # escapes the treatment (D-M3-23): the attempt is recorded as evidence_not_persisted.
            return None

    def release(treatment, attempt_root):
        from uc3m.application.training.checkpoint_release import release_checkpoints
        return release_checkpoints(attempt_root, retained_target(treatment, attempt_root))

    def check_cancelled():
        from uc3m.adapters.process_tree import ChildCancelled, is_cancelled
        if is_cancelled():
            raise ChildCancelled('launches are cancelled')

    from uc3m.adapters.process_tree import wait_cancelled
    learn.release, learn.check_cancelled, learn.wait_cancelled = release, check_cancelled, wait_cancelled
    return learn


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--stage', choices=STAGES + ('campaign',), required=True,
                        help="'campaign' (SPEC-018 D-18.29): every algorithm runs its own chain of stages, sharing "
                             'the device; the final comparison is left to the pipeline')
    parser.add_argument('--algorithm', action='append', default=None,
                        help='SPEC-018 D-18.29: run only this algorithm (repeatable)')
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--owner-authorized', metavar='DECISION', default=None,
                        help='reference to the written decision of the owner that authorizes this stage (date and '
                             'where it is written); recorded in the artifacts. The YAML is a hashed input of the '
                             'campaign, so editing authorized_stages would change its identity')
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[3]
    config = fc.load_campaign_config(args.config, root)
    artifacts = _artifact_root(root, config)
    manifest_path = artifacts/'campaign_manifest.json'
    if not manifest_path.is_file():
        fc.prepare_campaign(args.config, root, artifact_root=artifacts)
    else:
        # A prepared campaign keeps its identity only while its inputs are unchanged;
        # a changed YAML, dataset or source needs a new campaign, never the old manifest.
        verified = verify_campaign_inputs(manifest_path, root)
        if not verified.accepted:
            print(json.dumps({'status': 'campaign_inputs_changed', 'manifest': str(manifest_path),
                              'reasons': list(verified.reasons),
                              'action': 'prepare a new campaign identity; the prepared one is not reused'}))
            return 2
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    measured = with_system_reserve(_measured_resources(), config)
    if args.stage == 'prepare' or not args.execute:
        # Nothing is frozen here: the plan shows what a launch on this hardware would use.
        plan = {stage: _stage_budget(manifest, artifacts, config, measured, stage, freeze=False)
                for stage in manifest['stages']}
        stage = None if args.stage == 'prepare' else manifest['stages'][args.stage]
        print(json.dumps({'status': 'prepared_not_executed', 'manifest': str(manifest_path),
                          'budget': manifest['budget'], 'stage': stage,
                          'training_phases': manifest['training_phases'], 'measured_resources': measured,
                          'phase_plan': {name: entry['phases'] for name, entry in plan.items()},
                          'pool_plan': {name: entry['pool'] for name, entry in plan.items()},
                          'buffer_plan': {name: {'buffers': entry['buffers'], 'adjustments': entry['adjustments']}
                                          for name, entry in plan.items()}}))
        return 0
    context = {'root': root, 'config': config, 'config_path': args.config, 'artifacts': artifacts,
               'manifest_path': manifest_path, 'measured': measured}
    if args.stage == 'campaign':
        from uc3m.adapters.process_tree import cancellation_scope
        from uc3m.application.training.chains import run_campaign
        return run_campaign(context, args.owner_authorized, algorithms=args.algorithm,
                            cancellation=cancellation_scope)
    return execute_stage(context, args.stage, args.owner_authorized, algorithms=args.algorithm)


def execute_stage(context, stage, owner_authorized=None, *, algorithms=None, shared=None, in_scope=True):
    """Launch ``stage`` (all of it, or SPEC-018 D-18.29 one chain's ``algorithms``); the CLI exit code.

    ``context`` holds root, config, config_path, artifacts, manifest_path and measured. ``shared`` is the
    phases.SharedPool every chain of the campaign uses; ``in_scope`` False when the caller (the chains of
    ``chains.run_campaign``) already holds the cancellation scope of the main thread.
    """
    import contextlib
    root, config, config_path = context['root'], context['config'], context['config_path']
    artifacts, manifest_path, measured = context['artifacts'], context['manifest_path'], context['measured']
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    known = {str(name).lower(): str(name) for name in config['algorithms']}
    unknown = [str(a) for a in (algorithms or []) if str(a).lower() not in known]
    if unknown:
        print(json.dumps({'status': 'unknown_algorithm', 'stage': stage, 'algorithms': unknown,
                          'known': sorted(known.values())}))
        return 2
    # SPEC-018 D-18.29: the chain's algorithms spelled as the campaign declares them.
    scope = None if algorithms is None else sorted({known[str(a).lower()] for a in algorithms})
    if stage in GATED_STAGES:
        # Owner 2026-12-04 (SPEC-015 D-M3-24): no tuning stage trains until the pilot's learning gate passed.
        # M3 (audit 2026-12-04): the gate must still bind this campaign and the trusted pilot attempts it judged.
        # SPEC-015 D-M3-36 (c): the CLI verifies the bound gate before the tuning stages.
        # SPEC-018 D-18.29: a chain checks only its own algorithm's gate.
        for name in (scope or [None]):
            passed, reason = verify_pilot_gate(artifacts, manifest, name)
            if not passed:
                print(json.dumps({'status': 'pilot_gate_not_passed', 'stage': stage, 'algorithm': name,
                                  'gate': str(artifacts/'stages'/gate_file(name)), 'reason': reason,
                                  'action': PILOT_GATE_ACTION}))
                return 3
    if stage in STOP_RULE_STAGES:
        # SPEC-015 D-M3-60 writes the rule at the freeze (pipeline.freeze_hpo); SPEC-015 D-M3-68 (owner 2026-12-08:
        # «quiero que nada la detenga») makes it informative: confirm and sensitivity need the HPO frozen (the rule
        # decided), not passed.
        passed, reason = stop_rule_passed(artifacts, algorithms=scope)
        if not passed:
            print(json.dumps({'status': 'stop_rule_not_passed', 'stage': stage, 'reason': reason,
                              'action': 'freeze the HPO first: it writes stages/stop_rule_before_confirm.json '
                                        '(SPEC-015 D-M3-60, informative since D-M3-68)'}))
            return 4
    decision = (owner_authorized or '').strip()
    authorized = bool(decision) or stage in config['resource_authorization'].get('authorized_stages', [])
    if decision:
        _record_owner_authorization(artifacts, stage, decision)
    plan = fc.promotion_stage(manifest)
    promoted = (fc.load_hpo_promotion(artifacts, manifest) if manifest.get('hpo_promotion') else {})
    unpromoted = (sorted(name for name in scope if name.lower() not in {str(k).lower() for k in promoted})
                  if scope is not None
                  else ([] if manifest.get('hpo_promotion') else None))
    if authorized and plan is not None and plan[0] == stage and unpromoted != []:
        # factura_v16: the screening stage is evaluated on validation and its best candidates promoted
        # before the promoted stage trains (successive halving); a refusal stops here with its reason.
        # WP-BACK hallazgo 4: inside the cancellation scope, with workers bounded by the declared RAM, and any
        # error of the evaluation pool is a refusal with its reason instead of a traceback.
        from concurrent.futures.process import BrokenProcessPool
        from uc3m.adapters.process_tree import cancellation_scope as promotion_scope
        from uc3m.application import pipeline
        try:
            with (promotion_scope() if in_scope else contextlib.nullcontext()), \
                    _evaluation_slots(shared, scope, measured) as workers:
                promotion = pipeline.promote_hpo(manifest_path, config_path, root, workers=workers,
                                                 algorithms=unpromoted)
        except KeyboardInterrupt as stopped:
            print(json.dumps({'status': 'cancelled', 'stage': stage, 'reason': str(stopped),
                              'action': 'relaunch the stage: the promotion is evaluated again'}))
            return 130
        except (BrokenProcessPool, OSError, ValueError, KeyError, PermissionError) as exc:
            print(json.dumps({'status': 'promotion_refused', 'stage': stage,
                              'reason': f'{type(exc).__name__}: {exc}'}, default=str))
            return 2
        print(json.dumps({'promotion': promotion}, default=str))
        if promotion.get('status') != 'ok':
            print(json.dumps({'status': 'promotion_refused', 'stage': stage, 'promotion': promotion,
                              'reason': promotion.get('reason')}, default=str))
            return 2
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    # Buffers are frozen only for a launch the campaign authorizes on these resources.
    budget = _stage_budget(manifest, artifacts, config, measured, stage, freeze=authorized, algorithms=scope)
    pool = budget['pool'] if shared is None else dict(budget['pool'], shared=shared, chain='+'.join(scope or ['all']))
    learner = native_learner(root, config['campaign_id'], root/config['dataset_root'], artifacts=artifacts,
                             retaining_stages=[name for name, entry in config['stages'].items()
                                               if entry.get('retain_final_checkpoint')])
    from uc3m.adapters.process_tree import cancellation_scope
    try:
        # An interrupt or termination ends every training child first, so the stage stops at once
        # instead of waiting on workers blocked on children; no replacement attempt starts.
        with (cancellation_scope() if in_scope else contextlib.nullcontext()):
            # D-M3-23: a failed attempt gets one fresh retry in the same launch, so a transient failure
            # does not stop the chained stages until someone relaunches by hand.
            result = fc.run_stage(manifest_path, stage, learner, root, authorized=authorized,
                                  max_attempts=LAUNCH_ATTEMPTS,
                                  workers=[phase['workers'] for phase in budget['phases']],
                                  execution=budget['execution'], pool=pool, algorithms=scope)
    except PermissionError as refused:
        print(json.dumps({'status': 'not_authorized', 'stage': stage, 'reason': str(refused)}))
        return 2
    except KeyboardInterrupt as stopped:
        print(json.dumps({'status': 'cancelled', 'stage': stage, 'reason': str(stopped),
                          'action': 'relaunch the stage: verified attempts are reused, a cut attempt continues '
                                    'from its last verified episode checkpoint (SPEC-015 D-M3-14), the rest start '
                                    'from zero'}))
        return 130
    print(json.dumps({**{key: result[key] for key in ('stage', 'planned_treatments', 'completed_treatments',
                                                       'settled_treatments', 'failed_attempts', 'phases',
                                                       'stopped_at_phase', 'status', 'budget_sha256')},
                      'artifacts': str(artifacts),
                      'phase_plan': budget['phases'], 'adjustments': budget['adjustments']}))
    if stage == 'pilot' and result['status'] == 'training_complete':
        # SPEC-015 D-M3-24 (factura_v21): the factura_v20 screen ran 7 years per attempt that did not learn. The
        # chain goes on only when every algorithm's pilot improves its mean reward from the first episode.
        # SPEC-015 D-M3-24, robust gate of the owner (2026-12-04): uc3m.application.training.pilot_gate.
        try:
            from uc3m.adapters.process_tree import cancellation_scope
            with (cancellation_scope() if in_scope else contextlib.nullcontext()), \
                    _evaluation_slots(shared, scope, measured) as workers:
                # SPEC-015 D-M3-54: the references and evaluations run in parallel, bounded as the promotion.
                ensure_pilot_evaluations(artifacts, root, manifest, run=run_pilot_child, workers=workers,
                                         algorithms=scope)
        except KeyboardInterrupt as stopped:
            print(json.dumps({'status': 'cancelled', 'stage': stage, 'reason': str(stopped)}))
            return 130
        except (OSError, ValueError, KeyError, PermissionError, RuntimeError) as exc:
            # The gate then fails closed (no_control_reference_unavailable / final_evaluation_unavailable).
            print(json.dumps({'pilot_evaluation_error': f'{type(exc).__name__}: {exc}'}))
        warmup = {name: int(row.get('uncounted_warmup_episodes') or 0)
                  for name, row in config['_algorithm_config']['algorithms'].items()}
        if scope is None:
            gate = pilot_learning_gate(artifacts, config['algorithms'], warmup=warmup, manifest=manifest)
            write_pilot_gate(artifacts, gate)
        else:
            # SPEC-018 D-18.29: each chain decides its own gate, bound to its own attempts.
            for name in scope:
                gate = pilot_learning_gate(artifacts, [name], warmup=warmup, manifest=manifest)
                write_pilot_gate(artifacts, gate, name)
        print(json.dumps({'pilot_learning_gate': gate, 'stage': stage, 'artifacts': str(artifacts)}))
        # SPEC-015 D-M3-67: the pilot gate is informative; the campaign goes on whatever its result
        if not gate['passed'] and PILOT_GATE_BLOCKS:
            return 3
    # D-M3-23: a tuning stage whose remaining treatments were settled as infeasible is done; the chain goes on.
    return 0 if result['status'] in ('training_complete', 'training_settled') else 1


STOP_RULE_STAGES = ('confirm', 'sensitivity')
# SPEC-015 D-M3-68 (owner 2026-12-08: «sí, quiero que nada la detenga»): the rule of D-M3-60 is recorded and shown,
# never a stop; a frozen HPO (the rule decided, passed or not) lets confirm and sensitivity train.
STOP_RULE_BLOCKS = False


def stop_rule_passed(artifacts: Path, algorithms=None):
    """SPEC-015 D-M3-60/D-M3-68: (True, '') if stages/stop_rule_before_confirm.json exists and records a decision
    ("passed" true or, with STOP_RULE_BLOCKS False, false too); (False, reason) if missing or unreadable."""
    from uc3m.application.pipeline import STOP_RULE_FILE
    path = Path(artifacts)/'stages'/STOP_RULE_FILE
    try:
        rule = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return False, f'missing {path}: freeze the HPO first (it writes the rule)'
    except (OSError, ValueError) as exc:
        return False, f'{path} unreadable ({type(exc).__name__})'
    if not isinstance(rule, dict) or not isinstance(rule.get('passed'), bool):
        return False, f'{path} records no decision of the rule'
    if STOP_RULE_BLOCKS and rule['passed'] is not True:
        return False, f'{path} does not say "passed": true'
    # SPEC-018 D-18.29: a chain needs its own algorithm's decision, written when its own freeze is published.
    decided = {str(name).lower() for name in (rule.get('algorithms') or {})}
    missing = [name for name in (algorithms or []) if str(name).lower() not in decided]
    if missing:
        return False, f'{path} records no decision of {missing}: freeze their HPO first'
    return True, ''


def _evaluation_slots(shared, scope, measured):
    """Evaluation workers of a promotion or pilot evaluation; inside the shared pool they hold its RAM and CPUs."""
    import contextlib
    wanted = promotion_workers(measured)
    if shared is None:
        return contextlib.nullcontext(wanted)
    from uc3m.application.training.phases import RAM_FLOOR_GIB
    return shared.held('+'.join(scope or ['all']), slots=wanted, ram_gib_each=float(RAM_FLOOR_GIB))


PILOT_GATE_ACTION = (
    'if stages/pilot_learning_gate.json is missing or stale, relaunch --stage pilot --execute: the verified pilot '
    'attempts are reused and the gate is recomputed and rebound to them. If it was decided and did not pass, read '
    'its reasons: the pilot did not show learning under the declared rule (SPEC-015 D-M3-24(6)) and relaunching '
    'reuses the same attempts, so it cannot pass; the owner decides on the algorithms or the configuration and a '
    'new campaign identity')


def promotion_workers(measured) -> int:
    """Evaluation workers of the HPO promotion: the CPUs, bounded by the stage RAM at RAM_FLOOR_GIB each (hallazgo 4).

    Each worker builds a CityLearn environment and loads a policy; RAM_FLOOR_GIB (SPEC-015 D-M3-27, the declared
    reservation floor of any attempt) is the RAM reserved per worker. The measured RAM is already net of the
    system reserve (with_system_reserve); without a measurement a single worker runs.
    """
    from uc3m.application.training.phases import RAM_FLOOR_GIB
    cpus = max(1, int(measured.get('cpu_count') or 1))
    ram = measured.get('ram_gib')
    if ram is None:
        return 1
    return max(1, min(cpus, int(float(ram)//float(RAM_FLOOR_GIB))))


def with_system_reserve(measured, config):
    """RAM the stage may reserve: the measured available RAM minus the campaign's system reserve (D-M3-21).

    factura_v18 packed attempts up to the RAM measured as available, leaving the Colab VM (kernel, Jupyter,
    the Drive copy) nothing beyond it; the reserve is declared in configs/experiments/iquitos.yaml.
    """
    reserve = float((config.get('resource_authorization') or {}).get('system_ram_reserve_gib') or 0)
    ram = measured.get('ram_gib')
    if ram is None or reserve <= 0:
        return measured
    return dict(measured, ram_gib=max(0.0, float(ram) - reserve), ram_available_gib=float(ram),
                system_ram_reserve_gib=reserve)


def _measured_resources():
    """Measured RAM/VRAM (native entrypoint) plus the CPUs this process may use.

    Measured in a child that ends: a CUDA context held here for the whole stage would take VRAM from the trainers,
    and a heavy attempt may fit its GPU with little to spare.
    """
    measured = _probe_resources()
    affinity = getattr(os, 'sched_getaffinity', None)
    measured['cpu_count'] = len(affinity(0)) if affinity else (os.cpu_count() or 1)
    return measured


PROBE_TIMEOUT_SECONDS = 120   # WP-BACK hallazgo 11: a hung CUDA initialization never blocks the launch


def _probe_resources():
    code = ('import json; from uc3m.adapters.algorithms.native_entrypoint import measure_runtime_resources as m; '
            'print(json.dumps(m()))')
    root = Path(__file__).resolve().parents[3]
    try:
        done = subprocess.run([sys.executable, '-c', code], cwd=root, capture_output=True, text=True,
                              timeout=PROBE_TIMEOUT_SECONDS,
                              env=dict(os.environ, PYTHONPATH=os.pathsep.join([str(root),
                                                                               os.environ.get('PYTHONPATH', '')])))
    except subprocess.TimeoutExpired:
        return {'ram_gib': None, 'vram_gib': None,
                'torch_import_error': f'resource_probe_timeout after {PROBE_TIMEOUT_SECONDS} s'}
    except OSError as exc:
        return {'ram_gib': None, 'vram_gib': None, 'torch_import_error': f'resource_probe_failed: {exc}'}
    value = _last_json_line(done.stdout) if done.returncode == 0 else None
    if value is None:
        return {'ram_gib': None, 'vram_gib': None, 'torch_import_error': done.stderr[-500:] or 'resource_probe_failed'}
    return value


EXECUTION_ENV = {'torch_threads': 'UC3M_TORCH_THREADS', 'cuda_memory_fraction': 'UC3M_CUDA_MEMORY_FRACTION',
                 'worker_ram_gib': 'UC3M_WORKER_RAM_GIB', 'worker_vram_gib': 'UC3M_WORKER_VRAM_GIB'}


def _execution_env(execution):
    return {EXECUTION_ENV[key]: str(value) for key, value in execution.items()
            if key in EXECUTION_ENV and value is not None}


def _buffer_rules(config):
    """phase_buffer of native.yaml with the native value and flag of that fixed buffer."""
    rules = {}
    for name, row in config['_algorithm_config']['algorithms'].items():
        rule = row.get('phase_buffer')
        if rule:
            key = rule['key']
            rules[name] = {'key': key, 'flag': row['fixed_flags'][key], 'native': int(row['fixed'][key]),
                           'ram_gib_per_unit': float(rule['ram_gib_per_unit']),
                           'base_ram_gib': float(rule['base_ram_gib']), 'min_value': int(rule['min_value'])}
    return rules


def _record_owner_authorization(artifacts: Path, stage: str, decision: str) -> None:
    """One line per authorized launch of a stage, outside the campaign identity (never a hashed input)."""
    path = artifacts/'stages'/'owner_authorizations.jsonl'
    path.parent.mkdir(parents=True, exist_ok=True)
    with _BUDGET_LOCK, open(path, 'a', encoding='utf-8') as stream:   # SPEC-018 D-18.29: one chain writes at a time
        stream.write(json.dumps({'stage': stage, 'authorized_at': datetime.now(timezone.utc).isoformat(),
                                 'decision': decision, 'via': '--owner-authorized'}) + '\n')


_BUDGET_LOCK = __import__('threading').RLock()   # SPEC-018 D-18.29: the chains freeze one stage budget in turn


def _stage_budget(manifest, artifacts: Path, config, measured, stage, *, buffer_rules=None, freeze=True,
                  algorithms=None):
    """The budget of ``stage`` (``_stage_budget_unlocked``), computed and frozen by one chain at a time."""
    with _BUDGET_LOCK:
        return _stage_budget_unlocked(manifest, artifacts, config, measured, stage, buffer_rules=buffer_rules,
                                      freeze=freeze, algorithms=algorithms)


def _stage_budget_unlocked(manifest, artifacts: Path, config, measured, stage, *, buffer_rules=None, freeze=True,
                           algorithms=None):
    """Workers, shares, buffers, the stage pool and execution parameters of ``stage``.

    SPEC-018 D-18.29: with ``algorithms`` (one chain) only their treatments size the budget and only their buffers
    are frozen, the first time each of them launches the stage; the buffers already frozen are kept.

    Buffers are sized to the parallel share once and frozen in stages/<stage>_budget.json
    (never changed afterwards, per algorithm the first time its phase gets a worker); a
    relaunch only refits how many workers fit those frozen buffers on the measured hardware.
    Owner decision 2026-11-29: every phase shares one ``pool`` (each algorithm's reservation,
    the measured capacity and the stage concurrency); the execution of each algorithm is its
    ceiling beside any other attempt of the stage (phases.pool_execution).
    """
    from uc3m.application.training import fresh_policy
    from uc3m.application.training.phases import (group_by_phase, phase_budget, pool_execution,
                                                  requirement_for_run, worker_limit)
    rules = _buffer_rules(config) if buffer_rules is None else dict(buffer_rules)
    catalog = config['_algorithm_config']['algorithms']   # the parameter ``algorithms`` is the chain's scope
    rows = json.loads((artifacts/manifest['stages'][stage]['path']).read_text(encoding='utf-8'))['treatments']
    if manifest.get('hpo_promotion') and any('hpo_promotion' in row['requires'] for row in rows):
        # factura_v16: once promoted, the stage trains only the promoted candidates.
        rows = fc.promoted_rows(rows, fc.load_hpo_promotion(artifacts, manifest))
    scope = None if algorithms is None else {str(a) for a in algorithms}
    if scope is not None:
        rows = [row for row in rows if row['algorithm'] in scope]
    # factura_v16: each algorithm reserves what an attempt of this stage needs (its longest attempt).
    episodes = {}
    for row in rows:
        episodes[row['algorithm']] = max(episodes.get(row['algorithm'], 0), int(row['episodes']))
    requirements = {name: requirement_for_run(row.get('runtime_requirements'), episodes.get(name))
                    for name, row in catalog.items()}
    # SPEC-015 D-M3-21: after the pilot, each algorithm reserves at least its pilot's measured peak (whole
    # process tree) grown to this stage's episodes, x 1.10; the declared figure stays as the floor.
    ram_floors = pilot_ram_floors(artifacts, catalog, episodes) if stage != 'pilot' else {}
    for name, floor in ram_floors.items():
        if name in requirements and float(requirements[name].get('min_ram_gib') or 0) < floor['ram_gib']:
            requirements[name] = dict(requirements[name], min_ram_gib=floor['ram_gib'])
    frozen_path = artifacts/'stages'/f'{stage}_budget.json'
    frozen = json.loads(frozen_path.read_text(encoding='utf-8')).get('buffers', {}) if frozen_path.is_file() else {}
    effective_rules = {name: (dict(rule, native=frozen[name]['effective'], min_value=frozen[name]['effective'])
                              if name in frozen else rule) for name, rule in rules.items()}
    steps = max((int(row['episode_time_steps']) for row in rows), default=0)
    phases, buffers, execution = [], dict(frozen), {}
    for group in group_by_phase(rows, manifest['training_phases']):
        names = tuple(a for a in group['algorithms'] if scope is None or a in scope)
        if not names:
            continue
        treatments = len(group['treatments'])
        budget = phase_budget(names, measured, requirements, effective_rules,
                              episode_time_steps=steps, treatments=treatments)
        phases.append({'algorithms': list(names), 'treatments': treatments,
                       'episode_time_steps': steps, 'workers': budget['workers'] if treatments else 0,
                       'reasons': budget['reasons'], 'bounds': budget['bounds'], 'share': budget['share'],
                       'reservations': budget['reservations'], 'capacity': budget['capacity']})
        for name, entry in budget['algorithms'].items():
            if entry['buffer'] is not None and name not in buffers:
                buffers[name] = {**entry['buffer'], 'native': rules[name]['native'],
                                 'reduced': entry['buffer']['effective'] < rules[name]['native']}
            # A phase outside the pool (an earlier phase does not fit) keeps its own figures for the plan.
            execution[name] = {key: entry[key] for key in ('torch_threads', 'cuda_memory_fraction',
                                                             'worker_ram_gib', 'worker_vram_gib')}
    # One pool for the stage: the algorithms of the phases that fit, packed by their own reservations.
    admitted = []
    for phase in phases:
        if phase['treatments'] and phase['workers'] < 1:
            break
        admitted.append(phase)
    reservations = {name: {k: v for k, v in res.items() if k != 'cpu_count'}
                    for phase in admitted for name, res in phase['reservations'].items()}
    counts = {}
    for row in rows:
        counts[row['algorithm']] = counts.get(row['algorithm'], 0) + 1
    capacity = phases[0]['capacity'] if phases else {}
    names = [name for phase in admitted for name in phase['algorithms']]
    limit = worker_limit(names, {name: requirements.get(name) or {} for name in names}, measured,
                         episode_time_steps=steps) if names else {'workers': 0}
    pool_workers = min(int(limit['workers']), sum(counts.get(name, 0) for name in names))
    per_algorithm = pool_execution(reservations, capacity, counts, workers=pool_workers) if reservations else {}
    pool = {'workers': pool_workers, 'capacity': dict(capacity),
            'reservations': {name: {**reservations[name], 'cpu_count': per_algorithm[name]['cpu_count']}
                             for name in reservations}}
    for name, entry in per_algorithm.items():
        # Each attempt is held to its own ceiling in the pool (owner 2026-11-29), not an equal share.
        execution[name] = {key: entry[key] for key in ('torch_threads', 'cuda_memory_fraction',
                                                         'worker_ram_gib', 'worker_vram_gib')}
    if freeze and buffers != frozen:
        fresh_policy.write_json_atomic(frozen_path, {'stage': stage, 'buffers': buffers,
                                                     'frozen_with_measured': dict(measured)})
    adjustments = [{'algorithm': name, 'key': b['key'], 'native': b['native'], 'effective': b['effective']}
                   for name, b in sorted(buffers.items()) if b.get('reduced')]
    return {'phases': phases, 'buffers': buffers, 'adjustments': adjustments, 'execution': execution,
            'pool': pool, 'ram_floors': ram_floors}


PILOT_RAM_MARGIN = 1.10   # SPEC-015 D-M3-16: a reservation is the measured peak x 1.10, rounded up


def pilot_ram_floors(artifacts: Path, algorithms, stage_episodes) -> dict:
    """RAM (GiB) each algorithm must reserve after the pilot, from the campaign's own verified pilot (D-M3-21).

    ceil(1.10 x (peak + growth x (stage episodes - pilot episodes))): ``peak`` is the attempt's ram_peak_gib
    (its whole process tree since D-M3-20) and ``growth`` the declared ``ram_growth_gib_per_episode`` of an
    algorithm whose replay grows with the episodes (MAAC). factura_v18 reserved figures measured on the
    process alone; HAPPO's environment child was not in them.
    """
    import math
    pilot = Path(artifacts)/'pilot'
    floors = {}
    if not pilot.is_dir():
        return floors
    for completion in sorted(pilot.glob('*/*/seed_*/try_*/completion.json')):
        attempt = completion.parent
        if not attempt.name[4:].isdigit():   # a Drive-sync staging copy is not an attempt (D-M3-22)
            continue
        try:
            decision = json.loads(completion.read_text(encoding='utf-8'))
            evidence = json.loads((attempt/'learning_evidence.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        algorithm = attempt.relative_to(pilot).parts[0].upper()
        peak = evidence.get('ram_peak_gib')
        if decision.get('training_complete') is not True or peak is None or algorithm not in algorithms:
            continue
        growth = float(algorithms[algorithm].get('ram_growth_gib_per_episode') or 0)
        target = stage_episodes.get(algorithm)
        done = int(evidence.get('completed_episodes') or 0)
        extra = growth*max(0, int(target) - done) if target else 0.0
        need = math.ceil(PILOT_RAM_MARGIN*(float(peak) + extra))
        if need > floors.get(algorithm, {}).get('ram_gib', 0):
            floors[algorithm] = {'ram_gib': need, 'pilot_peak_gib': float(peak), 'pilot_episodes': done,
                                 'growth_gib_per_episode': growth, 'stage_episodes': target,
                                 'source': attempt.relative_to(Path(artifacts)).as_posix()}
    return floors


if __name__ == '__main__':
    raise SystemExit(main())
