"""Reuse of the Osinergmin sheets an earlier build downloaded (owner 2026-12-05: the page answered 504).

The sheets are copied byte for byte, each must still be the IQUITOS sheet of the date in its file name, and the set
must reach the sheet in force on the first day of the campaign.
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools'/'dataset'))
import build_fresh_campaign_dataset as b  # noqa: E402


def _sheet(sector: str, label: str) -> bytes:
    return (f'<select name="DDLSE"><option selected="selected" value="{sector}">{sector}</option></select>'
            f'<select name="DDLFecha"><option selected="selected" value="{label}">{label}</option></select>'
            ).encode('utf-8')


def test_sheets_are_copied_verbatim_with_their_origin(tmp_path, monkeypatch):
    monkeypatch.setattr(b, '_rel', str)                 # the builder records repository paths; tmp_path is outside
    source = tmp_path/'earlier'
    source.mkdir()
    for name, label in (('2022-12-04', '04/Dic/2022'), ('2023-05-01', '01/May/2023')):
        (source/f'pliego_iquitos_{name}.html').write_bytes(_sheet('IQUITOS', label))
    entries = b.reuse_sheets(tmp_path/'raw', source, date(2023, 1, 1))
    assert [e['valid_from'] for e in entries] == ['2022-12-04', '2023-05-01']
    for entry in entries:
        assert Path(entry['path']).read_bytes() == (source/Path(entry['path']).name).read_bytes()
        assert 'sha256' in entry['copied_from'] and entry['source_uri'].startswith('https://www.osinergmin.gob.pe')


@pytest.mark.parametrize('sector, label, start', [
    ('PUCALLPA', '04/Dic/2022', date(2023, 1, 1)),      # another sector
    ('IQUITOS', '05/Dic/2022', date(2023, 1, 1)),       # the date printed is not the one of the file name
    ('IQUITOS', '04/Dic/2022', date(2022, 1, 1)),       # nothing in force on the first day
])
def test_a_sheet_that_is_not_the_one_named_is_refused(tmp_path, sector, label, start):
    (tmp_path/'pliego_iquitos_2022-12-04.html').write_bytes(_sheet(sector, label))
    with pytest.raises(ValueError):
        b.reuse_sheets(tmp_path/'raw', tmp_path, start)
