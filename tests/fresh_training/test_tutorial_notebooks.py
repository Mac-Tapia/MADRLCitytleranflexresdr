"""T12-B: the three tutorial notebooks of examples_madrl_v3/ are reconnected to the CLI.

Owner decision 2026-11-01: the existing notebooks are kept (not recreated) and
only rewired. Training is launched only through the fresh campaign CLI
(governance/repository_layout.yaml, section ``launch``); a notebook never names a
retired launcher, a historical output root or a resume flag, and it never trains
by merely running all cells.
"""
import ast
import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import nbformat
import pytest
import yaml

REPO = Path(__file__).resolve().parents[2]
LAYOUT = yaml.safe_load((REPO/'governance/repository_layout.yaml').read_text(encoding='utf-8'))
NOTEBOOKS = ('examples_madrl_v3/madrl_citylearn_v3_cli.ipynb',
             'examples_madrl_v3/madrl_citylearn_v3_quickstart.ipynb',
             'examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb')
# load_environment.ipynb does not train or call the CLI; it is checked for format, retired names and current text
# (audit 2026-12-03: it loaded the forbidden 17-building dataset and the MASAC profile).
LOAD_ENVIRONMENT = 'examples_madrl_v3/load_environment.ipynb'
ALL_NOTEBOOKS = NOTEBOOKS + (LOAD_ENVIRONMENT,)
CLI_MODULE = 'uc3m.application.training.cli'
PIPELINE_MODULE = 'uc3m.application.pipeline'
CAMPAIGN_CONFIG = 'configs/experiments/iquitos.yaml'
FRESH_OUTPUTS = 'outputs/campaigns/'

# Retired names that are not plain paths of the registry (launch scripts that live
# in the protected dependency, flags and protocol names of the previous launcher).
RETIRED_PATTERNS = (
    r'(train|launch|monitor)_citylearn_v3_\w+\.(py|ps1)',
    r'\buc3m\.train\b(?!ing)', r'uc3m/train\.py',
    r'scripts/colab_', r'colab_a100_', r'colab_protocol_guard',
    r'launch_citylearn_v3_multiseed_campaign', r'scripts/benchmark_', r'benchmark_citylearn_v2',
    r'run_madrl_multicriteria_selection', r'generate_thesis_objective_evidence',
    r'compare_citylearn_v2_vs_v3_madrl', r'--resume', r'--skip-completed', r'two_phase_happo_masac',
    r'outputs/madrl_v3_', r'madrl_v3_\d', r'rescued_happo', r'latest_colab_output_root',
    r'latest_visible_training_output_root', r'thesis_objective_evidence',
    r'citylearn_v2_original_benchmark', r'colab_project_context', r'dataset_cache',
    r'citylearn_iquitos_2023_2025', r'DEFAULT_17_BUILDING_EV_SCHEMA', r'make_citylearn_v3_project_env',
    r'citylearn_v3_madrl',
)
RETIRED_SEEDS = re.compile(r'(?<![\w.])(42|123|456)(?![\w.])')
RETIRED_DESIGN = re.compile(r'4\s*[x×]\s*3\s*[x×]\s*3(?!\d)')
REPO_PATH = re.compile(r"(?<![\w./-])((?:CityLearn|configs|data|docs|examples_madrl_v3|external|governance|outputs"
                       r"|scripts|specs|tests|tools|uc3m)/[\w./-]*)")


def _registry_retired():
    names = list(LAYOUT['launch']['retired']) + list(LAYOUT['retired_historical_roots'].values())
    names += list(LAYOUT['forbidden_input_roots']) + list(LAYOUT.get('forbidden_pointer_names') or [])
    return [name.rstrip('/') for name in names]


def _load(relative):
    return json.loads((REPO/relative).read_text(encoding='utf-8'))


def _source(cell):
    source = cell['source']
    return source if isinstance(source, str) else ''.join(source)


def _code(notebook):
    return [_source(c) for c in notebook['cells'] if c['cell_type'] == 'code']


def _uncommented(source):
    return [line for line in source.splitlines() if not line.lstrip().startswith(('#', '!', '%'))]


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_valid_nbformat4_without_outputs(relative):
    raw = (REPO/relative).read_bytes()
    raw.decode('utf-8')
    notebook = nbformat.reads(raw.decode('utf-8'), as_version=4)
    nbformat.validate(notebook)
    assert notebook.nbformat == 4
    raw_cells = json.loads(raw.decode('utf-8'))['cells']
    ids = [cell.get('id') for cell in raw_cells]
    if notebook.nbformat_minor >= 5:  # nbformat 4.5 requires a unique id per cell
        assert all(ids) and len(set(ids)) == len(ids), relative
    for cell in notebook.cells:
        if cell.cell_type == 'code':
            assert cell.outputs == [] and cell.execution_count is None, relative


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_every_code_cell_compiles(relative):
    for index, source in enumerate(_code(_load(relative))):
        text = '\n'.join('' if line.lstrip().startswith(('!', '%')) else line for line in source.splitlines())
        compile(text, f'{relative}#code{index}', 'exec')


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_no_retired_launcher_root_or_resume_flag(relative):
    notebook = _load(relative)
    offenders = []
    for index, cell in enumerate(notebook['cells']):
        text = _source(cell)
        offenders += [(index, p) for p in RETIRED_PATTERNS if re.search(p, text)]
        offenders += [(index, name) for name in _registry_retired() if name in text]
    assert offenders == []


@pytest.mark.parametrize('relative', NOTEBOOKS)
def test_training_invocations_go_through_the_campaign_cli(relative):
    # A cell invokes a stage when an uncommented line names --stage. The post-training
    # pipeline (uc3m.application.pipeline evaluate/freeze/...) also takes --stage to pick
    # which finished stage it reads; it never trains, so it is checked apart.
    code = _code(_load(relative))
    stage_cells = [s for s in code if any('--stage' in line for line in _uncommented(s))]
    training_cells = [s for s in stage_cells if PIPELINE_MODULE not in s]
    assert training_cells, f'{relative} must show how the campaign CLI is called'
    for source in training_cells:
        assert CLI_MODULE in source and CAMPAIGN_CONFIG in source
    for source in stage_cells:
        assert 'native_entrypoint' not in source
    assert (REPO/CAMPAIGN_CONFIG).is_file()
    assert (REPO/(CLI_MODULE.replace('.', '/') + '.py')).is_file()


@pytest.mark.parametrize('relative', NOTEBOOKS)
def test_execute_is_only_an_explicit_opt_in(relative):
    for source in _code(_load(relative)):
        live = [line for line in _uncommented(source) if '--execute' in line]
        if not live:
            continue
        assert re.search(r'^EXECUTE_STAGE\s*=\s*False\b', source, re.MULTILINE), 'execution flag must default to False'
        # Every '--execute' literal sits inside an if/elif whose test reads EXECUTE_STAGE,
        # even when the call spans several lines.
        assert _unguarded_execute(source) == [], live


def _unguarded_execute(source):
    tree = ast.parse('\n'.join('' if line.lstrip().startswith(('!', '%')) else line
                               for line in source.splitlines()))
    guarded = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.If, ast.IfExp)) and any(isinstance(n, ast.Name) and n.id == 'EXECUTE_STAGE'
                                                         for n in ast.walk(node.test)):
            for child in (node.body if isinstance(node, ast.If) else [node.body]):
                guarded |= {id(n) for n in ast.walk(child)}
    return [node.lineno for node in ast.walk(tree)
            if isinstance(node, ast.Constant) and node.value == '--execute' and id(node) not in guarded]


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_referenced_repository_paths_exist(relative):
    missing = []
    for source in _code(_load(relative)):
        for match in REPO_PATH.findall(source):
            path = match.rstrip('./')
            if path.startswith(FRESH_OUTPUTS.rstrip('/')):
                continue
            if not (REPO/path).exists():
                missing.append(path)
    assert missing == []


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_markdown_states_the_fresh_campaign_design(relative):
    for cell in _load(relative)['cells']:
        if cell['cell_type'] != 'markdown':
            continue
        text = _source(cell)
        assert not RETIRED_SEEDS.search(text), text[:200]
        assert not RETIRED_DESIGN.search(text), text[:200]


def test_tutorial_has_a_single_setup_cell():
    # The tutorial is the only training notebook (owner decision 2026-11-28).
    sources = _code(_load(NOTEBOOKS[2]))
    assert sum('# 1.3 Instalar dependencias' in s for s in sources) == 1


