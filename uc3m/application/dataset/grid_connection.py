"""SPEC-016 D-V6-103 (owner 2026-12-05): limit of the site's connection point with the public grid, from the bills.

Owner decisions of 2026-12-05: «aprender los límites» (the agents observe their headroom to the connection-point limits
and the reward's dso_excess term is active), «máxima demanda de 2023» (import limit = sum over the site's buildings of
the maximum demand measured in the design-year bills) and export limit equal to the import limit, declared as an
assumption; SPEC-016 D-V6-135 (owner 2026-12-15) withdrew that export limit: the site is part of the distributor and
exports without a cap (D-V6-131), so only the import limit is returned. Nothing is curtailed (owner: «nada se debe perder; se almacena, se cargan los VE y lo restante se exporta
a la red pública»): the limit is a learning signal of the reward, the simulator exports every surplus kWh.

Universal: any site whose bills carry monthly energy and load factor. The maximum demand of a month is
E / (LF x hours of the month) (load factor = mean demand / maximum demand), over the measured months the dataset
builder also uses (``build_fresh_campaign_dataset.bill_months``: load factor in (0, 1], no excluded flag).
"""
from __future__ import annotations

import calendar
import json
from pathlib import Path
from typing import Mapping

from uc3m.application.dataset import construction as cn

DESIGN_YEAR = 2023


def building_max_demand_kw(records, year: int = DESIGN_YEAR) -> Mapping[str, object]:
    """Maximum demand of one building's bills in ``year`` and the months it comes from."""
    from uc3m.application.dataset import peak_contrast as pc
    months = {}
    for r in records:
        if (r.year == year and r.provenance == 'measured' and r.load_factor and 0 < r.load_factor <= 1
                and not any(f in r.flags for f in pc.EXCLUDED_FLAGS)):
            hours = calendar.monthrange(r.year, r.month)[1] * 24
            months[r.month] = r.energy_kwh / (r.load_factor * hours)
    if not months:
        return {'max_demand_kw': None, 'months': 0}
    month = max(months, key=months.get)
    return {'max_demand_kw': float(months[month]), 'month': int(month), 'months': len(months)}


def connection_limits(campaign_root: Path, year: int = DESIGN_YEAR) -> Mapping[str, object]:
    """Import limit of the connection point (kW) with the per-building maximum demand that sums to it; no export limit
    (SPEC-016 D-V6-135)."""
    root = Path(campaign_root)
    id_map = json.loads((root/'audit/building_id_map.json').read_text(encoding='utf-8'))['map']
    buildings = {}
    for name, original in id_map.items():
        number = int(str(original).rsplit('_', 1)[1])   # Building_k -> k (D-V6-118)
        records = cn.parse_billing_csv(root/'raw/buildingcsv'/f'Building_{number}.csv', number,
                                       scale_tou_to_printed_total=True)
        # the partial-month rule of the dataset builder (load factor under half the year's median)
        records = list(cn._flag_partial_months({(r.building_id, r.year, r.month): r for r in records}).values())
        buildings[name] = {'original_id': original, **building_max_demand_kw(records, year)}
    missing = [n for n, row in buildings.items() if row['max_demand_kw'] is None]
    if missing:
        raise ValueError(f'no measured {year} bill with a load factor for {missing}')
    total = float(sum(row['max_demand_kw'] for row in buildings.values()))
    # SPEC-016 D-V6-135 (owner 2026-12-15): no export limit. The site is part of the distributor and exports every
    # surplus kWh without a cap (D-V6-131, DS 031-2026-EM art. 7 does not apply); the 2026-12-05 export limit equal
    # to the import one was a declared assumption without a source and is withdrawn from the reward and the
    # observation. The import limit stays (the billed maximum demand).
    return {'import_kw': total, 'export_kw': None, 'year': year,
            'rule': 'sum of the maximum demand E/(LF x hours) of the measured bills of the design year',
            'export_rule': ('no export limit: the site is part of the distributor and exports without a cap '
                            '(owner 2026-12-15, SPEC-016 D-V6-135; replaces the 2026-12-05 assumption)'),
            'decision': 'SPEC-016 D-V6-103', 'buildings': buildings}
