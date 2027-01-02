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
# (audit 2026-12-03: it loaded the inherited package dataset, deleted by SPEC-016 D-V6-117, and the profile of the retired fourth algorithm).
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
    r'compare_citylearn_v2_vs_v3_madrl', r'--resume', r'--skip-completed', r'two_phase_happo_',
    r'outputs/madrl_v3_', r'madrl_v3_\d', r'rescued_happo', r'latest_colab_output_root',
    r'latest_visible_training_output_root', r'thesis_objective_evidence',
    r'citylearn_v2_original_benchmark', r'colab_project_context', r'dataset_cache',
    r'citylearn_iquitos_2023_2025', r'DEFAULT_17_BUILDING_EV_SCHEMA', r'make_citylearn_v3_project_env',
    r'citylearn_v3_madrl',
)
# a decision id such as D-V6-123 is not a seed: the number after a hyphen is not checked
RETIRED_SEEDS = re.compile(r'(?<![\w.-])(42|123|456)(?![\w.])')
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


def _helpers_of_1_1b():
    """The functions cell 1.1b leaves in the kernel (1.5b reuses file_sha256 instead of defining it again)."""
    cell = next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith('# 1.1b '))
    tree = ast.parse(cell)
    namespace = {}
    exec('import hashlib\n' + '\n\n'.join(ast.get_source_segment(cell, node) for node in tree.body
                                          if isinstance(node, ast.FunctionDef) and node.name == 'file_sha256'),
         namespace)
    return {'file_sha256': namespace['file_sha256']}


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
    # the restore summaries of 2.1 are the real helpers (D-18.29(8)), not mock attributes
    from tools.colab import colab_session as real_cs
    client.restore_summary_lines.side_effect = real_cs.restore_summary_lines
    client.rejected_inprogress.side_effect = real_cs.rejected_inprogress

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
              'rejected': {'hpo_screen/happo/e1/config_02/seed_901/try_01': ['drive_copy_digest_mismatch']}}
    client.run_cli.side_effect = lambda command, **kwargs: SimpleNamespace(report=report)
    exec(cell, dict(state))
    # SPEC-018 D-18.37: a refused in-progress attempt (named by its attempt path, with an inprogress_* reason) would
    # start from episode zero, so the cell stops before the 7.2 unless the owner accepts it. Before, this stop never
    # fired, because rejected_inprogress looked for 'inprogress' in the path.
    report['rejected'] = {'hpo_screen/happo/e1/config_02/seed_901/try_01': ['inprogress_checkpoint_unverified']}
    with pytest.raises(RuntimeError, match='empezarían de cero'):
        exec(cell, dict(state))
    exec(cell.replace('ACCEPT_REJECTED_INPROGRESS = False', 'ACCEPT_REJECTED_INPROGRESS = True', 1), dict(state))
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
    # Audit 2026-12-04: a ZIP copied to /content by an earlier run no longer hides a newer upload of the same
    # campaign. With two different SHA-256 the cell refuses; once the old copy is removed the upload is used.
    bundle(target, alias, 'old-local')
    bundle(content / f'{alias}_fedcba98_colab_modular_overlay.zip', alias, 'new-upload')
    with pytest.raises(ValueError, match='SHA-256 distinto'):
        exec(patched, {'IN_COLAB': True})
    assert tag() == 'old-local'
    target.unlink()
    state = {'IN_COLAB': True}
    exec(patched, state)
    assert tag() == 'new-upload'
    import hashlib
    assert state['BUNDLE_SHA256'] == hashlib.sha256(target.read_bytes()).hexdigest()
    exec(patched, {'IN_COLAB': True})   # the same ZIP under both names is not ambiguous
    # VS Code's Colab kernel may fail drive.mount: the cell stops and asks for Colab web.
    target.unlink()
    (content / f'{alias}_fedcba98_colab_modular_overlay.zip').unlink()

    def broken(path):
        raise OSError('mount failed')
    monkeypatch.setattr(colab, 'drive', types.SimpleNamespace(mount=broken))
    with pytest.raises(RuntimeError, match='Colab web'):
        exec(patched, {'IN_COLAB': True})


def test_tutorial_drive_mount_failure_asks_for_colab_web(monkeypatch):
    import sys
    import types
    cell = _code_cell('# 1.5 ')

    def broken(path):
        raise OSError('mount failed')
    google = types.ModuleType('google')
    colab = types.ModuleType('google.colab')
    colab.drive = types.SimpleNamespace(mount=broken)
    google.colab = colab
    monkeypatch.setitem(sys.modules, 'google', google)
    monkeypatch.setitem(sys.modules, 'google.colab', colab)
    with pytest.raises(RuntimeError, match='Colab web'):
        exec(cell, {'IN_COLAB': True})
    header = _markdown_cell('## Paso 0. Conectar VS Code a Google Colab')
    assert 'drive.mount' in header and 'Colab web' in header


def _locked_py39(name):
    """Version of ``name`` that uv.lock resolves for Python 3.9 (the project's pinned interpreter)."""
    lock = (REPO/'uv.lock').read_text(encoding='utf-8')
    blocks = re.findall(rf'\[\[package\]\]\nname = "{re.escape(name)}"\nversion = "([^"]+)"\n(.*?)(?=\n\[\[package\]\]|\Z)',
                        lock, re.DOTALL)
    found = [version for version, body in blocks if "python_full_version < '3.10'" in body.split('dependencies', 1)[0]]
    return found[0] if found else (blocks[0][0] if len(blocks) == 1 else None)


def test_tutorial_setup_pins_pytest_and_torch_and_shows_the_installed_torch():
    # Audit 2026-12-04: 9.2b runs pytest with PROJECT_PYTHON, but 1.3 did not install it; torch/torchvision were
    # unpinned. The pins follow uv.lock for Python 3.9 (torchvision is not in uv.lock: 0.23.0 pairs with torch 2.8.0).
    setup = _code_cell('# 1.3 ')
    deps = setup[setup.index('BASE_DEPS = ['):]
    deps = deps[:deps.index(']')]
    assert f"'pytest=={_locked_py39('pytest')}'" in deps
    assert f"TORCH_VERSION = '{_locked_py39('torch')}'" in setup and "TORCHVISION_VERSION = '0.23.0'" in setup
    assert "TORCH_PACKAGES = (f'torch=={TORCH_VERSION}', f'torchvision=={TORCHVISION_VERSION}')" in setup
    assert 'torch_pinned()' in setup
    gate = _code_cell('# 9.2b ')
    assert "'pytest'" in gate or 'pytest' in gate
    smoke = _code_cell('# 1.4 ')
    assert "'torchvision': 'torchvision'" in smoke and 'TORCH_VERSIONS=' in smoke and 'PyTorch instalado' in smoke


def test_tutorial_checkout_recovers_a_partial_clone(tmp_path, monkeypatch, capsys):
    # Audit 2026-12-04: a clone or submodule update cut half way was not recovered by running 1.2 again.
    import subprocess
    import sys
    import types
    import zipfile

    import tools.colab as colab_package

    def git(*args, cwd):
        return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()
    origin = tmp_path / 'origin'
    origin.mkdir()
    git('init', '-q', cwd=origin)
    for key, value in (('user.email', 'test@example.invalid'), ('user.name', 'test'), ('commit.gpgsign', 'false')):
        git('config', key, value, cwd=origin)
    (origin / 'f.txt').write_text('first', encoding='utf-8')
    git('add', 'f.txt', cwd=origin)
    git('commit', '-q', '-m', 'first', cwd=origin)
    commit = git('rev-parse', 'HEAD', cwd=origin)
    content = tmp_path / 'content'
    content.mkdir()
    with zipfile.ZipFile(content / 'colab_modular_overlay.zip', 'w') as bundle:
        bundle.writestr('colab_bundle_manifest.json', json.dumps({'commit': commit, 'submodules': {}, 'alias': 'a'}))
    cell = _code_cell('# 1.2 ').replace("'/content/", f"'{content.as_posix()}/")
    cell = re.sub(r"^REPO_URL = '[^']+'", lambda _: f'REPO_URL = {str(origin)!r}', cell, count=1, flags=re.MULTILINE)
    session = types.SimpleNamespace(apply_overlay=lambda bundle, project: None, verify_checkout=lambda *a, **k: [],
                                    stage_environment=lambda argv: None)   # 1.2 refuses a ZIP without it
    monkeypatch.setattr(colab_package, 'colab_session', session, raising=False)
    monkeypatch.setattr(sys, 'path', list(sys.path))
    monkeypatch.chdir(tmp_path)
    project = content / 'MADRLCitytleranflexresdr'
    state = {'IN_COLAB': True, 'COLAB_READY': True}
    # A folder whose HEAD cannot be read (the clone died before .git was usable) is removed and cloned again.
    project.mkdir()
    (project / 'partial.tmp').write_text('x', encoding='utf-8')
    exec(cell, dict(state))
    assert git('rev-parse', 'HEAD', cwd=project) == commit and not (project / 'partial.tmp').exists()
    assert 'se vuelve a clonar' in capsys.readouterr().out
    # Same revision: the rerun completes the submodules and verifies, without cloning again.
    exec(cell, dict(state))
    assert 'se vuelve a clonar' not in capsys.readouterr().out
    # A clone stopped before its checkout (HEAD on the default branch, nothing installed yet) is cloned again.
    (origin / 'f.txt').write_text('second', encoding='utf-8')
    git('commit', '-q', '-am', 'second', cwd=origin)
    import os
    import shutil
    import stat

    def writable(function, path, _):
        os.chmod(path, stat.S_IWRITE)
        function(path)

    def half_clone():
        monkeypatch.chdir(tmp_path)
        shutil.rmtree(project, onerror=writable)
        git('clone', '-q', '--no-checkout', str(origin), str(project), cwd=tmp_path)
        assert git('rev-parse', 'HEAD', cwd=project) != commit
    half_clone()
    exec(cell, dict(state))
    assert git('rev-parse', 'HEAD', cwd=project) == commit and 'se vuelve a clonar' in capsys.readouterr().out
    # Another revision on a server that already installed the project (1.3) is never replaced silently.
    half_clone()
    (project / '.venv39-citylearn-v3').mkdir()
    with pytest.raises(RuntimeError, match='otra revisión'):
        exec(cell, dict(state))


def test_tutorial_drive_cleanup_keeps_only_the_current_campaign(tmp_path, capsys):
    import zipfile

    sources = _code(_load(NOTEBOOKS[2]))
    index = next(i for i, s in enumerate(sources) if s.startswith('# 1.5b '))
    assert sources[index - 1].startswith('# 1.5 ') and sources[index + 1].startswith('# 2.1 ')
    cell = sources[index]
    # Owner, 2026-12-15 (SPEC-018 D-18.29(8)): the cell ships listing only; deleting needs CLEAN_DRIVE = True.
    assert re.search(r'^CLEAN_DRIVE = False\b', cell, re.MULTILINE)
    assert re.search(r'^MEASURE_DRIVE_USAGE = False\b', cell, re.MULTILINE)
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
    # Audit 2026-12-04: an earlier ZIP of the same campaign (another SHA-256) is not the one loaded in 1.1b.
    bundle(campaigns / f'{alias}_0ldc0de0_colab_modular_overlay.zip', campaign_id)
    with zipfile.ZipFile(campaigns / f'{alias}_0ldc0de0_colab_modular_overlay.zip', 'a') as archive:
        archive.writestr('older.txt', 'older bundle')
    import hashlib
    loaded = hashlib.sha256((campaigns / f'{alias}_9b10130e_colab_modular_overlay.zip').read_bytes()).hexdigest()
    unrelated = [my_drive / 'outputs/otro_proyecto/n.txt', my_drive / 'MADRLCitytleranflexresdr/notas.txt',
                 my_drive / 'Colab Notebooks/t.ipynb']
    for path in unrelated:
        touch(path)
    from tools.colab import colab_session as cs   # loaded by 1.1b; 1.5b checks the prepared campaign with it
    state = {'IN_COLAB': True, 'DRIVE_BASE': campaigns, 'BUNDLE_SHA256': loaded, 'cs': cs,
             'PROJECT_DIR': str(tmp_path / 'project'),
             'bundle_manifest': {'alias': alias, 'campaign_id': campaign_id}}
    # 1.5b reuses file_sha256 of 1.1b (no duplicated definition); without 1.1b it stops and asks for it.
    with pytest.raises(RuntimeError, match='Ejecuta primero la celda 1.1b'):
        exec(cell, dict(state))
    assert all(p.exists() for p in old)
    state.update(_helpers_of_1_1b())
    # Listing only: nothing is deleted while CLEAN_DRIVE is False.
    exec(cell, state)
    assert len(state['plan']) == 9 and all(p.exists() for p in old)
    assert campaigns / f'{alias}_0ldc0de0_colab_modular_overlay.zip' in state['plan']
    assert 'CLEAN_DRIVE = True' in capsys.readouterr().out
    exec(cell.replace('CLEAN_DRIVE = False', 'CLEAN_DRIVE = True', 1), state)
    assert 'Papelera' in capsys.readouterr().out
    assert all(p.exists() for p in keep + unrelated)
    assert (campaigns / f'{alias}_9b10130e_colab_modular_overlay.zip').is_file()
    assert sorted(p.name for p in campaigns.iterdir()) == [alias, f'{alias}_9b10130e_colab_modular_overlay.zip']
    assert [p.name for p in (campaigns / alias).iterdir()] == [campaign_id]
    assert not any(p.exists() for p in old)
    # A second run finds nothing left to clean and, as shipped, skips the slow per-attempt measure of Drive.
    exec(cell, state)
    out = capsys.readouterr().out
    assert 'ya está limpio' in out and 'GiB libres' in out and 'MEASURE_DRIVE_USAGE = False' in out
    assert 'Disco de la máquina de Colab' in out and 'no cambies nada' in out and '2.1, 7.0, 7.1 y 7.2' in out
    # Asked for, the measure runs; without finished attempts there is no projection yet.
    cell = re.sub(r'^MEASURE_DRIVE_USAGE = False\b', 'MEASURE_DRIVE_USAGE = True', cell, count=1, flags=re.MULTILINE)
    exec(cell, state)
    assert 'tras el piloto' in capsys.readouterr().out
    # Finished pilot attempts in Drive give the per-algorithm size and the projection per stage.
    pilot = campaigns / alias / campaign_id / 'outputs/pilot'
    # A drive_sync staging copy (.restoring_/.partial_/.old_) is not an attempt and is not measured.
    for algorithm, size, folder in (('HAPPO', 2**20, 'happo'), ('MAAC', 3 * 2**20, 'maac'),
                                    ('HAPPO', 50 * 2**20, 'happo.restoring_abc'), ('MAAC', 2**20, 'maac.old_1')):
        root = pilot / folder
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


