# Decisions implemented here (governance/decision_traceability.yaml):
#   FR-015.1: memory requirements bound to the active dataset
"""Child-process entrypoint of one fresh native training attempt (T5).

    python -m uc3m.adapters.algorithms.native_entrypoint --algorithm MATD3 \
        --campaign-id ID --attempt-id a001 --attempt-root DIR [--normalizer FILE] -- <native args>

Runs the original CityLearn launcher of the algorithm unchanged, with:
  - optimizer updates observed at the native finite-gradient guard;
  - the dependency's CSV pickle cache redirected into this attempt (empty at start);
  - observation bounds frozen to the training-split normalizer;
  - --no-resume for a new attempt and --resume-exact for one cut before its completion that holds a
    verified episode checkpoint (SPEC-015 D-M3-14: its logs are rewound to that episode and the project's
    observer and supervisor states are restored with it); the output directory owned by the attempt;
  - every Dec-POMDP step supervised (reward terms, runtime axis weights,
    aggregation, action spread) into supervision.json.
It writes learning_evidence.json and exits non-zero unless learning is verified.
A salvaged run is a failed attempt, never a complete one.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import importlib
import json
import math
import os
import runpy
import sys
import threading
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

from uc3m.adapters.algorithms.learning_observer import LearningObserver
from uc3m.adapters.citylearn.tariff import recorded_tariff
# The floors are re-exported: the capacity checks read them from this entry point.
from uc3m.application.training.phases import RAM_FLOOR_GIB as RAM_FLOOR_GIB
from uc3m.application.training.phases import VRAM_FLOOR_GIB as VRAM_FLOOR_GIB
from uc3m.application.training.phases import requirement_for_run

# SPEC-015 D-M3-26: the three MADRL of the thesis.
TRAINERS = {'HAPPO': 'train_citylearn_v3_happo.py',
            'MATD3': 'train_citylearn_v3_matd3.py', 'MAAC': 'train_citylearn_v3_maac.py'}
# Dependency caches that would otherwise persist between runs, by attribute.
REDIRECTED_DEPENDENCY_CACHES = {'_CSV_CACHE_DIR': 'outputs/dataset_cache'}
OWNED_ARGUMENTS = ('--output-dir', '--resume', '--resume-from', '--checkpoint', '--load-checkpoint', '--resume-exact')


def trainer_script(project_root: Path, algorithm: str) -> Path:
    if algorithm not in TRAINERS:
        raise ValueError(f'no native trainer for {algorithm!r}; random or placeholder training is not accepted')
    return Path(project_root)/'CityLearn/scripts'/TRAINERS[algorithm]


def native_arguments(arguments: List[str], *, resume: bool = False) -> List[str]:
    """The trainer's arguments: a fresh attempt never resumes; an interrupted one resumes exactly (D-M3-14)."""
    owned = [a for a in arguments if a.split('=', 1)[0] in OWNED_ARGUMENTS]
    if owned:
        raise ValueError(f'arguments owned by the fresh attempt cannot be passed: {owned}')
    plain = [a for a in arguments if a != '--no-resume']
    return plain + (['--resume-exact'] if resume else ['--no-resume'])


def resume_directories(output: Path) -> List[Path]:
    """Launcher output folders of this attempt that hold an episode checkpoint (SPEC-015 D-M3-14)."""
    return sorted(manifest.parent.parent for manifest in Path(output).glob('**/resume/manifest.json'))


# SPEC-015 D-M3-43 (with WP-ALG D-M3-35): a refused exact resume is named in the evidence, never an anonymous exit.
RESUME_REFUSED = 'resume_refused'


def resume_refusal(exc: Optional[BaseException]) -> Optional[str]:
    """The message of the ``EpisodeResumeError`` behind ``exc`` (itself or in its chain), else None.

    Matched by class name, so any loaded copy of ``CityLearn/scripts/episode_resume.py`` counts.
    """
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        if any(cls.__name__ == 'EpisodeResumeError' for cls in type(exc).__mro__):
            return str(exc)
        exc = exc.__cause__ or exc.__context__
    return None


def load_native_common(project_root: Path):
    scripts = str(Path(project_root)/'CityLearn/scripts')
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    return importlib.import_module('citylearn_v3_training_common')


@contextlib.contextmanager
def attempt_isolation(common, attempt_root: Path):
    original = common._CSV_CACHE_DIR
    common._CSV_CACHE_DIR = Path(attempt_root)/'native_cache'
    try:
        yield
    finally:
        common._CSV_CACHE_DIR = original


def _option(arguments: List[str], name: str, default=None):
    for index, item in enumerate(arguments):
        if item == name and index + 1 < len(arguments):
            return arguments[index + 1]
        if item.startswith(name + '='):
            return item.split('=', 1)[1]
    return default


def job_directory(output: Path, native: List[str]) -> Path:
    """The native launcher writes into <output-dir>/<SCENARIO>[_s<seed>]."""
    from uc3m.application.training.layout import normalize_scenario_dir
    return Path(output)/normalize_scenario_dir(_option(native, '--scenario', 'E1'), int(_option(native, '--seed', '0')))


