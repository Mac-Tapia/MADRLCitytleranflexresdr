"""The scratch campaigns of the fixtures never stay in the repository (passed, failed or interrupted)."""
import os
import time

import pytest

from tests.fresh_training import factories


def test_the_scratch_folder_is_removed_even_when_the_block_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(factories, 'SCRATCH', tmp_path/'scratch')
    with pytest.raises(RuntimeError):
        with factories.repo_scratch('failing_') as owned:
            (owned/'config.yaml').write_text('x', encoding='utf-8')
            raise RuntimeError('fixture failed')
    assert not owned.exists() and list((tmp_path/'scratch').iterdir()) == []


def test_only_leftovers_older_than_a_day_are_swept(tmp_path, monkeypatch):
    scratch = tmp_path/'scratch'
    monkeypatch.setattr(factories, 'SCRATCH', scratch)
    stale, live = scratch/'native_old', scratch/'report_live'
    for folder in (stale, live):
        (folder/'campaign').mkdir(parents=True)
    now = time.time()
    os.utime(stale, (now - 25*3600, now - 25*3600))
    assert factories.sweep_stale_scratch(now=now) == ['native_old']
    assert not stale.exists() and live.is_dir()


def test_a_missing_scratch_folder_is_nothing_to_sweep(tmp_path, monkeypatch):
    monkeypatch.setattr(factories, 'SCRATCH', tmp_path/'absent')
    assert factories.sweep_stale_scratch() == []