def test_tutorial_pins_the_training_cli_to_bound_concurrent_gpu_attempts():
    # SPEC-018 D-18.27, corrected by the factura_v28 screen (owner 2026-12-13): 25 attempts at once gave 64 steps/s with
    # the GPU at 97 % and half the CPUs idle, 9 gave 176. The CLI counts CPUs by affinity and admits one attempt per CPU,
    # so cell 7.2 launches it pinned to GPU_CONCURRENT_ATTEMPTS cores; uc3m/ and configs/ (the identity) stay untouched.
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    # Same day: 12 at once still gave 62 steps/s and the pool, admitting the largest VRAM reservation first, gave every
    # slot to MATD3 and left HAPPO without a turn, so the bound ships disabled (0) and the helper stays available.
    assert 'GPU_CONCURRENT_ATTEMPTS = 0' in stage
    pinned = stage.index('stage_command = pinned_command(stage_command')
    assert stage.index('stage_command = [PYTHON') < pinned < stage.index('plan = cs.run_cli(stage_command')
    assert pinned < stage.index("stage_command + ['--execute'")
    tree = ast.parse(stage)
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'pinned_command')
    namespace = {}
    exec(ast.get_source_segment(stage, function), namespace)
    pin = namespace['pinned_command']
    command = ['python', '-m', 'uc3m.application.training.cli', '--stage', 'hpo_screen']
    assert pin(command, 12, range(48)) == ['taskset', '-c', '0,1,2,3,4,5,6,7,8,9,10,11'] + command
    assert pin(command, 12, {5, 3, 40, 7}) == command        # fewer cores than the bound: unchanged
    assert pin(command, 0, range(48)) == command              # bound off
    chained = pin(command, 12, range(48))
    assert chained[:-1] + ['hpo'] == chained[:-1] + ['hpo'] and chained[-1] == 'hpo_screen'   # [:-1] keeps the stage last
    import inspect
    from uc3m.application.training import cli
    assert 'sched_getaffinity' in inspect.getsource(cli._measured_resources)


def test_tutorial_launches_one_independent_chain_per_madrl():
    # SPEC-018 D-18.29 (owner 2026-12-13, «prepara la v29 sin perder lo de la v28»): cell 7.2 runs the whole campaign
    # in one CLI call, each MADRL on its own chain; only the comparison (close_campaign) waits for the three.
    cells = _code(_load(NOTEBOOKS[2]))
    stage = next(s for s in cells if 'EXECUTE_STAGE = False' in s)
    assert 'INDEPENDENT_CHAINS = True' in stage
    launch = stage.index("['campaign', '--execute', '--owner-authorized'")
    assert stage.index('stage_command = [PYTHON') < launch < stage.index('_follow = tuple(CONTINUE_AFTER_PILOT')
    assert "STAGE_TRAINING_COMPLETE, RUN_STAGE = True, 'sensitivity'" in stage
    assert stage.index("chain = []   # las cadenas ya corrieron arriba") < stage.index('for position, RUN_STAGE in')
    assert stage.rindex('close_campaign()') > launch
    tree = ast.parse(stage)
    chain_stages = next(node for node in tree.body if isinstance(node, ast.Assign)
                        and getattr(node.targets[0], 'id', '') == 'CHAIN_STAGES')
    from uc3m.application.training import chains
    assert ast.literal_eval(chain_stages.value) == chains.CHAIN_STAGES
    import inspect
    from uc3m.application.training import cli
    assert "'campaign'" in inspect.getsource(cli.main) and 'run_campaign' in inspect.getsource(cli.main)
    markdown = next(c['source'] for c in _load(NOTEBOOKS[2])['cells']
                    if c['cell_type'] == 'markdown' and '### 7.2 Ejecutar la etapa autorizada' in ''.join(c['source']))
    text = ''.join(markdown)
    assert 'INDEPENDENT_CHAINS = True' in text and '--stage campaign --execute' in text
    assert 'stages/chains_result.json' in text and 'data/campaign_amendments/' in text


def test_tutorial_standing_authorization_covers_the_five_stages_of_this_campaign():
    # SPEC-018 D-18.30 (owner 2026-12-15, «sí, las cinco»): the five stages of factura_v30 were authorized, as were those
    # of factura_v27 and factura_v28 (D-18.28) and, by D-18.33 (owner 2026-12-17), those of factura_v31; the configured campaign_id is the one the map must cover.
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
    # Owner 2026-12-05 (SPEC-018 D-18.16): confirm and sensitivity are authorized too; the cell itself evaluates the
    # HPO on validation and freezes the configuration before them.
    execute, decision = state('confirm', campaign, True)
    assert execute is True and 'Confirmación' in decision and 'D-18.16' in decision
    execute, decision = state('sensitivity', campaign, True)
    assert execute is True and 'Sensibilidad' in decision and 'D-18.16' in decision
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
    # The stage launch (not the frozen evaluations of D-18.16, which print their own summary) runs under the monitor.
    launch = stage.index("cs.run_stage_with_sync(\n                stage_command")
    assert stage.index('start_progress_monitor(ARTIFACT_ROOT') < launch
    assert 'monitor.set()' in stage[launch:]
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
    # Owner 2026-12-06: each row names its scenario, so one algorithm's E1, E2 and E3 rows are told apart.
    assert rows[2].split()[1] == 'E1/seed_901/try_01' and rows[0].split()[1] == 'happo/try_01'
    # MATD3 writes its steps only to live_progress.json: an advancing global_step is activity even with a
    # silent child.log, and a frozen one is not, however recently the heartbeat rewrote the file.
    live = stopped / 'outputs' / 'live_progress.json'
    live.parent.mkdir()
    # Past its random warm-up: the launcher has written the warm-up rows (D-18.23).
    (live.parent / 'algorithm_diagnostics.jsonl').write_text('{"phase": "warmup"}\n', encoding='utf-8')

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
    # SPEC-018 D-18.27, factura_v27 pilot of 2026-12-12: a training row ended in a leftover of the algorithm's output
    # ('action_space:' for HAPPO, a PyTorch warning's source line for MAAC). With live progress it is dropped while
    # training, kept when it reports a fault, and the training attempts' rates add up for the summary.
    assert ' entrenando ' in moving and 'gs 13200' in moving and 'action_space:' not in moving
    assert namespace['total_rate']() == 73.0
    (stopped / 'child.log').write_text('action_space:\nRuntimeError: CUDA error: out of memory\n', encoding='utf-8')
    beat(13260)
    faulty = namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    assert ' entrenando ' in faulty and faulty.endswith('RuntimeError: CUDA error: out of memory')
    (stopped / 'child.log').write_text('action_space:\n', encoding='utf-8')
    os.utime(stopped / 'child.log', (old, old))
    os.utime(live, None)   # heartbeat only: same step, fresh file
    namespace['_STEP_SEEN'][stopped] = (13260, old)
    frozen = namespace['stage_progress_lines'](tmp_path, 'pilot')[2]
    assert ' sin actividad ' in frozen and frozen.endswith('action_space:')   # a stalled row keeps its last line
    assert namespace['total_rate']() == 0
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
    assert [r.split()[1] for r in screen_rows] == ['E1/config_01/seed_902/try_01', 'E1/config_02/seed_902/try_01']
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
                                 '1 sin actividad · ') in out and ' pasos/s en total · GPU' in out
    # Audit 2026-12-04: the monitor no longer reprints every closed attempt every 120 s; it counts them in the
    # summary and lists only the attempts that are not finished or infeasible.
    assert 'cerrado, duró' not in out and ' entrenando ' in out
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
    # factura_v31, 2026-12-24: try_02 of a treatment whose try_01 is complete showed as 'en cola' with no end; the
    # CLI reuses the complete attempt and never relaunches it. A failed sibling replaces nothing.
    sibling = waiting.parent / 'try_02'
    sibling.mkdir()
    (sibling / 'attempt.json').write_text('{}', encoding='utf-8')
    (sibling / 'completion.json').write_text('{"training_complete": false, "reasons": ["x"]}', encoding='utf-8')
    row = next(r for r in namespace['stage_progress_lines'](tmp_path, 'hpo_screen') if '/seed_901/try_01 ' in r)
    assert ' en cola ' in row
    (sibling / 'completion.json').write_text('{"training_complete": true, "reasons": []}', encoding='utf-8')
    row = next(r for r in namespace['stage_progress_lines'](tmp_path, 'hpo_screen') if '/seed_901/try_01 ' in r)
    assert ' reemplazado ' in row and 'por try_02, que ya terminó' in row
    assert ' en cola ' not in row and ' terminado ' not in row
    (sibling / 'completion.json').unlink()
    (sibling / 'attempt.json').unlink()
    sibling.rmdir()
    after = datetime.fromtimestamp(namespace['_MONITOR_STARTED_AT'] + 1, timezone.utc).isoformat()
    with open(waiting / 'segments.jsonl', 'a', encoding='utf-8') as segments:
        segments.write(json.dumps({'started_at': after, 'resumed_from_episode': 7}) + '\n')
    row = next(r for r in namespace['stage_progress_lines'](tmp_path, 'hpo_screen') if 'HAPPO' in r)
    assert ' sin actividad ' in row and ' en cola ' not in row


def test_the_monitor_shows_the_matd3_warm_up_as_such_and_measures_the_step_rate(tmp_path):
    # SPEC-018 D-18.23, factura_v24 pilot of 2026-12-06: the three random warm-up episodes of MATD3 (D-M3-24) showed
    # as '3/3 episodios completos, cierre en curso', then the row fell back to episode 1 at gs 0; and the fps of
    # live_progress.json (a moving average written every 250 steps) still read 5 to 7 steps/s while training moved
    # 250 steps every 10 min, so the remaining time read ~90 min instead of hours.
    import time
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    namespace = {'CAMPAIGN_ID': 'x', 'IN_COLAB': False, 'PROJECT_ROOT': str(REPO)}
    exec(stage[:stage.index('stage_command =')], namespace)
    assert namespace['warmup_episodes']('MATD3') == 3 and namespace['warmup_episodes']('HAPPO') is None
    (tmp_path / 'stages').mkdir()
    (tmp_path / 'stages' / 'pilot.json').write_text(json.dumps({'stage': 'pilot', 'treatments': [
        {'treatment_id': 'pilot/matd3/e1/seed_901', 'episodes': 3, 'episode_time_steps': 8760}]}), encoding='utf-8')
    attempt = tmp_path / 'pilot' / 'matd3' / 'e1' / 'seed_901' / 'try_01'
    (attempt / 'outputs').mkdir(parents=True)
    (attempt / 'attempt.json').write_text('{}', encoding='utf-8')
    (attempt / 'child.log').write_text('[matd3] replay per_policy=43800\n', encoding='utf-8')
    live = attempt / 'outputs' / 'live_progress.json'

    def row(step, episode_step, completed, fps=6.0):
        live.write_text(json.dumps({'global_step': step, 'episode_step': episode_step, 'episode_time_steps': 8760,
                                    'completed_episode_count': completed, 'fps': fps}), encoding='utf-8')
        return namespace['stage_progress_lines'](tmp_path, 'pilot')[0]
    warm = row(21520, 4000, 2)
    assert 'calentamiento aleatorio: episodio 3/3, paso 4000/8760, gs 21520' in warm
    assert 'fuera del presupuesto' in warm and '%' not in warm and 'fin del intento' not in warm
    closed = row(26279, 8760, 3)
    assert 'calentamiento aleatorio: episodio 3/3 cerrado, gs 26279' in closed and 'cierre en curso' not in closed
    # The launcher writes the warm-up rows when the warm-up ends; training starts at gs 0.
    (attempt / 'outputs' / 'algorithm_diagnostics.jsonl').write_text('{"phase": "warmup"}\n', encoding='utf-8')
    train = row(0, 0, 0)
    assert '[....................]   0.0 % · episodio 1/3, paso 0/8760, gs 0' in train
    assert 'calentamiento' not in train
    # Two step changes the monitor saw 1200 s apart: 250 steps in 1200 s, not the 6 steps/s of the file.
    namespace['_RATE_SEEN'][attempt] = [(0, None), (250, time.time() - 1200)]
    slow = row(500, 500, 0)
    assert '0.21 pasos/s' in slow and '6 pasos/s' not in slow
    assert re.search(r'fin del intento en ~20\d\d min', slow)
    # Changes closer than RATE_MIN_SECONDS keep the file's rate.
    namespace['_RATE_SEEN'][attempt] = [(500, None)]
    assert '6 pasos/s' in row(750, 750, 0)


