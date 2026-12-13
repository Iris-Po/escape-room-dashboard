"""
Dashboard_Group18.py -- live dashboard for the "A Matter of Time" escape-room simulation
==========================================================================================
Bonus part of Simulation 0571-3110 (Part A, Group 18).  It animates Simulation_Group18.py
through its read-only ``observer`` hook and never changes the model or writes a file, so
results/ stay identical.  A whole week is simulated once (cached) and the chosen day is cut
out of it: "week k, day d" here is day d of week k in results/ (same seeds).  Weeks are shown
as 1..50; internally they are the indices 0..49.

Layout
    Section 0  Theme, page set-up, logo.
    Section 1  Data layer: EventRecorder (one snapshot per event), record_week().
    Section 2  Derived analytics: ticker text and marks, policy divergences, Gantt segments,
               the JSON payloads of the players.
    Section 3  Players (HTML/JS, run in the browser): 3a floor, 3b policy race, 3c Gantt.
    Section 4  Header and the four views (Live floor, Policy race, Operator Gantt, Results).
    Section 5  main().

Run:  streamlit run Dashboard_Group18.py      (packages: requirements.txt)
Theme in .streamlit/config.toml; the Rubik font is bundled in static/fonts (works offline).
"""
from __future__ import annotations

import base64
import json
import math
from pathlib import Path

import pandas as pd
import streamlit as st
from PIL import Image, ImageFont

import Simulation_Group18 as S

ROOT = Path(__file__).resolve().parent
LOGO_PATH = ROOT / "docs" / "logo.png"


# =============================================================================================
# SECTION 0 -- THEME, COLOURS, PAGE SET-UP
# =============================================================================================
# One colour per policy, room state and operator task, used identically in every view.
# All colours were checked against the navy background (WCAG contrast >= 4.3:1).

THEME = {
    "bg": "#0B1526", "panel": "#13213A", "panel2": "#1A2B49", "border": "#2A3D63",
    "text": "#E8E3D6", "muted": "#9AA4B5", "gold": "#D9A441", "ink": "#0B1526",
}
POLICY_COLORS = {"base": "#4EA1FF", "alt": "#E24D8B"}
POLICY_NAMES = {"base": "Base policy", "alt": "Alternative policy"}
# room state D_r: 0 ready, 1 in game, 2 waiting for prep, 3 being prepped
ROOM_COLORS = {"ready": "#2BB673", "game": "#2EC4B6", "wait": "#EB6263", "prep": "#9887EF"}
# operator task A_i: 0 free, 1 briefing, 2 room prep, 3 hint giving
TASK_COLORS = {"free": "#8A94A6", "brief": "#2EC4B6", "prep": "#9887EF", "hint": "#D9A441"}


def _logo_b64() -> str:
    """The logo as base64 text for an inline <img> ('' if the file is missing)."""
    return base64.b64encode(LOGO_PATH.read_bytes()).decode() if LOGO_PATH.exists() else ""


def setup_page() -> None:
    """Page title and icon (logo); no sidebar (week and policy are chosen in the page header)."""
    icon = Image.open(LOGO_PATH) if LOGO_PATH.exists() else "⌛"
    st.set_page_config(page_title="A Matter of Time · Simulation dashboard", page_icon=icon,
                       layout="wide", initial_sidebar_state="collapsed")
    st.markdown(f"""
        <style>
          .block-container {{ padding-top: 1.1rem; padding-bottom: .5rem; }}
          /* the Streamlit top bar (Deploy / menu) is hidden so the header row can move up */
          [data-testid="stHeader"] {{ display:none; }}
          /* Week and Policy: identical 40 px controls, labels on one line */
          [data-testid="stNumberInputContainer"] {{ height:40px; }}
          [data-testid="stButtonGroup"] button {{ height:40px; min-height:40px; }}
          [data-testid="stWidgetLabel"] {{ min-height:1.4rem; margin-bottom:.25rem; }}
          [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"],
          [data-testid="stExpandSidebarButton"] {{ display:none; }}
          .titlebar {{ display:flex; align-items:center; gap:16px; }}
          .titlebar img {{ height:76px; border-radius:10px; border:1px solid {THEME['border']};
                           position:relative; z-index:1000; transform-origin:top left;
                           transition:transform .25s ease, box-shadow .25s ease; }}
          /* enlarge on hover: a transform, so the layout does not move */
          .titlebar img:hover {{ transform:scale(2.5); box-shadow:0 10px 30px rgba(0,0,0,.6); }}
          .titlebar h1 {{ font-size:1.5rem; font-weight:600; margin:0; padding:0;
                          color:{THEME['text']}; }}
          .titlebar .gold {{ color:{THEME['gold']}; }}
          /* logo intro (logo_intro): the header logo keeps its space but stays invisible
             until the intro has landed on it, or the script found the intro already shown
             (class amot-logo-ok); the intro element itself takes no room in the page */
          html:not(.amot-logo-ok) .titlebar img {{ visibility:hidden; }}
          [data-testid="stElementContainer"]:has(.amot-intro-js) {{ display:none; }}
          /* policy race: static "Base vs Alternative" in place of the policy toggle (same
             label line and 40 px height as the widgets) */
          .vs {{ margin-top:-16px; }}   /* a markdown block sits 16 px lower than a widget */
          .vs .vsl {{ font-size:14px; min-height:1.4rem; margin-bottom:.25rem; line-height:1.4rem; }}
          .vs .vsb {{ height:40px; display:flex; align-items:center; justify-content:center; gap:14px;
                      border:1px solid {THEME['border']}; border-radius:8px; font-size:14px; }}
          .vs .vsb i {{ display:inline-block; width:10px; height:10px; border-radius:50%;
                        margin-right:6px; vertical-align:0; }}
          .vs .vsb .m {{ color:{THEME['muted']}; }}
          /* results cards (view 4) */
          .rcs {{ display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:10px;
                  margin:2px 0 12px; }}
          .rc {{ background:{THEME['panel']}; border:1px solid {THEME['border']}; border-radius:10px;
                 padding:9px 11px; font-size:12px; line-height:1.45; }}
          .rc.sig {{ border-color:{THEME['gold']}; }}
          .rc .t {{ font-weight:600; font-size:13px; margin-bottom:3px; }}
          .rc span {{ color:{THEME['muted']}; font-size:11px; margin-left:4px; }}
          .rc i {{ display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:5px; }}
          .rc b {{ font-variant-numeric:tabular-nums; }}
          .rc .d {{ margin-top:3px; color:{THEME['muted']}; font-size:11px; }}
          .rc .d b {{ color:{THEME['text']}; }}
          .rc .v {{ font-size:11px; color:{THEME['muted']}; }}
          .rc.sig .v {{ color:{THEME['gold']}; font-weight:600; }}
          [data-testid="stImage"] img {{ border-radius:10px; }}
        </style>""", unsafe_allow_html=True)


# Logo intro, once per browser session: the logo is shown centred at 40% of the viewport height
# for 2 s, then flies into the header.  It is a fixed overlay over the invisible (but present)
# header logo, so nothing in the page moves; it reuses the header logo's image.
LOGO_INTRO_JS = r"""
<span class="amot-intro-js"></span>
<script>
(() => {
  const KEY = "amot_logo_intro_shown", HOLD = 2000, FLY = 900;
  const doc = window.document, root = doc.documentElement;
  const showLogo = () => root.classList.add("amot-logo-ok");      // reveal the header logo
  if (window.__amotIntro) return;              // a rerun while the intro of this page runs
  window.__amotIntro = true;
  let seen = false;
  try { seen = sessionStorage.getItem(KEY) === "1"; } catch (e) {}
  if (seen || (window.matchMedia && matchMedia("(prefers-reduced-motion: reduce)").matches))
    return showLogo();
  try { sessionStorage.setItem(KEY, "1"); } catch (e) {}
  const ov = doc.createElement("div");
  ov.id = "amot-intro";
  ov.style.cssText = "position:fixed;inset:0;z-index:100000;background:#0B1526;" +
    "transition:background-color .9s ease;pointer-events:auto";
  const img = doc.createElement("img");
  const size = Math.round(window.innerHeight * 0.40);
  img.style.cssText = `position:fixed;left:50%;top:50%;width:${size}px;height:${size}px;` +
    `margin:${-size / 2}px 0 0 ${-size / 2}px;border-radius:13%;opacity:0;` +
    "box-shadow:0 18px 60px rgba(0,0,0,.55);transform-origin:50% 50%;" +
    "transition:opacity .35s ease;will-change:transform,opacity";
  ov.appendChild(img); doc.body.appendChild(ov);
  const finish = () => { showLogo(); ov.remove(); };
  const header = () => doc.querySelector(".titlebar img");
  let tries = 0;
  (function waitLogo() {                      // the header logo carries the image source
    const h = header();
    if (h && h.complete && h.naturalWidth) {
      img.src = h.src;
      requestAnimationFrame(() => { img.style.opacity = "1"; });
      setTimeout(fly, HOLD);
    } else if (++tries < 200) setTimeout(waitLogo, 50);
    else finish();                            // no logo after 10 s: just remove the overlay
  })();
  function fly() {
    const h = header();
    if (!h) return finish();
    const a = img.getBoundingClientRect(), b = h.getBoundingClientRect();
    const k = b.width / a.width;
    const dx = (b.left + b.width / 2) - (a.left + a.width / 2);
    const dy = (b.top + b.height / 2) - (a.top + a.height / 2);
    img.style.transition = `transform ${FLY}ms cubic-bezier(.65,0,.35,1), box-shadow ${FLY}ms ease`;
    img.style.transform = `translate(${dx}px,${dy}px) scale(${k})`;
    img.style.boxShadow = "0 0 0 rgba(0,0,0,0)";
    ov.style.backgroundColor = "rgba(11,21,38,0)";
    ov.style.pointerEvents = "none";
    setTimeout(finish, FLY + 60);
  }
})();
</script>
"""


def logo_intro() -> None:
    """The logo intro (see LOGO_INTRO_JS); drawn on every run (it does nothing after the
    first time), so the page layout is the same on every run."""
    st.html(LOGO_INTRO_JS, unsafe_allow_javascript=True)


def title_bar() -> None:
    """Main-view title bar with the small logo."""
    b64 = _logo_b64()
    img = f'<img src="data:image/png;base64,{b64}"/>' if b64 else ""
    st.markdown(f"""<div class="titlebar">{img}
        <h1><span class="gold">A Matter of Time</span> · escape-room simulation</h1></div>""",
                unsafe_allow_html=True)


# =============================================================================================
# SECTION 1 -- DATA LAYER: record the simulation through the read-only observer hook
# =============================================================================================

def _r(x: float, nd: int = 3):
    """Round for JSON; NaN -> None (JSON null)."""
    return None if x is None or (isinstance(x, float) and math.isnan(x)) else round(float(x), nd)


def _entity_label(entity) -> str:
    """Display name of an event's entity (a group, room, operator or shift)."""
    if isinstance(entity, tuple):                    # shift-start key (day, shift)
        return f"{S.DAY_NAMES[entity[0] - 1]} {S.SHIFT_NAMES[entity[1]]}"
    return entity.name


# Positions of the fields in a snapshot (see EventRecorder).  Snapshots are kept as short lists
# because they are sent to the browser as JSON.
R_D, R_TR, R_OP, R_GROUP, R_SINCE = range(5)        # rooms
O_ID, O_TASK, O_GROUP, O_ROOM = range(4)            # operators (then N_i, W_i, Q_H, T_start)
O_JOB = slice(O_TASK, O_ROOM + 1)                   # (A_i, group, room) = the current task
G_ID, G_STATE, G_STAGE, G_HINT = range(4)           # groups (then I_g, ..., Y_g)
G_TSTART, G_Y = 5, 9
K_BT, K_WT = 6, 7                                   # counters sum(BT) and WT


class EventRecorder:
    """Observer for Simulation(observer=...): stores one compact snapshot per event and only
    READS the simulation.  frame = {t, c (event code, 0 = initial), e (entity label),
    R rooms, O active operators, G active groups, QB / QP queue ids, K counters}; the field
    positions are R_*, O_*, G_*, K_* above.  "since" times (start of the current stage, hint
    state or room state) are tracked here because the model does not need them."""

    def __init__(self):
        self.frames: list[dict] = []
        self.groups: dict[int, dict] = {}
        self.ops: dict[int, dict] = {}
        self._stage: dict = {}
        self._hint: dict = {}
        self._room: dict = {}
        self._active: set = set()

    def __call__(self, sim, ev) -> None:
        t = sim.T_now
        if ev is None:                               # before the first event: static data
            for g in sim.groups:
                self.groups[g.gid] = dict(n=g.n, L=g.L, F=g.F, r=g.r.rid, d=g.d, slot=g.slot,
                                          book=_r(g.T_book), arr=_r(g.T_arr))
        # operators (created at shift starts; leaving = disappearing from active_ops)
        O, now_active = [], set()
        for op in sim.active_ops:
            now_active.add(op.oid)
            if op.oid not in self.ops:
                self.ops[op.oid] = dict(shift=op.shift, day=op.shift_day, on=_r(op.T_on),
                                        end=_r(op.shift_end_time), left=None)
            jg = op.J.gid if isinstance(op.J, S.Group) else 0
            jr = op.J.rid if isinstance(op.J, S.Room) else 0
            O.append([op.oid, op.A, jg, jr, op.N, op.W, [g.gid for g in op.Q_H],
                      _r(op.T_start) if op.A else None])
        for oid in self._active - now_active:
            self.ops[oid]["left"] = _r(t)
        self._active = now_active
        # rooms
        R = []
        for room in sim.rooms:
            key = (room.D, room.I.oid if room.I else 0)
            st_ = self._room.get(room.rid)
            if st_ is None or st_[0] != key:
                st_ = self._room[room.rid] = [key, _r(t)]
            R.append([room.D, _r(room.T_r), key[1], room.G.gid if room.G else 0, st_[1]])
        # active groups: waiting in Q_B, or in some operator's L_i (briefing, briefed, playing)
        G = []
        for g in list(sim.Q_B) + [g for op in sim.active_ops for g in op.L]:
            s = self._stage.get(g.gid)
            if s is None or s[0] != g.S:
                s = self._stage[g.gid] = [g.S, _r(t)]
            h = self._hint.get(g.gid)
            if h is None or h[0] != g.H:
                h = self._hint[g.gid] = [g.H, _r(t)]
            G.append([g.gid, g.G, g.S, g.H, g.I.oid if g.I else 0, _r(g.T_start),
                      _r(g.T_stage), s[1], h[1], g.Y])
        c = sim.c
        self.frames.append(dict(
            t=_r(t), c=int(ev.code) if ev else 0, e=_entity_label(ev.entity) if ev else "",
            R=R, O=O, G=G, QB=[g.gid for g in sim.Q_B], QP=[e[2].rid for e in sim.Q_P],
            K=[int(c.GC.sum()), int(c.SC.sum()), int(c.DC.sum()), _r(c.DS.sum()),
               int(c.HC.sum()), _r(c.HS.sum(), 4), _r(sum(c.BT.values()), 4), _r(c.WT, 4)]))


def config_key(cfg: S.ModelConfig | None) -> tuple:
    """Hashable cache key of a ModelConfig (None = the report's values)."""
    cfg = cfg or S.DEFAULT_CONFIG
    return (cfg.morning_start, cfg.slot_len, tuple(cfg.ops_delta))


# Version of the snapshot format of EventRecorder.  It is part of the cache key of
# record_week(), so a running server never reuses recordings made by an older recorder
# (Streamlit only invalidates a cache when the cached function itself changes).
RECORDER_VERSION = 2          # 2 = K also holds sum(BT) and WT; O holds T_start


@st.cache_resource(max_entries=12, show_spinner="Simulating the week ...")
def record_week(week: int, policy: str, cfg_key: tuple = config_key(None),
                version: int = RECORDER_VERSION) -> dict:
    """Simulate one full week under ``policy`` with the observer attached (read-only) and
    return the event log.  Cached per (week, policy, config, recorder version)."""
    cfg = S.ModelConfig(morning_start=cfg_key[0], slot_len=cfg_key[1], ops_delta=cfg_key[2])
    rec = EventRecorder()
    S.run_week(week, policy, S.MASTER_SEED, observer=rec, config=cfg)
    return dict(frames=rec.frames, groups=rec.groups, ops=rec.ops)


# =============================================================================================
# SECTION 2 -- DERIVED ANALYTICS: ticker text and visual marks from consecutive snapshots
# =============================================================================================

def _hhmm(t: float) -> str:
    """Clock time 'HH:MM' of a simulation time."""
    m = t % S.DAY
    return f"{int(m // S.HOUR):02d}:{int(m % S.HOUR):02d}"


