"""T2: PV, EV, BESS and load classes of the fresh campaign builder (iquitos_v2).

Owner decisions (2026-11-01, superseding the earlier roof x 0.63 rule): PV kWp and
BESS kWh come from the MicroGrids LP on pvlib ModelChain SAPM AC per kWp, with the
covered built area as an upper bound only; controlled machines inside the bills; heat pumps
calibrated with CityLearn's own COP. The v5 EV pilot was retired by SPEC-016 D-V6-109 (v6 writes
the EV fleet of D-V6-45).
"""
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO/'tools/dataset'))

import size_der_microgrids as sd  # noqa: E402
from buildingcsv_inputs import load_building_inventory  # noqa: E402

BUILDER = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')


def test_pv_bound_is_covered_area_and_capacity_comes_from_microgrids():
    inventory = load_building_inventory()
    module = {'Area': 2.0, 'Vmpo': 40.0, 'Impo': 10.0}
    building = inventory[min(inventory)]  # any site building (SPEC-016 D-V6-62)
    bound = sd.roof_bound_kwp(building.area_techada_m2, module)
    assert bound == pytest.approx(int(building.area_techada_m2//2.0)*0.4)
    assert sd.round_pv(10.1, module, bound) == (25, pytest.approx(10.0))
    assert sd.round_pv(1e9, module, 4.0) == (10, pytest.approx(4.0))  # never above the bound
    assert "capacity_method='sandia-area'" not in BUILDER and 'AREA_UTIL_FACTOR' not in BUILDER
    assert 'sd.solve_microgrids(' in BUILDER and 'sd.prosumpy_check(' in BUILDER
    assert '_calc_solar_simple' not in BUILDER  # no silent linear fallback


def test_campaign_v2_der_chain_order():
    # D-V6-108: the DHW tank on the final loads, then the v6 fleet and the DER sizing; no cooling autosize step
    # follows the distillation (FR-016.3, D-V6-117)
    steps = ['dl.calibrate_building', 'add_dhw_storage(out', 'write_v6_fleet_and_bills(out', 'size_der(out', 'clean_orphans(out']
    positions = [BUILDER.index(step) for step in steps]
    assert positions == sorted(positions)
    # The earlier mass-EV sizing and rule-based BESS are not part of the chain.
    assert 'ev.main()' not in BUILDER and 'sb.apply_results(' not in BUILDER and 'ev.write_pilot(' not in BUILDER
    # D-V6-117: the retired v2 chain (with the retired buildings by definition) is not imported by the builder.
    assert 'sync_controlled_machines' not in BUILDER and 'generate_iquitos_dataset' not in BUILDER
    assert 'machine_elec=machine_baseline(' in BUILDER


@pytest.mark.parametrize('pv_request,roof,expected_panels', [
    (10.1, 100.0, 25), (10.1, 4.0, 10), (1e9, 4.0, 10),
    (10.1, 3.9999999996, 10), (10.1, 3.999999998, 9),
    (10.1, 0.0, 0), (0.2, 10.0, 0), (0.6, 10.0, 1),
    (1.0000000000000004e16, 1e16, 25000000000000002),
])
def test_pv_panel_rounding_and_tolerance(pv_request, roof, expected_panels):
    module = {'Vmpo': 40.0, 'Impo': 10.0}
    panels, power = sd.round_pv(pv_request, module, roof)
    assert panels == expected_panels
    assert power == pytest.approx(expected_panels*0.4)
    assert power <= roof + 1e-9


def test_oversized_lp_request_does_not_decrement_billions_of_panels():
    module = {'Vmpo': 40.0, 'Impo': 10.0}
    started = time.perf_counter()
    assert sd.round_pv(1e9, module, 4.0) == (10, pytest.approx(4.0))
    assert time.perf_counter() - started < 1.0
