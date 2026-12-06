"""Stochastic charging by a FIFO queue per vehicle class, in CityLearn's charger format (SPEC-016).

Decisions implemented here (governance/decision_traceability.yaml):
  D-V6-84: a vehicle plugs in only at or below its driver's charge level at start of charge (cited distribution)
  D-V6-86: a random number of EVs comes each open day (Poisson around the planned EVs, from a pool of vehicles); the
           sockets are sized for the design day (95th percentile of the vehicles connected at the same time)
  D-V6-87: analytic sockets with the demand factor, ceil(daily energy by SOC / (power x open hours x FC))
  D-V6-88: charging in turns: the analytic sockets are installed (one socket charges several EVs a day by their SOC;
           arrivals that come together wait in the queue), in dual-socket units within the PC points; the design day
           of D-V6-86 is reported only
  D-V6-90: the sessions drawn and the drivers' thresholds are exposed (``BuildingCharging.sessions`` and
           ``plug_thresholds``) for the arrivals table of the online queue in CityLearn; the FIFO of this module
           stays the builder's offline estimate (nominal charging) of the service and of the socket sizing

- Presence (D-V6-39, amended by D-V6-76): each vehicle comes on every open day of the building's own schedule and
  on no closed day. Arrival hour (D-V6-29): random within its window (first hours after opening; mototaxi stops in
  the open hours). D-V6-60: a holiday closes the building unless its schedule opens on holidays.
- Daily km (D-V6-40, P-V6-21): lognormal around the class mean, truncated to the autonomy; the energy of the
  trip lowers the SOC carried from the last departure (D-V6-31), so the arrival SOC varies by vehicle and day.
- Queue (D-V6-27): vehicles of a class wait in arrival order (FIFO) for a socket of their class. A socket
  rests ``gap_h`` hours between sessions, so CityLearn sees each departure and the next arrival.
- Charging time (D-V6-31): what the battery needs at connection, (1 - SOC) x battery / (power x efficiency),
  in whole hours and cut at the departure. Motos and mototaxis release the socket when full; a bidirectional
  pickup stays connected until it leaves (D-V6-42), available for V2B through V2L.
- Sockets (D-V6-88, which replaces the design day of D-V6-86 and the serve-every-session sizing of D-V6-37/43): per
  class, the analytic formula of D-V6-87, ceil(daily energy by SOC / (socket power x open hours x FC)), in dual-socket
  units and within the PC of the pilot; vehicles that arrive together wait their turn (FIFO). The design day (the 95th
  percentile of the most vehicles connected at the same time) is only reported. ``required_chargers`` stays as the
  serve-everyone reference.
- Load factor (D-V6-27 (5)): delivered energy / (sockets x power x hours).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date
from typing import Mapping, Optional, Sequence

import numpy as np

CHARGER_COLUMNS = ('electric_vehicle_charger_state', 'electric_vehicle_id', 'electric_vehicle_departure_time',
                   'electric_vehicle_required_soc_departure', 'electric_vehicle_estimated_arrival_time',
                   'electric_vehicle_estimated_soc_arrival')
TRIP_COLUMN = 'electric_vehicle_trip_kwh'   # D-V6-41: trip energy before each connection, read by the v3 layer
CONNECTED, INCOMING, AWAY = 1, 2, 3
PLUG_RESERVE_SOC = 0.10     # D-V6-84: last charge-level warning of the field-trial car (Franke & Krems 2013, 2.1)


@dataclass(frozen=True)
class VehicleClass:
    name: str
    battery_kwh: float
    charge_kw: float
    session_kwh: float                 # mean energy of one session's trip
    efficiency: float = 1.0            # charger x battery efficiency: share of the power that reaches the battery
    stays_connected: bool = False      # bidirectional pickups keep the socket until departure (D-V6-42)

    @property
    def battery_power_kw(self) -> float:
        return self.charge_kw*self.efficiency

    def charging_hours(self, arrival_soc: float) -> int:
        return max(1, math.ceil((1.0 - arrival_soc)*self.battery_kwh/self.battery_power_kw - 1e-9))

    @property
    def arrival_soc(self) -> float:
        soc = 1.0 - self.session_kwh/self.battery_kwh
        if not 0.0 <= soc < 1.0:
            raise ValueError(f'{self.name}: session energy {self.session_kwh} kWh does not fit the battery')
        return soc


@dataclass(frozen=True)
class Session:
    vehicle: int
    arrival: int                       # absolute hour index
    departure: int                     # absolute hour index, exclusive
    trip_kwh: Optional[float] = None   # energy of the trip before this session; None = class mean


@dataclass(frozen=True)
class Assignment:
    vehicle: int
    charger: int
    arrival: int
    connect: int
    disconnect: int                    # exclusive
    arrival_soc: float = 0.0
    departure_soc: float = 0.0
    trip_kwh: float = 0.0
    full_at: int = 0                   # exclusive hour when the battery is full (<= disconnect)


@dataclass
class QueueResult:
    assignments: list = field(default_factory=list)
    unserved: list = field(default_factory=list)
    waiting_hours: list = field(default_factory=list)
    depleted: int = 0                  # trips that needed more energy than the battery held on departure
    skipped: int = 0                   # D-V6-84: stays parked without plugging in (SOC above the driver's threshold)


def plug_in_thresholds(rng: np.random.Generator, vehicles: int, rule: Mapping) -> list:
    """D-V6-84: each driver's charge level at start of charge, drawn once per vehicle from the cited distribution
    (``plug_in`` of ev_v6.yaml: bins in % SOC and their user counts), uniform inside the drawn bin."""
    bins, counts = rule['bins_pct'], np.asarray(rule['users'], dtype=float)
    if len(bins) != len(counts) or counts.sum() <= 0:
        raise ValueError('plug_in: one user count per SOC bin is required')
    picks = rng.choice(len(bins), size=vehicles, p=counts/counts.sum())
    return [float(rng.uniform(bins[k][0], bins[k][1]))/100.0 for k in picks]


def poisson_pool(mean: float, quantile: float) -> int:
    """D-V6-86: the vehicles a class can bring on its busiest day, the ``quantile`` of Poisson(``mean``)."""
    if mean <= 0:
        return 0
    k, term = 0, math.exp(-mean)
    cdf = term
    while cdf < quantile:
        k += 1
        term *= mean/k
        cdf += term
    return k


def draw_daily_km(rng: np.random.Generator, *, mean_km: float, sigma_ln: float, max_km: float, size) -> np.ndarray:
    """Lognormal daily km with the given mean (mu = ln(mean) - sigma^2/2), truncated to the autonomy."""
    mu = math.log(mean_km) - sigma_ln**2/2
    return np.minimum(rng.lognormal(mu, sigma_ln, size=size), max_km)


def class_sessions(vehicle_class: VehicleClass, *, vehicles: int, operation, rule: Mapping,
                   days: Sequence[date], rng: np.random.Generator, holidays=frozenset(), km: Optional[Mapping] = None,
                   kwh_per_km: Optional[float] = None, mean_km: Optional[float] = None,
                   max_km: Optional[float] = None, daily_mean: Optional[float] = None) -> list:
    """Sessions of every vehicle of a class under the building's own schedule (SPEC-016 D-V6-76).

    A vehicle comes on every open day of ``operation`` (uc3m.application.dataset.operation.OperatingSchedule) and
    never on a closed one (a holiday closes the building unless ``holidays_open``). Arrival (D-V6-29): random in the
    first ``window_h`` hours after the opening, departure at the closing (the next day for an overnight schedule);
    a mototaxi stop happens only in the open hours of its window and leaves at its end or at the closing.

    D-V6-86: with ``daily_mean`` the ``vehicles`` are a pool; each open day min(Poisson(daily_mean), vehicles) of
    them, drawn at random, come to the building, so the number of EVs varies by day and the agent cannot know it.
    """
    from uc3m.application.dataset.operation import is_open
    if rule['kind'] not in ('opening', 'stops'):
        raise ValueError(f"{vehicle_class.name}: unknown arrival rule {rule['kind']!r}")
    stops = rule['stops'] if rule['kind'] == 'stops' else None
    opening = int(operation.open_h)
    closing = int(operation.close_h) if int(operation.close_h) > opening else int(operation.close_h) + 24
    open_hours = operation.hours()
    holidays = frozenset(holidays)
    sessions = []
    for d, day in enumerate(days):
        base = 24*d
        if not is_open(operation, day.weekday(), opening, day in holidays, day):     # D-V6-79 closed periods
            continue
        windows = []
        if stops is not None:
            for start, end in stops:
                hours = [h for h in range(int(start), int(end)) if h in open_hours]
                if hours:
                    windows.append((hours, int(end)))
        present = range(vehicles)
        if daily_mean is not None:
            count = min(int(rng.poisson(daily_mean)), vehicles)
            present = sorted(int(v) for v in rng.choice(vehicles, size=count, replace=False))
        for vehicle in present:
            if stops is not None and not windows:
                continue
            # each declared stop carries its share of the daily distance (as session_kwh of the class), whether or
            # not the building is open at that stop: a stop outside the open hours is made elsewhere (D-V6-76)
            trips = len(stops) if stops is not None else 1
            trip = None
            if km is not None:
                daily = float(draw_daily_km(rng, mean_km=mean_km, sigma_ln=float(km['sigma_ln']['value']),
                                            max_km=max_km, size=1)[0])
                trip = daily*kwh_per_km/trips
            if stops is None:
                window = max(1, min(int(rule['window_h']), closing - opening))
                sessions.append(Session(vehicle, base + opening + int(rng.integers(window)), base + closing, trip))
            else:
                for hours, end in windows:
                    arrival = hours[int(rng.integers(len(hours)))]
                    departure = arrival + 1
                    while departure < end and departure in open_hours:
                        departure += 1
                    sessions.append(Session(vehicle, base + arrival, base + departure, trip))
    return sessions


def fifo_queue(sessions: Sequence[Session], *, chargers: int, vehicle_class: VehicleClass,
               gap_h: int = 0, plug_thresholds: Optional[Sequence[float]] = None) -> QueueResult:
    """FIFO queue: each session, in arrival order, takes the socket that frees first (after ``gap_h`` rest).

    SPEC-016 D-V6-72: the rest also binds the vehicle. A vehicle connects no earlier than ``gap_h`` hours after
    its own last disconnection, on any socket of the building, so CityLearn sees it leave (1 -> other) and makes
    the trip of the next connection. Before, only the socket it left rested: in a 24 h building a pickup that stays
    until closing (24:00) and comes back at 00:00 was moved to another free socket in the same hour, and the
    runtime dropped its trip (iquitos_v6_trial14: 1089 of 153 126 connections, Building_6, Building_8 and Building_13, 11.6 MWh).

    SPEC-016 D-V6-84: with ``plug_thresholds`` (one per vehicle) a vehicle plugs in only when it arrives at or below
    its driver's charge level at start of charge, or when it could not make the next mean trip without charging;
    otherwise it stays parked without a socket. The trips made since its last connection add up to the trip energy
    of its next connection (the v3 layer lowers the SOC by it, D-V6-41). Without thresholds every session plugs in.
    """
    result = QueueResult()
    vehicle_class.arrival_soc                                   # validates that a mean trip fits the battery
    left_with = {}                                              # SOC of each vehicle at its last departure
    pending = {}                                                # D-V6-84: trip energy since the last connection
    free_at = [0]*chargers
    vehicle_free_at = {}                                        # D-V6-72: hour each vehicle may connect again
    for session in sorted(sessions, key=lambda s: (s.arrival, s.vehicle)):
        trip = vehicle_class.session_kwh if session.trip_kwh is None else session.trip_kwh
        remaining = left_with.get(session.vehicle, 1.0) - trip/vehicle_class.battery_kwh
        if remaining < -1e-12:
            result.depleted += 1
        soc_in = max(0.0, remaining)
        trip = pending.pop(session.vehicle, 0.0) + trip
        if plug_thresholds is not None:
            # the next mean trip must leave at least the last warning level of the car (10 % SOC, Franke & Krems
            # 2013 section 2.1), which also absorbs the spread of the drawn daily km
            next_trip_fits = soc_in - vehicle_class.session_kwh/vehicle_class.battery_kwh >= PLUG_RESERVE_SOC
            if soc_in > plug_thresholds[session.vehicle] and next_trip_fits:
                result.skipped += 1
                left_with[session.vehicle] = soc_in
                pending[session.vehicle] = trip
                continue
        earliest = max(session.arrival, vehicle_free_at.get(session.vehicle, 0))
        charger = min(range(chargers), key=lambda c: (max(free_at[c], earliest), c)) if chargers > 0 else None
        connect = max(free_at[charger], earliest) if charger is not None else session.departure
        if connect >= session.departure:
            result.unserved.append(session)
            left_with[session.vehicle] = soc_in
            if plug_thresholds is not None:                     # D-V6-84: its trips count at the next connection
                pending[session.vehicle] = trip
            continue
        full_at = min(connect + vehicle_class.charging_hours(soc_in), session.departure)
        disconnect = session.departure if vehicle_class.stays_connected else full_at
        soc_out = min(1.0, soc_in + vehicle_class.battery_power_kw*(full_at - connect)/vehicle_class.battery_kwh)
        free_at[charger] = disconnect + gap_h
        vehicle_free_at[session.vehicle] = disconnect + gap_h
        left_with[session.vehicle] = soc_out
        result.assignments.append(Assignment(session.vehicle, charger, session.arrival, connect, disconnect,
                                             soc_in, soc_out, trip, full_at))
        result.waiting_hours.append(connect - session.arrival)
    return result


def serves_everyone(result: QueueResult) -> bool:
    """D-V6-37: no session without a socket, no trip without energy and every served session leaves full."""
    return (not result.unserved and result.depleted == 0
            and all(a.departure_soc >= 1.0 - 1e-9 for a in result.assignments))


def required_chargers(sessions: Sequence[Session], vehicle_class: VehicleClass, *, gap_h: int = 0,
                      plug_thresholds: Optional[Sequence[float]] = None) -> int:
    """D-V6-37: the fewest sockets of a class with which the FIFO queue serves every session of the horizon
    (D-V6-84: every session that plugs in)."""
    if not sessions:
        return 0
    vehicles = len({s.vehicle for s in sessions})
    for n in range(1, vehicles + 1):
        if serves_everyone(fifo_queue(sessions, chargers=n, vehicle_class=vehicle_class, gap_h=gap_h,
                                      plug_thresholds=plug_thresholds)):
            return n
    return vehicles                                             # one per vehicle: every vehicle has its own socket


def design_day(sessions: Sequence[Session], vehicle_class: VehicleClass, *, days: int, gap_h: int = 0,
               plug_thresholds: Optional[Sequence[float]] = None) -> tuple:
    """D-V6-86 and D-V6-87: with a socket for every arrival that plugs in, (the most vehicles connected at the same
    time on each day with a connection, the mean grid energy those days ask by their arrival SOC [kWh/day])."""
    if not sessions:
        return [], 0.0
    pool = len({s.vehicle for s in sessions})
    result = fifo_queue(sessions, chargers=pool, vehicle_class=vehicle_class, gap_h=gap_h,
                        plug_thresholds=plug_thresholds)
    daily = _daily_maxima(result, days, gap_h)
    return daily, (delivered_kwh(result, vehicle_class)/len(daily) if daily else 0.0)


def design_day_sockets(sessions: Sequence[Session], vehicle_class: VehicleClass, *, days: int, gap_h: int = 0,
                       plug_thresholds: Optional[Sequence[float]] = None) -> list:
    """D-V6-86: for each day, the most vehicles connected at the same time when every arrival that plugs in finds
    a socket (a socket stays busy ``gap_h`` hours after a departure); days without a connection are left out."""
    return design_day(sessions, vehicle_class, days=days, gap_h=gap_h, plug_thresholds=plug_thresholds)[0]


def analytic_sockets(daily_kwh: float, *, charge_kw: float, open_hours: int, demand_factor: float) -> int:
    """D-V6-87: ceil(daily energy / (socket power x open hours x FC)), the sockets that deliver the mean daily energy
    the arrivals ask by their SOC within the open hours when only FC of the installed power is available."""
    if daily_kwh <= 0:
        return 0
    if charge_kw <= 0 or open_hours <= 0 or not 0 < demand_factor <= 1:
        raise ValueError('analytic sockets need positive power, open hours and 0 < FC <= 1')
    return int(math.ceil(daily_kwh/(charge_kw*open_hours*demand_factor) - 1e-9))


def _daily_maxima(result: QueueResult, days: int, gap_h: int) -> list:
    hours = 24*days
    busy = np.zeros(hours + 24*2)
    for a in result.assignments:
        busy[a.connect:min(a.disconnect + gap_h, len(busy))] += 1
    connected = np.zeros(days, dtype=bool)
    for a in result.assignments:
        if a.connect < hours:
            connected[a.connect//24] = True
    daily = busy[:hours].reshape(days, 24).max(axis=1)
    return [int(v) for v, c in zip(daily, connected) if c]


def socket_percentile(needs: Sequence[int], percentile: float) -> int:
    """D-V6-43: the sockets that serve every session in ``percentile`` % of the drawn years."""
    return int(math.ceil(float(np.percentile(np.asarray(needs, dtype=float), percentile)) - 1e-9)) if needs else 0


def charger_tables(result: QueueResult, *, chargers: int, hours: int, vehicle_class: VehicleClass,
                   ids: Sequence[str]) -> list:
    """Hourly ChargerSimulation columns of each socket (SOC in percent, as the CityLearn data loader reads).

    The row before a connection is ``incoming`` (state 2, estimated arrival 0 steps, as in CityLearn's
    reference dataset) when the socket is free there.
    """
    tables = []
    for charger in range(chargers):
        state = np.full(hours, AWAY, dtype=int)
        ev_id = np.full(hours, 'NONE', dtype=object)
        departure = np.full(hours, -1.0)
        required = np.full(hours, -0.1)
        eta = np.full(hours, -1.0)
        arrival = np.full(hours, -0.1)
        trips = np.zeros(hours)
        own = sorted((a for a in result.assignments if a.charger == charger), key=lambda a: a.connect)
        for a in own:
            soc_in, soc_out = 100.0*a.arrival_soc, 100.0*a.departure_soc
            for pos in range(a.connect, min(a.disconnect, hours)):
                state[pos], ev_id[pos] = CONNECTED, ids[a.vehicle]
                departure[pos] = float(a.disconnect - 1 - pos)
                required[pos], arrival[pos] = soc_out, soc_in
            if a.connect < hours:
                trips[a.connect] = a.trip_kwh
        for a in own:
            pre = a.connect - 1
            if 0 <= pre < hours and state[pre] == AWAY:
                state[pre], ev_id[pre], eta[pre] = INCOMING, ids[a.vehicle], 0.0
                arrival[pre] = 100.0*a.arrival_soc
        tables.append({**dict(zip(CHARGER_COLUMNS, (state, ev_id, departure, required, eta, arrival))), TRIP_COLUMN: trips})
    return tables


def delivered_kwh(result: QueueResult, vehicle_class: VehicleClass) -> float:
    """Energy drawn by the sockets [kWh]: battery energy gained / efficiency."""
    return sum((a.departure_soc - a.arrival_soc)*vehicle_class.battery_kwh for a in result.assignments) \
        / vehicle_class.efficiency


def planned_charging_kwh(result: QueueResult, *, hours: int, vehicle_class: VehicleClass) -> np.ndarray:
    """Grid energy each hour if every session charges at nominal power until full (input of D-V6-30 sizing)."""
    planned = np.zeros(hours)
    for a in result.assignments:
        need = (a.departure_soc - a.arrival_soc)*vehicle_class.battery_kwh/vehicle_class.efficiency
        for hour in range(a.connect, min(a.full_at, hours)):
            step = min(vehicle_class.charge_kw, need)
            planned[hour] += step
            need -= step
            if need <= 1e-12:
                break
    return planned


def load_factor(result: QueueResult, *, chargers: int, hours: int, vehicle_class: VehicleClass) -> float:
    if chargers <= 0 or hours <= 0:
        return 0.0
    return delivered_kwh(result, vehicle_class)/(chargers*vehicle_class.charge_kw*hours)


def _value(entry):
    return float(entry['value']) if isinstance(entry, Mapping) else float(entry)


def vehicle_class(kind: str, rules: Mapping) -> VehicleClass:
    """Class parameters of configs/dataset/ev_v6.yaml; the daily energy is shared among the day's sessions."""
    params, rule, common = rules['classes'][kind], rules['arrivals'][kind], rules['battery_and_charger']
    sessions = len(rule['stops']) if rule['kind'] == 'stops' else 1
    daily = _value(params['kwh_per_km'])*_value(params['km_per_day'])
    efficiency = _value(common['charger_efficiency'])*_value(common['battery_efficiency'])
    return VehicleClass(kind, battery_kwh=_value(params['battery_kwh']), charge_kw=_value(params['charge_kw']),
                        session_kwh=daily/sessions, efficiency=efficiency,
                        stays_connected=_value(params['discharge_kw']) > 0)


