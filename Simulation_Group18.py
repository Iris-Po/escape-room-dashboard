"""
Simulation_Group18.py -- "A Matter of Time" escape-room complex
=============================================================================================
"""
from __future__ import annotations

import argparse
import bisect
import heapq
import itertools
import math
from collections import deque
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")                      # render to files only (no display needed)
import matplotlib.pyplot as plt            # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, Normalize   # noqa: E402


# =============================================================================================
# SECTION 0 -- CONSTANTS AND INPUT DATA (assignment Tables 1-7)
# =============================================================================================

MASTER_SEED = 20261            # master seed of the whole experiment
DAY = 1440                     # minutes per day
N_DAYS = 7
T_MAX = N_DAYS * DAY           # 10,080: end of the planned horizon (Sunday 00:00 of next week)
OPEN = 600                     # 10:00 -- opening, morning shift start, first booking slot
EVENING_START = 900            # 15:00 -- evening shift start
MORNING_END = 1020             # 17:00 -- morning shift end
CLOSE = 1350                   # 22:30 -- closing, evening shift end
N_SLOTS = 10                   # booking slots per room per day
SLOT_LEN = 75                  # minutes between slots (10:00, 11:15, ..., 21:15)
ARRIVE_EARLY = 10              # groups are asked to arrive 10 minutes before the game
ARRIVAL_SD = 10                # arrival deviation ~ N(0, 10^2)
GAME_LIMIT = 60                # maximal game length (minutes)
HOUR = 60                      # minutes per hour
N_WEEKS = 50                   # simulated weeks per policy (independent replications)
HOURS = tuple(range(10, 23))   # operating clock hours 10..22 (22 = 22:00-22:30)

DAY_NAMES = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
DIFFICULTY_NAMES = {1: "easy", 2: "medium", 3: "hard"}
SKILL_NAMES = {1: "beginners", 2: "experienced", 3: "experts"}
INDEPENDENCE_NAMES = {1: "low", 2: "medium", 3: "high"}
SHIFT_NAMES = {0: "morning", 1: "evening"}


@dataclass(frozen=True)
class RoomSpec:
    """Static room data (Table 1)."""
    name: str
    short: str
    difficulty: int      # d_r
    c_min: int           # C_r^min
    c_max: int           # C_r^max


# Table 1 -- rooms
ROOMS = (
    RoomSpec("Bank Robbers", "Bank", 1, 2, 5),
    RoomSpec("Mansion Mystery", "Mansion", 2, 2, 7),
    RoomSpec("Crocodile Prison Escape", "Croc", 2, 2, 6),
    RoomSpec("The Secret Lab", "Lab", 3, 3, 8),
    RoomSpec("Gauss's Curse", "Gauss", 3, 3, 6),
)

# Table 2 -- group size distribution and solving-time factor k_g
GROUP_SIZES = (2, 3, 4, 5, 6, 7, 8)
SIZE_PROBS = (0.10, 0.20, 0.30, 0.20, 0.15, 0.03, 0.02)
SIZE_FACTOR = {2: 1.2, 3: 1.1, 4: 1.0, 5: 0.95, 6: 0.9, 7: 0.85, 8: 0.8}

# Table 3 -- mean number of booking requests per slot (lambda_{d,slot}); index = slot - 1
_SUN_WED = (1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 2.5, 4.0, 4.0, 3.5)
_THU = (1.5, 1.8, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 4.5, 4.0)
_FRI = (3.0, 3.5, 4.0, 4.5, 4.5, 4.5, 4.5, 4.5, 4.0, 3.5)
_SAT = (3.5, 4.0, 4.5, 4.5, 4.5, 4.0, 4.0, 4.0, 3.5, 3.0)
DEMAND = {1: _SUN_WED, 2: _SUN_WED, 3: _SUN_WED, 4: _SUN_WED, 5: _THU, 6: _FRI, 7: _SAT}

# Table 4 -- skill shares and preferred difficulty given skill (easy, medium, hard)
SKILL_PROBS = (0.45, 0.35, 0.20)
PREF_DIFFICULTY_PROBS = {1: (0.50, 0.35, 0.15), 2: (0.20, 0.60, 0.20), 3: (0.10, 0.30, 0.60)}

# Table 6 -- expected independent solving time per stage (minutes), key = (d_r, L_g)
STAGE_MEAN = {
    (1, 1): (20, 28, 22), (1, 2): (16, 23, 18), (1, 3): (13, 18, 14),
    (2, 1): (27, 37, 29), (2, 2): (22, 30, 24), (2, 3): (17, 24, 19),
    (3, 1): (33, 47, 36), (3, 2): (27, 38, 30), (3, 3): (21, 30, 24),
}

# Table 7 -- independence: shares, time to a self-initiated hint request, offer acceptance
INDEPENDENCE_PROBS = (0.30, 0.45, 0.25)
HINT_REQUEST_RANGE = {1: (5, 9), 2: (10, 15), 3: (16, 22)}
HINT_ACCEPT_P = {1: 0.7, 2: 0.5, 3: 0.3}

# Hint offers: first check after 10 / 15 / 12 minutes in stage 1 / 2 / 3, re-check after 5
OFFER_DELAY = {1: 10, 2: 15, 3: 12}
REOFFER_DELAY = 5

STAGE_TIME_FACTOR = (0.8, 1.2)   # stage time X ~ U(0.8 mu, 1.2 mu), mu from Table 6
BRIEFING_RANGE = (4, 7)          # U(4, 7)
HINT_TRI = (0.5, 1.0, 5.0)       # Tri(min=0.5, mode=1, max=5)
PREP_RANGE = (10, 20)            # U(10, 20)
PREP_RESUME_PENALTY = 1          # +1 minute on every resume of an interrupted prep


# Table 5 -- operators per shift: day -> (morning, evening)   (A6)
OPERATORS = {1: (2, 2), 2: (2, 2), 3: (2, 2), 4: (2, 2), 5: (2, 3), 6: (3, 3), 7: (3, 3)}


def operators_per_shift(day: int, shift: int) -> int:
    """Number of operators in ``shift`` (0 morning, 1 evening) of ``day`` (Table 5)."""
    return OPERATORS[day][shift]


@dataclass(frozen=True)
class ModelConfig:
    """Optional what-if parameters, used ONLY by the dashboard (Dashboard_Group18.py).
    The defaults are the report's values and reproduce the official results exactly;
    ``config=None`` everywhere means DEFAULT_CONFIG.

    morning_start : start of the morning shift, minutes after midnight (default 600 = 10:00).
                    Only the operators' start moves; bookings still start at 10:00.
    slot_len      : minutes between booking slots (default 75).  Always 10 slots per day from
                    10:00 with Table 3 demand by slot index, so slots may start after 21:15
                    when slot_len > 75 (team decision 1(a)).
    ops_delta     : (morning, evening) adjustment added to Table 5; at least 1 operator."""
    morning_start: int = OPEN
    slot_len: int = SLOT_LEN
    ops_delta: tuple = (0, 0)

    def operators(self, day: int, shift: int) -> int:
        """Operators in the given shift: Table 5 + adjustment (minimum 1)."""
        return max(1, operators_per_shift(day, shift) + self.ops_delta[shift])


DEFAULT_CONFIG = ModelConfig()


# State codes (see module docstring)
class Ev(IntEnum):
    """Event types; the integer value is also the tie-breaking priority (A11)."""
    ARRIVAL = 1
    BRIEFING_END = 2
    STAGE_END = 3
    HINT_REQUEST = 4
    HINT_OFFER = 5
    HINT_END = 6
    GAME_END = 7
    PREP_END = 8
    SHIFT_START = 9
    SHIFT_END = 10


# group status G_g
G_NOT_ARRIVED, G_WAITING, G_BRIEFING, G_BRIEFED, G_PLAYING, G_DONE = range(6)
# hint status H_g
H_NONE, H_WAITING, H_RECEIVING = range(3)
# operator task A_i
A_FREE, A_BRIEF, A_PREP, A_HINT = range(4)
# room status D_r
D_READY, D_GAME, D_WAIT_PREP, D_PREP = range(4)

TASK_NAMES = {A_FREE: "free", A_BRIEF: "brief", A_PREP: "prep", A_HINT: "hint"}
ROOM_STATE_NAMES = {D_READY: "ready", D_GAME: "game", D_WAIT_PREP: "wait", D_PREP: "prep"}
EVENT_NAMES = {
    Ev.ARRIVAL: "1 group arrival", Ev.BRIEFING_END: "2 briefing end",
    Ev.STAGE_END: "3 stage end", Ev.HINT_REQUEST: "4 hint request",
    Ev.HINT_OFFER: "5 hint offer", Ev.HINT_END: "6 hint-giving end",
    Ev.GAME_END: "7 game end", Ev.PREP_END: "8 room-prep end",
    Ev.SHIFT_START: "9 shift start", Ev.SHIFT_END: "10 shift end",
}

EPS = 1e-9


