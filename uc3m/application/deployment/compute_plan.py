# Decisions implemented here (governance/decision_traceability.yaml):
#   D-19.6: (d) the largest team comes from the measured cost per agent; (e) the concession cost is the sum of teams
#   FR-019.11: compute plan of the concession from the per-agent cost measured in the H100 pilot attempt records
"""SPEC-019 D-19.6(d-e) and FR-019.11: compute plan of a concession, from the cost the H100 pilot measured.

Each attempt of the campaign writes its record (``learning_evidence.json``, ``uc3m/adapters/algorithms/
native_entrypoint.py``): the training wall clock summed over resumes (``train_wall_clock_s``, SPEC-015 D-M3-50),
the peak RAM of its process tree (``ram_peak_gib``, D-M3-20), the CUDA peak (``cuda_peak``) and the completed
episodes. This module turns the pilot's records into a cost per agent and per episode for each algorithm and plans
the concession:

* team hours = seconds per agent-episode x agents of the team x planned episodes;
* team memory = memory per agent x agents of the team; the largest team is the memory budget the operator declares
  (with its source) over the memory per agent, never a fixed number (D-19.6(d));
* concession cost = sum of its teams (D-19.6(e)): it grows with each team's size, not with the total of buildings.

The per-agent cost scales linearly with the team: a declared assumption (P-19-4), to be replaced by a fit once
pilots with several team sizes exist. Nothing is estimated without records: with no measured attempt the plan
fails and says why (there is no factura_v30 pilot yet).
"""
from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

DECISION = 'D-19.6'
SCALING = 'linear per agent (declared assumption P-19-4, SPEC-019)'
MEMORY_KINDS = ('vram', 'ram')
NO_RECORDS = ('FR-019.11: no attempt record of the H100 pilot was given; the compute plan uses only the cost '
              'measured per agent (SPEC-015 D-M3-50 records). Run the pilot and pass its learning_evidence.json '
              'files.')


@dataclass(frozen=True)
class AttemptCost:
    """Measured cost of one pilot attempt."""
    attempt_id: str
    algorithm: str
    agents: int
    episodes: int
    wall_s: float
    ram_gib: Optional[float]
    vram_gib: Optional[float]


@dataclass(frozen=True)
class PerAgentCost:
    """Median cost per agent of one algorithm over its usable pilot attempts."""
    algorithm: str
    attempts: Tuple[str, ...]
    seconds_per_agent_episode: float
    ram_gib_per_agent: Optional[float]
    vram_gib_per_agent: Optional[float]

    def memory_per_agent(self, kind: str) -> Optional[float]:
        return self.vram_gib_per_agent if kind == 'vram' else self.ram_gib_per_agent


@dataclass(frozen=True)
class TeamPlan:
    point: str
    agents: int
    hours: float
    memory_gib: float
    fits: bool


@dataclass(frozen=True)
class AlgorithmPlan:
    algorithm: str
    cost: PerAgentCost
    max_team_agents: int
    teams: Tuple[TeamPlan, ...]
    total_hours: float
    largest_team_memory_gib: float

    @property
    def oversized(self) -> Tuple[str, ...]:
        return tuple(t.point for t in self.teams if not t.fits)


@dataclass(frozen=True)
class ConcessionPlan:
    episodes: int
    memory_kind: str
    memory_budget_gib: float
    memory_budget_source: str
    scaling: str
    algorithms: Mapping[str, AlgorithmPlan]
    excluded: Tuple[str, ...] = field(default_factory=tuple)


def _positive(value) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number > 0 else None


def _schema_agents(record: Mapping) -> Optional[int]:
    """Agents of the attempt from the schema it trained on (``--schema-path`` of its native arguments)."""
    native = list(record.get('native_arguments') or [])
    if '--schema-path' not in native or native.index('--schema-path') + 1 >= len(native):
        return None
    path = Path(native[native.index('--schema-path') + 1])
    if not path.is_file():
        return None
    schema = json.loads(path.read_text(encoding='utf-8'))
    return sum(1 for b in (schema.get('buildings') or {}).values() if (b or {}).get('include', True)) or None


def attempt_cost(record: Mapping, *, agents: Optional[int] = None) -> AttemptCost:
    """The measured cost of one record; ValueError says which measurement is missing."""
    name = str(record.get('attempt_id') or '<attempt>')
    if record.get('exit_code') is None:
        raise ValueError(f'{name}: attempt without exit_code')
    if record.get('exit_code') != 0:
        raise ValueError(f'{name}: attempt failed (exit_code {record.get("exit_code")})')
    algorithm = str(record.get('algorithm') or '').strip()
    if not algorithm:
        raise ValueError(f'{name}: no algorithm')
    if record.get('train_wall_clock_complete') is not True:
        raise ValueError(f'{name}: training wall clock not measured in every segment (train_wall_clock_complete)')
    wall = _positive(record.get('train_wall_clock_s'))
    if wall is None:
        raise ValueError(f'{name}: no train_wall_clock_s')
    episodes = _positive(record.get('completed_episodes'))
    if episodes is None:
        raise ValueError(f'{name}: no completed episode')
    count = record.get('agents') or agents or _schema_agents(record)
    if _positive(count) is None:
        raise ValueError(f'{name}: number of agents unknown (record agents, --agents or a readable --schema-path)')
    cuda = record.get('cuda_peak') or {}
    vram = _positive(cuda.get('reserved_gib')) or _positive(cuda.get('allocated_gib'))
    return AttemptCost(name, algorithm.upper(), int(count), int(episodes), wall, _positive(record.get('ram_peak_gib')),
                       vram)