def test_tutorial_launch_uses_uploaded_bundle_and_campaign_sync():
    sources = _code(_load(NOTEBOOKS[2]))
    checkout = next(s for s in sources if '1.2  Clonar' in s)
    assert '/content/colab_modular_overlay.zip' in checkout
    assert 'files.upload()' not in checkout
    assert checkout.index('verify_remote_revision()\n') < checkout.index('cs.apply_overlay(')
    stage = next(s for s in sources if 'EXECUTE_STAGE = False' in s)
    # The pilot is the first stage; later stages change only RUN_STAGE in this same cell.
    assert re.search(r"^RUN_STAGE = 'pilot'", stage, re.MULTILINE)
    assert sum('EXECUTE_STAGE = False' in s for s in sources) == 1
    assert '--owner-authorized' in stage and 'run_stage_with_sync' in stage
    assert 'copytree' not in stage
    assert any('drive_root(' in s and "'--restore'" in s for s in sources)


def test_tutorial_first_drive_restore_creates_the_campaign_folder(tmp_path):
    from tools.colab.colab_session import drive_root
    from uc3m.application.training.drive_sync import restore_finished_attempts

    campaign_id = 'fresh_test'
    alias = 'trial_test'
    config = {'campaign_id': campaign_id, 'storage_alias': alias,
              'dataset_root': 'dataset', 'algorithms': ['HAPPO'], 'stages': {'hpo': {}}}
    config_path = tmp_path / CAMPAIGN_CONFIG
    config_path.parent.mkdir(parents=True)
    config_path.write_text(yaml.safe_dump(config), encoding='utf-8')
    dataset = tmp_path / 'dataset'
    dataset.mkdir()
    (dataset / 'dataset_acceptance.json').write_text(
        json.dumps({'dataset_verified': True, 'dataset_hash': 'expected'}), encoding='utf-8',
    )
    client = Mock()
    client.project_python.return_value = 'remote-python'
    client.drive_root.side_effect = drive_root

    seen = {}

    def restore(command, *, cwd, allowed=(0,)):
        seen['allowed'] = allowed
        artifacts = Path(command[command.index('--artifacts') + 1])
        drive = Path(command[command.index('--drive') + 1])
        return SimpleNamespace(report=restore_finished_attempts(drive, artifacts, campaign_id))

    client.run_cli.side_effect = restore
    cell = next(s for s in _code(_load(NOTEBOOKS[2])) if 'restored = cs.run_cli' in s)
    bundle = {'campaign_id': campaign_id, 'alias': alias, 'dataset_root': 'dataset', 'dataset_hash': 'expected'}
    state = {'IN_COLAB': True, 'PROJECT_DIR': str(tmp_path), 'PROJECT_PYTHON': 'remote-python',
             'cs': client, 'bundle_manifest': bundle, 'DRIVE_BASE': tmp_path / 'drive'}
    exec(cell, dict(state))
    assert (drive_root(tmp_path / 'drive', alias, campaign_id) / '.sync.lock').is_file()
    # D-M3-23: exit 2 with only rejected Drive entries is shown and the session goes on (before, run_cli raised
    # on exit 2 and the 'rejected' branch never ran); a refusal or a local conflict still stops the cell.
    assert 2 in seen['allowed']
    report = {'restored_complete': [], 'restored_inprogress': [], 'conflicts': [],
              'rejected': {'hpo_screen/happo/e1/config_02/seed_901/try_01': ['inprogress_checkpoint_unverified']}}
    client.run_cli.side_effect = lambda command, **kwargs: SimpleNamespace(report=report)
    exec(cell, dict(state))
    report['conflicts'] = ['hpo_screen/happo/e1/config_02/seed_901/try_01']
    with pytest.raises(RuntimeError, match='conflictos'):
        exec(cell, dict(state))