def _prep_changes(prev: dict, cur: dict, rooms, marks: list, lines: list,
                  interrupted: dict) -> set:
    """Room-prep interruptions and resumptions between two snapshots: adds marks and ticker
    lines, updates ``interrupted`` (room id -> interrupted operator); returns resumed rooms."""
    t, resumed = cur["t"], set()
    for rid, (pr, cr) in enumerate(zip(prev["R"], cur["R"]), start=1):
        pD, pI, cD, cI = pr[R_D], pr[R_OP], cr[R_D], cr[R_OP]
        # handover: the prep continues at once with another operator (+1 min on resume)
        handover = pD == S.D_PREP and cD == S.D_PREP and cI != pI
        if pD == S.D_PREP and (cD == S.D_WAIT_PREP or handover):
            left = cr[R_TR] - (S.PREP_RESUME_PENALTY if handover else 0)
            marks.append(dict(t=t, k="interrupt", r=rid, op=pI, left=_r(left, 2)))
            lines.append(f"op{pI} interrupts the prep of {rooms[rid - 1].short} for a "
                         f"hint ({left:.1f} min left)")
            interrupted[rid] = pI
        if cD == S.D_PREP and (pD != S.D_PREP or cI != pI) and rid in interrupted:
            orig = interrupted.pop(rid)
            marks.append(dict(t=t, k="resume", r=rid, op=cI, orig=orig, other=cI != orig))
            resumed.add(rid)
    return resumed


def _event_text(prev: dict, cur: dict, groups: dict, rooms) -> str:
    """Ticker text of the event that produced snapshot ``cur``."""
    code, e = cur["c"], cur["e"]
    gid = int(e[1:]) if e[:1] == "g" and e[1:].isdigit() else None
    pg = {g[G_ID]: g for g in prev["G"]}
    cg = {g[G_ID]: g for g in cur["G"]}
    Ev = S.Ev
    if code == Ev.ARRIVAL:
        s = groups[gid]
        return f"{e} arrives ({s['n']} players) for {rooms[s['r'] - 1].short}, booked {_hhmm(s['book'])}"
    if code == Ev.BRIEFING_END:
        return f"briefing of {e} ends"
    if code == Ev.STAGE_END:
        return f"{e} completes stage {pg[gid][G_STAGE]}"
    if code == Ev.HINT_REQUEST:
        return f"{e} asks for a hint"
    if code == Ev.HINT_OFFER:
        ok = gid in cg and cg[gid][G_HINT] > S.H_NONE
        return f"hint offer to {e}: {'accepted' if ok else 'refused'}"
    if code == Ev.HINT_END:
        return f"hint to {e} ends"
    if code == Ev.GAME_END:
        if gid in cg:                    # still playing: the game ends when the hint ends
            return f"{e}: {S.GAME_LIMIT} minutes over during a hint, game ends when it ends"
        return f"{e} escaped! 🎉" if pg[gid][G_Y] == 1 else f"{e}: time's up ⌛"
    if code == Ev.PREP_END:
        return f"prep of {e} done"
    if code == Ev.SHIFT_START:
        old = {o[O_ID] for o in prev["O"]}
        new = [o[O_ID] for o in cur["O"] if o[O_ID] not in old]
        return f"{e} shift starts: " + ", ".join(f"op{o}" for o in new)
    return f"scheduled end of {e}'s shift"                       # Ev.SHIFT_END


def _operator_lines(prev: dict, cur: dict, rooms, resumed: set) -> list[str]:
    """Ticker lines for operators that start a task or leave inside the event."""
    lines = []
    po = {o[O_ID]: o for o in prev["O"]}
    for o in cur["O"]:
        p = po.get(o[O_ID])
        if o[O_TASK] and (p is None or p[O_JOB] != o[O_JOB]):
            if o[O_TASK] == S.A_BRIEF:
                lines.append(f"op{o[O_ID]} starts briefing g{o[O_GROUP]}")
            elif o[O_TASK] == S.A_PREP:
                verb = "resumes (+1 min)" if o[O_ROOM] in resumed else "starts"
                lines.append(f"op{o[O_ID]} {verb} the prep of {rooms[o[O_ROOM] - 1].short}")
            elif o[O_TASK] == S.A_HINT:
                lines.append(f"op{o[O_ID]} gives a hint to g{o[O_GROUP]}")
    cur_ids = {o[O_ID] for o in cur["O"]}
    return lines + [f"op{oid} leaves" for oid in po if oid not in cur_ids]


def derive(frames: list[dict], groups: dict, rooms) -> tuple[list[list[str]], list[dict]]:
    """Compare consecutive snapshots; return (ticker lines per frame, marks for the player).
    Marks: interrupt / resume (room prep), escape / timeout (game end)."""
    descs, marks = [[]], []
    interrupted: dict[int, int] = {}
    for prev, cur in zip(frames, frames[1:]):
        lines: list[str] = []
        resumed = _prep_changes(prev, cur, rooms, marks, lines, interrupted)
        cg = {g[G_ID] for g in cur["G"]}
        for g in prev["G"]:                          # game ends: the group leaves the floor
            if g[G_STATE] == S.G_PLAYING and g[G_ID] not in cg:
                marks.append(dict(t=cur["t"], k="escape" if g[G_Y] == 1 else "timeout",
                                  r=groups[g[G_ID]]["r"], g=g[G_ID]))
        lines.insert(0, _event_text(prev, cur, groups, rooms))
        descs.append(lines + _operator_lines(prev, cur, rooms, resumed))
    return descs, marks


PLAY_FROM = 570          # the time-of-day axis starts at 09:30 (early groups arrive before 10:00)
PLAY_TO = 1410           # ... and ends at 23:30 (end of the evening shift), or later if needed


def day_data(rec: dict, day: int) -> dict:
    """One day for the player: the day's frames (preceded by the state at the start of the
    day, which the day KPIs are measured from), ticker lines, marks, groups and operators.
    Playback range [t0, t1] = [09:30, 23:30], widened if an event falls outside it."""
    frames = rec["frames"]
    lo, hi = S.DAY * (day - 1), S.DAY * day
    idx = [i for i, f in enumerate(frames) if f["c"] and lo <= f["t"] < hi]
    before = (idx[0] if idx else next((i for i, f in enumerate(frames) if f["t"] >= lo),
                                      len(frames))) - 1
    day_frames = [frames[max(0, before)]] + [frames[i] for i in idx]
    descs, marks = derive(day_frames, rec["groups"], S.ROOMS)
    out_frames = []
    for f, d in zip(day_frames, descs):
        g = {k: v for k, v in f.items() if k != "e"}
        g["x"] = d
        out_frames.append(g)
    first = day_frames[1]["t"] if idx else lo + PLAY_FROM
    last = day_frames[-1]["t"] if idx else lo + PLAY_FROM
    return dict(
        day=day, dayName=S.DAY_NAMES[day - 1], dayStart=lo,
        t0=min(lo + PLAY_FROM, first - 1), t1=max(lo + PLAY_TO, last + 1),
        groups={str(k): v for k, v in rec["groups"].items() if v["d"] == day},
        ops={str(k): v for k, v in rec["ops"].items() if v["day"] == day},
        frames=out_frames, marks=marks)


def decisions(frames: list[dict]) -> dict:
    """The decisions of one run in one day, read from its snapshots (for view 2):
      brief[g]    = (t, operator)        who briefed group g
      hints[g]    = [(t, operator), ...] who gave group g its 1st, 2nd, ... hint
      start[g]    = T_start              when group g's game started
      prep[(r,g)] = dict(t, ops, intr, ti) the room prep of room r after group g left it
                    (g = 0: before the first game): operators in order, number of
                    interruptions and the time of the first one."""
    brief, hints, start, prep = {}, {}, {}, {}
    last_group = {}                                  # room id -> group that played in it last
    for prev, cur in zip(frames, frames[1:]):
        t = cur["t"]
        po = {o[O_ID]: o for o in prev["O"]}
        for g in cur["G"]:
            if g[G_STATE] == S.G_PLAYING and g[G_ID] not in start:
                start[g[G_ID]] = g[G_TSTART]
        for rid, (pr, cr) in enumerate(zip(prev["R"], cur["R"]), start=1):
            if cr[R_D] == S.D_GAME:
                last_group[rid] = cr[R_GROUP]
            key = (rid, last_group.get(rid, 0))
            interrupted = cr[R_D] == S.D_WAIT_PREP or (cr[R_D] == S.D_PREP and cr[R_OP] != pr[R_OP])
            if pr[R_D] == S.D_PREP and interrupted:
                p = prep.setdefault(key, dict(t=t, ops=[], intr=0, ti=None))
                p["intr"] += 1
                p["ti"] = p["ti"] if p["ti"] is not None else t
        for o in cur["O"]:
            p = po.get(o[O_ID])
            if p is not None and p[O_JOB] == o[O_JOB]:
                continue                             # same task as before
            if o[O_TASK] == S.A_BRIEF and o[O_GROUP] not in brief:
                brief[o[O_GROUP]] = (t, o[O_ID])
            elif o[O_TASK] == S.A_HINT:
                hints.setdefault(o[O_GROUP], []).append((t, o[O_ID]))
            elif o[O_TASK] == S.A_PREP:
                key = (o[O_ROOM], last_group.get(o[O_ROOM], 0))
                prep.setdefault(key, dict(t=t, ops=[], intr=0, ti=None))["ops"].append(o[O_ID])
    return dict(brief=brief, hints=hints, start=start, prep=prep)


DIV_BRIEF, DIV_PREP, DIV_HINT, DIV_START = 1, 2, 3, 4
DIVERGENCE_TYPES = {DIV_BRIEF: "briefed by a different operator", DIV_PREP: "room prep differs",
                    DIV_HINT: "hint from a different operator",
                    DIV_START: "game starts at a different time"}
ONE_SECOND = 1 / 60                                  # in minutes


def _brief_divergences(b: dict, a: dict, groups: dict) -> list[dict]:
    """Type 1: a group is briefed by a different operator."""
    out = []
    for g in sorted(set(b["brief"]) & set(a["brief"])):
        (tb, ob), (ta, oa) = b["brief"][g], a["brief"][g]
        if ob != oa:
            out.append(dict(t=min(tb, ta), k=DIV_BRIEF, g=g, r=groups[g]["r"], ob=ob, oa=oa,
                            txt=f"g{g} briefed by op{ob} (Base) vs op{oa} (Alt)"))
    return out


def _prep_divergences(b: dict, a: dict, rooms) -> list[dict]:
    """Type 2: a room prep is started or resumed by a different operator, or interrupted on
    one side only."""
    out = []
    for key in sorted(set(b["prep"]) | set(a["prep"])):
        pb, pa = b["prep"].get(key), a["prep"].get(key)
        if not pb or not pa or not pb["ops"] or not pa["ops"]:
            continue                                 # the prep has not happened on one side
        r, g = key
        what = f"prep of {rooms[r - 1].short} ({f'after g{g}' if g else 'before the first game'})"
        ob, oa = pb["ops"][0], pa["ops"][0]
        if ob != oa:
            out.append(dict(t=min(pb["t"], pa["t"]), k=DIV_PREP, g=g, r=r, ob=ob, oa=oa,
                            txt=f"{what} by op{ob} (Base) vs op{oa} (Alt)"))
        elif pb["intr"] != pa["intr"]:
            side = "Base" if pb["intr"] > pa["intr"] else "Alt"
            ti = pb["ti"] if side == "Base" else pa["ti"]
            out.append(dict(t=ti, k=DIV_PREP, g=g, r=r, ob=ob, oa=oa,
                            txt=f"{what} interrupted on {side} only ({pb['intr']} vs {pa['intr']})"))
        elif pb["ops"] != pa["ops"]:
            out.append(dict(t=min(pb["ti"] or pb["t"], pa["ti"] or pa["t"]), k=DIV_PREP, g=g,
                            r=r, ob=pb["ops"][-1], oa=pa["ops"][-1],
                            txt=f"{what} resumed by op{pb['ops'][-1]} (Base) vs "
                                f"op{pa['ops'][-1]} (Alt)"))
    return out


def _hint_divergences(b: dict, a: dict, groups: dict) -> list[dict]:
    """Type 3: the k-th hint of a group is given by a different operator."""
    out = []
    for g in sorted(set(b["hints"]) & set(a["hints"])):
        for k, ((tb, ob), (ta, oa)) in enumerate(zip(b["hints"][g], a["hints"][g]), start=1):
            if ob != oa:
                out.append(dict(t=min(tb, ta), k=DIV_HINT, g=g, r=groups[g]["r"], ob=ob, oa=oa,
                                txt=f"hint {k} of g{g} from op{ob} (Base) vs op{oa} (Alt)"))
    return out


def _start_divergences(b: dict, a: dict, groups: dict) -> list[dict]:
    """Type 4: a group's game starts more than one second apart."""
    out = []
    for g in sorted(set(b["start"]) & set(a["start"])):
        tb, ta = b["start"][g], a["start"][g]
        if abs(tb - ta) > ONE_SECOND:
            out.append(dict(t=min(tb, ta), k=DIV_START, g=g, r=groups[g]["r"], ob=0, oa=0,
                            txt=f"g{g}'s game starts {_hhmm(tb)} (Base) vs {_hhmm(ta)} (Alt)"))
    return out


def divergences(fb: list[dict], fa: list[dict], groups: dict, rooms) -> list[dict]:
    """Decisions that differ between the base run (fb) and the alternative run (fa) of the
    same day (same seeds), as dicts (t, k = type, g, r, ob, oa, txt, tick), sorted by time.
    t = the earlier of the two moments; tick = first divergence of its subject (the room for
    type 2, else the group): only these are marked on the time bar, all are logged."""
    b, a = decisions(fb), decisions(fa)
    out = (_brief_divergences(b, a, groups) + _prep_divergences(b, a, rooms)
           + _hint_divergences(b, a, groups) + _start_divergences(b, a, groups))
    out.sort(key=lambda d: (d["t"], d["k"]))
    seen = set()
    for d in out:
        subject = ("r", d["r"]) if d["k"] == DIV_PREP else ("g", d["g"])
        d["tick"] = subject not in seen
        seen.add(subject)
        d["t"] = _r(d["t"])
    return out


@st.cache_data(max_entries=8, show_spinner="Simulating both policies ...")
def race_payload(week: int, cfg_key: tuple = config_key(None),
                 version: int = RECORDER_VERSION) -> str:
    """JSON payload of a whole week for the policy race: both runs of every day (same seeds)
    and the divergences between them."""
    rb, ra = (record_week(week, "base", cfg_key, RECORDER_VERSION),
              record_week(week, "alt", cfg_key, RECORDER_VERSION))
    days = []
    for d in range(1, len(S.DAY_NAMES) + 1):
        db, da = day_data(rb, d), day_data(ra, d)
        div = divergences(db["frames"], da["frames"], rb["groups"], S.ROOMS)
        side = lambda x: dict(frames=[{k: v for k, v in f.items() if k != "x"}
                                      for f in x["frames"]], marks=x["marks"], ops=x["ops"])
        days.append(dict(day=d, dayName=db["dayName"], t0=min(db["t0"], da["t0"]),
                         t1=max(db["t1"], da["t1"]), groups=db["groups"],
                         base=side(db), alt=side(da), div=div))
    payload = dict(
        week=week, names=POLICY_NAMES, pcolors=POLICY_COLORS,
        rooms=[dict(name=s.name, short=s.short, diff=s.difficulty, cmin=s.c_min, cmax=s.c_max)
               for s in S.ROOMS],
        days=days, types=DIVERGENCE_TYPES,
        colors=dict(**ROOM_COLORS, **{"t_" + k: v for k, v in TASK_COLORS.items()}, **THEME),
    )
    return json.dumps(payload, separators=(",", ":"))


@st.cache_data(max_entries=24, show_spinner=False)
def week_payload(week: int, policy: str, cfg_key: tuple = config_key(None),
                 version: int = RECORDER_VERSION) -> str:
    """JSON payload of a whole week for the player (all 7 days, so that the day buttons and
    the automatic advance to the next day work inside the player without a rerun)."""
    rec = record_week(week, policy, cfg_key, RECORDER_VERSION)
    payload = dict(
        week=week, policy=policy, policyName=POLICY_NAMES[policy],
        policyColor=POLICY_COLORS[policy],
        rooms=[dict(name=s.name, short=s.short, diff=s.difficulty, cmin=s.c_min, cmax=s.c_max)
               for s in S.ROOMS],
        days=[day_data(rec, d) for d in range(1, len(S.DAY_NAMES) + 1)],
        colors=dict(**ROOM_COLORS, **{"t_" + k: v for k, v in TASK_COLORS.items()}, **THEME),
    )
    return json.dumps(payload, separators=(",", ":"))


