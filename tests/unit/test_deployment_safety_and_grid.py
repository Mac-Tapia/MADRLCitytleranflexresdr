"""SPEC-019 D-19.6, FR-019.4, FR-019.8 and FR-019.9: safety layer and grid coordination for a real concession."""
from datetime import datetime, timedelta, timezone

import pytest

from uc3m.application.deployment import grid_coordination as gc
from uc3m.application.deployment import safety_layer as sl

RANGES = {'indoor_temperature': (18.0, 32.0), 'electricity_price': (0.1, 0.4)}
OBS = {'indoor_temperature': 25.0, 'electricity_price': 0.2}
BOUNDS = [(-1.0, 1.0), (0.0, 1.0)]
RBC_ACTION = [0.0, 0.5]
NOW = datetime(2027, 3, 1, 19, 0, tzinfo=timezone(timedelta(hours=-5)))


def _guard(obs=OBS, action=(0.3, 0.4), **flags):
    return sl.guard_building(obs, RANGES, list(action), BOUNDS, RBC_ACTION, **flags)


def test_policy_action_passes_and_is_clipped_to_the_device():
    ok = _guard(action=(0.3, 0.4))
    assert ok.source == sl.POLICY and ok.action == (0.3, 0.4) and not ok.clipped
    clipped = _guard(action=(1.7, -0.2))
    assert clipped.source == sl.POLICY and clipped.action == (1.0, 0.0) and clipped.clipped


@pytest.mark.parametrize('case, kwargs, reason', [
    ('missing', {'obs': {'indoor_temperature': 25.0}}, sl.MISSING_INPUT),
    ('nan', {'obs': {'indoor_temperature': float('nan'), 'electricity_price': 0.2}}, sl.MISSING_INPUT),
    ('range', {'obs': {'indoor_temperature': 40.0, 'electricity_price': 0.2}}, sl.OUT_OF_RANGE),
    ('comfort', {'comfort_violated': True}, sl.COMFORT),
    ('ev', {'ev_service_violated': True}, sl.EV_SERVICE),
    ('bad action', {'action': (float('inf'), 0.1)}, sl.BAD_ACTION),
    ('size', {'action': (0.1,)}, sl.WRONG_SIZE),
])
def test_every_failure_hands_the_building_to_the_rbc(case, kwargs, reason):
    result = _guard(**kwargs)
    assert result.source == sl.RBC, case
    assert result.action == tuple(RBC_ACTION)
    assert any(r.startswith(reason) for r in result.reasons)


def test_range_tolerance_is_explicit():
    obs = {'indoor_temperature': 32.5, 'electricity_price': 0.2}
    assert _guard(obs=obs).source == sl.RBC
    assert sl.guard_building(obs, RANGES, [0.1, 0.1], BOUNDS, RBC_ACTION, range_tolerance=0.05).source == sl.POLICY


LIMITS = gc.ConnectionLimits('SED-01', import_limit_kw=100.0, export_limit_kw=20.0, source='contrato de suministro')
NORMAL = gc.SystemCondition(gc.NORMAL, NOW + timedelta(minutes=30), 'operador del sistema')


def test_limits_require_their_source_and_aware_times():
    with pytest.raises(ValueError):
        gc.ConnectionLimits('SED-01', 10.0, 5.0, source='')
    with pytest.raises(ValueError):
        gc.decide_point(LIMITS, datetime(2027, 3, 1, 19), condition=NORMAL)


def test_valid_envelope_tightens_the_contract_and_stale_one_is_ignored():
    tight = gc.OperatingEnvelope('SED-01', 60.0, 0.0, NOW - timedelta(hours=1), NOW + timedelta(hours=1), 'distribuidora')
    stale = gc.OperatingEnvelope('SED-01', 10.0, 0.0, NOW - timedelta(hours=3), NOW - timedelta(hours=2), 'distribuidora')
    other = gc.OperatingEnvelope('SED-02', 5.0, 0.0, NOW - timedelta(hours=1), NOW + timedelta(hours=1), 'distribuidora')
    applied = gc.decide_point(LIMITS, NOW, envelopes=[tight, stale, other], condition=NORMAL)
    assert (applied.mode, applied.import_limit_kw, applied.export_limit_kw) == (gc.MADRL, 60.0, 0.0)
    assert gc.ENVELOPE_APPLIED in applied.reasons
    contract = gc.decide_point(LIMITS, NOW, envelopes=[stale], condition=NORMAL)
    assert (contract.import_limit_kw, contract.export_limit_kw) == (100.0, 20.0)
    assert gc.ENVELOPE_MISSING in contract.reasons


@pytest.mark.parametrize('condition', [
    None,
    gc.SystemCondition(gc.NORMAL, NOW - timedelta(seconds=1), 'operador del sistema'),
    gc.SystemCondition('emergencia', NOW + timedelta(hours=1), 'operador del sistema'),
])
def test_missing_stale_or_abnormal_system_condition_hands_the_point_to_the_rbc(condition):
    assert gc.decide_point(LIMITS, NOW, condition=condition).mode == gc.RBC


def _dispatches():
    return [gc.BuildingDispatch('Building_1', 'SED-01', base_kw=50.0, controllable_kw=(30.0, -5.0)),
            gc.BuildingDispatch('Building_0', 'SED-01', base_kw=30.0, controllable_kw=(10.0,))]


