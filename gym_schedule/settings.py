"""Planner settings (data/settings.json)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field, fields
from datetime import date
from pathlib import Path

from gym_schedule.muscles import BALANCED_GROUPS, DEFAULT_RECOVERY_HOURS
from gym_schedule.paths import REPO_DATA, data_file

DEFAULT_SETTINGS = REPO_DATA / "settings.json"        # the template; the current file: data_file(...)


@dataclass
class Settings:
    max_session_minutes: int = 75            # not used by the optimiser any more (no time limit)
    max_warmup_minutes: int = 10             # every session starts with one warm-up of at most this length
    transition_s: int = 60                   # changing between exercises
    max_training_days: int = 5               # per week
    min_training_days: int = 3
    max_consecutive_days: int = 3            # then a rest day is forced
    available_weekdays: list[int] = field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])  # 0 = Monday
    weekly_target_sets: float = 16.0         # weighted sets per balanced muscle group and week (advanced: 12-20+)
    weekly_max_sets: float = 20.0            # not used by the optimiser any more (more sets than the target are not penalised)
    exercises_per_day: float = 5.5           # average per training day; each day has this rounded down or up
    session_max_sets: float = 11.0           # weighted sets per muscle group in one session (plateau ~11)
    secondary_weight: float = 0.5            # a set counts this much for a secondary muscle
    coverage_weeks: int = 2                  # not used by the optimiser any more
    max_per_week_per_group: int = 2          # how often the same exercise (group) per week
    recovery_hours: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_RECOVERY_HOURS))
    balanced_groups: list[str] = field(default_factory=lambda: list(BALANCED_GROUPS))
    muscle_weights: dict[str, float] = field(default_factory=dict)  # set by the training plan; missing = 1
    max_muscle_groups_per_day: int | None = None  # set by the training plan (focus), None = no limit
    balance_window_weeks: int = 1            # not used by the optimiser any more
    variety: float = 1.5                     # not used by the optimiser any more (no randomness)
    anchor_date: str = "2026-11-30"          # Monday of the first planned week
    seed: int = 7                            # order of equally ranked exercises within a day
    solver_time_limit_s: int = 60

    @property
    def anchor(self) -> date:
        return date.fromisoformat(self.anchor_date)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Settings":
        known = {f.name for f in fields(cls)}
        s = cls(**{k: v for k, v in data.items() if k in known})
        s.recovery_hours = {**DEFAULT_RECOVERY_HOURS, **s.recovery_hours}
        return s

    def fingerprint(self) -> str:
        return hashlib.sha1(json.dumps(self.to_dict(), sort_keys=True).encode()).hexdigest()[:12]


def load_settings(path: Path | str | None = None) -> Settings:
    p = Path(path or data_file("settings.json"))
    if not p.exists():
        return Settings()
    return Settings.from_dict(json.loads(p.read_text(encoding="utf-8")))


def save_settings(settings: Settings, path: Path | str | None = None) -> None:
    Path(path or data_file("settings.json")).write_text(json.dumps(settings.to_dict(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
