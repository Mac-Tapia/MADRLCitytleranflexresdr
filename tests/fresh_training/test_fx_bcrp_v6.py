"""SPEC-016 D-V6-107: PEN/USD of each month from the BCRP series PN01210PM (bank average of the period).

The builder downloads the series once (retries, timeout) or copies a response of the same URL (--fx-from), checks it
is that series, keeps it byte for byte with its sha256, and every PEN amount is converted at the rate of its month.
Unit tests on a fixture payload; no network.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import requests
import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools'/'dataset'))
import build_fresh_campaign_dataset as bf  # noqa: E402

MONTHS = ('Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic')


def _payload(rates=None, name=bf.FX_SERIES_NAME, years=(2023, 2024, 2025)):
    rates = rates or {(y, m): 3.0 + 0.01*m + 0.1*(y - 2023) for y in years for m in range(1, 13)}
    return json.dumps({'config': {'title': 'Tipo de cambio - promedio del periodo (S/ por US$)',
                                  'series': [{'name': name, 'dec': '3'}]},
                       'periods': [{'name': f'{MONTHS[m - 1]}.{y}', 'values': [str(v)]}
                                   for (y, m), v in sorted(rates.items())]}).encode('utf-8')


def test_the_bcrp_payload_gives_one_rate_per_month():
    rates = bf.parse_bcrp_monthly(_payload())
    assert len(rates) == 36 and rates[(2023, 1)] == pytest.approx(3.01) and rates[(2025, 12)] == pytest.approx(3.32)
    assert bf.fx_by_month_label(rates)['2024-06'] == pytest.approx(3.16)
    # 'Set' is the other Spanish abbreviation of September
    payload = json.loads(_payload())
    payload['periods'][8]['name'] = 'Set.2023'
    assert bf.parse_bcrp_monthly(json.dumps(payload).encode('utf-8'))[(2023, 9)] == pytest.approx(3.09)


def test_another_series_a_missing_month_or_a_non_numeric_value_is_refused():
    with pytest.raises(ValueError, match='PN01210PM'):
        bf.parse_bcrp_monthly(_payload(name='Tipo de cambio - compra'))
    rates = {(y, m): 3.5 for y in (2023, 2024, 2025) for m in range(1, 13)}
    del rates[(2024, 7)]
    with pytest.raises(ValueError, match='2024-07'):
        bf.parse_bcrp_monthly(_payload(rates))
    payload = json.loads(_payload())
    payload['periods'][3]['values'] = ['n.d.']
    with pytest.raises(ValueError, match='no numeric value'):
        bf.parse_bcrp_monthly(json.dumps(payload).encode('utf-8'))


def test_fx_from_copies_the_response_byte_for_byte_with_its_sha256(tmp_path, monkeypatch):
    import hashlib
    monkeypatch.setattr(bf, 'ROOT', tmp_path)
    source = tmp_path/'download'/'bcrp.json'
    source.parent.mkdir()
    content = _payload()
    source.write_bytes(content)
    rates, entry = bf.stage_exchange_rate(tmp_path/'raw', source)
    assert (tmp_path/'raw'/'fx'/bf.FX_FILE).read_bytes() == content
    assert hashlib.sha256(content).hexdigest() in entry['notes'] and 'D-V6-107' in entry['notes']
    assert entry['source_uri'] == bf.FX_URL.format(first=min(bf.YEARS), last=max(bf.YEARS))
    assert entry['available_at'] == 'monthly average' and len(rates) == 12*len(bf.YEARS)
    other = tmp_path/'download'/'other.json'
    other.write_bytes(_payload(name='otra serie'))
    with pytest.raises(ValueError):
        bf.stage_exchange_rate(tmp_path/'raw2', other)


def test_the_download_retries_a_timeout_then_keeps_the_response(tmp_path, monkeypatch):
    monkeypatch.setattr(bf, 'ROOT', tmp_path)
    calls, waits = [], []

    def get(url, timeout):
        calls.append((url, timeout))
        if len(calls) == 1:
            raise requests.Timeout('slow')
        return SimpleNamespace(content=_payload(), raise_for_status=lambda: None)
    rates, entry = bf.stage_exchange_rate(tmp_path/'raw', get=get, sleep=waits.append)
    assert len(calls) == 2 and calls[0][1] == bf.FX_TIMEOUT_S and waits == [30]
    assert 'estadisticas.bcrp.gob.pe' in calls[0][0] and 'PN01210PM' in calls[0][0]
    assert (tmp_path/'raw'/'fx'/bf.FX_FILE).read_bytes() == _payload() and 'downloaded by this build' in entry['notes']


def test_prices_use_the_rate_of_their_month(tmp_path, monkeypatch):
    monkeypatch.setattr(bf, 'ROOT', tmp_path)
    fx = {(2023, 1): 4.0, (2023, 2): 2.0}
    index = pd.date_range('2023-01-31 23:00', periods=4, freq='h', tz='America/Lima')   # outside the 18-23 block
    bills = [SimpleNamespace(year=2023, month=m, billed_amount=400.0, energy_kwh=100.0, peak_kwh=0.0, flags=())
             for m in (1, 2)]
    frame, audit = bf.hourly_pricing_usd(index, bills, fx)
    # 4 PEN/kWh is 1 USD/kWh at 4.0 in January and 2 USD/kWh at 2.0 in February (no peak share)
    assert np.allclose(frame['electricity_pricing'], [1.0, 2.0, 2.0, 2.0])
    assert [row['pen_per_usd'] for row in audit] == [4.0, 2.0]
    # D-V6-121: the export price is the effective busbar price of the sheet in force, at the same monthly rate
    busbar = tmp_path/'busbar.csv'
    busbar.write_text('valid_from,resolutions,barra_peak,barra_offpeak,efectivo_peak,efectivo_offpeak\n'
                      '2023-01-04,x,80.0,80.0,40.0,40.0\n', encoding='utf-8')
    export, _ = bf.export_price_usd_kwh(index, fx, busbar=busbar)
    assert np.allclose(export, [0.1, 0.2, 0.2, 0.2])
