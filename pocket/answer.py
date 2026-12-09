"""Answers one of the person's pending entries from the ranch; docs/ask.md says how.

The PC's pocket-host runs `makiba answer` only for a question put to the person,
never for a merge, a prompt or a stop of a range. One answer is sent at a time,
in a thread of its own: the ranch shows it while it goes, also when the ranch was
left and opened again.
"""
import subprocess
import threading
import unicodedata
from pathlib import Path

from pocket import ask, wish
from pocket.frame import Trouble

MOST = 100  # characters of a note typed on the device
LIMIT = 40  # seconds: pocket-host may take 10 to read makiba, then 20 to answer
REMOVED = {"Cc", "Cf", "Cs", "Zl", "Zp"}  # as pocket-host removes them

_lock = threading.Lock()
_thread = None  # the answer in flight, or the last one
_result = None  # what to show of the last one, once it ended


def note_of(text):
    """The note as it is sent: no controls, no spaces at either end; "" is none."""
    text = "".join(c for c in text if unicodedata.category(c) not in REMOVED)
    return text.strip(" ")[:MOST]


def line(number, yes, note):
    """What the ranch shows of the answer in the sky."""
    said = f"こたえ #{number} {'はい' if yes else 'いいえ'}"
    return f"{said}: {note}" if note else said


def send(number, yes, note=""):
    """Send one answer and wait for it. Returns what to show."""
    note = note_of(note)
    mark = wish.save(line(number, yes, note), False)  # for the ranch, before ssh
    config = Path.home() / ask.CONFIG
    if not config.is_file():
        return Trouble("未設定です (docs/ask.md)")
    command = f"answer {number} {'yes' if yes else 'no'}"
    if note:
        command += f" {note}"
    try:
        status = subprocess.run(
            ask.command(config, command),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            timeout=LIMIT,
        ).returncode
    except subprocess.TimeoutExpired:
        return Trouble("返事がありません。届いたかは不明です")
    except OSError:
        return Trouble("送れませんでした")
    if status == 0:
        wish.save(line(number, yes, note), True, after=mark)  # only once makiba took it
        return "PCに届きました"
    # 255 is ssh's own failure; the others are pocket-host's (host/pocket-host).
    answers = {
        255: "PCにつながりません",
        2: "PCが答えを受け付けません",
        3: "メモが送れません",
        5: "もう答えられません",
    }
    return Trouble(answers.get(status, "PCで受け取れませんでした"))


def start(number, yes, note=""):
    """Send in a thread. False when an answer is already in flight: nothing is sent."""
    global _thread, _result
    with _lock:
        if _thread is not None and _thread.is_alive():
            return False
        _result = None
        _thread = threading.Thread(target=_send, args=(number, yes, note), daemon=True)
        _thread.start()
        return True


def _send(number, yes, note):
    global _result
    try:
        said = send(number, yes, note)
    except Exception:
        said = Trouble("送れませんでした")
    with _lock:
        _result = said


def sending():
    """Whether an answer is in flight."""
    return _thread is not None and _thread.is_alive()


def result():
    """What to show of the last answer once it ended; None while none ended."""
    return None if sending() else _result


def forget():
    """The result has been seen."""
    global _result
    with _lock:
        if not sending():
            _result = None


def wait(timeout=None):
    """For tests and for a clean end: wait for the answer in flight."""
    thread = _thread
    if thread is not None:
        thread.join(timeout)
