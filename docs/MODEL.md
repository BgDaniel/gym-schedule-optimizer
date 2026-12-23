# The optimisation problem

## Is an optimisation needed at all?

It can be done without one, for example with a fixed split (push/pull/legs) or a greedy rule ("take the
exercise whose muscle group was trained longest ago until the time is used up"). That fails on the
interplay of the requirements:

* **sets spread evenly over the training days** (an optional time limit per day is still possible; the standard plan has none),
* **recovery times** per muscle group (24/48/72 h) – they couple the days, also across the weekend,
* **rest days** (max. training days, max. days in a row, available weekdays),
* **every exercise at least once within two weeks**, variants of one exercise at most once a day,
* **all muscle groups trained in balance** – a global goal over the whole week,
* **a smooth rolling 7-day volume** across the week boundary,
* **variety** from week to week.

A greedy rule quickly breaks one of these conditions or finds no plan although one exists. The problem is
small, though (≈ 40 exercises × 7 days ≈ 300 binary variables). A mixed-integer linear program (MILP)
solves it exactly with HiGHS (CBC as fallback) in a few seconds, and all constraints are guaranteed to
hold. That is why an MILP is the right choice here.

## What is optimised – and what is not

Sets, rep range and reps in reserve are fixed per exercise (from the literature, `data/exercises.json`).
Only **which exercise is done on which day** is optimised. The training plans (`data/training_plans.json`)
set the maximum duration, the warm-up length, the muscle group weights, the weekly target and optionally a
focus (max. primary muscle groups per day).

## Formulation (one week, days d = 0..6)

Sets and data

| Symbol | Meaning |
|---|---|
| E, G, M | exercises (without warm-ups), exercise groups (variants), muscle groups |
| P(e) ⊆ M | primary muscles of exercise e, S(e) secondary muscles |
| τ_e | duration = sets · set duration + (sets − 1) · rest + transition time |
| a_{e,m} | weighted sets: sets_e for m ∈ P(e), α · sets_e for m ∈ S(e) (α = 0.5) |
| k_m | ⌈recovery_m / 24 h⌉ – days until m may be a primary muscle again |
| T | max. exercise time of a session (without the warm-up) |
| V*, V̄, s̄ | weekly target (16), weekly upper limit (20), limit per session (11) sets per muscle |
| w_m | weight of muscle group m in the training plan (e.g. 1.15 for chest, triceps, abs) |
| c_m | capacity: the most weighted sets the exercises of m can deliver in a week |
| V*_m | reachable target = min(w_m V*, c_m) |

Variables: x_{e,d} ∈ {0,1} (exercise e on day d), t_d ∈ {0,1} (training day), y_{m,d} ∈ {0,1} (m is a
primary muscle on day d), plus continuous auxiliary variables ≥ 0 for the soft goals.

Constraints

1. Time (only if the plan sets a limit T > 0; the standard plan has none): Σ_e τ_e x_{e,d} ≤ T  (every session also starts with a warm-up – currently always 5 min jump rope – that does not count; several warm-ups would take turns)
   Exercises can ask for a minimum frequency (`min_per_week`, soft, penalised like a missing exercise group).
2. Coupling: x_{e,d} ≤ t_d, t_d ≤ Σ_e x_{e,d}, t_d = 0 on unavailable weekdays
3. Training days: D_min ≤ Σ_d t_d ≤ D_max; in every window of C+1 days (incl. the end of the previous week) Σ t ≤ C
4. Variants: Σ_{e∈g} x_{e,d} ≤ 1 per day, Σ_{e∈g,d} x_{e,d} ≤ F per week; ≥ 1 if the exercise was not done in
   the last (coverage_weeks − 1) weeks (every exercise at least once within coverage_weeks weeks)
5. Focus (optional): Σ_m y_{m,d} ≤ K
6. Recovery: x_{e,d} ≤ y_{m,d} for m ∈ P(e); y_{m,d} + y_{m,d'} ≤ 1 for 0 < d' − d < k_m;
   if m was a primary muscle on day h of the previous week, y_{m,d} = 0 for d < h + k_m
7. Volume: V_m = Σ_{e,d} a_{e,m} x_{e,d}
8. Fixed days (re-planning): days already past keep their exercises, x_{e,d} fixed to 0/1

Objective (minimised)

```
10 · Σ_m max(0, w_m V* − V_m)                      shortfall below the weekly target
+ 4 · Σ_m max(0, V_m − w_m V*)                      sets above the weekly target (the target is a set point, not a floor)
+ 6 · Σ_m max(0, V_m − w_m V̄)                      in addition: excess above the weekly upper limit
+ 3 · Σ_{m,d} max(0, Σ_e a_{e,m} x_{e,d} − s̄)        too many sets for one muscle in one session
+ 25 · Σ_m | V_m / V*_m − mean |                    balance between the muscle groups
+ 10 · Σ_{m,d<6} | R_{m,d} − V_m | / V*_m            rolling 7-day volume R close to this week's volume
+ 3 · Σ_m max(0, 2 − training days of m)            every muscle group at least twice a week
+ 3 · Σ_d | sets on day d − average sets per training day |   sets spread evenly over the training days
+ 5 · recovery broken across the week boundary (Sun → next Mon/Tue)   next Monday is not starved
+ 15 · Σ_g [group g not in the week]                only if "at least once" is infeasible
+ Σ_{e,d} (3 · [e on the same weekday last week] + v · ξ_{e,d}) x_{e,d}    variety
+ Σ_d (1 · [training on day d last week] + v · ξ_d) t_d                   vary the training days
```

R_{m,d} is the sum of the last 7 days ending on day d (the days d+1..6 of last week plus 0..d of this week).
ξ ∈ [0,1) are random numbers, v is the adjustable variety (default 1.5). ξ uses a fixed seed per week: among
equally good plans a different one is chosen every week, and the same week always gives the same plan.
"Re-optimise" changes the seed (variant) and keeps the days already past.

## Procedure

* Weeks run Monday to Sunday from the plan start. Week k is solved with the days of the previous weeks as
  history (recovery, training days in a row across the weekend, rolling volume, coverage, variety).
* The order within a day is deliberately not the order of the JSON file: big muscles and multi-joint
  exercises (legs, back, chest) first, abs last, equally ranked exercises at random, and never the same
  primary muscle twice in a row.
* Solved weeks are cached in `data/plans/`. When exercises or settings change, planning starts again from the
  current week (days before today stay); past weeks remain unchanged.
