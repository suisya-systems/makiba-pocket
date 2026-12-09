"""The ranch is live: the device asks the PC for `state` while the ranch is open.

The stand-in ssh runs a copy of pocket-host and state.py installed side by side,
as sshd would, over a stand-in makiba. Every HOME and PATH is temporary, so the
real ssh and makiba are never reached.
"""
import importlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

import pocket.wait
from pocket import device, live
from pocket.frame import Frame

HOST = Path(__file__).parent.parent / "host"

SSH = f"""#!{sys.executable}
import json, os, subprocess, sys, time
home = os.environ["HOME"]
with open(home + "/calls", "a") as calls:
    calls.write(json.dumps([sys.argv[1:], sys.stdin.read()]) + "\\n")
if os.path.exists(home + "/instead"):
    with open(home + "/instead") as instead:
        said, status = json.load(instead)
    sys.stdout.write(said)
    sys.exit(status)
if os.path.exists(home + "/hold"):
    open(home + "/held", "w").close()
    end = time.time() + 30  # only a watchdog
    while not os.path.exists(home + "/go") and time.time() < end:
        time.sleep(0.01)
pc = os.environ["PC"]
env = {{"HOME": pc + "/home", "PATH": pc + "/bin", "SSH_ORIGINAL_COMMAND": sys.argv[-1]}}
sys.exit(subprocess.run([pc + "/installed/pocket-host"], env=env).returncode)
"""

MAKIBA = f"""#!{sys.executable}
import os, sys
home = os.environ["HOME"]
with open(home + "/seen", "w") as seen:
    seen.write(os.environ.get("MAKIBA_DOOR") or os.environ.get("XDG_RUNTIME_DIR") or "")
if sys.argv[1:3] == ["send", "secretary"]:
    sys.exit(0)
if sys.argv[1:] != ["status", "--json"] or os.path.exists(home + "/fail"):
    print("SECRET")
    print("SECRET", file=sys.stderr)
    sys.exit(1)
with open(home + "/status.json") as status:
    print(status.read())
"""


