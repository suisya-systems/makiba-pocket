"""The main loop of a back end, and what it says to pocket/boot.py.

An installed copy of boot.py goes on speaking this way, so change it with care.
"""
import sys
from pathlib import Path

NOTICES = {"new": "新しい版になりました", "reverted": "新しい版は起動できず、戻しました"}


def serve(frame, show, read_keys, env):
    """Run the frame; returns when a new version waits and nothing is in use.

    show(image) shows it; read_keys() gives the keys pressed, waiting 0.1 s at
    most. env, all of it optional: POCKET_TRIAL, check every app before
    starting; POCKET_NOTICE, "new" or "reverted"; POCKET_READY, a file to make
    once the loop has gone round; POCKET_UPDATE, a file that asks to leave.
    """
    if env.get("POCKET_TRIAL"):
        broken = frame.broken()
        if broken:
            sys.exit(f"apps that do not start: {', '.join(broken)}")
    notice = env.get("POCKET_NOTICE")
    frame.notice, frame.trouble = NOTICES.get(notice, ""), notice == "reverted"
    ready, update = env.get("POCKET_READY"), env.get("POCKET_UPDATE")
    while True:
        show(frame.image())
        for key in read_keys():
            frame.key(key)
        if ready:
            Path(ready).touch()
            ready = None
        if update and frame.name is None and frame.field is None and Path(update).exists():
            return