def per_agent_costs(records: Sequence[Mapping], *,
                    agents: Optional[int] = None) -> Tuple[Dict[str, PerAgentCost], Tuple[str, ...]]:
    """Median cost per agent of each algorithm, and the reasons of every record left out."""
    if not records:
        raise ValueError(NO_RECORDS)
    usable: Dict[str, List[AttemptCost]] = {}
    excluded = []
    for record in records:
        try:
            cost = attempt_cost(record, agents=agents)
        except ValueError as error:
            excluded.append(str(error))
            continue
        usable.setdefault(cost.algorithm, []).append(cost)
    if not usable:
        raise ValueError(f'{NO_RECORDS} None of the {len(records)} records is usable: {excluded}')

    def median(values):
        values = [v for v in values if v is not None]
        return statistics.median(values) if values else None

    out = {}
    for algorithm, costs in sorted(usable.items()):
        out[algorithm] = PerAgentCost(
            algorithm, tuple(c.attempt_id for c in costs),
            median([c.wall_s/(c.agents*c.episodes) for c in costs]),
            median([None if c.ram_gib is None else c.ram_gib/c.agents for c in costs]),
            median([None if c.vram_gib is None else c.vram_gib/c.agents for c in costs]))
    return out, tuple(excluded)


def concession_plan(records: Sequence[Mapping], teams: Mapping[str, int], *, episodes: int,
                    memory_budget_gib: float, memory_budget_source: str, memory_kind: str = 'vram',
                    agents: Optional[int] = None) -> ConcessionPlan:
    """FR-019.11: hours and memory of every team of the concession, per algorithm, from the pilot's records.

    ``teams`` maps each connection point to its agents (buildings), as ``partition.partition_schema`` gives them.
    ``memory_budget_gib`` is the memory of one training device, declared by the operator with its source.
    """
    if memory_kind not in MEMORY_KINDS:
        raise ValueError(f'memory_kind must be one of {MEMORY_KINDS}')
    if _positive(memory_budget_gib) is None or not str(memory_budget_source or '').strip():
        raise ValueError('the memory budget is a positive GiB value with its source')
    if _positive(episodes) is None or int(episodes) != episodes:
        raise ValueError('episodes must be a positive integer (the campaign plan of each team)')
    if not teams or any(_positive(n) is None or int(n) != n for n in teams.values()):
        raise ValueError('every team needs a positive integer number of agents')
    costs, excluded = per_agent_costs(records, agents=agents)
    plans = {}
    for algorithm, cost in costs.items():
        per_agent = cost.memory_per_agent(memory_kind)
        if per_agent is None:
            raise ValueError(f'{algorithm}: the pilot records carry no {memory_kind} peak; the largest team cannot '
                             'be derived (D-19.6(d))')
        largest = int(math.floor(float(memory_budget_gib)/per_agent))
        rows = tuple(TeamPlan(point, int(n), cost.seconds_per_agent_episode*int(n)*int(episodes)/3600.0,
                              per_agent*int(n), int(n) <= largest) for point, n in teams.items())
        plans[algorithm] = AlgorithmPlan(algorithm, cost, largest, rows, sum(r.hours for r in rows),
                                         max(r.memory_gib for r in rows))
    return ConcessionPlan(int(episodes), memory_kind, float(memory_budget_gib), str(memory_budget_source), SCALING,
                          plans, excluded)


def load_records(paths: Iterable[Path]) -> List[Mapping]:
    """Attempt records from ``learning_evidence.json`` files (unreadable files are reported, never skipped)."""
    records = []
    for path in paths:
        try:
            records.append(json.loads(Path(path).read_text(encoding='utf-8')))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f'{path}: attempt record unreadable ({error})') from error
    return records


def plan_as_dict(plan: ConcessionPlan) -> dict:
    return {'decision': 'SPEC-019 D-19.6(d-e), FR-019.11', 'episodes': plan.episodes,
            'memory_kind': plan.memory_kind, 'memory_budget_gib': plan.memory_budget_gib,
            'memory_budget_source': plan.memory_budget_source, 'scaling': plan.scaling,
            'excluded_records': list(plan.excluded),
            'algorithms': {a: {'attempts': list(p.cost.attempts),
                               'seconds_per_agent_episode': p.cost.seconds_per_agent_episode,
                               'ram_gib_per_agent': p.cost.ram_gib_per_agent,
                               'vram_gib_per_agent': p.cost.vram_gib_per_agent,
                               'max_team_agents': p.max_team_agents, 'total_hours': p.total_hours,
                               'oversized_teams': list(p.oversized),
                               'teams': [{'connection_point': t.point, 'agents': t.agents, 'hours': t.hours,
                                          'memory_gib': t.memory_gib, 'fits': t.fits} for t in p.teams]}
                           for a, p in plan.algorithms.items()}}