def test_tutorial_restart_removes_interrupted_starts_keeps_finished_attempts_and_retires_changed_inputs(tmp_path, capsys):
    cell = original = next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith('# 1.5b '))
    # The v10 pilot has finished attempts that a relaunch reuses, so the cell ships with the restart off.
    assert re.search(r'^RESTART_CAMPAIGN = False\b', cell, re.MULTILINE)
    cell = re.sub(r'^RESTART_CAMPAIGN = False\b', 'RESTART_CAMPAIGN = True', cell, count=1, flags=re.MULTILINE)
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
    from tools.colab import colab_session as cs   # the kernel imports it in 1.1b the same way
    state = {'IN_COLAB': True, 'DRIVE_BASE': campaigns, 'PROJECT_DIR': str(project), 'cs': cs,
             'bundle_manifest': {'alias': alias, 'campaign_id': campaign_id}, **_helpers_of_1_1b()}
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
    # Owner, 2026-12-15 (SPEC-018 D-18.29(8)): a campaign prepared with other inputs is never moved on its own.
    shipped = original
    # Owner, 2026-12-12: a cut never loses progress. A manifest Drive cannot read yet after a reconnection is not a
    # change of code: the cell stops and moves nothing, so the finished attempt stays where it is.
    (drive_campaign / 'outputs' / 'campaign_manifest.json').write_text('{', encoding='utf-8')
    with pytest.raises(RuntimeError, match='No se movió nada'):
        exec(shipped, state)
    assert (finished / 'completion.json').is_file() and (local_campaign / 'pilot').is_dir()
    assert not (campaigns.parent / cs.EVIDENCE_FOLDER).exists()
    # A manifest the CLI refuses (other inputs) stops the cell as shipped and moves nothing (the 2026-12-14 incident).
    (drive_campaign / 'outputs' / 'campaign_manifest.json').write_text('{}', encoding='utf-8')
    with pytest.raises(RuntimeError, match='RETIRE_CHANGED_CAMPAIGN = True'):
        exec(shipped, state)
    assert (finished / 'completion.json').is_file() and (local_campaign / 'pilot').is_dir()
    assert not (campaigns.parent / cs.EVIDENCE_FOLDER).exists()
    # Only the owner's flag retires it whole, finished attempts included: Drive moved to evidence, Colab copy removed.
    assert re.search(r'^RETIRE_CHANGED_CAMPAIGN = False\b', shipped, re.MULTILINE)
    retire = re.sub(r'^RETIRE_CHANGED_CAMPAIGN = False\b', 'RETIRE_CHANGED_CAMPAIGN = True', shipped, count=1,
                    flags=re.MULTILINE)
    exec(retire, state)
    out = capsys.readouterr().out
    assert 'La campaña se preparó con otras entradas (inputs_unrecorded' in out and 'campaña nueva de cero' in out
    retired = sorted((campaigns.parent / cs.EVIDENCE_FOLDER).glob(f'{campaign_id}_*'))
    assert len(retired) == 1
    assert (retired[0] / 'outputs' / 'pilot' / 'happo' / 'e1' / 'seed_901' / 'try_02' / 'completion.json').is_file()
    assert not drive_campaign.exists() and not local_campaign.exists()
    # A retired campaign that was not moved back stops the next run instead of preparing a new one over it.
    with pytest.raises(RuntimeError, match='retired.jsonl registra que se retiró'):
        exec(shipped, state)
    exec(retire, state)
    assert 'la 7.2 la prepara de cero' in capsys.readouterr().out


def test_tutorial_gate_precedes_acceptance_and_delivery_reads_it():
    sources = _code(_load(NOTEBOOKS[2]))
    gate = next(i for i, s in enumerate(sources) if s.startswith('# 9.2b '))
    gate_source = sources[gate]
    assert re.search(r'^RUN_GATE = False\b', gate_source, re.MULTILINE)
    # Same steps as scripts/quality/run_fresh_training_gates.ps1, bound to the campaign manifest.
    for flag in ("'--capture'", "'--collect-only'", "'--gate-mode=collection'", "'--gate-mode=execution'",
                 "'--manifest'", "'uc3m.application.training.gate_pytest'", 'PYTEST_DISABLE_PLUGIN_AUTOLOAD'):
        assert flag in gate_source, flag
    # Acceptance runs with the project Python (campaign_acceptance of 8.0, audit 2026-12-04), which forwards the gate.
    helpers = next(s for s in sources if s.startswith('# ── 8.0  Funciones de figuras'))
    assert "verify_fresh_acceptance(Path(request['manifest']), gate_report=Path(gate) if gate else None)" in helpers
    users = [i for i, s in enumerate(sources) if re.search(r'campaign_acceptance\((MANIFEST_PATH|_manifest)', s)
             or "'deliver'" in s]
    assert len(users) == 4 and all(i > gate for i in users)
    assert all("globals().get('GATE_REPORT')" in sources[i] for i in users if "'deliver'" not in sources[i])
    delivery = next(s for s in sources if "'deliver'" in s)
    assert "'--gate-report', str(GATE_REPORT)" in delivery


def test_tutorial_reads_the_analysis_where_the_pipeline_writes_it_and_answers_each_objective():
    sources = _code(_load(NOTEBOOKS[2]))
    protocol = next(s for s in sources if '9.1  Protocolo estadistico' in s)
    assert "ARTIFACT_ROOT / 'analysis'" in protocol and "'reports' / 'scientific_report.json'" not in protocol
    objectives = next(s for s in sources if s.startswith('# 9.4 '))
    # Total audit 2026-12-08: 9.4 reads the scientific report of confirm in test_2025 and asks the thesis rule
    # (D-18.17, D-M3-63) for every objective, instead of deciding with Friedman alone.
    assert "'scientific_report.json'" in objectives and 'model_selection.json' in objectives
    assert "project_call('hypotheses'" in objectives and "decided['specific']" in objectives
    assert "decided['general']" in objectives and 'seed_statistics' in objectives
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
        # SPEC-015 D-M3-56: the pilot row names every algorithm that trains other episodes.
        for name, episodes in (spec.get('episodes_by_algorithm') or {}).items():
            assert f"{name}: {episodes} x {spec['episode_time_steps']:,}".replace(',', ' ') in row, (name, row)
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
            # every term is named: the weighted ones with their formula, the weight-0 ones as computed but unweighted
            assert f'`{term}`' in section, term
            if weight == 0 and reward.CITYLEARN_V3_REWARD_TERMS[term][3] != 'pending_owner':
                # SPEC-016 D-V6-64: a defined term left at weight 0 (the *_delta terms) is declared so in the section
                assert term.endswith('_delta') and 'pesan 0 (SPEC-016 D-V6-64)' in section, term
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
    section = _markdown_cell('## Sección 8: KPIs de la campaña')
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
    by_building = namespace['figure_buildings'](buildings, REPO/'configs/evaluation/kpis.yaml')
    assert set(by_building) == {'flexibility', 'co2_emissions', 'energy_cost'}
    # SPEC-016 D-V6-118: figure 3 names each building with its code and its name (name of the schema).
    from tools.dataset.building_ids import building_labels
    ticks = {t.get_text() for f in by_building.values() for p in f.axes if p.get_title() in algorithms
             for t in p.get_yticklabels()}
    assert ticks and ticks <= set(building_labels(_configured_schema()).values()), ticks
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


def test_tutorial_figure_statistics_run_with_the_project_python():
    # Audit 2026-12-04: bootstrap_ci, hypervolume, topsis_rank, protocol_for_stage, verify_gate_report,
    # verify_fresh_acceptance and settled_by_criterion ran in Colab's Python 3.12 kernel, not in the pinned project
    # Python. No code cell of the tutorial imports uc3m in the kernel; project code runs in a subprocess with
    # PROJECT_PYTHON (project_call of 8.0, or PYTHON in 7.2) and the kernel only draws and shows.
    offenders = []
    for index, source in enumerate(_code(_load(NOTEBOOKS[2]))):
        tree = ast.parse('\n'.join('' if line.lstrip().startswith(('!', '%')) else line for line in source.splitlines()))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [node.module] if isinstance(node, ast.ImportFrom) and node.module else [a.name for a in node.names]
                offenders += [(index, source.splitlines()[0][:40], name) for name in names if name.split('.')[0] == 'uc3m']
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'import_module'
                    and node.args and isinstance(node.args[0], ast.Constant) and str(node.args[0].value).startswith('uc3m')):
                offenders.append((index, source.splitlines()[0][:40], node.args[0].value))
    assert offenders == []
    helpers = _code_cell('# ── 8.0  Funciones de figuras')
    assert "FIGURES_PYTHON = str(globals().get('PROJECT_PYTHON') or sys.executable)" in helpers
    for op in ("'protocol'", "'reports'", "'attempts'", "'axis_summary'", "'topsis'", "'kpi_summary'",
               "'acceptance'", "'gate_verify'", "'stage_protocol'", "'hv_reference'"):
        assert f"project_call({op}" in helpers or f"op == {op}" in helpers, op
    assert 'curve_attempts(MANIFEST_PATH, CURVES_STAGE)' in _code_cell('# ── 8.2  Figura 5')
    users = {'# ── 9.1': "project_call('stage_protocol'", '# 9.2b ': 'valid_gate_report(',
             '# Verifica la aceptacion': 'campaign_acceptance(', '# 9.4 ': "project_call('hypotheses'",
             '# ── 9b.1': "project_call('hv_reference')", '# ── 10.': 'campaign_acceptance(',
             '# ── INFORME TECNICO': 'campaign_acceptance('}
    for prefix, call in users.items():
        assert call in _code_cell(prefix), prefix


def test_tutorial_project_cells_run_through_the_project_python(tmp_path, capsys):
    # The cells of section 9 and 10 and the final report run against an unprepared campaign with project_call of 8.0
    # (the test interpreter plays PROJECT_PYTHON).
    import matplotlib
    matplotlib.use('Agg')
    namespace = {'PROJECT_ROOT': REPO, 'ARTIFACT_ROOT': tmp_path, 'MANIFEST_PATH': tmp_path / 'campaign_manifest.json',
                 'CONFIG': yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))}
    exec(compile(_code_cell('# ── 8.0  Funciones de figuras'), 'cell 8.0', 'exec'), namespace)
    for prefix in ('# ── 9.1', '# 9.4 ', '# ── 9b.1', '# Verifica la aceptacion'):
        exec(compile(_code_cell(prefix), prefix, 'exec'), namespace)
    out = capsys.readouterr().out
    assert 'Campaña no preparada' in out and 'Pesos TOPSIS congelados' in out
    assert 'Sin análisis registrado de confirm' in out
    reference = namespace['project_call']('hv_reference')
    from uc3m.application.evaluation.fresh_analysis import HV_REFERENCE, FrozenProtocol
    assert tuple(reference['hv_reference']) == tuple(HV_REFERENCE)
    assert tuple(reference['topsis_weights']) == tuple(FrozenProtocol.default().topsis_weights)
    endpoints = namespace['project_call']('stage_protocol', manifest=str(tmp_path / 'none.json'), stage='confirm',
                                          split='test_2025')['protocol']['confirmatory_endpoints']
    assert [tuple(e) for e in endpoints] == [tuple(e) for e in FrozenProtocol.default().confirmatory_endpoints]
    # Without 8.0 the cells stop with a message instead of importing uc3m in the kernel.
    with pytest.raises(RuntimeError, match='Ejecuta primero 8.0'):
        exec(_code_cell('# ── 9b.1'), {})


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
        assert 'cooling_device' in row['actions']
        bess = 'electrical_storage' in row['actions']                              # D-V6-120: only with a battery
        assert bess is (row['bess_kwh'] > 0) and bess is ('electrical_storage_soc' in row['observations'])
        # SPEC-016 D-V6-99: the public grid connection point; D-V6-75: the bill state plus the pending demand charge
        # of the spread reward; D-V6-98: the export price of the public grid; D-V6-103: the headroom to the import
        # limit of the connection point (D-V6-135: no export limit, no export headroom); D-V6-125: the pending direct
        # CO2 credit after the debt; D-V6-112: the remaining episode fraction, always last.
        assert 'grid_export_headroom' not in row['observations']
        assert row['observations'][-11:] == ['grid_district_net_power', 'grid_day_max_abs_power',
                                             'grid_day_mean_abs_power', 'grid_import_headroom',
                                             'bill_month_block_peak_kw',
                                             'bill_in_peak_block', 'bill_demand_usd_kw_month', 'bill_export_usd_kwh',
                                             'bill_demand_charge_debt', 'ev_direct_co2_credit',
                                             'episode_remaining_fraction']
        classes = [n.split('_')[1] for n in row['observations']
                   if n.startswith('ev_') and n.endswith('_soc_mean') and not n.startswith('ev_socket_')]
        sockets = [n for n in row['observations'] if n.startswith('ev_socket_') and n.endswith('_connected')]
        chargers = [a for a in row['actions'] if a.startswith('electric_vehicle_storage_')]
        assert len(sockets) == len(chargers)                                       # D-V6-111: 4 per socket
        tank = 'dhw_storage' in row['actions']                    # D-V6-108; no building since D-V6-127 (trial29)
        assert tank == ('dhw_storage_soc' in row['observations'])
        # SPEC-016 D-V6-91: 5 per class plus the online queue (queue_count, queue_pending_kwh)
        # grid 4 (import headroom only since SPEC-016 D-V6-135), bill 4 + debt 1, the direct CO2 credit 1 (D-V6-125)
        # and the remaining fraction 1
        assert len(row['observations']) == 20 + bess + tank + 7*len(classes) + 4*len(sockets) + 4 + 5 + 1 + 1
    assert sum('dhw_storage' in row['actions'] for row in rows) == 0        # SPEC-016 D-V6-127: DHW retired
    section = _markdown_cell('## Sección 4: Entorno Dec-POMDP')
    assert '20 valores propios' in section and '7 valores por clase' in section and 'D-V6-120' in section
    assert '4 del estado de factura y 1 de la deuda del cargo por potencia' in section
    assert '3 del punto de conexión con la red pública' in section and 'D-V6-99' in section
    assert '4 por toma de VE' in section and 'D-V6-111' in section and 'D-V6-110' in section
    assert '`episode_remaining_fraction`' in section and 'D-V6-112' in section and 'D-V6-108' in section
    assert '1 del crédito pendiente del CO₂ directo' in section and '`ev_direct_co2_credit`' in section
    assert 'D-V6-125' in section and 'Σ 1103 y 1106' in section     # tuple of iquitos_v6_trial31 (D-V6-135, D-V6-136)
    assert 'grid_export_headroom' not in section and 'D-V6-135' in section
    # Audit 2026-12-15: the reward table states the import-only excess of the code (citylearn/v3/reward.py)
    reward = _markdown_cell('## Sección 5: Función de recompensa multiobjetivo')
    assert 'máx(0, P_distrito − L_imp), lineal' in reward and 'L_exp' not in reward and 'D-V6-135' in reward