def fmt_time(t: float) -> str:
    """Format simulation time as 'Sun 10:07.35' (day, hour, decimal minutes)."""
    d = int(t // DAY)
    m = t - d * DAY
    h = int(m // HOUR)
    return f"{DAY_NAMES[d % N_DAYS] if d < N_DAYS else 'Sun+'} {h:02d}:{m - HOUR * h:05.2f}"


# =============================================================================================
# SECTION 1 -- SIMULATION LAYER
# =============================================================================================

# ---------------------------------------------------------------------------------------------
# 1.1 Entities (report section "entity attributes" / "state variables")
# ---------------------------------------------------------------------------------------------

@dataclass(eq=False)
class Room:
    """Room r.  D = D_r, T_r = saved remaining prep time, I = I_r (operator prepping),
    G = G_r (group playing).  ``prep_requested_at`` orders Q_P by task creation (A4)."""
    rid: int
    spec: RoomSpec
    D: int = D_READY
    T_r: float = 0.0
    I: "Operator | None" = None
    G: "Group | None" = None
    prep_requested_at: float = math.nan
    booked: list = field(default_factory=list)      # groups booked into this room

    @property
    def name(self) -> str:
        """Short room name used in traces (e.g. 'Bank')."""
        return self.spec.short


@dataclass(eq=False)
class Group:
    """Group g with its attributes (n_g, k_g, L_g, F_g, W_g, P_g, r_g, d_g, slot_g,
    T_g^book, T_g^arr) and state variables (G_g, S_g, H_g, I_g, T_g^start, T_g^stage,
    T_g^sr, T_g^hint, Y_g, refused_g)."""
    gid: int
    n: int
    k: float
    L: int
    F: int
    W: int
    P: int
    r: Room
    d: int
    slot: int
    T_book: float
    T_arr: float = math.nan
    G: int = G_NOT_ARRIVED
    S: int = 0
    H: int = H_NONE
    I: "Operator | None" = None
    T_start: float = math.nan
    T_stage: float = math.nan
    T_sr: float = math.nan
    T_hint: float = math.nan
    Y: int = 0
    refused: int = 0

    @property
    def name(self) -> str:
        """Group label used in traces (e.g. 'g12')."""
        return f"g{self.gid}"


@dataclass(eq=False)
class Operator:
    """Operator i.  shift = S_i^shift (0 morning, 1 evening), shift_day = the day of the shift
    (A8), M = M_i, A = A_i, J = J_i (group or room being handled), L = L_i (responsible
    groups; N_i = len(L)), W = W_i (weighted load), T_on, T_start, T_end, Q_H = Q_H[i]."""
    oid: int
    shift: int
    shift_day: int
    T_on: float
    M: int = 1
    A: int = A_FREE
    J: "Group | Room | None" = None
    L: list = field(default_factory=list)
    W: int = 0
    T_start: float = math.nan
    T_end: float = math.nan
    Q_H: deque = field(default_factory=deque)

    @property
    def N(self) -> int:
        """N_i -- number of groups the operator is responsible for."""
        return len(self.L)

    @property
    def name(self) -> str:
        """Operator label used in traces (e.g. 'op3')."""
        return f"op{self.oid}"

    def takes_new_tasks(self, t: float) -> bool:
        """May the operator start a new briefing or prep at time t?  Evening: always (A9);
        morning: only before 17:00 of its shift day (A8)."""
        return self.shift == 1 or t < DAY * (self.shift_day - 1) + MORNING_END

    @property
    def shift_end_time(self) -> float:
        """Scheduled shift end (17:00 morning / 22:30 evening) of the operator's shift day."""
        return DAY * (self.shift_day - 1) + (MORNING_END if self.shift == 0 else CLOSE)


def _name(x) -> str:
    """Trace name of an entity, '-' for None."""
    return "-" if x is None else x.name


# ---------------------------------------------------------------------------------------------
# 1.2 Event calendar E -- heap keyed by (time, priority, sequence) with lazy cancellation
# ---------------------------------------------------------------------------------------------

class Event:
    """One calendar entry: (code, time, entity).  ``cancelled`` implements lazy deletion."""
    __slots__ = ("time", "code", "entity", "cancelled")

    def __init__(self, time: float, code: Ev, entity):
        self.time = time
        self.code = code
        self.entity = entity
        self.cancelled = False


class EventCalendar:
    """Event list E.  Ordering key = (time, priority = event code, insertion sequence), so runs
    are deterministic.  At most one pending event per (code, entity); ``cancel`` implements
    the diagrams' "delete from the calendar" in O(1) (lazy deletion)."""

    def __init__(self):
        self._heap: list = []
        self._seq = itertools.count()
        self._pending: dict = {}
        self.last_time = -math.inf

    def schedule(self, code: Ev, time: float, entity) -> Event:
        """Insert event (code, time, entity) and return it; at most one pending per pair."""
        key = (code, entity)
        assert key not in self._pending, f"duplicate pending event {code.name} for {entity}"
        assert time >= self.last_time - EPS, "event scheduled in the past"
        ev = Event(time, code, entity)
        heapq.heappush(self._heap, (time, int(code), next(self._seq), ev))
        self._pending[key] = ev
        return ev

    def cancel(self, code: Ev, entity) -> bool:
        """Delete the pending (code, entity) event if any; return True if one was deleted."""
        ev = self._pending.pop((code, entity), None)
        if ev is None:
            return False
        ev.cancelled = True
        return True

    def pending(self, code: Ev, entity) -> Event | None:
        """The pending (code, entity) event, or None."""
        return self._pending.get((code, entity))

    def pop(self) -> Event | None:
        """Remove and return the next live event (None if the calendar is empty)."""
        while self._heap:
            _, _, _, ev = heapq.heappop(self._heap)
            if ev.cancelled:
                continue
            del self._pending[(ev.code, ev.entity)]
            assert ev.time >= self.last_time - EPS, "time went backwards"
            self.last_time = ev.time
            return ev
        return None

    def __len__(self) -> int:
        return len(self._pending)


# ---------------------------------------------------------------------------------------------
# 1.3 Random streams (common random numbers)
# ---------------------------------------------------------------------------------------------

class RandomStreams:
    """Independent numpy Generators per source of randomness for one week.

    Global streams (``stream``): bookings, arrival, tiebreak.
    Per-entity streams (``entity``): briefing, stage, hint_request, hint_accept,
    hint_duration (per group id) and prep (per room id).
    The seeds depend only on (master_seed, week, source[, entity id]), never on the policy."""

    SOURCES = ("bookings", "arrival", "briefing", "stage", "hint_request", "hint_accept",
               "hint_duration", "prep", "tiebreak")

    def __init__(self, master_seed: int, week: int):
        self.master_seed = master_seed
        self.week = week
        self._global: dict = {}
        self._entity: dict = {}

    def _make(self, *key) -> np.random.Generator:
        """A new generator seeded by (master seed, week, *key)."""
        ss = np.random.SeedSequence(self.master_seed, spawn_key=(self.week,) + key)
        return np.random.Generator(np.random.PCG64(ss))

    def stream(self, source: str) -> np.random.Generator:
        """The week's global generator for ``source`` (created on first use)."""
        if source not in self._global:
            self._global[source] = self._make(self.SOURCES.index(source))
        return self._global[source]

    def entity(self, source: str, entity_id: int) -> np.random.Generator:
        """The generator for ``source`` of one group / room (created on first use)."""
        key = (source, entity_id)
        if key not in self._entity:
            self._entity[key] = self._make(self.SOURCES.index(source), entity_id)
        return self._entity[key]


# ---------------------------------------------------------------------------------------------
# 1.4 Raw counters returned by one week (numerators and denominators only)
# ---------------------------------------------------------------------------------------------

@dataclass
class WeekCounters:
    """Statistical accumulators of the diagrams (report section "system variables").

    BT[task]       total operator time per task type ('brief', 'hint', 'reset'), summed over i
    WT             total operator working time, shift start until actually leaving
    DS/DC[d, s]    sum of game-start delays / number of games started, by booking day & slot
    PT[r, h]       play time in room r during clock hour h (10..22), within 10:00-22:30
    AT[h]          relevant operating time in clock hour h (A10)
    HS/HC[F]       sum of hint waits / number of answered hint requests, by independence F
    SC/GC[L, d_r]  successful games / games played, by skill L and room difficulty d_r
    (array index = code - 1; PT/AT column j = clock hour 10 + j)
    Diagnostics: booking requests, rejected requests, groups, last event time, overtime."""
    BT: dict = field(default_factory=lambda: {"brief": 0.0, "hint": 0.0, "reset": 0.0})
    WT: float = 0.0
    DS: np.ndarray = field(default_factory=lambda: np.zeros((N_DAYS, N_SLOTS)))
    DC: np.ndarray = field(default_factory=lambda: np.zeros((N_DAYS, N_SLOTS)))
    PT: np.ndarray = field(default_factory=lambda: np.zeros((len(ROOMS), len(HOURS))))
    AT: np.ndarray = field(default_factory=lambda: np.zeros(len(HOURS)))
    HS: np.ndarray = field(default_factory=lambda: np.zeros(3))
    HC: np.ndarray = field(default_factory=lambda: np.zeros(3))
    SC: np.ndarray = field(default_factory=lambda: np.zeros((3, 3)))
    GC: np.ndarray = field(default_factory=lambda: np.zeros((3, 3)))
    n_requests: int = 0
    n_rejected: int = 0
    n_groups: int = 0
    last_event_time: float = 0.0
    overtime: float = 0.0       # total minutes operators stayed after their scheduled end


# ---------------------------------------------------------------------------------------------
# 1.5 Allocation policies (diagrams "task allocation - base policy" / "- alternative policy")
# ---------------------------------------------------------------------------------------------

def _argmin_random(sim: "Simulation", candidates: list, key, label: str):
    """Return a candidate minimising ``key``; remaining ties are broken at random
    (tie-break stream)."""
    best = min(key(op) for op in candidates)
    tied = [op for op in candidates if key(op) == best]
    chosen = tied[sim.rng_tie.integers(len(tied))] if len(tied) > 1 else tied[0]
    sim.log(f"argmin {label}={best} among {{{', '.join(o.name for o in tied)}}}"
            f" -> {chosen.name}", 2)
    return chosen


def _random_choice(sim: "Simulation", candidates: list):
    """Return a uniformly random candidate (tie-break stream)."""
    chosen = candidates[sim.rng_tie.integers(len(candidates))] if len(candidates) > 1 \
        else candidates[0]
    sim.log(f"random among {{{', '.join(o.name for o in candidates)}}} -> {chosen.name}", 2)
    return chosen


def pick_min_groups(sim, candidates):
    """Base policy, briefing: the operator with the fewest groups N_i (random ties)."""
    return _argmin_random(sim, candidates, lambda op: op.N, "N")


def pick_min_load(sim, candidates):
    """Alternative policy, briefing and prep: the lowest weighted load W_i (random ties)."""
    return _argmin_random(sim, candidates, lambda op: op.W, "W")


def pick_random(sim, candidates):
    """Base policy, room prep: a random free operator."""
    return _random_choice(sim, candidates)


def _allocate_tasks(sim: "Simulation", pick_brief, pick_prep) -> None:
    """Common skeleton of both allocation diagrams.

    U   = {i : M_i = 1, A_i = 0}; if empty -> end.
    U_H = {i in U : Q_H[i] non-empty}: each serves the first request of its own queue
          ("start hint giving").
    While Q_B and U_B non-empty: brief the first group of Q_B with pick_brief(U_B).
          U_B = {i in U \\ U_H : A_i = 0, eligible to brief}  (morning: before 17:00 of the
          shift day; evening: always, A9).
    While Q_P and U_P non-empty: prep the first room of Q_P with pick_prep(U_P).
          U_P = {i in U \\ U_H : A_i = 0, evening shift or before 17:00} (A8)."""
    U = [op for op in sim.active_ops if op.M == 1 and op.A == A_FREE]
    if not U:
        return
    U_H = [op for op in U if op.Q_H]
    for op in U_H:
        g = op.Q_H[0]
        sim.log(f"allocation: {op.name} serves own hint queue -> {g.name}", 1)
        sim.start_hint_giving(g)
    rest = [op for op in U if op not in U_H]
    while True:
        U_B = [op for op in rest if op.A == A_FREE and op.takes_new_tasks(sim.T_now)]
        if not (sim.Q_B and U_B):
            break
        g = sim.Q_B[0]
        sim.log(f"allocation: briefing {g.name}", 1)
        sim.start_briefing(g, pick_brief(sim, U_B))
    while True:
        U_P = [op for op in rest if op.A == A_FREE and op.takes_new_tasks(sim.T_now)]
        if not (sim.Q_P and U_P):
            break
        r = sim.Q_P[0][2]
        sim.log(f"allocation: room prep {r.name}", 1)
        sim.start_room_prep(r, pick_prep(sim, U_P))


def allocate_tasks_base(sim: "Simulation") -> None:
    """Diagram 'task allocation - base policy': briefing -> argmin N_i (random ties);
    room prep -> random free operator."""
    _allocate_tasks(sim, pick_brief=pick_min_groups, pick_prep=pick_random)


def allocate_tasks_alt(sim: "Simulation") -> None:
    """Diagram 'task allocation - alternative policy': briefing and room prep -> argmin W_i
    (weighted load, W_g = 4 - F_g; random ties)."""
    _allocate_tasks(sim, pick_brief=pick_min_load, pick_prep=pick_min_load)


POLICIES = {"base": allocate_tasks_base, "alt": allocate_tasks_alt}


# ---------------------------------------------------------------------------------------------
# 1.6 The simulation: one method per diagram
# ---------------------------------------------------------------------------------------------

class Simulation:
    """One week (or a subset of days) of the complex under one allocation policy.

    Parameters
    ----------
    policy  : allocation function (allocate_tasks_base / allocate_tasks_alt)
    streams : RandomStreams of the week (common random numbers)
    days    : simulated days (default 1..7); e.g. [1] for the one-day trace
    trace   : list to which a readable event trace is appended (None = no trace)
    debug   : run check_invariants() after every event
    observer: optional read-only hook (dashboard), called as observer(sim, None) once before
              the first event and observer(sim, event) after each executed event.  It must not
              modify the simulation; None (default) = no effect at all.
    config  : optional ModelConfig for what-if runs (dashboard); None = DEFAULT_CONFIG.
    """

    def __init__(self, policy, streams: RandomStreams, days=None, trace: list | None = None,
                 debug: bool = False, observer=None, config: ModelConfig | None = None):
        self.policy = policy
        self.streams = streams
        self.days = list(days) if days is not None else list(range(1, N_DAYS + 1))
        self.trace = trace
        self.debug = debug
        self.observer = observer
        self.cfg = config if config is not None else DEFAULT_CONFIG
        self.rng_tie = streams.stream("tiebreak")

    # ----------------------------------------------------------------- tracing helpers
    def log(self, msg: str, indent: int = 1) -> None:
        """Append an indented line to the trace (no-op without a trace)."""
        if self.trace is not None:
            self.trace.append("    " * indent + msg)

    def state_line(self) -> str:
        """One-line snapshot of operators, rooms and queues for the trace."""
        ops = " ".join(
            f"{op.name}({SHIFT_NAMES[op.shift][0]})"
            f"[{TASK_NAMES[op.A]}{':' + _name(op.J) if op.J is not None else ''}"
            f"|L={','.join(g.name for g in op.L) or '-'}"
            f"{'|QH=' + ','.join(g.name for g in op.Q_H) if op.Q_H else ''}]"
            for op in self.active_ops) or "(no operators)"
        rooms = " ".join(
            f"{r.name}:{ROOM_STATE_NAMES[r.D]}{'(' + r.G.name + ')' if r.G else ''}"
            f"{f'(Tr={r.T_r:.2f})' if r.T_r > 0 else ''}" for r in self.rooms)
        qb = ",".join(g.name for g in self.Q_B) or "-"
        qp = ",".join(e[2].name for e in self.Q_P) or "-"
        return f"OPS {ops}\n        ROOMS {rooms} | Q_B=[{qb}] Q_P=[{qp}]"

    # ================================================================ diagram "initialization"
    def initialize(self) -> None:
        """Diagram 'initialization': T_max = 10,080; all counters zero; rooms ready
        (D_r = 0, T_r = 0); E, Q_B, Q_P, G empty; B[r,d,slot] = 0.  Operators are created at
        each shift start (A7)."""
        self.T_now = 0.0
        self.E = EventCalendar()
        self.Q_B: list[Group] = []                 # FIFO by arrival
        self.Q_P: list[tuple] = []                 # sorted by (prep_requested_at, seq, room)
        self._qp_seq = itertools.count()
        self.groups: list[Group] = []
        self.rooms = [Room(rid=k + 1, spec=s) for k, s in enumerate(ROOMS)]
        self.operators: list[Operator] = []        # all operators ever created this week
        self.active_ops: list[Operator] = []       # operators with M_i = 1
        self.B = np.zeros((len(ROOMS), N_DAYS, N_SLOTS), dtype=int)
        self.c = WeekCounters()
        n_days = len(self.days)
        # A10: a full hour per day, except the last one (22:00-22:30) which ends at CLOSE
        self.c.AT[:] = [n_days * min(HOUR, CLOSE - HOUR * h) for h in HOURS]

    # ================================================================ diagram "main"
    def run(self) -> WeekCounters:
        """Diagram 'main': initialize, build the weekly booking table, create group arrivals
        and shift-start events, then repeatedly pop the next event, advance T_now and execute
        it, until the event list is empty (A12).  Returns the raw counters."""
        self.initialize()
        self.build_booking_table()
        self.create_group_arrivals()
        self.create_shift_starts()
        handlers = {
            Ev.ARRIVAL: self.execute_group_arrival,
            Ev.BRIEFING_END: self.execute_briefing_end,
            Ev.STAGE_END: self.execute_stage_end,
            Ev.HINT_REQUEST: self.execute_hint_request,
            Ev.HINT_OFFER: self.execute_hint_offer,
            Ev.HINT_END: self.execute_hint_giving_end,
            Ev.GAME_END: self.execute_game_end,
            Ev.PREP_END: self.execute_room_prep_end,
            Ev.SHIFT_START: self.execute_shift_start,
            Ev.SHIFT_END: self.execute_shift_end,
        }
        if self.observer is not None:          # dashboard hook (read-only), off by default
            self.observer(self, None)
        while True:
            ev = self.E.pop()
            if ev is None:
                break
            assert ev.time >= self.T_now - EPS, "time went backwards"
            self.T_now = ev.time
            assert self.T_now <= T_MAX + DAY, f"event after T_max + 1 day: {fmt_time(ev.time)}"
            if self.trace is not None:
                self.trace.append(f"{fmt_time(self.T_now)}  [{EVENT_NAMES[ev.code]}] "
                                  f"{_name(ev.entity) if not isinstance(ev.entity, tuple) else ''}")
            handlers[ev.code](ev.entity)
            if self.trace is not None:
                self.trace.append("        " + self.state_line())
            if self.debug:
                self.check_invariants()
            if self.observer is not None:      # dashboard hook (read-only), off by default
                self.observer(self, ev)
        self.c.last_event_time = self.T_now
        self.final_checks()
        return self.c

    # ================================================================ diagram "Helper - create
    #                                                                  group and assign booking"
    def build_booking_table(self) -> None:
        """For every day d and slot: N_{d,slot} ~ Poisson(lambda_{d,slot}) (Table 3).  For each
        request draw n_g (Table 2) -> k_g, L_g (Table 4), F_g (Table 7), W_g = 4 - F_g,
        P_g | L_g (Table 4).  R = {r : C_r^min <= n_g <= C_r^max, d_r = P_g, B[r,d,slot] = 0}.
        R empty -> request rejected; otherwise choose r in R at random, B[r,d,slot] = 1,
        T_g^book = 1440(d-1) + 600 + 75(slot-1), append g to G."""
        rng = self.streams.stream("bookings")
        for d in self.days:
            for slot in range(1, N_SLOTS + 1):
                n_req = int(rng.poisson(DEMAND[d][slot - 1]))
                self.c.n_requests += n_req
                for _ in range(n_req):
                    n = int(rng.choice(GROUP_SIZES, p=SIZE_PROBS))
                    L = int(rng.choice((1, 2, 3), p=SKILL_PROBS))
                    F = int(rng.choice((1, 2, 3), p=INDEPENDENCE_PROBS))
                    P = int(rng.choice((1, 2, 3), p=PREF_DIFFICULTY_PROBS[L]))
                    R = [room for room in self.rooms
                         if room.spec.c_min <= n <= room.spec.c_max
                         and room.spec.difficulty == P
                         and self.B[room.rid - 1, d - 1, slot - 1] == 0]
                    if not R:
                        self.c.n_rejected += 1
                        self.log(f"booking {DAY_NAMES[d - 1]} slot {slot}: n={n} "
                                 f"L={SKILL_NAMES[L]} P={DIFFICULTY_NAMES[P]} -> REJECTED", 0)
                        continue
                    room = R[int(rng.integers(len(R)))]
                    self.B[room.rid - 1, d - 1, slot - 1] = 1
                    g = Group(gid=len(self.groups) + 1, n=n, k=SIZE_FACTOR[n], L=L, F=F,
                              W=4 - F, P=P, r=room, d=d, slot=slot,
                              T_book=DAY * (d - 1) + OPEN + self.cfg.slot_len * (slot - 1))
                    self.groups.append(g)
                    room.booked.append(g)
                    self.log(f"booking {DAY_NAMES[d - 1]} slot {slot}: {g.name} n={n} "
                             f"k={g.k} L={SKILL_NAMES[L]} F={INDEPENDENCE_NAMES[F]} W={g.W} "
                             f"P={DIFFICULTY_NAMES[P]} -> {room.name} "
                             f"(book {fmt_time(g.T_book)})", 0)
        self.c.n_groups = len(self.groups)

    # ================================================================ event 1: group arrival
    def create_group_arrivals(self) -> None:
        """Diagram '1 - create group arrival': for every g in G: eps_g ~ N(0, 10^2),
        T_g^arr = T_g^book - 10 + eps_g, insert (1, T_g^arr, g)."""
        rng = self.streams.stream("arrival")
        for g in self.groups:
            g.T_arr = g.T_book - ARRIVE_EARLY + float(rng.normal(0.0, ARRIVAL_SD))
            self.E.schedule(Ev.ARRIVAL, g.T_arr, g)

    def execute_group_arrival(self, g: Group) -> None:
        """Diagram '1 - execute group arrival': G_g = 1, Q_B.append(g), task allocation."""
        g.G = G_WAITING
        self.Q_B.append(g)
        self.log(f"{g.name} arrives for {g.r.name} (booked {fmt_time(g.T_book)}), joins Q_B")
        self.allocate_tasks()

    # ================================================================ event 2: briefing end
    def start_briefing(self, g: Group, op: Operator) -> None:
        """Diagram 'Helper - start briefing': remove g from Q_B; I_g = i; N_i += 1 (L_i);
        W_i += W_g; J_i = g; G_g = 2; A_i = 1; T_i^start = T_now; create briefing end."""
        self.Q_B.remove(g)
        g.I = op
        op.L.append(g)
        op.W += g.W
        op.J = g
        g.G = G_BRIEFING
        op.A = A_BRIEF
        op.T_start = self.T_now
        self.log(f"start briefing {g.name} by {op.name} (N={op.N}, W={op.W})", 2)
        self.create_briefing_end(g)

    def create_briefing_end(self, g: Group) -> None:
        """Diagram '2 - create briefing end': X ~ U(4, 7), T_i^end = T_now + X,
        insert (2, T_i^end, g)."""
        op = g.I
        X = float(self.streams.entity("briefing", g.gid).uniform(*BRIEFING_RANGE))
        op.T_end = self.T_now + X
        self.E.schedule(Ev.BRIEFING_END, op.T_end, g)

    def execute_briefing_end(self, g: Group) -> None:
        """Diagram '2 - execute briefing end': i = I_g; BT_brief += T_now - T_i^start;
        G_g = 3; A_i = 0; J_i = T_i^end = None; start game; task allocation."""
        op = g.I
        self.c.BT["brief"] += self.T_now - op.T_start
        g.G = G_BRIEFED
        op.A = A_FREE
        op.J = None
        op.T_end = math.nan
        self.log(f"{op.name} finished briefing {g.name}")
        self.start_game(g)
        self.allocate_tasks()

    # ================================================================ helper: start game
    def start_game(self, g: Group | None) -> None:
        """Diagram 'Helper - start game': if G_g = 3 and D_{r_g} = 0: G_g = 4, D_r = 1,
        G_r = g, S_g = 1, T_g^start = T_now, DS += max(0, T_now - T_book), DC += 1,
        refused_g = 0; create game end (finished = 0), stage end (new = 1), hint request,
        hint offer.  Otherwise nothing happens."""
        if g is None:
            return
        room = g.r
        if not (g.G == G_BRIEFED and room.D == D_READY):
            self.log(f"{g.name} cannot start yet (room {room.name} "
                     f"{ROOM_STATE_NAMES[room.D]})", 2)
            return
        g.G = G_PLAYING
        room.D = D_GAME
        room.G = g
        g.S = 1
        g.T_start = self.T_now
        delay = max(0.0, self.T_now - g.T_book)
        self.c.DS[g.d - 1, g.slot - 1] += delay
        self.c.DC[g.d - 1, g.slot - 1] += 1
        g.refused = 0
        self.log(f"GAME START {g.name} in {room.name} (delay {delay:.2f} min)", 2)
        self.create_game_end(g, finished=False)
        self.create_stage_end(g, new=True)
        self.create_hint_request(g)
        self.create_hint_offer(g)

    # ================================================================ event 3: stage end
    def create_stage_end(self, g: Group, new: bool) -> None:
        """Diagram '3 - create stage end': if new: mu = Table 6 (d_{r_g}, L_g, S_g),
        X ~ U(0.8 mu, 1.2 mu), T_g^stage = T_now + X * k_g.  Insert (3, T_g^stage, g)."""
        if new:
            mu = STAGE_MEAN[(g.r.spec.difficulty, g.L)][g.S - 1]
            X = float(self.streams.entity("stage", g.gid).uniform(STAGE_TIME_FACTOR[0] * mu, STAGE_TIME_FACTOR[1] * mu))
            g.T_stage = self.T_now + X * g.k
            self.log(f"{g.name} stage {g.S}: solve time {X * g.k:.2f} -> "
                     f"{fmt_time(g.T_stage)}", 2)
        self.E.schedule(Ev.STAGE_END, g.T_stage, g)

    def execute_stage_end(self, g: Group) -> None:
        """Diagram '3 - execute stage end': delete (4,g), (5,g); if H_g = 1 remove g from
        Q_H[I_g] and H_g = 0.  If S_g = 3: finished -> create game end.  Otherwise S_g += 1,
        refused_g = 0, create stage end (new), hint request, hint offer."""
        self.E.cancel(Ev.HINT_REQUEST, g)
        self.E.cancel(Ev.HINT_OFFER, g)
        if g.H == H_WAITING:
            g.I.Q_H.remove(g)
            g.H = H_NONE
            self.log(f"{g.name} solved the stage before its hint started: request cancelled")
        self.log(f"{g.name} completed stage {g.S}")
        if g.S == 3:
            self.create_game_end(g, finished=True)
        else:
            g.S += 1
            g.refused = 0
            self.create_stage_end(g, new=True)
            self.create_hint_request(g)
            self.create_hint_offer(g)

    # ================================================================ event 4: hint request
    def create_hint_request(self, g: Group) -> None:
        """Diagram '4 - create hint request': X ~ U(5,9) / U(10,15) / U(16,22) for
        F_g = 1 / 2 / 3; insert (4, T_now + X, g)."""
        X = float(self.streams.entity("hint_request", g.gid).uniform(*HINT_REQUEST_RANGE[g.F]))
        self.E.schedule(Ev.HINT_REQUEST, self.T_now + X, g)

    def execute_hint_request(self, g: Group) -> None:
        """Diagram '4 - execute hint request': i = I_g; T_g^hint = T_now; H_g = 1; delete
        (4,g), (5,g).  A_i = 0 -> start hint giving.  A_i = 2 -> interrupt room prep, start
        hint giving, then task allocation (A3).  Otherwise Q_H[i].append(g)."""
        op = g.I
        g.T_hint = self.T_now
        g.H = H_WAITING
        self.E.cancel(Ev.HINT_REQUEST, g)
        self.E.cancel(Ev.HINT_OFFER, g)
        self.log(f"{g.name} asks for a hint (stage {g.S}); responsible {op.name} is "
                 f"{TASK_NAMES[op.A]}")
        if op.A == A_FREE:
            self.start_hint_giving(g)
        elif op.A == A_PREP:
            self.interrupt_room_prep(op)
            self.start_hint_giving(g)
            self.allocate_tasks()                                       # A3
        else:
            op.Q_H.append(g)
            self.log(f"{g.name} waits in Q_H[{op.name}]", 2)

    # ================================================================ event 5: hint offer
    def create_hint_offer(self, g: Group) -> None:
        """Diagram '5 - create hint offer': X = 5 if refused_g = 1, otherwise 10 / 15 / 12 for
        S_g = 1 / 2 / 3; insert (5, T_now + X, g)."""
        X = REOFFER_DELAY if g.refused == 1 else OFFER_DELAY[g.S]
        self.E.schedule(Ev.HINT_OFFER, self.T_now + X, g)

    def execute_hint_offer(self, g: Group) -> None:
        """Diagram '5 - execute hint offer': p = 0.7 / 0.5 / 0.3 for F_g = 1 / 2 / 3;
        U ~ U(0,1); U <= p -> execute hint request; else refused_g = 1, create hint offer."""
        p = HINT_ACCEPT_P[g.F]
        u = float(self.streams.entity("hint_accept", g.gid).random())
        if u <= p:
            self.log(f"{g.name} accepts the hint offer (u={u:.3f} <= p={p})")
            self.execute_hint_request(g)
        else:
            g.refused = 1
            self.log(f"{g.name} refuses the hint offer (u={u:.3f} > p={p})")
            self.create_hint_offer(g)

    # ================================================================ event 6: hint-giving end
    def start_hint_giving(self, g: Group) -> None:
        """Diagram 'Helper - start hint giving': i = I_g; T_g^sr = T_g^stage - T_now; remove
        g from Q_H[i]; delete (3,g); H_g = 2; A_i = 3; J_i = g; T_i^start = T_now;
        HS_F += T_now - T_g^hint; HC_F += 1; create hint-giving end."""
        op = g.I
        assert op.A == A_FREE, "hint giving requires a free operator"
        g.T_sr = g.T_stage - self.T_now
        if g in op.Q_H:
            op.Q_H.remove(g)
        self.E.cancel(Ev.STAGE_END, g)
        g.H = H_RECEIVING
        op.A = A_HINT
        op.J = g
        op.T_start = self.T_now
        wait = self.T_now - g.T_hint
        self.c.HS[g.F - 1] += wait
        self.c.HC[g.F - 1] += 1
        self.log(f"start hint {op.name} -> {g.name} (waited {wait:.2f}, remaining solve "
                 f"{g.T_sr:.2f})", 2)
        self.create_hint_giving_end(g)

    def create_hint_giving_end(self, g: Group) -> None:
        """Diagram '6 - create hint-giving end': X ~ Tri(0.5, 1, 5); T_i^end = T_now + X;
        insert (6, T_i^end, g)."""
        op = g.I
        a, m, b = HINT_TRI
        X = float(self.streams.entity("hint_duration", g.gid).triangular(a, m, b))
        op.T_end = self.T_now + X
        self.E.schedule(Ev.HINT_END, op.T_end, g)

    def execute_hint_giving_end(self, g: Group) -> None:
        """Diagram '6 - execute hint-giving end': i = I_g; BT_hint += T_now - T_i^start;
        H_g = 0; A_i = 0; refused_g = 0; J_i = T_i^end = None.  If G_g = 4: delete (3,g),
        T_g^stage = T_now + T_g^sr / 2, create stage end (new = 0), hint request, hint offer.
        Then check shift end."""
        op = g.I
        self.c.BT["hint"] += self.T_now - op.T_start
        g.H = H_NONE
        op.A = A_FREE
        g.refused = 0
        op.J = None
        op.T_end = math.nan
        self.log(f"{op.name} finished the hint to {g.name}")
        if g.G == G_PLAYING:
            self.E.cancel(Ev.STAGE_END, g)
            g.T_stage = self.T_now + g.T_sr / 2
            self.log(f"{g.name} remaining solve time halved: {g.T_sr:.2f} -> "
                     f"{g.T_sr / 2:.2f}, stage end {fmt_time(g.T_stage)}", 2)
            self.create_stage_end(g, new=False)
            self.create_hint_request(g)
            self.create_hint_offer(g)
        self.check_shift_end(op)

    # ================================================================ event 7: game end
    def create_game_end(self, g: Group, finished: bool) -> None:
        """Diagram '7 - create game end': finished = 1 -> Y_g = 1, delete
        (7, T_g^start + 60, g), insert (7, T_now, g).  Otherwise Y_g = 0, insert
        (7, T_g^start + 60, g)."""
        if finished:
            g.Y = 1
            self.E.cancel(Ev.GAME_END, g)
            self.E.schedule(Ev.GAME_END, self.T_now, g)
        else:
            g.Y = 0
            self.E.schedule(Ev.GAME_END, g.T_start + GAME_LIMIT, g)

    def execute_game_end(self, g: Group) -> None:
        """Diagram '7 - execute game end': r = r_g, i = I_g.
        Y_g = 1 -> SC += 1.  Y_g = 0 -> delete (4,g), (3,g); if H_g = 2 the game ends when the
        hint ends: insert (7, T_i^end, g) and stop; otherwise delete (5,g) and, if H_g = 1,
        remove g from Q_H[I_g] and H_g = 0.
        Then GC += 1, room usage update, D_r = 2, N_i -= 1, G_r = None, G_g = 5, W_i -= W_g,
        Q_P gets r (in creation order, A4), remove g from L_i, check shift end."""
        room, op = g.r, g.I
        if g.Y == 1:
            self.c.SC[g.L - 1, room.spec.difficulty - 1] += 1
        else:
            self.E.cancel(Ev.HINT_REQUEST, g)
            self.E.cancel(Ev.STAGE_END, g)
            if g.H == H_RECEIVING:
                self.E.schedule(Ev.GAME_END, op.T_end, g)
                self.log(f"60 minutes over for {g.name} during a hint: game ends at hint end "
                         f"{fmt_time(op.T_end)}")
                return
            self.E.cancel(Ev.HINT_OFFER, g)
            if g.H == H_WAITING:
                op.Q_H.remove(g)
                g.H = H_NONE
        self.c.GC[g.L - 1, room.spec.difficulty - 1] += 1
        self.log(f"GAME END {g.name} in {room.name}: "
                 f"{'SUCCESS' if g.Y == 1 else 'no success'} "
                 f"(played {self.T_now - g.T_start:.2f} min)")
        self.update_room_usage(g)
        room.D = D_WAIT_PREP
        room.G = None
        g.G = G_DONE
        op.L.remove(g)
        op.W -= g.W
        room.prep_requested_at = self.T_now
        self._qp_insert(room)
        self.check_shift_end(op)

    def update_room_usage(self, g: Group) -> None:
        """Diagram 'Helper - room usage update': for d = 1..7, h = 10..22:
        a = 1440(d-1) + 60h, b = min(a + 60, 1440(d-1) + 1350),
        c = max(0, min(T_now, b) - max(T_g^start, a)); PT_{r,h} += c."""
        r = g.r.rid - 1
        for d in range(1, N_DAYS + 1):
            for j, h in enumerate(HOURS):
                a = DAY * (d - 1) + HOUR * h
                b = min(a + HOUR, DAY * (d - 1) + CLOSE)
                c = max(0.0, min(self.T_now, b) - max(g.T_start, a))
                if c > 0:
                    self.c.PT[r, j] += c

    # ================================================================ event 8: room-prep end
    def _qp_insert(self, room: Room) -> None:
        """Insert r into Q_P keeping task-creation order (A4)."""
        bisect.insort(self.Q_P, (room.prep_requested_at, next(self._qp_seq), room),
                      key=lambda e: (e[0], e[1]))

    def _qp_remove(self, room: Room) -> None:
        """Remove ``room`` from Q_P (it must be there)."""
        for k, e in enumerate(self.Q_P):
            if e[2] is room:
                del self.Q_P[k]
                return
        raise AssertionError(f"room {room.name} not in Q_P")

    def waiting_group_for(self, room: Room) -> Group | None:
        """A5: the briefed group (G_g = 3) booked into ``room`` with the earliest T_book."""
        waiting = [g for g in room.booked if g.G == G_BRIEFED]
        return min(waiting, key=lambda g: g.T_book) if waiting else None

    def start_room_prep(self, room: Room, op: Operator) -> None:
        """Diagram 'Helper - start room prep': remove r from Q_P; D_r = 3; J_i = r; I_r = i;
        A_i = 2; T_i^start = T_now; create room-prep end."""
        self._qp_remove(room)
        room.D = D_PREP
        op.J = room
        room.I = op
        op.A = A_PREP
        op.T_start = self.T_now
        self.create_room_prep_end(room)

    def create_room_prep_end(self, room: Room) -> None:
        """Diagram '8 - create room-prep end': T_r > 0 (resume) -> T_r += 1; otherwise
        X ~ U(10, 20), T_r = X.  T_i^end = T_now + T_r; insert (8, T_i^end, r)."""
        op = room.I
        if room.T_r > 0:
            room.T_r += PREP_RESUME_PENALTY
            self.log(f"{op.name} resumes prep of {room.name} ({room.T_r:.2f} min incl. +1)", 2)
        else:
            room.T_r = float(self.streams.entity("prep", room.rid).uniform(*PREP_RANGE))
            self.log(f"{op.name} starts prep of {room.name} ({room.T_r:.2f} min)", 2)
        op.T_end = self.T_now + room.T_r
        self.E.schedule(Ev.PREP_END, op.T_end, room)

    def interrupt_room_prep(self, op: Operator) -> None:
        """Diagram 'Helper - interrupt room prep': r = J_i; BT_reset += T_now - T_i^start;
        T_r = T_i^end - T_now; delete (8,r); D_r = 2; I_r = None; A_i = 0; J_i = T_i^end =
        None; Q_P gets r back at its original position (A4).
        Guard (A11): if T_r <= 0 the prep is treated as finished (room ready, start game)."""
        room = op.J
        self.c.BT["reset"] += self.T_now - op.T_start
        room.T_r = op.T_end - self.T_now
        self.E.cancel(Ev.PREP_END, room)
        if room.T_r <= EPS:
            self.log(f"{op.name} prep of {room.name} already complete at interruption (A11)")
            self._finish_room_prep(room, op)
            return
        room.D = D_WAIT_PREP
        room.I = None
        op.A = A_FREE
        op.J = None
        op.T_end = math.nan
        self._qp_insert(room)
        self.log(f"{op.name} interrupts prep of {room.name} ({room.T_r:.2f} min left)", 2)

    def _finish_room_prep(self, room: Room, op: Operator) -> None:
        """Common part of '8 - execute room-prep end' (without BT and check shift end):
        D_r = 0, I_r = None, T_r = 0, A_i = 0, J_i = T_i^end = None, start game."""
        room.D = D_READY
        room.I = None
        room.T_r = 0.0
        op.A = A_FREE
        op.J = None
        op.T_end = math.nan
        self.start_game(self.waiting_group_for(room))                   # A5

    def execute_room_prep_end(self, room: Room) -> None:
        """Diagram '8 - execute room-prep end': i = I_r; BT_reset += T_now - T_i^start;
        D_r = 0; I_r = None; T_r = 0; A_i = 0; J_i = T_i^end = None; start game (A5);
        check shift end."""
        op = room.I
        self.c.BT["reset"] += self.T_now - op.T_start
        self.log(f"{op.name} finished prep of {room.name}")
        self._finish_room_prep(room, op)
        self.check_shift_end(op)

    # ================================================================ events 9 / 10: shifts
    def create_shift_starts(self) -> None:
        """Diagram '9 - create shift start': for each day insert (9, 1440(d-1) + 600) and
        (9, 1440(d-1) + 900).  The entity is (day, shift)."""
        for d in self.days:
            self.E.schedule(Ev.SHIFT_START, DAY * (d - 1) + self.cfg.morning_start, (d, 0))
            self.E.schedule(Ev.SHIFT_START, DAY * (d - 1) + EVENING_START, (d, 1))

    def execute_shift_start(self, key: tuple) -> None:
        """Diagram '9 - execute shift start': |I| from Table 5 (A6); create the shift's
        operators (A7) with S_i^shift, A_i = 0, N_i = 0, M_i = 1, L_i = {}, W_i = 0,
        J_i = None, T_i^on = T_now; create shift end for each; task allocation."""
        d, shift = key
        n_ops = self.cfg.operators(d, shift)          # Table 5 (+ what-if adjustment)
        new_ops = []
        for _ in range(n_ops):
            op = Operator(oid=len(self.operators) + 1, shift=shift, shift_day=d, T_on=self.T_now)
            self.operators.append(op)
            self.active_ops.append(op)
            new_ops.append(op)
            self.create_shift_end(op)
        self.log(f"{SHIFT_NAMES[shift]} shift starts: {', '.join(o.name for o in new_ops)}")
        self.allocate_tasks()

    def create_shift_end(self, op: Operator) -> None:
        """Diagram '10 - create shift end': morning -> (10, 1440(d-1) + 1020, i);
        evening -> (10, 1440(d-1) + 1350, i)."""
        self.E.schedule(Ev.SHIFT_END, op.shift_end_time, op)

    def execute_shift_end(self, op: Operator) -> None:
        """Diagram '10 - execute shift end': check shift end."""
        self.log(f"scheduled end of {op.name}'s {SHIFT_NAMES[op.shift]} shift")
        self.check_shift_end(op)

    def _leave(self, op: Operator) -> None:
        """WT_i += T_now - T_i^on; M_i = 0."""
        self.c.WT += self.T_now - op.T_on
        self.c.overtime += max(0.0, self.T_now - op.shift_end_time)
        op.M = 0
        self.active_ops.remove(op)
        self.log(f"{op.name} LEAVES (worked {self.T_now - op.T_on:.2f} min, overtime "
                 f"{max(0.0, self.T_now - op.shift_end_time):.2f})", 2)

    def check_shift_end(self, op: Operator) -> None:
        """Diagram 'Helper - check shift end' (with A2, A8, A9):
        morning operator: T_now >= 17:00 of its shift day and L_i empty and A_i = 0 -> leaves.
        evening operator: T_now >= 22:30 of its shift day and all rooms ready (D_r = 0) and
        every operator has L_i empty and A_i = 0 and Q_B empty -> every operator with M_i = 1
        leaves.  In all cases the task allocation runs afterwards (A2)."""
        base = DAY * (op.shift_day - 1)
        if op.shift == 0:
            if op.M == 1 and self.T_now >= base + MORNING_END and not op.L and op.A == A_FREE:
                self._leave(op)
        else:
            if (self.T_now >= base + CLOSE
                    and all(r.D == D_READY for r in self.rooms)
                    and all(not o.L and o.A == A_FREE for o in self.active_ops)
                    and not self.Q_B):
                for o in list(self.active_ops):
                    self._leave(o)
        self.allocate_tasks()

    # ================================================================ task allocation
    def allocate_tasks(self) -> None:
        """Diagram 'task allocation': delegates to the selected policy function."""
        self.policy(self)

    # ================================================================ sanity checks
    def check_invariants(self) -> None:
        """Consistency checks after every event (debug mode); raises AssertionError."""
        self._check_operators()
        self._check_rooms()
        self._check_groups()
        self._check_work_conservation()

    def _check_operators(self) -> None:
        """One task at a time, linked both ways to its object; L_i, W_i and Q_H consistent."""
        E = self.E
        for op in self.operators:
            if op.M == 0:
                assert op.A == A_FREE and not op.L and not op.Q_H, f"{op.name} left busy"
                continue
            # one task at a time, and the task's object points back to the operator
            if op.A == A_FREE:
                assert op.J is None
                assert not op.Q_H, f"{op.name} free with pending hint requests"
            elif op.A == A_BRIEF:
                assert isinstance(op.J, Group) and op.J.G == G_BRIEFING and op.J.I is op
                assert E.pending(Ev.BRIEFING_END, op.J)
            elif op.A == A_PREP:
                assert isinstance(op.J, Room) and op.J.D == D_PREP and op.J.I is op
                assert E.pending(Ev.PREP_END, op.J)
            elif op.A == A_HINT:
                assert isinstance(op.J, Group) and op.J.H == H_RECEIVING and op.J.I is op
                assert E.pending(Ev.HINT_END, op.J)
            assert all(g.I is op and g.G in (G_BRIEFING, G_BRIEFED, G_PLAYING) for g in op.L)
            assert op.W == sum(g.W for g in op.L), "W_i inconsistent with L_i"
            assert all(g.H == H_WAITING and g in op.L for g in op.Q_H)
        busy = [op.J for op in self.active_ops if op.A != A_FREE]
        assert len(busy) == len(set(map(id, busy))), "two operators on the same object"

    def _check_rooms(self) -> None:
        """Room state D_r agrees with I_r, G_r and Q_P; at most one group plays per room."""
        for room in self.rooms:
            assert (room.D == D_GAME) == (room.G is not None), f"room {room.name} D/G mismatch"
            assert (room.D == D_PREP) == (room.I is not None)
            in_qp = any(e[2] is room for e in self.Q_P)
            assert (room.D == D_WAIT_PREP) == in_qp, f"room {room.name} Q_P mismatch"
            playing = [g for g in room.booked if g.G == G_PLAYING]
            assert len(playing) <= 1, f"room {room.name} hosts two groups"
            if room.G is not None:
                assert playing == [room.G] and room.G.r is room

    def _check_groups(self) -> None:
        """Group states agree with the queues and with their pending events."""
        E = self.E
        for g in self.groups:
            if g.G == G_WAITING:
                assert g in self.Q_B
            if g.G in (G_BRIEFING, G_BRIEFED, G_PLAYING):
                assert g.I is not None and g in g.I.L
            if g.G == G_PLAYING:
                assert E.pending(Ev.GAME_END, g), f"{g.name} playing without game end"
                if g.H == H_RECEIVING:
                    assert not E.pending(Ev.STAGE_END, g)
                elif g.Y == 0:
                    assert E.pending(Ev.STAGE_END, g), f"{g.name} no stage end"
                if g.H == H_WAITING:
                    assert g in g.I.Q_H
                    assert not E.pending(Ev.HINT_REQUEST, g) and not E.pending(Ev.HINT_OFFER, g)
            else:
                assert g.H == H_NONE
                for code in (Ev.STAGE_END, Ev.HINT_REQUEST, Ev.HINT_OFFER, Ev.HINT_END):
                    assert not E.pending(code, g), f"{g.name} stray {code.name}"

    def _check_work_conservation(self) -> None:
        """No eligible free operator while briefings or preps are waiting."""
        eligible = [op for op in self.active_ops
                    if op.A == A_FREE and op.takes_new_tasks(self.T_now)]
        assert not (self.Q_B and eligible), "idle eligible operator while Q_B non-empty"
        assert not (self.Q_P and eligible), "idle eligible operator while Q_P non-empty"

    def final_checks(self) -> None:
        """End-of-run checks: every started game ended, all groups finished, all operators
        left, all rooms ready, all queues empty, calendar empty, no event after T_max + 1 day."""
        assert len(self.E) == 0
        assert all(g.G == G_DONE for g in self.groups), "a group never finished its game"
        assert self.c.GC.sum() == self.c.DC.sum() == len(self.groups), "started != ended games"
        assert not self.active_ops and all(op.M == 0 for op in self.operators)
        assert all(r.D == D_READY for r in self.rooms), "a room was left unprepared"
        assert not self.Q_B and not self.Q_P and all(not op.Q_H for op in self.operators)
        assert self.T_now <= T_MAX + DAY


def run_week(week: int, policy: str, master_seed: int = MASTER_SEED, days=None,
             trace: list | None = None, debug: bool = False, observer=None,
             config: ModelConfig | None = None) -> WeekCounters:
    """Simulate one week (re-initialized from scratch) under ``policy`` ('base' or 'alt').
    Week ``week`` uses the same random streams under both policies (common random numbers).
    ``observer`` / ``config`` are the optional dashboard hooks (see Simulation).
    Returns raw counters only."""
    sim = Simulation(POLICIES[policy], RandomStreams(master_seed, week), days=days,
                     trace=trace, debug=debug, observer=observer, config=config)
    return sim.run()


# =============================================================================================
# SECTION 2 -- METRICS LAYER: raw counters -> the 5 measures (per week and across weeks)
# =============================================================================================
# Every value is a ratio numerator / denominator computed from the counters of the
# diagram "compute and print output"; a zero denominator gives NaN (excluded from means and
# CIs; the number of valid weeks is reported).  Marginal cells ("All") are ratios of sums,
# never means of ratios.

ALL = "All"
SECONDS = 60                   # scale of the hint wait: minutes -> seconds
SLOT_LABELS = tuple(f"{(OPEN + SLOT_LEN * s) // HOUR:02d}:{(OPEN + SLOT_LEN * s) % HOUR:02d}"
                    for s in range(N_SLOTS))
HOUR_LABELS = tuple(f"{h:02d}:00" for h in HOURS)
TASK_LABELS = {"brief": "Briefing", "hint": "Hint giving", "reset": "Room prep",
               "total": "Total"}

# measure id -> (title, unit, key1 name, key2 name)
MEASURES = {
    "utilization": ("Operator busy time by task type", "%", "task", ""),
    "delay": ("Mean game-start delay by day and booking slot", "min", "day", "slot"),
    "room_play": ("Room play time by room and operating hour", "%", "room", "hour"),
    "hint_wait": ("Mean hint wait (answered requests) by independence level", "s",
                  "independence", ""),
    "success": ("Success rate by room difficulty and group skill", "%", "difficulty", "skill"),
}


def _ratio(num: float, den: float, scale: float = 1.0) -> float:
    """scale * num / den, NaN when den = 0."""
    return scale * num / den if den > 0 else math.nan


def week_to_rows(c: WeekCounters, week: int, policy: str) -> list[dict]:
    """Turn one week's raw counters into tidy rows: week, policy, measure, key1, key2,
    numerator, denominator, value (value = scale * numerator / denominator, NaN if the
    denominator is 0).  Diagram 'compute and print output':
      1. U_task   = sum_i BT_{i,task} / sum_i WT_i * 100          (+ total over tasks)
      2. D_{d,s}  = DS_{d,s} / DC_{d,s}                            (+ by day, by slot, all)
      3. R_{r,h}  = PT_{r,h} / AT_h * 100                          (+ by room, by hour, all)
      4. H_F      = HS_F / HC_F * 60   (reported in seconds)       (+ all)
      5. S_{L,dr} = SC_{L,dr} / GC_{L,dr} * 100                    (+ marginals, all)"""
    rows = []

    def add(measure, key1, key2, num, den, scale=1.0):
        """Append one tidy row for a cell of ``measure``."""
        rows.append(dict(week=week, policy=policy, measure=measure, key1=key1, key2=key2,
                         numerator=float(num), denominator=float(den),
                         value=_ratio(num, den, scale), unit=MEASURES[measure][1]))

    # 1. operator utilization by task type
    for task in ("brief", "hint", "reset"):
        add("utilization", TASK_LABELS[task], "", c.BT[task], c.WT, 100)
    add("utilization", TASK_LABELS["total"], "", sum(c.BT.values()), c.WT, 100)

    # 2. game-start delay by day x slot, marginals and overall
    for d in range(N_DAYS):
        for s in range(N_SLOTS):
            add("delay", DAY_NAMES[d], SLOT_LABELS[s], c.DS[d, s], c.DC[d, s])
        add("delay", DAY_NAMES[d], ALL, c.DS[d].sum(), c.DC[d].sum())
    for s in range(N_SLOTS):
        add("delay", ALL, SLOT_LABELS[s], c.DS[:, s].sum(), c.DC[:, s].sum())
    add("delay", ALL, ALL, c.DS.sum(), c.DC.sum())

    # 3. room play % by room x hour, marginals and overall (AT per room, A10)
    for r, spec in enumerate(ROOMS):
        for j in range(len(HOURS)):
            add("room_play", spec.short, HOUR_LABELS[j], c.PT[r, j], c.AT[j], 100)
        add("room_play", spec.short, ALL, c.PT[r].sum(), c.AT.sum(), 100)
    for j in range(len(HOURS)):
        add("room_play", ALL, HOUR_LABELS[j], c.PT[:, j].sum(), len(ROOMS) * c.AT[j], 100)
    add("room_play", ALL, ALL, c.PT.sum(), len(ROOMS) * c.AT.sum(), 100)

    # 4. hint wait by independence level -- numerator HS stays in minutes (raw counter);
    #    the value is reported in seconds, since waits are only a few seconds
    for f in range(3):
        add("hint_wait", INDEPENDENCE_NAMES[f + 1].capitalize(), "", c.HS[f], c.HC[f], SECONDS)
    add("hint_wait", ALL, "", c.HS.sum(), c.HC.sum(), SECONDS)

    # 5. success % by difficulty x skill (SC/GC indexed [L-1, d_r-1]), marginals and overall
    for dr in range(3):
        dname = DIFFICULTY_NAMES[dr + 1].capitalize()
        for L in range(3):
            add("success", dname, SKILL_NAMES[L + 1].capitalize(), c.SC[L, dr], c.GC[L, dr], 100)
        add("success", dname, ALL, c.SC[:, dr].sum(), c.GC[:, dr].sum(), 100)
    for L in range(3):
        add("success", ALL, SKILL_NAMES[L + 1].capitalize(), c.SC[L].sum(), c.GC[L].sum(), 100)
    add("success", ALL, ALL, c.SC.sum(), c.GC.sum(), 100)
    return rows


CELL_KEYS = ["measure", "key1", "key2"]


def _t_half_width(sd: float, n: int, level: float = 0.95) -> float:
    """Half-width of the t confidence interval of a mean (NaN if n < 2)."""
    if n < 2 or not np.isfinite(sd):
        return math.nan
    return float(stats.t.ppf(0.5 + level / 2, n - 1) * sd / math.sqrt(n))


def summarize(df: "pd.DataFrame") -> "pd.DataFrame":
    """Across weeks, per policy and cell: mean, sd, 95% t-CI and the number of valid weeks
    (weeks with a zero denominator are NaN and excluded)."""
    out = []
    for (policy, measure, k1, k2), grp in df.groupby(["policy"] + CELL_KEYS, sort=False):
        v = grp["value"].dropna().to_numpy()
        n = len(v)
        mean = float(v.mean()) if n else math.nan
        sd = float(v.std(ddof=1)) if n > 1 else math.nan
        h = _t_half_width(sd, n)
        out.append(dict(policy=policy, measure=measure, key1=k1, key2=k2,
                        unit=MEASURES[measure][1], mean=mean, sd=sd, ci_low=mean - h,
                        ci_high=mean + h, ci_half=h, n_valid=n, n_weeks=len(grp)))
    return pd.DataFrame(out)


def compare(df: "pd.DataFrame", base: str = "base", alt: str = "alt") -> "pd.DataFrame":
    """Paired comparison per cell.  The weeks are paired through common random numbers, so
    the difference (alt - base) and its 95% CI come from a paired t-interval over the weeks
    where both values are valid; % difference = mean difference / base mean on those weeks."""
    summ = summarize(df).set_index(["policy"] + CELL_KEYS)
    wide = df.pivot(index=CELL_KEYS + ["week"], columns="policy", values="value")
    cells = df[CELL_KEYS].drop_duplicates().itertuples(index=False, name=None)
    out = []
    for cell in cells:                                   # cells in their defined order
        grp = wide.loc[cell]
        b_all, a_all = summ.loc[(base,) + cell], summ.loc[(alt,) + cell]
        pairs = grp[[base, alt]].dropna()
        d = (pairs[alt] - pairs[base]).to_numpy()
        n = len(d)
        diff = float(d.mean()) if n else math.nan
        h = _t_half_width(float(d.std(ddof=1)) if n > 1 else math.nan, n)
        base_paired = float(pairs[base].mean()) if n else math.nan
        pct = 100 * diff / base_paired if n and base_paired != 0 else math.nan
        out.append(dict(
            measure=cell[0], key1=cell[1], key2=cell[2], unit=MEASURES[cell[0]][1],
            base_mean=b_all["mean"], base_ci_low=b_all["ci_low"], base_ci_high=b_all["ci_high"],
            base_n=b_all["n_valid"],
            alt_mean=a_all["mean"], alt_ci_low=a_all["ci_low"], alt_ci_high=a_all["ci_high"],
            alt_n=a_all["n_valid"],
            diff=diff, pct_diff=pct, diff_ci_low=diff - h, diff_ci_high=diff + h, n_pairs=n,
            significant=bool(n > 1 and (diff - h > 0 or diff + h < 0))))
    return pd.DataFrame(out)


# =============================================================================================
# SECTION 3 -- PLOTTING AND REPORTING (uses only the outputs of summarize / compare)
# =============================================================================================

POLICY_TITLES = {"base": "Base policy", "alt": "Alternative policy"}
# reference palette (dataviz skill): categorical slots 1-3, blue sequential ramp, chart ink
C_BLUE, C_ORANGE, C_AQUA = "#257de0", "#f47230", "#00b894"
C_BLUE_DARK = "#0f4a96"
SEQ_BLUE = ["#cce3fd", "#b6d5f8", "#9dc8f7", "#84b9f3", "#6aabf1", "#519ced", "#338ced",
            "#257de0", "#2370cd", "#1b64be", "#1757ac", "#0f4a96", "#0e3d7e"]
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
SKILL_COLORS = {"Beginners": C_BLUE, "Experienced": C_ORANGE, "Experts": C_AQUA}
FIG_W = 6.3          # inches = 16 cm, A4 text width with 2.5 cm margins


def _style() -> None:
    """Matplotlib style shared by all figures (A4 report, 300 dpi)."""
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 8, "axes.titlesize": 9,
        "axes.labelsize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
        "legend.fontsize": 7.5, "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
        "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
        "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.6,
        "axes.axisbelow": True, "savefig.dpi": 300, "savefig.bbox": "tight",
        "figure.dpi": 100,
    })


