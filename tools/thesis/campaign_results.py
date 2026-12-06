"""Thesis results of a campaign from its Drive outputs, without training or simulation (SPEC-018 D-18.17).

    python tools/thesis/campaign_results.py all
    python tools/thesis/campaign_results.py pull  [--drive "<Mi unidad>/MADRL_campaigns"] [--alias iquitos_factura_v22]
    python tools/thesis/campaign_results.py check
    python tools/thesis/campaign_results.py interpret
    python tools/thesis/campaign_results.py chapters [--allow-incomplete]

pull      read-only mirror of <drive>/<alias>/<campaign_id>/outputs into outputs/drive_mirror/<alias>/<campaign_id>/
           (uc3m.application.training.drive_sync.mirror_campaign_readonly: sha256-verified, no lock and no write in
           Drive, safe while Colab trains; idempotent), plus the tutorial's figures/ (figures/datos too), gates/ and
           delivery/ of <drive>/<alias>/<campaign_id> into campaign_folders/ of the mirror (D-18.22).
check      completeness of the mirror (3 MADRL x stages x seeds x scenarios, 26 KPI) and verified analyses.
interpret  decisions of HE10..HE31 and H0G/H1G on confirm/test_2025 (configs/thesis/hypotheses.yaml) and the
           chapter 5 structure, written to outputs/thesis_results/<alias>/<campaign_id>/{thesis_results.json,
           resultados_cap5.md}.
chapters   writes those results into docs/chapters/ (cap5 in full; cap1, cap6 and cap7 the decisions and the
           selected algorithm), only between the markers of uc3m.application.evaluation.thesis_chapters (D-18.18).
           Refused while the results are incomplete unless --allow-incomplete, which labels them as not confirmatory.
all        pull, interpret, then chapters when the results are complete.

--alias defaults to the campaign configured in configs/experiments/iquitos.yaml.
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

MIRROR_ROOT = REPO/'outputs/drive_mirror'
RESULTS_ROOT = REPO/'outputs/thesis_results'
CHAPTERS_ROOT = REPO/'docs/chapters'


def _configured_alias() -> str:
    from tools.colab.publish_bundle_to_drive import CONFIG, campaign
    return campaign(CONFIG)['alias']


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


WEEKDAYS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun')
WEEKDAY_NAMES = {'mon': 'lunes', 'tue': 'martes', 'wed': 'miércoles', 'thu': 'jueves', 'fri': 'viernes',
                 'sat': 'sábado', 'sun': 'domingo'}
METADATA = 'building_metadata.json'


def _split_year(split_folder: Path) -> int:
    """The calendar year of a split folder named <name>_<year> (train_2023, validation_2024, test_2025)."""
    tail = Path(split_folder).name.rsplit('_', 1)[-1]
    if not tail.isdigit():
        raise ValueError(f'{Path(split_folder).name}: the split folder does not name its year')
    return int(tail)


def _dataset_metadata(split_folder: Path) -> Path:
    """building_metadata.json of the campaign dataset (<root>/dataset/), the split's own copy first."""
    folder = Path(split_folder)
    for candidate in (folder/METADATA, folder.parent.parent/'dataset'/METADATA, folder.parent/METADATA):
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(f'no {METADATA} for {folder}')


