"""Independent chains of a campaign: each MADRL runs every stage on its own (SPEC-018 D-18.29).

Owner, 13 December 2026: «el entrenamiento de toda la campaña de cada MADRL ... no debe esperar ninguno» and «ya
podríamos tener un modelo completo con toda la campaña y evaluar luego el que sigue y al final una comparación o la
selección del mejor». ``factura_v28`` ran the stages one after the other for the three algorithms together: MAAC
finished its 24 screening attempts and stayed idle for hours while MATD3 held the device and HAPPO had no turn.

Here every algorithm has its own thread that runs pilot -> hpo_screen -> hpo (with its own promotion) -> its own
evaluation on validation_2024 and freeze -> confirm -> sensitivity -> its own frozen evaluation of confirm and
sensitivity on validation_2024. Every launch is ``cli.execute_stage`` scoped to that algorithm, so the stage rules
(pilot gate, promotion, stop rule, budget, D-M3-14 resume, D-M3-23 retries) are the same code as a stage launch.
The chains share one ``phases.SharedPool``: one ledger of the measured RAM and VRAM; every chain keeps a minimum of
attempts running and, above it, the chain with the most pending work enters first (SPEC-018 D-18.39). Every chain is
announced to the pool before any starts, so one that asks late finds the room of its minimum (SPEC-018 D-18.42).

The cross-algorithm comparison (analysis, selection on validation_2024, then test_2025) is not here: it needs the
three models and stays in the pipeline commands the notebook runs after this command returns (FR-005.6).
"""
from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, Mapping, Optional, Sequence

CHAIN_STAGES = ('pilot', 'hpo_screen', 'hpo', 'confirm', 'sensitivity')
FROZEN_STAGES = ('confirm', 'sensitivity')   # train with the algorithm's configuration_freezes entry (D-M3-12)
VALIDATION_SPLIT = 'validation_2024'
CHAINS_FILE = 'chains_result.json'   # stages/chains_result.json: where each chain is, for the monitor


def owner_decisions(owner_authorized: Optional[str]) -> Dict[str, str]:
    """The owner's decision per stage: a JSON object {stage: decision} or one decision for every stage."""
    text = (owner_authorized or '').strip()
    if not text:
        return {}
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    if isinstance(parsed, dict):
        unknown = sorted(set(parsed) - set(CHAIN_STAGES))
        if unknown:
            raise ValueError(f'owner decisions for unknown stages: {unknown}')
        return {str(stage): str(decision) for stage, decision in parsed.items() if str(decision).strip()}
    return {stage: text for stage in CHAIN_STAGES}


class ChainBoard:
    """Where each chain is; written to stages/chains_result.json after every change (outside the identity)."""

    def __init__(self, artifacts: Path, algorithms: Sequence[str]):
        self.path = Path(artifacts)/'stages'/CHAINS_FILE
        self._lock = threading.Lock()
        self.chains = {name: {'algorithm': name, 'state': 'pending', 'stage': None, 'done': [], 'code': None,
                              'reason': None, 'updated_at': None} for name in algorithms}

    def update(self, algorithm: str, **fields) -> None:
        from uc3m.application.training.persistence import write_json_atomic
        with self._lock:
            entry = self.chains[algorithm]
            entry.update(fields, updated_at=datetime.now(timezone.utc).isoformat())
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_json_atomic(self.path, {'decision': 'SPEC-018 D-18.29', 'chains': self.chains})

    def snapshot(self) -> Dict[str, dict]:
        with self._lock:
            return json.loads(json.dumps(self.chains))


def _frozen_algorithms(artifacts: Path, manifest_path: Path) -> set:
    from uc3m.application.training import fresh_campaign as fc
    manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    if not manifest.get('configuration_freezes'):
        return set()
    return {str(name).lower() for name in fc.load_configuration_freezes(artifacts, manifest)}


def _evaluate(context, stage: str, algorithm: str, shared, measured) -> Dict[str, object]:
    """Frozen evaluation of ``algorithm``'s attempts of ``stage`` on validation_2024; existing ones are kept."""
    from uc3m.application import pipeline
    from uc3m.application.training.cli import _evaluation_slots
    with _evaluation_slots(shared, [algorithm], measured) as workers:
        return pipeline.evaluate_stage(context['manifest_path'], project_root=context['root'], stage=stage,
                                       split=VALIDATION_SPLIT, workers=workers, algorithms=[algorithm])