def test_tutorial_reports_free_memory_against_the_campaign_reference_before_colab_setup(capsys):
    # Commit 97a849de: preparation continues below the reference; the CLI refuses
    # per phase (insufficient_resources) before training. The cell reports the shortfall.
    # SPEC-015 D-M3-26/D-M3-27: the reference is the largest requirement among the campaign's algorithms.
    native = yaml.safe_load((REPO / 'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']
    campaign = yaml.safe_load((REPO / CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    requirements = [native[name]['runtime_requirements'] for name in campaign['algorithms']]
    ram = max(r['min_ram_gib'] for r in requirements)
    vram = max(r.get('min_vram_gib') or max(r['min_vram_gib_by_rnn_hidden_dim'].values()) for r in requirements)
    cell = next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith('# 1.1 '))
    for available_ram, available_vram in ((ram - 1, vram), (ram, vram - 1), (ram, None)):
        state = {'IN_COLAB': True, 'RAM_FREE_GIB': available_ram, 'VRAM_FREE_GIB': available_vram}
        exec(cell, state)
        assert state['COLAB_READY']
        assert f'{ram} GiB de RAM y {vram} GiB de VRAM' in capsys.readouterr().out
    state = {'IN_COLAB': True, 'RAM_FREE_GIB': ram, 'VRAM_FREE_GIB': vram}
    exec(cell, state)
    assert state['COLAB_READY'] and 'dentro de la referencia' in capsys.readouterr().out


def test_tutorial_copies_the_bundle_from_drive_before_the_verified_checkout(tmp_path, monkeypatch, capsys):
    import sys
    import types

    sources = _code(_load(NOTEBOOKS[2]))
    index = next(i for i, s in enumerate(sources) if s.startswith('# 1.1b '))
    assert sources[index - 1].startswith('# 1.1 ') and sources[index + 1].startswith('# 1.2 ')
    cell = sources[index]
    assert 'files.upload()' not in cell
    # Local kernel: nothing to fetch.
    exec(cell, {'IN_COLAB': False})
    assert 'no se necesita el ZIP' in capsys.readouterr().out
    # The alias the cell searches is the storage_alias of the campaign configuration.
    alias = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['storage_alias']
    assert f"CAMPAIGN_ALIAS = '{alias}'" in cell
    content = tmp_path / 'content'
    drive_folder = content / 'drive/MyDrive/MADRL_campaigns'
    drive_folder.mkdir(parents=True)
    google = types.ModuleType('google')
    colab = types.ModuleType('google.colab')
    colab.drive = types.SimpleNamespace(mount=lambda path: None)
    google.colab = colab
    monkeypatch.setitem(sys.modules, 'google', google)
    monkeypatch.setitem(sys.modules, 'google.colab', colab)
    patched = cell.replace("'/content/", f"'{content.as_posix()}/")
    target = content / 'colab_modular_overlay.zip'

    def bundle(path, campaign_alias, tag):
        import zipfile
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('colab_bundle_manifest.json', json.dumps({'alias': campaign_alias}))
            archive.writestr('tag.txt', tag)

    def tag():
        import zipfile
        with zipfile.ZipFile(target) as archive:
            return archive.read('tag.txt').decode()

    # A ZIP of a previous campaign in Drive is never taken.
    bundle(drive_folder / 'iquitos_factura_v7_706ad2c5_colab_modular_overlay.zip', 'iquitos_factura_v7', 'old')
    with pytest.raises(FileNotFoundError, match='BUNDLE_IN_DRIVE'):
        exec(patched, {'IN_COLAB': True})
    # Colab without the ZIP: the single bundle of this campaign in Drive is copied.
    bundle(drive_folder / f'{alias}_abc12345_colab_modular_overlay.zip', alias, 'drive')
    exec(patched, {'IN_COLAB': True})
    assert tag() == 'drive'
    # A bundle uploaded to /content with its descriptive name is preferred to Drive.
    target.unlink()
    bundle(content / f'{alias}_abc12345_colab_modular_overlay.zip', alias, 'uploaded')
    exec(patched, {'IN_COLAB': True})
    assert tag() == 'uploaded'
    # A browser-renamed upload ('... (1).zip') is found by its manifest, never one of another campaign.
    target.unlink()
    (content / f'{alias}_abc12345_colab_modular_overlay.zip').unlink()
    bundle(content / 'iquitos_factura_v8_b852bd52_colab_modular_overlay (1).zip', 'iquitos_factura_v8', 'v8')
    bundle(content / f'{alias}_abc12345_colab_modular_overlay (1).zip', alias, 'renamed-upload')
    exec(patched, {'IN_COLAB': True})
    assert tag() == 'renamed-upload'
    (content / f'{alias}_abc12345_colab_modular_overlay (1).zip').unlink()
    (content / 'iquitos_factura_v8_b852bd52_colab_modular_overlay (1).zip').unlink()
    bundle(content / f'{alias}_abc12345_colab_modular_overlay.zip', alias, 'uploaded')
    # A ZIP left in /content by an earlier campaign is discarded, not reused by cell 1.2.
    bundle(target, 'iquitos_factura_v8', 'stale')
    exec(patched, {'IN_COLAB': True})
    assert tag() == 'uploaded' and 'Se descarta' in capsys.readouterr().out
    # A file named like this campaign whose manifest names another one is refused.
    target.unlink()
    (content / f'{alias}_abc12345_colab_modular_overlay.zip').unlink()
    bundle(drive_folder / f'{alias}_abc12345_colab_modular_overlay.zip', 'iquitos_factura_v8', 'renamed')
    with pytest.raises(ValueError, match='no es un ZIP de la campaña'):
        exec(patched, {'IN_COLAB': True})
    assert not target.exists()
    # Two bundles of this campaign in Drive: it refuses instead of guessing.
    bundle(drive_folder / f'{alias}_def67890_colab_modular_overlay.zip', alias, 'other')
    with pytest.raises(FileNotFoundError, match='BUNDLE_IN_DRIVE'):
        exec(patched, {'IN_COLAB': True})


def test_tutorial_drive_cleanup_keeps_only_the_current_campaign(tmp_path, capsys):
    import zipfile

    sources = _code(_load(NOTEBOOKS[2]))
    index = next(i for i, s in enumerate(sources) if s.startswith('# 1.5b '))
    assert sources[index - 1].startswith('# 1.5 ') and sources[index + 1].startswith('# 2.1 ')
    cell = sources[index]
    # Owner request 2026-11-28: the cell cleans Drive without edits; it keeps the current campaign.
    assert re.search(r'^CLEAN_DRIVE = True\b', cell, re.MULTILINE)
    cell = re.sub(r'^CLEAN_DRIVE = True\b', 'CLEAN_DRIVE = False', cell, count=1, flags=re.MULTILINE)
    # The restart of the current campaign is tested apart; here its results must stay.
    cell = re.sub(r'^RESTART_CAMPAIGN = True\b', 'RESTART_CAMPAIGN = False', cell, count=1, flags=re.MULTILINE)
    exec(cell, {'IN_COLAB': False})
    assert 'no hay Drive que limpiar' in capsys.readouterr().out

    alias, campaign_id = 'iquitos_factura_v9', 'fresh_iquitos_20261128_factura_v9'
    my_drive = tmp_path / 'MyDrive'
    campaigns = my_drive / 'MADRL_campaigns'

    def bundle(path, campaign):
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr('colab_bundle_manifest.json', json.dumps({'alias': alias, 'campaign_id': campaign}))

    def touch(path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('x', encoding='utf-8')

    keep = [campaigns / alias / campaign_id / 'outputs/pilot/a1/result.json',
            campaigns / alias / campaign_id / 'figures/f.png']
    for path in keep:
        touch(path)
    bundle(campaigns / f'{alias}_9b10130e_colab_modular_overlay.zip', campaign_id)
    old = [campaigns / alias / 'fresh_iquitos_old' / 'outputs/x.json',
           campaigns / 'iquitos_factura_v8' / 'fresh_v8' / 'outputs/y.json',
           my_drive / 'MADRL_CityLearn_v3/run/z.pt', my_drive / 'MADRL_modular_training/m.json',
           my_drive / 'MADRLCitytleranflexresdr/outputs/r.json', my_drive / 'outputs/madrl_v3_run/c.pt']
    for path in old:
        touch(path)
    bundle(campaigns / f'{alias}_aaaaaaaa_colab_modular_overlay.zip', 'fresh_iquitos_old')
    bundle(campaigns / 'iquitos_factura_v8_b852bd52_colab_modular_overlay.zip', 'fresh_v8')
    unrelated = [my_drive / 'outputs/otro_proyecto/n.txt', my_drive / 'MADRLCitytleranflexresdr/notas.txt',
                 my_drive / 'Colab Notebooks/t.ipynb']
    for path in unrelated:
        touch(path)
    state = {'IN_COLAB': True, 'DRIVE_BASE': campaigns,
             'bundle_manifest': {'alias': alias, 'campaign_id': campaign_id}}
    # Listing only: nothing is deleted while CLEAN_DRIVE is False.
    exec(cell, state)
    assert len(state['plan']) == 8 and all(p.exists() for p in old)
    assert 'CLEAN_DRIVE = True' in capsys.readouterr().out
    exec(cell.replace('CLEAN_DRIVE = False', 'CLEAN_DRIVE = True', 1), state)
    assert 'Papelera' in capsys.readouterr().out
    assert all(p.exists() for p in keep + unrelated)
    assert (campaigns / f'{alias}_9b10130e_colab_modular_overlay.zip').is_file()
    assert sorted(p.name for p in campaigns.iterdir()) == [alias, f'{alias}_9b10130e_colab_modular_overlay.zip']
    assert [p.name for p in (campaigns / alias).iterdir()] == [campaign_id]
    assert not any(p.exists() for p in old)
    # A second run finds nothing left to clean; without finished attempts there is no projection yet.
    exec(cell, state)
    out = capsys.readouterr().out
    assert 'ya está limpio' in out and 'GiB libres' in out and 'tras el piloto' in out
    # Finished pilot attempts in Drive give the per-algorithm size and the projection per stage.
    pilot = campaigns / alias / campaign_id / 'outputs/pilot'
    for algorithm, size in (('HAPPO', 2**20), ('MAAC', 3 * 2**20)):
        root = pilot / algorithm.lower()
        root.mkdir(parents=True)
        for name in ('attempt.json', 'completion.json'):
            (root / name).write_text('{}', encoding='utf-8')
        (root / 'resolved_treatment.json').write_text(json.dumps({'algorithm': algorithm}), encoding='utf-8')
        (root / 'policy.pt').write_bytes(b'0' * size)
    project = tmp_path / 'project'
    stages = project / 'outputs/campaigns' / alias / 'stages'
    stages.mkdir(parents=True)
    plan = {'pilot': ['HAPPO', 'MAAC'], 'hpo': ['HAPPO'] * 1024 + ['MAAC'] * 1024, 'confirm': ['MATD3']}
    for stage, algorithms in plan.items():
        (stages / f'{stage}.json').write_text(json.dumps(
            {'stage': stage, 'treatments': [{'algorithm': a} for a in algorithms]}), encoding='utf-8')
    exec(cell, {**state, 'PROJECT_DIR': str(project)})
    out = capsys.readouterr().out
    assert 'HAPPO: 1 intentos' in out and 'MAAC: 1 intentos' in out
    assert 'hpo: 4.0 GiB previstos' in out
    assert 'confirm: sin medida de todos sus algoritmos' in out


def test_tutorial_standing_authorization_covers_the_pilot_screen_and_hpo_of_this_campaign():
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    head = stage[:stage.index('stage_command =')]
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']

    def state(run_stage, campaign_id, in_colab):
        namespace = {'CAMPAIGN_ID': campaign_id, 'IN_COLAB': in_colab}
        exec(head.replace("RUN_STAGE = 'pilot'", f"RUN_STAGE = '{run_stage}'", 1), namespace)
        return namespace['EXECUTE_STAGE'], namespace['OWNER_DECISION']

    execute, decision = state('pilot', campaign, True)
    assert execute is True and 'Piloto' in decision and 'autorizado por el propietario' in decision
    # Owner 2026-12-03 (SPEC-015 D-M3-24): the screening and the HPO of this campaign follow a pilot that passes the
    # learning gate, without a cut (successive halving, SPEC-015 D-M3-12).
    execute, decision = state('hpo_screen', campaign, True)
    assert execute is True and 'Cribado HPO' in decision and 'autorizado por el propietario' in decision
    execute, decision = state('hpo', campaign, True)
    assert execute is True and 'HPO' in decision and 'autorizada por el propietario' in decision
    for later in ('confirm', 'sensitivity'):   # C9 and C8 choose the configuration first
        assert state(later, campaign, True) == (False, '')
    assert state('pilot', 'fresh_other_campaign', True) == (False, '')
    assert state('pilot', campaign, False) == (False, '')   # a local kernel never trains


def test_tutorial_monitor_survives_read_errors_and_flags_an_idle_pool(tmp_path, capsys):
    # D-M3-23: a file vanishing during the walk killed the monitor thread silently, and a pool that admitted
    # nothing showed every attempt as 'en cola' with no end. The monitor reports the error and keeps going,
    # and flags the time with attempts pending and none training.
    import time
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    namespace = {'CAMPAIGN_ID': 'x', 'IN_COLAB': False}
    exec(stage[:stage.index('stage_command =')], namespace)
    calls = []

    def lines(root, stage_name):
        calls.append(1)
        if len(calls) == 1:
            raise FileNotFoundError('child.log')
        return ['  HAPPO  seed_901/try_01 en cola       1.0 min | ']

    namespace['stage_progress_lines'] = lines
    namespace['IDLE_ALERT_MINUTES'] = 0
    stop = namespace['start_progress_monitor'](tmp_path, 'hpo_screen', 0.05)
    deadline, out = time.monotonic() + 10, ''
    while 'AVISO: ningún intento entrena' not in out and time.monotonic() < deadline:
        time.sleep(0.05)
        out += capsys.readouterr().out
    stop.set()
    time.sleep(0.5)   # the thread ends its last report before the next test reads the output
    out += capsys.readouterr().out
    assert 'lectura fallida (FileNotFoundError' in out
    assert 'AVISO: ningún intento entrena' in out and '1 pendientes' in out


def test_tutorial_stage_cell_reports_progress_while_training(tmp_path, capsys):
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    assert 'monitor = start_progress_monitor(ARTIFACT_ROOT, RUN_STAGE, MONITOR_SECONDS)' in stage
    assert stage.index('start_progress_monitor(ARTIFACT_ROOT') < stage.index('cs.run_stage_with_sync(')
    assert 'monitor.set()' in stage[stage.index('cs.run_stage_with_sync('):]
    namespace = {'CAMPAIGN_ID': 'x', 'IN_COLAB': False}
    exec(stage[:stage.index('stage_command =')], namespace)
    for algorithm, done, log in (('HAPPO', True, 'episode 3/3 reward -1.2\n'), ('MAAC', False, 'step 4000\nepisode 1/3\n\n')):
        attempt = tmp_path / 'pilot' / algorithm.lower() / 'try_01'
        attempt.mkdir(parents=True)
        (attempt / 'attempt.json').write_text('{}', encoding='utf-8')
        (attempt / 'resolved_treatment.json').write_text(json.dumps({'algorithm': algorithm, 'stage': 'pilot'}),
                                                         encoding='utf-8')
        (attempt / 'child.log').write_text(log, encoding='utf-8')
        if done:
            (attempt / 'completion.json').write_text('{"training_complete": true, "reasons": []}', encoding='utf-8')
    other = tmp_path / 'hpo' / 'maac' / 'try_01'
    other.mkdir(parents=True)
    (other / 'attempt.json').write_text('{}', encoding='utf-8')
    (other / 'resolved_treatment.json').write_text(json.dumps({'algorithm': 'MAAC', 'stage': 'hpo'}), encoding='utf-8')
    # An attempt stopped before a relaunch: no resolved_treatment.json, child.log silent for 30 min.
    import os
    import time
    stopped = tmp_path / 'pilot' / 'matd3' / 'e1' / 'seed_901' / 'try_01'
    stopped.mkdir(parents=True)
    (stopped / 'attempt.json').write_text('{}', encoding='utf-8')
    (stopped / 'child.log').write_text('action_space:\n', encoding='utf-8')
    old = time.time() - 30 * 60
    os.utime(stopped / 'child.log', (old, old))
    rows = namespace['stage_progress_lines'](tmp_path, 'pilot')
    assert len(rows) == 3
    # A finished attempt is closed: it shows how long it ran, never minutes that keep growing.
    assert 'HAPPO' in rows[0] and ' terminado ' in rows[0] and 'cerrado, duró' in rows[0]
    assert 'última actividad' not in rows[0]
    assert 'MAAC' in rows[1] and ' entrenando ' in rows[1] and rows[1].endswith('episode 1/3')
    assert rows[2].lstrip().startswith('MATD3') and ' sin actividad ' in rows[2] and 'hace 30.0 min' in rows[2]
    # MATD3 writes its steps only to live_progress.json: an advancing global_step is activity even with a
    # silent child.log, and a frozen one is not, however recently the heartbeat rewrote the file.
    live = stopped / 'outputs' / 'live_progress.json'
    live.parent.mkdir()

    def beat(step):
        live.write_text(json.dumps({'global_step': step, 'episode_step': 4380, 'episode_time_steps': 8760,
                                    'completed_episode_count': 1, 'fps': 73.0,
                                    'live_status': 'matd3_backend_training'}), encoding='utf-8')
        os.utime(live, (old, old))
    beat(13140)
    namespace['_STEP_SEEN'].clear()
    first = namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    assert ' sin actividad ' in first and 'ep 1 hechos, paso 4380/8760, gs 13140, 73 pasos/s' in first
    assert 'fin del episodio en ~1 min' in first
    # With the frozen stage plan the row draws a bar over the attempt's episodes.
    (tmp_path / 'stages').mkdir()
    (tmp_path / 'stages' / 'pilot.json').write_text(json.dumps({'stage': 'pilot', 'treatments': [
        {'treatment_id': 'pilot/matd3/e1/seed_901', 'episodes': 3, 'episode_time_steps': 8760}]}), encoding='utf-8')
    namespace['_STEP_SEEN'].clear()
    bar = namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    assert '[##########..........]  50.0 % · episodio 2/3, paso 4380/8760, gs 13140, 73 pasos/s' in bar
    assert 'fin del episodio en ~1 min, fin del intento en ~3 min' in bar

    # Pilot log of 2026-11-30: when an episode closes, completed_episode_count already counts it while
    # episode_step stays at episode_time_steps. The bar must not count that episode twice (it jumped to
    # 66.7 % and back to 35 %), and steps logged after the last training episode are a closing phase.
    def boundary(step, episode_step, completed):
        live.write_text(json.dumps({'global_step': step, 'episode_step': episode_step, 'episode_time_steps': 8760,
                                    'completed_episode_count': completed, 'fps': 73.0}), encoding='utf-8')
        namespace['_STEP_SEEN'].clear()
        return namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    closed = boundary(8759, 8760, 1)
    assert '[#######.............]  33.3 % · episodio 1/3 cerrado, gs 8759' in closed
    assert 'fin del episodio' not in closed and 'fin del intento en ~4 min' in closed
    second = boundary(17519, 8760, 2)
    assert ' 66.7 % · episodio 2/3 cerrado' in second and '100.0 %' not in second
    after = boundary(26780, 500, 3)
    assert '[####################] 100.0 % · 3/3 episodios completos, cierre en curso (paso 500/8760, gs 26780)' in after
    assert 'fin del episodio' not in after and 'fin del intento' not in after
    beat(13200)
    moving = namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    assert ' entrenando ' in moving and 'gs 13200' in moving and moving.endswith('action_space:')
    os.utime(live, None)   # heartbeat only: same step, fresh file
    namespace['_STEP_SEEN'][stopped] = (13200, old)
    frozen = namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    assert ' sin actividad ' in frozen
    live.unlink()
    namespace['_STEP_SEEN'].clear()
    # hpo_screen of factura_v18: folders are config_NN in order of arrival, the plan names candidates cN and
    # attempt.json keeps another id. Rows of one seed are told apart by config_NN, and the bar uses the episodes
    # every candidate of the algorithm shares (the row showed 'ep 4 hechos' without a bar or remaining time).
    (tmp_path / 'stages' / 'hpo_screen.json').write_text(json.dumps({'stage': 'hpo_screen', 'treatments': [
        {'treatment_id': f'hpo_screen/maac/e1/c{i}/seed_902', 'algorithm': 'MAAC', 'episodes': 7,
         'episode_time_steps': 8760} for i in (1, 2)]}), encoding='utf-8')
    for config in ('config_01', 'config_02'):
        screen = tmp_path / 'hpo_screen' / 'maac' / 'e1' / config / 'seed_902' / 'try_01'
        (screen / 'outputs').mkdir(parents=True)
        (screen / 'attempt.json').write_text(json.dumps({'treatment_id': 'maac-e1-s902-5d0e0bb5bad0'}),
                                             encoding='utf-8')
        (screen / 'outputs' / 'live_progress.json').write_text(json.dumps(
            {'global_step': 39540, 'episode_step': 4500, 'episode_time_steps': 8760, 'completed_episode_count': 4,
             'fps': 5.0}), encoding='utf-8')
    screen_rows = namespace['stage_progress_lines'](tmp_path, 'hpo_screen')
    assert [r.split()[1] for r in screen_rows] == ['config_01/seed_902/try_01', 'config_02/seed_902/try_01']
    assert '64.5 % · episodio 5/7, paso 4500/8760, gs 39540, 5 pasos/s' in screen_rows[0]
    assert 'fin del episodio en ~14 min, fin del intento en ~73 min' in screen_rows[0]
    namespace['_STEP_SEEN'].clear()
    # The first report is printed at once, not after the interval.
    import time
    stop = namespace['start_progress_monitor'](tmp_path, 'pilot', 3600)
    deadline = time.monotonic() + 10
    out = ''
    while '[avance' not in out and time.monotonic() < deadline:
        time.sleep(0.05)
        out += capsys.readouterr().out
    stop.set()
    assert '[avance' in out and ('1 terminados, 0 infactibles, 0 fallidos, 1 entrenando, 0 en cola, '
                                 '1 sin actividad') in out
    # The 2026-12-01 runtime stopped with no Python error and only the GPU on record: host RAM and local disk are
    # printed too (unreadable off Colab, never an exception).
    assert re.search(r'· GPU [^·]+· RAM (sin lectura|[\d.]+/[\d.]+ GiB), disco (sin lectura|libre \d+ GiB)', out)
    assert '0 fallidos' in out
    # D-M3-21: completion.json also closes a failed attempt (on 2026-12-01 three OOM-killed attempts showed as
    # 'terminado'); only a training_complete decision is 'terminado', any other is 'falló' with its reasons.
    failed = tmp_path / 'hpo_screen' / 'maac' / 'e1' / 'config_02' / 'seed_902' / 'try_01'
    (failed / 'completion.json').write_text('{"training_complete": false, "reasons": ["evidence_not_persisted"]}',
                                            encoding='utf-8')
    namespace['_STEP_SEEN'].clear()
    screen_rows = namespace['stage_progress_lines'](tmp_path, 'hpo_screen')
    assert ' falló ' in screen_rows[1] and "motivo ['evidence_not_persisted']" in screen_rows[1]
    assert ' terminado ' not in screen_rows[1]
    # D-M3-23: in a tuning stage a refusal only by a scientific criterion is an infeasible candidate, not a failure.
    (failed / 'completion.json').write_text(
        '{"training_complete": false, "reasons": ["constraint_terms_dominate_weighted_axes"]}', encoding='utf-8')
    infeasible = namespace['stage_progress_lines'](tmp_path, 'hpo_screen')[1]
    assert ' infactible ' in infeasible and ' falló ' not in infeasible
    (failed / 'completion.json').write_text('{"training_complete": false, "reasons": ["evidence_not_persisted"]}',
                                            encoding='utf-8')
    # factura_v19 relaunch of 2026-12-02: attempts restored from Drive showed as 'sin actividad' (74 min) before
    # the CLI relaunched them, and drive_sync's staging folder 'try_01.restoring_<id>' was listed as an attempt.
    # An attempt whose last segment started before this cell ran waits for its relaunch ('en cola'); one
    # relaunched in this run that stops advancing is 'sin actividad'; staging folders are not attempts.
    from datetime import datetime, timezone
    waiting = tmp_path / 'hpo_screen' / 'happo' / 'e1' / 'config_02' / 'seed_901' / 'try_01'
    waiting.mkdir(parents=True)
    (waiting / 'attempt.json').write_text('{}', encoding='utf-8')
    (waiting / 'child.log').write_text('action_space:\n', encoding='utf-8')
    os.utime(waiting / 'child.log', (old, old))
    before = datetime.fromtimestamp(namespace['_MONITOR_STARTED_AT'] - 3 * 3600, timezone.utc).isoformat()
    (waiting / 'segments.jsonl').write_text(json.dumps({'started_at': before, 'resumed_from_episode': None}) + '\n',
                                            encoding='utf-8')
    staging = waiting.parent / 'try_01.restoring_5a31fdeebac441329f621a8d053f4903'
    staging.mkdir()
    (staging / 'attempt.json').write_text('{}', encoding='utf-8')
    namespace['_STEP_SEEN'].clear()
    screen_rows = namespace['stage_progress_lines'](tmp_path, 'hpo_screen')
    assert not any('.restoring_' in r for r in screen_rows)
    row = next(r for r in screen_rows if 'HAPPO' in r)
    assert ' en cola ' in row and ' sin actividad ' not in row
    after = datetime.fromtimestamp(namespace['_MONITOR_STARTED_AT'] + 1, timezone.utc).isoformat()
    with open(waiting / 'segments.jsonl', 'a', encoding='utf-8') as segments:
        segments.write(json.dumps({'started_at': after, 'resumed_from_episode': 7}) + '\n')
    row = next(r for r in namespace['stage_progress_lines'](tmp_path, 'hpo_screen') if 'HAPPO' in r)
    assert ' sin actividad ' in row and ' en cola ' not in row


def test_tutorial_restart_removes_interrupted_starts_but_never_a_finished_attempt(tmp_path, capsys):
    cell = next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith('# 1.5b '))
    # The v10 pilot has finished attempts that a relaunch reuses, so the cell ships with the restart off.
    assert re.search(r'^RESTART_CAMPAIGN = False\b', cell, re.MULTILINE)
    cell = re.sub(r'^RESTART_CAMPAIGN = False\b', 'RESTART_CAMPAIGN = True', cell, count=1, flags=re.MULTILINE)
    cell = re.sub(r'^CLEAN_DRIVE = True\b', 'CLEAN_DRIVE = False', cell, count=1, flags=re.MULTILINE)
    alias, campaign_id = 'iquitos_factura_v9', 'fresh_iquitos_20261128_factura_v9'
    campaigns = tmp_path / 'MyDrive' / 'MADRL_campaigns'
    project = tmp_path / 'project'
    drive_campaign = campaigns / alias / campaign_id
    local_campaign = project / 'outputs' / 'campaigns' / alias
    for root in (drive_campaign / 'outputs', local_campaign):
        attempt = root / 'pilot' / 'happo' / 'e1' / 'seed_901' / 'try_01'
        attempt.mkdir(parents=True)
        (attempt / 'attempt.json').write_text('{}', encoding='utf-8')
        (attempt / 'child.log').write_text('action_space:', encoding='utf-8')
    (drive_campaign / 'outputs' / 'campaign_manifest.json').write_text('{}', encoding='utf-8')
    state = {'IN_COLAB': True, 'DRIVE_BASE': campaigns, 'PROJECT_DIR': str(project),
             'bundle_manifest': {'alias': alias, 'campaign_id': campaign_id}}
    exec(cell, state)
    assert 'Arranques anteriores de esta campaña borrados' in capsys.readouterr().out
    assert not drive_campaign.exists() and not local_campaign.exists()
    # Once an attempt finished, a restart removes nothing.
    finished = drive_campaign / 'outputs' / 'pilot' / 'happo' / 'e1' / 'seed_901' / 'try_02'
    finished.mkdir(parents=True)
    (finished / 'completion.json').write_text('{}', encoding='utf-8')
    (local_campaign / 'pilot').mkdir(parents=True)
    exec(cell, state)
    assert 'No se reinicia la campaña: hay 1 intentos terminados' in capsys.readouterr().out
    assert (finished / 'completion.json').is_file() and (local_campaign / 'pilot').is_dir()


def test_tutorial_gate_precedes_acceptance_and_delivery_reads_it():
    sources = _code(_load(NOTEBOOKS[2]))
    gate = next(i for i, s in enumerate(sources) if s.startswith('# 9.2b '))
    gate_source = sources[gate]
    assert re.search(r'^RUN_GATE = False\b', gate_source, re.MULTILINE)
    # Same steps as scripts/quality/run_fresh_training_gates.ps1, bound to the campaign manifest.
    for flag in ("'--capture'", "'--collect-only'", "'--gate-mode=collection'", "'--gate-mode=execution'",
                 "'--manifest'", "'uc3m.application.training.gate_pytest'", 'PYTEST_DISABLE_PLUGIN_AUTOLOAD'):
        assert flag in gate_source, flag
    users = [i for i, s in enumerate(sources) if 'verify_fresh_acceptance(' in s or "'deliver'" in s]
    assert users and all(i > gate for i in users)
    assert all("gate_report=globals().get('GATE_REPORT')" in sources[i] for i in users if "'deliver'" not in sources[i])
    delivery = next(s for s in sources if "'deliver'" in s)
    assert "'--gate-report', str(GATE_REPORT)" in delivery


def test_tutorial_reads_the_analysis_where_the_pipeline_writes_it_and_answers_each_objective():
    sources = _code(_load(NOTEBOOKS[2]))
    protocol = next(s for s in sources if '9.1  Protocolo estadistico' in s)
    assert "ARTIFACT_ROOT / 'analysis'" in protocol and "'reports' / 'scientific_report.json'" not in protocol
    objectives = next(s for s in sources if s.startswith('# 9.4 '))
    for objective, axis in (('OE.1', 'flexibility'), ('OE.2', 'co2_emissions'), ('OE.3', 'energy_cost')):
        assert f"('{objective}', '{axis}'" in objectives
    assert 'campaign_statistical_report.json' in objectives and 'model_selection.json' in objectives
    assert "'algorithm_difference'" in objectives
    from tools.eval import build_campaign_statistical_report as report
    assert report.REPORT_JSON == 'campaign_statistical_report.json' and report.DEFAULT_OUTPUT_SUBDIR == 'reports'


def _markdown_cell(prefix):
    return next(_source(c) for c in _load(NOTEBOOKS[2])['cells']
                if c['cell_type'] == 'markdown' and _source(c).startswith(prefix))


def test_tutorial_markdown_matches_the_local_campaign_configuration():
    # The tutorial text must say what the local code and configuration do (owner 2026-11-28).
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    native = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
    table = _markdown_cell('## Sección 6: Hiperparámetros')
    rows = {line.split('|')[2].strip(): line for line in table.splitlines() if line.count('|') >= 6}
    for stage in ('pilot', 'hpo_screen', 'hpo', 'confirm', 'sensitivity'):
        spec = config['stages'][stage]
        seeds = spec['seeds'] if isinstance(spec['seeds'], list) else config['seeds'][spec['seeds']]
        expected = str(seeds[0]) if len(seeds) == 1 else f'{seeds[0]}-{seeds[-1]}'
        row = rows[f'`{stage}`']
        assert f'| {expected} |' in row, row
        assert f"{spec['episodes']} x {spec['episode_time_steps']:,}".replace(',', ' ') in row, row
    assert 'Opcional' not in rows['`pilot`']
    grid = _markdown_cell('### 6.1 Fuente única de hiperparámetros')
    # D-M3-24: each campaign algorithm's learning rates are written in its row.
    for name in config['algorithms']:
        row = native['algorithms'][name]
        line = next(row_text for row_text in grid.splitlines() if row_text.startswith(f'| **{name}**'))
        assert all(str(v) in line for v in row['hyperparameter_grid_override']['learning_rate']), (name, line)
    # D-M3-26: the thesis compares exactly the 3 MADRL of the campaign.
    assert config['algorithms'] == ['HAPPO', 'MATD3', 'MAAC']
    assert '#### Los 3 MADRL de la tesis (SPEC-015 D-M3-26)' in grid
    for name, values in native['hyperparameter_grid'].items():
        assert f'`{name}`' in grid and all(str(v) in grid for v in values), name


def test_tutorial_observations_and_actions_match_the_campaign_schema():
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    schema = json.loads((REPO/config['dataset_root']/'splits/train_2023/schema.json').read_text(encoding='utf-8'))
    section = _markdown_cell('## Sección 4: Entorno Dec-POMDP')
    active = [name for name, value in schema['observations'].items() if value.get('active')]
    actions = [name for name, value in schema['actions'].items() if value.get('active')]
    assert f'Observaciones activas del schema ({len(active)})' in section
    assert [name for name in active if not re.search(rf'\b{name}\b', section)] == []
    assert [name for name in actions if not re.search(rf'\b{name}\b', section)] == []
    for retired in ('dhw_demand', 'cooling_demand', 'cargas flexibles', 'Lavadora'):
        assert retired not in section
    diagram = next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith('# ── 0.3'))
    assert 'Lavadora' not in diagram and 'aire acondicionado' in diagram


def test_tutorial_reward_section_lists_every_weighted_term_of_the_profile():
    import importlib
    reward = importlib.import_module('citylearn.v3.reward')
    profile = reward._CITYLEARN_V3_BASE_PROFILE
    section = _markdown_cell('## Sección 5: Función de recompensa multiobjetivo')
    assert f'`{reward.CITYLEARN_V3_REWARD_PROFILE_VERSION}`' in section
    for key in ('flex_subweights', 'carbon_subweights', 'cost_subweights'):
        for term, weight in profile[key].items():
            if weight > 0:
                assert f'`{term}`' in section, term
            else:
                assert reward.CITYLEARN_V3_REWARD_TERMS[term][3] == 'pending_owner', term
    for key in ('ev_weight', 'bess_cycle_weight', 'comfort_weight'):
        assert f"{profile[key]:.2f}".replace('.', ',') in section, key
    assert 'sin crédito de exportación' not in section


def test_tutorial_heading_names_the_configured_dataset_and_campaign():
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    heading = _source(_load(NOTEBOOKS[2])['cells'][0])
    acceptance = json.loads((REPO/config['dataset_root']/'dataset_acceptance.json').read_text(encoding='utf-8'))
    assert f"`{config['dataset_root']}/`" in heading
    assert f"`{config['campaign_id']}`" in heading and f"`{config['storage_alias']}`" in heading
    assert acceptance['dataset_hash'][:8] in heading
    assert config['storage_alias'].rsplit('_', 1)[-1] in heading    # the campaign version, e.g. v8


def _code_cell(prefix):
    return next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith(prefix))


