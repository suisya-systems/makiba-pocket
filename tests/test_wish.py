"""The ranch says what was asked, with a stand-in for ssh."""
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import ImageChops

from pocket import Page, ask, wait, wish
from pocket.frame import Frame

ARRIVED, UNKNOWN = "PCに届いた", "届いた確認なし"
ROOT = Path(__file__).parent.parent

# It notes the record as it is while "ssh" runs.
STAND_IN = f"""#!{sys.executable}
import json, os, pathlib, sys
sys.stdin.buffer.read()
data = os.environ.get("POCKET_DATA") or os.environ["HOME"] + "/.local/state/makiba-pocket"
try:
    seen = json.loads(pathlib.Path(data, "wish.json").read_bytes())
except OSError:
    seen = None
with open(os.environ["HOME"] + "/calls", "a") as calls:
    calls.write(json.dumps(seen) + "\\n")
sys.exit(int(os.environ.get("STAND_IN_EXIT", "0")))
"""


@pytest.fixture
def home(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "ssh").write_text(STAND_IN)
    (tmp_path / "bin" / "ssh").chmod(0o755)
    (home / ".config" / "pocket").mkdir(parents=True)
    (home / ask.CONFIG).write_text("Host pocket-pc\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setenv("POCKET_DATA", str(tmp_path / "data"))
    monkeypatch.delenv("POCKET_STATE", raising=False)
    monkeypatch.delenv("STAND_IN_EXIT", raising=False)
    restart()
    return home


def restart():
    """Nothing that the process held is left."""
    importlib.reload(wait)
    importlib.reload(wish)


def seen_by_ssh(home):
    log = home / "calls"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def type_in(frame, text):
    for key in ["tab", *text, "enter"]:
        frame.key(key)


def open_ranch(frame):
    frame.key("escape")
    frame.selected = frame.names().index("ranch")
    frame.key("enter")
    assert frame.name == "ranch"


def shown(monkeypatch, frame=None):
    """What the ranch writes, as {text: size}, and its image."""
    if frame is None:
        frame = Frame(on_text=ask.send)
        open_ranch(frame)
    said, text = {}, Page.text

    def note(page, xy, words, size=16, *args, **kwargs):
        said[str(words)] = size
        text(page, xy, words, size, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Page, "text", note)
        image = frame.app.image()
    return said, image


def says(monkeypatch, line, word):
    said, _ = shown(monkeypatch)
    assert line in said
    assert [one for one in (ARRIVED, UNKNOWN) if one in said] == [word]


def test_a_typed_line_is_shown_and_has_arrived_once_the_host_said_so(home, monkeypatch):
    said, nothing = shown(monkeypatch)
    assert ARRIVED not in said and UNKNOWN not in said
    frame = Frame(on_text=ask.send)
    type_in(frame, "  make a timer ")
    assert seen_by_ssh(home) == [{"text": "make a timer", "arrived": False}]
    open_ranch(frame)
    said, image = shown(monkeypatch, frame)
    assert "make a timer" in said and ARRIVED in said and UNKNOWN not in said
    assert ImageChops.difference(nothing, image).getbbox()
    # Typed in an app: the app's name is for the PC only.
    type_in(frame, "bigger sheep")
    said, _ = shown(monkeypatch, frame)
    assert "bigger sheep" in said and "make a timer" not in said


@pytest.mark.parametrize("end", ["255", "3", "4", "1", "timeout", "no ssh", "not set up"])
def test_without_the_hosts_word_it_has_not_arrived(home, monkeypatch, end):
    if end == "no ssh":
        monkeypatch.setenv("PATH", str(home))
    elif end == "not set up":
        (home / ask.CONFIG).unlink()
    elif end != "timeout":
        monkeypatch.setenv("STAND_IN_EXIT", end)
    with monkeypatch.context() as patch:
        if end == "timeout":
            def late(*args, **kwargs):
                raise subprocess.TimeoutExpired("ssh", kwargs["timeout"])

            patch.setattr(subprocess, "run", late)
        ask.send("a clock", None)
    says(monkeypatch, "a clock", UNKNOWN)
    restart()
    says(monkeypatch, "a clock", UNKNOWN)


def test_it_is_the_same_after_a_restart(home, monkeypatch):
    ask.send("a clock", None)
    _, before = shown(monkeypatch)
    restart()
    says(monkeypatch, "a clock", ARRIVED)
    _, after = shown(monkeypatch)
    assert before.tobytes() == after.tobytes()


def test_a_line_never_takes_the_word_of_the_one_before(home, monkeypatch):
    ask.send("a clock", None)
    monkeypatch.setenv("STAND_IN_EXIT", "255")
    ask.send("a clock", None)
    assert seen_by_ssh(home)[-1] == {"text": "a clock", "arrived": False}
    restart()
    says(monkeypatch, "a clock", UNKNOWN)


def killed(*args, **kwargs):
    raise KeyboardInterrupt  # nothing catches it, as nothing outlives a kill


def test_a_process_killed_before_the_new_line_is_kept_has_the_old_one(home, monkeypatch):
    ask.send("old", None)
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", killed)
        with pytest.raises(KeyboardInterrupt):
            ask.send("new", None)
    restart()
    says(monkeypatch, "old", ARRIVED)
    assert len(seen_by_ssh(home)) == 1


def test_a_process_killed_while_sending_has_no_word_of_the_host(home, monkeypatch):
    ask.send("old", None)
    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", killed)
        with pytest.raises(KeyboardInterrupt):
            ask.send("new", None)
    restart()
    says(monkeypatch, "new", UNKNOWN)


def test_a_data_folder_that_cannot_be_used_stops_nothing(home, monkeypatch):
    Path(os.environ["POCKET_DATA"]).write_text("a file")
    assert ask.send("a clock", None) == "送りました"
    assert seen_by_ssh(home) == [None]
    says(monkeypatch, "a clock", ARRIVED)


@pytest.mark.parametrize("content", [
    b"", b"\xff", b"[]", b"3", b'{"text": "x"}', b'{"text": "", "arrived": true}',
    b'{"text": 3, "arrived": false}', b'{"text": "x", "arrived": 1}',
    pytest.param(b"[" * 100000, id="too deep"),
])
def test_a_damaged_record_shows_nothing(home, monkeypatch, content):
    _, nothing = shown(monkeypatch)
    data = Path(os.environ["POCKET_DATA"])
    data.mkdir(exist_ok=True)
    (data / "wish.json").write_bytes(content)
    said, image = shown(monkeypatch)
    assert ARRIVED not in said and UNKNOWN not in said
    assert image.tobytes() == nothing.tobytes()


def test_a_long_line_is_cut_and_stays_legible(home, monkeypatch):
    line = "a very long wish " * 20
    ask.send(line.strip(), None)
    said, _ = shown(monkeypatch)
    cut = [words for words in said if words.startswith("a very")]
    assert len(cut) == 1 and cut[0].endswith("…") and line.startswith(cut[0][:-1])
    assert said[cut[0]] >= 13 and said[ARRIVED] >= 13


def test_the_line_stays_in_the_sky(home):
    spec = importlib.util.spec_from_file_location("ranch_for_wish", ROOT / "apps/ranch/app.py")
    ranch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ranch)
    answer = {"waiting": 13, "landed": 0, "tasks": ["wait"] * 3 + ["work"] * 10}
    for seen in (
        ranch.scene(answer, 0, [0] * 13, None, 10),
        ranch.scene(answer, 600, [0] * 13, None, 10),
        ranch.scene({**answer, "tasks": []}, 0, [], None, 10),
    ):
        without = ranch.draw(seen)
        assert ranch.draw(seen, None).tobytes() == without.tobytes()
        drawn = [ranch.draw(seen, (line, arrived))
                 for line, arrived in (("W" * 200, False), ("x", True))]
        for image in drawn:
            left, top, right, bottom = ImageChops.difference(without, image).getbbox()
            # Under the header, over the sheep, left of the bell.
            assert top >= 36 and bottom <= 60 and right <= 280


