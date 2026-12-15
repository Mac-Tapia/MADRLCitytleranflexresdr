"""SPEC-016 D-V6-133 (owner 2026-12-15): the builder writes the peak block into the root dispatch rule, and its
gate refuses an old rule, a missing or different peak block and a valley hour inside the peak block."""
import copy
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

import build_fresh_campaign_dataset as bf  # noqa: E402
from citylearn.v3 import dispatch  # noqa: E402

SOURCE = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')


def _schema():
    return {'dispatch_rule': {'mode': dispatch.RULE, 'source': dispatch.SOURCE,
                              'peak_hours': list(bf.PEAK_BLOCK_HOURS)},
            'buildings': {f'Building_{b}': {'dispatch_rule': {'valley_hours': [0, 1, 2, 3, 4, 5, 6, 7]}}
                          for b in range(14)}}


def test_the_peak_block_is_the_bills_and_the_builder_writes_it():
    assert list(bf.PEAK_BLOCK_HOURS) == [18, 19, 20, 21, 22]
    assert dispatch.RULE == 'pv_first_bess_balance_v2b_peak_v2g'
    assert "'peak_hours': list(PEAK_BLOCK_HOURS)" in SOURCE
    assert "gates['dispatch_rule_peak_v2g'] = dispatch_gate['passed']" in SOURCE


def test_the_gate_passes_the_decided_rule_and_refuses_every_departure():
    assert bf.dispatch_rule_gate(_schema())['passed'] is True
    old = _schema(); old['dispatch_rule']['mode'] = 'pv_first_bess_balance_v2b'          # D-V6-131, replaced
    missing = _schema(); missing['dispatch_rule'].pop('peak_hours')
    other = _schema(); other['dispatch_rule']['peak_hours'] = [19, 20]
    inside = _schema(); inside['buildings']['Building_3']['dispatch_rule']['valley_hours'] = [0, 1, 2, 3, 4, 5, 6, 18]
    short = _schema(); short['buildings']['Building_9']['dispatch_rule']['valley_hours'] = [0, 1, 2]
    none = copy.deepcopy(_schema()); none['buildings']['Building_0'].pop('dispatch_rule')
    for schema in (old, missing, other, inside, short, none):
        assert bf.dispatch_rule_gate(schema)['passed'] is False
    assert bf.dispatch_rule_gate(inside)['buildings']['Building_3']['passed'] is False
