"""SPEC-015 D-M3-69 (owner 2026-12-08, «continuar los pesos»): a run started with --init-weights-from begins with the
network weights of the given episode checkpoint and records where they came from.

Run A trains 2 short MATD3 episodes and keeps its episode checkpoint. Run B starts with --init-weights-from A: MATD3
writes the checkpoint of its episode 0 (the warm-up boundary, before any update) right after installing the weights,
so B's episode-0 networks must equal A's final networks bit for bit, and B's results.json records the source and its
sha256. A checkpoint of another algorithm or a missing one is refused. CPU, tiny horizon.
"""
import json
import sys
from pathlib import Path

import pytest
import torch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'CityLearn/scripts'))
sys.path.insert(0, str(REPO))

import episode_resume as er  # noqa: E402
from tests.contract import test_exact_resume_matd3 as matd3  # noqa: E402


def _resume(output: Path) -> Path:
    found = sorted(Path(output).glob('**/resume/manifest.json'))
    assert len(found) == 1, found
    return found[0].parent


def _state(output: Path, episode: int):
    root = _resume(output)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    assert int(manifest['episode']) == episode
    return torch.load(root/manifest['state']['path'], map_location='cpu', weights_only=False)


@pytest.fixture(scope='module')
def runs(tmp_path_factory):
    base = tmp_path_factory.mktemp('init_weights')
    a = base/'A'
    done = matd3._run(a, ['--episodes', '2'])
    assert done.returncode == 0, done.stderr[-3000:]
    source = _state(a, 2)
    b = base/'B'
    started = matd3._run(b, ['--episodes', '1', '--init-weights-from', str(_resume(a))],
                         **{er.STOP_AFTER_ENV: '0'})          # stop right after the episode-0 checkpoint
    assert started.returncode == er.INTERRUPTED_EXIT_CODE, started.stderr[-3000:]
    return {'A': a, 'B': b, 'source': source, 'b_start': _state(b, 0), 'stdout': started.stdout}


def test_the_run_starts_from_the_source_networks(runs):
    source, start = runs['source']['modules'], runs['b_start']['modules']
    assert set(source) == set(start)
    for name in source:
        matd3._equal(source[name], start[name], name)
    assert 'initial weights from' in runs['stdout']


def test_only_the_networks_are_taken(runs):
    # fresh optimizers and counters: B's episode-0 state is not A's episode-2 state
    assert runs['b_start']['episode'] == 0 and runs['source']['episode'] == 2


def test_a_checkpoint_of_another_algorithm_or_none_is_refused(runs, tmp_path):
    with pytest.raises(er.EpisodeResumeError, match='cannot initialize'):
        er.load_initial_weights(_resume(runs['A']), algorithm='MAAC')
    with pytest.raises(er.EpisodeResumeError, match='no episode checkpoint'):
        er.load_initial_weights(tmp_path, algorithm='MATD3')
    loaded = er.load_initial_weights(_resume(runs['A']).parent, algorithm='MATD3')   # the parent of resume/ too
    assert loaded['episode'] == 2 and len(loaded['state_sha256']) == 64
    with pytest.raises(er.EpisodeResumeError, match='live policy'):
        er.install_initial_weights({'other': torch.nn.Linear(1, 1)}, loaded)


def _results(output: Path) -> dict:
    # the launcher's results.json beside the attempt's resume folder (a copy may sit deeper in its artifacts)
    return json.loads((_resume(output).parent/'results.json').read_text(encoding='utf-8'))


@pytest.mark.parametrize('algorithm', ['HAPPO', 'MAAC'])
def test_happo_and_maac_start_from_the_given_weights_and_record_them(tmp_path, algorithm):
    """The other two launchers load the networks (strict names and shapes) and record the source and its sha256."""
    if algorithm == 'HAPPO':
        from tests.contract import test_exact_resume_happo as helper
        run = lambda output, *extra: helper._launch(output, *extra)          # noqa: E731
    else:
        from tests.contract import test_exact_resume_maac as helper
        run = lambda output, *extra: helper._run(output, *extra)             # noqa: E731
    first = run(tmp_path/'a', '--no-resume', '--episodes', '1')
    assert first.returncode == 0, first.stdout[-3000:] + first.stderr[-3000:]
    source = _resume(tmp_path/'a')
    second = run(tmp_path/'b', '--no-resume', '--episodes', '1', '--init-weights-from', str(source))
    assert second.returncode == 0, second.stdout[-3000:] + second.stderr[-3000:]
    assert 'initial weights from' in second.stdout
    record = _results(tmp_path/'b')['hyperparameters']['exact_resume']['initial_weights']
    manifest = json.loads((source/'manifest.json').read_text(encoding='utf-8'))
    assert record['decision'] == 'D-M3-69' and record['state_sha256'] == manifest['state']['sha256']
    assert record['source_episode'] == 1 and Path(record['source']) == source