def test_the_folder_is_the_one_of_the_moment(home, monkeypatch, tmp_path):
    # The modules were imported long before these variables were set.
    monkeypatch.delenv("POCKET_DATA")
    ask.send("a clock", None)
    assert (home / ".local/state/makiba-pocket/wish.json").is_file()
    assert seen_by_ssh(home) == [{"text": "a clock", "arrived": False}]


def watch(monkeypatch):
    """The syncs, the renames and the runs of ssh, in order."""
    events, fsync, replace, run = [], os.fsync, os.replace, subprocess.run

    def synced(fd):
        events.append(("sync", Path(os.readlink(f"/proc/self/fd/{fd}"))))
        fsync(fd)

    def renamed(source, target, **kwargs):
        events.append(("rename", Path(target)))
        replace(source, target, **kwargs)

    def ran(*args, **kwargs):
        events.append(("ssh", None))
        return run(*args, **kwargs)

    monkeypatch.setattr(os, "fsync", synced)
    monkeypatch.setattr(os, "replace", renamed)
    monkeypatch.setattr(subprocess, "run", ran)
    return events


def test_each_record_is_on_the_disk_before_what_follows_it(home, monkeypatch):
    monkeypatch.delenv("POCKET_DATA")
    top = home.resolve()
    data = top / ".local/state/makiba-pocket"
    events = watch(monkeypatch)

    def check(holders):
        ssh = events.index(("ssh", None))
        for record in (events[:ssh], events[ssh + 1:]):
            part, rename, folder = record[-3:]
            assert part[0] == "sync" and part[1].parent == data and part[1] != data
            assert rename == ("rename", data / "wish.json")
            assert folder == ("sync", data)
        # Each folder that holds a level of the path, from the home folder down.
        assert events[:ssh - 3] == [("sync", path) for path in holders]
        assert len(events[ssh + 1:]) == 3
        events.clear()

    holders = [top, top / ".local", top / ".local/state"]
    ask.send("a clock", None)  # none of the levels is there yet
    check(holders)
    ask.send("a clock", None)
    check([])
    restart()
    ask.send("a clock", None)  # another process may have made them without a sync
    check(holders)


