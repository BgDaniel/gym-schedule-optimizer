"""Weekly plans of one training plan: solve, order the exercises of a day, alternate the warm-ups, cache.

Weeks run Monday to Sunday, starting at Settings.anchor_date. Week k is solved with the weeks before
as history: recovery and consecutive training days across the weekend, the muscle-group balance over
the last ``balance_window_weeks`` weeks, and variety against the last two weeks. Solved weeks are cached
per training plan in data/plans/<plan id>/. A cached week is reused while exercises, settings and plan
configuration are unchanged; past weeks are never re-planned, so the history stays what was shown.
When the current week has to be re-planned (changed settings, or ``replan``), its days before today
are kept and only the rest of the week is optimised again.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from gym_schedule.exercise import Exercise, load_exercises
from gym_schedule.optimizer import PlanningError, solve_week
from gym_schedule.paths import REPO_DATA, data_file
from gym_schedule.plan_config import PlanConfig, load_plan_catalog
from gym_schedule.settings import Settings, load_settings

DEFAULT_PLANS = REPO_DATA / "plans"                      # local default; the current folder: data_file("plans")

# order inside a session: big compound lower body / back first, core last
ORDER_RANK = {"quads": 0, "glutes": 1, "hamstrings": 1, "lats": 2, "upper_back": 2, "chest": 3,
              "lower_back": 4, "shoulders": 5, "triceps": 6, "biceps": 6, "obliques": 8, "core": 9}


@dataclass
class DayPlan:
    date: str
    warmup: str | None
    exercises: list[str]           # ordered ids
    duration_s: int                # exercise time without the warm-up
    warmup_s: int = 0              # warm-up length (shortened to the plan's maximum if needed)

    @property
    def is_training(self) -> bool:
        return bool(self.exercises)


@dataclass
class WeekPlan:
    week_start: str
    fingerprint: str
    days: list[DayPlan]
    volume: dict[str, float]
    status: str
    variant: int = 0               # raised by Planner.replan: another seed for an alternative plan

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "WeekPlan":
        return cls(data["week_start"], data["fingerprint"], [DayPlan(**d) for d in data["days"]],
                   data["volume"], data["status"], data.get("variant", 0))


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


MODEL_VERSION = "2"   # bump when the optimisation model changes, so cached current/future weeks are re-solved
PLAN_NEUTRAL_FIELDS = ("weight_kg", "weight_count", "equipment", "notes")  # editing these keeps the plan


def fingerprint(exercises: list[Exercise], settings: Settings) -> str:
    items = [{k: v for k, v in e.to_dict().items() if k not in PLAN_NEUTRAL_FIELDS} for e in exercises]
    raw = json.dumps(items, sort_keys=True) + settings.fingerprint() + MODEL_VERSION
    return hashlib.sha1(raw.encode()).hexdigest()[:12]


def order_day(ids: list[str], by_id: dict[str, Exercise], seed: int) -> list[str]:
    """Big muscles first, core last; random among equals; never the same primary muscle twice in a row."""
    rng = random.Random(seed)

    def rank(i: str) -> float:
        return min(ORDER_RANK.get(m, 7) for m in by_id[i].primary) + rng.random() * 0.9

    pool = sorted(ids, key=rank)
    out: list[str] = []
    while pool:
        last = set(by_id[out[-1]].primary) if out else set()
        pick = next((i for i in pool if not (set(by_id[i].primary) & last)), pool[0])
        out.append(pick)
        pool.remove(pick)
    return out


class Planner:
    def __init__(self, plan_id: str | None = None, exercises_path: Path | str | None = None,
                 settings_path: Path | str | None = None, plans_config_path: Path | str | None = None,
                 plans_dir: Path | str | None = None, today: date | None = None):
        self.exercises = load_exercises(exercises_path)
        self.catalog = load_plan_catalog(plans_config_path)
        self.plan: PlanConfig = self.catalog.get(plan_id)
        self.settings = self.plan.apply(load_settings(settings_path))
        self.by_id = {e.id: e for e in self.exercises}
        self.plans_root = Path(plans_dir or data_file("plans"))
        self.plans_dir = self.plans_root / self.plan.id
        self.today = today or date.today()
        self.fp = fingerprint(self.exercises, self.settings)

    # ------------------------------------------------------------------ public

    def day(self, d: date) -> DayPlan:
        return self.week(monday(d)).days[d.weekday()]

    def week(self, week_start: date) -> WeekPlan:
        week_start = monday(week_start)
        cached = self._read(week_start)
        if cached and (cached.fingerprint == self.fp or week_start + timedelta(days=7) <= monday(self.today)):
            return cached
        fixed = self._past_days(cached, before=self.today) if cached else {}
        plan = self._solve(week_start, self._previous(week_start), fixed, cached.variant if cached else 0)
        self._write(plan)
        return plan

    def replan(self, week_start: date, keep_today: bool = False, tries: int = 6) -> WeekPlan:
        """Optimise the week again with another random variant, keeping the days already past
        (and today, if ``keep_today``). Later cached weeks are dropped, they build on this one."""
        week_start = monday(week_start)
        if week_start + timedelta(days=7) <= monday(self.today):
            raise PlanningError("Past weeks are not re-planned.")
        current = self.week(week_start)
        cutoff = self.today + timedelta(days=1) if keep_today else self.today
        fixed = self._past_days(current, before=cutoff)
        previous = self._previous(week_start)
        plan = current
        for k in range(1, tries + 1):            # first variant whose open days differ from the current plan
            plan = self._solve(week_start, previous, fixed, current.variant + k)
            if any(sorted(a.exercises) != sorted(b.exercises)
                   for i, (a, b) in enumerate(zip(plan.days, current.days)) if i not in fixed):
                break
        self._write(plan)
        for p in self.plans_dir.glob("*.json"):
            if date.fromisoformat(p.stem) > week_start:
                p.unlink()
        return plan

    def day_load(self, day: DayPlan) -> dict[str, float]:
        """Weighted sets per muscle group of one day (primary 1, secondary settings.secondary_weight)."""
        load: dict[str, float] = {}
        for i in day.exercises:
            e = self.by_id.get(i)
            if e:
                for m, v in e.load(self.settings.secondary_weight).items():
                    load[m] = load.get(m, 0.0) + v
        return load

    def rolling_volume(self, first: date, last: date) -> list[tuple[date, dict[str, float]]]:
        """Sum of the weighted sets of the 7 days ending on each day first..last.

        Days whose window reaches before the anchor date (no plan) are left out.
        """
        start = max(first, self.settings.anchor + timedelta(days=6))
        if start > last:
            return []
        loads: dict[date, dict[str, float]] = {}
        ws = monday(start - timedelta(days=6))
        while ws <= last:
            for day in self.week(ws).days:
                loads[date.fromisoformat(day.date)] = self.day_load(day)
            ws += timedelta(days=7)
        out = []
        d = start
        while d <= last:
            total: dict[str, float] = {}
            for k in range(7):
                for m, v in loads.get(d - timedelta(days=k), {}).items():
                    total[m] = total.get(m, 0.0) + v
            out.append((d, total))
            d += timedelta(days=1)
        return out

    def exercise(self, ex_id: str) -> Exercise | None:
        return self.by_id.get(ex_id)

    def warmup_exercise(self, day: DayPlan) -> Exercise | None:
        """The warm-up of a day as done (shortened to the plan's warm-up length)."""
        e = self.by_id.get(day.warmup) if day.warmup else None
        return e.fit_to(self.settings.max_warmup_minutes * 60) if e else None

    def clear_future(self, all_plans: bool = True) -> None:
        """Drop cached plans of the current and later weeks (past weeks stay)."""
        dirs = [p for p in self.plans_root.glob("*") if p.is_dir()] if all_plans else [self.plans_dir]
        for d in dirs:
            for p in d.glob("*.json"):
                if date.fromisoformat(p.stem) >= monday(self.today):
                    p.unlink()

    # ------------------------------------------------------------------ internals

    def _previous(self, week_start: date) -> list[WeekPlan]:
        anchor = monday(self.settings.anchor)
        n_back = max(2, self.settings.balance_window_weeks - 1)
        previous = []
        for k in range(1, n_back + 1):
            ws = week_start - timedelta(days=7 * k)
            if ws < anchor:
                break
            previous.append(self.week(ws))
        return previous

    @staticmethod
    def _past_days(week: WeekPlan, before: date) -> dict[int, DayPlan]:
        return {k: day for k, day in enumerate(week.days) if date.fromisoformat(day.date) < before}

    def _solve(self, week_start: date, previous: list[WeekPlan], fixed: dict[int, DayPlan] | None = None,
               variant: int = 0) -> WeekPlan:
        fixed = dict(fixed or {})     # past days stay; exercises deleted since then are simply left out
        known = {k: [i for i in day.exercises if i in self.by_id] for k, day in fixed.items()}
        weeks_ids = [[[i for i in day.exercises if i in self.by_id] for day in w.days] for w in previous]
        history = weeks_ids[0] if weeks_ids else []
        window = previous[: max(0, self.settings.balance_window_weeks - 1)]
        prior: dict[str, float] = {}
        for w in window:
            for m, v in w.volume.items():
                prior[m] = prior.get(m, 0.0) + v
        seed = self.settings.seed * 100_003 + week_start.toordinal() + sum(map(ord, self.plan.id)) + 7919 * variant
        sol = solve_week(self.exercises, self.settings, seed, history=history, previous_weeks=weeks_ids,
                         prior_volume=prior, prior_weeks=len(window),
                         fixed=known)

        warmups = [e.id for e in self.exercises if e.kind == "warmup" and e.enabled]
        last_warmup = next((d.warmup for w in previous[:1] for d in reversed(w.days) if d.warmup), None)
        w_idx = (warmups.index(last_warmup) + 1) if last_warmup in warmups else 0

        days = []
        tr = self.settings.transition_s
        cap = self.settings.max_warmup_minutes * 60
        for k, ids in enumerate(sol.days):
            d = week_start + timedelta(days=k)
            old = fixed.get(k)
            if old is not None and sorted(known[k]) == sorted(ids):           # kept day: unchanged
                days.append(old)
                if old.warmup in warmups:
                    w_idx = warmups.index(old.warmup) + 1
                continue
            if not ids:
                days.append(DayPlan(d.isoformat(), None, [], 0))
                continue
            warm = warmups[w_idx % len(warmups)] if warmups and cap > 0 else None
            w_idx += 1
            warm_s = self.by_id[warm].fit_to(cap).duration_s() if warm else 0
            ordered = order_day(ids, self.by_id, seed + k)
            dur = sum(self.by_id[i].duration_s(tr) for i in ordered)      # exercise time, warm-up separate
            days.append(DayPlan(d.isoformat(), warm, ordered, dur, warm_s))
        return WeekPlan(week_start.isoformat(), self.fp, days, sol.volume, sol.status, variant)

    def _path(self, week_start: date) -> Path:
        return self.plans_dir / f"{week_start.isoformat()}.json"

    def _read(self, week_start: date) -> WeekPlan | None:
        p = self._path(week_start)
        if not p.exists():
            return None
        return WeekPlan.from_dict(json.loads(p.read_text(encoding="utf-8")))

    def _write(self, plan: WeekPlan) -> None:
        self.plans_dir.mkdir(parents=True, exist_ok=True)
        self._path(date.fromisoformat(plan.week_start)).write_text(
            json.dumps(plan.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


__all__ = ["DayPlan", "Planner", "WeekPlan", "monday", "order_day"]
