"""The device takes main by itself and falls back (Issue #5), tried on a PC.

A local repository stands in for GitHub and a bare clone of it for the device's.
The versions hold this repository's pocket/, with a stand-in for the hardware as
pocket/device.py. Waits are on what boot and the stand-in write; WATCHDOG only
ends a hang.
"""
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from pocket import device
from pocket.frame import Frame

ROOT = Path(__file__).parent.parent
WATCHDOG = 60

STAND_IN = '''
import os
import sys
import time
from pathlib import Path

from pocket.frame import Frame
from pocket.session import serve

SHARED = Path(os.environ["STAND_IN"])


def log(line):
    with open(SHARED / "log", "a", encoding="utf-8") as file:
        file.write(line + "\\n")


def main():
    version = Path("VERSION").read_text()
    frame, shown = Frame(), []
    log(f"start {version} {os.getpid()}")

    def show(image):
        if not shown:
            log(f"shown {version} {frame.notice}")
            shown.append(True)

    def read_keys():
        time.sleep(0.02)
        keys = SHARED / "keys"
        if not keys.exists():
            return []
        pressed = keys.read_text().split()
        keys.unlink()
        log(f"keys {version} {' '.join(pressed)}")
        if "leave" in pressed:
            sys.exit(0)  # as the frame does when the person holds Esc
        if "crash" in pressed:
            sys.exit(1)
        return pressed

    serve(frame, show, read_keys, os.environ)
    log(f"left {version}")


main()
'''

APP = """
from pocket import blank
class App:
    def key(self, key):
        pass
    def image(self):
        return blank()[0]
"""

NEW = "新しい版になりました"
REVERTED = "新しい版は起動できず、戻しました"


def wait(predicate, what):
    end = time.monotonic() + WATCHDOG
    while not predicate():
        if time.monotonic() > end:
            pytest.fail(f"never: {what}")
        time.sleep(0.02)


