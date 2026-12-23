"""Training plan configurations (data/training_plans.json).

A training plan is a named configuration that is selected in the app. It overrides a few fields of the
global settings (data/settings.json); everything else (recovery times, training days, ...) stays global.

Fields of a plan (more can be added: add a field here and apply it in ``PlanConfig.apply``):
* max_session_minutes  - not used by the optimiser any more (there is no time limit); kept for old files
* max_warmup_minutes   - length of the warm-up; longer warm-ups are shortened to it
* muscle_weights       - relative weight per muscle group: 1 = normal, 2 = double volume,
                         0 = not balanced (only trained as a side effect); missing groups count 1
* max_muscle_groups_per_day - optional focus: at most this many primary muscle groups per day
* min_training_days / max_training_days - training days per week (the rest are rest days)
* weekly_target_sets   - optional: weighted sets per muscle group and week (default: the global setting)
"""

from __future__ import annotations

import dataclasses
import json
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from gym_schedule.muscles import BALANCED_GROUPS
from gym_schedule.paths import REPO_DATA, data_file
from gym_schedule.settings import Settings

DEFAULT_PLANS_CONFIG = REPO_DATA / "training_plans.json"   # the template; the current file: data_file(...)


@dataclass
class PlanConfig:
    id: str
    name: str
    max_session_minutes: int = 75
    max_warmup_minutes: int = 10
    muscle_weights: dict[str, float] = field(default_factory=lambda: {m: 1.0 for m in BALANCED_GROUPS})
    max_muscle_groups_per_day: int | None = None
    min_training_days: int = 5
    max_training_days: int = 5
    description: str = ""
    weekly_target_sets: float | None = None

    def __post_init__(self) -> None:
        if not re.fullmatch(r"[a-z0-9_-]+", self.id):
            raise ValueError(f"plan id '{self.id}': only lower-case letters, digits, '_' and '-'")
        if self.max_session_minutes != 0 and self.max_session_minutes < 10:
            raise ValueError("max_session_minutes must be 0 (no limit) or at least 10")
        if not 0 <= self.max_warmup_minutes <= 60:
            raise ValueError("max_warmup_minutes must be between 0 and 60")
        if not 1 <= self.min_training_days <= self.max_training_days <= 7:
            raise ValueError("training days: 1 <= min <= max <= 7")
        if self.weekly_target_sets is not None and not 1 <= self.weekly_target_sets <= 40:
            raise ValueError("weekly_target_sets must be between 1 and 40")
        if any(w < 0 for w in self.muscle_weights.values()):
            raise ValueError("muscle weights must be >= 0")

    def weight(self, muscle: str) -> float:
        return float(self.muscle_weights.get(muscle, 1.0))

    def apply(self, settings: Settings) -> Settings:
        """Global settings with this plan's fields."""
        return dataclasses.replace(
            settings,
            max_session_minutes=self.max_session_minutes,
            max_warmup_minutes=self.max_warmup_minutes,
            muscle_weights={m: self.weight(m) for m in settings.balanced_groups},
            max_muscle_groups_per_day=self.max_muscle_groups_per_day,
            min_training_days=self.min_training_days,
            max_training_days=self.max_training_days,
            weekly_target_sets=(settings.weekly_target_sets if self.weekly_target_sets is None
                                else float(self.weekly_target_sets)),
        )

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "PlanConfig":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class PlanCatalog:
    default: str
    plans: list[PlanConfig]

    def get(self, plan_id: str | None) -> PlanConfig:
        by_id = {p.id: p for p in self.plans}
        return by_id.get(plan_id or self.default) or by_id.get(self.default) or self.plans[0]

    def ids(self) -> list[str]:
        return [p.id for p in self.plans]


def load_plan_catalog(path: Path | str | None = None) -> PlanCatalog:
    p = Path(path or data_file("training_plans.json"))
    if not p.exists():
        return PlanCatalog("standard", [PlanConfig("standard", "Standard")])
    raw = json.loads(p.read_text(encoding="utf-8"))
    plans = [PlanConfig.from_dict(d) for d in raw["plans"]]
    if not plans:
        raise ValueError("At least one training plan is needed.")
    ids = [x.id for x in plans]
    if len(set(ids)) != len(ids):
        raise ValueError("Plan ids must be unique.")
    default = raw.get("default", ids[0])
    return PlanCatalog(default if default in ids else ids[0], plans)


def save_plan_catalog(catalog: PlanCatalog, path: Path | str | None = None) -> None:
    payload = {"default": catalog.default, "plans": [p.to_dict() for p in catalog.plans]}
    Path(path or data_file("training_plans.json")).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
