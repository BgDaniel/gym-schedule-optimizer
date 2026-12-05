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
    assert len(ex) >= 30
    assert {e.kind for e in ex} == {"warmup", "main"}


def test_unknown_muscle_rejected():
    with pytest.raises(ValueError):
        Exercise("x", "X", ["arms"])


def test_session_length_and_warmup(planner, days):
    s = planner.settings
    for day in days:
        assert day.duration_s <= s.max_session_minutes * 60
        if day.is_training:
            w = planner.exercise(day.warmup)
            assert w.kind == "warmup" and w.duration_s() <= s.max_warmup_minutes * 60


def test_warmups_alternate(days):
    warm = [d.warmup for d in days if d.is_training]
    assert all(a != b for a, b in zip(warm, warm[1:]))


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
        assert run <= s.max_consecutive_days


def test_one_variant_per_day_and_all_groups_weekly(planner, days):
    groups = {e.group for e in planner.exercises if e.kind == "main" and e.enabled}
    for w in range(3):
        week = days[7 * w:7 * w + 7]
        seen = set()
        for day in week:
            g = [planner.exercise(x).group for x in day.exercises]
            assert len(g) == len(set(g))
            seen |= set(g)
        assert seen == groups


def test_weeks_vary(days):
    assert [d.exercises for d in days[:7]] != [d.exercises for d in days[7:14]]
