"""Chapters linked to the campaign results pulled from Drive (SPEC-018 D-18.18)."""
import hashlib
import json

from uc3m.application.evaluation import thesis_chapters as tc


def _results(tmp_path, status='complete'):
    folder = tmp_path/'results'
    folder.mkdir()
    results = {'status': status, 'missing': [] if status == 'complete' else ['C5: falta la traza'],
               'provenance': {'campaign_id': 'campaign_x', 'storage_alias': 'alias_x', 'dataset_hash': 'd'*64},
               'hypotheses': {'specific': [{'null': 'HE10', 'alternative': 'HE11', 'scenario': 'E1',
                                            'axis': 'flexibility', 'decision': 'alternative_supported'}],
                              'general': {'null': 'H0G', 'alternative': 'H1G', 'decision': 'null_not_rejected'}},
               'selection': {'winner': 'MAAC', 'winner_basis': 'validation', 'superiority_claim': False}}
    (folder/tc.RESULTS_MD).write_bytes('# Resultados\n\n## 5.1 Auditoría\n\ntexto\n'.encode('utf-8'))
    results['markdown_sha256'] = hashlib.sha256((folder/tc.RESULTS_MD).read_bytes()).hexdigest()
    (folder/tc.RESULTS_JSON).write_text(json.dumps(results), encoding='utf-8')
    return folder


def _chapters(tmp_path, eol='\n'):
    folder = tmp_path/'chapters'
    folder.mkdir()
    for name in tc.TARGETS:
        text = f'# Capítulo\n\nantes\n\n{tc.START}\npendiente\n{tc.END}\n\ndespués\n'
        (folder/name).write_bytes(text.replace('\n', eol).encode('utf-8'))
    return folder


def test_replaces_only_the_marked_block(tmp_path):
    chapters = _chapters(tmp_path)
    report = tc.link_chapters(_results(tmp_path), chapters)
    assert report['status'] == 'complete' and sorted(report['written']) == sorted(tc.TARGETS)
    cap5 = (chapters/'cap5.md').read_text(encoding='utf-8')
    assert cap5.startswith('# Capítulo\n\nantes\n\n') and cap5.endswith('\n\ndespués\n')
    assert 'pendiente' not in cap5 and '## Resultados' in cap5 and '### 5.1 Auditoría' in cap5
    cap6 = (chapters/'cap6.md').read_text(encoding='utf-8')
    assert 'HE10 / HE11' in cap6 and 'se respalda la alternativa' in cap6 and '`MAAC`' in cap6
    assert 'campaign_x' in cap6 and 'INCOMPLETO' not in cap6


def test_idempotent(tmp_path):
    chapters, results = _chapters(tmp_path), _results(tmp_path)
    tc.link_chapters(results, chapters)
    first = {n: (chapters/n).read_bytes() for n in tc.TARGETS}
    assert tc.link_chapters(results, chapters)['written'] == []
    assert first == {n: (chapters/n).read_bytes() for n in tc.TARGETS}


def test_incomplete_results_leave_chapters_unchanged(tmp_path):
    chapters = _chapters(tmp_path)
    before = (chapters/'cap5.md').read_bytes()
    report = tc.link_chapters(_results(tmp_path, status='incomplete'), chapters)
    assert report['status'] == 'incomplete' and report['written'] == []
    assert (chapters/'cap5.md').read_bytes() == before


def test_allow_incomplete_labels_the_block(tmp_path):
    chapters = _chapters(tmp_path)
    tc.link_chapters(_results(tmp_path, status='incomplete'), chapters, allow_incomplete=True)
    assert 'no es un resultado confirmatorio' in (chapters/'cap1.md').read_text(encoding='utf-8')


def test_chapter_without_markers_is_not_edited(tmp_path):
    chapters = _chapters(tmp_path)
    (chapters/'cap7.md').write_text('# Capítulo 7\n\nsin marcadores\n', encoding='utf-8')
    report = tc.link_chapters(_results(tmp_path), chapters)
    assert report['skipped'] == {'cap7.md': 'markers absent or broken'} and report['status'] == 'incomplete'
    assert (chapters/'cap7.md').read_text(encoding='utf-8') == '# Capítulo 7\n\nsin marcadores\n'


def test_crlf_chapter_keeps_its_line_endings(tmp_path):
    chapters = _chapters(tmp_path, eol='\r\n')
    tc.link_chapters(_results(tmp_path), chapters)
    raw = (chapters/'cap5.md').read_bytes()
    assert b'\r\n' in raw and b'\n' not in raw.replace(b'\r\n', b'')


def test_missing_results_report_incomplete(tmp_path):
    report = tc.link_chapters(tmp_path/'nothing', _chapters(tmp_path))
    assert report['status'] == 'incomplete' and 'interpret' in report['reason']


def test_a_text_of_another_run_is_refused(tmp_path):
    # audit 2026-12-05: a new JSON beside an old text never reaches the chapters.
    chapters, results = _chapters(tmp_path), _results(tmp_path)
    before = {n: (chapters/n).read_bytes() for n in tc.TARGETS}
    (results/tc.RESULTS_MD).write_text('# Resultados de otra ejecución\n', encoding='utf-8')
    report = tc.link_chapters(results, chapters)
    assert report['status'] == 'incomplete' and 'markdown_sha256' in report['reason']
    assert {n: (chapters/n).read_bytes() for n in tc.TARGETS} == before
