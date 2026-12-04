"""Builders of fresh, synthetic campaign objects for the strict profile tests."""
import contextlib
import shutil
import time
import uuid
from pathlib import Path

from uc3m.domain.campaigns import CampaignSpec, TreatmentKey, canonical_hash


def fresh_spec(campaign_id='fresh_test_v1', **overrides):
    values = dict(
        campaign_id=campaign_id,
        algorithms=('HAPPO', 'MATD3', 'MAAC'),
        scenarios=('E1', 'E2', 'E3'),
        development_seeds=(901, 902, 903),
        confirmatory_seeds=tuple(range(1001, 1013)),
        stage_budgets={'confirm': {'episodes': 50, 'episode_time_steps': 8760}},
        split_ids=('train_2023', 'validation_2024', 'test_2025'),
        policy_hash=canonical_hash({'policy': 'synthetic'}),
        storage_alias=campaign_id.removesuffix('_v1').removesuffix('_v2'),
    )
    values.update(overrides)
    return CampaignSpec(**values)


def treatment_key(spec, *, stage='confirm', algorithm='MATD3', scenario='E1', seed=1001):
    digest = lambda label: canonical_hash({'synthetic': label})  # noqa: E731
    return TreatmentKey(spec.campaign_id, stage, algorithm, scenario, seed, digest('config'),
                        digest('contract'), digest('normalizer'), digest('dataset'), digest('source'))


REPO = Path(__file__).resolve().parents[2]
# Campaign inputs must resolve inside the project (integrity._relative), so the fixtures keep them in this ignored
# folder of the repository and never in the system temporary folder.
SCRATCH = REPO/'.superpowers/sdd/remediacion_integrada'
STALE_AFTER_SECONDS = 24*3600


@contextlib.contextmanager
def repo_scratch(prefix):
    """An owned folder under SCRATCH that is removed when the block ends, whether it passes, fails or is stopped."""
    owned = SCRATCH/(prefix + uuid.uuid4().hex)
    owned.mkdir(parents=True)
    try:
        yield owned
    finally:
        shutil.rmtree(owned, ignore_errors=True)


def sweep_stale_scratch(now=None, stale_after=STALE_AFTER_SECONDS):
    """Remove leftovers of sessions killed before their cleanup ran; folders of a live session are younger."""
    if not SCRATCH.is_dir():
        return []
    now = time.time() if now is None else now
    removed = []
    for entry in SCRATCH.iterdir():
        if entry.is_dir() and not entry.is_symlink() and now - entry.stat().st_mtime > stale_after:
            shutil.rmtree(entry, ignore_errors=True)
            removed.append(entry.name)
    return removed