def _site_buildings():
    """Buildings of the configured site: the train_2023 schema of dataset_root (14 since SPEC-016 D-V6-62)."""
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    schema = json.loads((REPO/config['dataset_root']/'splits'/'train_2023'/'schema.json').read_text(encoding='utf-8'))
    return list(schema['buildings'])


def _synthetic_kpi_report(catalog, algorithm, scenario, seed, rng, buildings):
    """Structure of frozen_evaluation's kpi_report.json with random values: tests the figure code only."""
    from uc3m.application.evaluation.kpi_contract import comparable_kpi_names
    comparable = [name for _, (_, names) in comparable_kpi_names().items() for name in names]
    values = {d['name']: {'name': d['name'], 'axis': d.get('axis'), 'unit': d['unit'], 'sense': d['sense'],
                          'value': float(rng.normal(100, 5)), 'baseline': 100.0, 'availability': 'available',
                          'gain': None if d['sense'] == 'exposure' else float(rng.normal(0.05, 0.02))}
              for d in catalog['definitions']}
    return {'context': {'algorithm': algorithm, 'scenario': scenario, 'seed': seed},
            'values': values,
            'citylearn_v3_kpis': [{'name': d['name'], 'axis': d['axis'], 'sense': d['sense'], 'available': True,
                                   'value': float(rng.normal(1, 0.1)), 'baseline': 1.0}
                                  for d in catalog['citylearn_v3_kpis']],
            'comparable_kpi_gains': [{'name': n, 'available': True, 'gain': float(rng.normal(0.02, 0.01))}
                                     for n in comparable],
            'thesis_indicators': [{'name': t['name'], 'axis': t['axis'], 'value': 1.0, 'baseline': 1.0,
                                   'available': True} for t in catalog['thesis_indicators']],
            'citylearn_v3_building_kpis': [{'building': b, 'axis': d['objective'], 'kpi': d['name'],
                                            'value': float(rng.normal(1, 0.1))}
                                           for b in buildings for d in catalog['citylearn_v3_kpis']],
            'axis_gains': {a: float(rng.normal(0.05, 0.03)) for a in ('flexibility', 'co2_emissions', 'energy_cost')}}


