"""Measured carbon intensity of the isolated Iquitos grid, one factor per year (SPEC-016 D-V6-106).

D-V6-106 (owner 2026-12-05: "deben ser locales, simulaciones reales con datos reales"): Iquitos is an isolated
thermal system (MINEM Anuario Estadistico de Electricidad, "SA", "NO COES"), so its grid factor is the CO2 of the
fuel its own plants burned over the energy they produced, per year:

    CI_year [kgCO2/kWh] = sum_fuel(gal x L/gal x density [kg/L] / 1e6 [Gg] x NCV [TJ/Gg] x EF [kgCO2/TJ])
                          / (production_MWh x 1000)

This is the IPCC 2006 Tier 1 fuel-combustion method (Vol. 2, Ch. 2, eq. 2.1) applied to the plant fuel records,
the same structure as the simple operating margin of the UNFCCC "Tool to calculate the emission factor for an
electricity system" (TOOL07, option B: total fuel consumption of the system over its electricity generation). The
MINEM production is not stated as gross or net, so the factor may be slightly low if it is gross. A year without a
published record repeats a measured year and is declared as an assumption. The configuration is
configs/dataset/grid_emissions.yaml.
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Mapping, Tuple

import numpy as np
import yaml

DECISION = 'SPEC-016 D-V6-106'
FORMULA = ('CI_year = sum_fuel(gal x fossil volume share x L/gal x density / 1e6 x NCV x EF) / (production_MWh x '
           '1000), kgCO2/kWh (IPCC 2006 Vol. 2 Ch. 2 eq. 2.1 on the plant fuel records; Diesel B5 burns 95 % fossil '
           'diesel, D-V6-123)')


def load_grid_emissions(path: Path) -> dict:
    """The schema-2 configuration of D-V6-106; an earlier constant-factor file is refused."""
    cfg = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if int(cfg.get('schema_version', 0)) != 2 or cfg.get('method') != 'measured_fuel_over_production':
        raise ValueError(f'{path}: not the measured fuel-over-production configuration of {DECISION}')
    return cfg


def fossil_volume_fraction(row: Mapping) -> float:
    """1 - the biogenic volume share of a blended fuel (SPEC-016 D-V6-123: Diesel B5 is 5 % biodiesel B100 and 95 %
    Diesel No. 2). IPCC 2006 (Vol. 2, Ch. 1, sec. 1.4.2.1) reports the CO2 of the biomass fraction as an information
    item, not in the energy-sector total, so only the fossil volume is burned at the fossil factors."""
    entry = row.get('biogenic_volume_fraction')
    share = 0.0 if entry is None else float(entry['value'])
    if not 0.0 <= share < 1.0:
        raise ValueError(f'biogenic volume fraction {share} outside [0, 1)')
    return 1.0 - share


def fuel_co2_kg(fuel_gal: Mapping[str, float], fuels: Mapping, litres_per_gallon: float) -> Dict[str, float]:
    """Fossil CO2 of each fuel [kg] from its volume in US gallons (D-V6-106; blends by D-V6-123)."""
    out = {}
    for name, gallons in fuel_gal.items():
        if name not in fuels:
            raise ValueError(f'fuel {name!r} has no emission factor, calorific value and density')
        row = fuels[name]
        mass_gg = (float(gallons)*fossil_volume_fraction(row)*litres_per_gallon
                   *float(row['density_kg_per_l']['value'])/1e6)
        energy_tj = mass_gg*float(row['net_calorific_value_tj_per_gg']['value'])
        out[name] = energy_tj*float(row['emission_factor_kg_per_tj']['value'])
    return out


def yearly_carbon_intensity(cfg: Mapping, years: Iterable[int]) -> Dict[int, dict]:
    """{year: derivation} with the factor [kgCO2/kWh], its origin and inputs, for every requested year (D-V6-106).

    A measured year is computed from its fuel and production; a year declared ``same_as`` another repeats that
    year's factor as an assumption with its reason. A requested year the file does not declare raises."""
    litres = float(cfg['litres_per_gallon']['value'])
    declared = {int(k): v for k, v in (cfg.get('years') or {}).items()}
    out: Dict[int, dict] = {}

    def measured(year: int) -> dict:
        row = declared[year]
        if row.get('origin') != 'measured':
            raise ValueError(f'{year}: only a measured year is computed from its fuel (origin {row.get("origin")!r})')
        production = float(row['production_mwh'])
        if production <= 0:
            raise ValueError(f'{year}: production must be positive')
        co2 = fuel_co2_kg(row['fuel_gal'], cfg['fuels'], litres)
        value = sum(co2.values())/(production*1000.0)
        return {'year': year, 'value': value, 'unit': 'kgCO2/kWh', 'origin': 'measured', 'formula': FORMULA,
                'decision': DECISION, 'co2_kg_by_fuel': co2, 'co2_kg': sum(co2.values()),
                'fuel_gal': dict(row['fuel_gal']), 'production_mwh': production}

    for year in years:
        year = int(year)
        if year not in declared:
            raise ValueError(f'grid emissions: year {year} is not declared ({DECISION})')
        row = declared[year]
        if 'same_as' in row:
            source = int(row['same_as'])
            if not row.get('reason'):
                raise ValueError(f'{year}: a repeated year needs its reason')
            base = measured(source)
            out[year] = {**base, 'year': year, 'origin': 'assumption', 'same_as': source, 'reason': row['reason']}
        else:
            out[year] = measured(year)
    return out


def hourly_carbon_intensity(hour_years: Iterable[int], factors: Mapping[int, dict]) -> np.ndarray:
    """Factor of each hour's year [kgCO2/kWh] (D-V6-106)."""
    years = np.asarray(list(hour_years), dtype=int)
    missing = sorted(set(years.tolist()) - set(factors))
    if missing:
        raise ValueError(f'no carbon factor for years {missing}')
    out = np.empty(len(years), dtype=float)
    for year, row in factors.items():
        out[years == year] = float(row['value'])
    return out


def config_quantities(cfg: Mapping) -> Tuple[Tuple[str, Mapping], ...]:
    """(name, entry) of every cited or assumed constant of the configuration, for the provenance (D-V6-106)."""
    rows = [('litres_per_gallon', cfg['litres_per_gallon'])]
    for fuel, row in cfg['fuels'].items():
        for key in ('emission_factor_kg_per_tj', 'net_calorific_value_tj_per_gg', 'density_kg_per_l',
                    'biogenic_volume_fraction'):
            if key in row:
                rows.append((f'{fuel}_{key}', row[key]))
    return tuple(rows)
