"""SPEC-016 D-V6-76 (owner, 2026-12-05): each building operates with its own schedule, inferred from its bills.

The fit chooses, inside a declared hypothesis space without building types, the schedule whose 1 / floor profile
best reproduces the monthly peak-block energy and the bill-implied maximum demand. A profile built from a known
schedule must be recovered (or an indistinguishable one reported as ambiguous), and nothing in the method is
specific to a site: peak block, holidays and years are arguments.
"""
from __future__ import annotations

import calendar
from datetime import date

import numpy as np
import pytest

from uc3m.application.dataset import operation as op

PEAK = frozenset({18, 19, 20, 21, 22})
YEARS = (2023, 2024)
HOLIDAYS = frozenset({date(2023, 1, 1), date(2023, 7, 28), date(2024, 5, 1), date(2024, 12, 25)})
FLOOR = 0.05
SPACE = {'open_day_patterns': {'mon_fri': ['mon', 'tue', 'wed', 'thu', 'fri'],
                               'mon_sat': ['mon', 'tue', 'wed', 'thu', 'fri', 'sat'],
                               'all_days': ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']},
         'holidays_open': [False, True]}
CRITERIA = {'cv_rmse_max': 0.15, 'nmbe_abs_max': 0.05}


def _bills_from(schedule: op.OperatingSchedule, energy: float = 10_000.0):
    """Monthly bills of an hourly 1/floor profile of a known schedule: peak-block energy and load factor."""
    months = []
    for year in YEARS:
        for month in range(1, 13):
            days = calendar.monthrange(year, month)[1]
            profile = []
            for day in range(1, days + 1):
                d = date(year, month, day)
                for hour in range(24):
                    profile.append((d, hour, op.is_open(schedule, d.weekday(), hour, d in HOLIDAYS)))
            shape = np.array([1.0 if o else FLOOR for _, _, o in profile])
            load = energy*shape/shape.sum()
            peak = float(sum(v for (_, h, _), v in zip(profile, load) if h in PEAK))
            months.append(op.BillMonth(year, month, energy, peak, float(load.mean()/load.max())))
    return months


def test_a_known_schedule_is_recovered_or_reported_as_indistinguishable():
    truth = op.OperatingSchedule(open_h=8, close_h=20, open_days=('mon', 'tue', 'wed', 'thu', 'fri'),
                                 holidays_open=False)
    fit = op.fit_schedule(_bills_from(truth), space=SPACE, holidays=HOLIDAYS, peak_hours=PEAK, floor=FLOOR,
                          criteria=CRITERIA)
    same = {fit.chosen.key()} | {s.key() for s in fit.indistinguishable}
    assert truth.key() in same
    assert fit.passed
    assert fit.metrics['peak_block_energy']['cv_rmse'] == pytest.approx(0.0, abs=1e-9)
    assert fit.metrics['maximum_demand']['cv_rmse'] == pytest.approx(0.0, abs=1e-9)


@pytest.mark.parametrize('truth', [
    op.OperatingSchedule(0, 24, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), True),
    op.OperatingSchedule(6, 22, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat'), True),
    op.OperatingSchedule(20, 4, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), True),
])
def test_other_known_schedules_are_recovered(truth):
    fit = op.fit_schedule(_bills_from(truth), space=SPACE, holidays=HOLIDAYS, peak_hours=PEAK, floor=FLOOR,
                          criteria=CRITERIA)
    assert truth.key() in {fit.chosen.key()} | {s.key() for s in fit.indistinguishable}
    assert fit.metrics['peak_block_energy']['cv_rmse'] == pytest.approx(0.0, abs=1e-9)


def test_hours_of_an_overnight_schedule_wrap_midnight():
    night = op.OperatingSchedule(20, 4, ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), False)
    assert night.hours() == frozenset({20, 21, 22, 23, 0, 1, 2, 3})
    assert op.OperatingSchedule(0, 24, ('mon',), False).hours() == frozenset(range(24))


