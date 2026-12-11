"""Plan one week without the app and print it - handy for debugging the optimizer.

    python scripts/plan_week.py              # week of today, Standard plan
    python scripts/plan_week.py 2026-12-14   # week containing this date
    python scripts/plan_week.py 2026-12-14 standard

Uses a temporary cache directory, so data/plans/ is not touched.
"""

from __future__ import annotations

import sys
import tempfile
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from gym_schedule.planner import Planner, monday  # noqa: E402


def main() -> None:
    day = date.fromisoformat(sys.argv[1]) if len(sys.argv) > 1 else date.today()
    plan_id = sys.argv[2] if len(sys.argv) > 2 else None
    planner = Planner(plan_id, plans_dir=tempfile.mkdtemp(), today=day)
    week = planner.week(monday(day))
    print(f"{planner.plan.name}: week of {week.week_start} ({week.status})")
    for d in week.days:
        if not d.exercises:
            print(f"  {d.date}  rest day")
            continue
        names = ", ".join(planner.exercise(i).name for i in d.exercises)
        print(f"  {d.date}  {round(d.duration_s / 60)} min + {round(d.warmup_s / 60)} min warm-up ({d.warmup}): {names}")
    print("weighted sets per muscle group:")
    for m in planner.settings.balanced_groups:
        print(f"  {m:11s} {week.volume.get(m, 0.0):5.1f}")


if __name__ == "__main__":
    main()