def gantt_day(rec: dict, day: int) -> dict:
    """One day for the operator Gantt (view 3), read from the snapshots of record_week():
      rows  = one per operator of the day: id, shift, on (shift start), end (scheduled end),
              left (actual leaving time), segs = [[start, end, task A_i, group id, room id]]
              (one segment per task segment, an interrupted prep = two segments, as in BT)
      steps = [[t, busy operators, operators on duty]] at every change (step function)
      K0/K1 = the model's counters sum(BT), WT at the start / end of the day (for checks).
    Per-operator utilization = busy time / time on duty (shift start until leaving), so the
    total over the operators is exactly the model's sum(BT) / WT."""
    dd = day_data(rec, day)
    frames = dd["frames"]
    rows = {int(k): dict(id=int(k), shift=v["shift"], on=v["on"], end=v["end"], left=v["left"],
                         segs=[]) for k, v in dd["ops"].items()}
    open_seg: dict[int, list] = {}
    steps = []
    for prev, cur in zip(frames, frames[1:]):
        t = cur["t"]
        po = {o[O_ID]: o for o in prev["O"]}
        co = {o[O_ID]: o for o in cur["O"]}
        for oid in set(po) | set(co):
            p, c = po.get(oid), co.get(oid)
            ps = tuple(p[O_JOB]) if p and p[O_TASK] else None
            cs = tuple(c[O_JOB]) if c and c[O_TASK] else None
            if ps != cs:
                if oid in open_seg:                       # the running segment ends
                    seg = open_seg.pop(oid)
                    seg[1] = t
                if cs is not None and oid in rows:        # a new segment starts
                    seg = [t, None, cs[0], cs[1], cs[2]]
                    rows[oid]["segs"].append(seg)
                    open_seg[oid] = seg
        busy, on = sum(1 for o in cur["O"] if o[O_TASK]), len(cur["O"])
        if not steps or steps[-1][1:] != [busy, on]:
            steps.append([t, busy, on])
    for seg in open_seg.values():                         # (not expected: all tasks end)
        seg[1] = frames[-1]["t"]
    rows = sorted(rows.values(), key=lambda r: (r["shift"], r["on"], r["id"]))
    k0, k1 = frames[0]["K"], frames[-1]["K"]
    return dict(day=day, dayName=dd["dayName"], t0=dd["t0"], t1=dd["t1"], rows=rows,
                steps=steps, K0=[k0[K_BT], k0[K_WT]], K1=[k1[K_BT], k1[K_WT]])


@st.cache_data(max_entries=24, show_spinner=False)
def gantt_payload(week: int, policy: str, cfg_key: tuple = config_key(None),
                  version: int = RECORDER_VERSION) -> str:
    """JSON payload of a whole week for the operator Gantt (all 7 days)."""
    rec = record_week(week, policy, cfg_key, RECORDER_VERSION)
    payload = dict(week=week, policy=policy, policyName=POLICY_NAMES[policy],
                   policyColor=POLICY_COLORS[policy],
                   rooms=[dict(name=s.name, short=s.short) for s in S.ROOMS],
                   days=[gantt_day(rec, d) for d in range(1, len(S.DAY_NAMES) + 1)],
                   colors=dict(**{"t_" + k: v for k, v in TASK_COLORS.items()}, **THEME))
    return json.dumps(payload, separators=(",", ":"))


# =============================================================================================
# SECTION 3 -- ANIMATED PLAYER (HTML / SVG / JavaScript, runs in the browser)
# =============================================================================================
# Each player gets the pre-computed WEEK and animates it in the browser: a playback clock t
# (simulated minutes) advances at "speed" minutes per second and the state shown is the last
# snapshot with time <= t.  Nothing is re-simulated during playback.

# Shared core of the three players: the control-bar style and the JavaScript helpers (time
# format, speed, play state, day buttons, state kept in sessionStorage).  player_html()
# inserts it at /*__CORE_CSS__*/ and //__CORE_JS__ of each template.
PLAYER_CORE_CSS = r"""
:root{--bg:#0B1526;--panel:#13213A;--panel2:#1A2B49;--border:#2A3D63;--text:#E8E3D6;
      --muted:#9AA4B5;--gold:#D9A441;--ink:#0B1526;}
@font-face{font-family:"Rubik";src:url("/app/static/fonts/Rubik-VariableFont_wght.ttf")
  format("truetype");font-weight:300 900;font-display:swap}
/* fixed layout inside a fixed-height iframe: nothing resizes the page during playback */
*{box-sizing:border-box} html,body{margin:0;overflow:hidden;background:var(--bg);color:var(--text);
  font-family:"Rubik",system-ui,sans-serif;font-size:12px}
button,input{font-family:inherit}
/* ---- control bar */
#bar{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:7px 10px}
.row{display:flex;align-items:center;gap:12px} .row+.row{margin-top:6px}
#clock{font-variant-numeric:tabular-nums;min-width:132px;white-space:nowrap}
#clock .d{color:var(--gold);font-weight:700;font-size:14px;margin-right:5px}
#clock .h{font-size:20px;font-weight:700}
button{background:var(--panel2);color:var(--text);border:1px solid var(--border);
  border-radius:7px;padding:5px 11px;font-size:12.5px;cursor:pointer;white-space:nowrap}
button:hover{border-color:var(--gold)}
button.on{background:var(--gold);color:var(--ink);border-color:var(--gold);font-weight:700}
.ctl{display:flex;flex-direction:column;gap:1px}
.ctl .lbl{color:var(--muted);font-size:11px;display:flex;justify-content:space-between;gap:8px}
.ctl .lbl b{color:var(--text);font-weight:600}
input[type=range]{accent-color:#D9A441;margin:0}
#speed{width:130px} #tod{flex:1;min-width:200px} #scrub{width:100%}
#days{display:flex;gap:4px} #days button{padding:3px 10px;min-width:44px}
.chk{color:var(--muted);font-size:12px;display:flex;align-items:center;gap:5px;cursor:pointer}
.chk input{accent-color:#D9A441} .grow{flex:1}
.pol{font-weight:700;padding:3px 10px;border-radius:12px;color:var(--ink);font-size:12px;white-space:nowrap}
"""

PLAYER_CORE_JS = r"""
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const $ = (id) => document.getElementById(id);
const pad = (x) => String(x).padStart(2, "0");
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
function hhmm(t) { const m = ((t % 1440) + 1440) % 1440; return pad(Math.floor(m / 60)) + ":" + pad(Math.floor(m % 60)); }
function mmss(x) { x = Math.max(0, x); return pad(Math.floor(x)) + ":" + pad(Math.floor((x % 1) * 60)); }
const speedOf = () => 0.25 * Math.pow(480, $("speed").value / 100);   // simulated minutes per second
function showSpeed() { const s = speedOf(); $("speedlbl").textContent = (s < 10 ? s.toFixed(1) : s.toFixed(0)) + " min/s"; }
function setPlaying(p) { playing = p; $("play").textContent = p ? "❚❚ Pause" : "▶ Play"; $("play").classList.toggle("on", p); }
function initDayButtons() {                    // calls the player's loadDay(d)
  $("days").innerHTML = DAYS.map((n, i) => `<button data-d="${i + 1}" title="${W.days[i].dayName}">${n}</button>`).join("");
  $("days").onclick = (e) => { const b = e.target.closest("button"); if (b) loadDay(+b.dataset.d); };
}
document.addEventListener("keydown", e => { if (e.code === "Space") { e.preventDefault(); $("play").click(); } });
// day, time, speed and auto-advance survive Streamlit re-renders (sessionStorage, key KEY)
function save() { try { sessionStorage.setItem(KEY, JSON.stringify({ week: W.week, day: dayNo, t, speed: $("speed").value, auto: $("auto").checked })); } catch (e) {} }
function restore() {                           // the saved state (or null); applies speed / auto
  let saved = null; try { saved = JSON.parse(sessionStorage.getItem(KEY)); } catch (e) {}
  if (saved) { $("speed").value = saved.speed; $("auto").checked = saved.auto; }
  showSpeed();
  return saved;
}
"""


