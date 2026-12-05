"""National holidays of the site (SPEC-016 D-V6-60, amended by D-V6-76; SPEC-017 FR-017.1).

The holiday calendar is the file the site configuration names (``files.holidays`` of configs/sites/<site>.yaml):
fixed dates (with an optional first year) and offsets from Easter Sunday. Whether a holiday stops a building is no
longer a rule of a building function (D-V6-60 ``holiday_rule``) but of its own schedule: ``holidays_open`` of its
operation block (D-V6-76, uc3m/application/dataset/operation.py).
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Iterable, Mapping, Set

import yaml

REPO = Path(__file__).resolve().parents[3]


def easter_sunday(year: int) -> date:
    """Gregorian Easter (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year//100, year % 100
    d, e = b//4, b % 4
    f = (b + 8)//25
    g = (b - f + 1)//3
    h = (19*a + b - d - g + 15) % 30
    i, k = c//4, c % 4
    m = (32 + 2*e + 2*i - h - k) % 7
    n = (a + 11*h + 22*m)//451
    month, day = divmod(h + m - 7*n + 114, 31)
    return date(year, month, day + 1)


def holiday_config_path(site=None) -> Path:
    """The holiday file of the site configuration (SPEC-017 FR-017.1); never a path fixed in the code."""
    from uc3m.application.dataset.site import load_default_site
    site = site or load_default_site()
    relative = (site.files or {}).get('holidays')
    if not relative:
        raise ValueError(f'site {site.name!r} declares no holiday file (files.holidays)')
    return REPO/relative


def load_holiday_config(path: Path = None) -> dict:
    return yaml.safe_load(Path(path or holiday_config_path()).read_text(encoding='utf-8'))


def national_holidays(year: int, config: Mapping = None) -> Set[date]:
    """The national holidays in force that year; days a decree makes non-working for the public sector are not included."""
    config = config or load_holiday_config()
    days = {date(year, int(row['month']), int(row['day'])) for row in config['fixed']
            if year >= int(row.get('from_year', 0))}
    easter = easter_sunday(year)
    return days | {easter + timedelta(days=int(offset)) for offset in config.get('easter_offsets_days', [])}


def site_holidays(years: Iterable[int], config: Mapping = None) -> Set[date]:
    config = config or load_holiday_config()
    return {day for year in years for day in national_holidays(int(year), config)}
