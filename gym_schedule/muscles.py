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
from pathlib import Path

DEFAULT_MUSCLE_GROUPS = Path(__file__).resolve().parent.parent / "data" / "muscle_groups.json"

# key -> display name (built-in list; data/muscle_groups.json replaces it when present)
BUILTIN_MUSCLE_GROUPS: dict[str, str] = {
    "chest": "Chest",
    "shoulders": "Shoulders",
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
    "chest", "shoulders", "triceps", "biceps", "upper_back", "lats", "lower_back",
    "core", "obliques", "glutes", "hamstrings", "quads",
]

DEFAULT_RECOVERY_HOURS: dict[str, int] = {
    "chest": 48,
    "shoulders": 48,
    "triceps": 48,
    "biceps": 48,
    "forearms": 24,
    "upper_back": 48,
    "lats": 48,
    "lower_back": 48,
    "core": 24,
    "obliques": 24,
    "hip_flexors": 24,
    "glutes": 72,
    "hamstrings": 72,
    "quads": 72,
    "calves": 24,
    "cardio": 24,
}


# The current muscle groups. Kept as one dict object (updated in place) so every module that imported it
# sees changes made in the app.
MUSCLE_GROUPS: dict[str, str] = dict(BUILTIN_MUSCLE_GROUPS)


def load_muscle_groups(path: Path | str = DEFAULT_MUSCLE_GROUPS) -> dict[str, str]:
    """Read data/muscle_groups.json into MUSCLE_GROUPS (built-in list if the file is missing)."""
    p = Path(path)
    groups = dict(BUILTIN_MUSCLE_GROUPS)
    if p.exists():
        groups = {g["id"]: g["name"] for g in json.loads(p.read_text(encoding="utf-8"))["muscle_groups"]}
    MUSCLE_GROUPS.clear()
    MUSCLE_GROUPS.update(groups)
    return MUSCLE_GROUPS


def save_muscle_groups(groups: dict[str, str], path: Path | str = DEFAULT_MUSCLE_GROUPS) -> None:
    data = {"muscle_groups": [{"id": k, "name": v} for k, v in groups.items()]}
    Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    MUSCLE_GROUPS.clear()
    MUSCLE_GROUPS.update(groups)


def display_name(key: str) -> str:
    return MUSCLE_GROUPS.get(key, key)


load_muscle_groups()