PLAYER_HTML = r"""
<!DOCTYPE html><html><head><meta charset="utf-8"><style>
/*__CORE_CSS__*/
html,body{font-size:13px}
/* ---- legend */
#legend{display:flex;flex-wrap:wrap;align-items:center;gap:4px 28px;margin:9px 4px 0;
  color:var(--muted);font-size:11px}
#legend .lg{display:flex;align-items:center;gap:16px}
#legend .h{color:var(--text);font-weight:600}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;
  vertical-align:-1px}
/* ---- floor: ONE 5-column grid for the room tiles and the areas below them */
#floor{position:relative;margin-top:12px}
#grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px 12px}
.tile{position:relative;background:var(--panel);border:1px solid var(--border);
  border-top:4px solid #888;border-radius:10px;padding:9px 11px;height:224px;overflow:hidden}
/* header block: min-height = a 2-line room name, so the dividers line up across the tiles */
.head{min-height:58px;padding-bottom:6px;margin-bottom:6px;border-bottom:1px solid var(--border)}
.hdr{display:flex;align-items:flex-start;justify-content:space-between;gap:6px}
.hdr .nm{font-weight:600;font-size:13.5px;line-height:1.2}
.badge{flex:none;padding:1px 8px;border-radius:9px;color:var(--ink);font-weight:700;
  font-size:10.5px;line-height:16px;white-space:nowrap}
.meta{color:var(--muted);font-size:11px;margin-top:1px} .stars{color:var(--gold);letter-spacing:1px}
.body{line-height:1.38}
.grp{font-weight:600} .small{color:var(--muted);font-size:11px}
.stages{display:flex;gap:3px;margin:4px 0 1px}
.seg{flex:1;height:7px;background:var(--panel2);border-radius:4px;overflow:hidden;
  border:1px solid var(--border)} .seg i{display:block;height:100%;background:#2EC4B6}
.hgrow{display:flex;align-items:center;gap:8px;margin-top:3px}
.cd{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.1}
.bar{height:8px;background:var(--panel2);border-radius:4px;overflow:hidden;margin:5px 0;
  border:1px solid var(--border)} .bar i{display:block;height:100%}
.hint{margin-top:3px;font-size:11.5px;padding-right:34px}
.spot{position:absolute;right:10px;bottom:10px;width:30px;height:30px}
.flash{position:absolute;left:6px;right:42px;bottom:6px;padding:4px 7px;border-radius:7px;
  font-size:11.5px;font-weight:600;background:rgba(11,21,38,.94);border:1px solid var(--gold)}
.flash.bad{border-color:#EB6263} .flash.good{border-color:#2BB673}
/* areas: small min-height, grow only with content; items sit side by side and wrap.
   They grow INSIDE the fixed-height player (only the KPI row moves down), so the page itself
   never resizes. */
.zone{background:var(--panel);border:1px solid var(--border);border-radius:10px;
  padding:6px 9px 4px;min-height:62px}
.zone h4{margin:0 0 4px;font-size:10.5px;color:var(--gold);font-weight:700;letter-spacing:.3px}
.chip{display:inline-block;margin:1px 3px 2px 0;padding:1px 7px;border-radius:9px;
  background:var(--panel2);border:1px solid var(--border);font-size:11px}
.slot{display:inline-block;width:31px;height:31px;vertical-align:top;margin:0 2px 2px 0}
.desk{display:flex;flex-wrap:wrap;gap:2px 8px}
.deskitem{display:flex;align-items:center;gap:4px}
.deskitem .chip{margin:0}
#ops{position:absolute;left:0;top:0;width:0;height:0}
.op{position:absolute;left:0;top:0;width:30px;height:30px;transition:transform .6s ease,
  opacity .6s;z-index:5}
.op .av{width:30px;height:30px;border-radius:50%;display:flex;align-items:center;
  justify-content:center;font-weight:800;color:var(--ink);font-size:11px;
  border:2px solid var(--bg);box-shadow:0 0 0 1px rgba(255,255,255,.25)}
.op .tag{position:absolute;right:-5px;top:-5px;background:var(--bg);color:var(--text);
  border:1px solid var(--border);border-radius:7px;font-size:9px;padding:0 3px}
.op.hinting .av{box-shadow:0 0 0 3px #D9A441,0 0 12px #D9A441}
.op{cursor:help}
#tip{position:absolute;left:0;top:0;z-index:20;display:none;pointer-events:none;width:270px;
  background:#0E1A2E;border:1px solid var(--gold);border-radius:9px;padding:7px 10px;
  font-size:11.5px;line-height:1.45;box-shadow:0 6px 18px rgba(0,0,0,.45)}
#tip b{color:var(--gold)} #tip .k{color:var(--muted)}
#fx{position:absolute;left:0;top:0;pointer-events:none;z-index:9}
/* ---- KPIs and event ticker */
#bottom{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:12px;margin-top:14px}
#kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
.kpi{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;
  height:84px;overflow:hidden}
.kpi .v{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.2}
.kpi .k{color:var(--muted);font-size:10.5px;line-height:1.25}
#ticker{background:var(--panel);border:1px solid var(--border);border-radius:10px;
  padding:7px 11px;height:84px;overflow:hidden;font-size:11.5px;line-height:17px}
#ticker .tt{color:var(--gold);font-variant-numeric:tabular-nums;margin-right:6px}
</style></head><body>
<div id="bar">
  <div class="row">
    <div id="clock"><span class="d" id="cday"></span><span class="h" id="ctime"></span></div>
    <button id="play" title="Play / pause (space bar)">▶ Play</button>
    <button id="step" title="Jump to the next event">⏭ Step</button>
    <div class="ctl"><div class="lbl"><b>Speed</b><span id="speedlbl"></span></div>
      <input type="range" id="speed" min="0" max="100" value="42"
             title="Simulated minutes per real second"></div>
    <div class="ctl" id="tod"><div class="lbl"><b>Time of day</b><span>drag to jump</span></div>
      <input type="range" id="scrub" step="0.05"></div>
  </div>
  <div class="row">
    <div id="days"></div>
    <label class="chk" title="When a day ends during playback, continue with the next day">
      <input type="checkbox" id="auto" checked> auto-advance days</label>
    <span class="grow"></span><span class="pol" id="pol"></span>
  </div>
</div>
<div id="legend"></div>
<div id="floor">
  <div id="grid">
    <div class="zone" id="zlobby"><h4>STAFF LOBBY · FREE OPERATORS</h4><div id="lobby"></div></div>
    <div class="zone"><h4>WAITING FOR BRIEFING · Q_B</h4><div id="qb"></div></div>
    <div class="zone"><h4>BRIEFING DESK</h4><div id="desk"></div></div>
    <div class="zone"><h4>BRIEFED · WAITING FOR ROOM</h4><div id="briefed"></div></div>
    <div class="zone"><h4>PREP QUEUE · Q_P</h4><div id="qp"></div></div>
  </div>
  <div id="ops"></div>
  <div id="tip"></div>
  <canvas id="fx"></canvas>
</div>
<div id="bottom"><div id="kpis"></div><div id="ticker"></div></div>
<script>
const W = __DATA__;                            // the whole week: W.days[0..6]
const C = W.colors;
const ROOM_COL = [C.ready, C.game, C.wait, C.prep];
const ROOM_TXT = ["Ready", "In game", "Waiting for prep", "Being prepped"];
const TASK_COL = [C.t_free, C.t_brief, C.t_prep, C.t_hint];
const TASK_TXT = ["free", "briefing", "prepping a room", "giving a hint"];
const SKILL = ["", "Beginners", "Experienced", "Experts"];
const INDEP = ["", "low", "medium", "high"];
const DIFF = ["", "easy", "medium", "hard"];
//__CORE_JS__

// ---------------------------------------------------------------- per-day data (set by loadDay)
let D = null, dayNo = 1, T = [], roomGroups = [], finishTime = {};
function frameIndex(t) {                      // last frame with time <= t
  let lo = 0, hi = T.length - 1;
  if (t < T[0]) return 0;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (T[mid] <= t) lo = mid; else hi = mid - 1; }
  return lo;
}

// ---------------------------------------------------------------- hourglass (SVG)
function hourglass(frac, color) {             // frac = share of the 60 minutes remaining
  frac = clamp(frac, 0, 1);
  const h = 24 * Math.sqrt(frac), e = 24 * Math.sqrt(frac);
  const top = `${18 - 16 * h / 24},${28 - h} ${18 + 16 * h / 24},${28 - h} 18,28`;
  const bot = `2,54 34,54 ${18 + 16 * e / 24},${30 + e} ${18 - 16 * e / 24},${30 + e}`;
  const stream = frac > 0 && frac < 1 ? `<line x1="18" y1="28" x2="18" y2="${30 + e}" stroke="${color}" stroke-width="1.2" stroke-dasharray="2 2"/>` : "";
  return `<svg width="24" height="38" viewBox="0 0 36 58">
    <polygon points="${top}" fill="${color}"/><polygon points="${bot}" fill="${color}"/>${stream}
    <path d="M2 4 L34 4 L19.5 29 L34 54 L2 54 L16.5 29 Z" fill="none" stroke="#D9A441" stroke-width="2"/>
    <line x1="0" y1="3" x2="36" y2="3" stroke="#D9A441" stroke-width="3"/>
    <line x1="0" y1="55" x2="36" y2="55" stroke="#D9A441" stroke-width="3"/></svg>`;
}

// ---------------------------------------------------------------- the floor
class Floor {
  constructor() {
    this.opEls = {}; this.particles = []; this.markPtr = 0;
    const grid = $("grid"), first = grid.firstElementChild;
    W.rooms.forEach((r, k) => {               // room tiles = first row of the shared grid
      const el = document.createElement("div");
      el.className = "tile"; el.id = "tile" + (k + 1);
      el.innerHTML = `<div class="head"><div class="hdr"><div class="nm">${r.name}</div><span class="badge"></span></div>
        <div class="meta"><span class="stars">${"★".repeat(r.diff)}${"☆".repeat(3 - r.diff)}</span>
        ${DIFF[r.diff]} · ${r.cmin}–${r.cmax} players</div></div>
        <div class="dyn"></div><div class="spot" id="spot${k + 1}"></div>`;
      grid.insertBefore(el, first);
    });
    this.canvas = $("fx"); this.ctx = this.canvas.getContext("2d");
  }
  setDay(d) {                                  // new day: operators of the old day disappear
    this.d = d; this.roomMarks = W.rooms.map((_, k) => d.marks.filter(m => m.r === k + 1));
    for (const id in this.opEls) this.opEls[id].remove();
    this.opEls = {}; this.particles = [];
  }

  // ---- marks: effects fire when the playback clock passes them
  seek(t) { this.markPtr = this.d.marks.findIndex(m => m.t > t); if (this.markPtr < 0) this.markPtr = this.d.marks.length; }
  fire(t, playing, speed) {
    const ms = this.d.marks;
    while (this.markPtr < ms.length && ms[this.markPtr].t <= t) {
      const m = ms[this.markPtr++];
      if (playing && t - m.t < Math.max(3, speed * 1.5) && m.k === "escape") this.confetti(m.r);
    }
  }
  confetti(rid) {
    const f = $("floor").getBoundingClientRect(), r = $("tile" + rid).getBoundingClientRect();
    const x = r.left - f.left + r.width / 2, y = r.top - f.top + 60;
    const cols = ["#D9A441", "#2EC4B6", "#2BB673", "#E24D8B", "#4EA1FF", "#F2E6C9"];
    for (let i = 0; i < 90; i++) {
      const a = Math.random() * Math.PI * 2, v = 2 + Math.random() * 5;
      this.particles.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 3, life: 70 + Math.random() * 40,
        c: cols[i % cols.length], s: 3 + Math.random() * 4, rot: Math.random() * 6 });
    }
  }
  drawFx() {
    const f = $("floor"), cv = this.canvas;
    if (cv.width !== f.clientWidth || cv.height !== f.clientHeight) { cv.width = f.clientWidth; cv.height = f.clientHeight; }
    const g = this.ctx; g.clearRect(0, 0, cv.width, cv.height);
    this.particles = this.particles.filter(p => p.life > 0);
    for (const p of this.particles) {
      p.x += p.vx; p.y += p.vy; p.vy += 0.15; p.vx *= 0.99; p.life--; p.rot += 0.2;
      g.save(); g.globalAlpha = Math.min(1, p.life / 30); g.translate(p.x, p.y); g.rotate(p.rot);
      g.fillStyle = p.c; g.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); g.restore();
    }
  }

  // ---- full render of the state at playback time t
  render(t, idx, speed) {
    const D = this.d, f = D.frames[idx];
    const G = {}; f.G.forEach(g => G[g[0]] = { id: g[0], G: g[1], S: g[2], H: g[3], I: g[4], start: g[5], stage: g[6], since: g[7], hsince: g[8], Y: g[9] });
    const O = {}; f.O.forEach(o => O[o[0]] = { id: o[0], A: o[1], jg: o[2], jr: o[3], N: o[4], W: o[5], QH: o[6] });
    const win = Math.max(4, speed * 2.5);     // how long (sim. minutes) a flash stays visible
    // ---- room tiles
    f.R.forEach((r, k) => {
      const [Dr, Tr, Ir, Gr, since] = r, tile = $("tile" + (k + 1));
      tile.style.borderTopColor = ROOM_COL[Dr];
      const badge = tile.querySelector(".badge");
      badge.textContent = ROOM_TXT[Dr]; badge.style.background = ROOM_COL[Dr];
      let h = `<div class="body">`;
      if (Dr === 1 && G[Gr]) {
        const g = G[Gr], s = D.groups[Gr], el = t - g.start, rem = 60 - el;
        const tt = g.H === 2 ? g.hsince : t;
        const fr = g.Y === 1 ? 1 : clamp((tt - g.since) / Math.max(0.01, g.stage - g.since), 0, 1);
        const segs = [1, 2, 3].map(j => `<div class="seg"><i style="width:${j < g.S ? 100 : j > g.S ? 0 : fr * 100}%"></i></div>`).join("");
        const sand = rem < 10 ? C.wait : "#D9A441";
        const op = O[g.I];
        let hint = "🧩 solving independently";
        if (g.H === 1) hint = `❓ waiting for hint · op${g.I} is ${op ? TASK_TXT[op.A] : "away"}`;
        if (g.H === 2) hint = `💡 hint from op${g.I}`;
        h += `<div><span class="grp">g${Gr} · ${s.n} players</span></div>
          <div class="small">${SKILL[s.L]} · independence ${INDEP[s.F]}</div>
          <div class="stages">${segs}</div>
          <div class="hgrow">${hourglass(rem / 60, sand)}<div>
            <div class="cd" style="color:${rem < 0 ? C.wait : C.text}">${rem >= 0 ? mmss(rem) : "+" + mmss(-rem)}</div>
            <div class="small">${rem >= 0 ? "left of 60:00" : "over 60 (hint)"} · stage ${g.S}/3</div></div></div>
          <div class="hint">${hint}</div>`;
      } else if (Dr === 3) {
        const done = clamp((t - since) / Math.max(0.01, Tr), 0, 1);
        h += `<div>Prep by <b>op${Ir}</b></div><div class="bar"><i style="width:${done * 100}%;background:${C.prep}"></i></div>
          <div class="small">${Math.max(0, Tr - (t - since)).toFixed(1)} min left</div>`;
      } else if (Dr === 2) {
        h += `<div>Waiting for an operator</div><div class="small">for ${(t - since).toFixed(1)} min</div>`;
        if (Tr > 0) h += `<div class="hint" style="color:${C.wait}">⏸ interrupted · ${Tr.toFixed(1)} min left<br/>+1 min when resumed</div>`;
      } else {
        const nx = roomGroups[k].find(g => !(g.id in finishTime && finishTime[g.id] <= t) && !(G[g.id] && G[g.id].G === 4));
        h += `<div>Ready for the next group</div>` + (nx ? `<div class="small">next: g${nx.id} (${nx.n} players), booked ${hhmm(nx.book)}</div>` : `<div class="small">no more bookings today</div>`);
      }
      // flash for the latest recent mark of this room
      const rm = this.roomMarks[k].filter(m => m.t <= t && t - m.t <= win).pop();
      if (rm) {
        const txt = { interrupt: [`⏸ op${rm.op} left the prep for a hint (${rm.left} min left)`, ""],
          resume: [`↻ resumed by op${rm.op} (+1 min)` + (rm.other ? ` · was op${rm.orig}` : ""), "good"],
          escape: [`🎉 g${rm.g} escaped!`, "good"], timeout: [`⌛ time's up for g${rm.g}`, "bad"] }[rm.k];
        h += `<div class="flash ${txt[1]}">${txt[0]}</div>`;
      }
      tile.querySelector(".dyn").innerHTML = h + "</div>";
      tile.style.opacity = rm && rm.k === "timeout" ? 0.82 : 1;
    });
    // ---- areas (second row of the grid; they grow only when they have content)
    const free = f.O.filter(o => o[1] === 0);
    $("lobby").innerHTML = free.map(o => `<span class="slot" id="lobby${o[0]}"></span>`).join("")
      || `<span class="small">${f.O.length ? "nobody free" : "no operator on shift"}</span>`;
    $("qb").innerHTML = f.QB.map(id => { const s = D.groups[id];
      return `<span class="chip" title="arrived ${hhmm(s.arr)}">g${id} · ${s.n}p · ${W.rooms[s.r - 1].short} ${hhmm(s.book)} · waiting ${(t - s.arr).toFixed(0)} min</span>`; }).join("") || `<span class="small">empty</span>`;
    const briefing = Object.values(G).filter(g => g.G === 2);
    $("desk").innerHTML = briefing.length ? `<div class="desk">` + briefing.map(g => `<div class="deskitem" title="g${g.id} · ${D.groups[g.id].n} players → ${W.rooms[D.groups[g.id].r - 1].name}"><span class="slot" id="desk${g.id}"></span><span class="chip">g${g.id} → ${W.rooms[D.groups[g.id].r - 1].short}</span></div>`).join("") + `</div>` : `<span class="small">no briefing</span>`;
    const briefed = Object.values(G).filter(g => g.G === 3);
    $("briefed").innerHTML = briefed.map(g => `<span class="chip">g${g.id} → ${W.rooms[D.groups[g.id].r - 1].short}</span>`).join("") || `<span class="small">none</span>`;
    $("qp").innerHTML = f.QP.map(rid => { const r = f.R[rid - 1];
      return `<span class="chip" style="border-color:${C.wait}">${W.rooms[rid - 1].short}${r[1] > 0 ? ` · ⏸ ${r[1].toFixed(1)} min left` : ""}</span>`; }).join("") || `<span class="small">empty</span>`;
    this.placeOps(f);
    // ---- KPIs (this day only, up to the playback time: counters minus the start-of-day values)
    const k0 = D.frames[0].K, k = f.K;
    const games = k[0] - k0[0], succ = k[1] - k0[1], starts = k[2] - k0[2], ds = k[3] - k0[3];
    const hc = k[4] - k0[4], hs = k[5] - k0[5];
    const intr = D.marks.filter(m => m.k === "interrupt" && m.t <= t).length;
    const kp = [[games ? (100 * succ / games).toFixed(0) + "%" : "–", `success (${succ}/${games} games)`],
      [starts ? (ds / starts).toFixed(1) + " min" : "–", "mean game-start delay"],
      [hc ? (60 * hs / hc).toFixed(1) + " s" : "–", `mean hint wait (${hc} hints)`],
      [starts, "games started"], [intr, "prep interruptions"]];
    $("kpis").innerHTML = kp.map(([v, l]) => `<div class="kpi"><div class="v">${v}</div><div class="k">${l}</div></div>`).join("");
    // ---- ticker: newest first
    const lines = [];
    for (let i = idx; i > 0 && lines.length < 4; i--)
      for (const x of D.frames[i].x.slice().reverse()) if (lines.length < 4) lines.push(`<div><span class="tt">${hhmm(D.frames[i].t)}</span>${x}</div>`);
    $("ticker").innerHTML = lines.join("") || `<span class="small">no event yet today</span>`;
  }

  // ---- operators glide to the group / room they serve
  placeOps(f) {
    const fl = $("floor").getBoundingClientRect(), seen = new Set();
    const lob = $("zlobby").getBoundingClientRect();
    const door = { x: -40, y: lob.top - fl.top + 20 };
    for (const o of f.O) {
      const [id, A, jg, jr, N] = o; seen.add(id);
      let el = this.opEls[id];
      const info = this.d.ops[id];
      if (!el) {
        el = document.createElement("div"); el.className = "op";
        el.innerHTML = `<div class="av"></div><div class="tag"></div>`;
        el.onmouseenter = () => { this.hoverId = id; lastRender = 0; };
        el.onmouseleave = () => { this.hoverId = null; $("tip").style.display = "none"; };
        el.style.transition = "none"; el.style.transform = `translate(${door.x}px,${door.y}px)`;
        $("ops").appendChild(el); this.opEls[id] = el;
        void el.offsetWidth; el.style.transition = "";
      }
      let anchor = null;
      if (A === 0) anchor = $("lobby" + id);
      else if (A === 1) anchor = $("desk" + jg);
      else if (A === 2) anchor = $("spot" + jr);
      else if (A === 3) anchor = $("spot" + this.d.groups[jg].r);
      if (anchor) {
        const r = anchor.getBoundingClientRect();
        el.style.transform = `translate(${r.left - fl.left}px,${r.top - fl.top}px)`;
      }
      el.style.opacity = 1;
      el.className = "op" + (A === 3 ? " hinting" : "");
      el.querySelector(".av").style.background = TASK_COL[A];
      el.querySelector(".av").textContent = id;
      el.querySelector(".tag").textContent = info.shift === 0 ? "M" : "E";
      if (this.hoverId === id) this.showTip(o, info, el);
    }
    for (const id in this.opEls) if (!seen.has(+id)) {        // left the complex (or not yet started)
      const el = this.opEls[id];
      el.style.transform = `translate(${door.x}px,${door.y}px)`; el.style.opacity = 0;
      if (this.hoverId === +id) { this.hoverId = null; $("tip").style.display = "none"; }
    }
  }

  // ---- operator details on hover (custom tooltip, updated live while hovering)
  showTip(o, info, el) {
    const [id, A, jg, jr, N, Wl, QH] = o, rooms = W.rooms;
    let task = "free";
    if (A === 1) task = `briefing <b>g${jg}</b> (${this.d.groups[jg].n} players → ${rooms[this.d.groups[jg].r - 1].name})`;
    if (A === 2) task = `prepping <b>${rooms[jr - 1].name}</b>`;
    if (A === 3) task = `giving a hint to <b>g${jg}</b> in ${rooms[this.d.groups[jg].r - 1].name}`;
    const tip = $("tip");
    tip.innerHTML = `<b>op${id}</b> · ${info.shift === 0 ? "morning" : "evening"} shift<br/>
      <span class="k">on duty:</span> ${hhmm(info.on)} → ${hhmm(info.end)} (scheduled end)<br/>
      <span class="k">now:</span> ${task}<br/>
      <span class="k">responsible for:</span> ${N} group(s) · workload W = ${Wl}<br/>
      <span class="k">hint queue Q_H:</span> ${QH.length ? QH.map(g => "g" + g).join(", ") : "empty"}`;
    tip.style.display = "block";
    const m = /translate\(([-\d.]+)px,([-\d.]+)px\)/.exec(el.style.transform) || [0, 0, 0];
    const x = +m[1], y = +m[2], fl = $("floor");
    const left = clamp(x + 15 - 135, 0, fl.clientWidth - 270);
    const below = y + 36 + tip.offsetHeight < fl.clientHeight + 60;
    tip.style.transform = `translate(${left}px,${below ? y + 36 : y - tip.offsetHeight - 6}px)`;
  }
}

// ---------------------------------------------------------------- playback clock and controls
const floor = new Floor();
let t = 0, playing = false, last = performance.now(), lastRender = 0, lastSave = 0, idx = -1;
const scrub = $("scrub");
function seekTo(x) { t = clamp(x, D.t0, D.t1); floor.seek(t); lastRender = 0; }

function loadDay(d, tStart) {                  // switch the player to day d (1..7)
  dayNo = d; D = W.days[d - 1];
  T = D.frames.map(f => f.t);
  roomGroups = W.rooms.map((_, k) => Object.entries(D.groups)
    .filter(([, g]) => g.r === k + 1).map(([id, g]) => ({ id: +id, ...g })).sort((a, b) => a.book - b.book));
  finishTime = {};
  D.marks.forEach(m => { if (m.k === "escape" || m.k === "timeout") finishTime[m.g] = m.t; });
  floor.setDay(D);
  scrub.min = D.t0; scrub.max = D.t1;
  scrub.title = `Progress through the day: ${hhmm(D.t0)} (early arrivals) to ${hhmm(D.t1)}`;
  [...$("days").children].forEach((b, i) => b.classList.toggle("on", i + 1 === d));
  idx = -1; seekTo(tStart ?? D.t0);
}

initDayButtons();
$("play").onclick = () => { if (t >= D.t1) seekTo(D.t0); setPlaying(!playing); };
$("step").onclick = () => { setPlaying(false); const i = frameIndex(t); if (i + 1 < T.length) { t = T[i + 1]; floor.fire(t, false, 0); lastRender = 0; } };
$("speed").oninput = showSpeed;
scrub.oninput = () => { setPlaying(false); seekTo(+scrub.value); };
$("pol").textContent = `${W.policyName} · week ${W.week + 1}`;    // weeks shown 1..50
$("pol").style.background = W.policyColor;
const OP_LEG = ["free", "briefing", "prep", "hint"];
$("legend").innerHTML = `<div class="lg"><span class="h">Rooms</span>` + ROOM_TXT.map((x, i) => `<span><span class="sw" style="background:${ROOM_COL[i]}"></span>${x}</span>`).join("") + `</div>`
  + `<div class="lg"><span class="h">Operators</span>` + OP_LEG.map((x, i) => `<span><span class="sw" style="background:${TASK_COL[i]};border-radius:50%"></span>${x}</span>`).join("")
  + `<span>M / E = morning / evening shift</span></div>`
  + `<div class="lg"><span>⏸ prep interrupted</span><span>↻ resumed (+1 min)</span></div>`
  + `<div class="lg"><span>🖱 hover an operator for details</span></div>`;

const KEY = "amot_floor_player";
const saved = restore();
loadDay(saved ? saved.day : 1, saved && saved.week === W.week ? saved.t : undefined);

function loop(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  const speed = speedOf();
  if (playing) {
    t += speed * dt;
    if (t >= D.t1) {
      if ($("auto").checked && dayNo < 7) loadDay(dayNo + 1);    // continue with the next day
      else { t = D.t1; setPlaying(false); }
    }
  }
  const i = frameIndex(t);
  floor.fire(t, playing, speed);
  if (i !== idx || now - lastRender > 90) {
    idx = i; lastRender = now; floor.render(t, i, speed);
    $("cday").textContent = DAYS[dayNo - 1]; $("ctime").textContent = hhmm(t) + ":" + pad(Math.floor((t % 1) * 60));
    if (document.activeElement !== scrub) scrub.value = t;
  }
  if (now - lastSave > 500) { lastSave = now; save(); }
  floor.drawFx();
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
</script></body></html>
"""


