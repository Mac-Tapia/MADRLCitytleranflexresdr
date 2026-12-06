"""SPEC-016 D-V6-88, D-V6-89, D-V6-90 and D-V6-97: acceptance gates of the EV layer of iquitos_v6 (five gates)."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from uc3m.application.dataset import ev_gates as eg  # noqa: E402

CLASSES = {'moto': {'kwh_per_km': 0.039, 'tailpipe_co2_kg_per_km': 0.0481},
           'mototaxi': {'kwh_per_km': 0.125, 'tailpipe_co2_kg_per_km': 0.0831},
           'pickup': {'kwh_per_km': 0.267, 'tailpipe_co2_kg_per_km': 0.249}}


def _row(vehicles, sockets, points):
    return {'vehicles': vehicles, 'chargers': sockets, 'ev_pilot': {'charging_points': points}}


def _schema(tmp_path, *, queue='online', write_table=True, classes=CLASSES):
    if write_table:
        (tmp_path/'ev_arrivals_Building_0.csv').write_text('electric_vehicle_id\n', encoding='utf-8')
    return {'electric_vehicle_queue': queue, 'electric_vehicle_classes': classes,
            'buildings': {'Building_0': {'chargers': {'s1': {}, 's2': {}},
                                         'electric_vehicle_arrivals': 'ev_arrivals_Building_0.csv'},
                          'Building_1': {'chargers': {}}}}


def test_d_v6_89_every_building_keeps_the_pilot_minimum():
    fleet = {'2': _row(2, 4, 54), '3': _row(1, 2, 4)}
    assert eg.pilot_minimum_gate(fleet, min_vehicles=1, min_sockets=2)['passed']
    bad = eg.pilot_minimum_gate({**fleet, '4': _row(0, 2, 30)}, min_vehicles=1, min_sockets=2)
    assert not bad['passed'] and bad['failing'] == {'4': {'vehicles': 0, 'sockets': 2}}
    assert not eg.pilot_minimum_gate({}, min_vehicles=1, min_sockets=2)['passed']


def test_d_v6_88_sockets_never_exceed_the_charging_points():
    assert eg.sockets_within_charging_points_gate({'5': _row(2, 4, 4)})['passed']
    bad = eg.sockets_within_charging_points_gate({'5': _row(2, 6, 4)})
    assert not bad['passed'] and bad['failing']['5'] == {'sockets': 6, 'charging_points': 4}


def test_d_v6_90_the_online_queue_and_its_arrivals_tables_are_written(tmp_path):
    assert eg.online_queue_gate(_schema(tmp_path), tmp_path)['passed']
    assert not eg.online_queue_gate(_schema(tmp_path, queue=None), tmp_path)['passed']
    missing = eg.online_queue_gate(_schema(tmp_path/'none', write_table=False), tmp_path/'none')
    assert not missing['passed'] and set(missing['failing']) == {'Building_0'}       # Building_1 has no socket


def test_d_v6_97_every_class_declares_its_direct_co2_factors(tmp_path):
    assert eg.direct_co2_factors_gate(_schema(tmp_path))['passed']
    partial = {k: v for k, v in CLASSES.items() if k != 'mototaxi'}
    assert eg.direct_co2_factors_gate(_schema(tmp_path, classes=partial))['failing'] == ['mototaxi']
    gates = eg.ev_layer_gates(_schema(tmp_path), {'2': _row(2, 2, 54)}, tmp_path, min_vehicles=1, min_sockets=2)
    assert set(gates) == {'ev_pilot_minimum', 'ev_sockets_within_charging_points', 'ev_every_class_has_a_socket',
                          'ev_online_queue_written', 'ev_direct_co2_factors'} and all(g['passed'] for g in gates.values())


def test_d_v6_88_every_class_with_evs_has_a_socket_of_its_class():
    ok = {'3': {'fleet': {'moto': 3, 'mototaxi': 2, 'pickup': 0}, 'class_chargers': {'moto': 2, 'mototaxi': 2}}}
    assert eg.every_class_has_a_socket_gate(ok)['passed']
    bad = eg.every_class_has_a_socket_gate({'17': {'fleet': {'moto': 1, 'mototaxi': 1, 'pickup': 1},
                                                   'class_chargers': {'moto': 2, 'mototaxi': 0, 'pickup': 2}}})
    assert not bad['passed'] and bad['failing'] == {'17': ['mototaxi']}