def program(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    path.chmod(0o755)


class World:
    def __init__(self, root):
        self.home = root / "device"
        self.pc = root / "pc"
        self.state = root / "data" / "state.json"
        self.config = self.home / ".config" / "pocket" / "ssh_config"
        self.config.parent.mkdir(parents=True)
        self.config.write_text("Host pocket-pc\n")
        program(self.home / "bin" / "ssh", SSH)
        program(self.pc / "bin" / "makiba", MAKIBA)
        (self.pc / "home").mkdir()
        (self.pc / "installed").mkdir()
        for name in ("pocket-host", "state.py"):
            shutil.copy(HOST / name, self.pc / "installed" / name)
        self.status("work")

    def status(self, *words):
        """What makiba says: one running task for each word."""
        said = {"runs": [], "terminals": [], "pending": [], "pull_requests": []}
        for number, word in enumerate(words):
            task = f"t{number}"
            said["runs"].append({"task_id": task, "status": "in_use"})
            if word == "work":
                said["terminals"].append({"name": f"w-{task}", "state": "working"})
            if word == "wait":
                said["pending"].append({"task_id": task, "status": "escalated"})
        (self.pc / "home" / "status.json").write_text(json.dumps(said))

    def instead(self, said="", status=0):
        """The transport says this, and the PC is not reached."""
        (self.home / "instead").write_text(json.dumps([said, status]))

    def calls(self):
        log = self.home / "calls"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def host(self, command, data=b"", **extra):
        env = {"HOME": str(self.pc / "home"), "PATH": str(self.pc / "bin"),
               "SSH_ORIGINAL_COMMAND": command, **extra}
        return subprocess.run(
            [str(self.pc / "installed" / "pocket-host")], input=data, env=env,
            capture_output=True,
        )

    def seen(self):
        return (self.state.read_bytes(), self.state.stat().st_mtime_ns)


@pytest.fixture
def world(tmp_path, monkeypatch):
    world = World(tmp_path)
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("PATH", str(world.home / "bin"))
    monkeypatch.setenv("PC", str(world.pc))
    monkeypatch.setenv("POCKET_DATA", str(world.state.parent))
    monkeypatch.setenv("POCKET_STATE", str(world.state))
    importlib.reload(pocket.wait)
    return world


@pytest.fixture
def clock(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: now[0])
    return now


def open_ranch():
    frame = Frame()
    frame.selected = frame.names().index("ranch")
    frame.key("enter")
    assert frame.name == "ranch"
    return frame


def test_the_open_ranch_follows_the_pc(world, clock):
    frame = open_ranch()
    ranch = sys.modules[type(frame.app).__module__]

    def shown():
        return frame.image().tobytes()

    def drawn():
        answer, age = pocket.wait.read()
        since = [clock[0]] * len(answer["tasks"])
        seen = ranch.scene(answer, age, since, None, clock[0])
        return seen, ranch.draw(seen).tobytes()

    nothing = shown()
    live.fetch()
    assert pocket.wait.read()[0] == {"waiting": 0, "landed": 0, "tasks": ["work"]}
    first = shown()
    assert first != nothing and first == drawn()[1]

    world.status("work", "wait", "rest")
    live.fetch()
    assert pocket.wait.read()[0] == {"waiting": 1, "landed": 0, "tasks": ["work", "wait", "rest"]}
    second = shown()
    assert second != first and second == drawn()[1]

    # Nothing arrives for ten minutes.
    world.instead(status=255)
    os.utime(world.state, (time.time() - 600,) * 2)
    before = world.seen()
    live.fetch()
    assert world.seen() == before
    seen, old = drawn()
    assert seen["counts"] is None and "10分" in seen["note"]
    assert {sheep["pose"] for sheep in seen["sheep"]} == {"rest"}
    assert shown() == old != second

    (world.home / "instead").unlink()
    live.fetch()
    assert shown() == second


def test_state_is_asked_for_as_a_wish_is_sent(world):
    live.fetch()
    argv = ["-F", str(world.config), "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            "pocket-pc", "state"]
    assert world.calls() == [[argv, ""]]


def test_the_file_goes_where_the_ranch_reads_it(world, monkeypatch):
    monkeypatch.delenv("POCKET_STATE")
    monkeypatch.delenv("POCKET_DATA")
    live.fetch()
    assert (world.home / ".local/state/makiba-pocket/state.json").is_file()
    assert pocket.wait.read()[0]["tasks"] == ["work"]


@pytest.mark.parametrize("said, status", [
    ("", 255),
    ("", 4),
    ('{"waiting": 0, "landed": 0, "tasks": []}', 1),
    ("", 0),
    ('{"version": 1}\n', 0),
    ('Welcome!\n{"waiting": 0, "landed": 0, "tasks": []}\n', 0),
    ('{"waiting": 0, "lan', 0),
    ("[]", 0),
])
def test_what_is_no_answer_leaves_the_file_alone(world, said, status):
    world.instead(said, status)
    live.fetch()
    assert not world.state.exists()
    (world.home / "instead").unlink()
    live.fetch()
    world.instead(said, status)
    os.utime(world.state, (time.time() - 600,) * 2)
    before = world.seen()
    live.fetch()
    assert world.seen() == before
    assert [path.name for path in world.state.parent.iterdir()] == ["state.json"]


def test_no_ssh_and_a_late_ssh_are_survived(world, monkeypatch):
    def late(*args, **kwargs):
        raise subprocess.TimeoutExpired("ssh", kwargs["timeout"])

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", late)
        live.fetch()
    (world.home / "bin" / "ssh").unlink()
    live.fetch()
    assert not world.state.exists()


def test_a_folder_that_cannot_be_written_is_survived(world):
    world.state.parent.write_text("a file")
    live.fetch()
    assert world.state.parent.read_text() == "a file"


def test_a_tick_never_waits_and_asks_once_at_a_time(world, clock):
    poller = live.Poller()
    (world.home / "hold").touch()
    poller.tick()
    first = poller.thread
    end = time.time() + 20  # only a watchdog
    while not (world.home / "held").exists():
        assert time.time() < end
        time.sleep(0.01)
    assert first.is_alive()  # the tick came back while ssh is still running
    clock[0] += 1000
    poller.tick()
    assert poller.thread is first
    (world.home / "go").touch()
    first.join(20)
    assert not first.is_alive() and world.state.is_file()
    assert len(world.calls()) == 1

    # The wait is counted from the end of the last one.
    clock[0] += live.EVERY - 1
    poller.tick()
    assert poller.thread is first
    clock[0] += 1
    poller.tick()
    assert poller.thread is not first
    poller.thread.join(20)
    assert len(world.calls()) == 2
    assert 3 * live.EVERY <= 60  # the ranch calls an answer old after 60 seconds


def test_a_tick_without_a_configuration_asks_nothing(world):
    world.config.unlink()
    poller = live.Poller()
    poller.tick()
    assert poller.thread is None and world.calls() == []


def test_the_device_asks_only_while_the_ranch_is_open(world, monkeypatch):
    ticks = []

    class Poller:
        def tick(self):
            ticks.append(None)

    right, enter, escape = 106, 28, 1
    names = Frame().names()
    to_ranch = [right] * names.index("ranch")
    batches = [to_ranch, [], [enter], [], [], [escape], [], [], []]
    counts = []
    read, write = os.pipe()

    class Done(Exception):
        pass

    class Screen:
        def __init__(self, path):
            pass

        def show(self, image):
            counts.append(len(ticks))
            if not batches:
                raise Done
            events = [device.EVENT.pack(0, 0, device.EV_KEY, code, 1) for code in batches.pop(0)]
            os.write(write, b"".join(events))

    for name in ("POCKET_TRIAL", "POCKET_NOTICE", "POCKET_READY", "POCKET_UPDATE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(device, "Screen", Screen)
    monkeypatch.setattr(device, "open_keyboards", lambda: [read])
    monkeypatch.setattr(live, "Poller", Poller)
    try:
        with pytest.raises(Done):
            device.main()
    finally:
        os.close(read)
        os.close(write)
    assert counts[2] == 0  # the home screen
    assert counts[5] > counts[3]  # in the ranch
    assert counts[9] == counts[7]  # home again


def test_a_failing_makiba_says_nothing_private(world):
    (world.pc / "home" / "fail").touch()
    result = world.host("state")
    assert (result.returncode, result.stdout) == (1, b"")
    assert result.stderr == b"state: makiba did not answer\n"


def test_state_finds_makiba_as_ask_does(world):
    shutil.move(world.pc / "bin" / "makiba", world.pc / "makiba")
    assert world.host("state").returncode == 1
    program(world.pc / "home" / ".local" / "bin" / "makiba", MAKIBA)
    result = world.host("state")
    assert json.loads(result.stdout) == {"waiting": 0, "landed": 0, "tasks": ["work"], "asks": []}
    runtime = f"/run/user/{os.getuid()}"
    seen = world.pc / "home" / "seen"
    assert seen.read_text() == (runtime if os.path.isdir(runtime) else "")
    assert world.host("state", MAKIBA_DOOR="/door").returncode == 0
    assert seen.read_text() == "/door"


def test_state_leaves_nothing_beside_the_installed_copy(world):
    assert world.host("state").returncode == 0
    names = sorted(path.name for path in (world.pc / "installed").iterdir())
    assert names == ["pocket-host", "state.py"]


@pytest.mark.parametrize("content", [None, "this is not python ("])
def test_without_state_py_only_state_is_lost(world, content):
    path = world.pc / "installed" / "state.py"
    path.unlink() if content is None else path.write_text(content)
    result = world.host("state")
    assert (result.returncode, result.stdout) == (4, b"")
    assert result.stderr == b"pocket-host: state.py could not be loaded\n"
    result = world.host("ask", b"x")
    assert (result.returncode, result.stdout) == (0, b"ok\n")