def operating_hours_resolver(campaign_commit: Optional[str] = None):
    """Resolver of the operating hours of each building (SPEC-018 D-18.17, C5; SPEC-016 D-V6-76).

    The schedule is the one the campaign dataset was built with: ``building_operation`` of its
    building_metadata.json, which the dataset_hash covers, keyed by the schema's dataset name and checked against
    its original_id. The hourly mask applies the site holidays of the split year
    (uc3m.application.dataset.operation.open_mask) and must agree with the month and hour columns of the
    building's CSV; otherwise the building is "sin horario" instead of guessing. The result is data (opening,
    closing, open days, hourly mask), never a building class.
    """
    import hashlib
    import numpy as np
    import pandas as pd
    from uc3m.application.dataset.holidays import site_holidays
    from uc3m.application.dataset.operation import OperatingSchedule, open_mask

    def resolve(split_folder: Path, schema: dict) -> dict:
        out = {'_source': {'rule': 'D-V6-76 building_operation', 'campaign_commit': campaign_commit,
                           'metadata': None, 'metadata_sha256': None}}
        names = [n for n, spec in (schema.get('buildings') or {}).items() if (spec or {}).get('include', True)]
        try:
            path = _dataset_metadata(split_folder)
            raw = path.read_bytes()
            operation = json.loads(raw.decode('utf-8'))['building_operation']['buildings']
            year = _split_year(split_folder)
            holidays = site_holidays([year])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            reason = f'sin horario: {type(exc).__name__}: {exc}'
            out.update({name: {'mask': None, 'reason': reason} for name in names})
            return out
        out['_source'].update({'metadata': path.as_posix(), 'metadata_sha256': hashlib.sha256(raw).hexdigest(),
                               'year': year})
        for name in names:
            spec = schema['buildings'][name] or {}
            try:
                block = operation[name]
                if spec.get('original_id') is not None and str(block.get('original_id')) != str(spec['original_id']):
                    raise ValueError(f"original_id {block.get('original_id')} != schema {spec['original_id']}")
                schedule = OperatingSchedule.from_block(block)
                frame = pd.read_csv(Path(split_folder)/spec.get('energy_simulation', f'{name}.csv'),
                                    usecols=['month', 'hour'])
                index = pd.date_range(f'{year}-01-01', periods=len(frame), freq='h')
                if not (np.array_equal(index.month, frame['month']) and np.array_equal(index.hour, frame['hour'])):
                    raise ValueError(f'the calendar of {year} does not match the month/hour columns of the CSV')
                holiday = np.array([d in holidays for d in index.date], dtype=bool)
                mask = open_mask(schedule, weekday=index.dayofweek.to_numpy(), hour=index.hour.to_numpy(),
                                 holiday=holiday)
                days = [WEEKDAY_NAMES[d] for d in WEEKDAYS if d in set(block['open_days'])]
                out[name] = {'mask': mask, 'opening': int(block['open_h']), 'closing': int(block['close_h']),
                             'open_days': ', '.join(days) or 'ninguno',
                             'holidays_open': bool(block.get('holidays_open')), 'origin': block.get('origin'),
                             'reason': None}
            except (KeyError, ValueError, TypeError, OSError) as exc:
                out[name] = {'mask': None, 'reason': f'sin horario: {type(exc).__name__}: {exc}'}
        return out
    return resolve


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('command', choices=('pull', 'check', 'interpret', 'chapters', 'all'))
    parser.add_argument('--drive', type=Path, default=None, help='MADRL_campaigns folder of Google Drive')
    parser.add_argument('--alias', default=None, help='storage alias (default: the configured campaign)')
    parser.add_argument('--chapters-root', type=Path, default=CHAPTERS_ROOT)
    parser.add_argument('--allow-incomplete', action='store_true',
                        help='chapters: write incomplete results, labelled as not confirmatory')
    parser.add_argument('--campaign-id', default=None)
    parser.add_argument('--mirror-root', type=Path, default=MIRROR_ROOT)
    parser.add_argument('--results-root', type=Path, default=RESULTS_ROOT)
    parser.add_argument('--deep', action='store_true', help='pull: re-read every byte of entries already mirrored')
    return parser.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.alias is None:
        args.alias = _configured_alias()
    campaign_id = _campaign_id(args.alias, args.campaign_id)
    mirror = Path(args.mirror_root)/args.alias/campaign_id
    output = Path(args.results_root)/args.alias/campaign_id
    code = 0
    if args.command == 'chapters':
        return _chapters(output, args)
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
        if report['status'] != 'refused':
            # SPEC-018 D-18.22: the tutorial's figures, gate reports and delivery, beside outputs/ in Drive. They
            # are not results: their copy never changes the status of the mirror of the results.
            from uc3m.application.training.drive_sync import mirror_campaign_folders
            folders = mirror_campaign_folders(source, mirror)
            report['campaign_folders'] = {**folders, 'copied': len(folders['copied'])}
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
    head = None
    if (mirror/'campaign_manifest.json').is_file():
        head = (json.loads((mirror/'campaign_manifest.json').read_text(encoding='utf-8')).get('identity') or {}).get(
            'source_git_head')
    results = tr.interpret_mirror(mirror, output, rule, code_commit=_git_head(),
                                  hours_resolver=operating_hours_resolver(head))
    print(json.dumps({'status': results['status'], 'missing': results['missing'][:40],
                      'hypotheses': {d['alternative']: d['decision'] for d in results['hypotheses']['specific']},
                      'general': results['hypotheses']['general']['decision'],
                      'output': str(output)}, ensure_ascii=False, indent=1))
    code = max(code, 0 if results['status'] == 'complete' else 1)
    if args.command == 'all' and results['status'] == 'complete':
        code = max(code, _chapters(output, args))
    return code


def _chapters(output: Path, args: argparse.Namespace) -> int:
    from uc3m.application.evaluation.thesis_chapters import link_chapters
    report = link_chapters(output, Path(args.chapters_root), allow_incomplete=args.allow_incomplete)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if report['status'] == 'complete' else 1


if __name__ == '__main__':
    sys.exit(main())
