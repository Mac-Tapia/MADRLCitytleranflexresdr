"""Training refuses a dataset that changed after it passed the dataset gate (SPEC-011).

A generic digest check: ``require_validated_dataset`` compares the digest of a schema and its CSV files with the
digest a ready manifest recorded. No training path calls it (only tests do); ``REVALIDATE`` names the gate of the
current dataset build. The fresh campaign reads the dataset_hash of <dataset_root>/dataset_acceptance.json into its
campaign manifest (uc3m/application/training/fresh_campaign.py prepare_campaign, SPEC-016 D-V6-117).
"""
from __future__ import annotations

import json
from pathlib import Path

from uc3m.application.training.preflight import dataset_digest

REVALIDATE = ("the campaign dataset gate (tools/dataset/build_fresh_campaign_dataset.py writes "
              "<dataset_root>/dataset_acceptance.json)")


class DatasetNotValidated(RuntimeError):
    """The dataset has no passing validation for its current content."""


def require_validated_dataset(schema_path: Path, ready_manifest: Path) -> str:
    """Return the dataset digest if the gate validated exactly this content."""
    ready_manifest = Path(ready_manifest)
    if not ready_manifest.is_file():
        raise DatasetNotValidated(f"no validation manifest at {ready_manifest}; run {REVALIDATE}")
    payload = json.loads(ready_manifest.read_text(encoding="utf-8"))
    if payload.get("status") != "ready":
        raise DatasetNotValidated(
            f"dataset gate status is {payload.get('status')!r}, not ready; fix issues and run {REVALIDATE}"
        )
    validated = payload.get("dataset_digest")
    if not validated:
        raise DatasetNotValidated(f"manifest predates dataset_digest; run {REVALIDATE}")
    current = dataset_digest(schema_path)
    if current != validated:
        raise DatasetNotValidated(f"dataset changed since validation; revalidate with {REVALIDATE}")
    return current