def test_tutorial_kpi_counts_in_markdown_match_the_catalog():
    # Section 8 states the KPI counts of every kpi_report.json (owner 2026-11-28: text = code).
    from collections import Counter
    from uc3m.application.evaluation.kpi_contract import comparable_kpi_names
    catalog = yaml.safe_load((REPO/'configs/evaluation/kpis.yaml').read_text(encoding='utf-8'))
    section = _markdown_cell('## Sección 8: KPIs de la campaña nueva')
    trace, citylearn, thesis = (len(catalog[k]) for k in ('definitions', 'citylearn_v3_kpis', 'thesis_indicators'))
    axes = Counter(row['axis'] for row in catalog['citylearn_v3_kpis'])
    comparable = sum(len(names) for _, names in comparable_kpi_names().values())
    assert f'**{trace + citylearn + thesis} KPIs**: {trace} calculados' in section
    assert (f"{citylearn} de CityLearn v3 por eje (`citylearn_v3_kpis`: {axes['flexibility']} de flexibilidad, "
            f"{axes['co2_emissions']} de CO2 y {axes['energy_cost']} de costo; {comparable} de ellos") in section
    assert f'{thesis} indicadores de tesis' in section
    cells = {'8.2': '# ── 8.2  Figura 5', '8.5': '# ── 8.5  Figuras 1-3', '9b.2': '# ── 9b.2  Figura 4'}
    for figure, cell in (('1', '8.5'), ('2', '8.5'), ('3', '8.5'), ('4', '9b.2'), ('5', '8.2')):
        assert f'| {figure} | {cell} |' in section
        assert _code_cell(cells[cell])


