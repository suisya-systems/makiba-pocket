"""Keeps the ranch's file new: asks the PC for `state`; docs/ask.md says how to
set it up. The device calls Poller.tick while the ranch is open.
"""
import subprocess
import sys
import threading
import time
from pathlib import Path

from pocket import ask, wait

EVERY = 10  # seconds from the end of one fetch to the next
LIMIT = 30  # seconds that one may take


def fetch():
    """Replace the ranch's file with what the PC says now. A failure leaves the
    file and its age as they are, and is said to the journal."""
    try:
        said = subprocess.run(
            ask.command(Path.home() / ask.CONFIG, "state"),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            timeout=LIMIT,
            check=True,
        ).stdout
        wait.parse(said)  # only what the ranch can read replaces the file
        path = wait.path()
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(path.name + ".part")
        part.write_bytes(said)
        part.replace(path)
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError,
            RecursionError) as why:
        print(f"live: no state from the PC: {why!r}", file=sys.stderr, flush=True)


class Poller:
    def __init__(self):
        self.thread = None  # the last fetch
        self.due = 0  # on time.monotonic

    def tick(self):
        """Start a fetch when one is due. It never waits for one."""
        if self.thread is not None and self.thread.is_alive():
            return
        if time.monotonic() < self.due or not (Path.home() / ask.CONFIG).is_file():
            return
        self.thread = threading.Thread(target=self._fetch, daemon=True)
        self.thread.start()

    def _fetch(self):
        try:
            fetch()
        finally:
            self.due = time.monotonic() + EVERY
