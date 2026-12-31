# The optimisation problem

## Is an optimisation needed at all?

It can be done without one, for example with a fixed split (push/pull/legs) or a greedy rule. That fails on
the interplay of the requirements:

* **the weekly target sets per muscle group** (16 × the plan's muscle weight),
* **sets spread evenly over the training days**,
* **the exercises of a muscle group take turns** and are spread evenly over the month,
* **recovery times** per muscle group (24/48/72 h) and **rest days** (training days per week, days in a row,
  available weekdays) – they couple the days, also across the weekend.

There is no time limit and no randomness. An MILP (PuLP with HiGHS, CBC as fallback) plans a block of
4 weeks at once (≈ 27 exercises × 28 days ≈ 750 binary variables) in up to a minute.

## Rolling 4-week plan

The block always starts on the Monday of the current week and covers 4 weeks. It is solved again when a
new week starts or when exercises, settings or the training plan change. The days already past – and today –
keep their exercises; past weeks are never re-planned. So there is no boundary at the weekend: Sunday and the
following Monday are always planned together.

## What is optimised – and what is not

Sets, rep range and reps in reserve are fixed per exercise (`data/exercises.json`). Only **which exercise is
done on which day** is optimised. The training plans (`data/training_plans.json`) set the warm-up length, the
muscle group weights, the weekly target, the training days per week and optionally a focus.

## Formulation (days d = 0..27 from the Monday of the current week, weeks w = 0..3)

| Symbol | Meaning |
|---|---|
| E, G, M | exercises (without warm-ups), exercise groups (variants), muscle groups |
| P(e) ⊆ M | primary muscles of exercise e, S(e) secondary muscles |
| a_{e,m} | weighted sets: sets_e for m ∈ P(e), α · sets_e for m ∈ S(e) (α = 0.5) |
| k_m | ⌈recovery_m / 24 h⌉ – days until m may be a primary muscle again |
| V*_m | target = min(w_m · 16, c_m); w_m muscle weight, c_m the most the exercises of m can deliver per week |
| s̄ | limit per session (11 weighted sets per muscle) |
| G_m | exercise groups with m as a primary muscle |

Variables: x_{e,d} ∈ {0,1} (exercise e on day d), t_d ∈ {0,1} (training day), y_{m,d} ∈ {0,1} (m is a
primary muscle on day d), plus continuous auxiliary variables ≥ 0.

Constraints (hard)

1. Coupling: x_{e,d} ≤ t_d ≤ Σ_e x_{e,d}; t_d = 0 on unavailable weekdays (currently none: training every day)
2. Training days per calendar week: D_min ≤ Σ_{d∈w} t_d ≤ D_max; at most C days in a row (incl. history; C = 7 means no limit)
3. Variants: Σ_{e∈g} x_{e,d} ≤ 1 per day; Σ_{e∈g, d∈w} x_{e,d} ≤ F per week (F = 2)
4. Recovery: x_{e,d} ≤ y_{m,d} for m ∈ P(e); y_{m,d} + y_{m,d'} ≤ 1 for 0 < d' − d < k_m, also against
   the week before the block
5. Focus (optional): Σ_m y_{m,d} ≤ K; 5 or 6 exercises per training day (past days excepted), 5.5 on average per week (soft, weight 20)
6. Fixed days: days already past (and today) keep their exercises

Objective (minimised)

```
10 · Σ_{m,w} max(0, V*_m − V_{m,w})                    reach the weekly sets per muscle group (priority; more is fine)
+ 4 · Σ_m Σ_{g∈G_m} | n_g − mean_{G_m} n |            the exercises of a muscle group equally often
+ 2 · Σ_{g,w} | n_{g,w} − n_g / 4 |                    every exercise spread evenly over the weeks
+ 3 · Σ_{m,d} max(0, Σ_e a_{e,m} x_{e,d} − s̄)          not too many sets for one muscle in one session
+ 40 · missing times below min_per_week (per week)
+ 40 · Σ_g max(0, 2 − n_g)                             every exercise at least once every two weeks
```

V_{m,w} = Σ_{e, d∈w} a_{e,m} x_{e,d}; n_g = how often group g is done in the block, n_{g,w} in week w.
The target sets come first (one session of an exercise is worth ≈ 30–45 penalty points there); taking turns
and spreading only decide among plans that reach the targets about equally well.

## Procedure

* The order within a day: big muscles and multi-joint exercises (legs, back, chest) first, abs last, and never
  the same primary muscle twice in a row.
* Every session starts with a warm-up (currently 5 min jump rope) – it is not part of the optimisation.
* Plans are cached in `data/plans/<plan>/<monday>.json`.