def player_html(payload_json: str, template: str = PLAYER_HTML) -> str:
    """Build a player page: the shared core plus the week's payload (safe inside <script>)."""
    page = template.replace("/*__CORE_CSS__*/", PLAYER_CORE_CSS).replace("//__CORE_JS__", PLAYER_CORE_JS)
    return page.replace("__DATA__", payload_json.replace("</", "<\\/"))


# ---------------------------------------------------------------------------------------------
# 3b. Policy-race player (view 2): the same day under both policies, one shared clock
# ---------------------------------------------------------------------------------------------
# Two compact floors side by side, driven by ONE playback clock so they cannot drift apart.
# KPI cards turn gold only above a per-KPI threshold (KPI_THR); diamonds on the time bar mark
# divergences between the runs.

RACE_HTML = r"""
<!DOCTYPE html><html><head><meta charset="utf-8"><style>
/*__CORE_CSS__*/
/* divergence ticks under the time-of-day slider (8 px inset = half the slider thumb) */
#ticks{position:relative;height:10px;margin:1px 8px 0}
.tk{position:absolute;top:1px;width:8px;height:8px;margin-left:-4px;background:var(--gold);
  transform:rotate(45deg);cursor:pointer;opacity:.75;border-radius:1px}
.tk:hover{opacity:1;box-shadow:0 0 0 2px var(--bg),0 0 0 3px var(--gold)}
.tk.first{width:10px;height:10px;margin-left:-5px;top:0;opacity:1;box-shadow:0 0 0 2px var(--bg),0 0 0 3px var(--gold)}
.same{color:var(--muted);font-size:11.5px;white-space:nowrap}
/* ---- legend */
#legend{display:flex;flex-wrap:wrap;align-items:center;gap:4px 24px;margin:11px 4px 0;
  color:var(--muted);font-size:11px}
#legend .lg{display:flex;align-items:center;gap:13px} #legend .h{color:var(--text);font-weight:600}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px}
.dia{display:inline-block;width:8px;height:8px;background:var(--gold);transform:rotate(45deg);
  margin-right:5px;vertical-align:0}
/* ---- the two sides */
#sides{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:32px;margin-top:16px;position:relative}
/* vertical divider between the Base side and the Alternative side (centre of the 32 px gap) */
#sides::before{content:"";position:absolute;left:50%;top:-4px;bottom:0;width:2px;margin-left:-1px;
  background:#4A5F8A;border-radius:1px}
.side{position:relative}
.shead{display:flex;align-items:center;gap:8px;margin-bottom:9px;white-space:nowrap;overflow:hidden}
.pill{font-weight:700;padding:2px 10px;border-radius:11px;color:var(--ink);font-size:11.5px}
.rule{color:var(--muted);font-size:11px;overflow:hidden;text-overflow:ellipsis}
.kpis{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:7px}
.kpi{background:var(--panel);border:1px solid var(--border);border-radius:9px;padding:7px 9px;
  height:66px;overflow:hidden}
.kpi.lead{border-color:var(--gold)}
.kpi .v{font-size:15.5px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.2;white-space:nowrap}
.kpi .k{color:var(--muted);font-size:10px;line-height:1.2;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi .gap{font-size:10.5px;font-weight:700;color:var(--gold);line-height:1.25;white-space:nowrap}
.kpi .gap.n{color:var(--muted);font-weight:500}
.floor{position:relative;margin-top:16px}
.grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:14px 7px}
.tile{position:relative;background:var(--panel);border:1px solid var(--border);
  border-top:4px solid #888;border-radius:9px;padding:7px 7px;height:128px;overflow:hidden}
.hdr{display:flex;align-items:center;justify-content:space-between;gap:4px;
  padding-bottom:5px;margin-bottom:6px;border-bottom:1px solid var(--border)}
.nm{font-weight:600;font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.badge{flex:none;padding:0 4px;border-radius:7px;color:var(--ink);font-weight:700;font-size:9px;line-height:13px}
.body{line-height:1.45;font-size:11px}
.grp{font-weight:600} .small{color:var(--muted);font-size:10px}
.stages{display:flex;gap:2px;margin:4px 0}
.seg{flex:1;height:5px;background:var(--panel2);border-radius:3px;overflow:hidden;border:1px solid var(--border)}
.seg i{display:block;height:100%;background:#2EC4B6}
.cd{font-size:13px;font-weight:700;font-variant-numeric:tabular-nums}
.bar{height:6px;background:var(--panel2);border-radius:3px;overflow:hidden;margin:3px 0;border:1px solid var(--border)}
.bar i{display:block;height:100%}
.spot{position:absolute;right:5px;bottom:5px;width:24px;height:24px}
.flash{position:absolute;left:4px;right:32px;bottom:4px;padding:2px 5px;border-radius:6px;
  font-size:10px;font-weight:600;background:rgba(11,21,38,.94);border:1px solid var(--gold);
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.flash.bad{border-color:#EB6263} .flash.good{border-color:#2BB673}
/* areas: small min-height, grow only with content (inside the fixed-height player) */
.zone{background:var(--panel);border:1px solid var(--border);border-radius:9px;padding:6px 7px 4px;min-height:54px}
.zone h4{margin:0 0 6px;font-size:9.5px;color:var(--gold);font-weight:700;letter-spacing:.2px;
  white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chip{display:inline-block;margin:1px 2px 1px 0;padding:0 5px;border-radius:8px;background:var(--panel2);
  border:1px solid var(--border);font-size:10px;line-height:15px}
.slot{display:inline-block;width:25px;height:25px;vertical-align:top;margin:0 1px 1px 0}
.desk{display:flex;flex-wrap:wrap;gap:1px 6px} .deskitem{display:flex;align-items:center;gap:3px}
.ops{position:absolute;left:0;top:0;width:0;height:0}
.op{position:absolute;left:0;top:0;width:24px;height:24px;transition:transform .6s ease,opacity .6s;z-index:5;cursor:help}
.op .av{width:24px;height:24px;border-radius:50%;display:flex;align-items:center;justify-content:center;
  font-weight:800;color:var(--ink);font-size:10px;border:2px solid var(--bg);box-shadow:0 0 0 1px rgba(255,255,255,.25)}
.op .tag{position:absolute;right:-5px;top:-5px;background:var(--bg);color:var(--text);
  border:1px solid var(--border);border-radius:6px;font-size:8px;padding:0 2px}
.op.hinting .av{box-shadow:0 0 0 2px #D9A441,0 0 9px #D9A441}
.fx{position:absolute;left:0;top:0;pointer-events:none;z-index:9}
#tip{position:absolute;left:0;top:0;z-index:20;display:none;pointer-events:none;width:270px;
  background:#0E1A2E;border:1px solid var(--gold);border-radius:9px;padding:7px 10px;
  font-size:11.5px;line-height:1.45;box-shadow:0 6px 18px rgba(0,0,0,.45)}
#tip b{color:var(--gold)} #tip .k{color:var(--muted)}
/* ---- divergence log */
#divlog{background:var(--panel);border:1px solid var(--border);border-radius:10px;margin-top:18px;
  padding:8px 12px;height:78px;overflow:hidden;font-size:11.5px;line-height:16px}
#divlog .hd{color:var(--text);font-weight:600;margin-bottom:1px}
#divlog .hd .m{color:var(--muted);font-weight:400}
#divlog .tt{color:var(--gold);font-variant-numeric:tabular-nums;margin-right:6px}
</style></head><body>
<div id="bar">
  <div class="row">
    <div id="clock"><span class="d" id="cday"></span><span class="h" id="ctime"></span></div>
    <button id="play" title="Play / pause (space bar)">▶ Play</button>
    <button id="step" title="Jump to the next event of either run">⏭ Step</button>
    <div class="ctl"><div class="lbl"><b>Speed</b><span id="speedlbl"></span></div>
      <input type="range" id="speed" min="0" max="100" value="42" title="Simulated minutes per real second"></div>
    <div class="ctl" id="tod"><div class="lbl"><b>Time of day</b><span>◆ = runs diverge · click to jump</span></div>
      <input type="range" id="scrub" step="0.05"><div id="ticks"></div></div>
  </div>
  <div class="row">
    <div id="days"></div>
    <label class="chk" title="When a day ends during playback, continue with the next day">
      <input type="checkbox" id="auto" checked> auto-advance days</label>
    <span class="grow"></span><span class="same" id="same"></span>
  </div>
</div>
<div id="legend"></div>
<div id="sides">
  <div class="side" id="base"></div>
  <div class="side" id="alt"></div>
</div>
<div id="divlog"></div>
<div id="tip"></div>
<script>
const W = __DATA__;                            // the whole week: W.days[0..6], each with .base/.alt
const C = W.colors;
const ROOM_COL = [C.ready, C.game, C.wait, C.prep];
const ROOM_TXT = ["Ready", "In game", "Waiting for prep", "Being prepped"];
const ROOM_SHORT = ["Ready", "Game", "Wait", "Prep"];
const TASK_COL = [C.t_free, C.t_brief, C.t_prep, C.t_hint];
const RULE = { base: "briefing → fewest groups N · prep → random free operator",
               alt: "briefing and prep → lowest weighted load W" };
//__CORE_JS__
let lastRender = 0;
const addTips = (tips, ks) => ks.map((k, j) => ({ ...k, tip: tips[j] }));
// A KPI card is highlighted (gold border + ▲) only when its side is better by at least:
// success 2 pp, start delay 0.2 min, hint wait 1 s, 1 prep interruption.  Utilization has no
// better side and is never highlighted.  Smaller gaps are still shown, in grey.
const KPI_THR = [2, 0.2, 1, Infinity, 1];
const KPI_THR_TXT = "Highlighted when better by at least: success 2 pp, start delay 0.2 min, hint wait 1 s, 1 interruption (utilization: no better side)";

// ---------------------------------------------------------------- one side = one run
class Side {
  constructor(key) {
    this.key = key; this.p = key[0]; this.opEls = {}; this.particles = []; this.markPtr = 0;
    const p = this.p, root = $(key);
    root.innerHTML = `<div class="shead"><span class="pill" style="background:${W.pcolors[key]}">${W.names[key]}</span>
      <span class="rule">${RULE[key]}</span></div><div class="kpis" id="${p}kpis"></div>
      <div class="floor" id="${p}floor"><div class="grid" id="${p}grid">
        ${W.rooms.map((r, k) => `<div class="tile" id="${p}tile${k + 1}" title="${r.name}"><div class="hdr"><span class="nm">${r.short}</span><span class="badge"></span></div><div class="dyn"></div><div class="spot" id="${p}spot${k + 1}"></div></div>`).join("")}
        <div class="zone" id="${p}zlobby"><h4>FREE OPERATORS</h4><div id="${p}lobby"></div></div>
        <div class="zone"><h4>Q_B · WAITING</h4><div id="${p}qb"></div></div>
        <div class="zone"><h4>BRIEFING DESK</h4><div id="${p}desk"></div></div>
        <div class="zone"><h4>BRIEFED · NO ROOM</h4><div id="${p}briefed"></div></div>
        <div class="zone"><h4>Q_P · PREP QUEUE</h4><div id="${p}qp"></div></div>
      </div><div class="ops" id="${p}ops"></div><canvas class="fx" id="${p}fx"></canvas></div>`;
    this.canvas = this.el("fx"); this.ctx = this.canvas.getContext("2d");
  }
  el(n) { return $(this.p + n); }
  setDay(day) {
    this.d = day[this.key]; this.groups = day.groups;
    this.T = this.d.frames.map(f => f.t);
    this.roomMarks = W.rooms.map((_, k) => this.d.marks.filter(m => m.r === k + 1));
    this.roomGroups = W.rooms.map((_, k) => Object.entries(day.groups).filter(([, g]) => g.r === k + 1)
      .map(([id, g]) => ({ id: +id, ...g })).sort((a, b) => a.book - b.book));
    this.finish = {}; this.d.marks.forEach(m => { if (m.k === "escape" || m.k === "timeout") this.finish[m.g] = m.t; });
    for (const id in this.opEls) this.opEls[id].remove();
    this.opEls = {}; this.particles = [];
  }
  idx(t) { const T = this.T; if (t < T[0]) return 0; let lo = 0, hi = T.length - 1;
    while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (T[mid] <= t) lo = mid; else hi = mid - 1; } return lo; }
  seek(t) { this.markPtr = this.d.marks.findIndex(m => m.t > t); if (this.markPtr < 0) this.markPtr = this.d.marks.length; }
  fire(t, playing, speed) {
    const ms = this.d.marks;
    while (this.markPtr < ms.length && ms[this.markPtr].t <= t) {
      const m = ms[this.markPtr++];
      if (playing && t - m.t < Math.max(3, speed * 1.5) && m.k === "escape") this.confetti(m.r);
    }
  }
  confetti(rid) {
    const f = this.el("floor").getBoundingClientRect(), r = this.el("tile" + rid).getBoundingClientRect();
    const x = r.left - f.left + r.width / 2, y = r.top - f.top + 40;
    const cols = ["#D9A441", "#2EC4B6", "#2BB673", "#E24D8B", "#4EA1FF", "#F2E6C9"];
    for (let i = 0; i < 55; i++) {
      const a = Math.random() * Math.PI * 2, v = 1.5 + Math.random() * 3.5;
      this.particles.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 2.5, life: 55 + Math.random() * 35,
        c: cols[i % cols.length], s: 2.5 + Math.random() * 3, rot: Math.random() * 6 });
    }
  }
  drawFx() {
    const f = this.el("floor"), cv = this.canvas;
    if (cv.width !== f.clientWidth || cv.height !== f.clientHeight) { cv.width = f.clientWidth; cv.height = f.clientHeight; }
    const g = this.ctx; g.clearRect(0, 0, cv.width, cv.height);
    this.particles = this.particles.filter(p => p.life > 0);
    for (const p of this.particles) {
      p.x += p.vx; p.y += p.vy; p.vy += 0.13; p.vx *= 0.99; p.life--; p.rot += 0.2;
      g.save(); g.globalAlpha = Math.min(1, p.life / 25); g.translate(p.x, p.y); g.rotate(p.rot);
      g.fillStyle = p.c; g.fillRect(-p.s / 2, -p.s / 4, p.s, p.s / 2); g.restore();
    }
  }

  // ---- live day KPIs at playback time t: counters of the model minus their start-of-day values
  kpis(t, i) {
    const f = this.d.frames[i], k0 = this.d.frames[0].K, k = f.K;
    const games = k[0] - k0[0], succ = k[1] - k0[1], starts = k[2] - k0[2], ds = k[3] - k0[3];
    const hc = k[4] - k0[4], hs = k[5] - k0[5];
    // utilization = busy time / time on duty (the model's sum(BT) / WT), incl. running tasks
    let busy = k[6] - k0[6], work = k[7] - k0[7];
    for (const o of f.O) { if (o[1]) busy += t - o[7]; work += t - this.d.ops[o[0]].on; }
    const intr = this.d.marks.filter(m => m.k === "interrupt" && m.t <= t).length;
    const TIPS = ["Successful escapes / games ended today (higher is better)",
      "Mean delay of the game start after the booked slot, games started today (lower is better)",
      "Mean wait from hint request to hint start, hints given today (lower is better)",
      "Operator busy time (briefing + prep + hints) / time on duty today: the model's sum(BT) / WT (no better side)",
      "Room preps interrupted because the operator left for a hint, today (fewer is better)"];
    return addTips(TIPS, [
      { v: games ? Math.round(100 * succ / games) : null, nd: 0, f: x => x + "%", k: `success · ${succ}/${games}`, better: 1, unit: " pp", thr: KPI_THR[0] },
      { v: starts ? +(ds / starts).toFixed(1) : null, nd: 1, f: x => x.toFixed(1) + " min", k: `delay · n=${starts}`, better: -1, unit: " min", thr: KPI_THR[1] },
      { v: hc ? +(60 * hs / hc).toFixed(1) : null, nd: 1, f: x => x.toFixed(1) + " s", k: `hint wait · n=${hc}`, better: -1, unit: " s", thr: KPI_THR[2] },
      { v: work > 0 ? +(100 * busy / work).toFixed(1) : null, nd: 1, f: x => x.toFixed(1) + "%", k: work > 0 ? "utilization" : "nobody on duty yet", better: 0, unit: " pp", thr: KPI_THR[3] },
      { v: intr, nd: 0, f: x => String(x), k: "interruptions", better: -1, unit: "", thr: KPI_THR[4] }]);
  }
  showKpis(mine, other) {
    this.el("kpis").innerHTML = mine.map((m, j) => {
      const o = other[j]; let gap = "", lead = false;
      if (m.v !== null && o.v !== null && m.v !== o.v) {
        // the gap is formatted with the KPI's own decimals (never more than 1)
        const d = +Math.abs(m.v - o.v).toFixed(m.nd), ds = d.toFixed(m.nd) + m.unit;
        const word = j === 4 ? " fewer" : m.better < 0 ? " lower" : " higher";
        if (m.better === 0) { if (m.v > o.v) gap = `<div class="gap n">higher by ${ds}</div>`; }
        else if ((m.v - o.v) * m.better > 0) {
          // gold border + ▲ only when the gap reaches the KPI's threshold; a smaller gap is
          // still shown, in grey
          lead = d >= m.thr - 1e-9;
          gap = lead ? `<div class="gap">▲ ${j === 4 ? d + word : ds + word}</div>`
                     : `<div class="gap n">${j === 4 ? d + word : ds + word}</div>`;
        }
      }
      return `<div class="kpi${lead ? " lead" : ""}" title="${m.tip}"><div class="v">${m.v === null ? "–" : m.f(m.v)}</div><div class="k">${m.k}</div>${gap}</div>`;
    }).join("");
  }

  // ---- floor at playback time t
  render(t, i, speed) {
    const D = this.d, f = D.frames[i], p = this.p;
    const G = {}; f.G.forEach(g => G[g[0]] = { id: g[0], G: g[1], S: g[2], H: g[3], I: g[4], start: g[5], stage: g[6], since: g[7], hsince: g[8], Y: g[9] });
    const win = Math.max(4, speed * 2.5);
    f.R.forEach((r, k) => {
      const [Dr, Tr, Ir, Gr, since] = r, tile = this.el("tile" + (k + 1));
      tile.style.borderTopColor = ROOM_COL[Dr];
      const badge = tile.querySelector(".badge");
      badge.textContent = ROOM_SHORT[Dr]; badge.style.background = ROOM_COL[Dr]; badge.title = ROOM_TXT[Dr];
      let h = `<div class="body">`;
      if (Dr === 1 && G[Gr]) {
        const g = G[Gr], s = this.groups[Gr], rem = 60 - (t - g.start);
        const tt = g.H === 2 ? g.hsince : t;
        const fr = g.Y === 1 ? 1 : clamp((tt - g.since) / Math.max(0.01, g.stage - g.since), 0, 1);
        const segs = [1, 2, 3].map(j => `<div class="seg"><i style="width:${j < g.S ? 100 : j > g.S ? 0 : fr * 100}%"></i></div>`).join("");
        const hint = g.H === 1 ? `❓ waits for op${g.I}` : g.H === 2 ? `💡 hint · op${g.I}` : "";
        h += `<div><span class="grp">g${Gr}</span> · ${s.n}p</div><div class="stages" title="stage ${g.S} of 3">${segs}</div>
          <div><span class="cd" style="color:${rem < 10 ? C.wait : C.text}">${rem >= 0 ? mmss(rem) : "+" + mmss(-rem)}</span>
          <span class="small">${rem >= 0 ? "left" : "over"} · S${g.S}</span></div><div class="small">${hint}</div>`;
      } else if (Dr === 3) {
        const done = clamp((t - since) / Math.max(0.01, Tr), 0, 1);
        h += `<div>Prep · <b>op${Ir}</b></div><div class="bar"><i style="width:${done * 100}%;background:${C.prep}"></i></div>
          <div class="small">${Math.max(0, Tr - (t - since)).toFixed(1)} min left</div>`;
      } else if (Dr === 2) {
        h += `<div>No operator yet</div><div class="small">waiting ${(t - since).toFixed(1)} min</div>`;
        if (Tr > 0) h += `<div class="small" style="color:${C.wait}">⏸ ${Tr.toFixed(1)} min left</div>`;
      } else {
        const nx = this.roomGroups[k].find(g => !(g.id in this.finish && this.finish[g.id] <= t) && !(G[g.id] && G[g.id].G === 4));
        h += `<div>Ready</div>` + (nx ? `<div class="small">next g${nx.id} · ${hhmm(nx.book)}</div>` : `<div class="small">no more today</div>`);
      }
      const rm = this.roomMarks[k].filter(m => m.t <= t && t - m.t <= win).pop();
      if (rm) {
        const txt = { interrupt: [`⏸ op${rm.op}`, "", `prep interrupted: op${rm.op} left for a hint`],
          resume: [`↻ op${rm.op}`, "good", `prep resumed by op${rm.op} (+1 min)`],
          escape: [`🎉 g${rm.g}`, "good", `g${rm.g} escaped`],
          timeout: [`⌛ g${rm.g}`, "bad", `g${rm.g}: time's up`] }[rm.k];
        h += `<div class="flash ${txt[1]}" title="${txt[2]}">${txt[0]}</div>`;
      }
      tile.querySelector(".dyn").innerHTML = h + "</div>";
    });
    const gtitle = (id) => { const s = this.groups[id]; return `g${id} · ${s.n} players → ${W.rooms[s.r - 1].name}, booked ${hhmm(s.book)}`; };
    const free = f.O.filter(o => o[1] === 0);
    this.el("lobby").innerHTML = free.map(o => `<span class="slot" id="${p}lobby${o[0]}"></span>`).join("")
      || `<span class="small">${f.O.length ? "nobody free" : "no shift"}</span>`;
    this.el("qb").innerHTML = f.QB.map(id => `<span class="chip" title="${gtitle(id)} · waiting ${(t - this.groups[id].arr).toFixed(0)} min">g${id}</span>`).join("") || `<span class="small">empty</span>`;
    const briefing = Object.values(G).filter(g => g.G === 2);
    this.el("desk").innerHTML = briefing.length ? `<div class="desk">` + briefing.map(g => `<div class="deskitem" title="${gtitle(g.id)}"><span class="slot" id="${p}desk${g.id}"></span><span class="chip">g${g.id}</span></div>`).join("") + `</div>` : `<span class="small">none</span>`;
    const briefed = Object.values(G).filter(g => g.G === 3);
    this.el("briefed").innerHTML = briefed.map(g => `<span class="chip" title="${gtitle(g.id)}">g${g.id}→${W.rooms[this.groups[g.id].r - 1].short}</span>`).join("") || `<span class="small">none</span>`;
    this.el("qp").innerHTML = f.QP.map(rid => { const r = f.R[rid - 1];
      return `<span class="chip" style="border-color:${C.wait}">${W.rooms[rid - 1].short}${r[1] > 0 ? " ⏸" : ""}</span>`; }).join("") || `<span class="small">empty</span>`;
    this.placeOps(f);
  }

  placeOps(f) {
    const fl = this.el("floor").getBoundingClientRect(), seen = new Set(), p = this.p;
    const lob = this.el("zlobby").getBoundingClientRect();
    const door = { x: lob.left - fl.left + 6, y: lob.top - fl.top + 16 };
    for (const o of f.O) {
      const [id, A, jg, jr] = o; seen.add(id);
      let el = this.opEls[id];
      const info = this.d.ops[id];
      if (!el) {
        el = document.createElement("div"); el.className = "op"; el.style.opacity = 0;
        el.innerHTML = `<div class="av"></div><div class="tag"></div>`;
        el.onmouseenter = () => { hover = { side: this, id }; lastRender = 0; };
        el.onmouseleave = () => { hover = null; $("tip").style.display = "none"; };
        el.style.transition = "none"; el.style.transform = `translate(${door.x}px,${door.y}px)`;
        this.el("ops").appendChild(el); this.opEls[id] = el;
        void el.offsetWidth; el.style.transition = "";
      }
      let anchor = null;
      if (A === 0) anchor = $(p + "lobby" + id);
      else if (A === 1) anchor = $(p + "desk" + jg);
      else if (A === 2) anchor = $(p + "spot" + jr);
      else if (A === 3) anchor = $(p + "spot" + this.groups[jg].r);
      if (anchor) { const r = anchor.getBoundingClientRect(); el.style.transform = `translate(${r.left - fl.left}px,${r.top - fl.top}px)`; }
      el.style.opacity = 1;
      el.className = "op" + (A === 3 ? " hinting" : "");
      el.querySelector(".av").style.background = TASK_COL[A];
      el.querySelector(".av").textContent = id;
      el.querySelector(".tag").textContent = info.shift === 0 ? "M" : "E";
      if (hover && hover.side === this && hover.id === id) this.showTip(o, info, el);
    }
    for (const id in this.opEls) if (!seen.has(+id)) {
      const el = this.opEls[id];
      el.style.transform = `translate(${door.x}px,${door.y}px)`; el.style.opacity = 0;
      if (hover && hover.side === this && hover.id === +id) { hover = null; $("tip").style.display = "none"; }
    }
  }

  showTip(o, info, el) {
    const [id, A, jg, jr, N, Wl, QH] = o, rooms = W.rooms;
    let task = "free";
    if (A === 1) task = `briefing <b>g${jg}</b> (${this.groups[jg].n} players → ${rooms[this.groups[jg].r - 1].name})`;
    if (A === 2) task = `prepping <b>${rooms[jr - 1].name}</b>`;
    if (A === 3) task = `giving a hint to <b>g${jg}</b> in ${rooms[this.groups[jg].r - 1].name}`;
    const tip = $("tip");
    tip.innerHTML = `<b>op${id}</b> · ${info.shift === 0 ? "morning" : "evening"} shift · ${W.names[this.key]}<br/>
      <span class="k">on duty:</span> ${hhmm(info.on)} → ${hhmm(info.end)} (scheduled end)<br/>
      <span class="k">now:</span> ${task}<br/>
      <span class="k">responsible for:</span> ${N} group(s) · workload W = ${Wl}<br/>
      <span class="k">hint queue Q_H:</span> ${QH.length ? QH.map(g => "g" + g).join(", ") : "empty"}`;
    tip.style.display = "block";
    const r = el.getBoundingClientRect();
    const left = clamp(r.left + 12 - 135, 4, document.body.clientWidth - 274);
    const below = r.bottom + 8 + tip.offsetHeight < document.body.clientHeight;
    tip.style.transform = `translate(${left}px,${below ? r.bottom + 8 : r.top - tip.offsetHeight - 8}px)`;
  }
}

// ---------------------------------------------------------------- shared clock and controls
const sides = [new Side("base"), new Side("alt")];
let hover = null, day = null, dayNo = 1, t = 0, playing = false, last = performance.now(), lastSave = 0, key = "";
const scrub = $("scrub");
function seekTo(x) { t = clamp(x, day.t0, day.t1); sides.forEach(s => s.seek(t)); lastRender = 0; }

function loadDay(d, tStart) {
  dayNo = d; day = W.days[d - 1];
  sides.forEach(s => s.setDay(day));
  scrub.min = day.t0; scrub.max = day.t1;
  [...$("days").children].forEach((b, i) => b.classList.toggle("on", i + 1 === d));
  // one tick per subject (group / room) at its first divergence; the very first one is larger
  const span = day.t1 - day.t0;
  $("ticks").innerHTML = day.div.map((v, j) => v.tick ? `<div class="tk${j === 0 ? " first" : ""}" data-t="${v.t}"
     style="left:${100 * (v.t - day.t0) / span}%" title="${hhmm(v.t)} · ${j === 0 ? "runs split here: " : ""}${v.txt}"></div>` : "").join("");
  $("same").textContent = `week ${W.week + 1} · ${day.dayName} · same seeds: identical bookings and arrivals`;
  key = ""; seekTo(tStart ?? day.t0);
}
$("ticks").onclick = (e) => { const k = e.target.closest(".tk"); if (k) { setPlaying(false); seekTo(+k.dataset.t); } };
initDayButtons();
$("play").onclick = () => { if (t >= day.t1) seekTo(day.t0); setPlaying(!playing); };
$("step").onclick = () => {                     // next event of either run
  setPlaying(false);
  const nx = Math.min(...sides.map(s => { const i = s.idx(t); return i + 1 < s.T.length ? s.T[i + 1] : Infinity; }));
  if (nx < Infinity) { t = nx; sides.forEach(s => s.fire(t, false, 0)); lastRender = 0; }
};
$("speed").oninput = showSpeed;
scrub.oninput = () => { setPlaying(false); seekTo(+scrub.value); };
const OP_LEG = ["free", "briefing", "prep", "hint"];
$("legend").innerHTML = `<div class="lg"><span class="h">Rooms</span>` + ROOM_TXT.map((x, i) => `<span><span class="sw" style="background:${ROOM_COL[i]}"></span>${x}</span>`).join("") + `</div>`
  + `<div class="lg"><span class="h">Operators</span>` + OP_LEG.map((x, i) => `<span><span class="sw" style="background:${TASK_COL[i]};border-radius:50%"></span>${x}</span>`).join("") + `</div>`
  + `<div class="lg"><span title="moments where the two runs make a different decision (time bar and log)"><span class="dia"></span>divergence</span><span title="${KPI_THR_TXT}">▲ gold = clearly better</span></div>`
  + `<div class="lg"><span>🖱 hover an operator for details</span></div>`;

// divergences: recent ones flash, the log lists the latest ones (newest first)
function divState(t) {                         // number of divergences up to t
  let n = 0;
  for (const v of day.div) { if (v.t > t) break; n++; }
  return { n };
}
function showLog(n) {
  const all = day.div.length, first = all ? hhmm(day.div[0].t) : null;
  let h = `<div class="hd">◆ Divergences: ${n} so far <span class="m">· ${all} in the whole day${first ? " · the runs split at " + first : " · the two runs are identical today"}</span></div>`;
  for (let j = n - 1; j >= Math.max(0, n - 3); j--) h += `<div><span class="tt">${hhmm(day.div[j].t)}</span>${day.div[j].txt}</div>`;
  if (!n && all) h += `<div class="small" style="color:var(--muted)">identical so far: both policies made the same decisions</div>`;
  $("divlog").innerHTML = h;
}

const KEY = "amot_race_player";
const saved = restore();
loadDay(saved ? saved.day : 1, saved && saved.week === W.week ? saved.t : undefined);

function loop(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  const speed = speedOf();
  if (playing) {
    t += speed * dt;
    if (t >= day.t1) {
      if ($("auto").checked && dayNo < 7) loadDay(dayNo + 1);
      else { t = day.t1; setPlaying(false); }
    }
  }
  const ib = sides[0].idx(t), ia = sides[1].idx(t), k = ib + ":" + ia;
  sides.forEach(s => s.fire(t, playing, speed));
  if (k !== key || now - lastRender > 90) {
    key = k; lastRender = now;
    const ds = divState(t);
    sides[0].render(t, ib, speed);
    sides[1].render(t, ia, speed);
    const kb = sides[0].kpis(t, ib), ka = sides[1].kpis(t, ia);
    sides[0].showKpis(kb, ka); sides[1].showKpis(ka, kb);
    showLog(ds.n);
    $("cday").textContent = DAYS[dayNo - 1]; $("ctime").textContent = hhmm(t) + ":" + pad(Math.floor((t % 1) * 60));
    if (document.activeElement !== scrub) scrub.value = t;
  }
  if (now - lastSave > 500) { lastSave = now; save(); }
  sides.forEach(s => s.drawFx());
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
</script></body></html>
"""