# The real record names one freeze per MADRL (pipeline.freeze_hpo); the cell reuses it only when all three are there.
FROZEN_RECORD = {'path': 'x', 'freeze_hashes': {name: 'h' for name in ('HAPPO', 'MATD3', 'MAAC')}}


def _chained_stage_cell(campaign, outcomes, tmp_path, run_stage='pilot', gate=None, preset=None, manifest=None,
                        chains=False):
    """Run cell 7.2 with a fake CLI; ``outcomes`` maps a stage to its exit code (or 'blocked').

    ``gate`` mounts stages/pilot_learning_gate.json before the run (None: no file). As the real CLI does, a pilot
    that exits 0 writes a passed gate and one that exits 3 a failed one. ``preset`` seeds the kernel globals.
    SPEC-018 D-18.16: the commands of ``uc3m.application.pipeline`` and the statistical report answer 0 unless
    ``outcomes`` names them (``('evaluate', stage, split)``, ``'freeze'``, ``('analyze', stage, split)``,
    ``'select'``); a freeze, analysis or selection that succeeds leaves the file the real command writes. Every call
    is appended to ``namespace['events']`` in order. ``manifest`` is the initial campaign_manifest.json. ``chains``
    keeps SPEC-018 D-18.29 (one ``--stage campaign`` call); False runs the stage-by-stage chain of D-18.16."""
    from types import SimpleNamespace
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    stage = stage.replace("RUN_STAGE = 'pilot'", f"RUN_STAGE = '{run_stage}'", 1)
    if not chains:
        stage = stage.replace('INDEPENDENT_CHAINS = True', 'INDEPENDENT_CHAINS = False', 1)
    launched, events = [], []
    gate_path = tmp_path / 'stages' / 'pilot_learning_gate.json'
    gate_path.parent.mkdir(parents=True, exist_ok=True)
    gate_path.unlink(missing_ok=True)
    if gate is not None:
        gate_path.write_text(json.dumps({'passed': gate}), encoding='utf-8')
    manifest_path = tmp_path / 'campaign_manifest.json'
    manifest_path.write_text(json.dumps(manifest or {}), encoding='utf-8')

    def option(argv, name):
        return argv[argv.index(name) + 1] if name in argv else None

    def pipeline(argv):
        command = argv[argv.index('uc3m.application.pipeline') + 1]
        stage_name, split, candidate = option(argv, '--stage'), option(argv, '--split'), option(argv, '--candidate')
        key = (command, stage_name, split) if command in ('evaluate', 'analyze') else command
        events.append(key + ((candidate,) if candidate else ()) if isinstance(key, tuple) else key)
        code = outcomes.get(key, 0)
        if code == 0 and command == 'freeze':
            record = json.loads(manifest_path.read_text(encoding='utf-8'))
            manifest_path.write_text(json.dumps({**record, 'configuration_freezes': FROZEN_RECORD}), encoding='utf-8')
        if code == 0 and command == 'analyze':
            (tmp_path / 'analysis' / f"{stage_name}_{split}{'_' + candidate if candidate else ''}").mkdir(parents=True)
        if code == 0 and command == 'select':
            (tmp_path / 'analysis' / 'confirm_validation_2024' / 'model_selection.json').write_text('{}', encoding='utf-8')
        return SimpleNamespace(returncode=code, report={'status': 'ok' if code == 0 else 'refused'},
                               final_sync_failed=False)

    def run_cli(argv, **kwargs):
        if 'uc3m.application.pipeline' in argv:
            return pipeline(argv)
        if 'tools/eval/build_campaign_statistical_report.py' in argv:
            key = ('report', option(argv, '--stage'), option(argv, '--split'))
            events.append(key)
            if outcomes.get(key):
                raise real_cs.CliRefused(outcomes[key], None, 'analysis not usable')
            folder = tmp_path / 'reports' / f"{option(argv, '--stage')}_{option(argv, '--split')}"
            folder.mkdir(parents=True)
            (folder / 'campaign_statistical_report.json').write_text('{}', encoding='utf-8')
            return SimpleNamespace(returncode=0, report={})
        if '--stage' not in argv:   # the copy to Drive
            return SimpleNamespace(returncode=0, report={'status': 'ok'})
        name = argv[argv.index('--stage') + 1]
        workers = 0 if outcomes.get(name) == 'blocked' else 2
        return SimpleNamespace(report={'phase_plan': {name: [{'algorithms': ['HAPPO', 'MATD3', 'MAAC'], 'workers': workers,
                                                               'reasons': ['insufficient_resources:MAAC:vram']}]}})

    def run_stage_with_sync(argv, sync, **kwargs):
        if 'uc3m.application.pipeline' in argv:
            return pipeline(argv)
        name = argv[argv.index('--stage') + 1]
        launched.append((name, argv[argv.index('--owner-authorized') + 1]))
        events.append(name)
        if name == 'campaign':
            return SimpleNamespace(returncode=outcomes.get(name, 0), report={'stage': name}, final_sync_failed=False)
        if name == 'pilot' and outcomes[name] in (0, 3):
            gate_path.write_text(json.dumps({'passed': outcomes[name] == 0}), encoding='utf-8')
        return SimpleNamespace(returncode=outcomes[name], report={'stage': name}, final_sync_failed=False)

    from tools.colab import colab_session as real_cs
    namespace = {'CAMPAIGN_ID': campaign, 'IN_COLAB': True, 'PROJECT_ROOT': tmp_path, 'PYTHON': 'python',
                 'SYNC_COMMAND': ['sync'], 'ARTIFACT_ROOT': tmp_path, 'MANIFEST_PATH': manifest_path,
                 'CAMPAIGN_CONFIG': CAMPAIGN_CONFIG, 'events': events,
                 'cs': SimpleNamespace(run_cli=run_cli, CliRefused=real_cs.CliRefused, phase_plan_lines=lambda *a: [],
                                       stage_result_lines=lambda *a: ['resumen de la etapa'],
                                       run_stage_with_sync=run_stage_with_sync,
                                       # the chain readers of the cell are the real ones (D-18.29(8))
                                       chain_states=real_cs.chain_states, chain_lines=real_cs.chain_lines,
                                       stopped_chain_alerts=real_cs.stopped_chain_alerts)}
    namespace.update(preset or {})
    try:
        exec(compile(stage, 'tutorial-7.2', 'exec'), namespace)
    except RuntimeError as stopped:
        namespace['stopped'] = str(stopped)
    return namespace, launched


ALL_STAGES_PASS = {'pilot': 0, 'hpo_screen': 0, 'hpo': 0, 'confirm': 0, 'sensitivity': 0}
# SPEC-018 D-18.16 (owner 2026-12-05): the order of one execution of cell 7.2 for the whole campaign.
WHOLE_CAMPAIGN = ['pilot', 'hpo_screen', 'hpo', ('evaluate', 'hpo', 'validation_2024'), 'freeze', 'confirm',
                  'sensitivity', ('evaluate', 'confirm', 'validation_2024'), ('analyze', 'confirm', 'validation_2024'),
                  ('report', 'confirm', 'validation_2024'), 'select', ('evaluate', 'sensitivity', 'validation_2024'),
                  ('analyze', 'sensitivity', 'validation_2024', 'p055'),
                  ('analyze', 'sensitivity', 'validation_2024', 'p065'), ('evaluate', 'confirm', 'test_2025'),
                  ('analyze', 'confirm', 'test_2025'), ('report', 'confirm', 'test_2025')]


def test_tutorial_runs_the_whole_campaign_in_one_execution(tmp_path):
    # Owner 2026-12-03 (SPEC-015 D-M3-24) and 2026-12-05 (SPEC-018 D-18.16): a verified pilot that passes the
    # learning gate is followed, in the same run of cell 7.2, by the screening, the HPO, the evaluation of the HPO on
    # validation and the freeze, the confirmation and the sensitivity, and the closing of FR-005.6: selection on
    # validation_2024 before test_2025 is opened.
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    namespace, launched = _chained_stage_cell(campaign, ALL_STAGES_PASS, tmp_path)
    assert 'stopped' not in namespace, namespace.get('stopped')
    assert namespace['events'] == WHOLE_CAMPAIGN
    assert 'Piloto' in launched[0][1] and 'Cribado' in launched[1][1] and 'HPO de' in launched[2][1]
    assert 'Confirmación' in launched[3][1] and 'Sensibilidad' in launched[4][1]
    assert all('D-18.16' in owner for _, owner in launched[3:])
    assert namespace['RUN_STAGE'] == 'sensitivity' and namespace['STAGE_TRAINING_COMPLETE'] is True
    # A relaunch from the screening continues with the rest of the campaign.
    _, launched = _chained_stage_cell(campaign, ALL_STAGES_PASS, tmp_path / 'screen', run_stage='hpo_screen', gate=True)
    assert [name for name, _ in launched] == ['hpo_screen', 'hpo', 'confirm', 'sensitivity']


def test_tutorial_independent_chains_then_the_comparison(tmp_path):
    # SPEC-018 D-18.29 (owner 2026-12-13): one CLI call trains and evaluates each MADRL on its own chain; the cell then
    # runs only the comparison of the three (analysis, selection on validation_2024, then test_2025, FR-005.6).
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    namespace, launched = _chained_stage_cell(campaign, {'campaign': 0}, tmp_path, chains=True)
    assert 'stopped' not in namespace, namespace.get('stopped')
    assert [name for name, _ in launched] == ['campaign']
    decisions = json.loads(launched[0][1])
    assert list(decisions) == ['pilot', 'hpo_screen', 'hpo', 'confirm', 'sensitivity']
    assert all('D-18.29' in decision for decision in decisions.values())
    assert namespace['events'] == ['campaign'] + WHOLE_CAMPAIGN[WHOLE_CAMPAIGN.index('sensitivity') + 1:]
    # A chain that stops stops the cell before the comparison; the complete chains keep their models.
    namespace, _ = _chained_stage_cell(campaign, {'campaign': 1}, tmp_path / 'stopped', chains=True)
    assert 'Cadenas sin completar (código 1)' in namespace['stopped']
    assert namespace['events'] == ['campaign']


def test_tutorial_relaunch_reuses_the_freeze_the_analyses_and_the_selection(tmp_path):
    # SPEC-018 D-18.16: after a cut of the session the relaunched cell keeps what was done. A registered freeze is not
    # recomputed, a published analysis, statistical report or selection is never rewritten (the commands refuse
    # it); only the evaluations run again, and they keep the existing reports.
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    _chained_stage_cell(campaign, ALL_STAGES_PASS, tmp_path)
    namespace, launched = _chained_stage_cell(campaign, ALL_STAGES_PASS, tmp_path, run_stage='confirm', gate=True,
                                              manifest={'configuration_freezes': FROZEN_RECORD})
    assert 'stopped' not in namespace, namespace.get('stopped')
    assert [name for name, _ in launched] == ['confirm', 'sensitivity']
    assert namespace['events'] == ['confirm', 'sensitivity'] + [e for e in WHOLE_CAMPAIGN[7:] if e[0] == 'evaluate']


def test_tutorial_a_refused_statistical_report_is_shown_and_the_test_still_runs(tmp_path, capsys):
    # factura_v31, 2027-01-01: a session on another server recomputes the last decimals of a published analysis and
    # the derived report is refused. It is shown; the evaluation and the analysis of test_2025 still run.
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    refused = ('report', 'confirm', 'validation_2024')
    namespace, _ = _chained_stage_cell(campaign, {**ALL_STAGES_PASS, refused: 2}, tmp_path)
    assert 'stopped' not in namespace, namespace.get('stopped')
    assert namespace['events'] == WHOLE_CAMPAIGN
    assert 'AVISO: sin informe estadístico de confirm en validation_2024' in capsys.readouterr().out


@pytest.mark.parametrize('refused, last', [
    (('evaluate', 'hpo', 'validation_2024'), 'hpo'),
    ('freeze', 'hpo'),
    (('evaluate', 'confirm', 'validation_2024'), 'sensitivity'),
    (('analyze', 'confirm', 'validation_2024'), 'sensitivity'),
    ('select', 'sensitivity'),
])
def test_tutorial_a_refused_closing_step_stops_the_campaign(tmp_path, refused, last):
    # SPEC-018 D-18.16: an incomplete evaluation or a refused freeze, analysis or selection stops the cell with its
    # reason. Without the freeze neither confirm nor sensitivity trains, and test_2025 is never opened before the
    # selection on validation_2024 (FR-005.6).
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    namespace, launched = _chained_stage_cell(campaign, {**ALL_STAGES_PASS, refused: 2}, tmp_path)
    assert launched[-1][0] == last
    assert 'incompleta' in namespace['stopped'] or 'rechazado' in namespace['stopped']
    assert namespace['events'][-1] == refused
    assert ('evaluate', 'confirm', 'test_2025') not in namespace['events']


@pytest.mark.parametrize('run_stage', ['hpo_screen', 'hpo'])
def test_tutorial_screen_and_hpo_require_a_finished_pilot_not_a_passed_gate(tmp_path, run_stage):
    # Audit 2026-12-04 (SPEC-015 D-M3-24): hpo_screen/hpo never start before the pilot finished and wrote its gate.
    # SPEC-015 D-M3-67 (owner 2026-12-08): the gate is informative; a decided gate that did not pass lets the
    # campaign go on.
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    outcomes = {'hpo_screen': 0, 'hpo': 0, 'confirm': 1}
    namespace, launched = _chained_stage_cell(campaign, outcomes, tmp_path/'none', run_stage=run_stage, gate=None)
    assert launched == [] and 'no se lanza' in namespace['stopped'] and 'pilot_learning_gate.json' in namespace['stopped']
    namespace, launched = _chained_stage_cell(campaign, outcomes, tmp_path/'false', run_stage=run_stage, gate=False)
    assert launched and launched[0][0] == run_stage                       # informative gate: the campaign goes on
    # A pilot that did not finish in this kernel blocks the later stages even if the file says otherwise.
    namespace, launched = _chained_stage_cell(campaign, outcomes, tmp_path, run_stage=run_stage, gate=True,
                                              preset={'PILOT_GATE_FAILED': True})
    assert launched == [] and 'PILOT_GATE_FAILED' in namespace['stopped']
    # A local kernel without the gate only reports it; it never calls the CLI.
    namespace, launched = _chained_stage_cell(campaign, outcomes, tmp_path, run_stage=run_stage,
                                              preset={'IN_COLAB': False})
    assert launched == [] and 'stopped' not in namespace and namespace['STAGE_TRAINING_COMPLETE'] is False