def _sessions(kind: str, spec: VehicleClass, rules: Mapping, *, vehicles: int, operation, holidays,
              days: Sequence[date], rng: np.random.Generator, daily_mean: Optional[float] = None) -> list:
    params, common = rules['classes'][kind], rules['battery_and_charger']
    kwh_per_km = _value(params['kwh_per_km'])
    autonomy = _value(params['battery_kwh'])*_value(common['battery_depth_of_discharge'])/kwh_per_km
    return class_sessions(spec, vehicles=vehicles, operation=operation, rule=rules['arrivals'][kind], days=days,
                          rng=rng, holidays=holidays, km=rules['daily_km'], kwh_per_km=kwh_per_km,
                          mean_km=_value(params['km_per_day']), max_km=autonomy, daily_mean=daily_mean)


@dataclass(frozen=True)
class BuildingCharging:
    chargers: list          # (socket name, class, ChargerSimulation columns)
    vehicles: list          # EV ids
    vehicle_class: Mapping  # EV id -> class
    load_factor: Mapping    # class -> delivered / (sockets x power x hours)
    unserved: Mapping       # class -> sessions that left without connecting
    mean_wait_h: Mapping    # class -> mean hours in the queue of the served sessions
    depleted: Mapping       # class -> trips that needed more than the battery held (D-V6-31)
    installed_kw: float
    coincidence_cap_kw: float
    epbd_points: int = 0                 # EPBD 2024 art. 14(2) minimum, reported only (D-V6-37)
    required_sockets: Mapping = None     # class -> sockets at the P95 of the drawn years (D-V6-43)
    physical_chargers: Mapping = None    # class -> dual-socket units (D-V6-38)
    sockets_by_seed: Mapping = None      # class -> design-day sockets (P95 of the daily maxima) of each drawn year
    planned_kwh_h: np.ndarray = None     # grid energy of the building's EV charging at nominal power, per hour
    skipped: Mapping = None              # class -> parked days without plugging in (D-V6-84)
    pool: Mapping = None                 # class -> vehicles that may come (D-V6-86)
    arrivals: Mapping = None             # class -> sessions of the dataset year (D-V6-86)
    daily_arrivals: Mapping = None       # class -> mean, min and max vehicles a day on open days (D-V6-86)
    sizing: Mapping = None               # D-V6-87: open hours, FC, daily kWh and analytic vs design-day sockets
    # D-V6-90: every session drawn for the dataset year, class -> [(EV id, arrival, departure, trip kWh)], absolute
    # hours, trip = the drawn one or the class mean; and each driver's charge level at start of charge (EV id -> SOC)
    sessions: Mapping = None
    plug_thresholds: Mapping = None