def test_a_holiday_closes_only_buildings_that_do_not_open_on_holidays():
    weekdays = ('mon', 'tue', 'wed', 'thu', 'fri')
    closed = op.OperatingSchedule(8, 18, weekdays, False)
    open_ = op.OperatingSchedule(8, 18, weekdays, True)
    assert not op.is_open(closed, 0, 10, True) and op.is_open(open_, 0, 10, True)
    assert not op.is_open(open_, 6, 10, True)      # a Sunday holiday stays closed for a Monday-Friday schedule


def test_the_fit_rejects_a_building_without_measured_months():
    with pytest.raises(ValueError, match='no measured month'):
        op.fit_schedule([], space=SPACE, holidays=HOLIDAYS, peak_hours=PEAK, floor=FLOOR, criteria=CRITERIA)


def test_a_bill_no_schedule_reproduces_fails_the_criteria_without_relaxing_them():
    truth = op.OperatingSchedule(8, 18, ('mon', 'tue', 'wed', 'thu', 'fri'), False)
    bills = _bills_from(truth)
    noisy = [op.BillMonth(b.year, b.month, b.energy_kwh, b.peak_kwh*(1.6 if b.month % 2 else 0.4), b.load_factor)
             for b in bills]
    fit = op.fit_schedule(noisy, space=SPACE, holidays=HOLIDAYS, peak_hours=PEAK, floor=FLOOR, criteria=CRITERIA)
    assert not fit.passed
    assert fit.criteria == CRITERIA


def test_the_open_mask_follows_the_calendar():
    schedule = op.OperatingSchedule(8, 18, ('mon', 'tue', 'wed', 'thu', 'fri'), False)
    weekday = np.array([0, 0, 5, 0])
    hour = np.array([7, 8, 10, 10])
    holiday = np.array([False, False, False, True])
    assert op.open_mask(schedule, weekday=weekday, hour=hour, holiday=holiday).tolist() == [False, True, False, False]


def test_a_block_round_trips_and_needs_its_origin():
    block = {'open_h': 7, 'close_h': 20, 'open_days': ['mon', 'tue', 'wed', 'thu', 'fri', 'sat'],
             'holidays_open': True, 'origin': 'assumption', 'method': 'x', 'fit_error': {}}
    schedule = op.OperatingSchedule.from_block(block)
    assert schedule.as_dict() == {k: block[k] for k in ('open_h', 'close_h', 'open_days', 'holidays_open')}
    with pytest.raises(ValueError, match='origin'):
        op.OperatingSchedule.from_block({k: v for k, v in block.items() if k != 'origin'})


def test_the_method_has_no_site_literal():
    """SPEC-017 FR-017.1: peak block, holidays and years come from the site configuration, not the code."""
    from pathlib import Path
    text = Path(op.__file__).read_text(encoding='utf-8').lower()
    for literal in ('iquitos', 'peru', 'perú', 'lima', '18, 19', 'range(18', '2023', '2024', '2025'):
        assert literal not in text, literal


# --- SPEC-016 D-V6-77 (owner 2026-12-05): public sources of the schedule -----------------------------------------

def test_constraints_from_a_public_source_narrow_the_fit():
    truth = op.OperatingSchedule(7, 20, ('mon', 'tue', 'wed', 'thu', 'fri'), False)
    bills = _bills_from(truth)
    fit = op.fit_schedule(bills, space=SPACE, holidays=HOLIDAYS, peak_hours=PEAK, floor=FLOOR, criteria=CRITERIA,
                          constraints={'open_h': 7, 'must_include_hours': [7, 8]})
    assert fit.chosen.key() == truth.key() and fit.passed
    every = [fit.chosen, *fit.indistinguishable, *fit.alternatives]
    assert all(s.open_h == 7 and {7, 8} <= s.hours() for s in every)          # nothing outside the source


def test_constraints_that_nothing_meets_or_that_are_unknown_are_refused():
    bills = _bills_from(op.OperatingSchedule(8, 20, ('mon', 'tue', 'wed', 'thu', 'fri'), False))
    with pytest.raises(ValueError):
        op.fit_schedule(bills, space=SPACE, holidays=HOLIDAYS, peak_hours=PEAK, floor=FLOOR, criteria=CRITERIA,
                        constraints={'open_days': ['sun']})                     # not a declared day pattern
    with pytest.raises(ValueError):
        op.allowed(op.OperatingSchedule(8, 20, ('mon',), False), {'building_type': 'office'})


