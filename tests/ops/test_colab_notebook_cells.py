"""Colab overlay bundle, dependency lock and launch-tutorial cell contracts.

The only training notebook is examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb (owner
decision 2026-11-28); tools/colab/build_colab_bundle.py builds the ZIP its cell 1.2 applies.
The modular companion notebook and its generator were removed; their per-cell checks live
on in the tutorial tests below and in tests/fresh_training/test_tutorial_notebooks.py.
"""
import json
import re
import sys
import textwrap
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools.colab import build_colab_bundle as builder  # noqa: E402

MARKER = re.compile(r'^# \[C(\d+)\] ')
CONFIG = REPO/'configs/experiments/iquitos.yaml'


def _source(cell):
    return ''.join(cell['source']) if isinstance(cell['source'], list) else cell['source']


def test_bundle_alias_comes_from_config():
    config = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    identity = builder.campaign_identity(REPO)
    assert identity['alias'] == config['storage_alias']
    assert identity['campaign_id'] == config['campaign_id']
    assert identity['dataset_root'] == config['dataset_root']
    assert list(identity['splits']) == list(config['splits'])


def test_no_literal_alias_in_the_bundle_builder():
    assert 'iquitos_v5' not in Path(builder.__file__).read_text(encoding='utf-8')


def test_the_builder_refuses_a_revision_colab_cannot_check_out():
    # SPEC-015 D-M3-23: a '+' submodule (committed but not bumped) or an unpushed commit made cell 1.2 fail with
    # git exit 128 after the bundle was built; the builder now names each problem before building.
    def git(args, cwd):
        if args[:2] == ['git', 'submodule']:
            return ' 449a5008 CityLearn (v)\n+65ce7908 external/HARL (heads/x)\n'
        if args[:2] == ['git', 'status']:
            return ''
        return '' if args[-1] == '65ce7908' else '  origin/main\n'
    problems = builder.unpublished(REPO, 'aaaa1111', {'CityLearn': '449a5008', 'external/HARL': '65ce7908'}, run=git)
    assert problems == ['submodule external/HARL is not at its recorded commit (+)',
                        'external/HARL 65ce7908 is on no remote branch: push it (submodules before the parent)']
    assert builder.unpublished(REPO, 'aaaa1111', {'CityLearn': '449a5008'},
                               run=lambda a, c: '  origin/main\n' if a[:3] == ['git', 'branch', '-r'] else '') == []


def test_manifest_lists_every_bundled_file_with_sha256(tmp_path):
    import hashlib
    import zipfile
    bundle_path = tmp_path/'bundle.zip'
    builder.main(['--output', str(bundle_path), '--allow-unpublished'])
    with zipfile.ZipFile(bundle_path) as bundle:
        manifest = json.loads(bundle.read('colab_bundle_manifest.json'))
        members = {n for n in bundle.namelist() if not n.endswith('/')}
        assert set(manifest['files']) == members - {'colab_bundle_manifest.json', 'colab_session.py'}
        for name, digest in manifest['files'].items():
            assert hashlib.sha256(bundle.read(name)).hexdigest() == digest
        assert 'colab_session.py' in members
    for key in ('commit', 'submodules', 'dataset_hash', 'source_sha256', 'source_scope', 'campaign_id', 'alias'):
        assert key in manifest


@pytest.mark.parametrize('name', ['numpy', 'gymnasium', 'pettingzoo'])
def test_lock_resolves_the_simulator_stack_to_the_pinned_versions(name):
    # CityLearn needs numpy==1.23.5; a lock on another version describes an environment that cannot run it.
    pinned = re.search(rf'^{name}==(\S+)', (REPO/'requirements.txt').read_text(encoding='utf-8'), re.M).group(1)
    lock = (REPO/'uv.lock').read_text(encoding='utf-8')
    assert re.findall(rf'\nname = "{name}"\nversion = "([^"]+)"', lock) == [pinned]


def test_gym_stays_out_of_the_lock_so_it_cannot_pin_a_version_the_project_does_not_run():
    # uv cannot build gym==0.20.0; see [tool.uv] in pyproject.toml. requirements.txt pins it instead.
    assert re.search(r'^gym==0\.20\.0$', (REPO/'requirements.txt').read_text(encoding='utf-8'), re.M)
    assert '\nname = "gym"\n' not in (REPO/'uv.lock').read_text(encoding='utf-8')


