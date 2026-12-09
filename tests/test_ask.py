"""The device's side of a wish, with a stand-in for ssh."""
import json
import os
import subprocess
import sys

import pytest

from pocket import ask, device, font
from pocket.frame import Frame

STAND_IN = f"""#!{sys.executable}
import json, os, sys
with open(os.environ["HOME"] + "/calls", "a") as calls:
    calls.write(json.dumps([sys.argv[1:], sys.stdin.buffer.read().decode()]) + "\\n")
sys.exit(int(os.environ.get("STAND_IN_EXIT", "0")))
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "ssh").write_text(STAND_IN)
    (tmp_path / "bin" / "ssh").chmod(0o755)
    (tmp_path / ".config" / "pocket").mkdir(parents=True)
    (tmp_path / ".config" / "pocket" / "ssh_config").write_text("Host pocket-pc\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    return tmp_path


def calls(home):
    log = home / "calls"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_the_wish_goes_on_stdin_with_the_apps_name(home):
    sent = ask.send("make a timer", None)
    assert ask.send("--bigger", "hello") == sent
    config = str(home / ".config" / "pocket" / "ssh_config")
    argv = ["-F", config, "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "pocket-pc", "ask"]
    assert calls(home) == [[argv, "make a timer"], [argv, "[hello] --bigger"]]


def test_every_end_has_its_own_words_that_fit_the_screen(home, monkeypatch):
    answers = [ask.send("x", None)]
    for code in ("255", "3", "4"):
        monkeypatch.setenv("STAND_IN_EXIT", code)
        answers.append(ask.send("x", None))

    def late(*args, **kwargs):
        raise subprocess.TimeoutExpired("ssh", kwargs["timeout"])

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", late)
        answers.append(ask.send("x", None))
    (home / ".config" / "pocket" / "ssh_config").unlink()
    answers.append(ask.send("x", None))
    assert len(set(answers)) == 6
    assert all(font().getlength(answer) <= 312 for answer in answers)
    assert len(calls(home)) == 4


def test_no_ssh_is_not_sent(home):
    (home / "bin" / "ssh").unlink()
    assert ask.send("x", None)
    assert calls(home) == []


def test_the_device_sends_from_home_and_from_an_app(home, monkeypatch):
    tab, enter, h, i, y, o = 15, 28, 35, 23, 21, 24
    # Home: a wish. Then the first app is started, and a wish is typed in it.
    batches = [[tab, h, i, enter], [enter], [tab, y, o, enter]]
    read, write = os.pipe()

    class Done(Exception):
        pass

    class Screen:
        def __init__(self, path):
            pass

        def show(self, image):
            if not batches:
                raise Done
            events = [device.EVENT.pack(0, 0, device.EV_KEY, code, 1) for code in batches.pop(0)]
            os.write(write, b"".join(events))

    monkeypatch.setattr(device, "Screen", Screen)
    monkeypatch.setattr(device, "open_keyboards", lambda: [read])
    try:
        with pytest.raises(Done):
            device.main()
    finally:
        os.close(read)
        os.close(write)
    assert [data for _, data in calls(home)] == ["hi", f"[{Frame().names()[0]}] yo"]