# ---------------------------------------------------------------------------------------------
# 3c. Operator Gantt player (view 3): one row per operator, task segments grow with the clock
# ---------------------------------------------------------------------------------------------
# One fixed-size canvas, redrawn from the pre-computed segments.  Utilization per operator =
# busy time / time on duty up to the clock; the total equals the model's sum(BT) / WT.

GANTT_HTML = r"""
<!DOCTYPE html><html><head><meta charset="utf-8"><style>
/*__CORE_CSS__*/
#legend{display:flex;flex-wrap:wrap;align-items:center;gap:4px 24px;margin:11px 4px 0;color:var(--muted);font-size:11px}
#legend .lg{display:flex;align-items:center;gap:13px} #legend .h{color:var(--text);font-weight:600}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px}
#chart{position:relative;margin-top:14px;background:var(--panel);border:1px solid var(--border);border-radius:10px}
#cv{display:block}
#tip{position:absolute;left:0;top:0;z-index:20;display:none;pointer-events:none;width:270px;
  background:#0E1A2E;border:1px solid var(--gold);border-radius:9px;padding:7px 10px;
  font-size:11.5px;line-height:1.45;box-shadow:0 6px 18px rgba(0,0,0,.45)}
#tip b{color:var(--gold)} #tip .k{color:var(--muted)}
#kpis{display:grid;grid-template-columns:1.7fr repeat(5,minmax(0,1fr));gap:8px;margin-top:16px}
.kpi{background:var(--panel);border:1px solid var(--border);border-radius:10px;padding:8px 10px;height:74px;overflow:hidden}
.kpi .v{font-size:17px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.2}
.kpi .k{color:var(--muted);font-size:10.5px;line-height:1.3}
.kpi.main{border-color:var(--gold)} .kpi.main .v{font-size:20px;color:var(--gold)}
.kpi.main .k b{color:var(--text);font-weight:600}
</style></head><body>
<div id="bar">
  <div class="row">
    <div id="clock"><span class="d" id="cday"></span><span class="h" id="ctime"></span></div>
    <button id="play" title="Play / pause (space bar)">▶ Play</button>
    <button id="step" title="Jump to the next task change">⏭ Step</button>
    <div class="ctl"><div class="lbl"><b>Speed</b><span id="speedlbl"></span></div>
      <input type="range" id="speed" min="0" max="100" value="55" title="Simulated minutes per real second"></div>
    <div class="ctl" id="tod"><div class="lbl"><b>Time of day</b><span>drag to jump</span></div>
      <input type="range" id="scrub" step="0.05"></div>
  </div>
  <div class="row">
    <div id="days"></div>
    <label class="chk" title="When a day ends during playback, continue with the next day">
      <input type="checkbox" id="auto" checked> auto-advance days</label>
    <span class="grow"></span><span class="pol" id="pol"></span>
  </div>
</div>
<div id="legend"></div>
<div id="chart"><canvas id="cv"></canvas><div id="tip"></div></div>
<div id="kpis"></div>
<script>
const W = __DATA__;
const C = W.colors;
const TASK_COL = [C.t_free, C.t_brief, C.t_prep, C.t_hint];
const TASK_TXT = ["free", "briefing", "room prep", "hint"];
//__CORE_JS__

// ---- fixed geometry (px): label column | time chart | utilization column; rows; strip
const LBL = 150, UTIL = 170, AXIS = 24, ROWS_H = 252, GAP = 22, STRIP = 78, BOTTOM = 8;
const CH = AXIS + ROWS_H + GAP + STRIP + BOTTOM;
const cv = $("cv"), g = cv.getContext("2d");
let CW = 0, dpr = 1;
function resize() {
  CW = $("chart").clientWidth; dpr = window.devicePixelRatio || 1;
  cv.width = CW * dpr; cv.height = CH * dpr; cv.style.width = CW + "px"; cv.style.height = CH + "px";
}
let day = null, dayNo = 1, t = 0, playing = false, last = performance.now(), lastRender = 0, lastSave = 0;
let changes = [], mouse = null;
const xOf = (tt) => LBL + (tt - day.t0) / (day.t1 - day.t0) * (CW - LBL - UTIL - 12);
const tOf = (x) => day.t0 + (x - LBL) / (CW - LBL - UTIL - 12) * (day.t1 - day.t0);
const rowH = () => Math.min(46, ROWS_H / Math.max(1, day.rows.length));

// ---- live quantities up to the clock t
function opStats(r, tt) {
  const by = [0, 0, 0, 0];
  for (const s of r.segs) if (s[0] < tt) by[s[2]] += Math.min(s[1], tt) - s[0];
  const duty = Math.max(0, Math.min(tt, r.left ?? Infinity) - r.on);
  const busy = by[1] + by[2] + by[3];
  return { by, busy, duty, util: duty > 0 ? 100 * busy / duty : null };
}
function current(r, tt) {                       // segment running at tt (or null)
  for (const s of r.segs) if (s[0] <= tt && tt < s[1]) return s;
  return null;
}
function stepAt(tt) { let cur = [day.t0, 0, 0]; for (const s of day.steps) { if (s[0] > tt) break; cur = s; } return cur; }
function target(s) {
  if (s[2] === 2) return W.rooms[s[4] - 1].name;
  return "g" + s[3];
}

// ---- drawing
function draw() {
  const R = day.rows, rh = rowH(), x0 = LBL, x1 = CW - UTIL - 12;
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, CW, CH);
  g.font = "11px Rubik, system-ui, sans-serif"; g.textBaseline = "middle";
  // hour grid + labels
  for (let h = Math.ceil(day.t0 / 60) * 60; h <= day.t1; h += 60) {
    const x = xOf(h);
    g.strokeStyle = "rgba(154,164,181,.13)"; g.lineWidth = 1;
    g.beginPath(); g.moveTo(x + .5, AXIS - 4); g.lineTo(x + .5, AXIS + ROWS_H + GAP + STRIP); g.stroke();
    g.fillStyle = C.muted; g.textAlign = "center"; g.fillText(hhmm(h), x, 12);
  }
  // rows
  R.forEach((r, i) => {
    const y = AXIS + i * rh, cy = y + rh / 2, bh = Math.min(20, rh - 14);
    if (i % 2) { g.fillStyle = "rgba(255,255,255,.018)"; g.fillRect(0, y, CW, rh); }
    // on-duty band: shift start -> scheduled end (solid), -> actual leaving (overtime, dashed)
    const left = r.left ?? day.t1;
    g.fillStyle = "rgba(42,61,99,.55)";
    g.fillRect(xOf(r.on), cy - bh / 2 - 3, xOf(Math.min(r.end, left)) - xOf(r.on), bh + 6);
    const otEnd = Math.min(left, t);              // overtime is drawn only as it happens
    if (otEnd > r.end) { g.setLineDash([3, 3]); g.strokeStyle = "rgba(154,164,181,.6)";
      g.strokeRect(xOf(r.end), cy - bh / 2 - 3, xOf(otEnd) - xOf(r.end), bh + 6); g.setLineDash([]); }
    // shift boundaries: gold ticks at the shift start and the scheduled end
    g.strokeStyle = C.gold; g.lineWidth = 2;
    for (const b of [r.on, r.end]) { const x = Math.round(xOf(b)) + .5; g.beginPath(); g.moveTo(x, cy - bh / 2 - 7); g.lineTo(x, cy + bh / 2 + 7); g.stroke(); }
    g.lineWidth = 1;
    // task segments up to the clock
    for (const s of r.segs) {
      if (s[0] >= t) break;
      const a = xOf(s[0]), b = xOf(Math.min(s[1], t));
      g.fillStyle = TASK_COL[s[2]]; g.fillRect(a, cy - bh / 2, Math.max(1.5, b - a), bh);
    }
    // label column: avatar coloured by the current task + id, shift and hours
    const cur = current(r, t), present = t >= r.on && t < left;
    g.globalAlpha = present ? 1 : .4;
    g.fillStyle = TASK_COL[cur ? cur[2] : 0]; g.beginPath(); g.arc(22, cy, 12, 0, 7); g.fill();
    g.fillStyle = C.ink; g.textAlign = "center"; g.font = "bold 10.5px Rubik, system-ui"; g.fillText(r.id, 22, cy + .5);
    g.textAlign = "left"; g.fillStyle = C.text; g.font = "600 12px Rubik, system-ui"; g.fillText("op" + r.id, 42, cy - 7);
    g.fillStyle = C.muted; g.font = "10.5px Rubik, system-ui";
    g.fillText((r.shift === 0 ? "morning " : "evening ") + hhmm(r.on) + "–" + hhmm(r.end), 42, cy + 8);
    g.globalAlpha = 1;
    // utilization column
    const st = opStats(r, t), ux = x1 + 18, uw = UTIL - 70;
    g.fillStyle = C.panel2; g.fillRect(ux, cy - 6, uw, 12);
    if (st.util !== null) {
      let xx = ux;                                   // bar split by task
      for (const a of [1, 2, 3]) { const w = uw * st.by[a] / Math.max(st.duty, 1e-9); g.fillStyle = TASK_COL[a]; g.fillRect(xx, cy - 6, w, 12); xx += w; }
    }
    g.strokeStyle = C.border; g.strokeRect(ux + .5, cy - 5.5, uw, 11);
    g.fillStyle = C.text; g.font = "600 12px Rubik, system-ui"; g.textAlign = "left";
    g.fillText(st.util === null ? "–" : st.util.toFixed(0) + "%", ux + uw + 8, cy + .5);
  });
  g.fillStyle = C.muted; g.font = "10.5px Rubik, system-ui"; g.textAlign = "left";
  g.fillText("busy ÷ on duty", x1 + 18, 12);
  // strip: operators busy vs on duty (step functions up to t)
  const sy = AXIS + ROWS_H + GAP, maxOn = Math.max(1, ...day.steps.map(s => s[2]));
  const yv = (v) => sy + STRIP - v / maxOn * (STRIP - 6);
  g.fillStyle = C.text; g.textAlign = "left"; g.font = "600 11.5px Rubik, system-ui";
  g.fillText("Operators", 14, sy + 14);
  g.fillStyle = C.muted; g.font = "10.5px Rubik, system-ui";
  g.fillText("busy (gold) vs", 14, sy + 30); g.fillText("on duty (outline)", 14, sy + 44);
  g.textAlign = "right";                        // y axis: 0 and the day's maximum only
  for (const v of [0, maxOn]) g.fillText(v, LBL - 6, yv(v));
  const path = (k, fill) => {
    g.beginPath(); g.moveTo(xOf(day.t0), yv(0)); let pv = 0;
    for (const s of day.steps) { if (s[0] > t) break; const x = xOf(s[0]); g.lineTo(x, yv(pv)); g.lineTo(x, yv(s[k])); pv = s[k]; }
    g.lineTo(xOf(t), yv(pv));
    if (fill) { g.lineTo(xOf(t), yv(0)); g.closePath(); g.fill(); } else g.stroke();
  };
  g.fillStyle = "rgba(42,61,99,.55)"; path(2, true);
  g.strokeStyle = C.muted; g.lineWidth = 1.2; path(2, false);
  g.fillStyle = "rgba(217,164,65,.75)"; path(1, true);
  g.lineWidth = 1;
  // now line
  const nx = Math.round(xOf(t)) + .5;
  g.strokeStyle = C.gold; g.lineWidth = 2; g.beginPath(); g.moveTo(nx, AXIS - 6); g.lineTo(nx, sy + STRIP); g.stroke(); g.lineWidth = 1;
  // hover crosshair
  if (mouse && mouse.x > x0 && mouse.x < x1) { g.strokeStyle = "rgba(232,227,214,.35)"; g.setLineDash([2, 3]);
    g.beginPath(); g.moveTo(mouse.x + .5, AXIS); g.lineTo(mouse.x + .5, sy + STRIP); g.stroke(); g.setLineDash([]); }
}

// ---- KPIs of the day up to the clock
function kpis() {
  let busy = 0, duty = 0; const by = [0, 0, 0, 0];
  for (const r of day.rows) { const s = opStats(r, t); busy += s.busy; duty += s.duty; for (const a of [1, 2, 3]) by[a] += s.by[a]; }
  // share of the on-duty clock time in which EVERY operator present is busy, and the peak
  let all = 0, open = 0, peak = 0, peakOf = 0;
  for (let i = 0; i < day.steps.length; i++) {
    const s = day.steps[i]; if (s[0] >= t) break;
    const e = Math.min(i + 1 < day.steps.length ? day.steps[i + 1][0] : t, t);
    if (s[2] > 0) { open += e - s[0]; if (s[1] === s[2]) all += e - s[0]; }
    if (s[1] > peak || (s[1] === peak && s[2] < peakOf)) { peak = s[1]; peakOf = s[2]; }
  }
  const pct = (x) => duty > 0 ? (100 * x / duty).toFixed(1) + "%" : "–";
  const u = duty > 0 ? 100 * busy / duty : null;
  const card = (v, k, cls = "", tip = "") => `<div class="kpi ${cls}" title="${tip}"><div class="v">${v}</div><div class="k">${k}</div></div>`;
  $("kpis").innerHTML =
    card(u === null ? "–" : u.toFixed(1) + "%", u === null ? "nobody on duty yet" :
      `operator utilization today · idle <b>${(100 - u).toFixed(0)}%</b> of their time → <b>operators are not the bottleneck</b>`, "main",
      "Busy time / time on duty of all operators so far today = the model's sum(BT) / WT")
    + card(pct(by[1]), "briefing", "", "Share of the on-duty time spent briefing")
    + card(pct(by[2]), "room prep", "", "Share of the on-duty time spent preparing rooms")
    + card(pct(by[3]), "hint giving", "", "Share of the on-duty time spent giving hints")
    + card(open > 0 ? (100 * all / open).toFixed(1) + "%" : "–", "of the time ALL operators are busy",
      "", "Share of the opening time (someone on duty) in which every operator present is busy, so a new task would have to wait")
    + card(peakOf ? `${peak} of ${peakOf}` : "–", "most operators busy at once", "", "Peak number of operators busy at the same time today");
}

// ---- hover: a segment, an operator row or the strip
function hover() {
  const tip = $("tip");
  if (!mouse) { tip.style.display = "none"; return; }
  const { x, y } = mouse, rh = rowH(), i = Math.floor((y - AXIS) / rh), x1 = CW - UTIL - 12;
  let html = null;
  if (y >= AXIS && i >= 0 && i < day.rows.length) {
    const r = day.rows[i], st = opStats(r, t), tt = tOf(x);
    const seg = x > LBL && x < x1 && tt <= t ? r.segs.find(s => s[0] <= tt && tt <= Math.min(s[1], t)) : null;
    if (seg) {
      const e = Math.min(seg[1], t);
      html = `<b>op${r.id}</b> · ${TASK_TXT[seg[2]]} ${target(seg)}<br/><span class="k">from</span> ${hhmm(seg[0])} <span class="k">to</span> ${seg[1] > t ? "now" : hhmm(seg[1])} · ${(e - seg[0]).toFixed(1)} min`;
    } else {
      html = `<b>op${r.id}</b> · ${r.shift === 0 ? "morning" : "evening"} shift<br/>
        <span class="k">on duty:</span> ${hhmm(r.on)} → ${hhmm(r.end)} (scheduled)${r.left !== null && r.left > r.end + 0.01 ? ", left " + hhmm(r.left) : ""}<br/>
        <span class="k">so far:</span> busy ${st.busy.toFixed(0)} of ${st.duty.toFixed(0)} min = <b>${st.util === null ? "–" : st.util.toFixed(1) + "%"}</b><br/>
        <span class="k">briefing</span> ${st.by[1].toFixed(0)} · <span class="k">prep</span> ${st.by[2].toFixed(0)} · <span class="k">hints</span> ${st.by[3].toFixed(0)} min<br/>
        <span class="k">segments so far:</span> ${r.segs.filter(s => s[0] < t).length}`;
    }
  } else if (y > AXIS + ROWS_H + GAP - 4 && x > LBL && x < x1) {
    const tt = tOf(x);
    if (tt <= t) { const s = stepAt(tt); html = `<b>${hhmm(tt)}</b> · ${s[1]} of ${s[2]} operators busy`; }
  }
  if (!html) { tip.style.display = "none"; return; }
  tip.innerHTML = html; tip.style.display = "block";
  const left = clamp(x + 14, 4, CW - 276), top = y + 16 + tip.offsetHeight < CH ? y + 16 : y - tip.offsetHeight - 10;
  tip.style.transform = `translate(${left}px,${top}px)`;
}
cv.addEventListener("mousemove", (e) => { const b = cv.getBoundingClientRect(); mouse = { x: e.clientX - b.left, y: e.clientY - b.top }; lastRender = 0; });
cv.addEventListener("mouseleave", () => { mouse = null; lastRender = 0; });

// ---- controls
const scrub = $("scrub");
function seekTo(x) { t = clamp(x, day.t0, day.t1); lastRender = 0; }
function loadDay(d, tStart) {
  dayNo = d; day = W.days[d - 1];
  changes = [...new Set(day.rows.flatMap(r => r.segs.flatMap(s => [s[0], s[1]])).concat(day.rows.flatMap(r => [r.on, r.end])))].sort((a, b) => a - b);
  scrub.min = day.t0; scrub.max = day.t1;
  [...$("days").children].forEach((b, i) => b.classList.toggle("on", i + 1 === d));
  seekTo(tStart ?? day.t0);
}
initDayButtons();
$("play").onclick = () => { if (t >= day.t1) seekTo(day.t0); setPlaying(!playing); };
$("step").onclick = () => { setPlaying(false); const nx = changes.find(c => c > t + 1e-6); if (nx !== undefined) seekTo(nx); };
$("speed").oninput = showSpeed;
scrub.oninput = () => { setPlaying(false); seekTo(+scrub.value); };
$("pol").textContent = `${W.policyName} · week ${W.week + 1}`; $("pol").style.background = W.policyColor;
$("legend").innerHTML = `<div class="lg"><span class="h">Tasks</span>` + [1, 2, 3].map(a => `<span><span class="sw" style="background:${TASK_COL[a]}"></span>${TASK_TXT[a]}</span>`).join("") + `</div>`
  + `<div class="lg"><span class="h">Shift</span><span><span class="sw" style="background:rgba(42,61,99,1)"></span>on duty</span><span><span class="sw" style="background:transparent;border:1px dashed #9AA4B5"></span>after scheduled end</span><span><span class="sw" style="background:${C.gold};width:3px;border-radius:0"></span>shift start / scheduled end</span></div>`
  + `<div class="lg"><span><span class="sw" style="background:rgba(217,164,65,.75)"></span>operators busy</span><span><span class="sw" style="background:${C.gold};width:3px;border-radius:0"></span>now</span></div>`
  + `<div class="lg"><span>🖱 hover a bar or an operator for details</span></div>`;

const KEY = "amot_gantt_player";
const saved = restore();
resize(); window.addEventListener("resize", () => { resize(); lastRender = 0; });
loadDay(saved ? saved.day : 1, saved && saved.week === W.week ? saved.t : undefined);

function loop(now) {
  const dt = Math.min(0.1, (now - last) / 1000); last = now;
  if (playing) {
    t += speedOf() * dt;
    if (t >= day.t1) { if ($("auto").checked && dayNo < 7) loadDay(dayNo + 1); else { t = day.t1; setPlaying(false); } }
  }
  if (now - lastRender > 60) {
    lastRender = now; draw(); kpis(); hover();
    $("cday").textContent = DAYS[dayNo - 1]; $("ctime").textContent = hhmm(t) + ":" + pad(Math.floor((t % 1) * 60));
    if (document.activeElement !== scrub) scrub.value = t;
  }
  if (now - lastSave > 500) { lastSave = now; save(); }
  requestAnimationFrame(loop);
}
requestAnimationFrame(loop);
</script></body></html>
"""


