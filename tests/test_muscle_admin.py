import shutil
from pathlib import Path

import pytest

from gym_schedule import load_exercises, load_settings
from gym_schedule.muscle_admin import delete_muscle_group, save_muscle_group, users_of
from gym_schedule.muscles import MUSCLE_GROUPS, load_muscle_groups
from gym_schedule.plan_config import load_plan_catalog

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture
def files(tmp_path):
    paths = {}
    for name, key in [("muscle_groups.json", "groups_path"), ("settings.json", "settings_path"),
                      ("exercises.json", "exercises_path"), ("training_plans.json", "plans_config_path")]:
        shutil.copy(DATA / name, tmp_path / name)
        paths[key] = tmp_path / name
    yield paths
    load_muscle_groups()          # back to the real list for the other tests


def test_add_rename_and_delete(files):
    g, st_ = files["groups_path"], files["settings_path"]
    key = save_muscle_group(None, "Neck", True, 48, groups_path=g, settings_path=st_)
    assert key == "neck" and MUSCLE_GROUPS["neck"] == "Neck"
    s = load_settings(st_)
    assert "neck" in s.balanced_groups and s.recovery_hours["neck"] == 48

    save_muscle_group("neck", "Neck & traps", False, 24, groups_path=g, settings_path=st_)
    s = load_settings(st_)
    assert MUSCLE_GROUPS["neck"] == "Neck & traps" and "neck" not in s.balanced_groups
    with pytest.raises(ValueError):
        save_muscle_group(None, "Chest", True, 48, groups_path=g, settings_path=st_)    # duplicate name

    delete_muscle_group("neck", **files)
    assert "neck" not in load_muscle_groups(g)


def test_delete_removes_from_exercises_and_plans(files):
    only, other = users_of("forearms", files["exercises_path"])
    assert not only and other
    delete_muscle_group("forearms", **files)
    assert all("forearms" not in e.primary + e.secondary for e in load_exercises(files["exercises_path"]))
    assert all("forearms" not in p.muscle_weights for p in load_plan_catalog(files["plans_config_path"]).plans)


def test_delete_refused_for_only_primary(files):
    only, _ = users_of("chest", files["exercises_path"])
    assert only                                   # e.g. chest press trains only the chest
    with pytest.raises(ValueError, match="only primary"):
        delete_muscle_group("chest", **files)
