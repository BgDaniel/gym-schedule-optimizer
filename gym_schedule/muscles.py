"""Muscle groups, their display names and default recovery times.

Recovery times (hours until the same muscle group may be trained hard again)
------------------------------------------------------------------------------
The literature gives no exact value per muscle; it gives ranges by exercise type:

* After heavy multi-joint lifts (squat, bench press, deadlift) muscle-damage markers and
  strength need 48-72 h to recover; for multi-joint lifts on the same muscles 72 h is
  recommended (Korak et al., IJES 2015; Bartolomei et al. / Belcher et al. on squat, bench,
  deadlift).
* The NSCA position is that the upper-body musculature recovers faster than the lower body.
* Training to failure lengthens recovery by up to 24-48 h (Morán-Navarro et al. 2017,
  PubMed 28965198); without failure, recovery is often complete after 24-48 h.
* Small, endurance-oriented muscles (abdominals, calves, forearms) are commonly trained on
  consecutive days; 24 h is the usual guideline.

Defaults below: 72 h for the large lower-body muscles, 48 h for chest, back, shoulders and
arms, 24 h for core, calves, forearms and hip flexors. All values can be changed in the
settings (data/settings.json or the "Settings" page).

Weekly volume target: 10 sets per muscle group and week, the lower end of the 10-20 set range
the dose-response meta-analyses point to (Schoenfeld, Ogborn & Krieger 2016/2017;
Baz-Valle et al., J Hum Kinet 2022 with 12-20 sets as "moderate").
"""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from pathlib import Path

DEFAULT_MUSCLE_GROUPS = Path(__file__).resolve().parent.parent / "data" / "muscle_groups.json"   # template

# key -> display name (built-in list; data/muscle_groups.json replaces it when present)
BUILTIN_MUSCLE_GROUPS: dict[str, str] = {
    "chest": "Chest",
    "shoulders": "Front shoulders",
    "side_delts": "Side shoulders",
    "triceps": "Triceps",
    "biceps": "Biceps",
    "forearms": "Forearms",
    "upper_back": "Upper back",
    "lats": "Lats",
    "lower_back": "Lower back",
    "core": "Abs (rectus)",
    "obliques": "Obliques",
    "hip_flexors": "Hip flexors",
    "glutes": "Glutes",
    "hamstrings": "Hamstrings",
    "quads": "Quads",
    "calves": "Calves",
    "cardio": "Cardio",
}

# Muscle groups whose weekly volume is balanced.
# Forearms, calves, hip flexors and cardio are only trained as a side effect and not balanced.
BALANCED_GROUPS: list[str] = [
    "chest", "shoulders", "side_delts", "triceps", "biceps", "upper_back", "lats", "lower_back",
    "core", "obliques", "glutes", "hamstrings", "quads",
]

DEFAULT_RECOVERY_HOURS: dict[str, int] = {
    "chest": 48,
    "shoulders": 48,
    "side_delts": 48,
    "triceps": 48,
    "biceps": 48,
    "forearms": 24,
    "upper_back": 48,
    "lats": 48,
    "lower_back": 48,
    "core": 48,
    "obliques": 48,
    "hip_flexors": 24,
    "glutes": 72,
    "hamstrings": 72,
    "quads": 72,
    "calves": 24,
    "cardio": 24,
}


class _CurrentMuscleGroups(Mapping):
    """Read-only view of the muscle groups in the current data folder (data/muscle_groups.json, or the
    logged-in user's copy); re-read when the file changes."""

    def current(self) -> dict[str, str]:
        from gym_schedule.paths import data_file          # late import: paths must not import muscles
        return load_muscle_groups(data_file("muscle_groups.json"))

    def __getitem__(self, key: str) -> str:
        return self.current()[key]

    def __iter__(self) -> Iterator[str]:
        return iter(self.current())

    def __len__(self) -> int:
        return len(self.current())


_CACHE: dict[Path, tuple[float, dict[str, str]]] = {}


def load_muscle_groups(path: Path | str | None = None) -> dict[str, str]:
    """Muscle groups of a file (default: the current data folder); the built-in list if it is missing."""
    if path is None:
        from gym_schedule.paths import data_file
        path = data_file("muscle_groups.json")
    p = Path(path)
    if not p.exists():
        return dict(BUILTIN_MUSCLE_GROUPS)
    mtime = p.stat().st_mtime
    hit = _CACHE.get(p)
    if hit is None or hit[0] != mtime:
        groups = {g["id"]: g["name"] for g in json.loads(p.read_text(encoding="utf-8"))["muscle_groups"]}
        _CACHE[p] = hit = (mtime, groups)
    return dict(hit[1])


def save_muscle_groups(groups: dict[str, str], path: Path | str | None = None) -> None:
    if path is None:
        from gym_schedule.paths import data_file
        path = data_file("muscle_groups.json")
    data = {"muscle_groups": [{"id": k, "name": v} for k, v in groups.items()]}
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _CACHE.pop(Path(path), None)


# The muscle groups of the current data folder (per user in the hosted app).
MUSCLE_GROUPS: Mapping[str, str] = _CurrentMuscleGroups()


def display_name(key: str) -> str:
    return MUSCLE_GROUPS.get(key, key)