# =============================================================================================
# SECTION 4 -- VIEWS
# =============================================================================================

def _keep(widget_key: str) -> None:
    """Copy a header widget's value to a '<key>_kept' entry: a widget that is not drawn in
    a run (e.g. the Policy toggle in the policy race) would otherwise lose its value."""
    st.session_state[widget_key + "_kept"] = st.session_state[widget_key]


def _keep_week() -> None:
    """The Week box shows 1..50; the kept value is the week INDEX 0..49 (seeds, results/)."""
    st.session_state["week_kept"] = int(st.session_state["week"]) - 1


def _static_box(label: str, html: str) -> None:
    """A label + 40 px box with the same geometry as the header widgets (Week / Policy)."""
    st.markdown(f"""<div class="vs"><div class="vsl">{label}</div><div class="vsb">{html}</div>
                </div>""", unsafe_allow_html=True)


def header(mode: str = "single") -> dict:
    """Page header: logo and title, then the selection for the open view.  mode "single" =
    Week + Policy, "race" = Week + "Base vs Alternative", "results" = a static source box.
    Returns {"week": index 0..49 (shown as 1..50), "policy"}; both are kept across tabs."""
    week = st.session_state.setdefault("week_kept", 0)
    policy = st.session_state.setdefault("policy_kept", "base")
    left, c_week, c_pol = st.columns([5.4, 1.1, 2.7], vertical_alignment="center")
    with left:
        title_bar()
    if mode in ("single", "race"):
        with c_week:            # displayed 1..50, stored as the seed index 0..49
            week = st.number_input("Week", 1, S.N_WEEKS, week + 1, 1, key="week",
                                   on_change=_keep_week) - 1
    with c_pol:
        if mode == "single":
            policy = st.segmented_control("Policy", ["base", "alt"], default=policy,
                                          required=True, format_func=lambda p: POLICY_NAMES[p],
                                          width="stretch", key="policy", on_change=_keep,
                                          args=("policy",))
        elif mode == "race":
            _static_box("Policies", f"""
                <span><i style="background:{POLICY_COLORS['base']}"></i>Base</span>
                <span class="m">vs</span>
                <span><i style="background:{POLICY_COLORS['alt']}"></i>Alternative</span>""")
        else:
            _static_box("Source", '<span>results/</span><span class="m">·</span>'
                                  '<span class="m">50 weeks × 2 policies, read only</span>')
    return dict(week=int(week), policy=policy)


