"""The pocket answers the person's pending decisions (Issue #21).

The PC side runs an installed copy of host/pocket-host, as sshd would, over a
stand-in makiba; the device side runs pocket.answer and the ranch over a stand-in
ssh. Every HOME and PATH is temporary: the real makiba and ssh are never reached.
"""
import importlib
import json
import os
import shutil
import subprocess
import sys
import time
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

import pytest

from pocket import answer, ask, wait, wish
from pocket.frame import Frame, Trouble

ROOT = Path(__file__).parent.parent
SOURCE = ROOT / "host" / "pocket-host"


def question(number, **changes):
    """A pending row as `makiba status --json` gives it (makiba's status_local.rs)."""
    row = {"id": number, "task_id": f"t{number}", "kind": "question", "question": "SECRET",
           "status": "escalated", "created_at": "SECRET", "context": {}, "stop_line": None,
           "range_id": None, "to": None}
    row.update(changes)
    return row


PENDING = [
    question(12),
    question(13, status="open"),
    question(14, kind="merge"),
    question(15, kind="prompt"),
    question(16, range_id=3, stop_line="budget", to="person"),
    question(17, range_id=3),
    question(18, stop_line="budget"),
    question(19),
    question(10**18),
    question("20"),
    "SECRET row",
]
ANSWERABLE = [12, 19]