def test_tutorial_figure_cells_draw_every_kpi_of_the_report(tmp_path):
    import matplotlib
    matplotlib.use('Agg')
    import numpy as np
    catalog = yaml.safe_load((REPO/'configs/evaluation/kpis.yaml').read_text(encoding='utf-8'))
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    site = _site_buildings()
    namespace = {'DRIVE_ROOT': tmp_path/'campaign'/'outputs', 'PROJECT_ROOT': REPO}
    exec(compile(_code_cell('# ── 8.0  Funciones de figuras'), 'cell 8.0', 'exec'), namespace)
    # SPEC-015 D-M3-26: the figures compare the campaign's algorithms (FrozenProtocol.for_algorithms), not the
    # four known backends of FrozenProtocol.default().
    algorithms = namespace['ALGORITHMS']
    assert list(algorithms) == list(config['algorithms'])
    assert tuple(namespace['PROTOCOL'].algorithms) == tuple(algorithms)
    rng = np.random.default_rng(0)
    reports = [_synthetic_kpi_report(catalog, a, s, seed, rng, site)
               for a in algorithms for s in ('E1', 'E2', 'E3') for seed in (1001, 1002)]
    frame = namespace['kpi_frame'](reports)
    expected = len(catalog['definitions']) + len(catalog['citylearn_v3_kpis']) + len(catalog['thesis_indicators'])
    assert set(frame.groupby(['algorithm', 'scenario', 'seed']).size()) == {expected}
    fig, summary = namespace['figure_axis_gains'](reports)
    assert len(summary) == 3*len(algorithms) and summary['ic95_inf'].notna().all()   # 3 axes per algorithm
    by_axis = namespace['figures_kpis_by_axis'](frame)
    drawn = sum(sum(panel.get_visible() for panel in figure.axes) for figure in by_axis.values())
    assert drawn == frame.groupby(['layer', 'name']).ngroups == expected
    assert namespace['kpi_summary'](frame).shape[0] == expected
    buildings = namespace['building_frame'](reports)
    assert sorted(buildings['building'].unique()) == sorted(site)   # SPEC-016 D-V6-62: the site's buildings
    assert set(namespace['figure_buildings'](buildings, REPO/'configs/evaluation/kpis.yaml')) == {
        'flexibility', 'co2_emissions', 'energy_cost'}
    # SPEC-015 D-M3-28 (I1, m12): Figure 4 reads the hypervolume of the per-axis means and its CI from
    # model_selection.json (pipeline select); it no longer recomputes one hypervolume per seed.
    selection = {'winner': algorithms[0],
                 'ranking': [{'algorithm': a, 'hypervolume_of_means': 1.0 + i/10,
                              'hypervolume_ci95': [0.9 + i/10, 1.1 + i/10], 'n_seeds': 2}
                             for i, a in enumerate(algorithms)]}
    _, hypervolumes, ranking, _ = namespace['figure_hypervolume_topsis'](reports, selection)
    assert {k: v['hypervolume_of_means'] for k, v in hypervolumes.items()} == {
        a: 1.0 + i/10 for i, a in enumerate(algorithms)}
    assert sorted(ranking['rank']) == list(range(1, len(algorithms) + 1))
    _, without_selection, _, _ = namespace['figure_hypervolume_topsis'](reports)
    assert without_selection == {}
    saved = namespace['save_figure'](fig, 'fig1', namespace['FIGURES_DIR'])
    assert saved.is_file() and saved.parent == tmp_path/'campaign'/'figures'
    empty = namespace['kpi_frame']([])
    assert namespace['figures_kpis_by_axis'](empty) == {}
    namespace['figure_axis_gains']([])
    namespace['figure_hypervolume_topsis']([])
    namespace['figure_learning_curves'](namespace['learning_curve_frame']([]), 'pilot')


