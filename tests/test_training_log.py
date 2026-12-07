from datetime import date

from gym_schedule.training_log import TrainingLog


def test_log_workout(tmp_path):
    log = TrainingLog(tmp_path / "log.sqlite")
    d = date(2026, 12, 8)
    wid = log.start_workout(d, "standard")
    assert log.start_workout(d, "standard") == wid            # resumes the open workout
    log.start_exercise(wid, 0, "warmup_jump_rope", "Jump rope", is_warmup=True, planned_s=450)
    assert log.finish_exercise(wid, 0) >= 0
    log.skip_exercise(wid, 1, "goblet_squat", "Goblet squat", planned_s=480)
    log.start_exercise(wid, 2, "db_chest_fly", "Chest fly", weight_kg=12.5, weight_count=2, planned_s=360)
    log.finish_workout(wid)                                     # the unfinished exercise is dropped
    rows = log.entries(wid)
    assert [r["position"] for r in rows] == [0, 1]
    assert rows[0]["duration_s"] is not None and rows[1]["skipped"] == 1
    assert log.open_workout(d) is None and log.workouts_on(d)[0]["finished_at"]
