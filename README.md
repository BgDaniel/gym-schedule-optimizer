# gym-schedule-optimizer

A daily training plan from an exercise list. A mixed-integer linear program (MILP) distributes the exercises
over a rolling 4-week plan so that every muscle group gets its weekly target sets, the sets are spread evenly
over the days and the exercises of a muscle group take turns. It respects the recovery time of each muscle
group and rest days; there is no time limit.
The app uses the look of the BESS valuation app.

## Start

```bash
poetry config virtualenvs.in-project true   # once: the venv as .venv in the project folder
poetry install                               # creates .venv and installs everything (incl. Streamlit)
poetry run streamlit run app/streamlit_app.py
```

Without Poetry: `pip install pandas "pulp<4" highspy streamlit authlib` and `streamlit run app/streamlit_app.py`.
Always start from the project folder so that `.streamlit/config.toml` (theme) is found.

**Run/debug from the IDE:** run or debug `run_app.py` in the project folder
(PyCharm: right-click `run_app.py` → Debug; working directory = project folder, interpreter `.venv`).
Breakpoints in `app/` and `gym_schedule/` are hit; the app reloads on every save.
Plan one week without the app: `scripts/plan_week.py [date] [plan_id]`.

**Online with accounts for friends (AWS):** see [docs/AWS_DEPLOY.md](docs/AWS_DEPLOY.md) – a Lightsail server
with Docker, HTTPS via Caddy and login via Amazon Cognito; every account has its own data.

## Pages

* **Weights** are always the plates / added weight only, per side or implement; the bar or handle is not counted.
* **Today:** choose the plan, date and the day's session (warm-up + exercises in order, sets, weight, duration),
  previous/next day, week overview, training mode with a stopwatch per exercise.
* **Week:** seven days, sets per muscle group against the target, load per muscle group × day; "Re-optimise"
  plans the next 4 weeks again (days already past stay).
* **Month:** rolling 7-day sum of the sets per muscle group.
* **Progress:** over the current 4-week plan: cumulative sets per muscle group (done strong, planned faint)
  against the even pace and the target, and how often each exercise of a muscle group comes up.
* **Training plans:** edit plans, create new ones (pre-filled dialog), delete them, set the default plan.
* **Muscle groups:** target / planned / possible per muscle group; add, edit and delete muscle groups
  (`data/muscle_groups.json`).
* **Exercises:** exercises per muscle group and warm-ups; add, edit and delete them in a dialog
  (`data/exercises.json`).
* **Settings:** maximum duration, training/rest days, recovery times, volume targets, variation.

## Structure

| File | Content |
|---|---|
| `gym_schedule/exercise.py` | class `Exercise` (name, primary/secondary muscles, sets, reps, weight, set duration, rest, variant group) |
| `data/exercises.json` | the exercises with sets, rep range and reps in reserve from the literature |
| `gym_schedule/plan_config.py`, `data/training_plans.json` | training plans: duration, warm-up, muscle group weights, focus |
| `gym_schedule/muscles.py`, `data/muscle_groups.json` | muscle groups, recovery times with sources |
| `gym_schedule/muscle_admin.py` | add, change and delete muscle groups consistently |
| `gym_schedule/settings.py`, `data/settings.json` | settings |
| `gym_schedule/optimizer.py` | the MILP for a rolling 4-week block (PuLP, HiGHS/CBC) |
| `gym_schedule/planner.py` | solve the weeks one after another, order within a day, alternate warm-ups, cache, re-plan |
| `gym_schedule/training_log.py` | training log (SQLite): logged workouts and exercise times |
| `gym_schedule/paths.py` | data folder: `data/` locally, one folder per account in the hosted app |
| `app/streamlit_app.py` | Streamlit app |
| `docs/MODEL.md` | the mathematical formulation |
| `docs/EXERCISE_REVIEW.md` | review of reps and weights for muscle growth |
| `docs/AWS_DEPLOY.md` | step-by-step guide for hosting on AWS |

## Tests

```bash
poetry run pytest
```
