"""MILP that assigns exercises to the days of one week.

Decision variables (d = day of the week 0..6, e = exercise, m = muscle group, g = exercise group)
    x[e,d]  1 if exercise e is done on day d
    t[d]    1 if day d is a training day
    y[m,d]  1 if muscle group m is a *primary* muscle of an exercise on day d

Hard constraints
    * duration:  sum_e dur_e x[e,d] <= max_session - longest warm-up    (max. session length;
                 every session starts with one warm-up of <= max_warmup_minutes, alternating)
    * recovery:  y[m,d] + y[m,d'] <= 1 for 0 < d' - d < ceil(recovery_h[m] / 24),
                 also across the boundary to the previous week (history)
    * x[e,d] <= t[d], t[d] = 0 on unavailable weekdays
    * min_training_days <= sum_d t[d] <= max_training_days
    * at most max_consecutive_days training days in a row (incl. history)
    * at most one variant of an exercise group per day, at most max_per_week_per_group per week

Objective (minimised, all soft)
    * shortfall of the weekly weighted sets below the target, per balanced muscle group
    * excess above the weekly maximum
    * excess above session_max_sets per muscle group and session
    * deviation |volume_m / target - mean| of every balanced muscle group from the mean of all
      balanced groups (= "alle Muskelgruppen gleich stark")
    * exercise groups that do not appear in the week at all (hard constraint "at least once per
      week" first; only if that is infeasible, e.g. too little time, it becomes this soft term)
    * very short training days (below half of the allowed time)
    * same exercise on the same weekday as last week, plus a small seeded random term
      -> the plan varies from week to week ("Mutation")
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass

import pulp

from gym_schedule.exercise import Exercise
from gym_schedule.settings import Settings

W_SHORTFALL = 10.0
W_EXCESS = 2.0
W_SESSION_EXCESS = 3.0
W_SPREAD = 8.0         # per balanced group, on |volume/target - mean|
W_MISSING_GROUP = 15.0
W_SHORT_DAY = 0.2       # per missing minute
W_REPEAT = 3.0
W_NOISE = 1.0


class PlanningError(RuntimeError):
    pass


@dataclass
class WeekSolution:
    days: list[list[str]]          # exercise ids per day 0..6 (unordered)
    status: str
    objective: float
    volume: dict[str, float]       # weighted sets per muscle group in the week


def solve_week(
    exercises: list[Exercise],
    settings: Settings,
    seed: int,
    history: list[list[str]] | None = None,
    previous_week: list[list[str]] | None = None,
) -> WeekSolution:
    """Plan one week; every exercise group at least once if feasible, otherwise as often as possible."""
    try:
        return _solve_week(exercises, settings, seed, history, previous_week, all_groups_hard=True)
    except PlanningError:
        return _solve_week(exercises, settings, seed, history, previous_week, all_groups_hard=False)


def _solve_week(
    exercises: list[Exercise],
    settings: Settings,
    seed: int,
    history: list[list[str]] | None,
    previous_week: list[list[str]] | None,
    all_groups_hard: bool,
) -> WeekSolution:
    """Plan one week.

    history: exercise ids of the days directly before the week, oldest first (e.g. the last 7 days).
    previous_week: the 7 days of the previous week (for the variety term), may equal history.
    """
    history = history or []
    previous_week = previous_week or [[] for _ in range(7)]
    by_id = {e.id: e for e in exercises}
    main = [e for e in exercises if e.kind == "main" and e.enabled]
    warmups = [e for e in exercises if e.kind == "warmup" and e.enabled]
    if not main:
        raise PlanningError("Keine aktiven Übungen vorhanden.")
    days = range(7)
    tr = settings.transition_s
    too_long = [w.id for w in warmups if w.duration_s() > settings.max_warmup_minutes * 60]
    if too_long:
        raise PlanningError(f"Aufwärmen länger als {settings.max_warmup_minutes} min: {too_long}")
    # every session gets exactly one warm-up; the warm-ups alternate (planner), so reserve the longest
    budget = settings.max_session_minutes * 60 - max((w.duration_s() for w in warmups), default=0)
    if budget <= 0:
        raise PlanningError("Die maximale Trainingszeit reicht nicht einmal für das Aufwärmen.")

    rng = random.Random(seed)
    prob = pulp.LpProblem("week", pulp.LpMinimize)
    x = {(e.id, d): pulp.LpVariable(f"x_{e.id}_{d}", cat="Binary") for e in main for d in days}
    t = {d: pulp.LpVariable(f"t_{d}", cat="Binary") for d in days}

    # duration and training-day link
    for d in days:
        prob += pulp.lpSum(e.duration_s(tr) * x[e.id, d] for e in main) <= budget, f"time_{d}"
        if d not in settings.available_weekdays:
            prob += t[d] == 0, f"unavailable_{d}"
        for e in main:
            prob += x[e.id, d] <= t[d]
        prob += t[d] <= pulp.lpSum(x[e.id, d] for e in main), f"nonempty_{d}"
    prob += pulp.lpSum(t.values()) <= settings.max_training_days, "max_days"
    prob += pulp.lpSum(t.values()) >= min(settings.min_training_days, len(settings.available_weekdays)), "min_days"

    # consecutive training days, including the end of the history
    hist_t = [1 if day else 0 for day in history]
    seq = [(None, v) for v in hist_t] + [(d, None) for d in days]
    c = settings.max_consecutive_days
    for start in range(len(seq) - c):
        window = seq[start:start + c + 1]
        if all(dd is None for dd, _ in window):
            continue
        fixed = sum(v for dd, v in window if dd is None)
        prob += pulp.lpSum(t[dd] for dd, _ in window if dd is not None) <= c - fixed, f"consec_{start}"

    # exercise groups: one variant per day, limited per week, soft "at least once"
    groups: dict[str, list[Exercise]] = defaultdict(list)
    for e in main:
        groups[e.group].append(e)
    missing = {}
    for g, members in groups.items():
        for d in days:
            prob += pulp.lpSum(x[e.id, d] for e in members) <= 1, f"grp_{g}_{d}"
        total = pulp.lpSum(x[e.id, d] for e in members for d in days)
        prob += total <= settings.max_per_week_per_group, f"grp_week_{g}"
        missing[g] = pulp.LpVariable(f"miss_{g}", lowBound=0, upBound=1)
        prob += missing[g] >= 1 - total
        if all_groups_hard:
            prob += total >= 1, f"grp_once_{g}"

    # recovery between days on which a muscle group is primary
    muscles = sorted({m for e in main for m in e.primary})
    y = {(m, d): pulp.LpVariable(f"y_{m}_{d}", cat="Binary") for m in muscles for d in days}
    for m in muscles:
        k = max(1, math.ceil(settings.recovery_hours.get(m, 48) / 24))
        for d in days:
            for e in main:
                if m in e.primary:
                    prob += x[e.id, d] <= y[m, d]
        if k <= 1:
            continue
        for d in days:
            for d2 in range(d + 1, min(7, d + k)):
                prob += y[m, d] + y[m, d2] <= 1, f"rec_{m}_{d}_{d2}"
        # history: a primary load on history day h (offset -n..-1) blocks days < h + k
        n = len(history)
        for i, ids in enumerate(history):
            offset = i - n
            if any(m in by_id[j].primary for j in ids if j in by_id):
                for d in range(0, min(7, offset + k)):
                    prob += y[m, d] == 0, f"rec_hist_{m}_{i}_{d}"

    # weekly volume per muscle group
    vol = {}
    for m in {mm for e in main for mm in e.load(settings.secondary_weight)}:
        vol[m] = pulp.lpSum(e.load(settings.secondary_weight).get(m, 0.0) * x[e.id, d] for e in main for d in days)
    balanced = [m for m in settings.balanced_groups if m in vol]
    target, upper = settings.weekly_target_sets, settings.weekly_max_sets
    short = {m: pulp.LpVariable(f"short_{m}", lowBound=0) for m in balanced}
    excess = {m: pulp.LpVariable(f"excess_{m}", lowBound=0) for m in balanced}
    dev = {m: pulp.LpVariable(f"dev_{m}", lowBound=0) for m in balanced}
    mean = pulp.lpSum(vol[m] for m in balanced) * (1.0 / (target * max(1, len(balanced))))
    for m in balanced:
        prob += short[m] >= target - vol[m]
        prob += excess[m] >= vol[m] - upper
        prob += dev[m] >= vol[m] * (1.0 / target) - mean
        prob += dev[m] >= mean - vol[m] * (1.0 / target)

    # per-session volume per muscle group (diminishing returns above ~11 sets)
    sess_excess = []
    for m in balanced:
        for d in days:
            load_md = pulp.lpSum(e.load(settings.secondary_weight).get(m, 0.0) * x[e.id, d] for e in main)
            v = pulp.LpVariable(f"sessex_{m}_{d}", lowBound=0)
            prob += v >= load_md - settings.session_max_sets
            sess_excess.append(v)

    # very short sessions
    short_day = {d: pulp.LpVariable(f"shortday_{d}", lowBound=0) for d in days}
    for d in days:
        prob += short_day[d] >= 0.5 * budget * t[d] - pulp.lpSum(e.duration_s(tr) * x[e.id, d] for e in main)

    prev = [set(p) for p in previous_week]
    prob += (
        W_SHORTFALL * pulp.lpSum(short.values())
        + W_EXCESS * pulp.lpSum(excess.values())
        + W_SESSION_EXCESS * pulp.lpSum(sess_excess)
        + W_SPREAD * pulp.lpSum(dev.values())
        + W_MISSING_GROUP * pulp.lpSum(missing.values())
        + W_SHORT_DAY / 60.0 * pulp.lpSum(short_day.values())
        + pulp.lpSum((W_REPEAT * (e.id in prev[d]) + W_NOISE * rng.random()) * x[e.id, d]
                     for e in main for d in days)
    )

    solver = _solver(settings.solver_time_limit_s)
    status = pulp.LpStatus[prob.solve(solver)]
    if status not in ("Optimal", "Not Solved") or prob.objective.value() is None:
        raise PlanningError(
            f"Kein zulässiger Plan gefunden (Status {status}). Bitte Trainingstage, Pausen oder Zeitlimit lockern.")
    plan = [[e.id for e in main if (x[e.id, d].value() or 0) > 0.5] for d in days]
    volume = {m: float(pulp.value(v) or 0.0) for m, v in vol.items()}
    return WeekSolution(plan, status, float(pulp.value(prob.objective)), volume)


def _solver(time_limit: int):
    available = pulp.listSolvers(onlyAvailable=True)
    if "HiGHS" in available:
        return pulp.HiGHS(msg=False, timeLimit=time_limit)
    if "HiGHS_CMD" in available:
        return pulp.HiGHS_CMD(msg=False, timeLimit=time_limit)
    if "PULP_CBC_CMD" in available:
        return pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit)
    raise PlanningError(f"Kein MILP-Solver gefunden (verfügbar: {available}). Bitte 'highspy' installieren.")