def test_launch_tutorial_can_prepare_a_colab_runtime_with_insufficient_vram(capsys):
    tutorial = json.loads(builder.TUTORIAL.read_text(encoding='utf-8'))
    source = next(_source(cell) for cell in tutorial['cells'] if _source(cell).startswith('# 1.1 '))
    # The reference is the largest requirement of the campaign's algorithms (configs/algorithms/native.yaml). With the
    # factura_v21 algorithms (SPEC-015 D-M3-26) and reservations (D-M3-27) it is MATD3's 10 GiB of RAM and MAAC's
    # 4 GiB of VRAM.
    # Below it the cell warns with the measured figures and still prepares.
    config = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    native = yaml.safe_load((REPO/config['algorithm_config']).read_text(encoding='utf-8'))['algorithms']
    ram_ref = max(native[name]['runtime_requirements']['min_ram_gib'] for name in config['algorithms'])
    vram_ref = max(native[name]['runtime_requirements']['min_vram_gib'] for name in config['algorithms'])
    assert (ram_ref, vram_ref) == (10, 4)
    short = round(vram_ref - 0.51, 2)
    namespace = {'IN_COLAB': True, 'RAM_FREE_GIB': 80.56, 'VRAM_FREE_GIB': short}

    exec(compile(source, 'tutorial-1.1', 'exec'), namespace)

    assert namespace['COLAB_READY'] is True
    out = capsys.readouterr().out
    assert str(short) in out and f'{ram_ref} GiB de RAM y {vram_ref} GiB de VRAM' in out
    # At the reference the cell does not warn.
    namespace = {'IN_COLAB': True, 'RAM_FREE_GIB': float(ram_ref), 'VRAM_FREE_GIB': float(vram_ref)}
    exec(compile(source, 'tutorial-1.1', 'exec'), namespace)
    assert namespace['COLAB_READY'] is True and 'dentro de la referencia' in capsys.readouterr().out


def test_launch_tutorial_reports_a_blocked_stage_without_dispatching(capsys, tmp_path):
    from types import SimpleNamespace

    tutorial = json.loads(builder.TUTORIAL.read_text(encoding='utf-8'))
    source = next(_source(cell) for cell in tutorial['cells'] if _source(cell).startswith('# 7.2 '))
    source = source.replace('EXECUTE_STAGE = False', 'EXECUTE_STAGE = True').replace(
        "OWNER_DECISION = ''", "OWNER_DECISION = 'decision registrada'")
    # SPEC-018 D-18.29: this checks the per-stage path; the default launches the independent chains instead.
    assert 'INDEPENDENT_CHAINS = True' in source
    source = source.replace('INDEPENDENT_CHAINS = True', 'INDEPENDENT_CHAINS = False')
    phase = {'algorithms': ['HAPPO', 'MATD3', 'MAAC'], 'workers': 0,           # SPEC-015 D-M3-27: one phase
             'reasons': ['insufficient_resources:MAAC:vram']}

    def refuse_dispatch(*args, **kwargs):
        pytest.fail('A stage with zero workers must not dispatch')

    namespace = {'PROJECT_ROOT': tmp_path, 'PYTHON': sys.executable, 'IN_COLAB': True,
                 'SYNC_COMMAND': ['sync'], 'ARTIFACT_ROOT': tmp_path,
                 'cs': SimpleNamespace(run_cli=lambda *args, **kwargs: SimpleNamespace(
                     report={'phase_plan': {'pilot': [phase]}}), phase_plan_lines=lambda *args: [],
                     run_stage_with_sync=refuse_dispatch)}

    # The cell stops the chain with an error that names the blocked stage and its algorithms (WP-NB, 2026-12-04).
    with pytest.raises(RuntimeError, match='sin iniciar'):
        exec(compile(source, 'tutorial-7.2', 'exec'), namespace)

    assert namespace['STAGE_TRAINING_COMPLETE'] is False
    assert 'insufficient_resources:MAAC:vram' in capsys.readouterr().out


def test_launch_tutorial_contains_guarded_post_training_workflow():
    tutorial = json.loads(builder.TUTORIAL.read_text(encoding='utf-8'))
    workflow = {}
    for cell in tutorial['cells']:
        source = _source(cell)
        if cell['cell_type'] == 'code' and source.startswith('# [C'):
            match = MARKER.match(source)
            if match and match[1] in {'8', '9', '10', '11'}:
                workflow[match[1]] = source

    assert list(workflow) == ['9', '8', '10', '11']

    class InactiveCli:
        def __getattr__(self, name):
            pytest.fail(f'The default cells must not invoke {name}')

    namespace = {'cs': InactiveCli()}
    for marker, commands in {
        '9': ('evaluate',), '8': ('freeze',), '10': ('analyze', 'select'), '11': ('deliver',),
    }.items():
        source = workflow[marker]
        assert 'uc3m.application.pipeline' in source
        assert 'MANIFEST_PATH' in source and 'SYNC_COMMAND' in source
        assert all(f"'{command}'" in source for command in commands)
        exec(compile(source, f'tutorial-C{marker}', 'exec'), namespace)

    assert (namespace['EVAL_STAGE'], namespace['EVAL_SPLIT']) == ('pilot', 'validation_2024')