def _cells(summary, policy, measure):
    """Summary rows of one policy and measure, indexed by (key1, key2)."""
    s = summary[(summary.policy == policy) & (summary.measure == measure)]
    return s.set_index(["key1", "key2"])


def _n_note(summary, measure) -> str:
    """Figure footnote with the number of (valid) weeks."""
    s = summary[summary.measure == measure]
    n_min, n_max = int(s.n_valid.min()), int(s.n_weeks.max())
    return f"n = {n_max} weeks" + ("" if n_min == n_max else f" (min. {n_min} valid in a cell)")


def _yerr(means, halfs, upper=None):
    """Asymmetric error-bar lengths of the 95% CI, clipped to the measure's natural range
    [0, upper] for display only (the CSV files keep the unclipped t-interval)."""
    m = np.asarray(means, dtype=float)
    h = np.nan_to_num(np.asarray(halfs, dtype=float))
    lo = np.minimum(h, m)
    hi = h if upper is None else np.minimum(h, upper - m)
    return np.vstack([lo, hi])


def _label_zeros(ax, xs, means):
    """Zero-height bars are invisible: label them '0' so they don't read as missing."""
    for x, m in zip(xs, means):
        if np.isfinite(m) and m == 0:
            ax.text(x, 0, "0", ha="center", va="bottom", fontsize=6.5, color=INK2)


