"""Thesis results of a campaign from its Drive outputs, without training or simulation (SPEC-018 D-18.17).

    python tools/thesis/campaign_results.py all
    python tools/thesis/campaign_results.py pull  [--drive "<Mi unidad>/MADRL_campaigns"] [--alias iquitos_factura_v22]
    python tools/thesis/campaign_results.py check
    python tools/thesis/campaign_results.py interpret

pull       read-only mirror of <drive>/<alias>/<campaign_id>/outputs into outputs/drive_mirror/<alias>/<campaign_id>/
           (uc3m.application.training.drive_sync.mirror_campaign_readonly: sha256-verified, no lock and no write in
           Drive, safe while Colab trains; idempotent).
check      completeness of the mirror (3 MADRL x stages x seeds x scenarios, 26 KPI) and verified analyses.
interpret  decisions of HE10..HE31 and H0G/H1G on confirm/test_2025 (configs/thesis/hypotheses.yaml) and the
           chapter 5 structure, written to outputs/thesis_results/<alias>/<campaign_id>/{thesis_results.json,
           resultados_cap5.md}.
all        pull, then interpret.

--drive defaults to the 'Mi unidad'/'My Drive' folder of Google Drive for desktop (G:\\Mi unidad on the owner's PC)
followed by MADRL_campaigns. The campaign id defaults to the one of configs/experiments/iquitos.yaml when the alias
is the configured one. Exit 0 only when the step is complete; 1 when it is incomplete (for example before the
campaign is launched); 2 when it is refused.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional, Sequence

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

DEFAULT_ALIAS = 'iquitos_factura_v22'
MIRROR_ROOT = REPO/'outputs/drive_mirror'
RESULTS_ROOT = REPO/'outputs/thesis_results'


def _default_drive() -> Path:
    from tools.colab.publish_bundle_to_drive import DRIVE_FOLDER, find_drive_root
    return find_drive_root()/DRIVE_FOLDER


def _campaign_id(alias: str, explicit: Optional[str]) -> str:
    if explicit:
        return explicit
    from tools.colab.publish_bundle_to_drive import CONFIG, campaign
    configured = campaign(CONFIG)
    if configured['alias'] != alias:
        raise SystemExit(f'--campaign-id is required for alias {alias!r} (configured: {configured["alias"]!r})')
    return configured['campaign_id']


def _git_head() -> Optional[str]:
    try:
        done = subprocess.run(['git', '-C', str(REPO), 'rev-parse', 'HEAD'], capture_output=True, text=True,
                              timeout=30)
        return done.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('pull', 'check', 'interpret', 'all'))
    parser.add_argument('--drive', type=Path, default=None, help='MADRL_campaigns folder of Google Drive')
    parser.add_argument('--alias', default=DEFAULT_ALIAS)
    parser.add_argument('--campaign-id', default=None)
    parser.add_argument('--mirror-root', type=Path, default=MIRROR_ROOT)
    parser.add_argument('--results-root', type=Path, default=RESULTS_ROOT)
    parser.add_argument('--deep', action='store_true', help='pull: re-read every byte of entries already mirrored')
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    campaign_id = _campaign_id(args.alias, args.campaign_id)
    mirror = Path(args.mirror_root)/args.alias/campaign_id
    output = Path(args.results_root)/args.alias/campaign_id
    code = 0
    if args.command in ('pull', 'all'):
        from tools.colab.colab_session import drive_root
        from uc3m.application.training.drive_sync import mirror_campaign_readonly
        try:
            base = args.drive or _default_drive()
        except FileNotFoundError as exc:
            print(json.dumps({'status': 'refused', 'reason': str(exc)}, ensure_ascii=False))
            return 2
        source = drive_root(base, args.alias, campaign_id)
        if not source.is_dir():
            print(json.dumps({'status': 'incomplete', 'reason': f'no campaign folder in Drive: {source} '
                              '(the campaign has not synced any output yet)'}, ensure_ascii=False))
            return 1
        report = mirror_campaign_readonly(source, mirror, deep=args.deep)
        print(json.dumps({k: (len(v) if isinstance(v, list) and len(v) > 20 else v) for k, v in report.items()},
                         ensure_ascii=False, indent=1))
        if report['status'] == 'refused':
            return 2
        code = 0 if report['status'] == 'complete' else 1
        if args.command == 'pull':
            return code
    from uc3m.application.evaluation import thesis_results as tr
    rule = tr.load_rule()
    if args.command == 'check':
        checked = tr.check_mirror(mirror, rule)
        checked.pop('_attempts', None)
        print(json.dumps(tr.public_view(checked), ensure_ascii=False, indent=1, default=str))
        return 0 if checked['status'] == 'complete' else 1
    results = tr.interpret_mirror(mirror, output, rule, code_commit=_git_head())
    print(json.dumps({'status': results['status'], 'missing': results['missing'][:40],
                      'hypotheses': {d['alternative']: d['decision'] for d in results['hypotheses']['specific']},
                      'general': results['hypotheses']['general']['decision'],
                      'output': str(output)}, ensure_ascii=False, indent=1))
    return max(code, 0 if results['status'] == 'complete' else 1)


if __name__ == '__main__':
    sys.exit(main())