def test_a_published_schedule_is_used_as_written_and_judged_by_the_generated_peak(monkeypatch):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'/'dataset'))
    import build_fresh_campaign_dataset as b
    proxy = {'peak_block_energy': {'cv_rmse': 0.5, 'nmbe': 0.0}, 'maximum_demand': {'cv_rmse': 0.4, 'nmbe': 0.3}}
    audit = {'buildings': {
        'Building_0': {'original_id': 'Building_0', 'declared_by': 'public_source', 'fit_error': proxy,
                       'passes_schedule_gate': False},
        'Building_1': {'original_id': 'Building_1', 'declared_by': 'public_source', 'fit_error': proxy,
                       'passes_schedule_gate': False},
        'Building_2': {'original_id': 'Building_2', 'declared_by': None, 'fit_error': proxy, 'passes_schedule_gate': False}}}
    contrast = {'summary': {'status': 'checked', 'outside': [{'building_id': 1, 'year': 2023, 'month': 3}]}}
    gate = b.schedule_gate_by_building(audit, contrast)['buildings']
    assert gate['Building_0']['passed'] is True                     # proxy error reported, not used
    assert gate['Building_1']['passed'] is False and gate['Building_1']['months_above_threshold'] == ['2023-03']
    assert gate['Building_2']['passed'] is False                    # an inferred schedule keeps the bill fit


def test_the_design_cop_is_cited_and_its_rating_temperature_matches():
    """SPEC-016 D-V6-78: one COP for every building, the cited 90.1 minimum, at its own rating temperature."""
    import yaml
    from pathlib import Path
    registry = yaml.safe_load((Path(__file__).resolve().parents[2]/'configs'/'dataset'/'building_operation.yaml')
                              .read_text(encoding='utf-8'))
    cop = registry['cooling_cop_design']
    assert cop['origin'] == 'cited' and cop['value'] == pytest.approx(11.2/3.412, abs=0.005)
    assert '6.8.1-1' in cop['source'] and registry['reference_outdoor_temperature_c'] == 35.0
    assert all('cooling_cop' not in (row.get('operation') or {}) for row in registry['buildings'].values())


def test_closed_periods_of_a_public_calendar_close_the_building():
    """SPEC-016 D-V6-79: a closed period closes the mask, the EV day and the open-day count of its months."""
    block = {'open_h': 8, 'close_h': 18, 'open_days': ['mon', 'tue', 'wed', 'thu', 'fri'], 'holidays_open': True,
             'origin': 'cited', 'closed_periods': [{'from': '2024-01-01', 'to': '2024-03-10'}]}
    schedule = op.OperatingSchedule.from_block(block)
    assert schedule.as_dict()['closed_periods'] == [{'from': '2024-01-01', 'to': '2024-03-10'}]
    assert not op.is_open(schedule, 0, 9, False, date(2024, 3, 4))          # a Monday inside the period
    assert op.is_open(schedule, 0, 9, False, date(2024, 3, 11))              # the first Monday after it
    days = [date(2024, 3, 8), date(2024, 3, 11)]
    mask = op.open_mask(schedule, weekday=[d.weekday() for d in days], hour=[9, 9], holiday=[False, False],
                        dates=days)
    assert mask.tolist() == [False, True]
    with pytest.raises(ValueError):
        op.open_mask(schedule, weekday=[0], hour=[9], holiday=[False])        # dates are required
    assert op._open_days(2024, 2, schedule.weekday_indices(), True, frozenset(), schedule.closed_days())[0] == 0
    with pytest.raises(ValueError):
        op.OperatingSchedule(8, 18, ('mon',), True, (('2024-03-10', '2024-01-01'),))


def test_the_schedule_gate_judges_the_peak_block_energy_only():
    """SPEC-016 D-V6-80: FEMP's monthly criteria are for energy; the implied maximum demand is reported only."""
    good_energy_bad_demand = {'peak_block_energy': {'cv_rmse': 0.10, 'nmbe': 0.01},
                              'maximum_demand': {'cv_rmse': 0.45, 'nmbe': 0.30}}
    assert op.GATE_METRICS == ('peak_block_energy',)
    assert op.meets(good_energy_bad_demand, CRITERIA)
    assert not op.meets({**good_energy_bad_demand, 'peak_block_energy': {'cv_rmse': 0.16, 'nmbe': 0.0}}, CRITERIA)
    assert not op.meets({**good_energy_bad_demand, 'peak_block_energy': {'cv_rmse': 0.10, 'nmbe': 0.06}}, CRITERIA)