def _bars(ax, labels, means, halfs, colors, ylim, ylabel, upper=None):
    """Bar chart of means with 95% CI error bars."""
    x = np.arange(len(labels))
    ax.bar(x, means, width=0.6, color=colors, edgecolor="white", linewidth=1)
    ax.errorbar(x, means, yerr=_yerr(means, halfs, upper), fmt="none", ecolor=INK,
                elinewidth=0.9, capsize=3)
    _label_zeros(ax, x, means)
    ax.set_xticks(x, labels)
    ax.set_ylim(*ylim)
    ax.set_ylabel(ylabel)
    ax.tick_params(axis="x", length=0)


def draw_utilization(ax, summary, policy, ylim):
    """Measure 1: bars by task type + total, with 95% CI error bars."""
    c = _cells(summary, policy, "utilization")
    labels = list(TASK_LABELS.values())
    m = [c.loc[(lab, ""), "mean"] for lab in labels]
    h = [c.loc[(lab, ""), "ci_half"] for lab in labels]
    _bars(ax, labels, m, h, [C_BLUE] * 3 + [C_BLUE_DARK], ylim,
          "Share of operator working time (%)", upper=100)


def draw_hint_wait(ax, summary, policy, ylim):
    """Measure 4: bars by independence level + all groups, with 95% CI error bars."""
    c = _cells(summary, policy, "hint_wait")
    keys = ["Low", "Medium", "High", ALL]
    m = [c.loc[(k, ""), "mean"] for k in keys]
    h = [c.loc[(k, ""), "ci_half"] for k in keys]
    _bars(ax, ["Low", "Medium", "High", "All groups"], m, h, [C_BLUE] * 3 + [C_BLUE_DARK],
          ylim, "Mean wait until hint starts (s)")
    ax.set_xlabel("Group independence level")