# Fixed player height (px).  Not "content": auto-sizing to the content made the iframe and
# the page resize during playback (a scrollbar / re-wrap feedback loop -> visible jitter).
FLOOR_HEIGHT = 590


def view_floor(sel: dict) -> None:
    """View 1 -- live escape-room floor map."""
    payload = week_payload(sel["week"], sel["policy"])
    st.iframe(player_html(payload), height=FLOOR_HEIGHT)


# Fixed height of the race player (px), same reason as FLOOR_HEIGHT.  Measured: the content
# reaches at most 585 px (week 0, every 10 minutes of all 7 days, 1280 px wide window).
RACE_HEIGHT = 615


def view_race(sel: dict) -> None:
    """View 2 -- policy race: the same day under both policies with the same seeds, one
    shared clock, live KPIs with their gap, divergence markers."""
    st.iframe(player_html(race_payload(sel["week"]), RACE_HTML), height=RACE_HEIGHT)


# Fixed height of the Gantt player (px): bar + legend + one fixed-size canvas + KPI row.
GANTT_HEIGHT = 615


def view_gantt(sel: dict) -> None:
    """View 3 -- live operator Gantt: task segments per operator growing with the clock,
    shift boundaries, live utilization per operator and in total."""
    st.iframe(player_html(gantt_payload(sel["week"], sel["policy"]), GANTT_HTML),
              height=GANTT_HEIGHT)


RESULTS = ROOT / "results"


# ---------------------------------------------------------------------------------------------
# View 4 -- Results (read-only view of the official results/ files)
# ---------------------------------------------------------------------------------------------

# the 5 measures in the report's order (m1..m5 = figure file prefixes)
RESULT_MEASURES = [("utilization", "m1_operator_utilization", "Total", "", "Operator utilization", 0),
                   ("delay", "m2_game_start_delay", "All", "All", "Game-start delay", -1),
                   ("room_play", "m3_room_play_time", "All", "All", "Room play time", 0),
                   ("hint_wait", "m4_hint_wait", "All", "", "Hint wait", -1),
                   ("success", "m5_success_rate", "All", "All", "Success rate", 1)]


@st.cache_data(show_spinner=False)
def load_comparison(mtime: float) -> pd.DataFrame:
    """results/policy_comparison.csv (keys as text; cached until the file changes)."""
    df = pd.read_csv(RESULTS / "policy_comparison.csv", keep_default_na=False,
                     dtype={"key1": str, "key2": str})
    num = [c for c in df.columns if c not in ("measure", "key1", "key2", "unit", "significant")]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    df["significant"] = df["significant"].astype(str) == "True"
    return df


def _ci(lo: float, hi: float, nd: int = 2) -> str:
    """'[lo, hi]' with nd decimals ('–' if undefined)."""
    return "–" if math.isnan(lo) or math.isnan(hi) else f"[{lo:.{nd}f}, {hi:.{nd}f}]"


def result_cards(comp: pd.DataFrame) -> str:
    """One card per measure: base and alternative mean with 95% CI, paired difference."""
    cards = ""
    for m, _, k1, k2, label, better in RESULT_MEASURES:
        r = comp[(comp.measure == m) & (comp.key1 == k1) & (comp.key2 == k2)].iloc[0]
        u, nd = r["unit"], 2
        sig = bool(r["significant"])
        verdict = "no significant difference"
        if sig:
            verdict = "significant" + ("" if not better else
                                       (" · Alt better" if r["diff"] * better > 0 else " · Base better"))
        cards += f"""<div class="rc{' sig' if sig else ''}"><div class="t">{label} <span>({u})</span></div>
          <div class="pp"><div><i style="background:{POLICY_COLORS['base']}"></i>Base
            <b>{r['base_mean']:.{nd}f}</b><span>{_ci(r['base_ci_low'], r['base_ci_high'])}</span></div>
          <div><i style="background:{POLICY_COLORS['alt']}"></i>Alt
            <b>{r['alt_mean']:.{nd}f}</b><span>{_ci(r['alt_ci_low'], r['alt_ci_high'])}</span></div></div>
          <div class="d">Alt − Base <b>{r['diff']:+.{nd}f}</b> {_ci(r['diff_ci_low'], r['diff_ci_high'])}
            · {r['pct_diff']:+.1f}%</div><div class="v">{'✔ ' if sig else ''}{verdict}</div></div>"""
    return f'<div class="rcs">{cards}</div>'


DIFF_COL = "Alt − Base [95% CI]"
CONTENT_W = 1094          # px, width of the page content at the tested 1280 px window
TABLE_ROW_H = 35          # px, row height of st.dataframe
TABLE_MAX_H = 315         # px, taller tables scroll (the caption stays on screen)
COLUMN_GAP = 24           # px, gap between the figure and the table columns
_TABLE_FONT = ImageFont.truetype(str(ROOT / "static" / "fonts" / "Rubik-VariableFont_wght.ttf"), 14)


def column_widths(table: pd.DataFrame, pad: int = 26, min_w: int = 56) -> dict[str, int]:
    """Width (px) of each table column from its widest text (header or value), so no value
    is clipped."""
    return {col: max(min_w, int(max(_TABLE_FONT.getlength(str(v)) for v in [col, *table[col]])) + pad)
            for col in table.columns}


def comparison_table(comp: pd.DataFrame, measure: str) -> pd.DataFrame:
    """The comparison rows of one measure, formatted for display: mean [95% CI] per policy,
    paired difference Alt - Base [95% CI] (✔ = significant), % difference."""
    c = comp[comp.measure == measure]
    cell = [a if not b else ("All" if a == b == S.ALL else f"{a} · {b}")
            for a, b in zip(c.key1, c.key2)]
    mean_ci = lambda m, lo, hi: ("–" if math.isnan(m) else f"{m:.2f} {_ci(lo, hi)}")
    return pd.DataFrame({
        "Cell": cell,
        "Base [95% CI]": [mean_ci(*x) for x in zip(c.base_mean, c.base_ci_low, c.base_ci_high)],
        "Alt [95% CI]": [mean_ci(*x) for x in zip(c.alt_mean, c.alt_ci_low, c.alt_ci_high)],
        DIFF_COL: ["–" if math.isnan(d) else
                                 f"{d:+.3f} {_ci(lo, hi, 3)}" + (" ✔" if sig else "")
                                 for d, lo, hi, sig in zip(c["diff"], c.diff_ci_low,
                                                           c.diff_ci_high, c.significant)],
        "% diff": c.pct_diff.round(1)})


def view_results(sel: dict) -> None:
    """View 4 -- the official results: the 5 measures, the policy comparison table (means,
    paired differences, 95% CI) and the report figures, all read from results/."""
    path = RESULTS / "policy_comparison.csv"
    if not path.exists():
        st.warning("results/policy_comparison.csv not found: run `python Simulation_Group18.py` first.")
        return
    comp = load_comparison(path.stat().st_mtime)
    st.markdown(result_cards(comp), unsafe_allow_html=True)
    names = {m: label for m, _, _, _, label, _ in RESULT_MEASURES}
    measure = st.segmented_control("Measure", list(names), default=RESULT_MEASURES[0][0], required=True,
                                   format_func=lambda m: names[m], key="res_m",
                                   label_visibility="collapsed")
    fig_name = next(f for m, f, *_ in RESULT_MEASURES if m == measure)
    table = comparison_table(comp, measure)
    widths = column_widths(table)
    table_w = sum(widths.values()) + 8                 # + the frame
    left, right = st.columns([CONTENT_W - COLUMN_GAP - table_w, table_w], gap="medium")
    with left:
        img = RESULTS / "figures" / f"{fig_name}_combined.png"
        if img.exists():
            w, h = Image.open(img).size        # wide figures fill the column; tall ones are
            fit = int(390 * w / h)               # limited to about 390 px high
            st.image(str(img), width="stretch" if fit >= 500 else fit)
    with right:
        config = {col: st.column_config.TextColumn(width=w) for col, w in widths.items()}
        config[DIFF_COL] = st.column_config.TextColumn(
            width=widths[DIFF_COL], help="✔ = significant: the paired 95% CI excludes 0")
        config["% diff"] = st.column_config.NumberColumn(width=widths["% diff"], format="%+.1f")
        st.dataframe(table, hide_index=True, width="stretch", column_config=config,
                     height=min(TABLE_MAX_H, TABLE_ROW_H * (len(table) + 1) + 3))
        n = comp.loc[comp.measure == measure, "n_pairs"]
        n_txt = f"n = {int(n.max())} paired weeks" + (
            f" (min. {int(n.min())} in cells with empty weeks)" if n.min() < n.max() else "")
        st.caption(f"{names[measure]} · results/policy_comparison.csv · Alt − Base paired over "
                   f"the same weeks (common random numbers), 95% t-interval, ✔ = significant · {n_txt} · "
                   f"{MEASURES_NOTE.get(measure, '')}")


MEASURES_NOTE = {"hint_wait": "values in seconds", "delay": "values in minutes",
                 "utilization": "% of on-duty time", "room_play": "% of opening time",
                 "success": "% of games"}


# =============================================================================================
# SECTION 5 -- main()
# =============================================================================================

def main() -> None:
    """Build the page: header, tabs, and only the open tab's view."""
    setup_page()
    logo_intro()
    # The header is drawn above the tabs but filled after them, because it depends on the
    # open tab (e.g. no policy toggle in the policy race).  on_change="rerun" = only the open tab
    # is built (each player restores its day / time from sessionStorage).
    top = st.container()
    tabs = st.tabs(["🏠 Live floor", "🏁 Policy race", "📊 Operator Gantt", "📑 Results"],
                   key="tab", on_change="rerun")
    modes = ["single", "race", "single", "results"]
    with top:
        sel = header(next((m for tab, m in zip(tabs, modes) if tab.open), "single"))
    views = [view_floor, view_race, view_gantt, view_results]
    # Opening the Results tab always starts at the first measure (Operator utilization): the
    # measure choice is dropped whenever the Results tab is entered from another tab (or on a
    # fresh load), and kept only while you stay on it.
    open_i = next((i for i, tab in enumerate(tabs) if tab.open), 0)
    if views[open_i] is view_results and st.session_state.get("tab_prev") != open_i:
        st.session_state.pop("res_m", None)
    st.session_state["tab_prev"] = open_i
    for tab, view in zip(tabs, views):
        if tab.open:
            with tab:
                view(sel)


if __name__ == "__main__":
    main()
