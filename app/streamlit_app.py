"""Streamlit front end of the gym schedule optimizer (same look as the BESS valuation app).

Start from the repository root:

    poetry install --with app
    poetry run streamlit run app/streamlit_app.py

Pages
* Heute: training plan of one day (default: today) - warm-up and exercises in order, duration.
* Woche: the seven days of a week, weekly sets per muscle group against the target, muscle x day load.
* Übungen: the exercise list (data/exercises.json) as an editable table.
* Einstellungen: max. session length, training days, rest days, recovery times, volume targets.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run without installing the package

import altair as alt
import pandas as pd
import streamlit as st

from gym_schedule.exercise import DEFAULT_EXERCISES, Exercise, load_exercises, save_exercises
from gym_schedule.muscles import MUSCLE_GROUPS, display_name
from gym_schedule.optimizer import PlanningError
from gym_schedule.plan_config import PlanCatalog, PlanConfig, load_plan_catalog, save_plan_catalog
from gym_schedule.planner import DayPlan, Planner, WeekPlan, monday
from gym_schedule.settings import DEFAULT_SETTINGS, Settings, load_settings, save_settings

WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]
WD_SHORT = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
ACCENT, MUTED, SURFACE = "#9b6dff", "#9aa4b2", "#141c2b"  # purple highlight

CSS = """
<style>
  .block-container {padding-top: 2.4rem; max-width: 1440px;}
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
</style>
"""


def _header(kicker: str, title: str, subtitle: str) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(f'<div class="page-kicker">{kicker}</div>', unsafe_allow_html=True)
    st.title(title)
    st.markdown(f'<div class="page-subtitle">{subtitle}</div>', unsafe_allow_html=True)


def _fmt_date(d: date) -> str:
    return f"{WEEKDAYS[d.weekday()]}, {d:%d.%m.%Y}"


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
    container.selectbox("Trainingsplan", catalog.ids(), key="plan_id", format_func=names.get,
                        label_visibility="collapsed", help=planner.plan.description or None)


def _get_week(planner: Planner, week_start: date) -> WeekPlan | None:
    try:
        with st.spinner("Optimiere Wochenplan …"):
            return planner.week(week_start)
    except PlanningError as exc:
        st.error(str(exc))
        return None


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
            "Übung": f"{e.name} (Aufwärmen)" if is_warm else e.name,
            "Sätze × Wdh.": e.volume_text(),
            "Reserve": e.rir_text(),
            "Gewicht": e.weight_text(),
            "Pause": f"{e.rest_s} s" if e.sets > 1 else "–",
            "Dauer": _fmt_min(e.duration_s(0 if is_warm else tr)),
            "Hauptmuskeln": ", ".join(display_name(m) for m in e.primary),
            "Hilfsmuskeln": ", ".join(display_name(m) for m in e.secondary),
        })
    return pd.DataFrame(rows)


def _day_table(planner: Planner, day: DayPlan) -> None:
    """Plan of the day; the weight column can be edited and saved (the plan itself does not change)."""
    rows = _day_rows(planner, day)
    ids = ([day.warmup] if day.warmup else []) + list(day.exercises)
    rows.insert(0, "id", ids[:len(rows)])
    kg = [planner.exercise(i).weight_kg if not (k == 0 and day.warmup) else None for k, i in enumerate(ids)]
    kg = ["" if w is None else f"{w:g}".replace(".", ",") for w in kg]  # text: empty cell, decimal comma
    count = [planner.exercise(i).weight_count for i in ids]
    rows.insert(rows.columns.get_loc("Gewicht"), "kg", kg[:len(rows)])
    rows["Gewicht"] = [f"{c} × {planner.exercise(i).equipment}" if c > 1 else planner.exercise(i).equipment
                       for i, c in zip(ids, count)]
    rows = rows.rename(columns={"Gewicht": "Gerät / Anzahl"})
    st.caption("Gewicht in kg direkt in der Tabelle ändern (je Hantel bzw. Zusatzgewicht), dann speichern. "
               "Der Plan bleibt dabei unverändert.")
    edited = st.data_editor(
        rows, hide_index=True, width="stretch", key=f"day_{day.date}",
        disabled=[c for c in rows.columns if c != "kg"],
        column_config={"id": None, "kg": st.column_config.TextColumn(
            "Gewicht [kg]", validate=r"^\s*(\d+([.,]\d+)?)?\s*$",
            help="z. B. 22,5 – leer = ohne Gewicht / Körpergewicht")})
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
    if changes and st.button(f"{len(changes)} Gewicht(e) speichern", type="primary", icon=":material/save:"):
        exercises = load_exercises()
        for e in exercises:
            if e.id in changes:
                e.weight_kg = changes[e.id]
        save_exercises(exercises)
        st.toast("Gewichte gespeichert", icon=":material/fitness_center:")
        st.rerun()


def _week_strip(planner: Planner, week: WeekPlan, selected: date) -> None:
    cols = st.columns(7, gap="small")
    for col, day in zip(cols, week.days):
        d = date.fromisoformat(day.date)
        active = " active" if d == selected else ""
        info = (f'<div class="info">{_fmt_min(day.duration_s)} · {len(day.exercises)} Übungen</div>'
                if day.is_training else '<div class="rest">Pausentag</div>')
        col.markdown(f'<div class="day-card{active}"><div class="wd">{WD_SHORT[d.weekday()]}</div>'
                     f'<div class="dt">{d:%d.%m.}</div>{info}</div>', unsafe_allow_html=True)


# ------------------------------------------------------------------ page: today


def today_page() -> None:
    planner = _planner()
    if "day" not in st.session_state:
        st.session_state.day = date.today()

    def shift(days: int | None) -> None:
        st.session_state.day = date.today() if days is None else st.session_state.day + timedelta(days=days)

    d: date = st.session_state.day
    week = _get_week(planner, monday(d))
    if week is None:
        return
    day = week.days[d.weekday()]
    is_today = " · heute" if d == date.today() else ""
    _header("Trainingsplan" + is_today, _fmt_date(d),
            f"{planner.plan.name} · max. {planner.settings.max_session_minutes} min pro Einheit · Aufwärmen "
            f"{planner.settings.max_warmup_minutes} min · Gewicht so wählen, dass der Satz im Wdh.-Bereich "
            f"mit der angegebenen Reserve endet")
    c1, c2, c3, _, c4 = st.columns([1, 1, 1, 1.5, 3])
    _plan_selector(planner, c4)
    c1.button("Vortag", icon=":material/chevron_left:", width="stretch", on_click=shift, args=(-1,))
    c2.button("Heute", width="stretch", on_click=shift, args=(None,))
    c3.button("Folgetag", icon=":material/chevron_right:", width="stretch", on_click=shift, args=(1,))

    if not day.is_training:
        nxt = next((x for x in week.days if date.fromisoformat(x.date) > d and x.is_training), None)
        msg = "Pausentag – Erholung ist Teil des Plans."
        if nxt:
            msg += f" Nächstes Training: {_fmt_date(date.fromisoformat(nxt.date))}."
        st.info(msg, icon=":material/hotel:")
    else:
        exercises = [planner.exercise(i) for i in day.exercises if planner.exercise(i)]
        primary = sorted({m for e in exercises for m in e.primary}, key=list(MUSCLE_GROUPS).index)
        m = st.columns(4)
        m[0].metric("Dauer", _fmt_min(day.duration_s),
                    help="Aufwärmen + Sätze + Pausen + Wechselzeit zwischen den Übungen")
        m[1].metric("Übungen", len(exercises), help="ohne Aufwärmen")
        m[2].metric("Sätze", sum(e.sets for e in exercises))
        m[3].metric("Muskelgruppen", len(primary), help=", ".join(display_name(x) for x in primary))
        _day_table(planner, day)
        notes = [(e.name, e.notes) for e in exercises if e.notes]
        if notes:
            with st.expander("Hinweise zu den Übungen"):
                for name, note in notes:
                    st.markdown(f"**{name}** – {note}")

    st.subheader("Diese Woche")
    _week_strip(planner, week, d)


# ------------------------------------------------------------------ page: week


def week_page() -> None:
    planner = _planner()
    c1, c2 = st.columns([1, 1])
    pick = c1.date_input("Woche", value=date.today(), format="DD.MM.YYYY", label_visibility="collapsed")
    _plan_selector(planner, c2)
    ws = monday(pick)
    week = _get_week(planner, ws)
    if week is None:
        return
    s = planner.settings
    n_train = sum(day.is_training for day in week.days)
    _header("Wochenplan", f"Woche vom {ws:%d.%m.} bis {ws + timedelta(days=6):%d.%m.%Y}",
            f"{planner.plan.name} · {n_train} Trainingstage · {7 - n_train} Pausentage · Ziel "
            f"{s.weekly_target_sets:g} Sätze pro Muskelgruppe (× Gewichtung des Plans)")

    cols = st.columns(7, gap="small")
    for col, day in zip(cols, week.days):
        d = date.fromisoformat(day.date)
        if not day.is_training:
            body = '<div class="rest">Pausentag</div>'
        else:
            names = [planner.exercise(i).name for i in day.exercises if planner.exercise(i)]
            warm = planner.exercise(day.warmup).name if day.warmup else None
            body = (f'<div class="info">{_fmt_min(day.duration_s)}</div>'
                    + (f'<div class="warm">Warm-up: {warm}</div>' if warm else "")
                    + '<ol class="ex-list">' + "".join(f"<li>{n}</li>" for n in names) + "</ol>")
        col.markdown(f'<div class="day-card week"><div class="wd">{WD_SHORT[d.weekday()]}</div>'
                     f'<div class="dt">{d:%d.%m.}</div>{body}</div>', unsafe_allow_html=True)

    left, right = st.columns([1, 1.25], gap="large")
    with left:
        st.subheader("Sätze pro Muskelgruppe")
        st.caption(f"Gewichtete Sätze der Woche: Hauptmuskel 1, Hilfsmuskel {s.secondary_weight:g}. "
                   "Strich = Ziel des Plans (Ziel × Gewichtung).")
        vol = pd.DataFrame([{"Muskelgruppe": display_name(m), "Sätze": round(week.volume.get(m, 0.0), 1),
                             "Ziel": round(s.weekly_target_sets * planner.plan.weight(m), 1)}
                            for m in s.balanced_groups if planner.plan.weight(m) > 0])
        bars = alt.Chart(vol).mark_bar(color=ACCENT, cornerRadiusEnd=4, size=14).encode(
            x=alt.X("Sätze:Q", title=None), y=alt.Y("Muskelgruppe:N", sort=None, title=None),
            tooltip=["Muskelgruppe", "Sätze", "Ziel"])
        ticks = alt.Chart(vol).mark_tick(color=MUTED, thickness=2, size=20).encode(
            x="Ziel:Q", y=alt.Y("Muskelgruppe:N", sort=None), tooltip=["Muskelgruppe", "Sätze", "Ziel"])
        st.altair_chart(bars + ticks, width="stretch")
    with right:
        st.subheader("Belastung Muskelgruppe × Tag")
        st.caption("Gewichtete Sätze je Tag – so sieht man die Erholungsabstände.")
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
                rows.append({"Tag": f"{WD_SHORT[d.weekday()]} {d:%d.%m.}", "Muskelgruppe": display_name(mm),
                             "Sätze": round(load.get(mm, 0.0), 1)})
        heat = alt.Chart(pd.DataFrame(rows)).mark_rect(cornerRadius=3, stroke="#0b0f17", strokeWidth=2).encode(
            x=alt.X("Tag:N", sort=None, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("Muskelgruppe:N", sort=None, title=None),
            color=alt.Color("Sätze:Q", scale=alt.Scale(range=[SURFACE, ACCENT]), legend=alt.Legend(title="Sätze")),
            tooltip=["Tag", "Muskelgruppe", "Sätze"])
        st.altair_chart(heat, width="stretch")


# ------------------------------------------------------------------ page: exercises

LIST_COLS = ("primary", "secondary")


def exercises_page() -> None:
    _header("Stammdaten", "Übungen",
            f"Liste aus {DEFAULT_EXERCISES.relative_to(DEFAULT_EXERCISES.parent.parent)} – Zeilen ändern, "
            "hinzufügen oder löschen und speichern. Der Plan wird danach neu optimiert.")
    exercises = load_exercises()
    df = pd.DataFrame([e.to_dict() for e in exercises])
    for c in LIST_COLS:
        df[c] = df[c].apply(lambda v: ", ".join(v))
    tr = load_settings().transition_s
    df.insert(2, "Dauer [min]", [round(e.duration_s(0 if e.kind == "warmup" else tr) / 60, 1) for e in exercises])
    st.caption("Muskelgruppen (Komma-getrennt): " + ", ".join(f"`{k}` {v}" for k, v in MUSCLE_GROUPS.items()))
    edited = st.data_editor(
        df, num_rows="dynamic", hide_index=True, width="stretch", height=640,
        disabled=["Dauer [min]"],
        column_config={
            "id": st.column_config.TextColumn("ID", required=True),
            "name": st.column_config.TextColumn("Name", required=True),
            "primary": "Hauptmuskeln", "secondary": "Hilfsmuskeln",
            "sets": st.column_config.NumberColumn("Sätze", min_value=1, step=1),
            "reps_min": st.column_config.NumberColumn("Wdh. min", min_value=1, step=1),
            "reps_max": st.column_config.NumberColumn("Wdh. max", min_value=1, step=1),
            "rir": st.column_config.TextColumn("Reserve (RIR)", help="Wdh. in Reserve am Satzende, z. B. 1-2; 0 = Versagen"),
            "each_side": "je Seite",
            "hold_s": st.column_config.NumberColumn("Halten [s]", min_value=1, step=5),
            "weight_kg": st.column_config.NumberColumn("Gewicht [kg]", min_value=0.0, step=0.25, format="%.2f"),
            "weight_count": st.column_config.NumberColumn("Anzahl Gewichte", min_value=1, step=1),
            "equipment": "Gerät",
            "set_duration_s": st.column_config.NumberColumn("Satzdauer [s]", min_value=1, step=5),
            "rest_s": st.column_config.NumberColumn("Satzpause [s]", min_value=0, step=5),
            "group": st.column_config.TextColumn("Gruppe", help="Varianten derselben Übung: max. eine pro Tag"),
            "kind": st.column_config.SelectboxColumn("Art", options=["main", "warmup"]),
            "enabled": "aktiv", "notes": st.column_config.TextColumn("Notiz", width="large"),
        })
    if st.button("Speichern", type="primary", icon=":material/save:"):
        try:
            items = []
            for rec in edited.drop(columns=["Dauer [min]"]).to_dict("records"):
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
                raise ValueError("IDs müssen eindeutig sein.")
            save_exercises(items)
            Planner().clear_future()
            st.success(f"{len(items)} Übungen gespeichert – der Plan ab dieser Woche wird neu berechnet.")
        except (ValueError, TypeError) as exc:
            st.error(f"Nicht gespeichert: {exc}")


# ------------------------------------------------------------------ page: training plans


def plans_page() -> None:
    catalog = load_plan_catalog()
    _header("Stammdaten", "Trainingspläne",
            "Jeder Plan hat eigene Werte für Dauer, Aufwärmen und Gewichtung der Muskelgruppen. "
            "Auf den Seiten Heute und Woche wählst du den Plan aus.")
    names = {p.id: p.name for p in catalog.plans}
    c1, c2 = st.columns([2, 1])
    pid = c1.selectbox("Plan bearbeiten", catalog.ids(), format_func=names.get,
                       index=catalog.ids().index(catalog.default))
    plan = catalog.get(pid)
    with c2:
        st.markdown(f'<div class="facts">Standardplan: <b>{names[catalog.default]}</b></div>',
                    unsafe_allow_html=True)

    with st.form(f"plan_{pid}"):
        a, b, c = st.columns([2, 1, 1], gap="large")
        name = a.text_input("Name", plan.name)
        desc = a.text_input("Beschreibung", plan.description)
        max_min = b.number_input("Max. Dauer einer Einheit [min]", 20, 240, plan.max_session_minutes, 5)
        warm = b.number_input("Aufwärmen [min]", 0, 30, plan.max_warmup_minutes, 1,
                              help="Längere Aufwärmübungen werden auf diese Länge gekürzt")
        focus_on = c.toggle("Fokus: Muskelgruppen pro Tag begrenzen", plan.max_muscle_groups_per_day is not None)
        focus = c.number_input("Max. Hauptmuskelgruppen pro Tag", 1, 12, plan.max_muscle_groups_per_day or 3)
        days = c.slider("Trainingstage pro Woche", 1, 7, (plan.min_training_days, plan.max_training_days),
                        help="Rest der Woche sind Pausentage")
        make_default = c.toggle("Als Standardplan verwenden", pid == catalog.default)
        st.markdown("**Gewichtung der Muskelgruppen** – 1 = normal, 1.2 = etwas mehr Volumen, 0 = nicht ausgleichen")
        weights = pd.DataFrame([{"key": m, "Muskelgruppe": display_name(m), "Gewicht": plan.weight(m)}
                                for m in load_settings().balanced_groups])
        w_ed = st.data_editor(weights, hide_index=True, width="stretch", disabled=["key", "Muskelgruppe"],
                              column_config={"key": None, "Gewicht": st.column_config.NumberColumn(
                                  min_value=0.0, max_value=3.0, step=0.1, format="%.1f")})
        if st.form_submit_button("Speichern", type="primary", icon=":material/save:"):
            try:
                new = PlanConfig(pid, name, int(max_min), int(warm),
                                 {r["key"]: float(r["Gewicht"]) for r in w_ed.to_dict("records")},
                                 int(focus) if focus_on else None, int(days[0]), int(days[1]), desc)
                plans = [new if p.id == pid else p for p in catalog.plans]
                save_plan_catalog(PlanCatalog(pid if make_default else catalog.default, plans))
                Planner(pid).clear_future()
                st.success("Gespeichert – der Plan wird ab dieser Woche neu berechnet.")
            except ValueError as exc:
                st.error(f"Nicht gespeichert: {exc}")

    st.subheader("Neuer Plan")
    with st.form("new_plan"):
        a, b, c = st.columns([1, 2, 1])
        new_id = a.text_input("ID", placeholder="z. B. oberkoerper")
        new_name = b.text_input("Name", placeholder="z. B. Oberkörper-Schwerpunkt")
        c.markdown("<br>", unsafe_allow_html=True)
        if c.form_submit_button("Als Kopie anlegen", icon=":material/add:"):
            try:
                if new_id in catalog.ids():
                    raise ValueError("ID existiert schon.")
                copy = PlanConfig.from_dict({**plan.to_dict(), "id": new_id.strip(), "name": new_name or new_id})
                save_plan_catalog(PlanCatalog(catalog.default, catalog.plans + [copy]))
                st.success(f"Plan „{copy.name}“ als Kopie von „{plan.name}“ angelegt.")
            except ValueError as exc:
                st.error(f"Nicht angelegt: {exc}")
    if len(catalog.plans) > 1 and pid != catalog.default:
        if st.button(f"„{plan.name}“ löschen", icon=":material/delete:"):
            save_plan_catalog(PlanCatalog(catalog.default, [p for p in catalog.plans if p.id != pid]))
            st.rerun()


# ------------------------------------------------------------------ page: settings


def settings_page() -> None:
    s = load_settings()
    _header("App", "Einstellungen", "Nebenbedingungen und Ziele der Optimierung. Speichern berechnet den Plan "
            "ab der aktuellen Woche neu; vergangene Wochen bleiben, wie sie waren.")
    with st.form("settings"):
        c1, c2, c3 = st.columns(3, gap="large")
        with c1:
            st.markdown("**Zeit und Abwechslung**")
            st.caption("Dauer und Aufwärmen sind Teil der Trainingspläne.")
            trans = st.number_input("Wechselzeit zwischen Übungen [s]", 0, 300, s.transition_s, 15)
            variety = st.slider("Abwechslung (Zufall)", 0.0, 5.0, float(s.variety), 0.5,
                                help="0 = immer der rechnerisch beste Plan; höher = Tage und Wochen variieren mehr, "
                                     "auf Kosten von etwas Ausgleich")
            coverage = st.number_input("Jede Übung mind. einmal in … Wochen", 1, 4, s.coverage_weeks)
        with c2:
            st.markdown("**Trainings- und Pausentage**")
            st.caption("Die Anzahl der Trainingstage ist Teil der Trainingspläne.")
            cons = st.number_input("Max. Trainingstage am Stück", 1, 7, s.max_consecutive_days)
            avail = st.multiselect("Mögliche Wochentage", list(range(7)), s.available_weekdays,
                                   format_func=lambda i: WEEKDAYS[i])
        with c3:
            st.markdown("**Volumen**")
            target = st.number_input("Ziel: Sätze pro Muskelgruppe und Woche", 1.0, 40.0, float(s.weekly_target_sets), 1.0)
            upper = st.number_input("Obergrenze pro Woche", 1.0, 60.0, float(s.weekly_max_sets), 1.0)
            sess = st.number_input("Max. Sätze pro Muskelgruppe und Einheit", 1.0, 30.0, float(s.session_max_sets), 1.0)
            sec = st.slider("Gewicht eines Hilfsmuskel-Satzes", 0.0, 1.0, float(s.secondary_weight), 0.05)
            per_week = st.number_input("Gleiche Übung max. pro Woche", 1, 7, s.max_per_week_per_group)
            window = st.number_input("Ausgleich über … Wochen", 1, 8, s.balance_window_weeks,
                                     help="1 = jede Woche für sich ausgeglichen")
        st.markdown("**Erholungszeit pro Muskelgruppe [h]**")
        rec = pd.DataFrame([{"key": k, "Muskelgruppe": display_name(k), "Stunden": v}
                            for k, v in s.recovery_hours.items()])
        rec_ed = st.data_editor(rec, hide_index=True, disabled=["key", "Muskelgruppe"], width="stretch",
                                column_config={"key": None, "Stunden": st.column_config.NumberColumn(
                                    min_value=0, max_value=168, step=12)})
        c4, c5 = st.columns(2)
        anchor = c4.date_input("Planstart (Montag der ersten Woche)", s.anchor, format="DD.MM.YYYY")
        seed = c5.number_input("Variation (Seed)", 0, 10_000, s.seed,
                               help="Andere Zahl = andere, gleich gute Verteilung")
        if st.form_submit_button("Speichern", type="primary", icon=":material/save:"):
            new = Settings.from_dict({
                **s.to_dict(), "transition_s": int(trans), "variety": float(variety),
                "coverage_weeks": int(coverage), "balance_window_weeks": int(window), "max_consecutive_days": int(cons),
                "available_weekdays": sorted(avail), "weekly_target_sets": float(target),
                "weekly_max_sets": float(max(upper, target)), "session_max_sets": float(sess),
                "secondary_weight": float(sec), "max_per_week_per_group": int(per_week),
                "recovery_hours": {r["key"]: int(r["Stunden"]) for r in rec_ed.to_dict("records")},
                "anchor_date": monday(anchor).isoformat(), "seed": int(seed)})
            save_settings(new)
            Planner().clear_future()
            st.success("Gespeichert – der Plan wird neu optimiert.")
    with st.expander("Quellen zu Erholung und Volumen"):
        st.markdown(
            "- Erholung nach schweren Mehrgelenksübungen 48–72 h: Korak et al., IJES 2015; Belcher et al. 2019\n"
            "- Training bis zum Muskelversagen verlängert die Erholung um bis zu 24–48 h: "
            "[Morán-Navarro et al. 2017](https://pubmed.ncbi.nlm.nih.gov/28965198/)\n"
            "- 10–20 Sätze pro Muskelgruppe und Woche: [Schoenfeld et al. 2017]"
            "(https://link.springer.com/10.1007/s40279-016-0543-8), "
            "[Baz-Valle et al. 2022](https://pubmed.ncbi.nlm.nih.gov/35291645/)\n"
            "- Plateau bei ca. 11 Sätzen pro Muskel und Einheit (Preprint): "
            "[SportRxiv](https://sportrxiv.org/index.php/server/preprint/download/537/1148/1071)")


def main() -> None:
    st.set_page_config(page_title="Gym Planner", page_icon=":material/fitness_center:", layout="wide")
    st.logo(str(Path(__file__).with_name("logo.svg")), size="large")
    with st.sidebar:
        st.caption("Trainingsplan pro Tag – optimiert über die Woche (MILP)")
    nav = st.navigation({
        "Training": [
            st.Page(today_page, title="Heute", icon=":material/today:", default=True),
            st.Page(week_page, title="Woche", icon=":material/calendar_view_week:", url_path="woche"),
        ],
        "Stammdaten": [
            st.Page(plans_page, title="Trainingspläne", icon=":material/list_alt:", url_path="plaene"),
            st.Page(exercises_page, title="Übungen", icon=":material/fitness_center:", url_path="uebungen"),
        ],
        "App": [
            st.Page(settings_page, title="Einstellungen", icon=":material/tune:", url_path="einstellungen"),
        ],
    })
    nav.run()


if __name__ == "__main__":  # streamlit runs the script as __main__
    main()
