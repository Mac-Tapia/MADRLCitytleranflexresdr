"""SPEC-017 FR-017.2: the builder takes 1..N buildings, and the site's years and place.

The building set comes from the site's operation registry, never from a constant. SPEC-016 D-V6-76: each building
has its own operation block (inferred from its bills); a building with a type, a peer group or a shared schedule,
or without a valid operation block, is rejected by name, never filled in.
"""
import re
from pathlib import Path

import pytest
import yaml

from uc3m.application.dataset import site as st

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tools/dataset'))
from site_time import hourly_index  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
REGISTRY = yaml.safe_load((REPO/'configs/dataset/building_operation.yaml').read_text(encoding='utf-8'))
NORMS = yaml.safe_load((REPO/'configs/dataset/hvac_norms.yaml').read_text(encoding='utf-8'))
BUILDER = (REPO/'tools/dataset/build_fresh_campaign_dataset.py').read_text(encoding='utf-8')


def _registry(buildings):
    return {'schedule_fit': REGISTRY['schedule_fit'], 'buildings': buildings}


def test_iquitos_site_declares_its_years_and_place_with_origin():
    site = st.load_site(REPO/'configs/sites/iquitos.yaml')
    assert site.years == (2023, 2024, 2025)
    assert site.latitude == pytest.approx(-3.7491) and site.longitude == pytest.approx(-73.2538)
    assert site.time_zone_name == 'America/Lima'


def test_the_building_set_comes_from_the_registry():
    # SPEC-019 D-19.5: N buildings, the ones the registry declares (no fixed number); SPEC-016 D-V6-62: the site keeps
    # only buildings with a measured bill file, and every measured bill file belongs to a site building
    site = st.site_buildings(REGISTRY, NORMS)
    assert site == tuple(sorted(int(b) for b in REGISTRY['buildings'])) and len(site) > 0
    bills = {int(path.stem.split('_')[1]) for path in (REPO/'CityLearn/data/buildingcsv').glob('Building_*.csv')}   # D-V6-118
    assert set(site) == bills
    two = _registry({7: REGISTRY['buildings'][7], 3: REGISTRY['buildings'][3]})
    assert st.site_buildings(two, NORMS) == (3, 7)


def test_a_building_with_a_type_or_without_its_own_operation_is_rejected_by_name():
    # SPEC-016 D-V6-76: no building type, peer group or shared schedule; each building has its own operation block
    for key, value in (('canonical_type', 'office_daytime'), ('peer_group', 'Stadium'), ('schedule', 'night_market'),
                       ('use_type', 'Office'), ('building_type', 'Hotel')):
        typed = dict(REGISTRY['buildings'][2], **{key: value})
        with pytest.raises(ValueError, match=rf"building 2.*{key}"):
            st.site_buildings(_registry({2: typed}), NORMS)
    no_operation = {k: v for k, v in REGISTRY['buildings'][2].items() if k != 'operation'}
    with pytest.raises(ValueError, match=r"building 2.*operation"):
        st.site_buildings(_registry({2: no_operation}), NORMS)
    no_origin = dict(REGISTRY['buildings'][2], operation={k: v for k, v in REGISTRY['buildings'][2]['operation'].items()
                                                          if k != 'origin'})
    with pytest.raises(ValueError, match=r"building 2.*origin"):
        st.site_buildings(_registry({2: no_origin}), NORMS)
    with pytest.raises(ValueError, match='shared schedules'):
        st.site_buildings({'schedules': {}, 'buildings': {2: REGISTRY['buildings'][2]}}, NORMS)
    with pytest.raises(ValueError, match='no buildings'):
        st.site_buildings(_registry({}), NORMS)


def test_the_hourly_index_follows_the_years_and_leap_days():
    index = hourly_index((2023, 2024, 2025), 'America/Lima')
    assert len(index) == 26304 == st.hours_in_years((2023, 2024, 2025)) and str(index.tz) == 'America/Lima'
    assert len(hourly_index((2024,), 'UTC')) == 8784 == st.hours_in_years((2024,))


def test_the_builder_keeps_no_building_year_or_place_constant():
    for literal in ('YEARS = (2023', '-3.7491', "'America/Lima'", '26304', '8784 if year == 2024'):
        assert literal not in BUILDER, literal
    # no fixed building count: neither a literal range of building numbers nor a literal denominator in a report
    for pattern in (r'range\(\s*\d+\s*,\s*\d+\s*\)\)', r'/\d+ within'):
        assert re.search(pattern, BUILDER) is None, pattern
    assert 'site_buildings(' in BUILDER and 'SITE.years' in BUILDER


@pytest.mark.parametrize('name', ['fix_solar_pvlib.py'])
def test_the_helpers_of_the_builder_take_the_place_and_years_from_the_site(name):
    source = (REPO/'tools/dataset'/name).read_text(encoding='utf-8')
    for literal in ('-3.7491', "'America/Lima'", '"America/Lima"', '106\n', 'YEARS = [2023', 'year == 2024'):
        assert literal not in source, (name, literal)
    assert 'load_default_site()' in source, name