def draw_success(ax, summary, policy, ylim):
    """Measure 5: grouped bars (room difficulty x group skill), with 95% CI error bars."""
    c = _cells(summary, policy, "success")
    groups = ["Easy", "Medium", "Hard", ALL]
    skills = list(SKILL_COLORS)
    width = 0.26
    x = np.arange(len(groups))
    for k, sk in enumerate(skills):
        m = [c.loc[(g, sk), "mean"] for g in groups]
        h = [c.loc[(g, sk), "ci_half"] for g in groups]
        pos = x + (k - 1) * width
        ax.bar(pos, m, width=width, color=SKILL_COLORS[sk], edgecolor="white", linewidth=1,
               label=sk)
        ax.errorbar(pos, m, yerr=_yerr(m, h, 100), fmt="none", ecolor=INK, elinewidth=0.8,
                    capsize=2)
        _label_zeros(ax, pos, m)
    ax.set_xticks(x, ["Easy", "Medium", "Hard", "All rooms"])
    ax.set_xlabel("Room difficulty")
    ax.set_ylabel("Games completed successfully (%)")
    ax.set_ylim(*ylim)
    ax.tick_params(axis="x", length=0)
    ax.legend(title="Group skill", frameon=False, loc="upper left", bbox_to_anchor=(1.01, 1),
              title_fontsize=7.5)


