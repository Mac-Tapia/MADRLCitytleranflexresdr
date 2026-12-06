# Decisions implemented here (governance/decision_traceability.yaml):
#   D-V6-76: each building's schedule is inferred from its own bills and written to the operation registry
#   D-V6-81: a failed bill fit with no public source passes only with the owner's declared limitation
"""Infer the schedule of every building of the site from its own bills (SPEC-016 D-V6-76 (1)).

Reads the same bills the dataset builder copies into raw/ (the site's B_XX.csv, building.csv and the study
workbook), builds the same monthly targets, fits each building inside the hypothesis space of the operation
registry (configs/dataset/building_operation.yaml ``schedule_fit``) with the criteria of
configs/dataset/dataset_gates.yaml ``schedule_reproduces_bill``, prints the result and, with ``--write``, writes each
building's ``operation`` block (open_h, close_h, open_days, holidays_open, origin, method, fit_error). A block the
owner declared (``declared_by: owner``) is never overwritten. The builder refits on its own raw copy and refuses a
registry that does not match.

D-V6-77 (owner 2026-12-05): a building's ``public_source`` (URLs, retrieval date, what each says) either gives the
whole ``schedule`` (written as declared_by public_source, origin cited, with its error against the bills) or
``constraints`` that narrow the bill fit to the schedules agreeing with the source.

    .\\.venv39-citylearn-v3\\Scripts\\python.exe -B tools/dataset/fit_building_operation.py [--write]
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

import yaml

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
for path in (ROOT, TOOLS):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import build_fresh_campaign_dataset as b  # noqa: E402
from uc3m.application.dataset import operation as op  # noqa: E402
from uc3m.application.dataset.holidays import load_holiday_config, site_holidays  # noqa: E402

METHOD = ('D-V6-76 bill fit: hypothesis space of schedule_fit; 1 in open hours, base_floor_share outside; '
          'monthly peak-block energy and bill-implied maximum demand vs the measured bills; '
          'CV(RMSE) and NMBE (FEMP M&V 4.0 Table 4-2 monthly criteria)')


def staged_targets():
    """The builder's monthly targets from a temporary copy of the site's bills (nothing written in the repository)."""
    with tempfile.TemporaryDirectory() as folder:
        raw = Path(folder)
        (raw/'buildingcsv').mkdir()
        for building in b.BUILDINGS:
            shutil.copyfile(b.BUILDINGCSV/f'Building_{building}.csv', raw/'buildingcsv'/f'Building_{building}.csv')
        # SPEC-016 D-V6-109: only the site's rows of the inventory and no study workbook, as the builder stages them
        b.filter_inventory(b.BUILDINGCSV/'building.csv', raw/'buildingcsv'/'building.csv', b.BUILDINGS)
        _, targets = b.monthly_targets(raw)
    return targets



def block_of(fit) -> dict:
    return {**fit.chosen.as_dict(), 'origin': 'assumption', 'method': METHOD,
            'fit_error': {**op.rounded_metrics({k: fit.metrics[k] for k in op.METRICS}),
                          'months': fit.months, 'passes_criteria': bool(fit.passed),
                          'indistinguishable': len(fit.indistinguishable),
                          'alternatives_meeting_criteria': len(fit.alternatives)}}


PUBLIC_METHOD = ('D-V6-77 public source: the schedule as the cited sources publish it (public_source of the '
                 'building); its error against the bills is recorded and checked by schedule_reproduces_bill, never '
                 'refit')


def public_block(source, months, holidays, floor) -> dict:
    """The operation block of a schedule a public source publishes, with its error against the building's bills."""
    # D-V6-79: the closed periods of the building's own public calendar travel with its published schedule
    closures = [{'from': p['from'], 'to': p['to']} for p in (source.get('calendar') or {}).get('closed_periods') or ()]
    schedule = op.OperatingSchedule.from_block({**source['schedule'], 'origin': 'cited', 'closed_periods': closures})
    metrics = op.schedule_metrics(schedule, months, holidays=holidays, peak_hours=frozenset(b.PEAK_BLOCK_HOURS),
                                  floor=floor)
    return {**schedule.as_dict(), 'origin': 'cited', 'declared_by': 'public_source', 'method': PUBLIC_METHOD,
            'fit_error': {**op.rounded_metrics({k: metrics[k] for k in op.METRICS}), 'months': metrics['months'],
                          'passes_criteria': op.meets(metrics, b.schedule_criteria())}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help='write the inferred blocks into the operation registry')
    args = parser.parse_args(argv)
    registry = b.load_registry()
    holidays = frozenset(site_holidays(b.YEARS, load_holiday_config(b.HOLIDAYS_PATH)))
    targets = staged_targets()
    fits = b.infer_operations(targets, registry, holidays)
    floor = float(registry['schedule_fit']['base_floor_share']['value'])
    published = {}
    for building in fits:
        source = registry['buildings'][building].get('public_source') or {}
        if source.get('schedule'):
            published[building] = public_block(source, b.bill_months(targets, building), holidays, floor)
            e = published[building]['fit_error']
            print(f"Building_{building} PUBLIC {published[building]['open_h']:02d}-{published[building]['close_h']:02d} "
                  f"{','.join(published[building]['open_days'])} passed={e['passes_criteria']} "
                  f"peak cv={e['peak_block_energy']['cv_rmse']:.3f} demand cv={e['maximum_demand']['cv_rmse']:.3f}")
    for building, fit in fits.items():
        m = fit.metrics
        print(f"Building_{building} {fit.chosen.open_h:02d}-{fit.chosen.close_h:02d} {','.join(fit.chosen.open_days)} "
              f"holidays_open={fit.chosen.holidays_open} passed={fit.passed} "
              f"peak cv={m['peak_block_energy']['cv_rmse']:.3f} nmbe={m['peak_block_energy']['nmbe']:+.3f} "
              f"demand cv={m['maximum_demand']['cv_rmse']:.3f} nmbe={m['maximum_demand']['nmbe']:+.3f} "
              f"tied={len(fit.indistinguishable)} alternatives={len(fit.alternatives)}")
        row = registry['buildings'][building]
        if args.write and (row.get('operation') or {}).get('declared_by') != 'owner':
            if building in published:
                row['operation'] = published[building]
            else:
                row['operation'] = block_of(fit)
                if b.public_constraints(registry, building):
                    row['operation']['method'] = METHOD + ('; D-V6-77: only schedules agreeing with the public '
                                                           'source of the building (public_source.constraints)')
    if args.write:
        b.REGISTRY_PATH.write_text(yaml.safe_dump(registry, sort_keys=False, allow_unicode=True, width=118),
                                   encoding='utf-8')
        print(f'written: {b._rel(b.REGISTRY_PATH)}')
    # As the builder's schedule_reproduces_bill: a published schedule is judged there by the peak contrast (its proxy
    # error is reported only); a failed bill fit passes only with the owner's declared limitation (D-V6-81).
    failing = [k for k, f in fits.items() if k not in published and not f.passed
               and not registry['buildings'][k].get('bill_fit_limitation')]
    for k in failing:
        print(f'Building_{k}: the bill fit fails and no limitation is declared (D-V6-81)')
    return 0 if not failing else 3


if __name__ == '__main__':
    raise SystemExit(main())
