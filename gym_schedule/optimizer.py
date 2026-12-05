"""MILP that assigns exercises to the days of one week.

Decision variables (d = day of the week 0..6, e = exercise, m = muscle group, g = exercise group)
    x[e,d]  1 if exercise e is done on day d
    t[d]    1 if day d is a training day
    y[m,d]  1 if muscle group m is a *primary* muscle of an exercise on day d

Hard constraints
    * duration:  sum_e dur_e x[e,d] <= max_session - warm-up            (max. session length;
                 every session starts with one warm-up of <= max_warmup_minutes, alternating)
    * recovery:  y[m,d] + y[m,d'] <= 1 for 0 < d' - d < ceil(recovery_h[m] / 24),
                 also across the boundary to the previous week (history)
    * x[e,d] <= t[d], t[d] = 0 on unavailable weekdays
    * min_training_days <= sum_d t[d] <= max_training_days
    * at most max_consecutive_days training days in a row (incl. history)
    * at most one variant of an exercise group per day, at most max_per_week_per_group per week
    * every exercise group at least once within coverage_weeks weeks (if infeasible: soft, see below)
    * optional focus: sum_m y[m,d] <= max_muscle_groups_per_day

Objective (minimised, all soft). Muscle weights w_m of the training plan scale the targets
(target_m = w_m * weekly_target_sets); groups with w_m = 0 are not balanced.
    * shortfall of this week's weighted sets below target_m, excess above w_m * weekly_max_sets
    * excess above session_max_sets per muscle group and session
    * balance over a rolling window of the last balance_window_weeks weeks (incl. this one):
      |(V_prev_m + V_m) / (n * target_m) - mean| per balanced group  (= "über die Zeit gleich stark")
    * each balanced muscle group on fewer than 2 days of the week
    * exercise groups that do not appear in the week at all (only if "at least once" is infeasible)
    * very short training days (below half of the allowed time)
    * variety: the same exercise on the same weekday as in the last weeks, training on the same
      weekdays as last week, plus a seeded random term of weight ``settings.variety`` on every
      exercise-day and training-day choice -> days and weeks do not repeat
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
W_EXCESS = 6.0
W_SESSION_EXCESS = 3.0
W_BALANCE = 25.0       # per balanced group, on |relative rolling volume - mean|
W_FREQUENCY = 3.0      # per missing training day below 2 per muscle group and week
W_MISSING_GROUP = 15.0
W_SHORT_DAY = 0.2      # per missing minute
W_REPEAT = 3.0         # same exercise on the same weekday as last week (halved for the week before)
W_SAME_DAYS = 1.0      # training on the same weekday as last week


class PlanningError(RuntimeError):
    pass


@dataclass
class WeekSolution:
    days: list[list[str]]          # exercise ids per day 0..6 (unordered)
    status: str
    objective: float
    volume: dict[str, float]       # weighted sets per muscle group in the week


def warmup_seconds(exercises: list[Exercise], settings: Settings) -> int:
    """Length reserved for the warm-up: the longest active warm-up, shortened to the plan's maximum."""
    cap = settings.max_warmup_minutes * 60
    return max((min(e.duration_s(), cap) for e in exercises if e.kind == "warmup" and e.enabled), default=0)


def solve_week(
    exercises: list[Exercise],
    settings: Settings,
    seed: int,
    history: list[list[str]] | None = None,
    previous_weeks: list[list[list[str]]] | None = None,
    prior_volume: dict[str, float] | None = None,
    prior_weeks: int = 0,
) -> WeekSolution:
    """Plan one week; every exercise group at least once if feasible, otherwise as often as possible.

    history: exercise ids of the days directly before the week, oldest first (recovery, rest days).
    previous_weeks: earlier weeks (7 days each), most recent first (variety).
    prior_volume / prior_weeks: summed weighted sets of the previous weeks in the balance window.
    """
    args = (exercises, settings, seed, history or [], previous_weeks or [], prior_volume or {}, prior_weeks)
    try:
        return _solve_week(*args, all_groups_hard=True)
    except PlanningError:
        return _solve_week(*args, all_groups_hard=False)