def test_tutorial_building_control_cell_checks_the_real_environment(capsys):
    # 4.2 reads each agent's action and observation names from the environment and checks D-V6-45.
    import os
    import sys as _sys
    namespace = {'PROJECT_PYTHON': _sys.executable, 'REPO': str(REPO)}
    previous = os.environ.get('PYTHONPATH')
    os.environ['PYTHONPATH'] = os.pathsep.join([str(REPO), str(REPO/'CityLearn')] + ([previous] if previous else []))
    try:
        exec(compile(_code_cell('# ── 4.2  Control, acciones y observaciones'), 'cell 4.2', 'exec'), namespace)
    finally:
        if previous is None:
            os.environ.pop('PYTHONPATH', None)
        else:
            os.environ['PYTHONPATH'] = previous
    rows = namespace['BUILDING_CONTROL']
    assert len(rows) == 14 and '14 edificios verificados' in capsys.readouterr().out   # SPEC-016 D-V6-62
    for row in rows:
        assert {'electrical_storage', 'cooling_device'} <= set(row['actions'])
        assert row['observations'][-3:] == ['bill_month_block_peak_kw', 'bill_in_peak_block',
                                            'bill_demand_usd_kw_month']
        classes = [n.split('_')[1] for n in row['observations'] if n.startswith('ev_') and n.endswith('_soc_mean')]
        assert len(row['observations']) == 21 + 5*len(classes) + 3
    section = _markdown_cell('## Sección 4: Entorno Dec-POMDP')
    assert '21 valores propios' in section and '5 valores por clase' in section
    assert '3 del estado de factura' in section


def _chained_stage_cell(campaign, outcomes, tmp_path, run_stage='pilot'):
    """Run cell 7.2 with a fake CLI; ``outcomes`` maps a stage to its exit code (or 'blocked')."""
    from types import SimpleNamespace
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    stage = stage.replace("RUN_STAGE = 'pilot'", f"RUN_STAGE = '{run_stage}'", 1)
    launched = []

    def run_cli(argv, **kwargs):
        name = argv[argv.index('--stage') + 1]
        workers = 0 if outcomes.get(name) == 'blocked' else 2
        return SimpleNamespace(report={'phase_plan': {name: [{'algorithms': ['HAPPO', 'MATD3', 'MAAC'], 'workers': workers,
                                                               'reasons': ['insufficient_resources:MAAC:vram']}]}})

    def run_stage_with_sync(argv, sync, **kwargs):
        name = argv[argv.index('--stage') + 1]
        launched.append((name, argv[argv.index('--owner-authorized') + 1]))
        return SimpleNamespace(returncode=outcomes[name], report={'stage': name}, final_sync_failed=False)

    namespace = {'CAMPAIGN_ID': campaign, 'IN_COLAB': True, 'PROJECT_ROOT': tmp_path, 'PYTHON': 'python',
                 'SYNC_COMMAND': ['sync'], 'ARTIFACT_ROOT': tmp_path,
                 'cs': SimpleNamespace(run_cli=run_cli, phase_plan_lines=lambda *a: [],
                                       stage_result_lines=lambda *a: ['resumen de la etapa'],
                                       run_stage_with_sync=run_stage_with_sync)}
    try:
        exec(compile(stage, 'tutorial-7.2', 'exec'), namespace)
    except RuntimeError as stopped:
        namespace['stopped'] = str(stopped)
    return namespace, launched


def test_tutorial_pilot_continues_with_the_screen_and_the_hpo_without_a_cut(tmp_path):
    # Owner 2026-12-03 (SPEC-015 D-M3-24): a verified pilot that passes the learning gate is followed by the
    # screening and the HPO in the same run of cell 7.2.
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 0, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot', 'hpo_screen', 'hpo']
    assert 'Piloto' in launched[0][1] and 'Cribado' in launched[1][1] and 'HPO de' in launched[2][1]
    assert namespace['RUN_STAGE'] == 'hpo' and namespace['STAGE_TRAINING_COMPLETE'] is True
    # A relaunch from the screening continues with the HPO; from the HPO it runs the HPO alone.
    _, launched = _chained_stage_cell(campaign, {'hpo_screen': 0, 'hpo': 0}, tmp_path, run_stage='hpo_screen')
    assert [name for name, _ in launched] == ['hpo_screen', 'hpo']
    _, launched = _chained_stage_cell(campaign, {'hpo': 0}, tmp_path, run_stage='hpo')
    assert [name for name, _ in launched] == ['hpo']


