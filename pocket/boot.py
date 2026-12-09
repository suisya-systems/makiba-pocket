"""Take main by itself, and never be left with nothing that starts.

    python3 boot.py REPO VERSIONS

REPO is a bare clone of this repository; VERSIONS is a folder of boot's own. The
device runs a copy of this file kept outside both, so that no commit can break
what recovers from a broken commit: it uses the standard library only and a
person updates it. docs/device.md says how.

What boot and a version (pocket/session.py) say to each other is in the
environment, and an installed copy goes on saying it: change it with care.
"""
import argparse
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RUN = ("-m", "pocket.device")
GIT_LIMIT = 60
NOTICE = "POCKET_NOTICE"
# The only folders boot removes from VERSIONS, whatever else is there.
VERSION = re.compile(r"[0-9a-f]{40}([0-9a-f]{24})?")
PART = "unpacking-"


def say(text):
    print(f"boot: {text}", file=sys.stderr, flush=True)


def sync_folder(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class Boot:
    def __init__(self, repo, versions, every=30, limit=60, retry=2):
        self.repo = Path(repo).resolve()
        self.versions = Path(versions).resolve()
        self.every, self.limit, self.retry = every, limit, retry
        self.child = None
        self.sha = None  # what the child runs
        self.trial = False  # the child has yet to show that it starts
        self.reverted = False
        self.refused = None  # as VERSIONS/bad, should it not be writable
        self.stopping = False
        self.fetching = None  # a git fetch that is going on
        self.fetch_at = self.fetch_end = 0  # when the next one is due, and this one too slow

    def git(self, *args, **options):
        return subprocess.run(
            ["git", "--git-dir", str(self.repo), *args],
            stdin=subprocess.DEVNULL,
            env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
            timeout=GIT_LIMIT,
            **options,
        )

    def fetch(self):
        """Start a fetch when one is due and look at it, never waiting for it: the
        child is watched meanwhile. True when one has just ended.

        Fast-forward only: a refspec with no "+" refuses a rewritten main.
        """
        now = time.monotonic()
        if self.fetching is None:
            if now < self.fetch_at:
                return False
            self.fetch_at, self.fetch_end = now + self.every, now + GIT_LIMIT
            try:
                # Only boot writes this clone: a lock that is here was left behind.
                (self.repo / "refs/heads/main.lock").unlink(missing_ok=True)
                self.fetching = subprocess.Popen(
                    ["git", "--git-dir", str(self.repo), "fetch", "-q", "--no-tags", "origin", "main:main"],
                    stdin=subprocess.DEVNULL,
                    env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
                    start_new_session=True,  # so that its helpers end with it
                )
            except OSError as error:
                say(f"fetch failed ({error})")
                return True
        code = self.fetching.poll()
        if code is None:
            if now < self.fetch_end:
                return False
            self.end_fetch()
            code = "too slow"
        self.fetching = None
        if code:
            say(f"fetch failed ({code})")
        return True

    def end_fetch(self):
        if self.fetching is not None and self.fetching.poll() is None:
            os.killpg(self.fetching.pid, signal.SIGKILL)
            self.fetching.wait()

    def commit(self, name):
        found = self.git("rev-parse", "-q", "--verify", f"{name}^{{commit}}", capture_output=True, text=True)
        return found.stdout.strip() if found.returncode == 0 else None

    def record(self, name):
        """The sha in VERSIONS/good or VERSIONS/bad, or None."""
        try:
            sha = (self.versions / name).read_text().strip()
        except (OSError, UnicodeError):
            return None
        return sha if sha and self.commit(sha) == sha else None

    def write(self, name, sha):
        try:
            temporary = self.versions / f"{name}.new"
            with open(temporary, "w") as file:
                file.write(sha + "\n")
                file.flush()
                os.fsync(file.fileno())
            temporary.replace(self.versions / name)
            sync_folder(self.versions)
        except OSError as error:
            say(f"could not record {sha} as {name} ({error})")
            return False
        return True

    def choose(self):
        """(the commit to run, whether it is on trial)."""
        main, good, bad = self.commit("refs/heads/main"), self.record("good"), self.record("bad")
        if main and main not in (bad, self.refused):
            return main, main != good
        return good or main, False

    def unpack(self, sha):
        """The folder of a commit. One that is there is complete and is not rewritten."""
        folder = self.versions / sha
        if folder.is_dir():
            return folder
        keep = {self.record("good"), self.sha if self.child else None}
        for old in self.versions.iterdir():
            if VERSION.fullmatch(old.name) and old.name not in keep:
                shutil.rmtree(old, ignore_errors=True)
        temporary = Path(tempfile.mkdtemp(prefix=PART, dir=self.versions))
        try:
            with tempfile.TemporaryFile(dir=self.versions) as archive:
                self.git("archive", "--format=tar", sha, stdout=archive, check=True)
                archive.seek(0)
                subprocess.run(["tar", "-x", "-C", str(temporary)], stdin=archive, check=True, timeout=GIT_LIMIT)
            os.sync()
            temporary.rename(folder)
            sync_folder(self.versions)
        finally:
            shutil.rmtree(temporary, ignore_errors=True)
        return folder

    def spawn(self, sha, trial):
        folder = self.unpack(sha)
        # A new folder each time: nothing an earlier run left can speak for this one.
        shutil.rmtree(self.versions / "run", ignore_errors=True)
        (self.versions / "run").mkdir()
        run = Path(tempfile.mkdtemp(dir=self.versions / "run"))
        self.ready, self.update = run / "ready", run / "update"
        env = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            POCKET_READY=str(self.ready),
            POCKET_UPDATE=str(self.update),
        )
        env.pop("POCKET_TRIAL", None)
        env.pop(NOTICE, None)
        good = self.record("good")
        if trial:
            env["POCKET_TRIAL"] = "1"
        if trial and good:
            env[NOTICE] = "new"
        elif self.reverted and sha == good:
            env[NOTICE] = "reverted"
        self.child = subprocess.Popen([sys.executable, *RUN], cwd=folder, env=env)
        self.sha, self.trial, self.reverted = sha, trial, False
        self.deadline = time.monotonic() + self.limit

    def start(self):
        """Start a version; False when none could be."""
        try:
            sha, trial = self.choose()
            good = self.record("good")
        except (OSError, subprocess.SubprocessError) as error:
            say(f"could not read {self.repo} ({error})")
            return False
        if sha is None:
            say(f"{self.repo} has no main")
            return False
        # What cannot be unpacked or run is neither good nor bad: the good one runs meanwhile.
        for sha, trial in [(sha, trial)] + ([(good, False)] if good and good != sha else []):
            try:
                self.spawn(sha, trial)
                return True
            except (OSError, subprocess.SubprocessError) as error:
                say(f"could not unpack or run {sha} ({error})")
        return False

    def accept(self):
        self.trial = False
        self.refused = None
        # "good" first: until it is there, "bad" stays.
        if self.write("good", self.sha):
            (self.versions / "bad").unlink(missing_ok=True)
            sync_folder(self.versions)

    def ask_to_leave(self):
        """Unpack what is new, then ask the running version to end when it is idle."""
        try:
            sha = self.choose()[0]
            if sha and sha != self.sha:
                self.unpack(sha)
                self.update.touch()
        except (OSError, subprocess.SubprocessError) as error:
            say(f"could not unpack the new version ({error})")

    def watch(self):
        """Look at the child once. Returns how long to wait before the next start."""
        code = self.child.poll()
        # Ready is looked at after poll and before the deadline: it counts if it came.
        if self.trial and self.ready.exists():
            self.accept()
            self.ask_to_leave()
        if code is None:
            # A trial has only so long to be ready. Any other start that hangs is
            # ended once something newer waits: it would never see that it is asked.
            late = not self.ready.exists() and time.monotonic() > self.deadline
            if not (late and (self.trial or self.update.exists())):
                return 0
            self.child.kill()
            self.child.wait()
        self.child = None
        if self.trial:
            say(f"{self.sha} did not start")
            self.refused = self.sha
            self.write("bad", self.sha)
            self.reverted = True
            return 0
        say(f"{self.sha} ended ({code})")
        if code == 0 and self.update.exists():
            return 0  # it left to be replaced
        if code == 0:
            # It ended on the person's request (holding Esc on the home screen): boot
            # ends too, so that the launcher takes the screen and the keys back.
            say("ended on request, so boot ends")
            self.stopping = True
        return self.retry

    def run(self):
        new = not self.versions.exists()
        self.versions.mkdir(parents=True, exist_ok=True)
        if new:
            sync_folder(self.versions.parent)
        for left in self.versions.glob(f"{PART}*"):
            shutil.rmtree(left, ignore_errors=True)
        start_at = 0
        try:
            while not self.stopping:
                now = time.monotonic()
                if self.child is None and now >= start_at:
                    if not self.start():
                        start_at = now + self.retry
                if self.child is not None:
                    wait = self.watch()
                    if self.child is None:
                        start_at = time.monotonic() + wait
                        continue
                if self.fetch() and self.child is not None and not self.trial:
                    self.ask_to_leave()
                time.sleep(0.1)
        finally:
            self.end_fetch()
            if self.child is not None:
                self.child.kill()
                self.child.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="a bare clone")
    parser.add_argument("versions", help="a folder for boot")
    parser.add_argument("--every", type=float, default=30, help="seconds between fetches")
    parser.add_argument("--limit", type=float, default=60, help="seconds a new version has to start")
    parser.add_argument("--retry", type=float, default=2, help="seconds before starting again")
    args = parser.parse_args()
    boot = Boot(args.repo, args.versions, args.every, args.limit, args.retry)
    # Only a flag: an exception raised from a handler can be lost, and the stop with it.
    signal.signal(signal.SIGTERM, lambda *_: setattr(boot, "stopping", True))
    boot.run()


if __name__ == "__main__":
    main()
