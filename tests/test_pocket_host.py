"""host/pocket-host, run as sshd would run an installed copy of it.

HOME and PATH are temporary, so the real makiba is never reached.
"""
import json
import os
import shutil
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

import pytest

SOURCE = Path(__file__).parent.parent / "host" / "pocket-host"

STAND_IN = f"""#!{sys.executable}
import json, os, sys
args = [os.fsencode(a).decode("utf-8") for a in sys.argv[1:]]
seen = {{"args": args, "runtime": os.environ.get("XDG_RUNTIME_DIR"), "door": os.environ.get("MAKIBA_DOOR")}}
with open(os.environ["HOME"] + "/calls", "a") as calls:
    calls.write(json.dumps(seen) + "\\n")
if args == ["status", "--json"]:
    print(json.dumps({{"runs": [], "terminals": [], "pending": [], "pull_requests": []}}))
    sys.exit(0)
print("private words of makiba")
print("private words of makiba", file=sys.stderr)
if os.path.exists(os.environ["HOME"] + "/fail"):
    sys.exit(7)
"""


class Host:
    def __init__(self, root):
        self.home = root / "home"
        self.bin = root / "bin"
        self.home.mkdir()
        self.bin.mkdir()
        self.program = root / "installed" / "pocket-host"
        self.program.parent.mkdir()
        shutil.copy(SOURCE, self.program)
        shutil.copy(SOURCE.with_name("state.py"), self.program.with_name("state.py"))
        self.stand_in(self.bin)

    def stand_in(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "makiba").write_text(STAND_IN)
        (folder / "makiba").chmod(0o755)

    def run(self, command, data=b"", **extra):
        env = {"HOME": str(self.home), "PATH": str(self.bin), **extra}
        if command is not None:
            env["SSH_ORIGINAL_COMMAND"] = command
        return subprocess.run(
            [str(self.program)], input=data, env=env, cwd=self.home, capture_output=True
        )

    def calls(self):
        log = self.home / "calls"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


@pytest.fixture
def host(tmp_path):
    return Host(tmp_path)


@pytest.mark.parametrize(
    "command",
    [None, "", "id", "ask x", " ask", "ask\n", "state;id", "state && id", "sh -c ask",
     "internal-sftp", "scp -t /", "ASK"],
)
def test_only_ask_and_state_are_accepted(host, command):
    result = host.run(command, b"hello")
    assert result.returncode == 2
    assert result.stdout == b""
    assert host.calls() == []


@pytest.mark.parametrize(
    "text",
    [
        "make a timer",
        "-h",
        "--typed",
        "--file /etc/passwd",
        "pocket: already",
        "$(id); `id` | cat > x & 'q' \"q\" *",
        "[hello] 大きく",
        " ",
    ],
)
def test_ask_sends_one_argument_that_always_begins_pocket(host, text):
    result = host.run("ask", text.encode("utf-8"))
    assert (result.returncode, result.stdout) == (0, b"ok\n")
    assert [c["args"] for c in host.calls()] == [["send", "secretary", "pocket: " + text]]
    assert b"private" not in result.stdout + result.stderr


def test_ask_removes_control_characters(host):
    text = "a\x00b\nc\rd\te\x1b[31mf\x7fg\x9bh i j‮k​l\n"
    assert host.run("ask", text.encode("utf-8")).returncode == 0
    assert host.calls()[0]["args"][2] == "pocket: abcde[31mfghijkl"


def test_ask_takes_500_characters(host):
    assert host.run("ask", ("é" * 500 + "\n").encode("utf-8")).returncode == 0
    assert host.calls()[0]["args"][2] == "pocket: " + "é" * 500


@pytest.mark.parametrize(
    "data", [b"", b"\n\x00\x1b", b"a" * 501, b"a" + b"\n" * 5000, b"\xff\xfe"]
)
def test_ask_refuses_a_bad_text(host, data):
    assert host.run("ask", data).returncode == 3
    assert host.calls() == []


def test_a_failing_makiba_is_said_without_its_words(host):
    (host.home / "fail").touch()
    result = host.run("ask", b"x")
    assert result.returncode == 4
    assert result.stdout == b""
    assert b"7" in result.stderr and b"private" not in result.stderr


def test_makiba_in_the_users_local_bin_is_found(host):
    (host.bin / "makiba").unlink()
    assert host.run("ask", b"x").returncode == 4
    host.stand_in(host.home / ".local" / "bin")
    assert host.run("ask", b"x").returncode == 0
    assert len(host.calls()) == 1


def test_a_given_environment_is_left_alone(host):
    host.run("ask", b"x", XDG_RUNTIME_DIR="/given")
    host.run("ask", b"x", MAKIBA_DOOR="/door")
    assert [(c["runtime"], c["door"]) for c in host.calls()] == [("/given", None), (None, "/door")]


@pytest.mark.parametrize("there", [True, False])
def test_a_missing_runtime_dir_is_filled_when_it_exists(monkeypatch, there):
    loader = SourceFileLoader("pocket_host", str(SOURCE))
    module = module_from_spec(spec_from_loader("pocket_host", loader))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader.exec_module(module)
    monkeypatch.setattr(os.path, "isdir", lambda path: there)
    env = module.makiba_env({"HOME": "/h"})
    assert env.get("XDG_RUNTIME_DIR") == (f"/run/user/{os.getuid()}" if there else None)


def test_state_is_one_line_of_the_answer_of_state_py(host):
    result = host.run("state", b"ignored")
    assert result.returncode == 0
    assert result.stdout.count(b"\n") == 1 and result.stdout.endswith(b"\n")
    assert json.loads(result.stdout) == {"waiting": 0, "landed": 0, "tasks": [], "asks": []}
    assert [c["args"] for c in host.calls()] == [["status", "--json"]]