MAKIBA = f"""#!{sys.executable}
import json, os, sys
home = os.environ["HOME"]
args = [os.fsencode(a).decode("utf-8") for a in sys.argv[1:]]
with open(home + "/calls", "a") as calls:
    calls.write(json.dumps({{"args": args, "runtime": os.environ.get("XDG_RUNTIME_DIR"),
                             "door": os.environ.get("MAKIBA_DOOR")}}) + "\\n")
print("SECRET words of makiba", file=sys.stderr)
if args == ["status", "--json"]:
    if os.path.exists(home + "/status-fails"):
        sys.exit(1)
    with open(home + "/pending.json") as pending:
        said = {{"runs": [], "terminals": [], "pull_requests": [],
                 "pending": json.load(pending)}}
    print(json.dumps(said))
    sys.exit(0)
print("SECRET words of makiba")
if os.path.exists(home + "/answer-fails"):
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
        self.pending(PENDING)

    def stand_in(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "makiba").write_text(MAKIBA)
        (folder / "makiba").chmod(0o755)

    def pending(self, rows):
        (self.home / "pending.json").write_text(json.dumps(rows))

    def run(self, command, **extra):
        env = {"HOME": str(self.home), "PATH": str(self.bin), **extra}
        if command is not None:
            env["SSH_ORIGINAL_COMMAND"] = command
        return subprocess.run(
            [str(self.program)], input=b"", env=env, cwd=self.home, capture_output=True
        )

    def calls(self):
        log = self.home / "calls"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def answers(self):
        return [c["args"] for c in self.calls() if c["args"][:1] == ["answer"]]


@pytest.fixture
def host(tmp_path):
    return Host(tmp_path)


# The PC: what the key may do


@pytest.mark.parametrize(
    "command",
    [
        None, "", "id", "ask x", " ask", "ask\n", "state;id", "state && id", "sh -c ask",
        "internal-sftp", "scp -t /", "ASK", "STATE", "answer", "answer 12", "answer 12 ",
        "answer x yes", "answer -1 yes", "answer +12 yes", "answer 1.2 yes", "answer 0x12 yes",
        "answer 12 maybe", "answer 12 YES", "answer 12 Yes", "answer 12 y", "answer 12 true",
        "answer ١٢ yes", "answer １２ yes", "answer 1234567890123456789 yes",
        "answer 12  yes", " answer 12 yes", "answer  12 yes", "answer 12 yes ",
        "answer 12 yes  note", "answer 12 yes \nid", "answer 12 yes \tid", "answer 12 yes\nid",
        "answer 12 yes;id", "answer 12 yes&&id", "answer 12 yes\n", "answer\t12 yes",
        "Answer 12 yes", "answer 12 no\n", "makiba answer 12 yes", "answer 12 merge",
        "answer 12 approve", "merge approve 14", "range approve 3", "answer 12 yes --yes x",
    ],
)
def test_nothing_but_ask_state_and_answer_is_accepted(host, command):
    if command == "answer 12 yes --yes x":
        # A note, not an option: it is accepted, and goes as one argument.
        result = host.run(command)
        assert result.returncode == 0
        assert host.answers() == [["answer", "12", "yes", "--note=pocket: --yes x"]]
        return
    result = host.run(command)
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == b"pocket-host: only ask, state and answer are accepted\n"
    assert host.calls() == []


@pytest.mark.parametrize("word", ["yes", "no"])
def test_an_answer_runs_makiba_answer_for_that_entry_and_nothing_else(host, word):
    result = host.run(f"answer 12 {word}")
    assert (result.returncode, result.stdout) == (0, b"ok\n")
    assert [c["args"] for c in host.calls()] == [["status", "--json"], ["answer", "12", word]]
    assert b"SECRET" not in result.stdout + result.stderr


@pytest.mark.parametrize(
    "note, sent",
    [
        ("looks good", "pocket: looks good"),
        ("-h", "pocket: -h"),
        ("--typed", "pocket: --typed"),
        ("--decided-by operator", "pocket: --decided-by operator"),
        ("; id", "pocket: ; id"),
        ("$(id) `id` | cat > x & 'q' \"q\" *", "pocket: $(id) `id` | cat > x & 'q' \"q\" *"),
        ("pocket: already", "pocket: pocket: already"),
        ("大きく", "pocket: 大きく"),
        ("a  b ", "pocket: a  b "),
    ],
)
def test_a_note_is_one_argument_that_begins_pocket(host, note, sent):
    result = host.run(f"answer 12 no {note}")
    assert (result.returncode, result.stdout) == (0, b"ok\n")
    assert [c["args"] for c in host.calls()] == [
        ["status", "--json"], ["answer", "12", "no", "--note=" + sent]]


def test_leading_zeros_name_the_same_entry(host):
    assert host.run("answer 0012 yes").returncode == 0
    assert host.answers() == [["answer", "12", "yes"]]


def test_a_note_loses_its_control_characters(host):
    note = "a\x01b\nc\rd\te\x1b[31mf\x7fg\x9bh i j‮k​l"
    assert host.run(f"answer 12 yes {note}").returncode == 0
    assert host.answers() == [["answer", "12", "yes", "--note=pocket: abcde[31mfgh i jkl"]]


def test_a_note_takes_500_characters(host):
    assert host.run("answer 12 yes " + "é" * 500).returncode == 0
    assert host.answers() == [["answer", "12", "yes", "--note=pocket: " + "é" * 500]]


@pytest.mark.parametrize("note", [b"a" * 501, "é".encode() * 501, b"\xff\xfe", b"\x7f\x1b",
                                  b"a" + b"\x01" * 5000])
def test_a_bad_note_is_refused_before_makiba_runs(host, note):
    env = {"HOME": str(host.home), "PATH": str(host.bin)}
    result = subprocess.run(
        [str(host.program)], input=b"", cwd=host.home, capture_output=True,
        env={**{k.encode(): v.encode() for k, v in env.items()},
             b"SSH_ORIGINAL_COMMAND": b"answer 12 yes " + note},
    )
    assert result.returncode == 3
    assert result.stdout == b""
    assert host.calls() == []


@pytest.mark.parametrize("number", [13, 14, 15, 16, 17, 18, 20, 11, 0, 999999999999999999])
def test_only_a_question_put_to_the_person_can_be_answered(host, number):
    """13 is open (still the secretary's), 14 a merge, 15 a prompt, 16 to 18 stops of a
    range, 20 an id makiba gave as text, 11, 0 and the last are no entry."""
    result = host.run(f"answer {number} yes")
    assert result.returncode == 5
    assert result.stdout == b""
    assert b"SECRET" not in result.stderr
    assert [c["args"] for c in host.calls()] == [["status", "--json"]]


def test_a_merge_and_a_range_stop_are_refused_with_a_note_too(host):
    for number in (14, 16):
        assert host.run(f"answer {number} yes approve it").returncode == 5
    assert host.answers() == []


def test_a_makiba_that_does_not_say_what_is_a_range_stop_offers_nothing(host):
    old = [{k: v for k, v in question(12).items() if k not in ("range_id", "stop_line")}]
    host.pending(old)
    assert host.run("answer 12 yes").returncode == 5
    assert host.answers() == []
    assert json.loads(host.run("state").stdout)["asks"] == []


def test_state_offers_the_ids_the_host_takes(host):
    result = host.run("state")
    said = json.loads(result.stdout)
    assert said["asks"] == ANSWERABLE
    assert b"SECRET" not in result.stdout
    for number in said["asks"]:
        assert host.run(f"answer {number} no").returncode == 0
    assert host.answers() == [["answer", str(n), "no"] for n in ANSWERABLE]


def test_a_failing_makiba_answer_is_not_taken_and_says_nothing_private(host):
    (host.home / "answer-fails").touch()
    result = host.run("answer 12 yes fine")
    assert result.returncode == 4
    assert result.stdout == b""
    assert b"7" in result.stderr and b"SECRET" not in result.stderr


def test_a_failing_status_is_not_taken_and_no_answer_runs(host):
    (host.home / "status-fails").touch()
    result = host.run("answer 12 yes")
    assert (result.returncode, result.stdout) == (4, b"")
    assert b"SECRET" not in result.stderr
    assert host.answers() == []


def test_a_makiba_answer_that_never_ends_is_not_taken(host, monkeypatch, capsys):
    loader = SourceFileLoader("pocket_host_answer", str(host.program))
    module = module_from_spec(spec_from_loader("pocket_host_answer", loader))
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    loader.exec_module(module)
    monkeypatch.setenv("HOME", str(host.home))
    monkeypatch.setenv("PATH", str(host.bin))
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", "answer 12 yes")
    monkeypatch.setattr(os, "environb", {b"SSH_ORIGINAL_COMMAND": b"answer 12 yes"})
    run = subprocess.run

    def late(line, *args, **kwargs):
        if list(line[1:2]) == ["answer"]:
            raise subprocess.TimeoutExpired(line, kwargs["timeout"])
        return run(line, *args, **kwargs)

    monkeypatch.setattr(module.subprocess, "run", late)
    with pytest.raises(SystemExit) as end:
        module.main()
    assert end.value.code == 4
    assert capsys.readouterr().out == ""


def test_an_answer_uses_makibas_environment_as_state_does(host):
    host.run("answer 12 yes", XDG_RUNTIME_DIR="/given")
    host.run("answer 12 yes", MAKIBA_DOOR="/door")
    seen = [(c["runtime"], c["door"]) for c in host.calls()]
    assert seen == [("/given", None)] * 2 + [(None, "/door")] * 2


def test_makiba_in_the_users_local_bin_answers(host):
    (host.bin / "makiba").unlink()
    assert host.run("answer 12 yes").returncode == 4
    host.stand_in(host.home / ".local" / "bin")
    assert host.run("answer 12 yes").returncode == 0
    assert host.answers() == [["answer", "12", "yes"]]


# The device: sending an answer

SSH = f"""#!{sys.executable}
import json, os, pathlib, sys, time
home = os.environ["HOME"]
data = os.environ["POCKET_DATA"]
try:
    record = json.loads(pathlib.Path(data, "wish.json").read_bytes())
except OSError:
    record = None
with open(home + "/calls", "a") as calls:
    calls.write(json.dumps([sys.argv[1:], sys.stdin.buffer.read().decode(), record]) + "\\n")
if os.path.exists(home + "/hold"):
    open(home + "/held", "w").close()
    end = time.time() + 30  # only a watchdog
    while not os.path.exists(home + "/go") and time.time() < end:
        time.sleep(0.01)
sys.exit(int(os.environ.get("STAND_IN_EXIT", "0")))
"""


@pytest.fixture
def device(tmp_path, monkeypatch):
    home = tmp_path / "device"
    (home / "bin").mkdir(parents=True)
    (home / "bin" / "ssh").write_text(SSH)
    (home / "bin" / "ssh").chmod(0o755)
    (home / ".config" / "pocket").mkdir(parents=True)
    (home / ask.CONFIG).write_text("Host pocket-pc\n")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(home / "bin"))
    monkeypatch.setenv("POCKET_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("POCKET_STATE", str(tmp_path / "data" / "state.json"))
    monkeypatch.delenv("STAND_IN_EXIT", raising=False)
    restart()
    yield home
    (home / "go").touch()
    answer.wait(30)


def restart():
    """Nothing that the process held is left."""
    importlib.reload(wait)
    importlib.reload(wish)
    importlib.reload(answer)


def sent(home):
    log = home / "calls"
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def remote(home):
    """The command each ssh asked the PC for."""
    return [call[0][-1] for call in sent(home)]


def until(home, name):
    """Wait for the stand-in's mark."""
    end = time.time() + 30  # only a watchdog
    while not (home / name).exists():
        assert time.time() < end, f"no {name}"
        time.sleep(0.01)


def test_an_answer_goes_as_the_command_of_ssh(device):
    assert answer.send(12, True, "looks good") == "PCに届きました"
    assert answer.send(13, False) == "PCに届きました"
    assert answer.send(14, True, "  -h  ") == "PCに届きました"
    assert answer.send(15, False, " \x1b\n ") == "PCに届きました"
    config = str(device / ask.CONFIG)
    head = ["-F", config, "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "pocket-pc"]
    assert [call[0] for call in sent(device)] == [
        head + ["answer 12 yes looks good"], head + ["answer 13 no"], head + ["answer 14 yes -h"],
        head + ["answer 15 no"]]
    assert [call[1] for call in sent(device)] == [""] * 4


def test_every_end_has_its_own_words(device, monkeypatch):
    said = [answer.send(12, True)]
    for code in ("255", "2", "3", "4", "5", "1"):
        monkeypatch.setenv("STAND_IN_EXIT", code)
        said.append(answer.send(12, True))

    def late(*args, **kwargs):
        raise subprocess.TimeoutExpired("ssh", kwargs["timeout"])

    with monkeypatch.context() as patch:
        patch.setattr(subprocess, "run", late)
        said.append(answer.send(12, True))
    (device / ask.CONFIG).unlink()
    said.append(answer.send(12, True))
    assert not isinstance(said[0], Trouble)
    assert all(isinstance(one, Trouble) for one in said[1:])
    assert len(set(said)) == len(said) - 1  # only 4 and 1 are alike: not taken
    assert said[4] == said[6]


@pytest.mark.parametrize("code", ["0", "255", "2", "3", "4", "5"])
def test_it_has_arrived_only_once_the_host_said_so_also_after_a_restart(device, monkeypatch,
                                                                        code):
    monkeypatch.setenv("STAND_IN_EXIT", code)
    answer.send(12, True, "fine")
    assert sent(device)[0][2] == {"text": "こたえ #12 はい: fine", "arrived": False}
    restart()
    assert wish.read() == ("こたえ #12 はい: fine", code == "0")


def test_a_late_word_never_comes_over_a_newer_wish(device):
    (device / "hold").touch()
    assert answer.start(12, True, "fine")
    until(device, "held")
    (device / "hold").unlink()
    assert ask.send("a clock", None) == "送りました"
    assert wish.read() == ("a clock", True)
    (device / "go").touch()
    answer.wait(30)
    assert answer.result() == "PCに届きました"
    assert wish.read() == ("a clock", True)
    restart()
    assert wish.read() == ("a clock", True)


def test_a_newer_answer_takes_its_own_word(device):
    ask.send("a clock", None)
    assert answer.start(12, False)
    answer.wait(30)
    assert wish.read() == ("こたえ #12 いいえ", True)


def test_one_answer_at_a_time(device):
    (device / "hold").touch()
    assert answer.start(12, True)
    until(device, "held")
    assert answer.sending() and answer.result() is None
    assert not answer.start(19, True)
    (device / "go").touch()
    answer.wait(30)
    assert remote(device) == ["answer 12 yes"]
    assert not answer.sending() and answer.result() == "PCに届きました"


# The device: the ranch


def say(device, **state):
    data = Path(os.environ["POCKET_DATA"])
    data.mkdir(parents=True, exist_ok=True)
    said = {"waiting": 2, "landed": 0, "tasks": ["wait", "wait", "work"], **state}
    (data / "state.json").write_text(json.dumps(said))


def open_ranch(frame=None):
    frame = frame or Frame(on_text=ask.send)
    frame.key("escape")
    frame.selected = frame.names().index("ranch")
    frame.key("enter")
    assert frame.name == "ranch"
    return frame


def press(frame, *keys):
    for key in keys:
        frame.key(key)


def hints(monkeypatch, frame):
    """The hint line's pairs of the ranch's image."""
    import pocket.look

    seen = []
    hint = pocket.look.Page.hints

    def note(page, keys, *args, **kwargs):
        seen.append(list(keys))
        return hint(page, keys, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(pocket.look.Page, "hints", note)
        frame.image()
    return seen[0]


def test_the_ranch_answers_the_chosen_entry_with_a_note(device, monkeypatch):
    say(device, asks=[12, 19, 30])
    frame = open_ranch()
    assert ("Enter", "こたえる") in hints(monkeypatch, frame)
    press(frame, "enter", "right", "right", "right", "left", "n", *"  not yet  ", "enter")
    answer.wait(30)
    frame.image()
    assert remote(device) == ["answer 19 no not yet"]
    assert wish.read() == ("こたえ #19 いいえ: not yet", True)


def test_the_ranch_sends_no_note_of_spaces_only(device):
    say(device, asks=[12])
    frame = open_ranch()
    press(frame, "enter", "y", " ", " ", "enter")
    answer.wait(30)
    assert remote(device) == ["answer 12 yes"]


def test_backspace_edits_the_note_and_goes_back(device):
    say(device, asks=[12, 19])
    frame = open_ranch()
    press(frame, "enter", "y", "a", "b", "backspace", "backspace", "backspace", "right", "n",
          "c", "enter")
    answer.wait(30)
    assert remote(device) == ["answer 19 no c"]


def test_without_asks_the_ranch_offers_no_answer(device, monkeypatch):
    # The ranch draws by the clock: it is held, so that both pictures are of one moment.
    monkeypatch.setattr(time, "monotonic", lambda: 100.0)
    monkeypatch.setattr(time, "time", lambda: 0.0)  # and the answer never grows old
    say(device)
    frame = open_ranch()
    before = frame.image().tobytes()
    assert ("Enter", "こたえる") not in hints(monkeypatch, frame)
    press(frame, "enter", "y", "enter")
    assert frame.image().tobytes() == before
    assert sent(device) == []


@pytest.mark.parametrize("asks", [[0], [-3], ["12"], [12.0], [True], "12", None, {"12": 1},
                                  [10**18]])
def test_what_is_not_an_id_is_never_offered(device, asks):
    say(device, asks=asks)
    frame = open_ranch()
    press(frame, "enter", "y", "enter")
    assert wait.asks() == []
    assert sent(device) == []


def test_leaving_the_ranch_while_an_answer_goes_starts_no_second_one(device, monkeypatch):
    say(device, asks=[12, 19])
    (device / "hold").touch()
    frame = open_ranch()
    press(frame, "enter", "y", "enter")
    until(device, "held")
    press(frame, "escape")
    assert frame.name is None
    open_ranch(frame)
    assert hints(monkeypatch, frame) == [("Esc", "もどる")]
    press(frame, "enter", "right", "n", "enter")
    (device / "go").touch()
    answer.wait(30)
    assert remote(device) == ["answer 12 yes"]
    frame.image()
    press(frame, "enter")  # puts the result away
    press(frame, "enter", "right", "n", "enter")
    answer.wait(30)
    assert remote(device) == ["answer 12 yes", "answer 19 no"]


def test_the_ranch_image_is_unchanged_without_asks(device):
    """The sheep, the sky line and the hint line are as before #21."""
    spec = importlib.util.spec_from_file_location("ranch_for_answer", ROOT / "apps/ranch/app.py")
    ranch = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ranch)
    said = {"waiting": 1, "landed": 0, "tasks": ["wait", "work"]}
    seen = ranch.scene(said, 0, [0, 0], None, 10)
    assert ranch.draw(seen, None, None).tobytes() == ranch.draw(seen).tobytes()