def building_charging(building: int, plan, *, operation, rules: Mapping, days: Sequence[date],
                      holidays=frozenset()) -> BuildingCharging:
    """Stochastic FIFO queue of every class of a building and its CityLearn charger tables.

    D-V6-86: the planned EVs of a class are its mean daily arrivals; a pool of ``daily_arrivals.pool_quantile`` of
    Poisson(planned EVs) vehicles exists, and each open day a Poisson number of them comes. Sockets per class: the
    analytic formula with FC of D-V6-87 (D-V6-88: charging by turns), rounded up to dual-socket units (D-V6-38); the
    design day of D-V6-86 is only reported. An arrival that finds no socket on a busier day
    is unserved and reported. The dataset's own year is the draw with ``queue_rules.seed``. The PC points of the plan
    (D-V6-85) bound the sockets in write_ev_v6.
    """
    from uc3m.application.dataset.ev_sizing import CLASSES, coincidence_cap_kw

    queue, sizing = rules['queue_rules'], rules['socket_sizing']
    gap = int(_value(queue['free_hours_between_sessions']))
    seeds, percentile = int(_value(sizing['seeds'])), _value(sizing['percentile'])
    per_unit = int(_value(rules['charging_unit']['sockets_per_unit']))
    hours = 24*len(days)
    chargers, vehicles, owner, factors, unserved, waits, depleted = [], [], {}, {}, {}, {}, {}
    needed, units_by_class, by_seed, skipped = {}, {}, {}, {}
    pools, arrivals, per_day, daily_kwh = {}, {}, {}, {}
    arrival_rule = rules['daily_arrivals']
    pool_quantile = _value(arrival_rule['pool_quantile'])
    planned = np.zeros(24*len(days))
    installed = 0.0
    staged = {}
    drawn, thresholds_by_ev = {}, {}
    for index, kind in enumerate(CLASSES):
        spec = vehicle_class(kind, rules)
        mean = float(plan.fleet[kind])                       # D-V6-86: planned EVs = mean daily arrivals
        n_vehicles = poisson_pool(mean, pool_quantile)
        pools[kind] = n_vehicles
        ids = [f'Building_{building}_{kind}_{v + 1:02d}' for v in range(n_vehicles)]
        vehicles += ids
        owner.update({i: kind for i in ids})
        draws = [_sessions(kind, spec, rules, vehicles=n_vehicles, operation=operation, holidays=holidays, days=days,
                           rng=np.random.default_rng([int(_value(queue['seed'])) + k, int(building), index]),
                           daily_mean=mean)
                 for k in range(seeds)]
        # D-V6-84: each driver's charge level at start of charge, drawn per vehicle and drawn year
        thresholds = [plug_in_thresholds(np.random.default_rng([int(_value(queue['seed'])) + k, int(building), index,
                                                                1]), n_vehicles, rules['plug_in'])
                      for k in range(seeds)]
        designs = [design_day(s, spec, days=len(days), gap_h=gap, plug_thresholds=t)
                   for s, t in zip(draws, thresholds)]
        daily_max = [d for d, _ in designs]
        daily_kwh[kind] = float(np.mean([e for _, e in designs]))      # D-V6-87: mean grid energy by SOC
        by_seed[kind] = [socket_percentile(d, percentile) for d in daily_max]
        needed[kind] = socket_percentile([v for d in daily_max for v in d], percentile)
        counts = {}
        for s in draws[0]:
            counts.setdefault(s.arrival//24, set()).add(s.vehicle)
        sizes = [len(v) for v in counts.values()]
        arrivals[kind] = len(draws[0])
        per_day[kind] = {'mean': float(np.mean(sizes)) if sizes else 0.0, 'min': min(sizes, default=0),
                         'max': max(sizes, default=0)}
        staged[kind] = (spec, ids, draws[0], thresholds[0])
    # D-V6-87 (owner 2026-12-05, 'Formula analitica con FC'): analytic sockets per class with the demand factor FC of
    # D.S. 036-2023-EM art. 13.3.1 on the installed power; FC depends on the installed power, so it is iterated to a
    # fixed point. D-V6-88 (owner 2026-12-05, 'Turnos: formula con SOC'): the analytic sockets are installed; the
    # design-day sockets (D-V6-86) are reported only.
    open_hours = len(operation.hours())
    power = {k: staged[k][0].charge_kw for k in CLASSES}
    sockets = {k: max(1, needed[k]) if daily_kwh[k] > 0 else 0 for k in CLASSES}      # start of the FC iteration
    for _ in range(20):
        total_kw = sum(sockets[k]*power[k] for k in CLASSES)
        fc = coincidence_cap_kw(total_kw, rules)/total_kw if total_kw > 0 else 1.0
        analytic = {k: analytic_sockets(daily_kwh[k], charge_kw=power[k], open_hours=open_hours, demand_factor=fc)
                    for k in CLASSES}
        updated = dict(analytic)
        if updated == sockets:
            break
        sockets = updated
    analytic_by_class, demand_factor = analytic, fc
    for kind in CLASSES:
        units_by_class[kind] = -(-sockets[kind]//per_unit)
    # D-V6-86/88 (owner: 'con tope en el PC'): the analytic units of all classes fit in the pilot's charging points
    # (D-V6-85); above them the units are split by the need of each class (P-V6-14 split, one per class first)
    cap_units = int(plan.chargers)//per_unit
    if sum(units_by_class.values()) > cap_units:
        from uc3m.application.dataset.ev_sizing import charger_split
        units_by_class = charger_split(cap_units, units_by_class)
    for kind in CLASSES:
        spec, ids, sessions, plug = staged[kind]
        # D-V6-90: the arrivals table of the online queue (all sessions, plugged or not)
        drawn[kind] = [(ids[s.vehicle], int(s.arrival), int(s.departure),
                        float(spec.session_kwh if s.trip_kwh is None else s.trip_kwh))
                       for s in sorted(sessions, key=lambda s: (s.arrival, ids[s.vehicle]))]
        thresholds_by_ev.update({ids[v]: float(plug[v]) for v in range(len(ids))})
        n_sockets = units_by_class[kind]*per_unit          # every socket of a unit is simulated (D-V6-38)
        result = fifo_queue(sessions, chargers=n_sockets, vehicle_class=spec, gap_h=gap, plug_thresholds=plug)
        skipped[kind] = result.skipped
        tables = charger_tables(result, chargers=n_sockets, hours=hours, vehicle_class=spec, ids=ids)
        chargers += [(f'Building_{building}_{kind}_unit_{c//per_unit + 1:02d}_socket_{c % per_unit + 1}', kind, t)
                     for c, t in enumerate(tables)]
        factors[kind] = load_factor(result, chargers=n_sockets, hours=hours, vehicle_class=spec)
        planned += planned_charging_kwh(result, hours=hours, vehicle_class=spec)
        unserved[kind] = len(result.unserved)
        depleted[kind] = result.depleted
        waits[kind] = float(np.mean(result.waiting_hours)) if result.waiting_hours else 0.0
        installed += n_sockets*spec.charge_kw
    return BuildingCharging(chargers, vehicles, owner, factors, unserved, waits, depleted, installed,
                            coincidence_cap_kw(installed, rules), int(plan.chargers), needed,
                            units_by_class, by_seed, planned, skipped, pools, arrivals, per_day,
                            {'open_hours': open_hours, 'demand_factor': demand_factor, 'daily_kwh': daily_kwh,
                             'analytic_sockets': analytic_by_class, 'design_day_sockets': dict(needed)},
                            drawn, thresholds_by_ev)