def test_import_excess_scales_charging_proportionally():
    decision = gc.decide_point(LIMITS, NOW, condition=NORMAL)
    result = gc.project_point(_dispatches(), decision)
    assert result.planned_kw == pytest.approx(115.0)
    assert result.projected_kw == pytest.approx(100.0)
    assert result.scale_import == pytest.approx(1 - 15.0/40.0)
    assert result.controllable_kw['Building_1'][1] == pytest.approx(-5.0)      # discharge is never cut for import
    assert result.residual_import_kw == 0.0


def test_unabsorbable_import_is_reported_not_hidden():
    decision = gc.PointDecision('SED-01', gc.MADRL, 60.0, 20.0, ())
    result = gc.project_point(_dispatches(), decision)
    assert result.scale_import == 0.0
    assert result.residual_import_kw == pytest.approx(115.0 - 60.0 - 40.0)
    assert 'limit_unmet_by_flexibility_reported_to_distribuidora' in result.reasons


def test_export_excess_scales_discharge_and_zero_export_limit_holds():
    decision = gc.PointDecision('SED-01', gc.MADRL, 100.0, 0.0, ())
    exporting = [gc.BuildingDispatch('Building_1', 'SED-01', base_kw=5.0, controllable_kw=(-25.0,))]
    result = gc.project_point(exporting, decision)
    assert result.projected_kw == pytest.approx(0.0)
    assert result.scale_export == pytest.approx(1 - 20.0/25.0)


def test_dispatches_are_grouped_per_connection_point_and_never_mixed():
    mixed = _dispatches() + [gc.BuildingDispatch('Building_1', 'SED-02', 1.0, (1.0,))]
    groups = gc.group_by_point(mixed)
    assert sorted(groups) == ['SED-01', 'SED-02'] and len(groups['SED-01']) == 2
    with pytest.raises(ValueError):
        gc.project_point(mixed, gc.decide_point(LIMITS, NOW, condition=NORMAL))


# --- audit 2026-12-05: every one of these failed open before the fix ---------------------------------------------

@pytest.mark.parametrize('bad', [float('nan'), float('inf'), -1.0, 'x'])
def test_non_finite_or_negative_limits_are_refused(bad):
    with pytest.raises(ValueError):
        gc.ConnectionLimits('SED-01', bad, 1.0, source='contrato')
    with pytest.raises(ValueError):
        gc.OperatingEnvelope('SED-01', 1.0, bad, NOW, NOW + timedelta(hours=1), 'distribuidora')


def test_envelope_and_condition_need_aware_ordered_times():
    with pytest.raises(ValueError):
        gc.OperatingEnvelope('SED-01', 1.0, 1.0, datetime(2027, 3, 1), NOW + timedelta(hours=1), 'distribuidora')
    with pytest.raises(ValueError):
        gc.OperatingEnvelope('SED-01', 1.0, 1.0, NOW, NOW - timedelta(hours=1), 'distribuidora')
    with pytest.raises(ValueError):
        gc.SystemCondition(gc.NORMAL, datetime(2027, 3, 1, 20), 'operador del sistema')


@pytest.mark.parametrize('dispatch', [
    gc.BuildingDispatch('Building_1', 'SED-01', float('nan'), (1.0,)),
    gc.BuildingDispatch('Building_1', 'SED-01', 1.0, (float('nan'),)),
    gc.BuildingDispatch('Building_1', 'SED-01', 1.0, (float('inf'),)),
])
def test_non_finite_dispatch_is_refused_not_projected(dispatch):
    with pytest.raises(ValueError):
        gc.project_point([dispatch], gc.decide_point(LIMITS, NOW, condition=NORMAL))


def test_a_point_under_rbc_is_never_projected():
    decision = gc.decide_point(LIMITS, NOW, condition=None)
    assert decision.mode == gc.RBC
    with pytest.raises(ValueError):
        gc.project_point(_dispatches(), decision)


@pytest.mark.parametrize('flag', [None, 'no', 0])
def test_unknown_service_signal_hands_the_building_to_the_rbc(flag):
    assert _guard(comfort_violated=flag).source == sl.RBC
    assert _guard(ev_service_violated=flag).source == sl.RBC


def test_numpy_booleans_are_service_signals():
    import numpy as np
    assert _guard(comfort_violated=np.bool_(False)).source == sl.POLICY
    assert _guard(comfort_violated=np.bool_(True)).source == sl.RBC


def test_missing_normalizer_falls_back_to_the_rbc():
    result = sl.guard_building(OBS, {}, [0.1, 0.1], BOUNDS, RBC_ACTION)
    assert result.source == sl.RBC and sl.NO_NORMALIZER in result.reasons


@pytest.mark.parametrize('bounds, rbc, tolerance', [
    ([(float('nan'), float('nan')), (0.0, 1.0)], RBC_ACTION, 0.0),
    ([(1.0, -1.0), (0.0, 1.0)], RBC_ACTION, 0.0),
    (BOUNDS, [float('nan'), 0.5], 0.0),
    (BOUNDS, RBC_ACTION, float('inf')),
    (BOUNDS, RBC_ACTION, -0.1),
])
def test_broken_site_configuration_is_a_commissioning_error(bounds, rbc, tolerance):
    with pytest.raises(ValueError):
        sl.guard_building(OBS, RANGES, [0.1, 0.1], bounds, rbc, range_tolerance=tolerance)