def _builder():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'/'dataset'))
    import build_fresh_campaign_dataset as b
    return b


def test_a_declared_limitation_passes_a_failed_fit_only_if_its_peak_passes():
    """SPEC-016 D-V6-81: the owner's limitation keeps the fit error and still requires the peak contrast."""
    b = _builder()
    error = {'peak_block_energy': {'cv_rmse': 0.55, 'nmbe': 0.12}, 'maximum_demand': {'cv_rmse': 0.4, 'nmbe': 0.4}}
    limitation = {'decision': 'SPEC-016 D-V6-81', 'declared_by': 'owner'}
    audit = {'buildings': {
        'Building_0': {'original_id': 'Building_0', 'declared_by': None, 'fit_error': error, 'passes_schedule_gate': False,
                       'bill_fit_limitation': limitation},
        'Building_1': {'original_id': 'Building_1', 'declared_by': None, 'fit_error': error, 'passes_schedule_gate': False,
                       'bill_fit_limitation': limitation},
        'Building_2': {'original_id': 'Building_2', 'declared_by': None, 'fit_error': error, 'passes_schedule_gate': False}}}
    contrast = {'summary': {'status': 'checked', 'outside': [{'building_id': 1, 'year': 2024, 'month': 5}]}}
    gate = b.schedule_gate_by_building(audit, contrast)
    rows = gate['buildings']
    assert rows['Building_0']['passed'] is True and rows['Building_0']['fit_passed'] is False
    assert rows['Building_0']['fit_error'] == error                          # reported, never hidden
    assert rows['Building_1']['passed'] is False                             # its generated peak fails
    assert rows['Building_2']['passed'] is False                             # no limitation, no pass
    assert gate['declared_limitations'] == ['Building_0', 'Building_1']


@pytest.mark.parametrize('row', [
    {'declared_by': None, 'passes_schedule_gate': True},                     # the fit passes: nothing to declare
    {'declared_by': 'public_source', 'passes_schedule_gate': False},         # a published schedule is not refit
])
def test_a_stale_limitation_stops_the_build(row):
    b = _builder()
    error = {'peak_block_energy': {'cv_rmse': 0.1, 'nmbe': 0.0}, 'maximum_demand': {'cv_rmse': 0.1, 'nmbe': 0.0}}
    audit = {'buildings': {'Building_0': {'original_id': 'Building_0', 'fit_error': error,
                                          'bill_fit_limitation': {'decision': 'SPEC-016 D-V6-81'}, **row}}}
    with pytest.raises(SystemExit, match='D-V6-81'):
        b.schedule_gate_by_building(audit, {'summary': {'status': 'checked', 'outside': []}})


def test_the_registry_declares_limitations_only_where_no_schedule_is_published():
    """SPEC-016 D-V6-81 in the registry: Building_7 and Building_12 published, Building_0, Building_4 and Building_9 limited by the owner."""
    import yaml
    from pathlib import Path
    registry = yaml.safe_load((Path(__file__).resolve().parents[2]/'configs'/'dataset'/'building_operation.yaml')
                              .read_text(encoding='utf-8'))['buildings']
    limited = sorted(k for k, row in registry.items() if row.get('bill_fit_limitation'))
    assert limited == [0, 4, 9]
    for k in limited:
        assert registry[k]['bill_fit_limitation']['declared_by'] == 'owner'
        assert not registry[k]['operation'].get('declared_by')
        assert not registry[k]['operation']['fit_error']['passes_criteria']
    for k, close in ((7, 15), (12, 18)):
        operation = registry[k]['operation']
        assert operation['declared_by'] == 'public_source' and operation['origin'] == 'cited'
        assert (operation['open_h'], operation['close_h']) == (7, close)
        assert registry[k]['public_source']['sources'][0]['url'].startswith('https://')
