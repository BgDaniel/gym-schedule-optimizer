"""Add, change and delete muscle groups, keeping exercises, settings and training plans consistent."""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from gym_schedule.exercise import DEFAULT_EXERCISES, load_exercises, save_exercises
from gym_schedule.muscles import DEFAULT_MUSCLE_GROUPS, MUSCLE_GROUPS, load_muscle_groups, save_muscle_groups
from gym_schedule.plan_config import DEFAULT_PLANS_CONFIG, PlanCatalog, load_plan_catalog, save_plan_catalog
from gym_schedule.settings import DEFAULT_SETTINGS, load_settings, save_settings


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def save_muscle_group(key: str | None, name: str, balanced: bool, recovery_hours: int, *,
                      groups_path: Path | str = DEFAULT_MUSCLE_GROUPS,
                      settings_path: Path | str = DEFAULT_SETTINGS) -> str:
    """Create (key None) or change a muscle group. Returns its key.

    balanced: the weekly volume of the group is balanced towards the target (it then has a target and a
    weight in every training plan). recovery_hours: rest before the group is trained hard again.
    """
    name = name.strip()
    if not name:
        raise ValueError("a name is required")
    if not 0 <= recovery_hours <= 168:
        raise ValueError("recovery must be between 0 and 168 hours")
    groups = dict(load_muscle_groups(groups_path))
    if key is None:
        key = _key(name)
        if not key:
            raise ValueError("the name needs at least one letter or digit")
        base, n = key, 2
        while key in groups:
            key, n = f"{base}_{n}", n + 1
    elif key not in groups:
        raise ValueError(f"unknown muscle group '{key}'")
    if any(v.lower() == name.lower() for k, v in groups.items() if k != key):
        raise ValueError(f"a muscle group named '{name}' already exists")
    groups[key] = name
    save_muscle_groups(groups, groups_path)

    s = load_settings(settings_path)
    if balanced and key not in s.balanced_groups:
        s.balanced_groups.append(key)
    if not balanced and key in s.balanced_groups:
        s.balanced_groups.remove(key)
    s.recovery_hours[key] = int(recovery_hours)
    save_settings(s, settings_path)
    return key


def users_of(key: str, exercises_path: Path | str = DEFAULT_EXERCISES) -> tuple[list[str], list[str]]:
    """Names of the exercises that would lose their only primary muscle, and of the other users."""
    only, other = [], []
    for e in load_exercises(exercises_path):
        if e.primary == [key]:
            only.append(e.name)
        elif key in e.primary or key in e.secondary:
            other.append(e.name)
    return only, other


def delete_muscle_group(key: str, *, groups_path: Path | str = DEFAULT_MUSCLE_GROUPS,
                        settings_path: Path | str = DEFAULT_SETTINGS,
                        exercises_path: Path | str = DEFAULT_EXERCISES,
                        plans_config_path: Path | str = DEFAULT_PLANS_CONFIG) -> None:
    """Delete a muscle group and remove it from exercises, settings and training plans.

    Refused while an exercise has it as its only primary muscle (that exercise would train nothing).
    """
    groups = dict(load_muscle_groups(groups_path))
    if key not in groups:
        raise ValueError(f"unknown muscle group '{key}'")
    if len(groups) == 1:
        raise ValueError("the last muscle group cannot be deleted")
    only, _ = users_of(key, exercises_path)
    if only:
        raise ValueError("it is the only primary muscle of: " + ", ".join(only)
                         + " – change or delete these exercises first")

    exercises = load_exercises(exercises_path)
    changed = [replace(e, primary=[m for m in e.primary if m != key], secondary=[m for m in e.secondary if m != key])
               for e in exercises]
    del groups[key]
    save_muscle_groups(groups, groups_path)       # before saving the exercises, whose check uses MUSCLE_GROUPS
    save_exercises(changed, exercises_path)

    s = load_settings(settings_path)
    s.balanced_groups = [m for m in s.balanced_groups if m != key]
    s.recovery_hours.pop(key, None)
    s.muscle_weights.pop(key, None)
    save_settings(s, settings_path)

    cat = load_plan_catalog(plans_config_path)
    plans = [replace(p, muscle_weights={m: w for m, w in p.muscle_weights.items() if m != key}) for p in cat.plans]
    save_plan_catalog(PlanCatalog(cat.default, plans), plans_config_path)


__all__ = ["MUSCLE_GROUPS", "delete_muscle_group", "save_muscle_group", "users_of"]
