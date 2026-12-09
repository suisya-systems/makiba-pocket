"""What the ranch knows of makiba: the last `state` answer (host/state.py), in a file.

The file is $POCKET_STATE, or state.json in the data folder: $POCKET_DATA, or
~/.local/state/makiba-pocket.
"""
import json
import os
import time
from pathlib import Path

WORDS = ("work", "wait", "rest")
_seen = None  # the last count of landings


def folder():
    return Path(os.environ.get("POCKET_DATA") or Path.home() / ".local/state/makiba-pocket")


def _count(value):
    if type(value) is not int or value < 0:
        raise ValueError("not a count")
    return value


def read():
    """The answer and its age in seconds; (None, None) without a good one."""
    path = Path(os.environ.get("POCKET_STATE") or folder() / "state.json")
    try:
        age = max(0, time.time() - path.stat().st_mtime)
        said = json.loads(path.read_bytes())
        tasks = said["tasks"]
        if not isinstance(tasks, list):
            raise ValueError("tasks is not a list")
        return {
            "waiting": _count(said["waiting"]),
            "landed": _count(said["landed"]),
            "tasks": [word if word in WORDS else "rest" for word in tasks],
        }, age
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return None, None


def landing(count):
    """Whether something landed since the last call. The count outlives a restart:
    the device restarts for the new version just when something has landed."""
    global _seen
    path = folder() / "landed.json"
    if _seen is None:
        try:
            _seen = _count(json.loads(path.read_bytes()))
        except (OSError, ValueError, RecursionError):
            pass
    if count == _seen:
        return False
    new = _seen is not None and count > _seen
    _seen = count
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        part.write_text(json.dumps(count))
        part.replace(path)
    except OSError:
        pass  # it is remembered until the restart
    return new