def test_tutorial_a_stage_never_starts_after_an_incomplete_or_blocked_one(tmp_path):
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 1, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot'] and 'Etapa sin completar' in namespace['stopped']
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 'blocked', 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert launched == [] and namespace['RUN_STAGE'] == 'pilot' and namespace['STAGE_TRAINING_COMPLETE'] is False
    # An incomplete screening never starts the HPO (no promotion from partial evidence).
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 0, 'hpo_screen': 1, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot', 'hpo_screen'] and 'Etapa sin completar' in namespace['stopped']
    # A refused promotion (exit code 2) stops the cell with the stage summary.
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 0, 'hpo_screen': 0, 'hpo': 2}, tmp_path)
    assert [name for name, _ in launched] == ['pilot', 'hpo_screen', 'hpo'] and 'Etapa sin completar' in namespace['stopped']
    # A pilot that fails the learning gate (exit code 3, D-M3-24) stops the cell before the screening.
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 3, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot'] and 'Etapa sin completar' in namespace['stopped']
    # Another campaign has no standing authorization: nothing is launched or chained.
    namespace, launched = _chained_stage_cell('fresh_other_campaign', {'pilot': 0, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert launched == []


# Remnants of factura_v20 and earlier (4 algorithms, two phases, 288 HPO candidates and 108 promoted, 18 + 12
# contrasts, trial13 with 17 buildings, attempts that never resumed) that the audit of 2026-12-03 removed from the
# current text (SPEC-015 D-M3-14, D-M3-24..27; SPEC-016 D-V6-62). The historical notes of cell 0 do not use them.
RETIRED_CURRENT_TEXT = (
    r'\b288\b', r'(?:esos|por ejemplo) 108\b', r'\bdos fases\b', r'\bcuatro intentos\b', r'\b18 pares\b',
    r'frente a RBC \(12\)', r'\bcuatro MADRL\b', r'\btrial13\b', r'sin reanudaci', r'17 edificios',
    r"show_pilot_treatments\('MASAC'\)", r"madrl_algorithm='MASAC'", r'madrl_citylearn_v3_modular_colab',
    r'HPO, confirmación y sensibilidad se lanzan', r'se lanza con su autorización explícita',
    r'hpo, confirm y sensitivity exigen', r'Tras un intento fallido no entra ninguno nuevo',
)


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_current_text_has_no_retired_campaign_figures(relative):
    offenders = [(index, pattern) for index, cell in enumerate(_load(relative)['cells'])
                 for pattern in RETIRED_CURRENT_TEXT if re.search(pattern, _source(cell))]
    assert offenders == []


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_no_notebook_names_a_retired_algorithm(relative):
    # Owner 2026-12-03 (SPEC-015 D-M3-26): the thesis has exactly 3 MADRL (HAPPO, MATD3, MAAC); the notebooks that
    # drive training name no other algorithm in any cell, list, monitor, diagram or table.
    retired = 'MAS' + 'AC'
    offenders = [index for index, cell in enumerate(_load(relative)['cells'])
                 if re.search(retired, _source(cell), re.IGNORECASE)]
    assert offenders == []


def test_tutorial_stage_flow_diagram_chains_the_authorized_stages():
    # Diagram 5: the gate stops the chain when the pilot does not learn; otherwise the screen, the promotion and the
    # HPO follow without a cut (owner 2026-12-03, CONTINUE_AFTER_PILOT), and the freeze comes after the HPO.
    diagram = _code_cell('# ── 0.5  Diagrama 5')
    lines = [line.strip() for line in diagram.splitlines()]
    assert 'GATE -->|"no aprende"| STOP' in lines
    assert not any(line.startswith('GATE -->|"no aprende"| STOP -->') for line in lines)
    assert any(line.startswith('START --> PREP --> PILOT --> GATE -->|"aprende')
               and line.endswith('| SCREEN --> PROMO --> HPO --> HPO_EVAL --> FREEZE') for line in lines)


def test_tutorial_configuration_table_states_the_standing_authorization():
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    namespace = {'CAMPAIGN_ID': None, 'IN_COLAB': False}
    exec(stage[:stage.index('stage_command =')], namespace)
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    standing = [name for (campaign_id, name) in namespace['STANDING_AUTHORIZATION']
                if campaign_id == campaign['campaign_id']]
    chained = ['pilot'] + list(namespace['CONTINUE_AFTER_PILOT'])
    assert standing == chained
    row = next(line for line in _markdown_cell('## Sección 2: Configuración de la campaña').splitlines()
               if line.startswith('| Autorización |'))
    authorized, explicit = row.split(';', 1)
    assert re.findall(r'`(\w+)`', authorized.replace('`STANDING_AUTHORIZATION`', '')
                      .replace('`CONTINUE_AFTER_PILOT`', '')) == standing
    assert re.findall(r'`(\w+)`', explicit) == [s for s in campaign['stages'] if s not in standing]


def test_tutorial_launch_text_describes_one_phase_and_the_failure_rule():
    from uc3m.application.training import phases
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    assert len(campaign['training_phases']) == 1   # SPEC-015 D-M3-27
    launch = _markdown_cell('### 7.2 Ejecutar la etapa autorizada')
    assert 'una sola fase' in launch and 'fase 1' not in launch and 'fase 2' not in launch
    assert f'{phases.STOP_AFTER_CONSECUTIVE_FAILURES} fallos seguidos' in launch
    guide = _markdown_cell('## Guía rápida de lanzamiento')
    pilot = len(campaign['algorithms'])*len(campaign['stages']['pilot']['seeds'])*len(campaign['stages']['pilot']['scenarios'])
    assert f'los {pilot} intentos del piloto en **8.3**' in guide


@pytest.mark.parametrize('relative', NOTEBOOKS[:2])
def test_cli_and_quickstart_read_the_campaign_from_its_configuration(relative, monkeypatch):
    # The dataset, the artifact root and the algorithms come from configs/experiments/iquitos.yaml, the same root
    # the campaign CLI writes to (uc3m/application/training/cli.py, _artifact_root).
    from uc3m.application.training import cli
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    setup = next(s for s in _code(_load(relative)) if 'DATASET_ROOT =' in s)
    monkeypatch.chdir(REPO)
    namespace = {'sys': __import__('sys'), 'os': __import__('os'), 'Path': Path}
    exec(compile(setup, f'{relative} setup', 'exec'), namespace)
    assert Path(namespace['DATASET_ROOT']).resolve() == (REPO/config['dataset_root']).resolve()
    assert Path(namespace['ARTIFACT_ROOT']).resolve() == cli._artifact_root(REPO, config).resolve()
    assert list(namespace['ALGORITHMS']) == list(config['algorithms'])
    stages = next((s for s in _code(_load(relative)) if 'for stage in' in s), None)
    if stages is not None:
        assert "for stage in CONFIG['stages']" in stages


def test_load_environment_reads_the_campaign_dataset_catalog_and_algorithms(monkeypatch):
    import os
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    setup = next(s for s in _code(_load(LOAD_ENVIRONMENT)) if 'PROJECT_SCHEMA_PATH =' in s)
    monkeypatch.chdir(REPO)
    monkeypatch.setenv('UC3M_SCENARIO_CATALOG', '')
    namespace = {}
    exec(compile(setup, 'load_environment setup', 'exec'), namespace)
    assert namespace['PROJECT_SCHEMA_PATH'] == REPO/config['dataset_root']/'splits'/'train_2023'/'schema.json'
    assert namespace['ALGORITHMS'] == list(config['algorithms'])
    assert os.environ['UC3M_SCENARIO_CATALOG'] == str(REPO/config['scenario_catalog'])
    assert namespace['buildings'] == _site_buildings()
    # Every environment of the notebook is built inside the recorded tariff of its scenario (native_entrypoint).
    builders = [s for s in _code(_load(LOAD_ENVIRONMENT)) if 'make_citylearn_v3_env(' in s or 'CityLearnEnv(' in s]
    assert builders and all('with recorded_tariff(SCENARIO_CATALOG' in s for s in builders)
