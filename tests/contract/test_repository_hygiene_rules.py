"""SPEC-012 FR-012.1 to FR-012.5: repository hygiene checked on the Git index and branches."""
import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TOOL_NAMES = re.compile(r'codex|cursor|copilot', re.IGNORECASE)
# FR-012.1: folders those tools require, and records that may name them
TOOL_FOLDERS = ('.github/', '.claude/', '.cursor/', '.agents/', '.specify/')
RECORD_ROOTS = ('docs/', 'data/', 'tools/skills/', 'specs/', 'external/', 'CityLearn/', '.superpowers/')
ALLOWED_ROOT_FILES = {
    '.dockerignore', '.gitattributes', '.gitignore', '.gitmodules', 'AGENTS.md', 'CLAUDE.md', 'CityLearn', 'Dockerfile',
    'README.md', 'pyproject.toml', 'pyrightconfig.json', 'requirements.txt', 'uv.lock',
    # canonical thesis plan: the README and immutable audits cite this path
    'PT_TAPIA_ZAMBRANO_v6_Iquitos_2.docx',
}


def _git(*args):
    return subprocess.run(['git', *args], cwd=REPO, capture_output=True, text=True, check=True).stdout.splitlines()


def test_no_branch_carries_a_tool_name():
    branches = [b.strip().lstrip('* ') for b in _git('branch', '-a')]
    assert [b for b in branches if re.search(r'(^|/)(codex|cursor|copilot)/', b)] == []


def test_the_root_only_holds_project_files():
    root = {p for p in _git('ls-files') if '/' not in p}
    assert root <= ALLOWED_ROOT_FILES, sorted(root - ALLOWED_ROOT_FILES)


def test_no_temporary_is_tracked():
    tracked = _git('ls-files')
    pattern = re.compile(r'(^|/)(_tmp_[^/]*|~\$[^/]*|[^/]*\.tmp|\.codex_tmp)(/|$)')
    assert [p for p in tracked if pattern.search(p)] == []


def test_code_paths_carry_no_tool_name():
    paths = [p for p in _git('ls-files') if not p.startswith(TOOL_FOLDERS + RECORD_ROOTS)]
    assert [p for p in paths if TOOL_NAMES.search(p)] == []


def test_every_hygiene_entry_records_path_reason_and_origin():
    manifest = json.loads((REPO/'data/audits/repository_hygiene_manifest.json').read_text(encoding='utf-8'))
    assert manifest['entries']
    for entry in manifest['entries']:
        # what changed (a path, renamed paths or the removed git blobs) and why, under a requirement and a date
        assert entry.get('path') or entry.get('paths') or entry.get('git_blobs'), entry
        assert entry.get('reason') and entry.get('requirement') and entry.get('date'), entry