def salvage_reason(payload) -> str:
    payload = payload if isinstance(payload, dict) else {}
    hyper = payload.get('hyperparameters') or {}
    if payload.get('status') == 'completed_with_salvage' or hyper.get('run_completed_with_salvage'):
        return str(hyper.get('run_error') or payload.get('salvage_reason') or 'completed_with_salvage')
    return None


# SPEC-015 D-M3-37 (with WP-ALG D-M3-34): episode_kpis carry training_phase and evaluation.
def episode_kpi_rows(episodes_detail) -> List[Dict[str, Any]]:
    """Per-episode rows of learning_evidence.json: KPIs, mean reward terms, and (audit A2, 2026-12-04) the
    ``training_phase`` and ``evaluation`` tags the pilot gate needs to keep only the training episodes."""
    return [{'episode': e['episode'], 'steps': e['steps'],
             'thesis_indicators_district': (e.get('thesis_indicators') or {}).get('district'),
             'comparable_kpi_gains': (e.get('citylearn_v3') or {}).get('gains'),
             'reward_terms_mean': e.get('reward_terms_mean'),
             'training_phase': e.get('training_phase'),
             'evaluation': bool(e.get('evaluation', False))}
            for e in episodes_detail]


class RewardSupervisor:
    """Observe every Dec-POMDP step of the attempt without editing the native trainers.

    Wraps ``CityLearnDecPOMDPEnv.step``/``reset`` (all four native backends build
    their environment through ``citylearn.v3.make_citylearn_v3_env``) and feeds the
    reward breakdown and the actions of each step to a ``RewardTelemetryRecorder``.
    It also records the axis weights the reward really used at runtime and the
    Dec-POMDP reward aggregation, so completion can compare them with the treatment.
    At the close of EVERY episode it stores the thesis indicators (Layer A, district and
    buildings, from the step trace) and the CityLearn v3 KPI-gains (Layer B, CityLearn
    evaluate_objectives on the episode just finished, district and building rows).
    """

    def __init__(self, citylearn_v3: bool = True):
        from uc3m.reward.term_telemetry import RewardTelemetryRecorder
        self.recorder = RewardTelemetryRecorder()
        self.citylearn_v3 = citylearn_v3
        self._last_env = None
        self._weights_seen: List[dict] = []
        self._source = None
        self._aggregations: List[str] = []
        # Audit A2 (2026-12-04): the phase of the running episode (WP-ALG adapter.set_training_phase sets
        # ``training_phase`` on the supervised environment; absent means the adapter default, 'train') and whether
        # it ran on an environment other than the first one supervised (an internal evaluation environment).
        self._episode_phase: Optional[str] = None
        self._episode_evaluation = False
        self._environments: List[Any] = []

    def observe_reward(self, axis_weights, source) -> None:
        weights = {key: float(value) for key, value in dict(axis_weights or {}).items()}
        if weights and weights not in self._weights_seen:
            self._weights_seen.append(weights)
        if self._source is None and source:
            self._source = dict(source)

    def _environment_ordinal(self, env) -> int:
        import weakref
        for index, known in enumerate(self._environments):
            if known() is env:
                return index
        try:
            self._environments.append(weakref.ref(env))
        except TypeError:                         # an object without weak references is kept alive instead
            self._environments.append(lambda env=env: env)
        return len(self._environments) - 1

    # SPEC-015 D-M3-37: phase read at the steps of the episode; mixed and evaluation are tagged.
    def _observe_phase(self, env) -> None:
        phase = str(getattr(env, 'training_phase', None) or 'train')
        evaluation = self._environment_ordinal(env) > 0
        if not self.recorder._steps:              # first step of an episode
            self._episode_phase, self._episode_evaluation = phase, evaluation
        elif phase != self._episode_phase:
            self._episode_phase = 'mixed'         # never read as warm-up nor as training (the gate fails closed)
        self._episode_evaluation = self._episode_evaluation or evaluation

    def _after_step(self, env, actions, result=None) -> None:
        self._observe_phase(env)
        aggregation = str(getattr(env, 'reward_aggregation', None))
        if aggregation not in self._aggregations:
            self._aggregations.append(aggregation)
        self._last_env = env
        reward_function = getattr(getattr(env, 'env', None), 'reward_function', None)
        if reward_function is None:
            return
        self.observe_reward(getattr(reward_function, 'axis_weights', None),
                            getattr(reward_function, 'axis_weights_source', None))
        # SPEC-015 FR-015.6: the rewards the agents received, in agent order, reconcile the terms.
        rewards = result[1] if isinstance(result, tuple) and len(result) > 1 else None
        returned = list(rewards.values()) if isinstance(rewards, dict) and rewards else None
        self.recorder.record_step(getattr(reward_function, '_last_component_breakdown', None), actions=actions,
                                  returned_rewards=returned, aggregation=aggregation)

    @contextlib.contextmanager
    def installed(self):
        from citylearn.dec_pomdp import CityLearnDecPOMDPEnv
        original_step, original_reset = CityLearnDecPOMDPEnv.step, CityLearnDecPOMDPEnv.reset
        supervisor = self

        def step(env, actions):
            result = original_step(env, actions)
            supervisor._after_step(env, actions, result)
            return result

        def reset(env, *args, **kwargs):
            supervisor.close_episode(env)
            return original_reset(env, *args, **kwargs)
        CityLearnDecPOMDPEnv.step, CityLearnDecPOMDPEnv.reset = step, reset
        try:
            yield self
        finally:
            CityLearnDecPOMDPEnv.step, CityLearnDecPOMDPEnv.reset = original_step, original_reset

    def _citylearn_v3_record(self, env):
        if not self.citylearn_v3 or env is None:
            return None
        try:
            from citylearn.v3.objectives import evaluate_objectives
            from uc3m.application.evaluation.kpi_contract import comparable_kpi_gain_rows
            report = evaluate_objectives(env)
            return {'gains': comparable_kpi_gain_rows(report),
                    'building_objective_kpis': report.get('building_objective_kpis'),
                    'error': None}
        except Exception as exc:  # noqa: BLE001 - recorded, never hidden as a value
            return {'gains': None, 'building_objective_kpis': None, 'error': f'{type(exc).__name__}: {exc}'}

    def close_episode(self, env=None):
        if not self.recorder._steps:
            return None
        closed = self.recorder.close_episode(citylearn_v3=self._citylearn_v3_record(env or self._last_env),
                                             training_phase=self._episode_phase or 'train',
                                             evaluation=self._episode_evaluation)
        self._episode_phase, self._episode_evaluation = None, False
        return closed

    def export_state(self) -> dict:
        """State saved with each episode checkpoint (SPEC-015 D-M3-14).

        The episode just trained is closed here, with the environment that ran it: its next reset would close
        it with that same environment, so the record is identical with or without a cut.
        """
        import copy
        self.close_episode()
        return copy.deepcopy({'recorder': self.recorder.__dict__, 'weights_seen': self._weights_seen,
                              'source': self._source, 'aggregations': self._aggregations})

    def import_state(self, state: dict) -> None:
        import copy
        state = copy.deepcopy(state)
        self.recorder.__dict__.update(state['recorder'])
        self._weights_seen, self._source = list(state['weights_seen']), state['source']
        self._aggregations = list(state['aggregations'])

    def report(self) -> dict:
        self.close_episode()
        supervision = self.recorder.summary()
        return {'effective_axis_weights': self._weights_seen[0] if len(self._weights_seen) == 1 else None,
                'effective_axis_weights_seen': list(self._weights_seen),
                'axis_weights_source': self._source,
                'reward_aggregation': list(self._aggregations),
                'supervision': supervision}