def _stop_rule_algorithms(artifacts: Path) -> set:
    from uc3m.application.pipeline import STOP_RULE_FILE
    try:
        rule = json.loads((Path(artifacts)/'stages'/STOP_RULE_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return {str(name).lower() for name in ((rule.get('algorithms') or {}) if isinstance(rule, dict) else {})}


def ensure_frozen(context, algorithm: str, shared) -> Optional[str]:
    """None once ``algorithm`` has its configuration frozen on validation_2024 and its stop rule decided."""
    from uc3m.application import pipeline
    from uc3m.application.training import fresh_campaign as fc
    if algorithm.lower() in _frozen_algorithms(context['artifacts'], context['manifest_path']):
        if algorithm.lower() not in _stop_rule_algorithms(context['artifacts']):
            # A freeze published without its rule (a cut between the two) gets the rule from the same freeze.
            with fc._PUBLICATION_LOCK:
                manifest = json.loads(Path(context['manifest_path']).read_text(encoding='utf-8'))
                freezes = fc.load_configuration_freezes(context['artifacts'], manifest)
                chosen = [f for name, f in freezes.items() if name.lower() == algorithm.lower()]
                pipeline.stop_rule_before_confirm(context['manifest_path'], chosen)
        return None
    evaluated = _evaluate(context, 'hpo', algorithm, shared, context['measured'])
    if evaluated.get('failed'):
        return f"hpo evaluation on {VALIDATION_SPLIT} failed for {evaluated['failed']}"
    frozen = pipeline.freeze_hpo(context['manifest_path'], context['config_path'], context['root'],
                                 algorithms=[algorithm])
    if frozen.get('status') != 'ok':
        return f"freeze refused: {frozen.get('reason') or frozen}"
    return None


def run_chain(context, algorithm: str, decisions: Mapping[str, str], shared, board: ChainBoard, *,
              execute: Callable = None, cancelled: threading.Event = None) -> int:
    """Every stage of ``algorithm``, then its own frozen evaluations; the exit code of the first stage that fails."""
    if execute is None:
        from uc3m.application.training.cli import execute_stage as execute
    done = []
    for stage in CHAIN_STAGES:
        if cancelled is not None and cancelled.is_set():
            board.update(algorithm, state='cancelled', stage=stage)
            return 130
        board.update(algorithm, state='running', stage=stage)
        if stage in FROZEN_STAGES:
            refused = ensure_frozen(context, algorithm, shared)
            if cancelled is not None and cancelled.is_set():
                board.update(algorithm, state='cancelled', stage=stage)
                return 130
            if refused:
                board.update(algorithm, state='stopped', code=2, reason=refused)
                return 2
        code = execute(context, stage, decisions.get(stage), algorithms=[algorithm], shared=shared,
                       in_scope=False)
        if code != 0:
            board.update(algorithm, state='stopped', code=code, reason=f'{stage} exited with {code}')
            return code
        done.append(stage)
        board.update(algorithm, done=list(done))
    # The model of this algorithm is complete: evaluate it now, the comparison waits for the others.
    board.update(algorithm, state='evaluating', stage='validation')
    for stage in FROZEN_STAGES:
        if cancelled is not None and cancelled.is_set():
            board.update(algorithm, state='cancelled', stage='validation')
            return 130
        evaluated = _evaluate(context, stage, algorithm, shared, context['measured'])
        if evaluated.get('failed'):
            board.update(algorithm, state='stopped', code=1,
                         reason=f"{stage} evaluation on {VALIDATION_SPLIT} failed for {evaluated['failed']}")
            return 1
    board.update(algorithm, state='complete', stage=None, code=0)
    return 0


def shared_pool(context):
    """The pool every chain shares: the measured capacity (net of the system reserve), one attempt per CPU."""
    from uc3m.application.training.phases import SharedPool
    measured = context['measured']
    capacity = {'ram_gib': None if measured.get('ram_gib') is None else float(measured['ram_gib']),
                'vram_gib': None if measured.get('vram_gib') is None else float(measured['vram_gib']),
                'cpu_count': int(measured.get('cpu_count') or 0)}
    if measured.get('vram_total_gib') is not None:
        capacity['vram_total_gib'] = float(measured['vram_total_gib'])

    def disk_free_gib():       # SPEC-018 D-18.35: the disk of the artifacts, measured at every admission
        import shutil
        return shutil.disk_usage(context['artifacts']).free/2**30
    return SharedPool(capacity, limit=int(measured.get('cpu_count') or 0), disk_free_gib=disk_free_gib)


def chain_needs(context, names: Sequence[str]) -> Dict[str, Dict[str, float]]:
    """RAM and VRAM one attempt of each algorithm reserves in the last stage, as ``cli`` sizes its budget (D-18.42).

    The declared requirement, raised to the peak measured in the campaign's own pilot. It only sizes the room the
    pool keeps for a chain that has not asked yet: what cannot be read keeps no room and never stops the campaign.
    """
    from uc3m.application.training.cli import pilot_ram_floors
    from uc3m.application.training.phases import requirement_for_run
    needs: Dict[str, Dict[str, float]] = {name: {} for name in names}
    try:
        catalog = context['config']['_algorithm_config']['algorithms']
        artifacts = Path(context['artifacts'])
        manifest = json.loads(Path(context['manifest_path']).read_text(encoding='utf-8'))
        rows = json.loads((artifacts/manifest['stages'][CHAIN_STAGES[-1]]['path']).read_text(encoding='utf-8'))
        episodes: Dict[str, int] = {}
        for row in rows['treatments']:
            episodes[row['algorithm']] = max(episodes.get(row['algorithm'], 0), int(row['episodes']))
        floors = pilot_ram_floors(artifacts, catalog, episodes)
        for name in names:
            required = requirement_for_run(catalog[name].get('runtime_requirements'), episodes.get(name))
            needs[name] = {'ram_gib': max(float(required.get('min_ram_gib') or 0),
                                          float(floors.get(name, {}).get('ram_gib') or 0)),
                           'vram_gib': float(required.get('min_vram_gib') or 0)}
    except (KeyError, OSError, TypeError, ValueError) as exc:
        print(f'[cadenas] sin sitio guardado por cadena ({type(exc).__name__}: {exc}); la campaña sigue', flush=True)
    return needs


def run_campaign(context, owner_authorized: Optional[str] = None, *, algorithms: Optional[Sequence[str]] = None,
                 execute: Callable = None, pool=None, cancellation: Callable = None) -> int:
    """Run one chain per algorithm at once; 0 only when every chain completed, its exit code otherwise.

    ``cancellation`` is the main thread's cancellation scope (``process_tree.cancellation_scope``, given by the CLI,
    the composition root): an interrupt ends every training child of every chain.
    """
    import contextlib
    cancellation_scope = cancellation or contextlib.nullcontext
    known = {str(name).lower(): str(name) for name in context['config']['algorithms']}
    wanted = [str(a) for a in (algorithms or known.values())]
    unknown = [a for a in wanted if a.lower() not in known]
    if unknown:
        print(json.dumps({'status': 'unknown_algorithm', 'algorithms': unknown, 'known': sorted(known.values())}))
        return 2
    names = sorted({known[a.lower()] for a in wanted})
    try:
        decisions = owner_decisions(owner_authorized)
    except ValueError as exc:
        print(json.dumps({'status': 'not_authorized', 'stage': 'campaign', 'reason': str(exc)}))
        return 2
    board = ChainBoard(context['artifacts'], names)
    shared = pool if pool is not None else shared_pool(context)
    codes: Dict[str, int] = {}
    cancelled = threading.Event()

    def chain(name):
        try:
            codes[name] = run_chain(context, name, decisions, shared, board, execute=execute, cancelled=cancelled)
        except BaseException as exc:  # noqa: BLE001 - one chain's error never stops the others
            codes[name] = 1
            board.update(name, state='stopped', code=1, reason=f'{type(exc).__name__}: {exc}')
        finally:
            if hasattr(shared, 'forget'):
                shared.forget(name)

    if hasattr(shared, 'expect'):
        for name, needs in chain_needs(context, names).items():
            shared.expect(name, needs, last_stage=CHAIN_STAGES[-1])
    threads = [threading.Thread(target=chain, args=(name,), name=f'uc3m-chain-{name}', daemon=True)
               for name in names]
    try:
        with cancellation_scope():
            for thread in threads:
                thread.start()
            while any(thread.is_alive() for thread in threads):
                for thread in threads:
                    thread.join(timeout=1.0)
    except KeyboardInterrupt as stopped:
        cancelled.set()
        close = getattr(shared, 'close', None)
        if close is not None:
            close()   # nothing pending is admitted, no evaluation takes RAM after the interrupt
        for thread in threads:
            thread.join(timeout=30.0)
        print(json.dumps({'status': 'cancelled', 'stage': 'campaign', 'reason': str(stopped),
                          'chains': board.snapshot(),
                          'action': 'relaunch --stage campaign --execute: every chain resumes where it was '
                                    '(verified attempts reused, a cut attempt continues, SPEC-015 D-M3-14)'}))
        return 130
    finally:
        closing = getattr(shared, 'close', None)
        if closing is not None and pool is None:
            closing()
    complete = all(codes.get(name) == 0 for name in names)
    status = 'campaign_chains_complete' if complete else 'campaign_chains_incomplete'
    print(json.dumps({'status': status, 'stage': 'campaign', 'chains': board.snapshot(),
                      'admissions': len(getattr(shared, 'admissions', []) or []),
                      'artifacts': str(context['artifacts']),
                      'next': 'the comparison: analysis and selection on validation_2024, then test_2025 '
                              '(FR-005.6)'}))
    if complete:
        return 0
    failed = [codes.get(name, 1) for name in names if codes.get(name) != 0]
    return 130 if 130 in failed else max(failed)
