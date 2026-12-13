"""SPEC-015 D-M3-70: the step trace of a finished attempt is kept whole, compressed with gzip, and an exact resume cut
after the compression brings the plain trace back before rewinding it."""
import gzip
import inspect
import json
import sys
from pathlib import Path

import torch

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'CityLearn/scripts'))

import citylearn_v3_training_common as common  # noqa: E402
import episode_resume as er  # noqa: E402

HEADER = 'episode,agent,step,reward,note\n'


def _rows(first, last):
    return ''.join(f'{e},Building_{e % 14},{e * 10},{-0.5 * e},"a, ""quoted""\nline"\n' for e in range(first, last))


def test_a_trace_is_replaced_by_a_verified_gzip_that_every_reader_opens(tmp_path):
    plain = tmp_path/'data'/'trace.csv'
    plain.parent.mkdir()
    text = HEADER + _rows(0, 400)
    plain.write_bytes(text.encode('utf-8'))
    before = (list(common.iter_decoded_csv_rows(plain)), common.count_csv_rows(plain), common.read_csv_rows(plain))
    record = common.compress_trace_file(plain)
    packed = plain.with_name('trace.csv.gz')
    assert not plain.exists() and packed.is_file()
    # Every byte is kept: the archive decompresses to the same file.
    assert gzip.decompress(packed.read_bytes()).decode('utf-8') == text
    assert common.trace_file(plain.parent) == packed and common.trace_file(tmp_path) is None
    after = (list(common.iter_decoded_csv_rows(packed)), common.count_csv_rows(packed), common.read_csv_rows(packed))
    assert after == before and before[1] == 400
    stored = json.loads((plain.parent/common.TRACE_COMPRESSION_RECORD).read_text(encoding='utf-8'))
    assert stored == [record] and record['plain_bytes'] == len(text.encode('utf-8'))
    assert record['compressed_bytes'] < record['plain_bytes'] and record['decision'] == 'SPEC-015 D-M3-70'
    # Back to plain (the exact resume path), byte for byte, and the archive goes.
    assert common.restore_compressed_trace(plain) and plain.read_bytes().decode('utf-8') == text
    assert not packed.exists() and common.restore_compressed_trace(plain) is False


def test_an_exact_resume_cut_after_the_compression_restores_and_rewinds_the_trace(tmp_path):
    er.clear_state_providers()
    trace = tmp_path/'data'/'trace.csv'
    trace.parent.mkdir()
    at_checkpoint = HEADER + _rows(0, 50)
    trace.write_bytes(at_checkpoint.encode('utf-8'))
    torch.manual_seed(0)
    er.save_episode_checkpoint(tmp_path, algorithm='MAAC', episode=1, modules={'net': torch.nn.Linear(2, 2)})
    # The attempt trains its last episode, completes, compresses its trace, and the session is cut before
    # completion.json: the relaunch resumes from the episode-1 checkpoint, which recorded the plain trace.
    with open(trace, 'a', encoding='utf-8', newline='') as stream:
        stream.write(_rows(50, 120))
    common.compress_trace_file(trace)
    assert not trace.exists()
    report = er.rewind_artifacts_to_checkpoint(tmp_path)
    assert report['decompressed'] == ['data/trace.csv'] and report['truncated'] == ['data/trace.csv']
    assert trace.read_bytes().decode('utf-8') == at_checkpoint
    assert not trace.with_name('trace.csv.gz').exists()
    assert f'data/{common.TRACE_COMPRESSION_RECORD}' in report['removed']
    er.clear_state_providers()


def test_only_a_completed_attempt_compresses_and_only_after_its_last_trace_reader():
    source = inspect.getsource(common.write_training_artifacts)
    gate = source.index('compress_trace = (')
    condition = source[gate:source.index(')', source.index('_checkpoint_exists_for_algorithm', gate))]
    # A salvage or an attempt short of its target keeps the plain trace for its exact resume.
    assert 'not salvage_kept' in condition and 'recorded_episodes >= int(target_episodes)' in condition
    compress = source.index('compress_trace_file(')
    assert compress > source.index('_write_statistical_comparison_artifacts(')
    assert compress > source.index('_write_training_figures_and_tables(')
    assert compress > source.index('_write_trace_outputs(')
