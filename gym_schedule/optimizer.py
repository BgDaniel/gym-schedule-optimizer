"""MILP that assigns exercises to the days of a block of whole weeks (normally the next 4 weeks).

The planner solves a rolling horizon: always the block from the Monday of the current week on, of which only
the days already past are fixed. There is no time limit and no randomness.

Decision variables (d = day of the block 0..n-1, starting on a Monday; e = exercise; m = muscle group;
g = exercise group; w = calendar week of the block)
    x[e,d]  1 if exercise e is done on day d
    t[d]    1 if day d is a training day
    y[m,d]  1 if muscle group m is a *primary* muscle of an exercise on day d

Hard constraints
    * recovery:  y[m,d] + y[m,d'] <= 1 for 0 < d' - d < ceil(recovery_h[m] / 24), also against the days
                 before the block (history)
    * x[e,d] <= t[d] <= sum_e x[e,d]; t[d] = 0 on unavailable weekdays
    * per calendar week: min_training_days <= sum t <= max_training_days
    * at most max_consecutive_days training days in a row (incl. history)
    * every training day has exercises_per_day exercises rounded down or up (5.5 -> 5 or 6; past days excepted)
    * at most one variant of an exercise group per day, at most max_per_week_per_group per week
    * optional focus: sum_m y[m,d] <= max_muscle_groups_per_day
    * fixed days (already past) keep their exercises

Objective (minimised, all soft). target_m = w_m * weekly_target_sets (w_m = muscle weight of the training plan,
capped by what the muscle's exercises can deliver at most per week):
    * W_TARGET * max(0, target_m - weighted sets of m in week w)  reach the weekly sets (more is fine)
    * W_EQUAL * |count of exercise group g in the block - mean count of the groups of m|, for every
      muscle group m and every exercise group g with m as a primary muscle   exercises take turns evenly
    * W_SPREAD * |count of exercise group g in week w - its count in the block / number of weeks|
      every exercise spread evenly over the month
    * W_SESSION * sets of one muscle group in one session above session_max_sets
    * W_AVG_EXERCISES * |exercises of week w - exercises_per_day * training days of w|   5.5 on average
    * W_MIN_PER_WEEK * missing times below an exercise's min_per_week, per week
    * W_MISSING * missing times below once every two weeks per exercise group (no exercise is left out)
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

import pulp

from gym_schedule.exercise import Exercise
from gym_schedule.settings import Settings

W_TARGET = 10.0        # per weighted set below the weekly target of a muscle group (more is not penalised)
W_EQUAL = 4.0          # per time an exercise group deviates from the mean count of its muscle group's exercises
W_SPREAD = 2.0         # per time an exercise group deviates from its even share in one week of the block
W_SESSION = 10.0       # per set of one muscle group in one session above session_max_sets
W_AVG_EXERCISES = 20.0 # per exercise a week deviates from exercises_per_day x training days
W_MIN_PER_WEEK = 40.0  # per missing time below min_per_week
W_MISSING = 40.0       # per missing time below once every two weeks (every exercise appears regularly)


def capacity(exercises: list[Exercise], settings: Settings) -> dict[str, float]:
    """Upper bound of the weekly weighted sets a muscle group can get from the active exercises.

    Each exercise group contributes at most max_per_week_per_group times its largest load. A muscle whose
    capacity is below its target is measured against its capacity instead.
    """
    best: dict[str, dict[str, float]] = defaultdict(dict)
    for e in exercises:
        if e.kind == "main" and e.enabled:
            for m, v in e.load(settings.secondary_weight).items():
                best[e.group][m] = max(best[e.group].get(m, 0.0), v)
    cap: dict[str, float] = defaultdict(float)
    for loads in best.values():
        for m, v in loads.items():
            cap[m] += settings.max_per_week_per_group * v
    return dict(cap)


class PlanningError(RuntimeError):
    pass


@dataclass
class BlockSolution:
    days: list[list[str]]          # exercise ids per day of the block (unordered)
    status: str
    objective: float


def solve_block(
    exercises: list[Exercise],
    settings: Settings,
    n_weeks: int,
    history: list[list[str]] | None = None,
    fixed: dict[int, list[str]] | None = None,
) -> BlockSolution:
    """Plan ``n_weeks`` whole weeks starting on a Monday.

    history: exercise ids of the days directly before the block, oldest first (recovery, rest days).
    fixed: day index -> exercise ids of days that must stay as they are (days already past). If the block
        cannot be completed around them, they are planned freely.
    """
    for fix in ([fixed, None] if fixed else [None]):
        try:
            return _solve(exercises, settings, n_weeks, history or [], fix or {})
        except PlanningError:
            if fix is None:
                raise
    raise AssertionError("unreachable")


def _solve(exercises, settings: Settings, n_weeks: int, history: list[list[str]],
           fixed: dict[int, list[str]]) -> BlockSolution:
    by_id = {e.id: e for e in exercises}
    main = [e for e in exercises if e.kind == "main" and e.enabled]
    if not main:
        raise PlanningError("No active exercises.")
    n = 7 * n_weeks
    days = range(n)
    weeks = [range(7 * w, 7 * w + 7) for w in range(n_weeks)]
    loads = {e.id: e.load(settings.secondary_weight) for e in main}

    prob = pulp.LpProblem("block", pulp.LpMinimize)
    x = {(e.id, d): pulp.LpVariable(f"x_{e.id}_{d}", cat="Binary") for e in main for d in days}
    t = {d: pulp.LpVariable(f"t_{d}", cat="Binary") for d in days}
    terms = []
    for d, ids in fixed.items():                  # days that are already past stay as they were
        for e in main:
            prob += x[e.id, d] == int(e.id in ids), f"fixed_{e.id}_{d}"

    # training days
    for d in days:
        if d % 7 not in settings.available_weekdays and d not in fixed:
            prob += t[d] == 0, f"unavailable_{d}"
        for e in main:
            prob += x[e.id, d] <= t[d]
        prob += t[d] <= pulp.lpSum(x[e.id, d] for e in main), f"nonempty_{d}"
        if d not in fixed:                         # every training day: exercises_per_day rounded down or up
            n_ex = pulp.lpSum(x[e.id, d] for e in main)
            prob += n_ex >= math.floor(settings.exercises_per_day) * t[d], f"n_ex_min_{d}"
            prob += n_ex <= math.ceil(settings.exercises_per_day) * t[d], f"n_ex_max_{d}"
    reachable = {}
    for w, wd in enumerate(weeks):
        reachable[w] = sum(1 for d in wd if (bool(fixed[d]) if d in fixed else d % 7 in settings.available_weekdays))
        prob += pulp.lpSum(t[d] for d in wd) <= settings.max_training_days, f"max_days_{w}"
        prob += pulp.lpSum(t[d] for d in wd) >= min(settings.min_training_days, reachable[w]), f"min_days_{w}"
        # on average exercises_per_day exercises per training day of the week
        dev = pulp.LpVariable(f"avg_ex_{w}", lowBound=0)
        n_week = pulp.lpSum(x[e.id, d] for e in main for d in wd)
        prob += dev >= n_week - settings.exercises_per_day * pulp.lpSum(t[d] for d in wd)
        prob += dev >= settings.exercises_per_day * pulp.lpSum(t[d] for d in wd) - n_week
        terms.append(W_AVG_EXERCISES * dev)
    seq = [(None, 1 if day else 0) for day in history] + [(d, None) for d in days]
    c = settings.max_consecutive_days
    for start in range(len(seq) - c if c < 7 else 0):    # 7 = no limit (training every day)
        window = seq[start:start + c + 1]
        if all(dd is None for dd, _ in window):
            continue
        done = sum(v for dd, v in window if dd is None)
        prob += pulp.lpSum(t[dd] for dd, _ in window if dd is not None) <= c - done, f"consec_{start}"

    # exercise groups: one variant per day, at most max_per_week_per_group per week, min_per_week (soft)
    groups: dict[str, list[Exercise]] = defaultdict(list)
    for e in main:
        groups[e.group].append(e)
    count = {}
    for g, members in groups.items():
        for d in days:
            prob += pulp.lpSum(x[e.id, d] for e in members) <= 1, f"grp_{g}_{d}"
        wanted = min(max(e.min_per_week for e in members), settings.max_per_week_per_group)
        for w, wd in enumerate(weeks):
            total = pulp.lpSum(x[e.id, d] for e in members for d in wd)
            prob += total <= settings.max_per_week_per_group, f"grp_week_{g}_{w}"
            if wanted:
                under = pulp.LpVariable(f"under_{g}_{w}", lowBound=0)
                prob += under >= wanted - total
                terms.append(W_MIN_PER_WEEK * under)
        count[g] = pulp.lpSum(x[e.id, d] for e in members for d in days)
        missing = pulp.LpVariable(f"missing_{g}", lowBound=0)   # at least once every two weeks
        prob += missing >= max(1, n_weeks // 2) - count[g]
        terms.append(W_MISSING * missing)
        for w, wd in enumerate(weeks):           # spread evenly over the weeks of the block
            dev = pulp.LpVariable(f"spread_{g}_{w}", lowBound=0)
            share = count[g] * (1.0 / n_weeks)
            total = pulp.lpSum(x[e.id, d] for e in members for d in wd)
            prob += dev >= total - share
            prob += dev >= share - total
            terms.append(W_SPREAD * dev)

    # primary muscles per day, recovery (also against the history), focus
    muscles = sorted({m for e in main for m in e.primary})
    y = {(m, d): pulp.LpVariable(f"y_{m}_{d}", cat="Binary") for m in muscles for d in days}
    for m in muscles:
        with_m = [e for e in main if m in e.primary]
        for d in days:
            for e in with_m:
                prob += x[e.id, d] <= y[m, d]
            prob += y[m, d] <= pulp.lpSum(x[e.id, d] for e in with_m)
        k = max(1, math.ceil(settings.recovery_hours.get(m, 48) / 24))
        for d in days:
            for d2 in range(d + 1, min(n, d + k)):
                prob += y[m, d] + y[m, d2] <= 1, f"rec_{m}_{d}_{d2}"
        h = len(history)
        for i, ids in enumerate(history):
            if any(m in by_id[j].primary for j in ids if j in by_id):
                for d in range(0, min(n, i - h + k)):
                    prob += y[m, d] == 0, f"rec_hist_{m}_{i}_{d}"
    if settings.max_muscle_groups_per_day:
        for d in days:
            prob += pulp.lpSum(y[m, d] for m in muscles) <= settings.max_muscle_groups_per_day, f"focus_{d}"

    # weekly sets per muscle group as set by the target, not too many in one session
    cap = capacity(exercises, settings)
    all_muscles = sorted({m for ld in loads.values() for m in ld})
    for m in settings.balanced_groups:
        wm = float(settings.muscle_weights.get(m, 1.0))
        if m not in all_muscles or wm <= 0:
            continue
        target = min(settings.weekly_target_sets * wm, cap.get(m, 0.0))
        for w, wd in enumerate(weeks):
            vol = pulp.lpSum(loads[e.id].get(m, 0.0) * x[e.id, d] for e in main for d in wd)
            dev = pulp.LpVariable(f"target_{m}_{w}", lowBound=0)
            prob += dev >= target - vol                # only a shortfall counts, more sets are fine
            terms.append(W_TARGET * dev)
    for m in all_muscles:
        for d in days:
            load = pulp.lpSum(loads[e.id].get(m, 0.0) * x[e.id, d] for e in main)
            over = pulp.LpVariable(f"sess_{m}_{d}", lowBound=0)
            prob += over >= load - settings.session_max_sets
            terms.append(W_SESSION * over)

    # the exercises of a muscle group take turns evenly over the block
    for m in muscles:
        family = sorted({e.group for e in main if m in e.primary})
        if len(family) < 2:
            continue
        mean = pulp.lpSum(count[g] for g in family) * (1.0 / len(family))
        for g in family:
            dev = pulp.LpVariable(f"equal_{m}_{g}", lowBound=0)
            prob += dev >= count[g] - mean
            prob += dev >= mean - count[g]
            terms.append(W_EQUAL * dev)

    prob += pulp.lpSum(terms)
    status = pulp.LpStatus[prob.solve(_solver(settings.solver_time_limit_s))]
    if status not in ("Optimal", "Not Solved") or prob.objective.value() is None:
        raise PlanningError(f"No feasible plan found (status {status}). Please relax training days or rest days.")
    plan = [[e.id for e in main if (x[e.id, d].value() or 0) > 0.5] for d in days]
    return BlockSolution(plan, status, float(pulp.value(prob.objective)))


def _solver(time_limit: int):
    available = pulp.listSolvers(onlyAvailable=True)
    if "HiGHS" in available:
        return pulp.HiGHS(msg=False, timeLimit=time_limit, gapRel=0.02)
    if "HiGHS_CMD" in available:
        return pulp.HiGHS_CMD(msg=False, timeLimit=time_limit)
    if "PULP_CBC_CMD" in available:
        return pulp.PULP_CBC_CMD(msg=False, timeLimit=time_limit)
    raise PlanningError(f"No MILP solver found (available: {available}). Please install 'highspy'.")
