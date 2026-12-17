#!/usr/bin/env python3
"""SPEC-016 D-V6-102 (owner 2026-12-05): the Dec-POMDP tuple, universal and instantiated for the active campaign.

The tuple M = <I, S, {A_i}, T, R, {O_i}, Omega, gamma, H, b0> is written once as a universal model (what each element
is in CityLearn v3 for any schema) and then instantiated for every agent of the active dataset, reading everything from
the code on the training path (normalized observations, recorded tariff, train-frozen bounds): observation names by
block, actions, dimensions, critic state, reward terms with their weights per scenario and the penalties. Nothing is
typed by hand, so the document can be regenerated after any change and compared with the code.

    python tools/thesis/dec_pomdp_tuple.py            # writes docs/architecture/tupla_dec_pomdp.{md,json}
    python tools/thesis/dec_pomdp_tuple.py --check    # fails if the written JSON differs from the code
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
OUT_MD = REPO/'docs/architecture/tupla_dec_pomdp.md'
OUT_JSON = REPO/'docs/architecture/tupla_dec_pomdp.json'
CATALOG = REPO/'configs/scenarios_recorded.yaml'
SCENARIOS = ('E1', 'E2', 'E3')

CALENDAR = ('month', 'day_type', 'hour')
WEATHER = ('outdoor_dry_bulb_temperature', 'outdoor_relative_humidity', 'diffuse_solar_irradiance',
           'direct_solar_irradiance')
EXOGENOUS = ('carbon_intensity', 'electricity_pricing')


def _block(name: str) -> str:
    """Block of an observation name (the layout of CityLearnDecPOMDPEnv.observation_names)."""
    base = name[:-4] if name.endswith(('_cos', '_sin')) else name
    if base in CALENDAR:
        return 'calendario'
    if base in WEATHER or base.startswith(('outdoor_', 'diffuse_', 'direct_')):
        return 'meteorologia'
    if base in EXOGENOUS:
        return 'senal_exogena'
    if base == 'ev_direct_co2_credit':         # SPEC-016 D-V6-125: pending direct CO2 credit of the reward
        return 'credito_co2_directo'
    if base.startswith('ev_socket_'):          # SPEC-016 D-V6-111: each controlled socket
        return 'vehiculos_por_toma'
    if base.startswith('ev_'):
        return 'vehiculos_por_clase'
    if base == 'episode_remaining_fraction':  # SPEC-016 D-V6-112: remaining time of the episode
        return 'tiempo_restante'
    if base.startswith('grid_'):
        return 'red_publica'
    if base == 'bill_demand_charge_debt':
        return 'deuda_cargo_potencia'
    if base.startswith('bill_'):
        return 'factura'
    return 'edificio'


def measure() -> dict:
    from citylearn.dec_pomdp import CityLearnDecPOMDPEnv
    from citylearn.v3.environment import make_citylearn_v3_env
    from citylearn.v3.reward import (CITYLEARN_V3_REWARD_PROFILE_VERSION, CITYLEARN_V3_REWARD_TERMS,
                                     CityLearnV3MADRLRewardFunction)
    from uc3m.adapters.citylearn.fresh_observations import frozen_observation_limits, load_normalizer
    from uc3m.adapters.citylearn.tariff import recorded_tariff

    campaign = yaml.safe_load((REPO/'configs/experiments/iquitos.yaml').read_text(encoding='utf-8'))
    root = REPO/campaign['dataset_root']
    schema_path = root/'splits/train_2023/schema.json'
    schema = json.loads(schema_path.read_text(encoding='utf-8'))
    spec = load_normalizer(root/'normalizer.json')
    with recorded_tariff(CATALOG, 'E1'), frozen_observation_limits(spec):
        env = make_citylearn_v3_env(schema_path=schema_path, scenario='E1', seed=0, normalize_observations=True)
        try:
            core = env.env
            while not hasattr(core, 'buildings'):
                core = core.env
            dec = env
            while not isinstance(dec, CityLearnDecPOMDPEnv):
                dec = dec.env
            agents = []
            for agent, building, actions in zip(env.possible_agents, core.buildings, core.action_names):
                names = list(env.observation_names(agent))
                blocks = {}
                for name in names:
                    blocks.setdefault(_block(name), []).append(name)
                space = env.observation_space(agent)
                declared = schema['buildings'][building.name]
                chargers = [c.charger_id for c in building.electric_vehicle_chargers or []]
                agents.append({
                    'agent': agent, 'building': building.name, 'name': declared.get('name'),
                    'vehicle_classes': sorted({n.split('_')[1] for n in names
                                               if _block(n) == 'vehiculos_por_clase'}),
                    'chargers': len(chargers),
                    # own values of the building (calendar, weather, exogenous signals, its devices)
                    'own_values': sum(len(blocks.get(k, ())) for k in ('calendario', 'meteorologia', 'senal_exogena',
                                                                       'edificio')), 'd_o': int(space.shape[0]), 'd_a': int(env.action_space(agent).shape[0]),
                    'actions': list(actions), 'observation_blocks': {k: len(v) for k, v in blocks.items()},
                    'observations': names,
                    'observation_bounds': [float(min(space.low)), float(max(space.high))],
                })
            state = env.state()
            critic_extra = list(getattr(dec, 'CRITIC_EXTRA_NAMES', ()))
            gamma_grid = sorted({float(g) for g in _gammas()})
            horizon = int(core.time_steps)
        finally:
            env.close()
    rewards = {}
    for scenario in SCENARIOS:
        reward = CityLearnV3MADRLRewardFunction({'central_agent': False, 'seconds_per_time_step': 3600},
                                                algorithm='MATD3', scenario=scenario)
        p = reward.profile
        rewards[scenario] = {'axis_weights': {k: float(v) for k, v in reward.axis_weights.items()}}
    p = CityLearnV3MADRLRewardFunction({'central_agent': False, 'seconds_per_time_step': 3600},
                                       algorithm='MATD3', scenario='E1').profile
    terms = {name: {'axis': axis, 'kpi': kpi, 'status': status,
                    'subweight': float({**p['flex_subweights'], **p['carbon_subweights'],
                                        **p['cost_subweights']}.get(name, 0.0))}
             for name, (axis, kpi, _source, status) in CITYLEARN_V3_REWARD_TERMS.items()}
    penalties = {'ev_service_and_violation': float(p['ev_weight']), 'bess_cycling': float(p['bess_cycle_weight']),
                 'thermal_comfort': float(p['comfort_weight'])}
    return {
        'dataset_root': campaign['dataset_root'], 'split': 'train_2023', 'schema_sha256': _sha(schema_path),
        'normalized_observations': True, 'reward_profile': CITYLEARN_V3_REWARD_PROFILE_VERSION,
        'reward_aggregation': 'team_mean', 'agents': agents,
        'sum_d_o': sum(a['d_o'] for a in agents), 'sum_d_a': sum(a['d_a'] for a in agents),
        'critic_state_dim': int(state.shape[0]), 'critic_extra': critic_extra,
        'reward_terms': terms, 'penalties': penalties, 'term_bound': float(p['term_bound']),
        'peak_billing_spread_c': float(p['peak_billing_spread_c']),
        # SPEC-016 D-V6-103: connection-point limits fitted from the design-year bills, frozen in normalizer.json
        # SPEC-016 D-V6-135: the export limit is None (no limit, the site exports all its surplus); it stays None
        'grid_connection': {k: None if v is None else round(float(v), 1)
                            for k, v in (spec.v3_references.get('grid_connection') or {}).items()},
        'uncontrolled_mean_excess_kw': round(float((spec.v3_references.get('flex_terms') or {}).get('dso_excess') or 0.0), 1),
        'scenarios': rewards, 'gamma_grid': gamma_grid, 'horizon_steps': horizon,
    }


def _gammas():
    native = yaml.safe_load((REPO/'configs/algorithms/native.yaml').read_text(encoding='utf-8')) or {}
    found = []

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == 'gamma':
                    found.extend(v if isinstance(v, list) else [v])
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(native)
    return [g for g in found if isinstance(g, (int, float))] or [0.99]


def _sha(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


def render(t: dict) -> str:
    a = t['agents']
    dos = sorted({x['d_o'] for x in a})
    das = sorted({x['d_a'] for x in a})
    first = a[0]
    lines = [
        '# Tupla Dec-POMDP de CityLearn v3: modelo universal e instancia de la campaña',
        '',
        '> Generado por `tools/thesis/dec_pomdp_tuple.py` (SPEC-016 D-V6-102); no editar a mano. '
        f'Dataset `{t["dataset_root"]}`, split `{t["split"]}`, sha256 del schema `{t["schema_sha256"][:12]}…`, '
        'observaciones normalizadas, tarifa registrada y cotas de train (la ruta del entrenamiento).',
        '',
        '## 1. Modelo universal',
        '',
        'CityLearn v2 (Nweye et al., 2024) simula los edificios y su física, pero no define un juego multiagente: '
        'cada edificio es una caja de observaciones y acciones sin recompensa cooperativa ni estado del crítico. '
        'La capa v3 (`CityLearn/citylearn/dec_pomdp.py` y `citylearn/v3/`) añade ese juego para cualquier schema de CityLearn v2:',
        '',
        '$$\\mathcal{M}=\\langle\\mathcal{I},\\mathcal{S},\\{\\mathcal{A}_i\\},\\mathcal{T},R,\\{\\mathcal{O}_i\\},'
        '\\Omega,\\gamma,H,b_0\\rangle$$',
        '',
        '| Elemento | Definición universal (cualquier schema) | Código |',
        '|---|---|---|',
        '| \\(\\mathcal{I}\\) | Un agente por edificio del schema | `CityLearnDecPOMDPEnv.possible_agents` |',
        '| \\(\\mathcal{S}\\) | Estado físico de CityLearn v2 y de la capa v3 (SOC, VE, 5R1C, factura, acumuladores del día) | simulador; el crítico recibe `state()` |',
        '| \\(\\mathcal{A}_i\\) | BESS, aire acondicionado y una acción por toma de VE del edificio, cada canal en una rejilla de 5 niveles | `v3/action_grid.py` |',
        '| \\(\\mathcal{T}\\) | Física horaria de v2 y v3 con exógenos leídos del dataset | `citylearn.py`, `v3/` |',
        '| \\(R\\) | Recompensa multiobjetivo de tres ejes (flexibilidad, CO₂, costo) más penalidades; pago común `team_mean` | `v3/reward.py` |',
        '| \\(\\mathcal{O}_i\\) | Bloques: calendario, meteorología, edificio, señales exógenas, VE por clase, VE por toma, red pública, factura, deuda, crédito de CO₂ directo (D-V6-125), tiempo restante | `CityLearnDecPOMDPEnv.observation_names` |',
        '| \\(\\Omega\\) | Determinista: \\(o_i\\) es función del estado; sin predicciones en los splits | `uc3m/application/dataset/splits.py` |',
        '| \\(\\gamma\\) | Rejilla de la HPO | `configs/algorithms/native.yaml` |',
        '| \\(H\\) | Un split anual horario; su fin es un límite de tiempo | `episode_time_steps` |',
        '| \\(b_0\\) | `reset` del schema del split con su semilla | `make_citylearn_v3_env` |',
        '',
        'Dimensiones universales: \\(d_{o_i}=b_i+7c_i+4s_i+|G|+|F|+2+k\\), con \\(b_i\\) los valores propios del edificio '
        '(21 normalizados, porque mes, tipo de día y hora pasan a seno y coseno, más el SOC del tanque de ACS donde lo hay, D-V6-108), '
        '\\(c_i\\) las clases de vehículo del edificio, \\(s_i\\) sus tomas (conectado, SOC, energía pendiente y horas a la salida '
        'de cada una, D-V6-111), \\(|G|\\) los campos de la red pública, \\(|F|\\) los de la factura, 2 la deuda del cargo por '
        'potencia y el tiempo restante del episodio (D-V6-112), y \\(k=1\\) el crédito pendiente del CO₂ directo cuando el '
        'término directo se aplica en el sitio (D-V6-125); \\(d_{a_i}=2+n_i^{\\mathrm{ch}}+h_i\\), con \\(h_i=1\\) si el '
        'edificio tiene tanque de ACS; \\(d_{s^{\\mathrm c}}=\\sum_i d_{o_i}+|E|\\), con \\(E\\) los acumuladores solo del crítico.',
        '',
        '## 2. Instancia para los agentes del sitio',
        '',
        f'\\(N={len(a)}\\), \\(d_{{o_i}}\\in\\{{{", ".join(map(str, dos))}\\}}\\), \\(\\sum_i d_{{o_i}}={t["sum_d_o"]}\\), '
        f'\\(d_{{a_i}}\\in\\{{{", ".join(map(str, das))}\\}}\\), \\(\\sum_i d_{{a_i}}={t["sum_d_a"]}\\), '
        f'\\(d_{{s^{{\\mathrm c}}}}={t["critic_state_dim"]}\\) (más {len(t["critic_extra"])} valores solo del crítico: '
        f'{", ".join("`%s`" % n for n in t["critic_extra"])}). \\(H={t["horizon_steps"]}\\) pasos, '
        f'\\(\\gamma\\in\\{{{", ".join(str(g) for g in t["gamma_grid"])}\\}}\\).',
        '',
        '| Agente | Nombre | Clases VE | Tomas | \\(d_{o_i}\\) | \\(d_{a_i}\\) | Bloques de \\(o_i\\) |',
        '|---|---|---|---:|---:|---:|---|',
    ]
    for x in a:
        blocks = ', '.join(f'{k} {v}' for k, v in x['observation_blocks'].items())
        lines.append(f'| {x["agent"]} | {x["name"]} | {", ".join(x["vehicle_classes"])} | {x["chargers"]} | '
                     f'{x["d_o"]} | {x["d_a"]} | {blocks} |')
    lines += [
        '',
        f'Observaciones de {first["agent"]} en orden ({first["d_o"]}, normalizadas en '
        f'[{first["observation_bounds"][0]:g}, {first["observation_bounds"][1]:g}]): '
        + ', '.join(f'`{n}`' for n in first['observations']) + '.',
        '',
        f'Acciones de {first["agent"]}: ' + ', '.join(f'`{n}`' for n in first['actions']) + '.',
        '',
        '## 3. Recompensa y penalidades',
        '',
        f'Perfil `{t["reward_profile"]}`, agregación `{t["reward_aggregation"]}` (los 14 agentes reciben la media), '
        f'cota de término {t["term_bound"]:g}, reparto del cargo por potencia c = {t["peak_billing_spread_c"]:g}.',
        '',
        '| Escenario | Flexibilidad | CO₂ | Costo |',
        '|---|---:|---:|---:|',
    ]
    for s, r in t['scenarios'].items():
        w = r['axis_weights']
        lines.append(f'| {s} | {w.get("flex", 0):g} | {w.get("carbon", 0):g} | {w.get("cost", 0):g} |')
    lines += ['', '| Término | Eje | KPI | Estado | Subpeso |', '|---|---|---|---|---:|']
    for name, x in t['reward_terms'].items():
        lines.append(f'| `{name}` | {x["axis"]} | `{x["kpi"]}` | {x["status"]} | {x["subweight"]:g} |')
    lines += ['', 'Penalidades, fuera de los ejes ponderados:', '',
              '| Penalidad | Peso |', '|---|---:|']
    for name, w in t['penalties'].items():
        lines.append(f'| {name} | {w:g} |')
    g = t['grid_connection']
    lines += ['', '## 4. Punto de conexión con la red pública', '',
              (f'Límite de importación {g.get("import_kw")} kW (suma de la máxima demanda facturada de 2023 de los '
               '14 edificios, SPEC-016 D-V6-103). La exportación no tiene límite: el sitio forma parte de la '
               'distribuidora y exporta todo el excedente (SPEC-016 D-V6-135, propietario 2026-12-15). Sin control, '
               f'el exceso medio sobre el límite de importación es {t["uncontrolled_mean_excess_kw"]} kW. El límite es '
               'una señal de la recompensa (`dso_excess`) y una observación (`grid_import_headroom`); no recorta '
               'nada: el excedente FV se guarda en el BESS, carga los VE y el resto se exporta completo a la red '
               'pública.') if g else
              'Sin límites del punto de conexión: `dso_excess` no aplica y sus márgenes quedan en la cota.', '']
    return '\n'.join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args(argv)
    tuple_ = measure()
    text = json.dumps(tuple_, indent=1, ensure_ascii=False) + '\n'
    if args.check:
        same = OUT_JSON.exists() and OUT_JSON.read_text(encoding='utf-8') == text
        print('tuple matches the code' if same else 'tuple differs from the code: regenerate')
        return 0 if same else 1
    OUT_JSON.write_text(text, encoding='utf-8')
    from tools.figures.justify_markdown import justify   # the prose of the architecture documents is justified
    OUT_MD.write_text(justify(render(tuple_)), encoding='utf-8')
    print(f'{OUT_MD.relative_to(REPO)}: N={len(tuple_["agents"])}, sum d_o={tuple_["sum_d_o"]}, '
          f'sum d_a={tuple_["sum_d_a"]}, d_s={tuple_["critic_state_dim"]}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
