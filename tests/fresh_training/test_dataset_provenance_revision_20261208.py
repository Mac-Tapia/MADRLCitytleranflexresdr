"""SPEC-016 D-V6-129 (total audit 2026-12-08): the dataset build refuses uncommitted changes in the paths it hashes and
records the revision that built it."""
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'dataset'))

import build_fresh_campaign_dataset as builder  # noqa: E402


def _git(root, *args):
    subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True)


def test_a_dirty_tree_is_refused_and_a_clean_one_recorded(tmp_path):
    _git(tmp_path, 'init', '-q')
    _git(tmp_path, 'config', 'user.email', 'test@example.invalid')
    _git(tmp_path, 'config', 'user.name', 'test')
    (tmp_path/'tools/dataset').mkdir(parents=True)
    (tmp_path/'tools/dataset/a.py').write_text('x = 1\n', encoding='utf-8')
    _git(tmp_path, 'add', '.')
    _git(tmp_path, 'commit', '-q', '-m', 'init')
    clean = builder.committed_revision(tmp_path, ('tools/dataset',))
    assert len(clean['git_head']) == 40 and clean['dirty_paths'] == []
    (tmp_path/'tools/dataset/a.py').write_text('x = 2\n', encoding='utf-8')
    with pytest.raises(RuntimeError, match='committed tree'):
        builder.committed_revision(tmp_path, ('tools/dataset',))
    assert builder.committed_revision(tmp_path, ('tools/dataset',), allow_dirty=True)['dirty_paths']
