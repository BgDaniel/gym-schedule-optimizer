"""Weekly plans: solve, order the exercises of a day, alternate the warm-ups, cache to data/plans.

Weeks run Monday to Sunday, starting at Settings.anchor_date. Week k is solved with the days of
week k-1 as history (recovery and consecutive training days across the weekend, variety). Solved
weeks are cached as JSON. A cached week is reused while exercises and settings are unchanged; past
weeks are never re-planned, so the history stays what was shown.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from pathlib import Path

from gym_schedule.exercise import DEFAULT_EXERCISES, Exercise, load_exercises
from gym_schedule.optimizer import solve_week
from gym_schedule.settings import DEFAULT_SETTINGS, Settings, load_settings

DEFAULT_PLANS = Path(__file__).resolve().parent.parent / "data" / "plans"

# order inside a session: big compound lower body / back first, core last
ORDER_RANK = {"quads": 0, "glutes": 1, "hamstrings": 1, "lats": 2, "upper_back": 2, "chest": 3,
              "lower_back": 4, "shoulders": 5, "triceps": 6, "biceps": 6, "obliques": 8, "core": 9}


@dataclass
class DayPlan:
    date: str
    warmup: str | None
    exercises: list[str]           # ordered ids
    duration_s: int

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

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "WeekPlan":
        return cls(data["week_start"], data["fingerprint"], [DayPlan(**d) for d in data["days"]],
                   data["volume"], data["status"])


def monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def fingerprint(exercises: list[Exercise], settings: Settings) -> str:
    raw = json.dumps([e.to_dict() for e in exercises], sort_keys=True) + settings.fingerprint()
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
    def __init__(self, exercises_path: Path | str = DEFAULT_EXERCISES,
                 settings_path: Path | str = DEFAULT_SETTINGS, plans_dir: Path | str = DEFAULT_PLANS,
                 today: date | None = None):
        self.exercises = load_exercises(exercises_path)
        self.settings = load_settings(settings_path)
        self.by_id = {e.id: e for e in self.exercises}
        self.plans_dir = Path(plans_dir)
        self.today = today or date.today()
        self.fp = fingerprint(self.exercises, self.settings)

    # ------------------------------------------------------------------ public

    def day(self, d: date) -> DayPlan:
        week = self.week(monday(d))
        return week.days[d.weekday()]

    def week(self, week_start: date) -> WeekPlan:
        week_start = monday(week_start)
        anchor = monday(self.settings.anchor)
        cached = self._read(week_start)
        if cached and (cached.fingerprint == self.fp or week_start + timedelta(days=7) <= monday(self.today)):
            return cached
        prev = self.week(week_start - timedelta(days=7)) if week_start > anchor else None
        plan = self._solve(week_start, prev)
        self._write(plan)
        return plan

    def exercise(self, ex_id: str) -> Exercise | None:
        return self.by_id.get(ex_id)

    # ------------------------------------------------------------------ internals

    def _solve(self, week_start: date, prev: WeekPlan | None) -> WeekPlan:
        history = [[i for i in day.exercises if i in self.by_id] for day in prev.days] if prev else []
        seed = self.settings.seed * 100_003 + week_start.toordinal()
        sol = solve_week(self.exercises, self.settings, seed, history=history, previous_week=history or None)

        warmups = [e.id for e in self.exercises if e.kind == "warmup" and e.enabled]
        last_warmup = None
        if prev:
            last_warmup = next((day.warmup for day in reversed(prev.days) if day.warmup), None)
        w_idx = (warmups.index(last_warmup) + 1) if last_warmup in warmups else 0

        days = []
        tr = self.settings.transition_s
        for k, ids in enumerate(sol.days):
            d = week_start + timedelta(days=k)
            if not ids:
                days.append(DayPlan(d.isoformat(), None, [], 0))
                continue
            warm = warmups[w_idx % len(warmups)] if warmups else None
            w_idx += 1
            ordered = order_day(ids, self.by_id, seed + k)
            dur = sum(self.by_id[i].duration_s(tr) for i in ordered)
            dur += self.by_id[warm].duration_s() if warm else 0
            days.append(DayPlan(d.isoformat(), warm, ordered, dur))
        return WeekPlan(week_start.isoformat(), self.fp, days, sol.volume, sol.status)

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

    def clear_future(self) -> None:
        """Drop cached plans of the current and later weeks (past weeks stay)."""
        if not self.plans_dir.exists():
            return
        for p in self.plans_dir.glob("*.json"):
            if date.fromisoformat(p.stem) >= monday(self.today):
                p.unlink()


def load_planner(**kwargs) -> Planner:
    return Planner(**kwargs)


__all__ = ["DayPlan", "Planner", "WeekPlan", "load_settings", "monday", "order_day"]
