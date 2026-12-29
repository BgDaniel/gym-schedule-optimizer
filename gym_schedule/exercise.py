"""The Exercise class and the JSON exercise list (data/exercises.json)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path

from gym_schedule.muscles import MUSCLE_GROUPS
from gym_schedule.paths import REPO_DATA, data_file

DEFAULT_EXERCISES = REPO_DATA / "exercises.json"      # the template; the current file: data_file(...)

KINDS = ("warmup", "main")


@dataclass
class Exercise:
    """One exercise as it is done in a session.

    Sets, repetition range and reps in reserve (RIR) are fixed per exercise from the literature
    (docs/EXERCISE_REVIEW.md); the weight is chosen by the athlete so that a set ends inside the
    repetition range with the given reserve. The optimizer only decides on which days an exercise is done.

    Muscle load: every set counts fully for each primary muscle group and with
    ``Settings.secondary_weight`` (default 0.5) for each secondary group.
    Duration of one session slot: sets * set_duration_s + (sets - 1) * rest_s
    (plus the transition time from the settings).
    """

    id: str                          # unique key, e.g. "biceps_curls_db_a"
    name: str                        # as shown in the plan
    primary: list[str]               # main muscle groups (keys of MUSCLE_GROUPS)
    secondary: list[str] = field(default_factory=list)
    sets: int = 3
    reps_min: int | None = None      # repetition range per set (None for timed exercises)
    reps_max: int | None = None
    rir: str = ""                    # reps in reserve at the end of a set, e.g. "1-2" (0 = to failure)
    each_side: bool = False          # reps are per side
    hold_s: int | None = None        # hold time per set for timed exercises (plank)
    weight_kg: float | None = None   # working weight per implement, plates only (bar/handle not counted), None = bodyweight
    weight_count: int = 1            # number of implements, e.g. 2 dumbbells
    equipment: str = "Bodyweight"
    set_duration_s: int = 45         # working time of one set
    rest_s: int = 60                 # rest between two sets
    group: str = ""                  # variants of the same exercise share a group: at most one per day
    kind: str = "main"               # "warmup" or "main"
    enabled: bool = True
    notes: str = ""
    min_per_week: int = 0            # plan at least this often per week (soft, counted per group); 0 = no minimum

    def __post_init__(self) -> None:
        if not self.group:
            self.group = self.id
        unknown = [m for m in self.primary + self.secondary if m not in MUSCLE_GROUPS]
        if unknown:
            raise ValueError(f"{self.id}: unknown muscle group(s) {unknown}; allowed: {list(MUSCLE_GROUPS)}")
        if not self.primary:
            raise ValueError(f"{self.id}: at least one primary muscle group is required")
        if self.kind not in KINDS:
            raise ValueError(f"{self.id}: kind must be one of {KINDS}")
        if self.sets < 1:
            raise ValueError(f"{self.id}: sets must be >= 1")
        if not 0 <= self.min_per_week <= 7:
            raise ValueError(f"{self.id}: min_per_week must be between 0 and 7")
        if self.reps_min and self.reps_max and self.reps_min > self.reps_max:
            raise ValueError(f"{self.id}: reps_min > reps_max")

    # ------------------------------------------------------------------ derived values

    def duration_s(self, transition_s: int = 0) -> int:
        """Time the exercise takes in a session, including rests and the transition."""
        return self.sets * self.set_duration_s + (self.sets - 1) * self.rest_s + transition_s

    def fit_to(self, seconds: int) -> "Exercise":
        """Copy shortened to at most ``seconds`` (fewer sets, or a shorter single set). Used for warm-ups."""
        if self.duration_s() <= seconds:
            return self
        if self.sets > 1:
            sets = max(1, (seconds + self.rest_s) // (self.set_duration_s + self.rest_s))
            if sets > 1 or self.set_duration_s <= seconds:
                return replace(self, sets=int(sets))
        dur = max(1, int(seconds))
        return replace(self, sets=1, set_duration_s=dur, hold_s=dur if self.hold_s else None, rest_s=0)

    def load(self, secondary_weight: float = 0.5) -> dict[str, float]:
        """Weighted sets per muscle group for one execution."""
        out = {m: float(self.sets) for m in self.primary}
        for m in self.secondary:
            out[m] = out.get(m, 0.0) + secondary_weight * self.sets
        return out

    def volume_text(self) -> str:
        if self.hold_s:
            text = f"{self.sets} × {self.hold_s // 60}:{self.hold_s % 60:02d} min" if self.hold_s >= 60 \
                else f"{self.sets} × {self.hold_s} s"
        elif self.reps_min and self.reps_max and self.reps_min != self.reps_max:
            text = f"{self.sets} × {self.reps_min}–{self.reps_max}"
        elif self.reps_max or self.reps_min:
            text = f"{self.sets} × {self.reps_max or self.reps_min}"
        else:
            text = f"{self.sets} sets"
        return text + (" per side" if self.each_side else "")

    def rir_text(self) -> str:
        if not self.rir:
            return "–"
        return "to failure" if self.rir.strip() == "0" else self.rir.replace("-", "–")

    def weight_text(self) -> str:
        if self.weight_kg is None:
            return self.equipment
        w = f"{self.weight_kg:g} kg"
        return f"{self.weight_count} × {w}" if self.weight_count > 1 else w

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "Exercise":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})


def load_exercises(path: Path | str | None = None) -> list[Exercise]:
    raw = json.loads(Path(path or data_file("exercises.json")).read_text(encoding="utf-8"))
    items = raw["exercises"] if isinstance(raw, dict) else raw
    exercises = [Exercise.from_dict(d) for d in items]
    ids = [e.id for e in exercises]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate exercise ids: {sorted(dupes)}")
    return exercises


def save_exercises(exercises: list[Exercise], path: Path | str | None = None) -> None:
    payload = {"exercises": [e.to_dict() for e in exercises]}
    Path(path or data_file("exercises.json")).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