def _heat_matrix(summary, policy, measure, rows, cols):
    """Matrix of cell means, shape (len(cols), len(rows)); NaN for missing cells."""
    c = _cells(summary, policy, measure)
    return np.array([[c.loc[(rk, ck), "mean"] if (rk, ck) in c.index else math.nan
                      for rk in rows] for ck in cols])     # shape (len(cols), len(rows))


def _heatmap(ax, M, xlabels, ylabels, vlim, fmt):
    """Annotated heatmap on the blue sequential ramp; 'All' row/column set off by gaps."""
    cmap = LinearSegmentedColormap.from_list("seq_blue", SEQ_BLUE)
    cmap.set_bad("#efefef")
    norm = Normalize(*vlim)
    im = ax.imshow(np.ma.masked_invalid(M), cmap=cmap, norm=norm, aspect="auto")
    ax.set_xticks(range(len(xlabels)), xlabels)
    ax.set_yticks(range(len(ylabels)), ylabels)
    ax.tick_params(length=0)
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(False)
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]
            if not np.isfinite(v):
                ax.text(j, i, "n/a", ha="center", va="center", fontsize=5.5, color=INK2)
                continue
            rgb = cmap(norm(v))[:3]
            lum = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
            ax.text(j, i, format(v, fmt), ha="center", va="center", fontsize=5.8,
                    color="white" if lum < 0.45 else INK)
    # white separators in front of the marginal ("All") row and column
    ax.axhline(M.shape[0] - 1.5, color="white", lw=2.5)
    ax.axvline(M.shape[1] - 1.5, color="white", lw=2.5)
    return im