GIB = float(1024**3)


def measure_runtime_resources() -> dict:
    """Available system RAM and free CUDA VRAM in GiB (None when not measurable)."""
    ram = None
    try:
        import psutil
        ram = psutil.virtual_memory().available/GIB
    except (ImportError, OSError, RuntimeError):  # optional psutil; OS fallback stays available
        meminfo = Path('/proc/meminfo')
        if meminfo.is_file():
            for line in meminfo.read_text().splitlines():
                if line.startswith('MemAvailable:'):
                    ram = int(line.split()[1])*1024/GIB
        elif sys.platform == 'win32':
            import ctypes

            class _Status(ctypes.Structure):
                _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                            ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                            ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                            ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                            ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
            status = _Status()
            status.dwLength = ctypes.sizeof(_Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                ram = status.ullAvailPhys/GIB
    vram, vram_total, torch_error = None, None, None
    try:
        import torch
        if torch.cuda.is_available():
            free, total = torch.cuda.mem_get_info()
            vram, vram_total = free/GIB, total/GIB
    except Exception as exc:  # noqa: BLE001 - resource failure is recorded and refuses the native launch
        torch_error = f'{type(exc).__name__}: {exc}'
    measured = {'ram_gib': ram, 'vram_gib': vram, 'torch_import_error': torch_error}
    if vram_total is not None:
        # torch applies a CUDA memory fraction to the device total, not to the free memory.
        measured['vram_total_gib'] = vram_total
    return measured


# SPEC-015 D-M3-3: requirement = max(floor, ceil(1.10 x estimate)). The 10 % margin is the one the
# earlier fixed numbers carried (72 GiB for a 65.3 GiB replay); the floor is the one already declared
# for HAPPO and MAAC, which have no estimator. A design rule, not a measurement.
REQUIREMENT_MARGIN = 1.10
# RAM_FLOOR_GIB and VRAM_FLOOR_GIB live with the planner (phases.py), which reserves the same requirement.
# A pool grant is a difference of measured floats (78.83 - 74.83 = 3.999999999999986 GiB); the same
# tolerance the pool uses to admit it keeps the child from refusing the grant it was admitted with.
RESOURCE_TOLERANCE_GIB = 1e-6


def requirement_from_estimate(estimate_gib: float, floor_gib: int) -> int:
    return max(int(floor_gib), math.ceil(REQUIREMENT_MARGIN*float(estimate_gib)))


def check_runtime_resources(algorithm: str, requirements, *, episode_time_steps: int,
                            measure=measure_runtime_resources) -> dict:
    """Refuse before training when measured RAM/VRAM is below the declared requirement.

    Requirements bind from ``applies_from_episode_time_steps`` (year-long stages);
    shorter smokes are measured and recorded but not refused here (the native
    launchers still refuse their own allocations with the measured numbers).
    """
    requirements = dict(requirements or {})
    measured = measure()
    enforced = int(episode_time_steps) >= int(requirements.get('applies_from_episode_time_steps', 0))
    reasons = []
    if measured.get('torch_import_error'):
        reasons.append('torch_import_failed')
    if enforced:
        for key, what in (('min_ram_gib', 'ram'), ('min_vram_gib', 'vram')):
            need = float(requirements.get(key, 0) or 0)
            have = measured.get(f'{what}_gib')
            if need > 0 and (have is None or float(have) + RESOURCE_TOLERANCE_GIB < need):
                reasons.append(f'insufficient_resources:{algorithm}:{what}')
    return {'accepted': not reasons, 'reasons': reasons, 'enforced': enforced, 'measured': measured,
            'requirements': requirements}


def _runtime_requirements(root: Path, algorithm: str):
    import yaml
    payload = yaml.safe_load((Path(root)/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
    return (payload['algorithms'][algorithm] or {}).get('runtime_requirements') or {}


def thread_arguments(native, environ) -> List[str]:
    """The worker's share of CPU threads for the trainer's own flag (never recorded as an identity argument)."""
    value = environ.get('UC3M_TORCH_THREADS')
    return ['--torch-threads', str(value)] if value and '--torch-threads' not in native else []


def cuda_peak() -> dict:
    """Peak CUDA memory of this attempt's process (GiB), measured by torch; None without CUDA.

    factura_v16: the pool reserves each attempt's declared requirement; this records what the
    attempt really allocated (and what the caching allocator held), so every pilot measures the
    margin. torch is read only if the trainer already imported it (never re-imported after a failed
    DLL initialization).
    """
    torch = sys.modules.get('torch')
    try:
        if torch is None or not torch.cuda.is_available() or not torch.cuda.is_initialized():
            return {'allocated_gib': None, 'reserved_gib': None}
        return {'allocated_gib': torch.cuda.max_memory_allocated()/float(1024**3),
                'reserved_gib': torch.cuda.max_memory_reserved()/float(1024**3)}
    except Exception as exc:  # noqa: BLE001 - a measurement, never a reason to fail the attempt
        return {'allocated_gib': None, 'reserved_gib': None, 'error': f'{type(exc).__name__}: {exc}'}


def ram_peak_gib():
    """Peak resident memory of this attempt's process (GiB), from the kernel; None where it is not reported.

    SPEC-015 D-M3-13: the trainer runs in this process (runpy), so the peak covers its replay, environment
    and torch. Linux reports ru_maxrss in KiB; on other systems the value is not comparable and is not given.
    """
    try:
        import resource
    except ImportError:
        return None
    if not sys.platform.startswith('linux'):
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/float(1024**2)


def tree_rss_gib(root_pid: int, proc_root: Path = Path('/proc')):
    """Resident memory (GiB) of ``root_pid`` and its descendants; see ``process_tree_rss``."""
    return process_tree_rss(root_pid, proc_root)[0]


def process_tree_rss(root_pid: int, proc_root: Path = Path('/proc')):
    """Resident memory of a process and every descendant (GiB), from /proc; None where /proc is absent.

    SPEC-015 D-M3-20: HAPPO steps its environment in child processes (SubprocVecEnv); RUSAGE_SELF never saw
    them, so the factura_v17 pilot measured HAPPO at 8.5 GiB while its environment child reached 33 GiB on
    2026-12-01. Pages a forked child shares with its parent count in both, so the sum errs on the safe side.
    """
    proc_root = Path(proc_root)
    if not proc_root.is_dir():
        return None, set()
    children = {}
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry/'stat').read_text(encoding='utf-8', errors='replace')
            parent = int(stat.rsplit(')', 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            continue
        children.setdefault(parent, []).append(int(entry.name))
    total_kib, pending, seen = 0, [int(root_pid)], set()
    while pending:
        pid = pending.pop()
        if pid in seen:
            continue
        seen.add(pid)
        try:
            for line in (proc_root/str(pid)/'status').read_text(encoding='utf-8', errors='replace').splitlines():
                if line.startswith('VmRSS:'):
                    total_kib += int(line.split()[1])
                    break
        except (OSError, ValueError, IndexError):
            pass
        pending.extend(children.get(pid, ()))
    return total_kib/float(1024**2), seen


PROCESS_TREE_PIDS = 'process_tree_pids.json'
SEGMENT_DURATIONS = 'segment_durations.jsonl'


def record_segment_duration(attempt_root: Path, started_at: str, seconds: float, exit_code) -> Dict[str, Any]:
    """Append this segment's wall-clock time and return the attempt's total (SPEC-015 D-M3-50, compute cost).

    ``segments.jsonl`` keeps one line per segment start (its readers count them); the durations live apart. A
    segment cut by the host (a Colab disconnection) never writes its line, so the total is complete only when
    every started segment has its duration.
    """
    attempt_root = Path(attempt_root)
    durations = attempt_root/SEGMENT_DURATIONS
    # a line cut mid-write has no final newline: close it first so this segment's record stays on its own line
    cut = durations.is_file() and durations.stat().st_size > 0 and not durations.read_bytes().endswith(b'\n')
    with open(durations, 'a', encoding='utf-8') as handle:
        if cut:
            handle.write('\n')
        handle.write(json.dumps({'started_at': started_at, 'wall_clock_s': float(seconds),
                                 'exit_code': exit_code}) + '\n')
    seconds_timed, timed, unreadable = 0.0, 0, 0
    for line in (attempt_root/SEGMENT_DURATIONS).read_text(encoding='utf-8').splitlines():
        if not line.strip():
            continue
        try:                                     # a line cut by the host counts as an untimed segment
            value = float(json.loads(line)['wall_clock_s'])
            if not math.isfinite(value) or value < 0:
                raise ValueError(value)
        except (ValueError, KeyError, TypeError):
            unreadable += 1
            continue
        seconds_timed += value
        timed += 1
    starts_path = attempt_root/'segments.jsonl'
    started = (sum(1 for line in starts_path.read_text(encoding='utf-8').splitlines() if line.strip())
               if starts_path.is_file() else timed + unreadable)
    return {'train_wall_clock_s': seconds_timed, 'train_segments_started': started,
            'train_segments_timed': timed, 'train_segments_unreadable': unreadable,
            'train_wall_clock_complete': unreadable == 0 and timed >= started}


class TreeMemoryPeak:
    """Samples the resident memory of this attempt's whole process tree on a daemon thread (D-M3-20).

    ``peak_gib`` is the largest sum seen (None off Linux); the pilot's reservations are sized from it.
    ``pids_path`` keeps every PID of the tree seen so far, so the launcher can match a kernel OOM kill of
    any of them (D-M3-21) after the attempt ended.
    """

    def __init__(self, interval_seconds: float = 5.0, proc_root: Path = Path('/proc'), pids_path: Path = None):
        self.interval_seconds = float(interval_seconds)
        self.proc_root = Path(proc_root)
        self.pids_path = None if pids_path is None else Path(pids_path)
        self.peak_gib = None
        self.pids = set()
        self._stop = threading.Event()
        self._thread = None

    def sample(self) -> None:
        value, pids = process_tree_rss(os.getpid(), self.proc_root)
        if value is not None and (self.peak_gib is None or value > self.peak_gib):
            self.peak_gib = value
        if pids - self.pids:
            self.pids |= pids
            if self.pids_path is not None:
                temporary = self.pids_path.with_name(self.pids_path.name + '.tmp')
                try:
                    temporary.write_bytes(json.dumps(sorted(self.pids)).encode('utf-8'))
                    temporary.replace(self.pids_path)
                except OSError:
                    pass

    def _run(self) -> None:
        while not self._stop.wait(self.interval_seconds):
            self.sample()

    def __enter__(self):
        if self.proc_root.is_dir():
            self.sample()
            self._thread = threading.Thread(target=self._run, name='tree-memory-peak', daemon=True)
            self._thread.start()
        return self

    def __exit__(self, *exc):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2*self.interval_seconds)
        if self.proc_root.is_dir():
            self.sample()
        return False


def children_ram_peak_gib():
    """Largest peak of a finished, waited-for child (GiB, Linux ru_maxrss of RUSAGE_CHILDREN); else None."""
    try:
        import resource
    except ImportError:
        return None
    if not sys.platform.startswith('linux'):
        return None
    return resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss/float(1024**2)


def pooled(environ) -> bool:
    """True when the stage pool runs several attempts on this machine (CUDA fraction below 1)."""
    value = environ.get('UC3M_CUDA_MEMORY_FRACTION')
    try:
        return bool(value) and float(value) < 1.0
    except ValueError:
        return False


def measure_worker_resources(environ, measure=measure_runtime_resources) -> dict:
    """Measured memory bounded by this worker's share of the machine; the whole-machine value stays recorded.

    A sole worker keeps the smaller of the measured memory and its share. In the stage pool the share
    is the grant the pool already accounted against the capacity it measured at the stage start, net
    of the grants of every running attempt; the memory free at this instant also lacks what the running
    attempts' allocators cache below their own ceilings, so it would refuse an attempt the pool admitted
    (a light attempt entering beside a heavy one grown to its ceiling). The pooled check uses the grant
    (``share_source: stage_pool``); the measured value stays recorded as ``machine_<ram|vram>_gib``.
    """
    measured = dict(measure())
    shared = pooled(environ)
    for what, name in (('ram', 'UC3M_WORKER_RAM_GIB'), ('vram', 'UC3M_WORKER_VRAM_GIB')):
        have, share = measured.get(f'{what}_gib'), environ.get(name)
        if have is not None and share:
            measured[f'machine_{what}_gib'] = have
            measured[f'{what}_gib'] = float(share) if shared else min(float(have), float(share))
    if shared:
        measured['share_source'] = 'stage_pool'
    return measured


def limit_gpu_memory(environ) -> None:
    """Hold a parallel worker to its share of the GPU; a sole worker keeps the whole device."""
    value = environ.get('UC3M_CUDA_MEMORY_FRACTION')
    if value and float(value) < 1.0:
        import torch
        if torch.cuda.is_available():
            torch.cuda.set_per_process_memory_fraction(float(value))


def _bundle_hash(files) -> str:
    """Kept for callers of the adapter; the identity rule lives in the domain."""
    from uc3m.domain.evidence import checkpoint_bundle_hash
    return checkpoint_bundle_hash(files)


def main(argv=None) -> int:
    # Under the CLI this process ends its tree when the CLI disappears (SPEC-003 FR-003.5).
    from uc3m.adapters.process_tree import exit_with_parent
    exit_with_parent()
    argv = list(sys.argv[1:] if argv is None else argv)
    native = argv[argv.index('--') + 1:] if '--' in argv else []
    own = argv[:argv.index('--')] if '--' in argv else argv
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--algorithm', required=True, choices=sorted(TRAINERS))
    parser.add_argument('--campaign-id', required=True)
    parser.add_argument('--attempt-id', required=True)
    parser.add_argument('--attempt-root', type=Path, required=True)
    parser.add_argument('--normalizer', type=Path, default=None)
    # SPEC-015 D-M3-19: where a verified attempt of a retaining stage keeps its last episode checkpoint.
    parser.add_argument('--retain-final-checkpoint', type=Path, default=None)
    # WP-BACK hallazgo 1 (2026-12-04): under the CLI the release of the checkpoints waits for completion.json
    # (fresh_campaign.release_after_completion); a manual run releases them here, as before.
    parser.add_argument('--defer-checkpoint-release', action='store_true')
    args = parser.parse_args(own)
    root = Path(__file__).resolve().parents[3]
    attempt_root = args.attempt_root.resolve()
    output = attempt_root/'native'
    common = load_native_common(root)
    # SPEC-015 D-M3-14: an interrupted attempt with a verified episode checkpoint continues from it.
    # Loaded like citylearn_v3_training_common, from CityLearn/scripts (no installed distribution).
    episode_resume = importlib.import_module('episode_resume')
    resumable = resume_directories(output)
    resume_info = None
    if resumable:
        try:
            resume_info = {'resumed_from_episode': episode_resume.checkpoint_episode(resumable[0]),
                           'rewind': episode_resume.rewind_artifacts_to_checkpoint(resumable[0]),
                           'launcher_output': str(resumable[0])}
        except Exception as exc:  # noqa: BLE001 - SPEC-015 D-M3-23: recorded, never an exit without evidence
            refusal = resume_refusal(exc)
            _write_json_atomic(attempt_root/'learning_evidence.json', {
                'campaign_id': args.campaign_id, 'attempt_id': args.attempt_id, 'algorithm': args.algorithm,
                'stage': 'resume', 'exit_code': 1, 'verified': False, 'salvage': None,
                'reasons': ['resume_checkpoint_unusable'] + ([RESUME_REFUSED] if refusal is not None else []),
                'resume_refusal': refusal,
                'error': ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))})
            return 1
    native = native_arguments(native, resume=bool(resumable)) + ['--output-dir', str(output)]
    observer = LearningObserver(args.campaign_id, args.attempt_id)
    common.install_finite_optimizer_step_guard = observer.wrap_guard_installer(common.install_finite_optimizer_step_guard)
    record = {'campaign_id': args.campaign_id, 'attempt_id': args.attempt_id,
              'algorithm': args.algorithm, 'native_arguments': native, 'stage': 'train', 'exit_code': None,
              'error': None, 'salvage': None}
    limits = contextlib.nullcontext()
    if args.normalizer is not None:
        from uc3m.adapters.citylearn.fresh_observations import frozen_observation_limits, load_normalizer
        limits = frozen_observation_limits(load_normalizer(args.normalizer))
    script = trainer_script(root, args.algorithm)
    # SPEC-015 D-M3-13 (factura_v16): the requirement of this attempt's episodes, the one the pool reserved.
    episodes = _option(native, '--episodes')
    requirement = requirement_for_run(_runtime_requirements(root, args.algorithm),
                                      int(episodes) if episodes is not None and str(episodes).isdigit() else None)
    resources = check_runtime_resources(args.algorithm, requirement,
                                        episode_time_steps=int(_option(native, '--episode-time-steps', '8760')),
                                        measure=lambda: measure_worker_resources(os.environ))
    _write_json_atomic(attempt_root/'runtime_resources.json', resources)
    if not resources['accepted']:
        refused = {**record, 'verified': False, 'reasons': resources['reasons'], 'runtime_resources': resources}
        _write_json_atomic(attempt_root/'learning_evidence.json', refused)
        return 1
    if resources['measured']['ram_gib'] is not None:
        # The MATD3 launcher refuses (never shrinks) replay above this cap: use the measured RAM.
        os.environ.setdefault('MATD3_MAX_REPLAY_RAM_GIB', f"{resources['measured']['ram_gib']:.2f}")
    if str(root/'CityLearn') not in sys.path:
        sys.path.insert(0, str(root/'CityLearn'))
    supervisor = RewardSupervisor()
    episode_resume.clear_state_providers()
    episode_resume.register_state_provider('uc3m_learning_observer', observer.export_state, observer.import_state)
    episode_resume.register_state_provider('uc3m_reward_supervisor', supervisor.export_state, supervisor.import_state)
    record['resume'] = resume_info
    from datetime import datetime, timezone
    import time
    segment_started_at = datetime.now(timezone.utc).isoformat()
    with open(attempt_root/'segments.jsonl', 'a', encoding='utf-8') as segments:
        segments.write(json.dumps({'started_at': segment_started_at,
                                   'resumed_from_episode': (resume_info or {}).get('resumed_from_episode')}) + '\n')
    segment_clock = time.monotonic()
    saved_argv = sys.argv
    memory = TreeMemoryPeak(pids_path=attempt_root/PROCESS_TREE_PIDS)
    try:
        tariff = recorded_tariff(os.environ.get('UC3M_SCENARIO_CATALOG'), _option(native, '--scenario', 'E1'))
        with attempt_isolation(common, attempt_root), limits, supervisor.installed(), tariff, memory:
            sys.argv = [str(script)] + native + thread_arguments(native, os.environ)
            try:
                limit_gpu_memory(os.environ)
                runpy.run_path(str(script), run_name='__main__')
                record['exit_code'] = 0
            except SystemExit as stop:
                record['exit_code'] = stop.code if isinstance(stop.code, int) else (0 if stop.code is None else 1)
    except BaseException as exc:  # noqa: BLE001 - recorded with traceback, never hidden
        record['exit_code'] = 1
        record['error'] = ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        if resumable:
            record['resume_refusal'] = resume_refusal(exc)   # SPEC-015 D-M3-43
    finally:
        sys.argv = saved_argv
    # SPEC-015 D-M3-50: the training wall-clock of every segment, summed over resumes (compute cost criterion).
    try:   # a measurement never costs the attempt its evidence (audit 2026-12-05)
        record.update(record_segment_duration(attempt_root, segment_started_at, time.monotonic() - segment_clock,
                                              record.get('exit_code')))
    except Exception as exc:  # noqa: BLE001 - recorded, never raised
        record.update({'train_wall_clock_complete': False,
                       'train_wall_clock_error': f'{type(exc).__name__}: {exc}'})
    record['cuda_peak'] = cuda_peak()
    # SPEC-015 D-M3-20: the attempt's peak is that of its whole process tree (HAPPO's environment
    # children included); the process's own and its finished children's peaks are kept beside it.
    record['ram_peak_self_gib'] = ram_peak_gib()
    record['ram_peak_children_gib'] = children_ram_peak_gib()
    record['ram_tree_peak_gib'] = memory.peak_gib
    measured_peaks = [v for v in (record['ram_peak_self_gib'], record['ram_peak_children_gib'],
                                  record['ram_tree_peak_gib']) if v is not None]
    record['ram_peak_gib'] = max(measured_peaks) if measured_peaks else None

    if record['exit_code'] != 0:
        # A failed Torch DLL initialization cannot safely be imported again to
        # inspect checkpoints (it previously aborted with duplicate C10 registration).
        # Partial artifacts/logs remain; no completed trajectory is certified.
        failed = {**record, 'verified': False, 'reasons': [f"native_exit_code:{record['exit_code']}"]
                  + ([RESUME_REFUSED] if record.get('resume_refusal') is not None else []),
                  'env_steps': None, 'completed_episodes': None,
                  'env_steps_source': 'not_certified_after_native_failure', 'runtime_resources': resources}
        _write_json_atomic(attempt_root/'learning_evidence.json', failed)
        return 1

    stage = 'evidence'
    try:
        job = job_directory(output, native)
        record['salvage'] = salvage_reason(common.read_job_results_json(job))
        schema = json.loads(Path(_option(native, '--schema-path')).read_text(encoding='utf-8'))
        agents = sum(1 for b in schema['buildings'].values() if b.get('include', True))
        from uc3m.adapters.algorithms.evidence import checkpoint_bundle
        bundle = checkpoint_bundle(output, args.algorithm, agents)
        episode_steps = int(_option(native, '--episode-time-steps', '8760'))
        episodes = common.infer_trustable_completed_episodes(
            job, algorithm=args.algorithm.lower(), episode_time_steps=episode_steps, rollout_threads=1,
            live_progress=common.read_live_progress_json(job))
        runtime = supervisor.report()
        observed_episode_steps = [e['steps'] for e in runtime['supervision'].get('episodes_detail', [])]
        observed_steps = int(runtime['supervision'].get('steps', 0))
        evidence = observer.finalize(env_steps=observed_steps,
                                     checkpoint_bundle_hash=_bundle_hash(bundle) if bundle else None)
        reasons = list(evidence.reasons)
        if sum(count == episode_steps for count in observed_episode_steps) < int(episodes or 0):
            reasons.append('observed_episodes_shorter_than_native_report')
        if record['salvage']:
            reasons.append('completed_with_salvage')
            # SPEC-015 D-M3-43: a trainer that salvaged an EpisodeResumeError raised inside its loop.
            if resumable and str(record['salvage']).startswith('EpisodeResumeError'):
                record['resume_refusal'] = str(record['salvage']).split(':', 1)[-1].strip()
                reasons.append(RESUME_REFUSED)
        if record['exit_code'] != 0:
            reasons.append(f'native_exit_code:{record["exit_code"]}')
        stage = 'supervision'
        record[SUPERVISION_SHA256] = write_supervision(attempt_root, runtime)   # SPEC-015 D-M3-45
        if runtime['reward_aggregation'] != ['team_mean']:
            reasons.append(f"reward_aggregation:{runtime['reward_aggregation']}")
        if len(runtime['effective_axis_weights_seen']) > 1:
            reasons.append('inconsistent_runtime_weights')
        # SPEC-015 FR-015.6: the recorded terms must add up to the reward the agents learned from.
        reconciliation = runtime['supervision'].get('reward_reconciliation') or {}
        if (not reconciliation.get('steps') or reconciliation.get('unreconciled_steps')
                or reconciliation.get('returned_checked') != reconciliation.get('steps')):
            reasons.append('reward_terms_do_not_reconcile')
        summary = {k: v for k, v in runtime['supervision'].items() if k != 'episodes_detail'}
        summary['episode_kpis'] = episode_kpi_rows(runtime['supervision'].get('episodes_detail', []))
        result = {**evidence.as_dict(), 'verified': evidence.verified and not reasons and not record['salvage']
                  and record['exit_code'] == 0 and runtime['reward_aggregation'] == ['team_mean'],
                  'reasons': reasons, 'completed_episodes': episodes,
                  'env_steps_source': 'observed_native_interactions_including_internal_evaluation',
                  'trajectory_episode_steps': observed_episode_steps,
                  'native_reported_training_steps': int(episodes or 0)*episode_steps,
                  'checkpoint_files': [str(Path(p).relative_to(attempt_root)) for p in bundle],
                  'effective_axis_weights': runtime['effective_axis_weights'],
                  'axis_weights_source': runtime['axis_weights_source'],
                  'reward_aggregation': runtime['reward_aggregation'],
                  'supervision': dict(summary, path='supervision.json'),
                  'runtime_resources': resources, **record}
    except BaseException as exc:  # noqa: BLE001
        result = {**record, 'verified': False, 'reasons': [f'{stage}_failed'],
                  'evidence_error': ''.join(traceback.format_exception(type(exc), exc, exc.__traceback__))}
    if args.defer_checkpoint_release:
        from uc3m.application.training.checkpoint_release import DEFERRED, DEFERRED_KEY
        result[DEFERRED_KEY] = DEFERRED
    _write_json_atomic(attempt_root/'learning_evidence.json', result)
    if result['verified'] and not args.defer_checkpoint_release:
        # SPEC-015 D-M3-14 frees the episode checkpoints of a verified attempt and D-M3-19 keeps the last one of a
        # retaining stage under retained/ (recorded as retained_checkpoints). Under the CLI this waits for the
        # attempt's completion.json (WP-BACK hallazgo 1). D-M3-23: a failure is recorded beside the evidence and
        # never turns a verified attempt into an exception.
        from uc3m.application.training.checkpoint_release import record_release_error, release_checkpoints
        try:
            release_checkpoints(attempt_root, args.retain_final_checkpoint)
        except Exception as exc:  # noqa: BLE001
            record_release_error(attempt_root, exc)
    return 0 if result['verified'] else 1


def _write_json_atomic(path: Path, payload) -> str:
    """Write JSON beside ``path`` and rename it over: a reader never sees a torn file (SPEC-015 D-M3-23).

    Returns the sha256 of the bytes written.
    """
    path = Path(path)
    temporary = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    raw = json.dumps(payload, indent=2, default=str).encode('utf-8')
    temporary.write_bytes(raw)
    os.replace(temporary, path)
    return hashlib.sha256(raw).hexdigest()


# SPEC-015 D-M3-45 (second audit, 2026-12-04): learning_evidence.json records the sha256 of supervision.json, which
# the step-trace panel verifies (step_trace.SUPERVISION_SHA256_KEY).
SUPERVISION_SHA256 = 'supervision_sha256'


def write_supervision(attempt_root: Path, runtime) -> str:
    """Write supervision.json atomically; the sha256 of exactly the bytes written."""
    return _write_json_atomic(Path(attempt_root)/'supervision.json', runtime)


if __name__ == '__main__':
    raise SystemExit(main())
