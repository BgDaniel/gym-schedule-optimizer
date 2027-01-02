import math
from datetime import date, timedelta

import pytest

from gym_schedule import Planner, load_exercises
from gym_schedule.exercise import Exercise


@pytest.fixture(scope="module")
def planner(tmp_path_factory):
    return Planner(plans_dir=tmp_path_factory.mktemp("plans"), today=date(2026, 12, 5))


@pytest.fixture(scope="module")
def days(planner):
    start = planner.settings.anchor
    out = []
    for k in range(3):
        out += planner.week(start + timedelta(days=7 * k)).days
    return out


def test_exercise_list_is_valid():
    ex = load_exercises()
    assert len(ex) >= 20
    assert all((e.reps_min and e.reps_max or e.hold_s) and e.rir for e in ex if e.kind == "main")
    assert {e.kind for e in ex} == {"warmup", "main"}


def test_warmup_shortened_to_plan_length():
    rope = next(e for e in load_exercises() if e.id == "warmup_jump_rope")
    assert rope.fit_to(120).duration_s() <= 120
    assert rope.fit_to(3600) is rope


def test_plan_configs(tmp_path):
    from gym_schedule.plan_config import load_plan_catalog
    cat = load_plan_catalog()
    assert cat.get(None).id == cat.default
    std = cat.get("standard")
    assert std.weight("biceps") > 1 and std.weight("chest") == 1.15 and std.weight("shoulders") == 0.5 and std.weight("side_delts") == 0.5
    from gym_schedule.plan_config import PlanCatalog, PlanConfig, save_plan_catalog
    cfg = tmp_path / "plans.json"
    save_plan_catalog(PlanCatalog("standard", [std, PlanConfig("short", "Short", 45, 5)]), cfg)
    assert load_plan_catalog(cfg).get("short").max_warmup_minutes == 5


def test_unknown_muscle_rejected():
    with pytest.raises(ValueError):
        Exercise("x", "X", ["arms"])


def test_session_length_and_warmup(planner, days):
    s = planner.settings
    for day in days:
        if day.is_training:
            w = planner.exercise(day.warmup)
            assert w.kind == "warmup" and w.duration_s() <= s.max_warmup_minutes * 60


def test_warmups_alternate(days):
    warm = [d.warmup for d in days if d.is_training]
    n = len({e.id for e in load_exercises() if e.kind == "warmup" and e.enabled})
    assert all((a != b) if n > 1 else (a == b) for a, b in zip(warm, warm[1:]))


def test_recovery_and_rest_days(planner, days):
    s = planner.settings
    for i, day in enumerate(days):
        prim = {m for x in day.exercises for m in planner.exercise(x).primary}
        for m in prim:
            k = math.ceil(s.recovery_hours[m] / 24)
            for j in range(i + 1, min(len(days), i + k)):
                later = {mm for x in days[j].exercises for mm in planner.exercise(x).primary}
                assert m not in later, f"{m} on {day.date} and {days[j].date}"
    run = 0
    for day in days:
        run = run + 1 if day.is_training else 0
        assert s.max_consecutive_days >= 7 or run <= s.max_consecutive_days    # 7 = no limit


def test_one_variant_per_day_and_weekly_limit(planner, days):
    for day in days:
        g = [planner.exercise(x).group for x in day.exercises]
        assert len(g) == len(set(g))
    for start in range(0, len(days), 7):
        week = [planner.exercise(x).group for day in days[start:start + 7] for x in day.exercises]
        assert max(week.count(g) for g in week) <= planner.settings.max_per_week_per_group


def test_targets_and_five_exercises(planner, days):
    from gym_schedule.optimizer import capacity
    s, cap = planner.settings, capacity(planner.exercises, planner.settings)
    for start in range(0, len(days), 7):
        week = days[start:start + 7]
        load = {}
        for day in week:
            for m, v in planner.day_load(day).items():
                load[m] = load.get(m, 0.0) + v
        for m in s.balanced_groups:
            target = min(s.weekly_target_sets * s.muscle_weights.get(m, 1.0), cap.get(m, 0.0))
            assert load.get(m, 0.0) >= 0.5 * target, (m, load.get(m), target)   # at least half the target
        n = [len(d.exercises) for d in week if d.is_training]
        assert all(math.floor(s.exercises_per_day) <= k <= math.ceil(s.exercises_per_day) for k in n)
        assert abs(sum(n) / len(n) - s.exercises_per_day) <= 0.5