DELAY_ROWS = list(DAY_NAMES) + [ALL]
DELAY_COLS = list(SLOT_LABELS) + [ALL]
ROOM_ROWS = [s.short for s in ROOMS] + [ALL]
ROOM_COLS = list(HOUR_LABELS) + [ALL]


def draw_delay(ax, summary, policy, vlim):
    """Measure 2: heatmap of mean delay, booking slot (rows) x day (columns)."""
    M = _heat_matrix(summary, policy, "delay", DELAY_ROWS, DELAY_COLS)
    im = _heatmap(ax, M, DELAY_ROWS, DELAY_COLS, vlim, ".1f")
    ax.set_xlabel("Day of week")
    ax.set_ylabel("Booking slot")
    return im


def draw_room_play(ax, summary, policy, vlim):
    """Measure 3: heatmap of room play %, operating hour (rows) x room (columns)."""
    M = _heat_matrix(summary, policy, "room_play", ROOM_ROWS, ROOM_COLS)
    im = _heatmap(ax, M, ROOM_ROWS, ROOM_COLS, vlim, ".0f")
    ax.set_xlabel("Room")
    ax.set_ylabel("Clock hour (22:00 = 22:00-22:30)")
    return im


def _shared_bar_ylim(summary, measure, cap=None):
    """y-limits shared by both policies: 0 .. max(CI upper) + 10% headroom."""
    s = summary[summary.measure == measure]
    top = float(np.nanmax(s.ci_high.fillna(s["mean"])))
    top = top * 1.12 if top > 0 else 1.0
    return (0, min(top, cap * 1.04) if cap else top)    # small headroom above 100%