def _solve_week(exercises, settings: Settings, seed, history, previous_weeks, prior_volume, prior_weeks,
                all_groups_hard: bool) -> WeekSolution:
    by_id = {e.id: e for e in exercises}
    main = [e for e in exercises if e.kind == "main" and e.enabled]
    if not main:
        raise PlanningError("Keine aktiven Übungen vorhanden.")
    days = range(7)
    tr = settings.transition_s
    budget = settings.max_session_minutes * 60 - warmup_seconds(exercises, settings)
    if budget <= 0:
        raise PlanningError("Die maximale Trainingszeit reicht nicht einmal für das Aufwärmen.")
    sw = settings.secondary_weight
    loads = {e.id: e.load(sw) for e in main}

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
    seq = [(None, 1 if day else 0) for day in history] + [(d, None) for d in days]
    c = settings.max_consecutive_days
    for start in range(len(seq) - c):
        window = seq[start:start + c + 1]
        if all(dd is None for dd, _ in window):
            continue
        fixed = sum(v for dd, v in window if dd is None)
        prob += pulp.lpSum(t[dd] for dd, _ in window if dd is not None) <= c - fixed, f"consec_{start}"

    # exercise groups: one variant per day, limited per week, at least once per week
    groups: dict[str, list[Exercise]] = defaultdict(list)
    for e in main:
        groups[e.group].append(e)
    missing = {}
    for g, members in groups.items():
        for d in days:
            prob += pulp.lpSum(x[e.id, d] for e in members) <= 1, f"grp_{g}_{d}"
        total = pulp.lpSum(x[e.id, d] for e in members for d in days)
        prob += total <= settings.max_per_week_per_group, f"grp_week_{g}"
        # coverage: a group not done in the last coverage_weeks - 1 weeks must be done this week
        recent = previous_weeks[: max(0, settings.coverage_weeks - 1)]
        if any(e.id in day for wk in recent for day in wk for e in members):
            continue
        missing[g] = pulp.LpVariable(f"miss_{g}", lowBound=0, upBound=1)
        prob += missing[g] >= 1 - total
        if all_groups_hard:
            prob += total >= 1, f"grp_once_{g}"

    # y[m,d] = 1 exactly if m is a primary muscle of an exercise on day d
    muscles = sorted({m for e in main for m in e.primary})
    y = {(m, d): pulp.LpVariable(f"y_{m}_{d}", cat="Binary") for m in muscles for d in days}
    for m in muscles:
        with_m = [e for e in main if m in e.primary]
        for d in days:
            for e in with_m:
                prob += x[e.id, d] <= y[m, d]
            prob += y[m, d] <= pulp.lpSum(x[e.id, d] for e in with_m)
    if settings.max_muscle_groups_per_day:
        for d in days:
            prob += pulp.lpSum(y[m, d] for m in muscles) <= settings.max_muscle_groups_per_day, f"focus_{d}"

    # recovery between days on which a muscle group is primary (also from the history)
    for m in muscles:
        k = max(1, math.ceil(settings.recovery_hours.get(m, 48) / 24))
        if k <= 1:
            continue
        for d in days:
            for d2 in range(d + 1, min(7, d + k)):
                prob += y[m, d] + y[m, d2] <= 1, f"rec_{m}_{d}_{d2}"
        n = len(history)
        for i, ids in enumerate(history):
            if any(m in by_id[j].primary for j in ids if j in by_id):
                for d in range(0, min(7, i - n + k)):
                    prob += y[m, d] == 0, f"rec_hist_{m}_{i}_{d}"

    # volume, targets and balance (weighted by the training plan)
    vol = {m: pulp.lpSum(loads[e.id].get(m, 0.0) * x[e.id, d] for e in main for d in days)
           for m in {mm for ld in loads.values() for mm in ld}}
    weights = {m: float(settings.muscle_weights.get(m, 1.0)) for m in settings.balanced_groups}
    balanced = [m for m in settings.balanced_groups if m in vol and weights[m] > 0]
    target, upper = settings.weekly_target_sets, settings.weekly_max_sets
    n_win = prior_weeks + 1
    terms = []
    rel = {}
    for m in balanced:
        tm = target * weights[m]
        short = pulp.LpVariable(f"short_{m}", lowBound=0)
        excess = pulp.LpVariable(f"excess_{m}", lowBound=0)
        prob += short >= tm - vol[m]
        prob += excess >= vol[m] - upper * weights[m]
        terms += [W_SHORTFALL * short, W_EXCESS * excess]
        rel[m] = (vol[m] + prior_volume.get(m, 0.0)) * (1.0 / (n_win * tm))
        if m in muscles:
            freq = pulp.LpVariable(f"freq_{m}", lowBound=0)
            prob += freq >= 2 - pulp.lpSum(y[m, d] for d in days)
            terms.append(W_FREQUENCY * freq)
    if balanced:
        mean = pulp.lpSum(rel.values()) * (1.0 / len(balanced))
        for m in balanced:
            dev = pulp.LpVariable(f"dev_{m}", lowBound=0)
            prob += dev >= rel[m] - mean
            prob += dev >= mean - rel[m]
            terms.append(W_BALANCE * dev)

    # per-session volume per muscle group (diminishing returns above ~11 sets)
    for m in balanced:
        for d in days:
            v = pulp.LpVariable(f"sessex_{m}_{d}", lowBound=0)
            prob += v >= pulp.lpSum(loads[e.id].get(m, 0.0) * x[e.id, d] for e in main) - settings.session_max_sets
            terms.append(W_SESSION_EXCESS * v)

    # very short sessions
    for d in days:
        v = pulp.LpVariable(f"shortday_{d}", lowBound=0)
        prob += v >= 0.5 * budget * t[d] - pulp.lpSum(e.duration_s(tr) * x[e.id, d] for e in main)
        terms.append(W_SHORT_DAY / 60.0 * v)

    # variety: no repeating weekdays, random tie-breaking with weight settings.variety
    prev_sets = [[set(day) for day in week] for week in previous_weeks[:2]]
    for e in main:
        for d in days:
            rep = sum(W_REPEAT / (2 ** k) * (e.id in wk[d]) for k, wk in enumerate(prev_sets))
            terms.append((rep + settings.variety * rng.random()) * x[e.id, d])
    last_days = [bool(day) for day in previous_weeks[0]] if previous_weeks else [False] * 7
    for d in days:
        terms.append((W_SAME_DAYS * last_days[d] + settings.variety * rng.random()) * t[d])
    terms += [W_MISSING_GROUP * v for v in missing.values()]
    prob += pulp.lpSum(terms)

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
