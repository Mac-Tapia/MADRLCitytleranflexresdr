# Decisions implemented here (governance/decision_traceability.yaml):
#   D-M3-69: confirm and sensitivity continue the network weights of the frozen HPO configuration
"""Initial weights of the confirmatory stages (SPEC-015 D-M3-69, owner 2026-12-08: «continuar los pesos»).

The HPO stage trains each promoted candidate on the three scenarios and the three development seeds and keeps the
final episode checkpoint of every verified attempt under ``<artifacts>/retained/<attempt path>`` (D-M3-19). An attempt
of ``confirm`` or ``sensitivity`` (algorithm a, scenario s, seed k) starts from the networks of the HPO attempt of the
candidate frozen for a, in scenario s, with the development seed in position ``index(k) mod n_dev`` (the seeds of the
stage, sorted, against the development seeds, sorted): a fixed, declared assignment. Only the networks are taken
(``CityLearn/scripts/episode_resume.load_initial_weights``); optimizers, replay, counters and generators start fresh
with the attempt's own seed. Missing retained weights refuse the stage: the HPO must have finished and been retained.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Dict, Mapping, Optional, Sequence, Tuple

INIT_FLAG = '--init-weights-from'
# The Drive copy of the campaign outputs (same layout as the artifacts). drive_sync frees the local retained
# checkpoints once Drive holds a verified copy, so confirm reads its initial weights from Drive when they are not
# local; the Colab tutorial exports this variable where it defines DRIVE_ROOT (cell 2.x) and the CLI inherits it.
DRIVE_ENV = 'MADRL_DRIVE_ROOT'
DECISION = 'D-M3-69'
SOURCE_STAGE = 'hpo'


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _candidate(attempt_root: Path) -> Optional[str]:
    try:
        return json.loads((Path(attempt_root)/'resolved_treatment.json').read_text(encoding='utf-8')).get('candidate')
    except (OSError, ValueError):
        return None


def retained_checkpoint(artifacts: Path, attempt_root: Path, drive: Optional[Path] = None) -> Optional[Path]:
    """The ``resume`` folder retained for an HPO attempt: the local one, else its Drive copy, else None."""
    artifacts, attempt_root = Path(artifacts), Path(attempt_root)
    relative = Path('retained')/attempt_root.relative_to(artifacts)
    drive = drive if drive is not None else (Path(os.environ[DRIVE_ENV]) if os.environ.get(DRIVE_ENV) else None)
    for base in [artifacts] + ([Path(drive)] if drive is not None else []):
        found = sorted(path.parent for path in (base/relative).glob('**/resume/manifest.json'))
        if found:
            return found[-1]
    return None


def hpo_sources(manifest_path: Path, chosen: Mapping[str, str]) -> Dict[Tuple[str, str], Dict[int, Path]]:
    """(algorithm, scenario) -> {development seed: retained resume folder} of the frozen candidate of each algorithm."""
    from uc3m.application.evaluation import results_catalog
    artifacts = Path(manifest_path).parent
    table: Dict[Tuple[str, str], Dict[int, Path]] = {}
    for attempt in results_catalog.discover_attempts(manifest_path, accepted_only=True):
        if attempt.stage != SOURCE_STAGE or chosen.get(attempt.algorithm) is None:
            continue
        if _candidate(attempt.attempt_root) != chosen[attempt.algorithm]:
            continue
        resume = retained_checkpoint(artifacts, attempt.attempt_root)
        if resume is not None:
            table.setdefault((attempt.algorithm, attempt.scenario), {})[int(attempt.seed)] = resume
    return table


def assign(stage_seeds: Sequence[int], source_seeds: Sequence[int], seed: int) -> int:
    """The development seed whose weights start ``seed``: position in the sorted stage seeds, mod the sources."""
    ordered, sources = sorted(int(s) for s in stage_seeds), sorted(int(s) for s in source_seeds)
    if not sources:
        raise PermissionError('no retained HPO weights to start from')
    return sources[ordered.index(int(seed)) % len(sources)]


def initial_weights_record(artifacts: Path, resume: Path, source_seed: int) -> Dict[str, object]:
    manifest = json.loads((Path(resume)/'manifest.json').read_text(encoding='utf-8'))
    state = Path(resume)/manifest['state']['path']
    digest = _sha256(state)
    if digest != manifest['state']['sha256']:
        raise PermissionError(f'{state}: retained HPO weights changed after they were recorded')
    resume = Path(resume)
    try:
        relative = resume.relative_to(artifacts).as_posix()
    except ValueError:                                   # the Drive copy (drive_sync freed the local one)
        relative = None
    return {'decision': DECISION, 'argument': str(resume), 'path': relative, 'location': 'local' if relative else 'drive',
            'state_sha256': digest, 'source_episode': int(manifest['episode']), 'source_seed': int(source_seed),
            'source_stage': SOURCE_STAGE}


def verify_record(record: Mapping[str, object]) -> bool:
    """Whether the recorded initial weights are still the file the attempt started from (trust check)."""
    try:
        resume = Path(str(record['argument']))
        manifest = json.loads((resume/'manifest.json').read_text(encoding='utf-8'))
        return _sha256(resume/manifest['state']['path']) == record['state_sha256']
    except (OSError, ValueError, KeyError, TypeError):
        return False
