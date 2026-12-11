import json
from datetime import date

from gym_schedule import Planner, load_exercises
from gym_schedule.paths import REPO_DATA, TEMPLATE_FILES, data_dir, set_resolver, user_data_dir, using_data_dir
from gym_schedule.training_log import TrainingLog


def test_user_folder_created_from_template(tmp_path):
    d = user_data_dir("a1b2-c3/../x", root=tmp_path)
    assert d.parent == tmp_path and ".." not in d.name
    assert all((d / f).exists() for f in TEMPLATE_FILES)
    anchor = date.fromisoformat(json.loads((d / "settings.json").read_text(encoding="utf-8"))["anchor_date"])
    assert anchor.weekday() == 0 and 0 <= (date.today() - anchor).days < 7      # starts this week
    (d / "exercises.json").write_text('{"exercises": []}', encoding="utf-8")
    assert user_data_dir("a1b2-c3/../x", root=tmp_path) == d               # existing data is kept
    assert (d / "exercises.json").read_text(encoding="utf-8") == '{"exercises": []}'


def test_everything_follows_the_data_folder(tmp_path):
    d = user_data_dir("alice", root=tmp_path)
    assert data_dir() == REPO_DATA
    set_resolver(lambda: d)
    try:
        assert data_dir() == d
        assert len(load_exercises()) > 10
        assert Planner().plans_root == d / "plans"
        assert TrainingLog().path == d / "training_log.sqlite"
        with using_data_dir(tmp_path / "other"):
            assert data_dir() == tmp_path / "other"
    finally:
        set_resolver(None)
    assert data_dir() == REPO_DATA