def test_a_given_data_folder_is_synced_from_its_parent(home, monkeypatch, tmp_path):
    events = watch(monkeypatch)
    ask.send("a clock", None)
    assert events[0] == ("sync", tmp_path.resolve())
    assert events[1][1].parent == tmp_path.resolve() / "data"


@pytest.mark.parametrize("failing, kept", [
    ("sync of a holder", None),
    ("sync of the file", None),
    ("rename", None),
    ("sync of the folder", ("new", False)),
])
def test_a_failing_disk_stops_nothing_and_keeps_no_old_word(home, monkeypatch, failing, kept):
    ask.send("old", None)
    data = Path(os.environ["POCKET_DATA"]).resolve()
    restart()  # so that the holders are synced again
    fsync = os.fsync

    def broken(fd):
        path = Path(os.readlink(f"/proc/self/fd/{fd}"))
        which = {data.parent: "sync of a holder", data: "sync of the folder"}
        if which.get(path, "sync of the file") == failing:
            raise OSError("broken disk")
        fsync(fd)

    def refused(*args, **kwargs):
        raise OSError("broken disk")

    monkeypatch.setenv("STAND_IN_EXIT", "255")
    with monkeypatch.context() as patch:
        patch.setattr(os, "fsync", broken)
        if failing == "rename":
            patch.setattr(os, "replace", refused)
        assert ask.send("new", None) == "PCにつながりません"
    assert len(seen_by_ssh(home)) == 2
    says(monkeypatch, "new", UNKNOWN)
    restart()
    assert wish.read() == kept
