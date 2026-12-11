"""Where the data files live.

Locally everything is in the repository's data/ folder. With user accounts (the hosted app) every user
gets an own folder, data/users/<user id>/ or $GYM_USERS_DIR/<user id>/, that starts as a copy of the
repository's exercise list, settings, training plans and muscle groups.

The current folder is resolved on every access: first a folder set with ``using_data_dir`` (tests,
scripts), then the resolver the app registers (the logged-in user of the Streamlit session), then data/.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, timedelta
from pathlib import Path

REPO_DATA = Path(__file__).resolve().parent.parent / "data"
TEMPLATE_FILES = ("exercises.json", "settings.json", "training_plans.json", "muscle_groups.json")

_override: ContextVar[Path | None] = ContextVar("gym_data_dir", default=None)
_resolver: Callable[[], str | Path | None] | None = None


def set_resolver(resolver: Callable[[], str | Path | None] | None) -> None:
    """Register a function that returns the data folder of the current user (None = data/)."""
    global _resolver
    _resolver = resolver


def data_dir() -> Path:
    if (p := _override.get()) is not None:
        return p
    if _resolver is not None and (r := _resolver()):
        return Path(r)
    return REPO_DATA


def data_file(name: str) -> Path:
    return data_dir() / name


@contextmanager
def using_data_dir(path: str | Path) -> Iterator[Path]:
    token = _override.set(Path(path))
    try:
        yield Path(path)
    finally:
        _override.reset(token)


def users_root() -> Path:
    return Path(os.environ.get("GYM_USERS_DIR") or REPO_DATA / "users")


def user_data_dir(user_id: str, root: str | Path | None = None, template: str | Path = REPO_DATA) -> Path:
    """Folder of one user; created from the template files on the first login."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", user_id.strip())
    if not safe:
        raise ValueError("empty user id")
    folder = Path(root) if root else users_root()
    folder = folder / safe
    if not (folder / "exercises.json").exists():
        folder.mkdir(parents=True, exist_ok=True)
        for name in TEMPLATE_FILES:
            src = Path(template) / name
            if src.exists() and not (folder / name).exists():
                shutil.copy(src, folder / name)
        _start_this_week(folder / "settings.json")
    return folder


def _start_this_week(settings_file: Path) -> None:
    """A new account starts planning in the current week (not at the template's anchor date)."""
    if not settings_file.exists():
        return
    data = json.loads(settings_file.read_text(encoding="utf-8"))
    today = date.today()
    data["anchor_date"] = (today - timedelta(days=today.weekday())).isoformat()
    settings_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


__all__ = ["REPO_DATA", "data_dir", "data_file", "set_resolver", "user_data_dir", "users_root", "using_data_dir"]
