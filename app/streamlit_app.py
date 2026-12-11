"""Streamlit front end of the gym schedule optimizer (same look as the BESS valuation app).

Start from the repository root:

    poetry install --with app
    poetry run streamlit run app/streamlit_app.py

Pages
* Today: training plan of one day (default: today) - warm-up and exercises in order, duration, editable weights,
  share of the session per muscle group, "Start training" button. The training window shows one exercise at a
  time with Start / Stop and a stopwatch; Stop brings the next exercise. Times go to data/training_log.sqlite.
* Week: the seven days of a week, weekly sets per muscle group against the target, muscle x day load.
* Month: rolling 7-day volume per muscle group over a month (should be nearly flat at the target).
* Training plans: plan configurations (session length, warm-up, muscle weights, training days, focus).
* Muscle groups: exercises per muscle group, reachable weekly sets, add / edit exercises per group.
* Exercises: the exercise list (data/exercises.json) as an editable table.
* Settings: recovery times, volume targets, variety.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

import shutil
from dataclasses import replace
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run without installing the package

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from gym_schedule.exercise import DEFAULT_EXERCISES, Exercise, load_exercises, save_exercises
from gym_schedule.muscles import MUSCLE_GROUPS, display_name
from gym_schedule.optimizer import PlanningError, capacity
from gym_schedule.plan_config import PlanCatalog, PlanConfig, load_plan_catalog, save_plan_catalog
from gym_schedule.planner import DEFAULT_PLANS, DayPlan, Planner, WeekPlan, monday
from gym_schedule.settings import DEFAULT_SETTINGS, Settings, load_settings, save_settings
from gym_schedule.training_log import TrainingLog

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WD_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ACCENT, MUTED, SURFACE = "#9b6dff", "#9aa4b2", "#141c2b"  # purple highlight

CSS = """
<style>
  .block-container {padding-top: 4.25rem; max-width: 1440px;}
  [data-testid="stVegaLiteChart"] {overflow-x: auto;}
  .page-kicker {color: #b79cff; font-size: 0.78rem; font-weight: 600; letter-spacing: 0.08em;
                text-transform: uppercase; margin-bottom: -0.4rem;}
  .page-subtitle {color: #9aa4b2; margin: -0.5rem 0 1.6rem 0;}
  .facts {color: #9aa4b2; font-size: 0.86rem; line-height: 1.55;}
  .facts b {color: #e6e9ef; font-weight: 500;}
  div[data-testid="stMetric"] {background: #121a27; border: 1px solid #1e2633;
                               border-radius: 10px; padding: 0.9rem 1.1rem;}
  div[data-testid="stMetricLabel"] p {color: #9aa4b2; font-size: 0.8rem;}
  .day-card {background: #121a27; border: 1px solid #1e2633; border-radius: 10px;
             padding: 0.7rem 0.8rem; min-height: 5.4rem;}
  .day-card.active {border-color: #9b6dff; box-shadow: 0 0 0 1px #9b6dff inset;}
  .day-card .wd {color: #9aa4b2; font-size: 0.76rem; font-weight: 600; text-transform: uppercase;
                 letter-spacing: 0.06em;}
  .day-card .dt {color: #e6e9ef; font-weight: 600;}
  .day-card .info {color: #9aa4b2; font-size: 0.82rem;}
  .day-card .rest {color: #6b7685; font-size: 0.82rem;}
  .day-card.week {min-height: 100%; padding: 0.7rem 0.6rem;}
  .day-card .warm {color: #b79cff; font-size: 0.74rem; margin-top: 0.35rem;}
  .ex-list {color: #e6e9ef; font-size: 0.76rem; line-height: 1.4; padding-left: 1.0rem; margin: 0.35rem 0 0 0;
            hyphens: auto; overflow-wrap: normal;}
  .ex-list li {margin-bottom: 0.25rem;}
  .ex-list li::marker {color: #9b6dff;}
  div[data-testid="stMetricValue"] {color: #e6e9ef;}
  div[data-testid="stMetric"]:first-child {border-left: 3px solid #9b6dff;}
  .workout-card {background: #141c2b; border: 1px solid #2a3346; border-left: 4px solid #9b6dff;
                 border-radius: 12px; padding: 1.4rem 1.6rem; margin: 0.4rem 0 1rem 0;}
  .wk-step {color: #b79cff; font-size: 0.8rem; font-weight: 600; letter-spacing: 0.08em; text-transform: uppercase;}
  .wk-name {color: #e6e9ef; font-size: 2.1rem; font-weight: 700; line-height: 1.2; margin: 0.3rem 0 1rem 0;}
  .wk-grid {display: grid; grid-template-columns: repeat(auto-fit, minmax(130px, 1fr)); gap: 0.8rem 1.2rem;}
  .wk-grid span {display: block; color: #9aa4b2; font-size: 0.78rem;}
  .wk-grid b {color: #e6e9ef; font-size: 1.35rem; font-weight: 600;}
  .wk-note {color: #9aa4b2; font-size: 0.85rem; margin-top: 1rem;}
  .wk-next {color: #9aa4b2; font-size: 0.85rem; line-height: 1.6;}
  .wk-next b {color: #e6e9ef; font-weight: 500;}
  [class*="st-key-bigbtn"] button {min-height: 4.2rem; font-size: 1.35rem; font-weight: 600;}
</style>
"""


def _header(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f'<div class="page-kicker">{kicker}</div>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<div class="page-subtitle">{subtitle}</div>', unsafe_allow_html=True)


def _fmt_date(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()]}, {d.day} {d:%b %Y}"


def _fmt_min(seconds: int) -> str:
    m = round(seconds / 60)
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def _planner() -> Planner:
    catalog = load_plan_catalog()
    if st.session_state.get("plan_id") not in catalog.ids():
        st.session_state.plan_id = catalog.default
    return Planner(st.session_state.plan_id)


def _plan_selector(planner: Planner, container=st) -> None:
    """Select box for the training plan; the choice is kept in st.session_state.plan_id."""
    catalog = planner.catalog
    names = {p.id: p.name for p in catalog.plans}
    container.selectbox("Training plan", catalog.ids(), key="plan_id", format_func=names.get,
                        label_visibility="collapsed", help=planner.plan.description or None)


def _get_week(planner: Planner, week_start: date) -> WeekPlan | None:
    try:
        with st.spinner("Optimising the week …"):
            return planner.week(week_start)
    except PlanningError as exc:
        st.error(str(exc))
        return None


def _replan_button(planner: Planner, week_start: date, container=st) -> None:
    """Button: optimise the rest of the week again (days already past, and today once trained, stay)."""
    today = date.today()
    past = week_start + timedelta(days=7) <= monday(today)
    keep_today = bool(TrainingLog().workouts_on(today))
    kept = ("the days before today" + (" and today's logged workout" if keep_today else "")
            if week_start <= today else "nothing – the whole week is open")
    if container.button("Re-optimise", icon=":material/autorenew:", width="stretch", disabled=past,
                        key=f"replan_{week_start.isoformat()}",
                        help="Past weeks stay as they were." if past else
                        f"Plan this week again with another variant. Kept: {kept}. Later weeks are re-planned "
                        "on top of it."):
        try:
            with st.spinner("Re-optimising the week …"):
                planner.replan(week_start, keep_today=keep_today)
            st.toast("Week re-optimised.", icon=":material/autorenew:")
        except PlanningError as exc:
            st.error(str(exc))


def _day_rows(planner: Planner, day: DayPlan) -> pd.DataFrame:
    tr = planner.settings.transition_s
    rows = []
    items = ([(day.warmup, True)] if day.warmup else []) + [(i, False) for i in day.exercises]
    for n, (ex_id, is_warm) in enumerate(items):
        e = planner.warmup_exercise(day) if is_warm else planner.exercise(ex_id)
        if e is None:
            continue
        rows.append({
            "#": "–" if is_warm else str(n if day.warmup else n + 1),
            "Exercise": f"{e.name} (warm-up)" if is_warm else e.name,
            "Sets × reps": e.volume_text(),
            "Reps in reserve": e.rir_text(),
            "Weight": e.weight_text(),
            "Rest": f"{e.rest_s} s" if e.sets > 1 else "–",
            "Time": _fmt_min(e.duration_s(0 if is_warm else tr)),
            "Primary muscles": ", ".join(display_name(m) for m in e.primary),
            "Secondary muscles": ", ".join(display_name(m) for m in e.secondary),
        })
    return pd.DataFrame(rows)


def _day_table(planner: Planner, day: DayPlan) -> None:
    """Plan of the day; the weight column can be edited and saved (the plan itself does not change)."""
    rows = _day_rows(planner, day)
    ids = ([day.warmup] if day.warmup else []) + list(day.exercises)
    rows.insert(0, "id", ids[:len(rows)])
    kg = [planner.exercise(i).weight_kg if not (k == 0 and day.warmup) else None for k, i in enumerate(ids)]
    kg = ["" if w is None else f"{w:g}" for w in kg]  # text: empty cell for bodyweight
    count = [planner.exercise(i).weight_count for i in ids]
    rows.insert(rows.columns.get_loc("Weight"), "kg", kg[:len(rows)])
    rows["Weight"] = [f"{c} × {planner.exercise(i).equipment}" if c > 1 else planner.exercise(i).equipment
                       for i, c in zip(ids, count)]
    rows = rows.rename(columns={"Weight": "Equipment"})
    st.caption("Change the weight in kg directly in the table (per dumbbell or added weight), then save. "
               "The plan itself stays the same.")
    edited = st.data_editor(
        rows, hide_index=True, width="stretch", key=f"day_{day.date}",
        disabled=[c for c in rows.columns if c != "kg"],
        column_config={"id": None, "kg": st.column_config.TextColumn(
            "Weight [kg]", validate=r"^\s*(\d+([.,]\d+)?)?\s*$",
            help="e.g. 22.5 – empty = bodyweight / no weight")})
    changes = {}
    def to_kg(text) -> float | None:
        text = str(text or "").strip().replace(",", ".")
        try:
            return float(text) if text else None
        except ValueError:
            return None

    for ex_id, old, new in zip(edited["id"], kg, edited["kg"]):
        old, new = to_kg(old), to_kg(new)
        if new != old and ex_id != day.warmup:
            changes[ex_id] = new
    if changes and st.button(f"Save {len(changes)} weight(s)", type="primary", icon=":material/save:"):
        exercises = load_exercises()
        for e in exercises:
            if e.id in changes:
                e.weight_kg = changes[e.id]
        save_exercises(exercises)
        st.toast("Weights saved", icon=":material/fitness_center:")
        st.rerun()


def _week_strip(planner: Planner, week: WeekPlan, selected: date) -> None:
    cols = st.columns(7, gap="small")
    for col, day in zip(cols, week.days):
        d = date.fromisoformat(day.date)
        active = " active" if d == selected else ""
        info = (f'<div class="info">{_fmt_min(day.duration_s)} · {len(day.exercises)} exercises'
                + (f' · + {round(day.warmup_s / 60)} min warm-up' if day.warmup_s else '') + '</div>'
                if day.is_training else '<div class="rest">Rest day</div>')
        col.markdown(f'<div class="day-card{active}"><div class="wd">{WD_SHORT[d.weekday()]}</div>'
                     f'<div class="dt">{d.day} {d:%b}</div>{info}</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ page: today


def _session_focus(planner: Planner, day: DayPlan) -> None:
    """Share of the session's weighted sets per muscle group (warm-up not counted)."""
    load = planner.day_load(day)
    total = sum(load.values())
    if not total:
        return
    df = pd.DataFrame([{"Muscle group": display_name(m), "Sets": round(v, 1), "Share": v / total}
                       for m, v in sorted(load.items(), key=lambda kv: -kv[1])])
    st.subheader("Where this session goes")
    st.caption(f"Share of the weighted sets of the session (primary muscle 1, secondary "
               f"{planner.settings.secondary_weight:g}); warm-up not counted.")
    enc_y = alt.Y("Muscle group:N", sort=None, title=None)
    bars = alt.Chart(df).mark_bar(color=ACCENT, cornerRadiusEnd=4, size=14).encode(
        x=alt.X("Share:Q", title=None, axis=alt.Axis(format="%", tickCount=4)), y=enc_y,
        tooltip=["Muscle group", alt.Tooltip("Sets:Q", title="Weighted sets"),
                 alt.Tooltip("Share:Q", format=".0%")])
    labels = alt.Chart(df).mark_text(align="left", dx=6, color="#e6e9ef", fontSize=12).encode(
        x="Share:Q", y=enc_y, text=alt.Text("Share:Q", format=".0%"))
    left, _ = st.columns([1.3, 1])
    left.altair_chart((bars + labels).properties(height=28 * len(df) + 10), width="stretch")


def today_page() -> None:
    planner = _planner()
    if "day" not in st.session_state:
        st.session_state.day = date.today()

    def shift(days: int | None) -> None:
        st.session_state.day = date.today() if days is None else st.session_state.day + timedelta(days=days)

    d: date = st.session_state.day
    c1, c2, c3, c5, c4 = st.columns([1, 1, 1, 1.5, 3])
    _replan_button(planner, monday(d), c5)
    week = _get_week(planner, monday(d))
    if week is None:
        return
    day = week.days[d.weekday()]
    is_today = " · today" if d == date.today() else ""
    _header("Training plan" + is_today, _fmt_date(d),
            f"{planner.plan.name} · max. {planner.settings.max_session_minutes} min of exercises per session, warm-up "
            f"(up to {planner.settings.max_warmup_minutes} min) on top · choose the weight so that each set ends inside the rep "
            f"range with the given reps in reserve")
    _plan_selector(planner, c4)
    c1.button("Previous", icon=":material/chevron_left:", width="stretch", on_click=shift, args=(-1,))
    c2.button("Today", width="stretch", on_click=shift, args=(None,))
    c3.button("Next", icon=":material/chevron_right:", width="stretch", on_click=shift, args=(1,))

    if not day.is_training:
        nxt = next((x for x in week.days if date.fromisoformat(x.date) > d and x.is_training), None)
        msg = "Rest day – recovery is part of the plan."
        if nxt:
            msg += f" Next session: {_fmt_date(date.fromisoformat(nxt.date))}."
        st.info(msg, icon=":material/hotel:")
    else:
        exercises = [planner.exercise(i) for i in day.exercises if planner.exercise(i)]
        primary = sorted({m for e in exercises for m in e.primary}, key=list(MUSCLE_GROUPS).index)
        m = st.columns(4)
        m[0].metric("Exercise time" + (f" (+ {round(day.warmup_s / 60)} min warm-up)" if day.warmup_s else ""),
                    _fmt_min(day.duration_s),
                    help="sets + rests + changing between exercises; the warm-up comes on top")
        m[1].metric("Exercises", len(exercises), help="without warm-up")
        m[2].metric("Sets", sum(e.sets for e in exercises))
        m[3].metric("Muscle groups", len(primary), help=", ".join(display_name(x) for x in primary))
        log = TrainingLog()
        resume = log.open_workout(d) is not None
        with st.container(key="bigbtn"):
            if st.button("Resume training" if resume else "Start training", type="primary", width="stretch",
                         icon=":material/play_arrow:"):
                log.start_workout(d, planner.plan.id)
                st.session_state.training_open = d.isoformat()
        _day_table(planner, day)
        _session_focus(planner, day)
        notes = [(e.name, e.notes) for e in exercises if e.notes]
        if notes:
            with st.expander("Notes on the exercises"):
                for name, note in notes:
                    st.markdown(f"**{name}** – {note}")

    for wo in TrainingLog().workouts_on(d):
        st.subheader("Logged workout" + ("" if wo["finished_at"] else " (in progress)"))
        _workout_summary(TrainingLog(), wo)

    st.subheader("This week")
    _week_strip(planner, week, d)
    if st.session_state.get("training_open") == d.isoformat():
        _training_dialog(d)


# ------------------------------------------------------------------ training window (started from Today)


def _workout_items(planner: Planner, day: DayPlan) -> list[tuple[Exercise, bool, int]]:
    """(exercise, is warm-up, planned seconds incl. rests) in the order of the day."""
    items = []
    if day.warmup and (w := planner.warmup_exercise(day)):
        items.append((w, True, w.duration_s()))
    for i in day.exercises:
        if e := planner.exercise(i):
            items.append((e, False, e.duration_s()))
    return items


def _fmt_clock(seconds: int | None) -> str:
    if seconds is None:
        return "–"
    sign = "-" if seconds < 0 else ""
    seconds = abs(int(seconds))
    return f"{sign}{seconds // 60}:{seconds % 60:02d}"


def _timer(started_at: str, planned_s: int) -> None:
    """Live stopwatch in the browser (no reruns needed)."""
    start_ms = int(datetime.fromisoformat(started_at).timestamp() * 1000)
    components.html(f"""
<div style="font-family:Inter,system-ui,sans-serif;text-align:center;color:#e6e9ef">
  <div id="clock" style="font-size:72px;font-weight:700;color:#b79cff;font-variant-numeric:tabular-nums;
       line-height:1.1">0:00</div>
  <div id="sub" style="font-size:15px;color:#9aa4b2;margin-top:4px"></div>
  <div style="height:8px;background:#1c2536;border-radius:4px;margin:12px auto 0;max-width:560px">
    <div id="bar" style="height:8px;width:0;background:#9b6dff;border-radius:4px"></div></div>
</div>
<script>
const s = {start_ms}, p = {int(planned_s)};
const f = x => {{ x = Math.max(0, Math.floor(x)); return Math.floor(x / 60) + ":" + String(x % 60).padStart(2, "0"); }};
function tick() {{
  const e = (Date.now() - s) / 1000;
  document.getElementById("clock").textContent = f(e);
  document.getElementById("bar").style.width = Math.min(100, 100 * e / p) + "%";
  document.getElementById("sub").textContent = "planned " + f(p) + " · " + (e > p ? f(e - p) + " over" : f(p - e) + " left");
}}
tick(); setInterval(tick, 500);
</script>""", height=150)


def _workout_summary(log: TrainingLog, wo: dict, compact: bool = False) -> None:
    rows = []
    for r in log.entries(wo["id"]):
        w = r["weight_kg"]
        rows.append({
            "Exercise": r["exercise_name"] + (" (warm-up)" if r["is_warmup"] else ""),
            "Planned": _fmt_clock(r["planned_s"]),
            "Actual": "skipped" if r["skipped"] else (_fmt_clock(r["duration_s"]) if r["finished_at"] else "running"),
            "Difference": (_fmt_clock(r["duration_s"] - r["planned_s"]) if r["duration_s"] is not None
                           and r["planned_s"] else ""),
            "Weight [kg]": (f"{r['weight_count']} × {w:g}" if w and (r["weight_count"] or 1) > 1
                            else (f"{w:g}" if w else "")),
        })
    if not rows:
        st.caption("No exercise logged yet.")
        return
    if compact:
        st.dataframe(pd.DataFrame(rows)[["Exercise", "Planned", "Actual"]], hide_index=True, width="stretch")
        return
    done = [r for r in log.entries(wo["id"]) if r["duration_s"] is not None]
    act = sum(r["duration_s"] for r in done)
    plan = sum(r["planned_s"] or 0 for r in done)
    a, b = st.columns(2)
    a.metric("Exercise time", _fmt_clock(act),
             help="sum of Start → Stop of all exercises (sets incl. rests between sets)")
    b.metric("Planned for these", _fmt_clock(plan))
    st.caption("Only the time from Start to Stop of each exercise is counted – the time between exercises "
               "(changing weights, setting up) is not tracked.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")


@st.dialog("Training", width="large", dismissible=False)
def _training_dialog(d: date) -> None:
    """Training window: one exercise at a time with Start / Stop; Stop brings the next exercise."""
    planner = _planner()
    log = TrainingLog()
    day = planner.day(d)
    items = _workout_items(planner, day)
    wo = log.open_workout(d)

    def close() -> None:
        st.session_state.pop("training_open", None)
        st.rerun()

    if wo is None:                                          # all exercises done or training ended
        st.success("Training finished – well done!", icon=":material/check_circle:")
        finished = log.workouts_on(d)
        if finished:
            _workout_summary(log, finished[-1])
        with st.container(key="bigbtn_dialog"):
            if st.button("Close", type="primary", width="stretch", icon=":material/close:"):
                close()
        return

    entries = {r["position"]: r for r in log.entries(wo["id"])}
    pos = next((k for k in range(len(items))
                if k not in entries or (entries[k]["finished_at"] is None and not entries[k]["skipped"])), None)
    if pos is None:
        log.finish_workout(wo["id"])
        st.rerun(scope="fragment")
    e, is_warm, planned = items[pos]
    row = entries.get(pos)
    running = bool(row and row["started_at"] and not row["finished_at"])
    n_main = sum(not w for _, w, _ in items)
    step = "Warm-up" if is_warm else f"Exercise {pos + (0 if items[0][1] else 1)} of {n_main}"
    st.progress(pos / len(items), text=f"{_fmt_date(d)} · {pos} of {len(items)} done")

    weight = e.weight_text() if e.weight_kg else e.equipment
    cells = [("Sets × reps", e.volume_text()), ("Reps in reserve", e.rir_text() if e.rir else "–"),
             ("Weight / equipment", weight), ("Rest", f"{e.rest_s} s" if e.sets > 1 else "–"),
             ("Planned", _fmt_clock(planned) + " min")]
    st.markdown(
        f'<div class="workout-card"><div class="wk-step">{step}</div><div class="wk-name">{e.name}</div>'
        '<div class="wk-grid">' + "".join(f"<div><span>{k}</span><b>{v}</b></div>" for k, v in cells)
        + "</div>" + (f'<div class="wk-note">{e.notes}</div>' if e.notes else "") + "</div>",
        unsafe_allow_html=True)
    new_w = None
    if not is_warm:
        new_w = st.number_input("Weight used [kg]" + (" per implement" if e.weight_count > 1 else ""),
                                0.0, 500.0, e.weight_kg, 0.25, key=f"w_{wo['id']}_{pos}", placeholder="bodyweight",
                                help="saved with the time; a new value also becomes the exercise's weight")
    with st.container(key="bigbtn_dialog"):
        if not running:
            if st.button("Start", type="primary", width="stretch", icon=":material/play_arrow:"):
                log.start_exercise(wo["id"], pos, e.id, e.name, is_warmup=is_warm, sets=e.sets,
                                   reps=e.volume_text(), weight_kg=e.weight_kg, weight_count=e.weight_count,
                                   planned_s=planned)
                st.rerun(scope="fragment")
        else:
            _timer(row["started_at"], planned)
            if st.button("Stop", type="primary", width="stretch", icon=":material/stop:"):
                dur = log.finish_exercise(wo["id"], pos, new_w)
                if not is_warm and new_w is not None and new_w != e.weight_kg:
                    items_ = load_exercises()
                    for x in items_:
                        if x.id == e.id:
                            x.weight_kg = float(new_w)
                    save_exercises(items_)
                st.toast(f"{e.name}: {_fmt_clock(dur)} min", icon=":material/timer:")
                st.rerun(scope="fragment")
    c1, c2, c3 = st.columns(3)
    if c1.button("Skip exercise", icon=":material/skip_next:", width="stretch"):
        log.skip_exercise(wo["id"], pos, e.id, e.name, is_warmup=is_warm, planned_s=planned)
        st.rerun(scope="fragment")
    if c2.button("Pause – close window", icon=":material/pause:", width="stretch",
                 help="continue later with 'Resume training'"):
        close()
    if c3.button("End training", icon=":material/flag:", width="stretch"):
        log.finish_workout(wo["id"])
        st.rerun(scope="fragment")
    upcoming = items[pos + 1:]
    with st.expander(f"Up next ({len(upcoming)})"):
        if upcoming:
            st.markdown('<div class="wk-next">' + "<br>".join(
                f"<b>{x.name}</b> · {x.volume_text()} · {_fmt_clock(p)} min" for x, _, p in upcoming) + "</div>",
                unsafe_allow_html=True)
        else:
            st.caption("This is the last exercise.")
    st.caption("The clock only runs between Start and Stop of an exercise – the time between exercises is not "
               "tracked.")


# ------------------------------------------------------------------ page: week


def week_page() -> None:
    planner = _planner()
    c1, c3, c2 = st.columns([1, 0.6, 1])
    pick = c1.date_input("Week", value=date.today(), format="DD.MM.YYYY", label_visibility="collapsed")
    _plan_selector(planner, c2)
    ws = monday(pick)
    _replan_button(planner, ws, c3)
    week = _get_week(planner, ws)
    if week is None:
        return
    s = planner.settings
    n_train = sum(day.is_training for day in week.days)
    end = ws + timedelta(days=6)
    _header("Week plan", f"Week of {ws.day} {ws:%b} – {end.day} {end:%b %Y}",
            f"{planner.plan.name} · {n_train} training days · {7 - n_train} rest days · target "
            f"{s.weekly_target_sets:g} sets per muscle group (× the plan's muscle weight)")

    cols = st.columns(7, gap="small")
    for col, day in zip(cols, week.days):
        d = date.fromisoformat(day.date)
        if not day.is_training:
            body = '<div class="rest">Rest day</div>'
        else:
            names = [planner.exercise(i).name for i in day.exercises if planner.exercise(i)]
            warm = planner.exercise(day.warmup).name if day.warmup else None
            body = (f'<div class="info">{_fmt_min(day.duration_s)}'
                    + (f' + {round(day.warmup_s / 60)} min warm-up' if day.warmup_s else '') + '</div>'
                    + (f'<div class="warm">Warm-up: {warm}</div>' if warm else "")
                    + '<ol class="ex-list">' + "".join(f"<li>{n}</li>" for n in names) + "</ol>")
        col.markdown(f'<div class="day-card week"><div class="wd">{WD_SHORT[d.weekday()]}</div>'
                     f'<div class="dt">{d.day} {d:%b}</div>{body}</div>', unsafe_allow_html=True)

    left, right = st.columns([1, 1.25], gap="large")
    with left:
        st.subheader("Sets per muscle group")
        st.caption(f"Weighted sets of the week: primary muscle 1, secondary {s.secondary_weight:g}. "
                   "Tick = the plan's target (target × muscle weight).")
        vol = pd.DataFrame([{"Muscle group": display_name(m), "Sets": round(week.volume.get(m, 0.0), 1),
                             "Target": round(s.weekly_target_sets * planner.plan.weight(m), 1)}
                            for m in s.balanced_groups if planner.plan.weight(m) > 0])
        bars = alt.Chart(vol).mark_bar(color=ACCENT, cornerRadiusEnd=4, size=14).encode(
            x=alt.X("Sets:Q", title=None), y=alt.Y("Muscle group:N", sort=None, title=None),
            tooltip=["Muscle group", "Sets", "Target"])
        ticks = alt.Chart(vol).mark_tick(color=MUTED, thickness=2, size=20).encode(
            x="Target:Q", y=alt.Y("Muscle group:N", sort=None), tooltip=["Muscle group", "Sets", "Target"])
        st.altair_chart(bars + ticks, width="stretch")
    with right:
        st.subheader("Load per muscle group and day")
        st.caption("Weighted sets per day – shows the recovery gaps.")
        rows = []
        for day in week.days:
            d = date.fromisoformat(day.date)
            load: dict[str, float] = {}
            for i in day.exercises:
                e = planner.exercise(i)
                if e:
                    for mm, v in e.load(s.secondary_weight).items():
                        load[mm] = load.get(mm, 0.0) + v
            for mm in s.balanced_groups:
                rows.append({"Day": f"{WD_SHORT[d.weekday()]} {d.day}", "Muscle group": display_name(mm),
                             "Sets": round(load.get(mm, 0.0), 1)})
        heat = alt.Chart(pd.DataFrame(rows)).mark_rect(cornerRadius=3, stroke="#0b0f17", strokeWidth=2).encode(
            x=alt.X("Day:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Muscle group:N", sort=None, title=None),
            color=alt.Color("Sets:Q", scale=alt.Scale(range=[SURFACE, ACCENT]), legend=alt.Legend(title="Sets")),
            tooltip=["Day", "Muscle group", "Sets"])
        st.altair_chart(heat, width="stretch")


# ------------------------------------------------------------------ page: month

def month_page() -> None:
    planner = _planner()
    s = planner.settings
    c1, c2, c3 = st.columns([1, 1, 1])
    pick = c1.date_input("Month", value=date.today(), format="DD.MM.YYYY", label_visibility="collapsed")
    _plan_selector(planner, c2)
    mode = c3.segmented_control("Unit", ["% of target", "Weighted sets"], default="% of target",
                                label_visibility="collapsed") or "% of target"
    first = pick.replace(day=1)
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    _header("Month", f"{first:%B %Y}",
            f"{planner.plan.name} · rolling 7-day volume per muscle group · target "
            f"{s.weekly_target_sets:g} sets per week × the plan's muscle weight")
    try:
        with st.spinner("Optimising the weeks of the month …"):
            series = planner.rolling_volume(first, last)
    except PlanningError as exc:
        st.error(str(exc))
        return
    if not series:
        st.info(f"No plan yet: plans start on {_fmt_date(s.anchor)} (anchor date in the settings), the first "
                "full 7-day window ends six days later.")
        return

    groups = [m for m in s.balanced_groups if planner.plan.weight(m) > 0]
    cap = capacity(planner.exercises, s)
    pct = mode == "% of target"
    rows = []
    for d, vol in series:
        for m in groups:
            tm = s.weekly_target_sets * planner.plan.weight(m)
            v = vol.get(m, 0.0)
            rows.append({"Date": d.isoformat(), "Muscle group": display_name(m),
                         "Value": round(100 * v / tm if pct else v, 1),
                         "Target": 100.0 if pct else round(tm, 1),
                         "Sets": round(v, 1), "Target sets": round(tm, 1)})
    df = pd.DataFrame(rows)
    unit = "% of target" if pct else "weighted sets"
    st.caption(
        "Each point is the sum of the last 7 days (primary muscle 1 set, secondary "
        f"{s.secondary_weight:g}). Dashed line = the plan's target"
        + (" (100 %)." if pct else " (target × muscle weight, so the lines sit at their weights).")
        + " Balanced training gives nearly flat lines; small steps come from whole exercises (3 sets) "
        "entering and leaving the window.")
    order = [display_name(m) for m in groups]
    tip = [alt.Tooltip("Date:T", format="%a %d %b"), "Muscle group", alt.Tooltip("Sets:Q", title="Sets (7 days)"),
           "Target sets", alt.Tooltip("Value:Q", title=unit)]
    base = alt.Chart().encode(x=alt.X("Date:T", title=None, axis=alt.Axis(format="%d %b", labelAngle=0,
                                                                          tickCount=4, grid=False)))
    line = base.mark_line(color=ACCENT, strokeWidth=2, interpolate="step-after").encode(
        y=alt.Y("Value:Q", title=unit, scale=alt.Scale(zero=True)))
    hover = alt.selection_point(on="pointerover", nearest=True, fields=["Date"], empty=False)
    pts = base.mark_point(color=ACCENT, filled=True, size=60).encode(
        y="Value:Q", opacity=alt.condition(hover, alt.value(1), alt.value(0)), tooltip=tip).add_params(hover)
    rule = alt.Chart().mark_rule(color=MUTED, strokeDash=[4, 4], strokeWidth=1.5).encode(y="Target:Q")
    layers = [rule, line, pts]
    today = date.today()
    if series[0][0] <= today <= series[-1][0]:
        layers.insert(0, alt.Chart().mark_rule(color="#3a4458", strokeWidth=1).encode(
            x=alt.datum(alt.DateTime(year=today.year, month=today.month, date=today.day))))
    chart = alt.layer(*layers, data=df).properties(width=205, height=120).facet(
        facet=alt.Facet("Muscle group:N", sort=order, title=None,
                        header=alt.Header(labelColor="#e6e9ef", labelFontSize=13, labelAnchor="start")),
        columns=3).resolve_scale(y="shared")
    st.altair_chart(chart)

    st.subheader("Summary")
    summary = df.groupby("Muscle group", sort=False)["Value"].agg(["mean", "min", "max"]).round(0 if pct else 1)
    summary.columns = [f"Mean [{unit}]", "Min", "Max"]
    summary["Max. reachable / week"] = [
        f"{cap.get(m, 0.0):g} sets" + (" ⚠ below target" if cap.get(m, 0.0) < s.weekly_target_sets
                                         * planner.plan.weight(m) else "") for m in groups]
    st.dataframe(summary, width="stretch")
    short = [m for m in groups if cap.get(m, 0.0) < s.weekly_target_sets * planner.plan.weight(m)]
    if short:
        st.warning("Not enough exercises to reach the target for: "
                   + ", ".join(f"{display_name(m)} (at most {cap.get(m, 0.0):g} sets per week)" for m in short)
                   + ". The balance measures these groups against what is reachable, so they do not pull the "
                   "others down – add exercises for them to close the gap.")


# ------------------------------------------------------------------ page: exercises

LIST_COLS = ("primary", "secondary")


def exercises_page() -> None:
    _header("Master data", "Exercises",
            f"List from {DEFAULT_EXERCISES.relative_to(DEFAULT_EXERCISES.parent.parent)} – edit, add or delete rows "
            "and save. The plan is optimised again afterwards.")
    exercises = load_exercises()
    df = pd.DataFrame([e.to_dict() for e in exercises])
    for c in LIST_COLS:
        df[c] = df[c].apply(lambda v: ", ".join(v))
    tr = load_settings().transition_s
    df.insert(2, "Time [min]", [round(e.duration_s(0 if e.kind == "warmup" else tr) / 60, 1) for e in exercises])
    st.caption("Muscle groups (comma-separated): " + ", ".join(f"`{k}` {v}" for k, v in MUSCLE_GROUPS.items()))
    edited = st.data_editor(
        df, num_rows="dynamic", hide_index=True, width="stretch", height=640,
        disabled=["Time [min]"],
        column_config={
            "id": st.column_config.TextColumn("ID", required=True),
            "name": st.column_config.TextColumn("Name", required=True),
            "primary": "Primary muscles", "secondary": "Secondary muscles",
            "sets": st.column_config.NumberColumn("Sets", min_value=1, step=1),
            "reps_min": st.column_config.NumberColumn("Reps min", min_value=1, step=1),
            "reps_max": st.column_config.NumberColumn("Reps max", min_value=1, step=1),
            "rir": st.column_config.TextColumn("Reps in reserve", help="reps left at the end of a set, e.g. 1-2; 0 = to failure"),
            "each_side": "per side",
            "hold_s": st.column_config.NumberColumn("Hold [s]", min_value=1, step=5),
            "weight_kg": st.column_config.NumberColumn("Weight [kg]", min_value=0.0, step=0.25, format="%.2f"),
            "weight_count": st.column_config.NumberColumn("Number of weights", min_value=1, step=1),
            "equipment": "Equipment",
            "set_duration_s": st.column_config.NumberColumn("Set duration [s]", min_value=1, step=5),
            "rest_s": st.column_config.NumberColumn("Rest between sets [s]", min_value=0, step=5),
            "group": st.column_config.TextColumn("Group", help="variants of the same exercise: at most one per day"),
            "kind": st.column_config.SelectboxColumn("Kind", options=["main", "warmup"]),
            "enabled": "active", "notes": st.column_config.TextColumn("Notes", width="large"),
        })
    if st.button("Save", type="primary", icon=":material/save:"):
        try:
            items = []
            for rec in edited.drop(columns=["Time [min]"]).to_dict("records"):
                rec = {k: (None if isinstance(v, float) and v != v else v) for k, v in rec.items()}
                for c in LIST_COLS:
                    rec[c] = [s.strip() for s in (rec.get(c) or "").split(",") if s.strip()]
                for c in ("sets", "reps_min", "reps_max", "hold_s", "weight_count", "set_duration_s", "rest_s"):
                    if rec.get(c) is not None:
                        rec[c] = int(rec[c])
                rec["rir"] = str(rec.get("rir") or "")
                rec["notes"] = rec.get("notes") or ""
                rec["group"] = rec.get("group") or ""
                rec["equipment"] = rec.get("equipment") or "Bodyweight"
                rec["weight_count"] = rec.get("weight_count") or 1
                rec["kind"] = rec.get("kind") or "main"
                rec["enabled"] = bool(rec.get("enabled", True))
                items.append(Exercise.from_dict(rec))
            ids = [e.id for e in items]
            if len(set(ids)) != len(ids):
                raise ValueError("IDs must be unique.")
            save_exercises(items)
            Planner().clear_future()
            st.success(f"{len(items)} exercises saved – the plan is recalculated from this week on.")
        except (ValueError, TypeError) as exc:
            st.error(f"Not saved: {exc}")


# ------------------------------------------------------------------ page: muscle groups


def _slug(text: str) -> str:
    import re
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_") or "exercise"


@st.dialog("Exercise", width="large")
def _exercise_dialog(ex_id: str | None, muscle: str | None) -> None:
    exercises = load_exercises()
    by_id = {e.id: e for e in exercises}
    ex = by_id.get(ex_id) if ex_id else None
    keys = list(MUSCLE_GROUPS)
    with st.form("exercise_form", border=False):
        name = st.text_input("Name", ex.name if ex else "", placeholder="e.g. Nordic curls")
        a, b = st.columns(2)
        primary = a.multiselect("Primary muscles", keys, ex.primary if ex else ([muscle] if muscle else []),
                                format_func=display_name)
        secondary = b.multiselect("Secondary muscles", keys, ex.secondary if ex else [], format_func=display_name,
                                  help="count half a set each")
        c = st.columns(4)
        sets = c[0].number_input("Sets", 1, 10, ex.sets if ex else 3)
        rmin = c[1].number_input("Reps min", 1, 100, (ex.reps_min if ex and ex.reps_min else 8))
        rmax = c[2].number_input("Reps max", 1, 100, (ex.reps_max if ex and ex.reps_max else 12))
        rir = c[3].text_input("Reps in reserve", ex.rir if ex else "1-2", help="e.g. 1-2; 0 = to failure")
        c = st.columns(4)
        each = c[0].toggle("Reps per side", ex.each_side if ex else False)
        weight = c[1].number_input("Weight [kg]", 0.0, 500.0, ex.weight_kg if ex else None, 0.25,
                                   placeholder="bodyweight", help="per dumbbell or added weight; empty = bodyweight")
        count = c[2].number_input("Number of weights", 1, 4, ex.weight_count if ex else 1)
        rest = c[3].number_input("Rest between sets [s]", 0, 600, ex.rest_s if ex else 90, 15)
        c = st.columns([2, 1, 1])
        equipment = c[0].text_input("Equipment", ex.equipment if ex else "Bodyweight")
        dur = c[1].number_input("Set duration [s]", 0, 900, ex.set_duration_s if ex else 0, 5,
                                help="0 = estimate from the reps (3 s per rep, doubled per side)")
        enabled = c[2].toggle("Active", ex.enabled if ex else True, help="inactive exercises are not planned")
        notes = st.text_area("Notes", ex.notes if ex else "", height=80)
        save = st.form_submit_button("Save", type="primary", icon=":material/save:")
    if save:
        try:
            if not name.strip():
                raise ValueError("a name is required")
            if set(primary) & set(secondary):
                raise ValueError("a muscle group cannot be primary and secondary at once")
            set_dur = int(dur) or int(rmax) * 3 * (2 if each else 1) + 5
            new_id = ex.id if ex else _slug(name)
            if not ex:
                base, k = new_id, 2
                while new_id in by_id:
                    new_id, k = f"{base}_{k}", k + 1
            item = Exercise(new_id, name.strip(), list(primary), list(secondary), int(sets), int(rmin), int(rmax),
                            rir.strip(), bool(each), ex.hold_s if ex else None,
                            float(weight) if weight else None, int(count), equipment.strip() or "Bodyweight",
                            set_dur, int(rest), ex.group if ex else new_id, ex.kind if ex else "main",
                            bool(enabled), notes.strip())
            items = [item if e.id == new_id else e for e in exercises] if ex else exercises + [item]
            save_exercises(items)
            Planner().clear_future()
            st.session_state.muscles_msg = f"\"{item.name}\" saved – the plan is recalculated from this week on."
            st.rerun()
        except (ValueError, TypeError) as exc:
            st.error(f"Not saved: {exc}")
    if ex:
        if st.button(f"Delete \"{ex.name}\"", icon=":material/delete:"):
            save_exercises([e for e in exercises if e.id != ex.id])
            Planner().clear_future()
            st.session_state.muscles_msg = f"\"{ex.name}\" deleted."
            st.rerun()


def muscles_page() -> None:
    planner = _planner()
    s = planner.settings
    _header("Master data", "Muscle groups",
            "Which exercises train which muscle group – and whether that is enough for the weekly target. "
            "Add or edit exercises per muscle group.")
    if msg := st.session_state.pop("muscles_msg", None):
        st.success(msg)
    exercises = [e for e in planner.exercises if e.kind == "main"]
    cap = capacity(planner.exercises, s)
    order = s.balanced_groups + [m for m in MUSCLE_GROUPS if m not in s.balanced_groups]

    week = _get_week(planner, monday(date.today()))
    planned = week.volume if week else {}
    rows = []
    for m in order:
        target = s.weekly_target_sets * planner.plan.weight(m) if m in s.balanced_groups else None
        n_p = sum(e.enabled and m in e.primary for e in exercises)
        n_s = sum(e.enabled and m in e.secondary for e in exercises)
        status = "–" if target is None else ("✓ reachable" if cap.get(m, 0.0) >= target else "⚠ too few exercises")
        rows.append({"Muscle group": display_name(m), "Target": round(target, 1) if target else None,
                     "Planned": round(planned.get(m, 0.0), 1), "Possible": round(cap.get(m, 0.0), 1),
                     "Status": status, "Primary": n_p, "Secondary": n_s})
    st.subheader("Overview")
    st.caption(
        f"All numbers are weighted sets per week (primary muscle 1 set, secondary {s.secondary_weight:g}). "
        f"**Target** = {s.weekly_target_sets:g} sets × the plan's muscle weight. **Planned** = what this week's "
        "plan actually contains. **Possible** = theoretical upper limit if every active exercise were done "
        f"{s.max_per_week_per_group}× per week – only shows whether the target can be reached at all, it is "
        "not planned like that. Groups without a target are not balanced.")
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=35 * (len(rows) + 1) + 3,
                 column_config={
                     "Target": st.column_config.NumberColumn("Target / week", format="%.1f"),
                     "Planned": st.column_config.NumberColumn("Planned this week", format="%.1f"),
                     "Possible": st.column_config.NumberColumn("Possible (max.)", format="%.1f"),
                     "Primary": st.column_config.ProgressColumn(
                         "Primary exercises", format="%d", min_value=0,
                         max_value=max(r["Primary"] for r in rows) or 1),
                     "Secondary": st.column_config.NumberColumn("Secondary exercises")})

    st.subheader("Exercises per muscle group")
    tr = s.transition_s
    for m in order:
        prim = [e for e in exercises if m in e.primary]
        sec = [e for e in exercises if m in e.secondary]
        n_on = sum(e.enabled for e in prim)
        with st.expander(f"{display_name(m)} · {n_on} primary · {sum(e.enabled for e in sec)} secondary"):
            if prim or sec:
                tab = pd.DataFrame([{
                    "Exercise": e.name, "Role": "primary" if e in prim else "secondary",
                    "Sets × reps": e.volume_text(), "Equipment": e.equipment,
                    "Weight": e.weight_text() if e.weight_kg else "",
                    "Time": _fmt_min(e.duration_s(tr)), "Active": e.enabled} for e in prim + sec])
                st.dataframe(tab, hide_index=True, width="stretch",
                             column_config={"Active": st.column_config.CheckboxColumn("Active")})
            else:
                st.caption("No exercise trains this muscle group yet.")
            c1, c2, c3 = st.columns([1.2, 2, 1])
            if c1.button("Add exercise", key=f"add_{m}", icon=":material/add:", type="primary"):
                _exercise_dialog(None, m)
            if prim or sec:
                names = {e.id: e.name for e in prim + sec}
                pick = c2.selectbox("Exercise to edit", list(names), format_func=names.get, key=f"pick_{m}",
                                    label_visibility="collapsed")
                if c3.button("Edit", key=f"edit_{m}", icon=":material/edit:", width="stretch"):
                    _exercise_dialog(pick, m)


# ------------------------------------------------------------------ page: training plans


def _plan_form_fields(plan: PlanConfig, is_default: bool, key: str, columns=(2, 1, 1)) -> dict:
    """Input fields of a training plan, pre-filled from ``plan``. Returns the entered values."""
    global_target = load_settings().weekly_target_sets
    a, b, c = st.columns(list(columns), gap="large")
    v = {"name": a.text_input("Name", plan.name, key=f"{key}_name"),
         "description": a.text_area("Description", plan.description, key=f"{key}_desc", height=90),
         "max_session_minutes": b.number_input("Max. exercise time per session [min]", 20, 240,
                                               plan.max_session_minutes, 5, key=f"{key}_max",
                                               help="without the warm-up – it comes on top"),
         "max_warmup_minutes": b.number_input("Warm-up [min]", 0, 60, plan.max_warmup_minutes, 1,
                                              key=f"{key}_warm",
                                              help="longer warm-ups are shortened to this length"),
         "weekly_target_sets": b.number_input("Sets per muscle group and week", 1.0, 40.0,
                                              float(plan.weekly_target_sets or global_target), 1.0,
                                              key=f"{key}_target",
                                              help=f"weekly target per muscle group (× muscle weight); global "
                                                   f"default {global_target:g}")}
    focus_on = c.toggle("Focus: limit muscle groups per day", plan.max_muscle_groups_per_day is not None,
                        key=f"{key}_focus_on")
    focus = c.number_input("Max. primary muscle groups per day", 1, 12, plan.max_muscle_groups_per_day or 3,
                           key=f"{key}_focus")
    days = c.slider("Training days per week", 1, 7, (plan.min_training_days, plan.max_training_days),
                    key=f"{key}_days", help="the other days are rest days")
    v["make_default"] = c.toggle("Use as default plan", is_default, key=f"{key}_default")
    st.markdown("**Muscle group weights** – 1 = normal, 1.15 = a bit more volume, 0 = not balanced")
    weights = pd.DataFrame([{"key": m, "Muscle group": display_name(m), "Weight": plan.weight(m)}
                            for m in load_settings().balanced_groups])
    w_ed = st.data_editor(weights, hide_index=True, width="stretch", disabled=["key", "Muscle group"],
                          key=f"{key}_weights",
                          column_config={"key": None, "Weight": st.column_config.NumberColumn(
                              min_value=0.0, max_value=3.0, step=0.05, format="%.2f")})
    v["muscle_weights"] = {r["key"]: float(r["Weight"]) for r in w_ed.to_dict("records")}
    v["max_muscle_groups_per_day"] = int(focus) if focus_on else None
    v["min_training_days"], v["max_training_days"] = int(days[0]), int(days[1])
    v["max_session_minutes"], v["max_warmup_minutes"] = int(v["max_session_minutes"]), int(v["max_warmup_minutes"])
    # keep "no own target" if the global default was left unchanged
    if plan.weekly_target_sets is None and float(v["weekly_target_sets"]) == global_target:
        v["weekly_target_sets"] = None
    return v


def _plan_from_values(pid: str, v: dict) -> PlanConfig:
    return PlanConfig(pid, v["name"].strip() or pid, v["max_session_minutes"], v["max_warmup_minutes"],
                      v["muscle_weights"], v["max_muscle_groups_per_day"], v["min_training_days"],
                      v["max_training_days"], v["description"].strip(), v["weekly_target_sets"])


@st.dialog("New training plan", width="large")
def _new_plan_dialog(template_id: str) -> None:
    catalog = load_plan_catalog()
    template = catalog.get(template_id)
    st.caption(f"Pre-filled with the values of **{template.name}** – change what you like.")
    with st.form("new_plan_form", border=False):
        v = _plan_form_fields(replace(template, name=f"{template.name} (copy)"), False, "newplan",
                              columns=(1.4, 1, 1))
        ok, cancel = st.columns(2)
        create = ok.form_submit_button("Create plan", type="primary", icon=":material/add:", width="stretch")
        stop = cancel.form_submit_button("Cancel", width="stretch")
    if stop:
        st.rerun()
    if create:
        base = _slug(v["name"]) or "plan"
        pid, n = base, 2
        while pid in catalog.ids():
            pid, n = f"{base}_{n}", n + 1
        try:
            new = _plan_from_values(pid, v)
        except ValueError as exc:
            st.error(f"Not created: {exc}")
            return
        save_plan_catalog(PlanCatalog(pid if v["make_default"] else catalog.default, catalog.plans + [new]))
        st.session_state.plans_edit = pid
        st.session_state.plans_msg = f"Plan \"{new.name}\" created."
        st.rerun()


def plans_page() -> None:
    catalog = load_plan_catalog()
    _header("Master data", "Training plans",
            "Each plan has its own session length, warm-up, muscle weights and training days. "
            "Select the plan on the Today and Week pages.")
    names = {p.id: p.name for p in catalog.plans}
    if msg := st.session_state.pop("plans_msg", None):
        st.success(msg)
    if st.session_state.get("plans_edit") not in catalog.ids():
        st.session_state.plans_edit = catalog.default
    c1, c2, c3, c4 = st.columns([2, 1.2, 1, 1], vertical_alignment="bottom")
    pid = c1.selectbox("Edit plan", catalog.ids(), format_func=names.get, key="plans_edit")
    plan = catalog.get(pid)
    with c2:
        st.markdown(f'<div class="facts">Default plan: <b>{names[catalog.default]}</b></div>',
                    unsafe_allow_html=True)
    if c3.button("New plan", type="primary", icon=":material/add:", width="stretch"):
        _new_plan_dialog(pid)
    with c4.popover("Delete plan", icon=":material/delete:", width="stretch",
                    disabled=len(catalog.plans) < 2,
                    help="The last remaining plan cannot be deleted." if len(catalog.plans) < 2 else None):
        st.markdown(f"Delete **{plan.name}** and its planned weeks? This cannot be undone.")
        if st.button(f"Yes, delete \"{plan.name}\"", type="primary", icon=":material/delete:"):
            rest = [p for p in catalog.plans if p.id != pid]
            default = catalog.default if catalog.default != pid else rest[0].id
            save_plan_catalog(PlanCatalog(default, rest))
            shutil.rmtree(DEFAULT_PLANS / pid, ignore_errors=True)
            if st.session_state.get("plan_id") == pid:
                del st.session_state["plan_id"]
            del st.session_state["plans_edit"]
            st.session_state.plans_msg = f"Plan \"{plan.name}\" deleted." + (
                f" Default plan is now \"{names[default]}\"." if default != catalog.default else "")
            st.rerun()

    with st.form(f"plan_{pid}"):
        v = _plan_form_fields(plan, pid == catalog.default, f"edit_{pid}")
        if st.form_submit_button("Save", type="primary", icon=":material/save:"):
            try:
                new = _plan_from_values(pid, v)
                plans = [new if p.id == pid else p for p in catalog.plans]
                save_plan_catalog(PlanCatalog(pid if v["make_default"] else catalog.default, plans))
                Planner(pid).clear_future()
                st.success("Saved – the plan is recalculated from this week on.")
            except ValueError as exc:
                st.error(f"Not saved: {exc}")


# ------------------------------------------------------------------ page: settings


def settings_page() -> None:
    s = load_settings()
    _header("App", "Settings", "Constraints and targets of the optimisation. Saving recalculates the plan from "
            "the current week on; past weeks stay as they were.")
    with st.form("settings"):
        c1, c2, c3 = st.columns(3, gap="large")
        with c1:
            st.markdown("**Time and variety**")
            st.caption("Session length and warm-up are part of the training plans.")
            trans = st.number_input("Changeover between exercises [s]", 0, 300, s.transition_s, 15)
            variety = st.slider("Variety (randomness)", 0.0, 5.0, float(s.variety), 0.5,
                                help="0 = always the mathematically best plan; higher = days and weeks vary more, "
                                     "at the cost of some balance")
            coverage = st.number_input("Every exercise at least once in … weeks", 1, 4, s.coverage_weeks)
        with c2:
            st.markdown("**Training and rest days**")
            st.caption("The number of training days is part of the training plans.")
            cons = st.number_input("Max. training days in a row", 1, 7, s.max_consecutive_days)
            avail = st.multiselect("Available weekdays", list(range(7)), s.available_weekdays,
                                   format_func=lambda i: WEEKDAYS[i])
        with c3:
            st.markdown("**Volume**")
            target = st.number_input("Target: sets per muscle group and week", 1.0, 40.0, float(s.weekly_target_sets), 1.0)
            upper = st.number_input("Upper limit per week", 1.0, 60.0, float(s.weekly_max_sets), 1.0)
            sess = st.number_input("Max. sets per muscle group and session", 1.0, 30.0, float(s.session_max_sets), 1.0)
            sec = st.slider("Weight of a set for a secondary muscle", 0.0, 1.0, float(s.secondary_weight), 0.05)
            per_week = st.number_input("Same exercise max. per week", 1, 7, s.max_per_week_per_group)
            window = st.number_input("Balance over … weeks", 1, 8, s.balance_window_weeks,
                                     help="1 = every week balanced on its own")
        st.markdown("**Recovery time per muscle group [h]**")
        rec = pd.DataFrame([{"key": k, "Muscle group": display_name(k), "Hours": v}
                            for k, v in s.recovery_hours.items()])
        rec_ed = st.data_editor(rec, hide_index=True, disabled=["key", "Muscle group"], width="stretch",
                                column_config={"key": None, "Hours": st.column_config.NumberColumn(
                                    min_value=0, max_value=168, step=12)})
        c4, c5 = st.columns(2)
        anchor = c4.date_input("Plan start (Monday of the first week)", s.anchor, format="DD.MM.YYYY")
        seed = c5.number_input("Variation (seed)", 0, 10_000, s.seed,
                               help="another number = another, equally good plan")
        if st.form_submit_button("Save", type="primary", icon=":material/save:"):
            new = Settings.from_dict({
                **s.to_dict(), "transition_s": int(trans), "variety": float(variety),
                "coverage_weeks": int(coverage), "balance_window_weeks": int(window), "max_consecutive_days": int(cons),
                "available_weekdays": sorted(avail), "weekly_target_sets": float(target),
                "weekly_max_sets": float(max(upper, target)), "session_max_sets": float(sess),
                "secondary_weight": float(sec), "max_per_week_per_group": int(per_week),
                "recovery_hours": {r["key"]: int(r["Hours"]) for r in rec_ed.to_dict("records")},
                "anchor_date": monday(anchor).isoformat(), "seed": int(seed)})
            save_settings(new)
            Planner().clear_future()
            st.success("Saved – the plan is optimised again.")
    with st.expander("Sources on recovery and volume"):
        st.markdown(
            "- Recovery after heavy multi-joint exercises 48–72 h: Korak et al., IJES 2015; Belcher et al. 2019\n"
            "- Training to failure lengthens recovery by up to 24–48 h: "
            "[Morán-Navarro et al. 2017](https://pubmed.ncbi.nlm.nih.gov/28965198/)\n"
            "- 10–20 sets per muscle group and week: [Schoenfeld et al. 2017]"
            "(https://link.springer.com/10.1007/s40279-016-0543-8), "
            "[Baz-Valle et al. 2022](https://pubmed.ncbi.nlm.nih.gov/35291645/)\n"
            "- Plateau at about 11 sets per muscle and session (preprint): "
            "[SportRxiv](https://sportrxiv.org/index.php/server/preprint/download/537/1148/1071)")


def main() -> None:
    st.set_page_config(page_title="Gym Planner", page_icon=":material/fitness_center:", layout="wide")
    st.logo(str(Path(__file__).with_name("logo.svg")), size="large")
    with st.sidebar:
        st.caption("Daily training plan – optimised over the week (MILP)")
    nav = st.navigation({
        "Training": [
            st.Page(today_page, title="Today", icon=":material/today:", default=True),
            st.Page(week_page, title="Week", icon=":material/calendar_view_week:", url_path="week"),
            st.Page(month_page, title="Month", icon=":material/show_chart:", url_path="month"),
        ],
        "Master data": [
            st.Page(plans_page, title="Training plans", icon=":material/list_alt:", url_path="plans"),
            st.Page(muscles_page, title="Muscle groups", icon=":material/accessibility_new:", url_path="muscles"),
            st.Page(exercises_page, title="Exercises", icon=":material/fitness_center:", url_path="exercises"),
        ],
        "App": [
            st.Page(settings_page, title="Settings", icon=":material/tune:", url_path="settings"),
        ],
    })
    nav.run()


if __name__ == "__main__":  # streamlit runs the script as __main__
    main()