def test_tutorial_a_stage_never_starts_after_an_incomplete_or_blocked_one(tmp_path):
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 1, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot'] and 'Etapa sin completar' in namespace['stopped']
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 'blocked', 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert launched == [] and namespace['RUN_STAGE'] == 'pilot' and namespace['STAGE_TRAINING_COMPLETE'] is False
    # Audit 2026-12-04: with the execution requested, a phase without resources stops the cell with an error.
    assert 'sin iniciar' in namespace['stopped'] and 'MAAC' in namespace['stopped']
    # An incomplete screening never starts the HPO (no promotion from partial evidence), and an incomplete
    # confirmation never starts the sensitivity nor the closing of the campaign (SPEC-018 D-18.16).
    namespace, launched = _chained_stage_cell(campaign, {**ALL_STAGES_PASS, 'confirm': 1}, tmp_path / 'confirm')
    assert [name for name, _ in launched] == ['pilot', 'hpo_screen', 'hpo', 'confirm']
    assert 'Etapa sin completar' in namespace['stopped'] and namespace['events'][-1] == 'confirm'
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 0, 'hpo_screen': 1, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot', 'hpo_screen'] and 'Etapa sin completar' in namespace['stopped']
    # A refused promotion (exit code 2) stops the cell with the stage summary.
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 0, 'hpo_screen': 0, 'hpo': 2}, tmp_path)
    assert [name for name, _ in launched] == ['pilot', 'hpo_screen', 'hpo'] and 'Etapa sin completar' in namespace['stopped']
    # Exit code 3 (the CLI found no finished pilot gate, D-M3-67: the gate itself no longer stops) stops the chain
    # with an explicit message, and PILOT_GATE_FAILED blocks the screening and the HPO in this kernel.
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 3, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert [name for name, _ in launched] == ['pilot'] and namespace['PILOT_GATE_FAILED'] is True
    assert 'pilot_learning_gate.json' in namespace['stopped'] and 'Relanza el piloto' in namespace['stopped']
    again, launched = _chained_stage_cell(campaign, {'hpo_screen': 0, 'hpo': 0}, tmp_path, run_stage='hpo_screen',
                                          gate=True, preset={'PILOT_GATE_FAILED': True})
    assert launched == [] and 'no se lanza' in again['stopped']
    # Another campaign has no standing authorization: nothing is launched or chained.
    namespace, launched = _chained_stage_cell('fresh_other_campaign', {'pilot': 0, 'hpo_screen': 0, 'hpo': 0}, tmp_path)
    assert launched == []


def test_tutorial_failed_stage_prints_the_errors_of_each_treatment(tmp_path, capsys):
    # Audit 2026-12-04: when a stage ends incomplete the cell shows the CLI summary and the treatments with an error
    # in stages/<stage>_result.json, each once.
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['campaign_id']
    (tmp_path / 'stages').mkdir()
    (tmp_path / 'stages' / 'pilot_result.json').write_text(json.dumps({'treatments': [
        {'treatment_id': 'pilot/happo/e1/seed_901', 'error': 'child exited 1'},
        {'treatment_id': 'pilot/maac/e1/seed_901'}]}), encoding='utf-8')
    namespace, launched = _chained_stage_cell(campaign, {'pilot': 1}, tmp_path)
    out = capsys.readouterr().out
    assert [name for name, _ in launched] == ['pilot'] and 'Etapa sin completar' in namespace['stopped']
    assert out.count('ERROR pilot/happo/e1/seed_901: child exited 1') == 1 and 'resumen de la etapa' in out
    assert 'pilot/maac' not in out.split('resumen de la etapa', 1)[1]
    assert namespace['stage_error_lines'](tmp_path, 'hpo') == []


# Remnants of factura_v20 and earlier (4 algorithms, two phases, 288 HPO candidates and 108 promoted, 18 + 12
# contrasts, trial13 on the site before D-V6-62, attempts that never resumed) that the audit of 2026-12-03 removed from the
# current text (SPEC-015 D-M3-14, D-M3-24..27; SPEC-016 D-V6-62). The historical notes of cell 0 do not use them.
RETIRED_CURRENT_TEXT = (
    r'\b288\b', r'(?:esos|por ejemplo) 108\b', r'\bdos fases\b', r'\bcuatro intentos\b', r'\b18 pares\b',
    r'frente a RBC \(12\)', r'\bcuatro MADRL\b', r'\btrial13\b', r'sin reanudaci',
    r"show_pilot_treatments\('(?!(?:HAPPO|MATD3|MAAC)')", r"madrl_algorithm='(?!(?:HAPPO|MATD3|MAAC)')",
    r'madrl_citylearn_v3_modular_colab',
    r'HPO, confirmación y sensibilidad se lanzan', r'se lanza con su autorización explícita',
    r'hpo, confirm y sensitivity exigen', r'Tras un intento fallido no entra ninguno nuevo',
    # SPEC-018 D-18.3 and SPEC-015 D-M3-36 (owner 2026-12-04): pilot and screen on the 3 development seeds (9 and
    # 72 attempts) and the robust gate; D-M3-31: HAPPO does 240 gradient steps per year; D-M3-46: the trace is no
    # longer provisional; D-V6-64: the uncontrolled run never saturates; D-V6-69: bill_cost reads export_price.
    r'\b24 intentos\b', r'\b24 candidatos(?! ×)', r'\bcribado 24\b', r'\bsemilla 901\b', r'último episodio > primero',
    r'del primer al último episodio del piloto', r'\(una semilla\)', r'tiene una semilla', r'sus 3 intentos',
    r'piloto 3 tratamientos', r'20 pasos de gradiente por año', r'minilotes de 2 190', r'D-18\.6 provisional',
    r'satura en el 11 %', r'aún no publica el nombre del campo',
    # Independent audit 2026-12-05: trial15 is the configured dataset and cell 7.2 chains confirm and sensitivity
    # (SPEC-018 D-18.16), so these two sentences contradicted the code.
    r'el dataset configurado hoy, el schema liquida', r"CONTINUE_AFTER_PILOT = \('hpo_screen', 'hpo'\)",
)


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_current_text_has_no_retired_campaign_figures(relative):
    offenders = [(index, pattern) for index, cell in enumerate(_load(relative)['cells'])
                 for pattern in RETIRED_CURRENT_TEXT if re.search(pattern, _source(cell))]
    assert offenders == []


# SPEC-016 D-V6-62 (owner 2026-12-06): the site's building count, read from its operation registry
SITE_COUNT = len(yaml.safe_load((REPO/'configs/dataset/building_operation.yaml').read_text(encoding='utf-8'))['buildings'])


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_every_building_or_agent_count_in_a_notebook_is_the_site_count(relative):
    # Any count of buildings or agents in any cell (current text and historical notes) is the site's own.
    offenders = [(index, match.group(0)) for index, cell in enumerate(_load(relative)['cells'])
                 for match in re.finditer(r'\b(\d+) (?:edificios|buildings|agentes|agents)\b', _source(cell))
                 if int(match.group(1)) != SITE_COUNT]
    assert SITE_COUNT > 0 and offenders == []


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_no_notebook_names_a_retired_algorithm(relative):
    # Owner 2026-12-03 (SPEC-015 D-M3-26): the thesis has exactly 3 MADRL (HAPPO, MATD3, MAAC); the notebooks that
    # drive training name no other algorithm in any cell, list, monitor, diagram or table.
    retired = 'MAS' + 'AC'
    offenders = [index for index, cell in enumerate(_load(relative)['cells'])
                 if re.search(retired, _source(cell), re.IGNORECASE)]
    assert offenders == []


def test_tutorial_stage_flow_diagram_chains_the_authorized_stages():
    # Diagram 5: the gate of the pilot only informs (D-M3-67): the screen, the promotion and the HPO always follow
    # without a cut (owner 2026-12-03, CONTINUE_AFTER_PILOT), and the freeze comes after the HPO.
    diagram = _code_cell('# ── 0.5  Diagrama 5')
    lines = [line.strip() for line in diagram.splitlines()]
    assert 'D-M3-67' in diagram and 'STOP' not in diagram
    assert [line for line in lines if 'GATE -->' in line] == [line for line in lines if line.startswith('START -->')]
    assert any(line.startswith('START --> PREP --> PILOT --> GATE -->|"aprenda o no')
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
    seeds = campaign['stages']['pilot']['seeds']
    seeds = seeds if isinstance(seeds, list) else campaign['seeds'][seeds]   # a named group (SPEC-018 D-18.3)
    pilot = len(campaign['algorithms'])*len(seeds)*len(campaign['stages']['pilot']['scenarios'])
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


@pytest.mark.parametrize('relative', NOTEBOOKS[:2] + (LOAD_ENVIRONMENT,))
def test_secondary_notebooks_never_install_in_the_colab_kernel(relative, tmp_path, monkeypatch, capsys):
    # Audit 2026-12-04: these notebooks cloned the default branch with 'git clone --recursive' (failing on a rerun)
    # and pip-installed into Colab's Python 3.12 kernel, where numpy 1.23.5 / pandas<2.1 do not install. In Colab they
    # now require the server prepared by the tutorial (0.verify -> 1.4) or stop with a message naming it.
    import sys
    import types
    code = _code(_load(relative))
    setup = next(s for s in code if 'COLAB_PYTHON' in s)
    assert code.index(setup) == 0 and 'RUN_COLAB_INSTALL' not in setup
    for source in code:
        live = '\n'.join(_uncommented(source))
        assert "'git', 'clone'" not in live and "[sys.executable, '-m', 'pip'" not in live, relative
    google = types.ModuleType('google')
    colab = types.ModuleType('google.colab')
    google.colab = colab
    monkeypatch.setitem(sys.modules, 'google', google)
    monkeypatch.setitem(sys.modules, 'google.colab', colab)
    monkeypatch.chdir(tmp_path)
    patched = setup.replace("Path('/content/", f"Path('{(tmp_path / 'content').as_posix()}/")
    with pytest.raises(RuntimeError, match='0.verify → 1.4 de madrl_citylearn_v3_tutorial.ipynb'):
        exec(patched, {})
    venv = tmp_path / 'content' / 'MADRLCitytleranflexresdr' / '.venv39-citylearn-v3' / 'bin'
    venv.mkdir(parents=True)
    (venv / 'python').write_text('', encoding='utf-8')
    namespace = {}
    if relative == NOTEBOOKS[0]:
        # The CLI notebook runs every project command in a subprocess with the tutorial's Python 3.9.
        exec(patched, namespace)
        assert namespace['PROJECT_PYTHON'] == str(venv / 'python') and namespace['IN_COLAB'] is True
    else:
        # The QuickStart and load_environment run CityLearn in the kernel: a 3.12 kernel stops.
        monkeypatch.setattr(sys, 'version_info', (3, 12, 0))
        monkeypatch.setattr(sys, 'version', '3.12.0 (fake)')
        with pytest.raises(RuntimeError, match='Python 3.9 del proyecto'):
            exec(patched, namespace)
    monkeypatch.delitem(sys.modules, 'google.colab')
    monkeypatch.delitem(sys.modules, 'google')
    local = {}
    exec(setup, local)
    assert local['IN_COLAB'] is False and 'Kernel local' in capsys.readouterr().out


def test_cli_notebook_refuses_to_train_in_colab():
    # Audit 2026-12-04: the CLI notebook ran a stage with capture_output=True, no live output and no Drive copy.
    stage = next(s for s in _code(_load(NOTEBOOKS[0])) if 'EXECUTE_STAGE = False' in s)
    stage = stage.replace('EXECUTE_STAGE = False', 'EXECUTE_STAGE = True', 1)
    with pytest.raises(RuntimeError, match='En Colab ejecuta la etapa con la celda 7.2 del tutorial'):
        exec(stage, {'IN_COLAB': True, 'PYTHON': 'python'})
    acceptance = next(s for s in _code(_load(NOTEBOOKS[0])) if 'verify_fresh_acceptance' in s)
    assert not re.search(r'^\s*(from|import) uc3m', acceptance, re.MULTILINE) and 'subprocess.run([PYTHON' in acceptance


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


_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _qualified_definitions(tree):
    """Every function and class of a module, nested ones under their enclosing def or class (an ``if`` or a
    ``try`` is no scope: a helper defined under ``if name not in globals()`` counts as a module helper)."""
    found = []

    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, _DEFINITIONS):
                found.append('.'.join(scope + (child.name,)))
                visit(child, scope + (child.name,))
            else:
                visit(child, scope)
    visit(tree, ())
    assert len(found) == sum(isinstance(n, _DEFINITIONS) for n in ast.walk(tree))   # ast.walk sees no more
    return found