# FR-012.4, owner decision 2026-11-08: no duplicate or obsolete file stays, and nothing active points at one.
RETIRED_TOOLS = (
    'tools/eval/kpi_rankings.py',
    'tools/eval/select_best_madrl_district_building.py',
    'tools/thesis/patch_cap5_rankings.py',
    'tools/thesis/update_word_quantitative_50episodes.py',
    'tools/training/prune_artifacts.ps1',
    # Owner order 2026-12-06: v4-channel generators of the deleted package dataset (repository_hygiene_manifest.json).
    'tools/eval/aggregate_colab_drive_kpis.py',
    'tools/eval/hypothesis.py',
    'tools/eval/objective_analysis.py',
    'tools/eval/performance_figures.py',
    'tools/figures/building_control.py',
    'tools/figures/generate_architecture_pngs.py',
    'tools/thesis/audit_decpomdp_crosschapter_word.py',
    'tools/thesis/build_multiobjective_thesis_docx.py',
    'tools/thesis/build_multiobjective_thesis_pdf.py',
    'tools/thesis/fix_informe_impact_cap5_sync.py',
    'tools/thesis/generate_borrador_tesis_docx.py',
    'tools/thesis/patch_assets.py',
    'tools/thesis/patch_cap2_control.py',
    'tools/thesis/patch_cap2_decpomdp.py',
    'tools/thesis/patch_cap36_decpomdp_crossref_docx.py',
    'tools/thesis/patch_cap4_decpomdp_impl_align_docx.py',
    'tools/thesis/patch_cap6_decpomdp_xref_docx.py',
    'tools/thesis/patch_criteria.py',
    'scripts/generate_borrador_tesis_docx.py',
    # Owner order 2026-12-06: Word patchers replaced by tools/thesis/build_thesis_docx.py (repository_hygiene_manifest.json).
    'tools/thesis/_audit_word_cap_ranges.py',
    'tools/thesis/checklist_h0g_exploratoria_residuales.py',
    'tools/thesis/patch_cap1_cap3_manual_docx.py',
    'tools/thesis/patch_cap1_h0g_formal_decision_docx.py',
    'tools/thesis/patch_cap3_hierarchy.py',
    'tools/thesis/patch_cap6_conclusiones_desc_inf_docx.py',
    'tools/thesis/patch_friedman.py',
    'tools/thesis/patch_h0g_verdict.py',
    'tools/thesis/patch_informe_resumen_friedman_docx.py',
    'tools/thesis/patch_multicriteria_figures_docx.py',
    'tools/thesis/patch_resumen_align_kpi_gains_docx.py',
    'tools/thesis/patch_tesis_resumen_h0g_align_docx.py',
    'tools/thesis/run_thesis_word_pipeline.py',
    'tools/thesis/sync_cap5_to_canon_words.py',
    'tools/thesis/thesis_word_canons.py',
    'tools/thesis/update_pg_pe_oe_h_exact_docx.py',
)
RETIRED_DOCUMENTS = (
    'docs/analisis_reorganizacion_tools_dataset.md',
    'docs/analisis_scripts_vs_tools_tesis.md',
    'docs/analisis_tesis_adenda.md',
    'docs/architecture/dataset.pdf',
    'docs/architecture/dataset_construction_pipeline.md',
    'docs/architecture/entrenamiento.md',
    'docs/architecture/entrenamiento.pdf',
    'docs/architecture/operacion.md',
    'docs/architecture/operacion.pdf',
    'docs/colab.md',
    'docs/colab_checklist.md',
    'docs/estrategia.md',
    'docs/guia_tesis.md',
    'docs/history/README_pre_integracion_20261101.txt',
    'docs/history/workflow_manifest_pre_integracion_20261101.json.txt',
)
# Records keep the names they had (governance rename maps, plans, audits); tests name them to forbid them.
ACTIVE_SURFACES = ('tools', 'scripts', 'uc3m', 'README.md', 'docs/00_INDEX.md', 'docs/workflow_manifest.json',
                   'docs/instalacion.md', 'docs/architecture/runbook.md', 'docs/architecture/defensa.md',
                   'docs/architecture/flujo.md', 'docs/plans/modulo8_campana.md')
TEXT_SUFFIXES = ('.py', '.ps1', '.md', '.json', '.yaml', '.yml', '.txt')


def test_retired_tools_and_documents_stay_out_of_the_tree():
    retired = set(RETIRED_TOOLS + RETIRED_DOCUMENTS)
    assert sorted(retired & set(_git('ls-files'))) == []


def test_no_active_surface_points_at_a_retired_file():
    needles = [Path(path).name for path in RETIRED_TOOLS] + list(RETIRED_DOCUMENTS)
    offenders = []
    for path in _git('ls-files', '--', *ACTIVE_SURFACES):
        target = REPO/path
        if path.startswith('tools/skills/') or not path.endswith(TEXT_SUFFIXES) or not target.is_file():
            continue
        text = target.read_text(encoding='utf-8', errors='ignore')
        offenders += [(path, needle) for needle in needles if needle in text]
    assert offenders == []