def _shared_vlim(summary, measure):
    """Common colour scale (0, max mean) of both policies' heatmaps."""
    s = summary[summary.measure == measure]
    return (0.0, float(np.nanmax(s["mean"])))


# measure -> (draw function, kind, file stem, colorbar label)
FIGURES = {
    "utilization": (draw_utilization, "bar", "m1_operator_utilization", None),
    "delay": (draw_delay, "heat", "m2_game_start_delay", "Mean delay (min)"),
    "room_play": (draw_room_play, "heat", "m3_room_play_time", "Room in play (%)"),
    "hint_wait": (draw_hint_wait, "bar", "m4_hint_wait", None),
    "success": (draw_success, "bar", "m5_success_rate", None),
}


def make_figures(summary: "pd.DataFrame", fig_dir: Path) -> list[Path]:
    """10 single figures (5 measures x 2 policies) and 5 combined side-by-side figures with
    identical axes / colour scales.  Built only from ``summary``."""
    _style()
    fig_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for measure, (draw, kind, stem, cbar_label) in FIGURES.items():
        title = MEASURES[measure][0]
        if kind == "bar":
            lim = _shared_bar_ylim(summary, measure, cap=100 if MEASURES[measure][1] == "%"
                                   else None)
        else:
            lim = _shared_vlim(summary, measure)
        note = f"Mean over {_n_note(summary, measure)}" + \
               ("; error bars = 95% CI" if kind == "bar" else "; 'All' = pooled ratio")
        heat_size = (FIG_W, 4.4) if measure == "delay" else (FIG_W * 0.62, 5.2)
        # --- single figures
        for policy in POLICIES:
            fig, ax = plt.subplots(figsize=(FIG_W, 3.4) if kind == "bar" else heat_size)
            im = draw(ax, summary, policy, lim)
            if kind == "heat":
                fig.colorbar(im, ax=ax, label=cbar_label, shrink=0.85, pad=0.03)
            ax.set_title(f"{title}\n{POLICY_TITLES[policy]}", loc="left", fontweight="bold")
            fig.text(0.0, -0.02, note, fontsize=6.5, color=INK2, transform=fig.transFigure)
            path = fig_dir / f"{stem}_{policy}.png"
            fig.savefig(path)
            plt.close(fig)
            written.append(path)
        # --- combined figure: base | alternative, identical axes and scale
        if kind == "bar":
            fig, axes = plt.subplots(1, 2, figsize=(FIG_W * 1.25, 3.4), sharey=True)
        else:
            w = FIG_W * 1.25 if measure == "delay" else FIG_W
            fig, axes = plt.subplots(1, 2, figsize=(w, heat_size[1]), sharey=True,
                                     layout="constrained")
        for ax, policy in zip(axes, POLICIES):
            im = draw(ax, summary, policy, lim)
            ax.set_title(POLICY_TITLES[policy], loc="left", fontweight="bold")
        axes[1].set_ylabel("")
        axes[1].tick_params(labelleft=False)
        if kind == "bar" and measure == "success":
            axes[0].get_legend().remove()          # one legend, right of the second panel
        if kind == "heat":
            fig.colorbar(im, ax=list(axes), label=cbar_label, shrink=0.85, pad=0.02)
        fig.suptitle(f"{title}: base vs alternative", x=0.0 if kind == "bar" else 0.02,
                     ha="left", fontweight="bold", fontsize=9.5)
        if kind == "bar":
            fig.tight_layout()
        fig.text(0.0, -0.02, note, fontsize=6.5, color=INK2, transform=fig.transFigure)
        path = fig_dir / f"{stem}_combined.png"
        fig.savefig(path)
        plt.close(fig)
        written.append(path)
    return written


def _fmt_ci(mean, lo, hi, digits=2) -> str:
    """'mean ± half-width' for the console table ('n/a' if undefined)."""
    if not np.isfinite(mean):
        return "n/a"
    return f"{mean:.{digits}f} ± {(hi - lo) / 2:.{digits}f}" if np.isfinite(lo) \
        else f"{mean:.{digits}f}"


def comparison_console_table(comp: "pd.DataFrame") -> str:
    """Readable version of the paired comparison for the main cells: every measure's
    one-way breakdown and overall value (the full 2-D grids are in the CSV)."""
    main = comp[(comp.key2 == "") | (comp.key1 == ALL) | (comp.key2 == ALL)]
    lines = []
    for measure, grp in main.groupby("measure", sort=False):
        title, unit = MEASURES[measure][:2]
        lines.append(f"\n[{measure}] {title} ({unit})")
        lines.append(f"  {'cell':<22}{'base mean ± CI':>20}{'alt mean ± CI':>20}"
                     f"{'diff (alt-base)':>17}{'% diff':>9}{'95% CI of paired diff':>24} "
                     f"{'n':>5}")
        for _, r in grp.iterrows():
            cell = r.key1 if not r.key2 else f"{r.key1} / {r.key2}"
            ci = (f"[{r.diff_ci_low:+.2f}, {r.diff_ci_high:+.2f}]"
                  if np.isfinite(r.diff_ci_low) else "n/a")
            lines.append(
                f"  {cell:<22}{_fmt_ci(r.base_mean, r.base_ci_low, r.base_ci_high):>20}"
                f"{_fmt_ci(r.alt_mean, r.alt_ci_low, r.alt_ci_high):>20}"
                f"{r['diff']:>+17.2f}{r.pct_diff:>+8.1f}%{ci:>24}{'*' if r.significant else ' '}"
                f"{r.n_pairs:>5}")
    lines.append("\n  * = 95% CI of the paired difference excludes 0; ± = half-width of the "
                 "95% t-CI over the valid weeks")
    return "\n".join(lines)


def write_outputs(df: "pd.DataFrame", out: Path) -> dict:
    """Save the per-week CSV, the per-policy summary, the paired comparison, the figures,
    and print the comparison table."""
    out.mkdir(parents=True, exist_ok=True)
    summary = summarize(df)
    comp = compare(df)
    paths = {
        "weekly": out / "weekly_results.csv",
        "summary": out / "summary_by_policy.csv",
        "comparison": out / "policy_comparison.csv",
    }
    df.to_csv(paths["weekly"], index=False)
    summary.to_csv(paths["summary"], index=False)
    comp.to_csv(paths["comparison"], index=False)
    figs = make_figures(summary, out / "figures")
    print(comparison_console_table(comp))
    print(f"\nSaved: {', '.join(str(p) for p in paths.values())}")
    print(f"Saved {len(figs)} figures in {out / 'figures'}")
    return dict(paths, figures=figs)


def _counters_summary(c: WeekCounters) -> str:
    """Short plain-text summary of raw counters (used by the step-3 checks only)."""
    wt = c.WT or math.nan
    lines = [
        f"requests={c.n_requests} rejected={c.n_rejected} groups={c.n_groups} "
        f"games={int(c.GC.sum())} successes={int(c.SC.sum())} "
        f"last event={fmt_time(c.last_event_time)} overtime={c.overtime:.1f} min",
        "utilization %: " + ", ".join(f"{k}={100 * v / wt:.1f}" for k, v in c.BT.items())
        + f", total={100 * sum(c.BT.values()) / wt:.1f}",
        f"mean delay={c.DS.sum() / max(c.DC.sum(), 1):.2f} min, "
        f"room play %={100 * c.PT.sum() / (len(ROOMS) * c.AT.sum()):.1f}, "
        "hint wait by F=" + ", ".join(
            f"{INDEPENDENCE_NAMES[f + 1]}:{c.HS[f] / c.HC[f]:.2f}" if c.HC[f] else
            f"{INDEPENDENCE_NAMES[f + 1]}:n/a" for f in range(3)),
    ]
    return "\n".join(lines)


# =============================================================================================
# EXPERIMENT DRIVER AND main()
# =============================================================================================

def run_experiment(n_weeks: int = N_WEEKS, master_seed: int = MASTER_SEED,
                   debug: bool = False) -> "pd.DataFrame":
    """Run ``n_weeks`` independent weeks under each policy (week k uses the same seed under
    both policies, each week fully re-initialized) and return the tidy per-week table.
    Invariant checks run in week 0 always, and in every week with ``debug``."""
    rows = []
    for week in range(n_weeks):
        for policy in POLICIES:
            c = run_week(week, policy, master_seed, debug=debug or week == 0)
            rows += week_to_rows(c, week, policy)
        if (week + 1) % 10 == 0:
            print(f"  simulated {week + 1}/{n_weeks} weeks x {len(POLICIES)} policies")
    return pd.DataFrame(rows)


def main() -> None:
    """Default: the full experiment (50 weeks x 2 policies) -> CSVs, 15 figures and the
    comparison table under ./results.  --trace-day / --check-weeks run the step-3 checks."""
    parser = argparse.ArgumentParser(description="Escape-room complex simulation (Group 18)")
    parser.add_argument("--weeks", type=int, default=N_WEEKS,
                        help=f"weeks per policy (default {N_WEEKS})")
    parser.add_argument("--debug", action="store_true",
                        help="run invariant checks after every event in every week")
    parser.add_argument("--trace-day", type=int, help="only write a one-day event trace for day D")
    parser.add_argument("--policy", choices=["base", "alt", "both"], default="both",
                        help="policy for --trace-day / --check-weeks")
    parser.add_argument("--week", type=int, default=0, help="week index (seed) for the trace")
    parser.add_argument("--check-weeks", type=int,
                        help="only run N full weeks with invariant checks")
    parser.add_argument("--seed", type=int, default=MASTER_SEED)
    parser.add_argument("--out", default="results")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    policies = ["base", "alt"] if args.policy == "both" else [args.policy]

    if args.trace_day:
        for pol in policies:
            trace: list[str] = [f"TRACE  policy={pol}  week={args.week}  day={args.trace_day} "
                                f"({DAY_NAMES[args.trace_day - 1]})  seed={args.seed}", ""]
            c = run_week(args.week, pol, args.seed, days=[args.trace_day], trace=trace,
                         debug=True)
            trace += ["", "RAW COUNTERS", _counters_summary(c)]
            path = out / f"trace_day{args.trace_day}_{pol}.txt"
            path.write_text("\n".join(trace), encoding="utf-8")
            print(f"[{pol}] trace written to {path} ({len(trace)} lines); all invariant "
                  f"checks passed")
            print(_counters_summary(c), "\n")
    if args.check_weeks:
        for w in range(args.check_weeks):
            for pol in policies:
                c = run_week(w, pol, args.seed, debug=True)
                print(f"week {w} [{pol}] OK\n{_counters_summary(c)}")
    if not args.trace_day and not args.check_weeks:
        print(f"Running {args.weeks} weeks x {len(POLICIES)} policies (seed {args.seed}) ...")
        df = run_experiment(args.weeks, args.seed, debug=args.debug)
        write_outputs(df, out)


if __name__ == "__main__":
    main()