def _subprocess_sources(tree):
    """Python code held in string literals of a cell (run with PROJECT_PYTHON -c); an f-string keeps its literal
    parts with each placeholder replaced by 0. A literal that is not Python with a def or a class is skipped."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            text = node.value
        elif isinstance(node, ast.JoinedStr):
            text = ''.join(part.value if isinstance(part, ast.Constant) else '0' for part in node.values)
        else:
            continue
        if 'def ' not in text and 'class ' not in text:
            continue
        try:
            inner = ast.parse(text)
        except SyntaxError:
            continue
        if any(isinstance(n, _DEFINITIONS) for n in ast.walk(inner)):
            yield inner


def _normalized_body(function):
    """Body of a function without names of the function itself, line numbers or docstring (copies compare equal)."""
    body = function.body[1:] if (function.body and isinstance(function.body[0], ast.Expr)
                                 and isinstance(getattr(function.body[0], 'value', None), ast.Constant)
                                 and isinstance(function.body[0].value.value, str)) else function.body
    return ast.dump(ast.Module(body=list(body), type_ignores=[]), annotate_fields=False, include_attributes=False)


# Simple names legitimately defined more than once in one notebook (none so far): add with the reason.
_NAMES_ALLOWED_TWICE = frozenset()


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_notebook_cells_are_never_duplicated(relative):
    """Owner request 2026-12-04 (hardened by the WP-TRACE audit, D-18.11): every cell is synchronized once; no
    copy of a cell or of a helper survives, nested or guarded helpers and the code run in subprocesses included."""
    cells = _load(relative)['cells']
    ids = [c.get('id') for c in cells]
    assert len(ids) == len(set(ids)), f'{relative}: repeated cell ids'
    seen, defined, simple_names, bodies = {}, {}, {}, {}
    for index, cell in enumerate(cells):
        source = _source(cell).strip()
        if source:
            assert (cell['cell_type'], source) not in seen, (relative, seen.get((cell['cell_type'], source)), index)
            seen[(cell['cell_type'], source)] = index
        if cell['cell_type'] != 'code':
            continue
        body = '\n'.join(line for line in source.splitlines() if not line.lstrip().startswith(('!', '%')))
        tree = ast.parse(body)
        names = [('kernel', name) for name in _qualified_definitions(tree)]
        names += [('subprocess', name) for inner in _subprocess_sources(tree) for name in _qualified_definitions(inner)]
        for key in names:
            assert key not in defined, (relative, key, defined.get(key), index)
            defined[key] = index
        # Second audit 2026-12-04 (M-5): the same helper copied under another scope (a nested copy, or one per
        # sibling function) is caught by its simple name and by its normalized body.
        for kind, module in [('kernel', tree)] + [('subprocess', inner) for inner in _subprocess_sources(tree)]:
            for node in ast.walk(module):
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                simple = (kind, node.name)
                if node.name not in _NAMES_ALLOWED_TWICE:
                    assert simple not in simple_names, (relative, simple, simple_names.get(simple), index)
                    simple_names[simple] = index
                body = _normalized_body(node)
                if len(node.body) > 1 or len(body) > 200:
                    assert body not in bodies, (relative, node.name, bodies.get(body), index)
                    bodies[body] = (node.name, index)


# --- WP-TRACE (owner decision 2026-12-04): step traces, dataset preview and pedagogical text ---------------------

def test_tutorial_trace_cells_say_there_is_no_trace_and_draw_nothing(tmp_path, capsys):
    # 8.6 and 8.7 on a campaign that was never evaluated: they say so and draw no figure.
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    namespace = {'PROJECT_ROOT': REPO, 'MANIFEST_PATH': tmp_path/'campaign_manifest.json',
                 'CONFIG': yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))}
    exec(compile(_code_cell('# ── 8.0  Funciones de figuras'), 'cell 8.0', 'exec'), namespace)
    plt.close('all')
    for prefix in ('# ── 8.6  Figuras 6-10', '# ── 8.7  Ganancia por eje'):
        exec(compile(_code_cell(prefix), prefix, 'exec'), namespace)
    out = capsys.readouterr().out
    assert 'Sin traza por paso de confirm en test_2025 (E1): campaign_not_prepared' in out
    assert 'Traza por paso tomada de la etapa confirm (test_2025, E1); etapas que la guardan: confirm, sensitivity' in out
    assert 'Tabla y panel de la etapa confirm (test_2025, E1)' in out
    assert 'Sin informes verificados de confirm en test_2025' in out
    assert 'Sin supervision.json de intentos aceptados de confirm (E1): campaign_not_prepared' in out
    assert plt.get_fignums() == [] and 'TRACE_FIGURES' not in namespace
    helpers = _code_cell('# ── 8.0  Funciones de figuras')
    for op in ("'step_traces'", "'reference_gains'", "'reward_terms'"):
        assert f'op == {op}' in helpers, op
    # Audit B9: without 2.1 (MANIFEST_PATH) and without 8.0 (project_call) both cells stop with a message.
    for prefix in ('# ── 8.6  Figuras 6-10', '# ── 8.7  Ganancia por eje'):
        with pytest.raises(RuntimeError, match='Ejecuta primero la celda 2.1'):
            exec(_code_cell(prefix), {})
        with pytest.raises(RuntimeError, match='Ejecuta primero 8.0'):
            exec(_code_cell(prefix), {'MANIFEST_PATH': tmp_path/'campaign_manifest.json'})


def test_tutorial_section_8_lists_the_trace_figures_and_the_primary_kpi_formulas():
    import importlib
    section = _markdown_cell('## Sección 8: KPIs de la campaña')
    for figure in ('6', '7', '8', '9', '10'):
        assert f'| {figure} | 8.6 |' in section, figure
    assert _code_cell('# ── 8.6  Figuras 6-10') and _code_cell('# ── 8.7  Ganancia por eje')
    formulas = _markdown_cell('### 8.A Fórmulas de los KPI primarios')
    assert '**La recompensa es la señal de aprendizaje; los KPI juzgan el episodio.**' in formulas
    catalog = yaml.safe_load((REPO/'configs/evaluation/kpis.yaml').read_text(encoding='utf-8'))
    primary = [d['name'] for d in catalog['definitions'] if d.get('primary')]
    assert len(primary) == 5 and all(f'`{name}`' in formulas for name in primary)
    assert [name for members in catalog['axes'].values() for name in members] == primary
    comparable = importlib.import_module('uc3m.application.evaluation.kpi_contract').comparable_kpi_names()
    counts = [len(comparable[axis][1]) for axis in ('flexibility', 'co2_emissions', 'energy_cost')]
    assert f'Los **{sum(counts)} KPI comparables**' in formulas
    assert f'{counts[0]} de flexibilidad, {counts[1]} de CO2 y {counts[2]} de costo' in formulas
    assert r'$g=\frac{b-c}{\lvert b\rvert}$' in formulas and r'10^{-12}' in formulas   # oriented_gain, ZERO_BASELINE
    assert 'determinista y congelada' in formulas and 'deterministic=True' in formulas
    figures = _markdown_cell('### 8.6 Figuras 6 a 10')
    assert 'step_trace_<candidato>.npz' in figures and 'evaluation_manifest.json' in figures


def test_tutorial_section_0_has_the_glossary_and_the_citylearn_version_note():
    glossary = _markdown_cell('### 0.A Glosario y versión de CityLearn')
    for term in ('Dec-POMDP', 'CTDE', 'BESS', 'G2V / V2G / V2B', 'SOC', 'Bloque de punta', 'IQM', 'Holm'):
        assert f'| **{term}** |' in glossary, term
    version = re.search(r"__version__ = '([^']+)'", (REPO/'CityLearn/citylearn/__init__.py').read_text(encoding='utf-8'))
    assert f'`{version.group(1)}`' in glossary and 'CityLearn v3 no es CityLearn 3.x' in glossary


def test_tutorial_dataset_cells_read_the_configured_dataset(capsys):
    # 3.1, 3.2, 4.1 and 4.2 take DATASET_ROOT from 2.1 (or the configuration); none fixes a trial in its code.
    import os
    import sys as _sys
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    prefixes = ('# ── 3.1', '# ── 3.2', '# ── 4.1', '# ── 4.2')
    for prefix in prefixes:
        assert not re.search(r'iquitos_v6_trial\d+', _code_cell(prefix)), prefix
        assert 'DATASET_ROOT' in _code_cell(prefix), prefix
    namespace = {'PROJECT_ROOT': REPO, 'PROJECT_PYTHON': _sys.executable}
    previous = os.environ.get('PYTHONPATH')
    try:
        exec(compile(_code_cell('# ── 3.2'), 'cell 3.2', 'exec'), namespace)
    finally:
        plt.close('all')
        if previous is None:
            os.environ.pop('PYTHONPATH', None)
    preview = namespace['DATASET_PREVIEW']
    schema = json.loads((REPO/config['dataset_root']/'splits/train_2023/schema.json').read_text(encoding='utf-8'))
    active = [name for name, value in schema['buildings'].items() if value.get('include', True)]
    assert namespace['DATASET_ROOT'] == REPO/config['dataset_root']
    assert preview['building'] == active[0] and preview['buildings'] == active and preview['rows'] == 8760
    assert len(preview['non_shiftable_load']) == len(preview['carbon_intensity']) == 8760
    classes = {c['hardware']['vehicle_class'] for b in schema['buildings'].values() for c in (b.get('chargers') or {}).values()}
    assert set(preview['ev_availability']) == classes
    assert sum(row['tomas'] for row in preview['ev_availability'].values()) == sum(
        len(b.get('chargers') or {}) for b in schema['buildings'].values())
    assert set(namespace['DATASET_DESCRIBE'].index.get_level_values(0)) == set(active)
    assert 'edificio ' + active[0] in capsys.readouterr().out


def test_tutorial_building_control_shows_bess_efficiency_initial_soc_and_socket_power(capsys):
    # 4.2 on the real environment: BESS efficiency and initial SOC, nominal power of every socket of the schema.
    import os
    import sys as _sys
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    schema = json.loads((REPO/config['dataset_root']/'splits/train_2023/schema.json').read_text(encoding='utf-8'))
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
    for row in namespace['BUILDING_CONTROL']:
        if 'electrical_storage' not in schema['buildings'][row['building']]:     # D-V6-120: no battery, no BESS row
            assert not any(item.startswith('BESS ') for item in row['controlled']), row['building']
            continue
        bess = schema['buildings'][row['building']]['electrical_storage']['attributes']
        text = next(item for item in row['controlled'] if item.startswith('BESS '))
        assert f"eficiencia {bess['efficiency']:.2f}, SOC inicial {bess['initial_soc']:.2f}" in text, text
    sockets = namespace['SOCKET_POWER']
    declared = {charger: value['attributes'] for b in schema['buildings'].values()
                for charger, value in (b.get('chargers') or {}).items()}
    assert sorted(sockets['toma']) == sorted(declared)
    for _, socket in sockets.iterrows():
        assert socket['potencia_nominal_kw'] == pytest.approx(declared[socket['toma']]['nominal_power'])
        assert socket['descarga_max_kw'] == pytest.approx(declared[socket['toma']]['max_discharging_power'])
    assert f'Potencia nominal de cada toma ({len(declared)} tomas)' in capsys.readouterr().out
    # SPEC-016 D-V6-118: every row and socket carries the building's name (name of the schema).
    names = {name: info['name'] for name, info in schema['buildings'].items()}
    assert {row['building']: row['name'] for row in namespace['BUILDING_CONTROL']} == names
    assert all(names[b] == n for b, n in zip(sockets['edificio'], sockets['nombre']))


# --- WP-TRACE audit corrections (2026-12-04) -----------------------------------------------------------------------

def test_tutorial_cell_1_4_needs_cell_1_3_and_keeps_no_copy_of_its_helpers():
    # Audit M1 (D-18.11): 1.4 used to redefine same_executable and restart_runtime under `if ... not in globals()`.
    cell = _code_cell('# 1.4 Configurar sys.path')
    tree = ast.parse(cell)
    defined = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    assert not defined & {'same_executable', 'restart_runtime'}
    setup = _code_cell('# 1.3 Instalar dependencias')
    assert {'same_executable', 'restart_runtime'} <= {n.name for n in ast.parse(setup).body
                                                      if isinstance(n, ast.FunctionDef)}
    with pytest.raises(RuntimeError, match='ejecuta primero la celda 1.3'):
        exec(compile(cell, 'cell 1.4', 'exec'), {})
    with pytest.raises(RuntimeError, match='Falta restart_runtime de la celda 1.3'):
        exec(compile(cell, 'cell 1.4', 'exec'), {'same_executable': lambda left, right: True})


def test_tutorial_ev_discharge_is_v2b_only_under_d_v6_131():
    # Audit M5: only the pickups discharge (D-18.4; D-V6-45 is superseded); SPEC-016 D-V6-131 (owner 2026-12-08): the
    # discharge is V2B only, to the building or its BESS, never exported (replaces the V2G export of D-V6-63).
    # SPEC-016 D-V6-133 (owner 2026-12-15) adds V2G to the grid only in the peak block, above the next trip's energy;
    # the text must name both rules and never the superseded "never to the grid" (audit 2026-12-15).
    glossary = _markdown_cell('### 0.A Glosario y versión de CityLearn')
    section = _markdown_cell('## Sección 4: Entorno Dec-POMDP')
    control = _markdown_cell('### 4.2 Control, acciones y observaciones')
    code = _code_cell('# ── 4.2  Control, acciones y observaciones')
    for text in (glossary, section, control, code):
        assert 'D-18.4' in text
        for mention in re.finditer('D-V6-45', text):
            assert 'sustituye a D-V6-45' in text[max(0, mention.start() - 20):mention.end()], text[mention.start() - 80:]
    for text in (glossary, section):
        assert 'V2B' in text and 'D-V6-131' in text and 'V2G con exportación' not in text
        assert 'D-V6-133' in text and 'nunca a la red' not in text and 'nunca hacia la red' not in text
    assert 'D-V6-133' in code and 'nunca a la red' not in code
    assert 'V2L' not in section
    assert '-1, -0.25, 0, 0.25, 1' in section and '-0.5' not in section       # D-V6-66 BESS levels


def test_tutorial_bill_formula_separates_import_and_export_at_the_export_price():
    # Audit M6: import at the energy tariff, export credited at p_exp (D-18.9), never netted inside the hour.
    formulas = _markdown_cell('### 8.A Fórmulas de los KPI primarios')
    bill = next(line for line in formulas.splitlines() if '`bill_cost_total`' in line and line.startswith('| E3'))
    assert r'P^{+}_{b,t}' in bill and r'p^{\mathrm{exp}}_{t}\,P^{-}_{b,t}' in bill and r'-\Delta t' in bill
    assert r'P^{+}_{b,t}=\max(P_{b,t},0)' in formulas and r'P^{-}_{b,t}=\max(-P_{b,t},0)' in formulas
    # SPEC-016 D-V6-121 (2026-12-06) replaced the generation component of D-18.9 by the effective busbar price, capped
    assert 'D-V6-121' in formulas and 'precio en barra efectivo' in formulas and 'con tope en el precio de compra' in formulas
    # SPEC-016 D-V6-69: bill_cost.py credits the export with the trace series export_price; without it (trial14) the
    # export is net billing at the energy rate. The pending-integration note is gone.
    assert "`export_price`" in formulas and '`bill_cost.py`' in formulas and 'trial14' in formulas
    assert '<!--' not in formulas and 'se alinea con esta fórmula' not in formulas


def test_tutorial_trace_text_states_the_measured_size_and_the_departure_rule():
    # Audit M3 and M2: one size estimate (to be measured) and the KPI departures in the 8.6 text.
    figures = _markdown_cell('### 8.6 Figuras 6 a 10')
    assert 'estimación por medir' in figures and 'al menos unos 5,4 GB' in figures and 'unos 7-9 GB' in figures
    assert '1,5 GB' not in figures and '7,5 GB' not in figures
    assert '`ev_departure_success_rate`' in figures and 'episodio truncado' in figures
    assert 'un nombre mal escrito es un error' in figures
    cell = _code_cell('# ── 8.6  Figuras 6-10')
    assert "'Acción enviada (unidades del canal)'" in cell and "set_xlabel('Edificio')" in cell


def test_tutorial_campaign_status_cell_does_not_repeat_its_docstring():
    # Audit Building_8.
    cell = _code_cell('# 2.1b  Estado de la campaña')
    function = next(n for n in ast.parse(cell).body if isinstance(n, ast.FunctionDef))
    docstring = ast.get_docstring(function)
    assert cell.count(docstring) == 1


# --- WP-NB, decisions of 2026-12-04 (SPEC-016 D-V6-74, SPEC-018 D-18.3 and D-18.13, SPEC-015 D-M3-29..46) ----------

def _configured_campaign():
    return yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))


def _configured_schema():
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    return json.loads((REPO/config['dataset_root']/'splits/train_2023/schema.json').read_text(encoding='utf-8'))


def _stage_attempts(stage):
    campaign = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    spec = campaign['stages'][stage]
    seeds = spec['seeds'] if isinstance(spec['seeds'], list) else campaign['seeds'][spec['seeds']]
    native = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))
    if stage == 'hpo_screen':
        grid = dict(native['hyperparameter_grid'])
        sizes = []
        for name in campaign['algorithms']:
            override = (native['algorithms'][name].get('hyperparameter_grid_override') or {})
            size = 1
            for key, values in grid.items():
                size *= len(override.get(key, values))
            sizes.append(size)
        return sum(sizes)*len(seeds)*len(spec['scenarios'])
    return len(campaign['algorithms'])*len(seeds)*len(spec['scenarios'])


@pytest.mark.parametrize('relative', ALL_NOTEBOOKS)
def test_notebook_code_never_hard_codes_a_building_name(relative):
    # SPEC-016 D-V6-74: trial15 names the buildings Building_0..13 (trial14 used the inventory ID); the code reads the
    # names from the schema (or resolves an inventory ID with tools.dataset.building_ids), never a literal. The agent
    # diagram 0.3 is the one cell that shows the map on purpose.
    offenders = [(index, match.group(0)) for index, source in enumerate(_code(_load(relative)))
                 if not source.startswith('# ── 0.3') for match in re.finditer(r'Building_\d+', source)]
    assert offenders == []


def test_tutorial_agent_diagram_numbers_agents_from_zero_with_both_ids():
    # SPEC-016 D-V6-74 (coordinator, 2026-12-04): agent k is Building_k, with its inventory ID next to it; since step 2
    # of SPEC-018 D-18.13 (2026-12-05) the configured dataset is renamed (trial15, trial24 since D-18.20, trial27 since D-18.21).
    # SPEC-016 D-V6-118: one code, shown with the building's name.
    from tools.dataset.building_ids import building_labels
    mapping = list(building_labels(_configured_schema()).items())
    diagram = _code_cell('# ── 0.3')
    for k in (0, 1, len(mapping) - 1):
        name, label = mapping[k]
        assert name == f'Building_{k}' and f'Agente {k} · {label}' in diagram, (k, label)
    assert 'Agente 1 · Building_0' not in diagram and f'Agente {len(mapping)} ' not in diagram
    assert 'π₀(a₀|o₀)' in diagram and 'π₁₃(a₁₃|o₁₃)' in diagram and 'π₁₄' not in diagram
    assert 'concat(o₀,...,o₁₃)' in diagram
    trial = _configured_campaign()['dataset_root'].rsplit('_', 1)[1]          # the configured dataset, renamed
    assert trial in diagram and 'building_id_map.json' in diagram and 'trial14' not in diagram


def test_tutorial_dataset_preview_resolves_an_inventory_id_and_labels_every_building(capsys):
    # SPEC-016 D-V6-74: PREVIEW_BUILDING may be an inventory number (dataset_name finds its schema key in trial14 and
    # trial15) and every building is shown with its original ID.
    import os
    import sys as _sys
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from tools.dataset.building_ids import building_labels, dataset_name, originals_by_name
    schema = _configured_schema()
    source = _code_cell('# ── 3.2')
    assert source.count('PREVIEW_BUILDING = None') == 1
    number = sorted(originals_by_name(schema).values())[2]
    namespace = {'PROJECT_ROOT': REPO, 'PROJECT_PYTHON': _sys.executable}
    previous = os.environ.get('PYTHONPATH')
    try:
        exec(compile(source.replace('PREVIEW_BUILDING = None', f'PREVIEW_BUILDING = {number}'), 'cell 3.2', 'exec'),
             namespace)
    finally:
        plt.close('all')
        if previous is None:
            os.environ.pop('PYTHONPATH', None)
    preview = namespace['DATASET_PREVIEW']
    labels = building_labels(schema)                                            # SPEC-016 D-V6-118
    assert preview['building'] == dataset_name(schema, number)
    assert preview['labels'] == {name: labels[name] for name in preview['buildings']}
    assert 'nombre' in namespace['DATASET_DESCRIBE'].index.names
    assert f"edificio {labels[preview['building']]}" in capsys.readouterr().out


def test_tutorial_figure_helpers_label_buildings_with_the_schema_of_the_campaign(tmp_path):
    # SPEC-016 D-V6-74: building_label of 8.0 reads original_id from the schema of DATASET_ROOT (trial15) or the
    # number of the name (trial14); an unknown name is shown as it is.
    import matplotlib
    matplotlib.use('Agg')
    split = tmp_path/'dataset'/'splits'/'train_2023'
    split.mkdir(parents=True)
    # SPEC-016 D-V6-118: the schema's name of the building; an older schema shows its original_id if it differs.
    (split/'schema.json').write_text(json.dumps({'buildings': {'Building_0': {'original_id': 'Building_0', 'name': 'A'},
                                                               'Building_1': {'original_id': 'Building_4'},
                                                               'Building_2': {'original_id': 'Building_2'}}}),
                                     encoding='utf-8')
    renumbered = {'PROJECT_ROOT': REPO, 'DATASET_ROOT': tmp_path/'dataset'}
    exec(compile(_code_cell('# ── 8.0  Funciones de figuras'), 'cell 8.0', 'exec'), renumbered)
    assert renumbered['building_label']('Building_0') == 'Building_0 (A)'
    assert renumbered['building_label']('Building_1') == 'Building_1 (Building_4)'
    assert renumbered['building_label']('Building_2') == 'Building_2'
    assert renumbered['building_label']('otro') == 'otro'
    configured = {'PROJECT_ROOT': REPO}
    exec(compile(_code_cell('# ── 8.0  Funciones de figuras'), 'cell 8.0', 'exec'), configured)
    schema = _configured_schema()
    first = next(iter(schema['buildings']))
    assert configured['building_label'](first) == f"{first} ({schema['buildings'][first]['name']})"
    for prefix in ('# ── 8.5', '# ── 8.6  Figuras 6-10'):
        assert 'building_label' in _code_cell(prefix), prefix


def test_load_environment_lists_the_buildings_with_their_original_id(capsys):
    from tools.dataset.building_ids import original_label, originals_by_name
    cell = next(s for s in _code(_load(LOAD_ENVIRONMENT)) if s.startswith('# Configuracion portable'))
    namespace = {}
    exec(compile(cell, 'load_env-04', 'exec'), namespace)
    schema = _configured_schema()
    assert namespace['buildings'] == list(schema['buildings'])
    expected = {name: original_label(n) for name, n in originals_by_name(schema).items()}
    assert namespace['BUILDING_IDS'] == expected
    first = next(iter(expected))
    assert f'{first} ({expected[first]})' in capsys.readouterr().out


def test_tutorial_text_states_the_decisions_of_2026_12_04():
    heading = _source(_load(NOTEBOOKS[2])['cells'][0])
    # SPEC-018 D-18.21 (owner 2026-12-06): factura_v24 is prepared on trial27 and factura_v23 is retired; D-18.24 stops
    # the factura_v24 pilot and repeats it as factura_v25 with MATD3 under SPEC-015 D-M3-52; D-18.25 retires factura_v25
    # unlaunched for factura_v26, MATD3 with train_interval 25 (D-M3-53); D-18.26 (owner 2026-12-08) follows the
    # factura_v26 pilot with factura_v27: trend-only gate (D-M3-55), parallel evaluations (D-M3-54) and HAPPO training
    # 6 pilot episodes (D-M3-56). The campaign history is in the README.
    campaign = _configured_campaign()
    version = campaign['storage_alias'].rsplit('_', 1)[1]
    assert version in heading and campaign['dataset_root'].rsplit('/', 1)[1] in heading
    assert 'factura_v22' not in heading.split('## Protocolo')[0]
    for retired in ('factura_v24', 'factura_v25', 'factura_v26'):
        assert retired not in heading.split('El historial')[0], retired
    for decision in ('D-V6-76', 'D-V6-90', 'D-V6-94', 'D-V6-95', 'D-V6-97', 'D-18.21', 'D-18.24', 'D-18.25', 'D-18.26', 'D-M3-52', 'D-M3-53',
                     'D-M3-54', 'D-M3-55', 'D-M3-57', 'D-M3-58', 'D-M3-59', 'D-M3-60',
                     'D-V6-114',
                     'D-V6-115', 'D-V6-116'):
        assert decision in heading, decision
    for decision in ('D-M3-29', 'D-M3-31', 'D-M3-32', 'D-M3-35', 'D-M3-36', 'D-V6-69', 'D-V6-70', 'D-V6-73',
                     'D-V6-74'):
        assert decision in heading, decision
    pilot, screen = _stage_attempts('pilot'), _stage_attempts('hpo_screen')
    assert f'{pilot} intentos' in heading and f'{screen} intentos' in heading
    grid = _markdown_cell('### 6.1 Fuente única de hiperparámetros')
    assert f'piloto {pilot} tratamientos, cribado {screen}' in grid
    rows = {name: next(line for line in grid.splitlines() if line.startswith(f'| **{name}**'))
            for name in ('HAPPO', 'MATD3', 'MAAC')}
    # D-M3-74: the steps per year the table states are those of configs/algorithms/native.yaml (5 epochs of the author)
    happo = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8'))['algorithms']['HAPPO']['fixed']
    steps = happo['rollout_fragments_per_episode']*happo['num_mini_batch']*5
    assert 'D-M3-31' in rows['HAPPO'] and 'D-M3-74' in rows['HAPPO'] and f'{steps} por año' in rows['HAPPO']
    assert 'D-M3-29' in rows['MATD3'] and 'D-M3-32' in rows['MAAC']
    launch = _markdown_cell('### 7.2 Ejecutar la etapa autorizada')
    assert 'D-M3-36' in launch and f'Si los {pilot} intentos' in launch
    stage = next(s for s in _code(_load(NOTEBOOKS[2])) if 'EXECUTE_STAGE = False' in s)
    namespace = {'CAMPAIGN_ID': None, 'IN_COLAB': False}
    exec(stage[:stage.index('stage_command =')], namespace)
    config = yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))
    assert f'{screen} intentos' in namespace['STANDING_AUTHORIZATION'][(config['campaign_id'], 'hpo_screen')]
    assert 'D-M3-36' in _code_cell('# ── 0.5  Diagrama 5')
    reward = _markdown_cell('## Sección 5: Función de recompensa multiobjetivo')
    assert 'D-V6-70' in reward and '`critic_day_max_abs_power`' in reward
    assert 'D-M3-46' in _markdown_cell('### 8.6 Figuras 6 a 10')
    for relative in NOTEBOOKS[:2]:
        text = '\n'.join(_source(c) for c in _load(relative)['cells'])
        assert f'{screen} intentos' in text and 'D-M3-36' in text, relative


# AGENTS.md: the only origin of this project. Colab opens the notebook straight from GitHub, so the button must name
# this repository, a branch that exists and the notebook's own path; a renamed notebook or a moved branch breaks it.
COLAB_REPOSITORY = 'Mac-Tapia/MADRLCitytleranflexresdr'
COLAB_LINK = re.compile(r'https://colab\.research\.google\.com/github/([^/]+/[^/]+)/blob/([^)\s]+?)/'
                        r'(examples_madrl_v3/[^)\s]+\.ipynb)')


def test_every_open_in_colab_button_opens_this_notebook_from_this_repository():
    import subprocess
    branches = set()
    for relative in ALL_NOTEBOOKS:
        header = _source(_load(relative)['cells'][0])
        # the badge as Markdown or as the HTML Colab itself writes; either way the title cell carries a link
        assert 'https://colab.research.google.com/assets/colab-badge.svg' in header and COLAB_LINK.search(header), \
            relative
        links = [m for c in _load(relative)['cells'] for m in COLAB_LINK.findall(_source(c))]
        assert links, relative
        for repository, branch, path in links:
            assert repository == COLAB_REPOSITORY, (relative, repository)
            assert path == relative, (relative, path)            # the button opens this very notebook
            branches.add(branch)
    assert len(branches) == 1, branches                          # every notebook opens from the same branch
    branch = branches.pop()
    refs = subprocess.run(['git', '-C', str(REPO), 'for-each-ref', '--format=%(refname:short)',
                           'refs/heads', 'refs/remotes'], capture_output=True, text=True)
    known = {r.split('/', 1)[1] if r.startswith('origin/') else r for r in refs.stdout.split()}
    if refs.returncode != 0 or not known:
        pytest.skip('no git refs to check the branch against')
    assert branch in known, (branch, sorted(known))


def test_every_figure_the_tutorial_shows_is_also_saved_in_drive():
    """Owner 2026-12-06: the dataset, reward-weight, training-curve and KPI figures are kept in Drive, ordered in
    MADRL_campaigns/<alias>/<campaign_id>/figures/ (datos/, <stage>/, <stage>_<split>/...), never only shown."""
    tutorial = _load('examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb')
    for cell in tutorial['cells']:
        if cell['cell_type'] != 'code':
            continue
        source = _source(cell)
        shown = source.count('plt.show()')
        saved = (source.count('save_figure(') + source.count('save_data_figure(') + source.count('.savefig(')
                 - source.count('def save_figure(') - source.count('def save_data_figure('))
        assert saved >= shown, (cell.get('id'), shown, saved)
    preview = next(_source(c) for c in tutorial['cells'] if c.get('id') == 'dataset_preview_32')
    assert "DRIVE_ROOT).parent / 'figures' / 'datos'" in preview
    assert 'figures/datos/' in next(_source(c) for c in tutorial['cells'] if c.get('id') == 'dataset_preview_32_md')


def test_figure_5_reads_one_training_curve_per_attempt(tmp_path):
    """A finished attempt copies the timeseries.csv of its data folder to its run root too; Figure 5 reads it once."""
    import pandas as pd
    tutorial = _load('examples_madrl_v3/madrl_citylearn_v3_tutorial.ipynb')
    source = next(_source(c) for c in tutorial['cells'] if 'def learning_curve_frame(' in _source(c))
    tree = ast.parse(source)
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'learning_curve_frame')
    namespace = {'pd': pd, 'Path': Path}
    exec(compile(ast.Module(body=[function], type_ignores=[]), 'cell', 'exec'), namespace)
    run = tmp_path/'try_01'/'native'/'E1'
    (run/'data').mkdir(parents=True)
    frame = pd.DataFrame({'episode': [0, 0, 1, 1], 'reward_mean': [1.0, 3.0, 4.0, 6.0]})
    frame.to_csv(run/'data'/'timeseries.csv', index=False)
    frame.to_csv(run/'timeseries.csv', index=False)
    attempt = SimpleNamespace(attempt_root=tmp_path/'try_01', algorithm='HAPPO', scenario='E1', seed=0, accepted=True)
    curves = namespace['learning_curve_frame']([attempt])
    assert curves['episode'].tolist() == [0, 1] and curves['reward_mean'].tolist() == [2.0, 5.0]
    (run/'data'/'timeseries.csv').unlink()                     # an attempt with only one file still has its curve
    assert len(namespace['learning_curve_frame']([attempt])) == 2


def test_section_9_states_the_analysis_method_of_chapter_3_with_the_code_constants():
    # Owner 2026-12-06: the descriptive and inferential statistics of the tutorial follow the method (cap3 3.5.2).
    from uc3m.application.evaluation.fresh_analysis import FrozenProtocol
    protocol = FrozenProtocol.for_algorithms(['HAPPO', 'MATD3', 'MAAC'])
    text = _markdown_cell('## Sección 9: Evaluación estadística')
    rule = yaml.safe_load((REPO/'configs/thesis/hypotheses.yaml').read_text(encoding='utf-8'))
    assert rule['general']['rule'] == 'closed_testing' and 'pruebas cerradas' in text
    resamples = f'{protocol.resamples:,}'.replace(',', ' ')
    permutations = f'{protocol.permutations:,}'.replace(',', ' ')
    for step in (f'bootstrap BCa ({resamples} remuestreos, semilla {protocol.bootstrap_seed})',
                 f'({permutations} permutaciones)', 'intervalo t', 'desviación estándar', 'rango intercuartílico',
                 'IQM', 'Shapiro-Wilk', 'Anderson-Darling', "D'Agostino-Pearson", 'C1', 'C2', 'Holm',
                 '`no_storage_reference`', 'ART', 'D-M3-49', 'D-M3-50', 'hipervolumen', 'TOPSIS',
                 'sin superioridad estadística', '26 KPI comparables (12/5/9)'):
        assert step in text, step
    method = (REPO/'docs/chapters/cap3.md').read_text(encoding='utf-8')
    assert 'se desempatan con TOPSIS' in method and f'{permutations} permutaciones' in method

def test_the_observation_and_action_sizes_the_tutorial_states_are_the_measured_tuple():
    # Owner 2026-12-06: the tutorial and the local code say the same. tupla_dec_pomdp.json is the tuple the code
    # builds (test_dec_pomdp_tuple.py); section 4 quotes its sizes.
    t = json.loads((REPO/'docs/architecture/tupla_dec_pomdp.json').read_text(encoding='utf-8'))
    def words(values):
        values = [str(v) for v in sorted(values)]
        return ', '.join(values[:-1]) + (' u ' if values[-1].startswith(('8', '11')) else ' o ') + values[-1]
    section = _markdown_cell('## Sección 4: Entorno Dec-POMDP')
    d_o, d_a = {a['d_o'] for a in t['agents']}, {a['d_a'] for a in t['agents']}
    assert f"({words(d_o)} valores; Σ {t['sum_d_o']} y {t['critic_state_dim']} en el estado del crítico)" in section
    assert f"({words(d_a)} canales; Σ {t['sum_d_a']})" in section
    assert t['dataset_root'] == yaml.safe_load((REPO/CAMPAIGN_CONFIG).read_text(encoding='utf-8'))['dataset_root']

def test_the_tutorial_markdown_is_third_person_descriptive_prose():
    # Owner 2026-12-06: every markdown cell is written in the third person, as an author describes the work: no
    # instructions to the reader (imperatives, "tú"), no first person and no log of edits ("corrige", "ahora usa").
    second = re.compile(r'\b(tú|tu|tus|puedes|debes|tienes|quieres|necesitas|verás|ves|usas|ejecutas|ejecútala|'
                        r'vacíala|hazlo|ponlo)\b', re.I)
    first = re.compile(r'\b(hice|hemos|hicimos|nosotros|nuestro|nuestra|corregí|añadí|cambié|revisé|implementé|'
                       r'verifiqué|dejé|quité)\b', re.I)
    imperative = re.compile(r'(?:^|[.:;]\s+|^\s*(?:[-*]|\d+\.)\s+)(Ejecuta|Activa|Abre|Haz|Pon|Deja|Usa|Revisa|'
                            r'Selecciona|Confirma|Consulta|Elige|Sube|Reserva|Completa|Cambia|Verifica|Lanza)\b', re.M)
    changelog = re.compile(r'Qué trae|corrige lo hallado|Se conserva lo de|\bahora (?:usa|actor)|\bya no\b|'
                           r'\bpasó a\b|Desde la revisión|Desde SPEC|campaña nueva|vía nueva')
    found = []
    for index, cell in enumerate(_load(NOTEBOOKS[2])['cells']):
        if cell['cell_type'] != 'markdown':
            continue
        for line in _source(cell).splitlines():
            for pattern in (second, first, imperative, changelog):
                hit = pattern.search(line)
                if hit:
                    found.append((index, hit.group(0).strip(), line.strip()[:120]))
    assert not found, found

def test_cell_94_takes_the_hypothesis_decisions_from_the_thesis_rule():
    """Total audit 2026-12-08 (high, SPEC-018 D-18.17): 9.4 decided HE and H0G with Friedman alone (C2), against the
    C1 and C2 rule of thesis_results; it now asks the rule through project_call('hypotheses')."""
    cell = _code_cell('# 9.4  Objetivos')
    assert "project_call('hypotheses'" in cell
    assert 'aceptada' not in cell and "decision['omnibus']" not in cell
    bridge = _code_cell("elif op == 'stage_protocol':") if False else next(
        s for s in _code(_load(NOTEBOOKS[2])) if "elif op == 'hypotheses':" in s)
    assert 'decide_hypotheses' in bridge and 'load_rule' in bridge
    text = _markdown_cell('### 9.4 Respuesta')
    assert 'C1' in text and 'C2' in text and 'D-18.17' in text


def test_the_four_notebooks_form_one_route_with_the_current_campaign():
    # Audit 2026-12-15 (SPEC-018 D-18.29(8)): the small notebooks still named factura_v24/v27, a 3-episode pilot and a
    # blocking gate, had no --stage campaign and no chain status, and the tutorial did not point to any of them.
    campaign = _configured_campaign()
    alias, episodes = campaign['storage_alias'], campaign['stages']['pilot']['episodes']
    version = alias.rsplit('_', 1)[1]
    route = ('load_environment.ipynb', 'madrl_citylearn_v3_quickstart.ipynb', 'madrl_citylearn_v3_cli.ipynb',
             'madrl_citylearn_v3_tutorial.ipynb')
    for relative in ALL_NOTEBOOKS:
        text = '\n'.join(_source(c) for c in _load(relative)['cells'])
        assert 'Ruta de cuadernos' in text and all(name in text for name in route), relative
        if relative == NOTEBOOKS[2]:
            continue   # the tutorial keeps its dated history in the README section
        for retired in ('factura_v24', 'factura_v27', '3 episodios', 'compuerta robusta (', '3 x 8760'):
            assert retired not in text, (relative, retired)
    cli = '\n'.join(_source(c) for c in _load(NOTEBOOKS[0])['cells'])
    assert version in cli and f'outputs/campaigns/{alias}/' in cli and '--stage campaign' in cli
    assert f'{episodes} x 8760' in cli and 'cs.chain_lines(ARTIFACT_ROOT)' in cli
    quickstart = '\n'.join(_source(c) for c in _load(NOTEBOOKS[1])['cells'])
    assert f'{episodes} episodios' in quickstart and "'--stage', 'campaign'" in quickstart


def test_the_tutorial_states_the_closing_of_the_definitive_campaign():
    # SPEC-018 D-18.31 and SPEC-016 D-V6-139 (owner 2026-12-15): the markdown names the frozen ZIP, the KPI senses of
    # the battery health and the declared limitations, as the specs and configs/evaluation/kpis.yaml state them.
    header = _markdown_cell('# MADRL CityLearn v3 — Tutorial de entrenamiento')
    assert 'D-18.31' in header and 'D-V6-139' in header and '`iquitos_factura_v30_42f43589`' in header
    # SPEC-018 D-18.33 (owner 2026-12-17): the three changes of the configured campaign and its declared limitation.
    # SPEC-018 D-18.37 (2026-12-21): the campaign was launched on 2026-12-17/18 and resumes from its saved episodes.
    assert _configured_campaign()['campaign_id'] in header and 'en entrenamiento desde el 2026-12-17/18' in header
    for change in ('D-18.33', 'D-V6-140', 'D-M3-73', 'D-M3-74', 'sin error: es una limitación declarada'):
        assert change in header, change
    for limitation in ('presupuesto igual de pasos', 'intensidad de carbono constante', 'sin cota LP/MPC', 'EM.030',
                       'rejilla de 5 niveles', 'pesos a priori'):
        assert limitation in header, limitation
    section = _markdown_cell('## Sección 8: KPIs de la campaña')
    assert 'se minimizan los ciclos V2B y V2G de los VE' in section and 'D-V6-139' in section


def test_drive_space_never_presents_the_machine_disk_as_the_drive_quota():
    """The Colab mount returned the machine disk (212.7 of 235.7 GiB, 2026-12-24) and 1.5b called it Drive."""
    cell = next(s for s in _code(_load(NOTEBOOKS[2])) if s.startswith('# 1.5b '))
    state = {'IN_COLAB': False}
    exec(cell, state)
    gib = 2**30
    machine = SimpleNamespace(total=int(235.7*gib), free=int(212.7*gib))
    lines, free = state['drive_space'](machine, machine)
    assert free is None and lines[0].startswith('Disco de la máquina de Colab: 212.7 GiB')
    assert 'drive.google.com/settings/storage' in lines[1] and '212.7' not in lines[1]
    lines, free = state['drive_space'](SimpleNamespace(total=2048*gib, free=1500*gib), machine)
    assert free == 1500*gib and '1500.0 GiB libres de 2048.0 GiB' in lines[1]


def test_quick_guide_configuration_table_matches_the_cells():
    """Each cell/line/value of the guide is the one the notebook ships, so nothing has to be edited to resume."""
    notebook = _load(NOTEBOOKS[2])
    sources = _code(notebook)
    guide = next(c['source'] for c in notebook['cells'] if c['cell_type'] == 'markdown'
                 and ''.join(c['source']).startswith('## Guía rápida de lanzamiento'))
    guide = ''.join(guide)

    def cell(label):
        found = [s for s in sources if re.search(rf'(^# {re.escape(label)} |· {re.escape(label)}$)', s.splitlines()[0])]
        assert len(found) == 1, label
        return found[0].splitlines()

    rows = re.findall(r'^\| ([\d.]+b?) \| (\d+) \| `([^`]+)` \|', guide, re.MULTILINE)
    assert len(rows) == 13
    for label, line, text in rows:
        assert re.match(rf'{re.escape(text)}(\s|$)', cell(label)[int(line) - 1]), (label, line, text)
    for label, line, name in re.findall(r'([\d.]+b?), línea (\d+), `(\w+)', guide):
        assert cell(label)[int(line) - 1].startswith(name), (label, line, name)
