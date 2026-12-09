"""The last line sent from the device, and whether the PC acknowledged it.

It is wish.json in the data folder of pocket.wait. pocket.ask and pocket.answer
write it, from two threads, and the ranch reads it. A record is on the disk before
save returns, so that the device may lose its power at any time after that.
"""
import json
import os
import threading
import traceback
from pathlib import Path

from pocket import wait

_held = None  # (path, record) of the last save, should the disk not take it
_synced = set()  # data folders whose levels this process has synced
_lock = threading.Lock()  # one save at a time: they share wish.part
_marks = 0  # the saves of this process; the last one's number


def _path():
    return wait.folder() / "wish.json"


def _sync(folder):
    fd = os.open(folder, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _make(folder):
    """Make the data folder, and sync each folder that holds a new level of it. The
    first time, also those up to the home folder (with POCKET_DATA, its parent):
    pocket.wait may have made a level without a sync."""
    holders = {level.parent for level in (folder, *folder.parents) if not level.exists()}
    folder.mkdir(parents=True, exist_ok=True)
    if folder not in _synced:
        top = folder.parent if os.environ.get("POCKET_DATA") else Path.home()
        for level in (folder, *folder.parents):
            if level == top:
                break
            holders.add(level.parent)
    for holder in sorted(holders, key=lambda path: len(path.parts)):  # the top first
        _sync(holder)
    _synced.add(folder)


def save(text, arrived, after=None):
    """Keep the line, and return its mark. With after, the mark of an earlier save,
    nothing is written unless that save is still the last one: a send's word must
    not come over a newer line. It never raises for a disk that fails: the send
    goes on."""
    global _marks
    with _lock:
        if after is not None and after != _marks:
            return None
        _marks += 1
        _write(text, arrived)
        return _marks


def _write(text, arrived):
    global _held
    record = {"text": text, "arrived": arrived}
    path = _path()
    part = path.with_suffix(".part")
    _held = path, record
    try:
        _make(path.parent)
        with open(part, "w") as file:
            json.dump(record, file)
            file.flush()
            os.fsync(file.fileno())
        os.replace(part, path)
    except OSError:
        traceback.print_exc()
        _forget(part, path)
        return
    try:
        _sync(path.parent)
    except OSError:
        traceback.print_exc()  # the new record is right; it may not outlast a power cut


def _forget(*paths):
    """Remove what is there, so that an older line does not come back."""
    for path in paths:
        try:
            path.unlink()
        except OSError:
            pass
    try:
        _sync(paths[0].parent)
    except OSError:
        pass


def read():
    """(text, arrived) of the last line, or None."""
    path = _path()
    try:
        record = _held[1] if _held and _held[0] == path else json.loads(path.read_bytes())
        text, arrived = record["text"], record["arrived"]
    except (OSError, KeyError, TypeError, ValueError, RecursionError):
        return None
    if isinstance(text, str) and text and type(arrived) is bool:
        return text, arrived
    return None
