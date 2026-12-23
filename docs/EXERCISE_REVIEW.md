# Review: reps, sets and weights for muscle growth (advanced, 9 years of training)

## What the research says

* **Rep range:** with sets taken close to failure, muscle growth is similar over a wide load range, from about
  6 to about 30 reps. Heavy loads build more maximal strength.
  Sources: [Schoenfeld et al. 2017](https://pubmed.ncbi.nlm.nih.gov/28834797/),
  [Lopez et al. 2021](https://pubmed.ncbi.nlm.nih.gov/33433148/).
* **Proximity to failure** matters: the closer a set ends to failure, the more growth
  ([Refalo et al. 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC9935748)). With 40–50 reps this is hard to
  control; the set often ends because of burning/endurance rather than muscle strength. Such sets also take
  a lot of time.
* **Volume per week:** 10–20 hard sets per muscle group. For trained lifters 12–20 is a good range
  ([Schoenfeld et al. 2017](https://link.springer.com/10.1007/s40279-016-0543-8),
  [Baz-Valle et al. 2022](https://pubmed.ncbi.nlm.nih.gov/35291645/)). The app uses 16 as the default target (18 felt too hard in practice).
* **Volume per session:** the extra benefit levels off from about 11 sets per muscle and session (preprint,
  [SportRxiv](https://sportrxiv.org/index.php/server/preprint/download/537/1148/1071)).

**Rule of thumb for an advanced lifter:** compound exercises 6–15 reps, isolation and abs 10–25 reps,
0–2 reps short of failure. If you can do more than ~25–30 reps, the exercise is too easy: increase the weight
or difficulty instead of the reps. At most about 10 sets per muscle and session.

## Applied in `data/exercises.json`

Rep range, sets (3 each, within the usual 2–4) and reps in reserve (RIR) are fixed per exercise and not
optimised. You set the weight yourself so that the set ends inside the range with the given reserve. The
variants 2a/2b were merged because they only differed in reps and weight. Rest: 120 s for compound
exercises, 90 s for isolation exercises, 60 s for abs. The set duration is estimated as "max. reps × about
3 s" and can be changed per exercise. Compound exercises keep 1–2 reps in reserve (technique, recovery),
isolation exercises 0–1.

Several sets per exercise are better than one; beyond 4–6 sets there is little extra benefit
([Krieger 2010](https://pubmed.ncbi.nlm.nih.gov/20300012/)); muscle growth over about 6–30 reps close to
failure ([Schoenfeld et al. 2021](https://www.mdpi.com/2075-4663/9/2/32)).

## Exercise by exercise (review of the old plan)

| Exercise | old plan | assessment | suggestion |
|---|---|---|---|
| Jump rope (warm-up) | 7:30 min | fine | now 5 min, the only warm-up (every session) |
| Forearm plank (warm-up) | 4 × 2 min | fine as a warm-up, little stimulus for trained lifters | now a regular ab exercise: plank circuit, 3 rounds of forearm plank + side plank left + right, 60 s each |
| Sit-ups one-sided | 4 × 25, 2 × 16.25 kg | in range | if 25 are easy: heavier, 3 × 15–20 |
| Sit-ups central | 2 × 30 | too many reps | heavier, 3 × 12–20 |
| Russian twist | 6 × 25, 5 kg | too light, too many sets | 3–4 × 12–20, 10–15 kg |
| Biceps curls (DB) | 3 × 10, 11.25 / 10 kg | good | keep, increase when 12 reps are possible |
| Biceps curls (barbell) | 3 × 10 | good | keep |
| Tricep dips | 6 × 25 / 3 × 50 | far too many reps | dip belt/vest, 3–4 × 8–15 (saves ~6 min) |
| Dumbbell pullover | 3 × 20, 2 × 11.25 kg | rather light | one heavy dumbbell 20–30 kg, 3 × 10–15 |
| Reverse hyperextensions | 2 × 50 / 2 × 40 | far too many reps | added weight, 3 × 12–20 |
| Lateral raise (band) | 6 × 15 | reps fine, 135 s per set unusually long | 4 × 15–20, check the set duration |
| Single-leg glute bridge | 2 × 25 per side | rather too light | single-leg hip thrust with weight, 3 × 12–15 – removed later (overlaps with the glute bridge) |
| Glute bridge | 2 × 15 + 2 × 10, bodyweight | too light | hip thrust with barbell/dumbbell, 3 × 8–12 |
| Inverted push-ups | 2 × 25 / 1 × 50 | 50 too many | harder variant (vest, deficit), 3 × 8–15 |
| Bench dips | 1 × 10 / 1 × 50 / 9 × 10 | 1 set too few, 9 sets too many | 3 × 10–15 with a plate on the lap |
| Pull-ups overhand | 3 × 15 | good | from 15 clean reps: added weight, 3–4 × 6–10 |
| Chin-ups underhand | 2 × 15 | good | 3 sets |
| Deep parallettes push-ups | 9 × 10 | too many sets in one session | vest/tempo, 4 × 10–15 |
| Bulgarian split squats | 12 × 10, 2 × 12.5 kg | too many sets, too light | 4 sets per leg × 8–12 with 2 × 20–24 kg |
| Ab wheel rollout | 6 × 25 | very many reps | fully extended / standing, 3–4 × 8–15 |
| Dumbbell chest fly | 6 × 15, 12.5 kg | too many sets | 3–4 × 10–15 |
| Chest press | 6 × 15, 20 kg | too many sets, rather light | 4 × 8–12 with 24–30 kg |
| Renegade row | 6 × 10 per side, 10 kg | mostly core, light for the back | 3 × 8–12; plus heavy one-arm rows |

## Gaps in the plan

The optimisation showed that some muscle groups could not reach the weekly target with the old list. Since
then goblet squats, Romanian deadlifts (dumbbells), step-ups and back extensions were added, and pull-ups are
in the list in all four variants (wide/narrow, overhand/underhand). Remaining gaps:

* **Lower back:** still slightly below the target (at most about 13 of 16 sets per week).
* **Quads:** reachable, but only just (3 exercises).
* **Shoulder press, rear delts:** no dedicated exercise yet (reverse flys / face pulls would fill this).
* **Calves:** deliberately not trained.

## Muscle group assignment (EMG studies)

| Exercise | finding | change |
|---|---|---|
| Dumbbell pullover | chest clearly more active than lats ([Marchetti & Uchida 2011; review](https://pmc.ncbi.nlm.nih.gov/articles/PMC9362894)) | lats → secondary |
| Reverse hyperextensions | glutes and hamstrings move, lower back stabilises ([Cuthbert et al. 2021](https://www.pubmed.gov/34027916/)) | hamstrings → primary, lower back → secondary |
| Nordic hamstring curl (added 23.12.) | builds the hamstrings, especially the biceps femoris (Bourne et al. 2017) | hamstrings primary |
| Single-leg glute bridge | at 90° knee angle: hamstrings ~75 %, glutes ~51 % MVIC ([PMC5534144](https://pmc.ncbi.nlm.nih.gov/articles/PMC5534144)) | hamstrings → primary |
| Ab wheel rollout | rectus and obliques plus lats strongly active ([Escamilla et al. 2010](https://pubmed.ncbi.nlm.nih.gov/20436242/)) | obliques added |
| Renegade row | no dedicated study; one-arm rows load the core against rotation ([McGill et al. 2009](https://pubmed.ncbi.nlm.nih.gov/19197209/)) | obliques added |
| Chin-ups / pull-ups | lats strongly active in both (117–130 % MVIC), biceps higher with underhand grip ([Youdas et al. 2010](https://pubmed.ncbi.nlm.nih.gov/21068680/)) | confirmed |
| Bench dips / tricep dips | bench dips mainly triceps, parallel-bar dips activate more overall ([McKenzie et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC9603242/)) | confirmed |
| Bulgarian split squats | glutes strongly active; whether quads or hamstrings dominate depends on the torso lean ([review](https://pmc.ncbi.nlm.nih.gov/articles/PMC12408075)) | confirmed |
| Sit-ups | hip flexors (rectus femoris, iliopsoas) clearly involved ([PubMed 25970493](https://pubmed.ncbi.nlm.nih.gov/25970493/)) | confirmed |
| Russian twist | no dedicated study; trunk rotation mainly activates the obliques ([PubMed 26557405](https://pubmed.ncbi.nlm.nih.gov/26557405/)) | confirmed |
