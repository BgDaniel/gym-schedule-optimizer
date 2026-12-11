import shutil

import pytest

from gym_schedule import load_exercises, load_settings
from gym_schedule.muscle_admin import delete_muscle_group, save_muscle_group, users_of
from gym_schedule.muscles import MUSCLE_GROUPS
from gym_schedule.paths import REPO_DATA, TEMPLATE_FILES, using_data_dir
from gym_schedule.plan_config import load_plan_catalog


@pytest.fixture
def folder(tmp_path):
    for name in TEMPLATE_FILES:
        shutil.copy(REPO_DATA / name, tmp_path / name)
    with using_data_dir(tmp_path):
        yield tmp_path


def test_add_rename_and_delete(folder):
    key = save_muscle_group(None, "Neck", True, 48)
    assert key == "neck" and MUSCLE_GROUPS["neck"] == "Neck"
    s = load_settings()
    assert "neck" in s.balanced_groups and s.recovery_hours["neck"] == 48

    save_muscle_group("neck", "Neck & traps", False, 24)
    assert MUSCLE_GROUPS["neck"] == "Neck & traps" and "neck" not in load_settings().balanced_groups
    with pytest.raises(ValueError):
        save_muscle_group(None, "Chest", True, 48)                   # duplicate name

    delete_muscle_group("neck")
    assert "neck" not in MUSCLE_GROUPS


def test_delete_removes_from_exercises_and_plans(folder):
    only, other = users_of("forearms")
    assert not only and other
    delete_muscle_group("forearms")
    assert all("forearms" not in e.primary + e.secondary for e in load_exercises())
    assert all("forearms" not in p.muscle_weights for p in load_plan_catalog().plans)


def test_delete_refused_for_only_primary(folder):
    only, _ = users_of("chest")
    assert only                                   # e.g. chest press trains only the chest
    with pytest.raises(ValueError, match="only primary"):
        delete_muscle_group("chest")


def test_real_data_untouched(folder):
    assert "neck" not in MUSCLE_GROUPS
