"""Training log: how long each exercise of a workout really took (time between exercises is not counted), stored in SQLite (data/training_log.sqlite).

One row per exercise and workout: the time from "Start" to "Done" covers all sets of the exercise
including the rests between them. The workout itself is a row in ``workouts``; its exercises are in
``exercise_times`` with their position in the day plan.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

from gym_schedule.paths import REPO_DATA, data_file

DEFAULT_LOG = REPO_DATA / "training_log.sqlite"        # local default; the current file: data_file(...)

SCHEMA = """
CREATE TABLE IF NOT EXISTS workouts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         TEXT NOT NULL,             -- training day (ISO date)
    plan_id     TEXT NOT NULL,
    started_at  TEXT NOT NULL,             -- ISO timestamp
    finished_at TEXT
);
CREATE TABLE IF NOT EXISTS exercise_times (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    workout_id    INTEGER NOT NULL REFERENCES workouts(id) ON DELETE CASCADE,
    position      INTEGER NOT NULL,        -- 0 = warm-up (if any), then the exercises in order
    exercise_id   TEXT NOT NULL,
    exercise_name TEXT NOT NULL,
    is_warmup     INTEGER NOT NULL DEFAULT 0,
    sets          INTEGER,
    reps          TEXT,                    -- e.g. "3 × 8–12"
    weight_kg     REAL,                    -- weight used (per implement), NULL = bodyweight
    weight_count  INTEGER,
    planned_s     INTEGER,                 -- planned time incl. rests
    started_at    TEXT,
    finished_at   TEXT,
    duration_s    INTEGER,                 -- finished_at - started_at
    skipped       INTEGER NOT NULL DEFAULT 0,
    UNIQUE (workout_id, position)
);
"""


def _now() -> datetime:
    return datetime.now().replace(microsecond=0)


class TrainingLog:
    def __init__(self, path: Path | str | None = None):
        self.path = Path(path or data_file("training_log.sqlite"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as con:
            con.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        return con

    # ------------------------------------------------------------------ workouts

    def start_workout(self, day: date, plan_id: str) -> int:
        """The open workout of the day, or a new one."""
        open_ = self.open_workout(day)
        if open_:
            return open_["id"]
        with closing(self._conn()) as con, con:
            cur = con.execute("INSERT INTO workouts (day, plan_id, started_at) VALUES (?, ?, ?)",
                              (day.isoformat(), plan_id, _now().isoformat()))
            return int(cur.lastrowid)

    def open_workout(self, day: date) -> dict | None:
        with closing(self._conn()) as con:
            row = con.execute("SELECT * FROM workouts WHERE day = ? AND finished_at IS NULL "
                              "ORDER BY id DESC LIMIT 1", (day.isoformat(),)).fetchone()
        return dict(row) if row else None

    def workout(self, workout_id: int) -> dict | None:
        with closing(self._conn()) as con:
            row = con.execute("SELECT * FROM workouts WHERE id = ?", (workout_id,)).fetchone()
        return dict(row) if row else None

    def finish_workout(self, workout_id: int) -> None:
        with closing(self._conn()) as con, con:
            # an exercise that was started but never finished has no valid time
            con.execute("DELETE FROM exercise_times WHERE workout_id = ? AND finished_at IS NULL AND skipped = 0",
                        (workout_id,))
            con.execute("UPDATE workouts SET finished_at = ? WHERE id = ? AND finished_at IS NULL",
                        (_now().isoformat(), workout_id))

    def delete_workout(self, workout_id: int) -> None:
        with closing(self._conn()) as con, con:
            con.execute("DELETE FROM workouts WHERE id = ?", (workout_id,))

    def workouts_on(self, day: date) -> list[dict]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT * FROM workouts WHERE day = ? ORDER BY id", (day.isoformat(),)).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------ exercises

    def start_exercise(self, workout_id: int, position: int, exercise_id: str, name: str, *,
                       is_warmup: bool = False, sets: int | None = None, reps: str = "",
                       weight_kg: float | None = None, weight_count: int | None = None,
                       planned_s: int | None = None) -> int:
        """Start the clock for one exercise (restarting an exercise replaces its row)."""
        with closing(self._conn()) as con, con:
            con.execute("DELETE FROM exercise_times WHERE workout_id = ? AND position = ?", (workout_id, position))
            cur = con.execute(
                "INSERT INTO exercise_times (workout_id, position, exercise_id, exercise_name, is_warmup, sets, "
                "reps, weight_kg, weight_count, planned_s, started_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (workout_id, position, exercise_id, name, int(is_warmup), sets, reps, weight_kg, weight_count,
                 planned_s, _now().isoformat()))
            return int(cur.lastrowid)

    def finish_exercise(self, workout_id: int, position: int, weight_kg: float | None = None) -> int:
        """Stop the clock; returns the duration in seconds (all sets incl. rests)."""
        end = _now()
        with closing(self._conn()) as con, con:
            row = con.execute("SELECT started_at FROM exercise_times WHERE workout_id = ? AND position = ?",
                              (workout_id, position)).fetchone()
            if row is None or row["started_at"] is None:
                raise ValueError("exercise was not started")
            dur = int((end - datetime.fromisoformat(row["started_at"])).total_seconds())
            con.execute("UPDATE exercise_times SET finished_at = ?, duration_s = ?, "
                        "weight_kg = COALESCE(?, weight_kg) WHERE workout_id = ? AND position = ?",
                        (end.isoformat(), dur, weight_kg, workout_id, position))
        return dur

    def skip_exercise(self, workout_id: int, position: int, exercise_id: str, name: str, *,
                      is_warmup: bool = False, planned_s: int | None = None) -> None:
        with closing(self._conn()) as con, con:
            con.execute("DELETE FROM exercise_times WHERE workout_id = ? AND position = ?", (workout_id, position))
            con.execute("INSERT INTO exercise_times (workout_id, position, exercise_id, exercise_name, is_warmup, "
                        "planned_s, skipped) VALUES (?, ?, ?, ?, ?, ?, 1)",
                        (workout_id, position, exercise_id, name, int(is_warmup), planned_s))

    def entries(self, workout_id: int) -> list[dict]:
        with closing(self._conn()) as con:
            rows = con.execute("SELECT * FROM exercise_times WHERE workout_id = ? ORDER BY position",
                               (workout_id,)).fetchall()
        return [dict(r) for r in rows]


__all__ = ["DEFAULT_LOG", "TrainingLog"]