def test_weeks_vary(days):
    assert [d.exercises for d in days[:7]] != [d.exercises for d in days[7:14]]


def test_rolling_volume_and_capacity(planner):
    from gym_schedule.optimizer import capacity
    start = planner.settings.anchor
    series = planner.rolling_volume(start, start + timedelta(days=20))
    assert series and series[0][0] == start + timedelta(days=6)   # first full 7-day window
    cap = capacity(planner.exercises, planner.settings)
    for _, vol in series:
        for m, v in vol.items():
            if m in planner.settings.balanced_groups:
                assert v <= cap[m] * 2 + 1e-6                        # a window spans at most two weeks


def test_replan_keeps_past_days(tmp_path):
    p = Planner(plans_dir=tmp_path, today=date(2026, 12, 10))           # Thursday
    ws = date(2026, 12, 7)
    before = p.week(ws)
    later = p.week(ws + timedelta(days=7))
    assert later is not None
    after = p.replan(ws)
    assert after.days[:3] == before.days[:3]                             # Mon-Wed unchanged
    assert after.block_start == ws.isoformat()
    assert Planner(plans_dir=tmp_path, today=date(2026, 12, 10)).week(ws) == after   # cached
    with pytest.raises(Exception):
        p.replan(ws - timedelta(days=7))                                 # past week


def test_past_days_kept_when_an_exercise_is_deleted(tmp_path):
    import json
    p = Planner(plans_dir=tmp_path, today=date(2026, 12, 10))           # Thursday
    ws = date(2026, 12, 7)
    before = p.week(ws)
    gone = next(i for d in before.days[:3] for i in d.exercises)          # used on a past day
    raw = [e.to_dict() for e in load_exercises() if e.id != gone]
    path = tmp_path / "exercises.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    after = Planner(exercises_path=path, plans_dir=tmp_path, today=date(2026, 12, 10)).week(ws)
    assert after.days[:3] == before.days[:3]                             # Mon-Wed unchanged


def test_past_days_kept_when_rest_days_change(tmp_path):
    import json
    from gym_schedule.settings import load_settings
    p = Planner(plans_dir=tmp_path, today=date(2026, 12, 10))           # Thursday
    ws = date(2026, 12, 7)
    before = p.week(ws)
    trained = next(k for k, d in enumerate(before.days[:3]) if d.is_training)
    s = load_settings()
    s.available_weekdays = [d for d in range(7) if d != trained]          # a past training day becomes a rest day
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(s.to_dict()), encoding="utf-8")
    after = Planner(settings_path=path, plans_dir=tmp_path, today=date(2026, 12, 10)).week(ws)
    assert after.days[:3] == before.days[:3]


def test_min_per_week(tmp_path):
    import json
    raw = [e.to_dict() for e in load_exercises()]
    for e in raw:
        if e["id"] == "db_chest_fly":
            e["min_per_week"] = 1
    path = tmp_path / "exercises.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    p = Planner(exercises_path=path, plans_dir=tmp_path, today=date(2026, 12, 5))
    for k in range(3):
        week = p.week(p.settings.anchor + timedelta(days=7 * k))
        assert any("db_chest_fly" in d.exercises for d in week.days)


def test_rolling_block(tmp_path):
    p = Planner(plans_dir=tmp_path, today=date(2026, 12, 10))           # Thursday
    ws = date(2026, 12, 7)
    first = p.week(ws)
    nxt = p.week(ws + timedelta(days=7))
    assert first.block_start == nxt.block_start == ws.isoformat()       # one block from the current Monday
    q = Planner(plans_dir=tmp_path, today=date(2026, 12, 14))           # a week later
    assert q.week(ws) == first                                           # past week stays
    rolled = q.week(ws + timedelta(days=7))
    assert rolled.block_start == (ws + timedelta(days=7)).isoformat()   # the block moved on


def test_past_days_kept_when_exercise_deactivated(tmp_path):
    import json
    p = Planner(plans_dir=tmp_path, today=date(2026, 12, 10))           # Thursday
    ws = date(2026, 12, 7)
    before = p.week(ws)
    done = next(x for d in before.days[:3] for x in d.exercises)
    raw = [e.to_dict() for e in load_exercises()]
    for e in raw:
        if e["id"] == done:
            e["enabled"] = False
    path = tmp_path / "exercises.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    after = Planner(exercises_path=path, plans_dir=tmp_path, today=date(2026, 12, 10)).week(ws)
    assert after.days[:3] == before.days[:3]