class World:
    def __init__(self, tmp):
        self.tmp = tmp
        self.hub = tmp / "hub"
        self.clone = tmp / "device.git"
        self.versions = tmp / "versions"
        self.shared = tmp / "shared"
        self.shared.mkdir()
        self.boot = None
        self.env = dict(
            os.environ,
            STAND_IN=str(self.shared),
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_CONFIG_NOSYSTEM="1",
        )
        shutil.copytree(
            ROOT / "pocket", self.hub / "pocket", ignore=shutil.ignore_patterns("__pycache__")
        )
        (self.hub / "pocket" / "device.py").write_text(STAND_IN, encoding="utf-8")
        self.write("apps/one/app.py", APP)
        self.git("init", "-q", "-b", "main")
        self.first = self.commit("v1")
        self.git("clone", "-q", "--bare", str(self.hub), str(self.clone), cwd=tmp)
        installed = tmp / "installed"
        installed.mkdir()
        self.script = installed / "boot.py"

    def git(self, *args, cwd=None):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
            cwd=cwd or self.hub, env=self.env, check=True, capture_output=True, text=True,
        ).stdout.strip()

    def write(self, name, text):
        path = self.hub / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def commit(self, version, files={}):
        for name, text in {"VERSION": version, **files}.items():
            self.write(name, text)
        self.git("add", ".")
        self.git("commit", "-q", "-m", version)
        return self.git("rev-parse", "HEAD")

    def start(self, limit=WATCHDOG):
        # The installed copy: what a person puts outside the repository.
        shutil.copy(ROOT / "pocket" / "boot.py", self.script)
        with open(self.tmp / "boot.log", "a") as out:
            self.boot = subprocess.Popen(
                [sys.executable, str(self.script), str(self.clone), str(self.versions),
                 "--every", "0.2", "--limit", str(limit), "--retry", "0.1"],
                env=self.env, stdout=out, stderr=out, start_new_session=True,
            )

    def stop(self):
        if self.boot is None:
            return
        self.boot.terminate()
        try:
            self.boot.wait(WATCHDOG)
        except subprocess.TimeoutExpired:
            pytest.fail("boot did not stop:\n" + (self.tmp / "boot.log").read_text()[-3000:])
        finally:
            try:
                os.killpg(self.boot.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            self.boot = None

    def lines(self, start=""):
        try:
            text = (self.shared / "log").read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        return [line for line in text.splitlines() if line.startswith(start)]

    def said(self, text):
        return (self.tmp / "boot.log").read_text(errors="replace").count(text)

    def record(self, name):
        try:
            return (self.versions / name).read_text().strip()
        except FileNotFoundError:
            return None

    def runs(self, version, times=1):
        wait(lambda: len(self.lines(f"shown {version} ")) >= times, f"{version} shown {times}x")
        return self.lines(f"shown {version} ")[times - 1].split(" ", 2)[2]

    def good(self, sha):
        wait(lambda: self.record("good") == sha, f"good is {sha}")

    def press(self, *keys):
        before = len(self.lines("keys "))
        (self.shared / "keys.tmp").write_text(" ".join(keys))
        (self.shared / "keys.tmp").rename(self.shared / "keys")
        wait(lambda: len(self.lines("keys ")) > before, f"keys {keys} read")

    def asked_to_leave(self):
        return bool(list(self.versions.glob("run/*/update")))


@pytest.fixture
def world(tmp_path):
    world = World(tmp_path)
    yield world
    world.stop()


def up(world):
    world.start()
    assert world.runs("v1") == ""
    world.good(world.first)


def test_a_new_commit_is_taken_and_said(world):
    up(world)
    second = world.commit("v2")
    assert world.runs("v2") == NEW
    world.good(second)
    assert world.lines("left v1")


def test_an_update_waits_for_the_home_screen_and_a_closed_field(world):
    up(world)
    world.press("enter")
    world.commit("v2")
    wait(world.asked_to_leave, "the running version is asked to leave")
    world.press("a")
    world.press("escape", "tab")
    world.press("b")
    assert not world.lines("left ")
    world.press("escape")
    world.runs("v2")


@pytest.mark.parametrize(
    "files",
    [
        {"apps/two/app.py": "class App:\n    def __init__(self): raise ValueError\n"},
        {"apps/two/app.py": "import no_such_module\n"},
        {"pocket/frame.py": "syntax error\n"},
    ],
    ids=["an app", "a missing module", "the frame"],
)
def test_a_version_that_does_not_start_is_left_for_the_last_that_did(world, files):
    up(world)
    broken = world.commit("v2", files)
    assert world.runs("v1", 2) == REVERTED
    assert world.record("bad") == broken
    assert world.record("good") == world.first
    # Across a restart of boot it stays refused.
    world.stop()
    world.start()
    world.runs("v1", 3)
    assert len(world.lines("start v2 ")) <= 1
    # The fix is taken.
    shutil.rmtree(world.hub / "apps" / "two", ignore_errors=True)
    shutil.copy(ROOT / "pocket" / "frame.py", world.hub / "pocket" / "frame.py")
    fixed = world.commit("v3")
    assert world.runs("v3") == NEW
    world.good(fixed)
    wait(lambda: world.record("bad") is None, "the bad record is dropped")


def test_a_version_that_hangs_is_ended_and_left(world):
    world.start(limit=10)
    world.good(world.first)
    hung = world.commit("v2", {"apps/two/app.py": "import time\ntime.sleep(10000)\n"})
    assert world.runs("v1", 2) == REVERTED
    assert world.record("bad") == hung
    pid = int(world.lines("start v2 ")[0].split()[2])
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_a_rewritten_main_is_not_taken(world):
    up(world)
    world.write("VERSION", "rewritten")
    world.git("commit", "-q", "-a", "--amend", "-m", "rewritten")
    wait(lambda: world.said("fetch failed") >= 2, "two refused fetches")
    assert not world.asked_to_leave()
    assert world.git("rev-parse", "main", cwd=world.clone) == world.first


def test_without_the_origin_the_good_version_still_starts(world):
    up(world)
    world.stop()
    shutil.rmtree(world.hub)
    # A power cut in the middle of a fetch leaves a lock.
    (world.clone / "refs" / "heads").mkdir(parents=True, exist_ok=True)
    (world.clone / "refs" / "heads" / "main.lock").write_text("")
    world.start()
    world.runs("v1", 2)
    wait(lambda: world.said("fetch failed"), "a failed fetch")
    assert not (world.clone / "refs" / "heads" / "main.lock").exists()


def test_what_an_earlier_run_left_neither_accepts_nor_ends_a_version(world):
    up(world)
    world.stop()
    for name in ("ready", "update"):
        left = world.versions / "run" / "old"
        left.mkdir(parents=True, exist_ok=True)
        (left / name).write_text("")
    world.start()
    world.runs("v1", 2)
    broken = world.commit("v2", {"apps/two/app.py": "raise ValueError\n"})
    assert world.runs("v1", 3) == REVERTED
    assert (world.record("good"), world.record("bad")) == (world.first, broken)
    world.press("a")
    assert len(world.lines("left v1")) == 1
    assert not (world.versions / "run" / "old").exists()


def test_a_version_that_cannot_be_unpacked_leaves_the_good_one(world):
    tools = world.tmp / "tools"
    tools.mkdir()
    fail = world.shared / "tar-fails"
    (tools / "tar").write_text(
        f'#!/bin/sh\n[ -e "{fail}" ] && exit 2\nexec "{shutil.which("tar")}" "$@"\n'
    )
    (tools / "tar").chmod(0o755)
    world.env["PATH"] = f"{tools}{os.pathsep}{world.env['PATH']}"
    up(world)
    fail.write_text("")
    second = world.commit("v2")
    wait(lambda: world.said("could not unpack") >= 2, "two failures to unpack")
    assert not world.asked_to_leave() and not world.lines("left ")
    world.stop()
    # After a restart too: the good version is there already.
    world.start()
    world.runs("v1", 2)
    assert (world.record("good"), world.record("bad")) == (world.first, None)
    fail.unlink()
    world.runs("v2")
    world.good(second)
    assert not list(world.versions.glob("unpacking-*"))


def test_a_record_that_cannot_be_written_does_not_stop_the_fallback(world):
    up(world)
    # A folder in the way of the new "bad" record: it cannot be written.
    (world.versions / "bad.new").mkdir()
    world.commit("v2", {"apps/two/app.py": "raise ValueError\n"})
    assert world.runs("v1", 2) == REVERTED
    wait(lambda: world.said("could not record") >= 1, "the failed record")
    world.press("a")
    assert world.boot.poll() is None
    assert len(world.lines("start v2 ")) == 1


def test_only_what_boot_made_is_removed(world):
    kept = world.versions / "notes"
    kept.mkdir(parents=True)
    (world.versions / "tmp-files").mkdir()
    (world.versions / "tmp-files" / "mine").write_text("mine")
    up(world)
    world.commit("v2")
    world.runs("v2")
    assert kept.is_dir() and (world.versions / "tmp-files" / "mine").exists()


def test_a_frame_that_ends_on_the_persons_request_ends_boot_too(world):
    up(world)
    world.press("leave")
    wait(lambda: world.boot.poll() is not None, "boot ends")
    assert world.boot.returncode == 0
    assert len(world.lines("start ")) == 1
    assert world.record("bad") is None


def test_a_frame_that_crashes_is_started_again(world):
    up(world)
    world.press("crash")
    world.runs("v1", 2)
    assert world.boot.poll() is None
    assert len(world.lines("start v1 ")) == 2


def test_stopping_boot_ends_the_version_and_blames_nobody(world):
    up(world)
    pid = int(world.lines("start v1 ")[0].split()[2])
    world.stop()
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    assert world.record("bad") is None


# The real entry point, with only the hardware replaced.

ENTER, ESCAPE = 28, 1


def event(code):
    return device.EVENT.pack(0, 0, device.EV_KEY, code, 1)


def entry(monkeypatch, apps, step, **env):
    """device.main() on a pretend screen; step(pass number, image, press) at each pass."""
    read, write = os.pipe()
    images = []

    class Screen:
        def __init__(self, path):
            pass

        def show(self, image):
            images.append(image)
            assert len(images) < 50, "main() never returned"
            step(len(images), image, lambda code: os.write(write, event(code)))

    monkeypatch.setattr(device, "Screen", Screen)
    monkeypatch.setattr(device, "open_keyboards", lambda: [read])
    monkeypatch.setattr(device, "Frame", lambda **given: Frame(apps, **given))
    for name in ("POCKET_READY", "POCKET_UPDATE", "POCKET_TRIAL", "POCKET_NOTICE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, str(value))
    try:
        device.main()
    finally:
        os.close(read)
        os.close(write)
    return images


def test_the_device_says_ready_says_new_and_leaves_when_idle(monkeypatch, tmp_path):
    apps = tmp_path / "apps"
    (apps / "one").mkdir(parents=True)
    (apps / "one" / "app.py").write_text(APP)
    ready, update = tmp_path / "ready", tmp_path / "update"
    seen = {}

    def step(number, image, press):
        if number == 1:
            assert not ready.exists()
            press(ENTER)
        elif number == 2:
            assert ready.exists()
            update.write_text("")
        elif number == 4:
            press(ESCAPE)
        seen[number] = image

    images = entry(
        monkeypatch, apps, step,
        POCKET_READY=ready, POCKET_UPDATE=update, POCKET_NOTICE="new", POCKET_TRIAL="1",
    )
    assert len(images) == 4
    said = Frame(apps)
    said.notice = NEW
    assert images[0].tobytes() == said.image().tobytes()


def test_the_device_on_trial_with_a_broken_app_ends_before_ready(monkeypatch, tmp_path):
    apps = tmp_path / "apps"
    (apps / "one").mkdir(parents=True)
    (apps / "one" / "app.py").write_text("raise ValueError\n")
    ready = tmp_path / "ready"
    with pytest.raises(SystemExit) as end:
        entry(monkeypatch, apps, lambda *a: None, POCKET_READY=ready, POCKET_TRIAL="1")
    assert end.value.code and not ready.exists()