@pytest.mark.parametrize('gate, delivered, calls', [(None, False, 0), ('gate.json', True, 0), ('gate.json', False, 1)])
def test_a_closed_campaign_reads_the_final_test_and_delivers_once_without_edits(tmp_path, gate, delivered, calls):
    # Owner, 2027-01-01: everything left runs in one session, in order and without editing switches.
    from types import SimpleNamespace
    sources = [_source(c) for c in json.loads(builder.TUTORIAL.read_text(encoding='utf-8'))['cells']
               if c['cell_type'] == 'code']
    evaluation = next(s for s in sources if s.startswith('# [C9]'))
    delivery = next(s for s in sources if s.startswith('# [C11]'))
    launched = []
    closed = tmp_path/'analysis'/'confirm_test_2025'
    closed.mkdir(parents=True)
    (closed/'analysis_manifest.json').write_text('{}', encoding='utf-8')
    if delivered:
        (tmp_path/'drive'/'delivery').mkdir(parents=True)
    namespace = {'ARTIFACT_ROOT': tmp_path, 'DRIVE_ROOT': tmp_path/'drive'/'outputs', 'SYNC_COMMAND': ['sync'],
                 'MANIFEST_PATH': tmp_path/'m.json', 'PYTHON': 'python', 'PROJECT_ROOT': tmp_path, 'json': json,
                 'GATE_REPORT': gate,
                 'cs': SimpleNamespace(run_cli=lambda argv, **k: launched.append(argv) or SimpleNamespace(report={}))}
    exec(compile(evaluation, 'tutorial-8.3', 'exec'), namespace)
    assert (namespace['EVAL_STAGE'], namespace['EVAL_SPLIT']) == ('confirm', 'test_2025') and not launched
    exec(compile(delivery, 'tutorial-10.1', 'exec'), namespace)
    assert len(launched) == calls and all('deliver' in argv for argv in launched)


def test_the_clone_cell_refuses_a_bundle_without_the_evaluation_fix_before_anything_is_installed():
    # 2027-01-01: a reused Colab server kept its old ZIP in /content and the new notebook ran the old code.
    sys.path.insert(0, str(REPO/'tools/colab'))
    import colab_session
    source = next(_source(c) for c in json.loads(builder.TUTORIAL.read_text(encoding='utf-8'))['cells']
                  if c['cell_type'] == 'code' and _source(c).startswith('# 1.2  '))
    lines = source.splitlines()
    start = next(i for i, line in enumerate(lines) if "hasattr(cs, 'stage_environment')" in line)
    end = next(i for i, line in enumerate(lines) if 'VERSIÓN CORREGIDA' in line)
    check = compile(textwrap.dedent('\n'.join(lines[start:end + 1])), 'tutorial-1.2', 'exec')
    state = {'commit': '53c0b347' + '0' * 32, 'bundle_manifest': {'alias': 'a'}}
    with pytest.raises(RuntimeError, match='ZIP ANTIGUO .commit 53c0b347'):
        exec(check, {**state, 'cs': object()})
    exec(check, {**state, 'cs': colab_session})


def test_launch_tutorial_displays_all_kpi_catalog_sections():
    tutorial = json.loads(builder.TUTORIAL.read_text(encoding='utf-8'))
    catalog = yaml.safe_load((REPO/'configs/evaluation/kpis.yaml').read_text(encoding='utf-8'))
    summary = next(_source(cell) for cell in tutorial['cells'] if _source(cell).startswith('## Sección 8: KPIs'))
    source = next(_source(cell) for cell in tutorial['cells'] if '8.1  Catalogo de KPIs' in _source(cell))
    displayed = []

    exec(compile(source, 'tutorial-8.1', 'exec'), {'PROJECT_ROOT': REPO, 'display': displayed.append})

    table_rows = '\n'.join(line for line in summary.splitlines() if line.startswith('| **E'))
    assert re.findall(r'`([^`]+)`', table_rows) == catalog['primary_endpoints']
    assert len(displayed) == 3
    for frame, key in zip(displayed, ('definitions', 'citylearn_v3_kpis', 'thesis_indicators')):
        assert frame['name'].tolist() == [entry['name'] for entry in catalog[key]]
        assert not frame.isna().any().any()

    frame = displayed[0].set_index('name')
    assert frame.loc['bill_cost_total', 'axis'] == 'energy_cost'
    assert bool(frame.loc['bill_cost_total', 'primary'])
    assert not bool(frame.loc['import_energy', 'primary'])
    assert not bool(frame.loc['price_signal_deviation', 'primary'])
