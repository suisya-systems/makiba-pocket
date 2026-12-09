"""The ranch, without a device and without makiba. The fixtures are invented."""
import importlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PIL import ImageChops

from pocket.frame import Frame

ROOT = Path(__file__).parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
RECORDED = json.loads((FIXTURES / "state.json").read_text())


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem + "_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def host():
    return load(ROOT / "host" / "state.py")


@pytest.fixture
def status():
    return json.loads((FIXTURES / "status.json").read_text())


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("POCKET_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("POCKET_STATE", str(tmp_path / "state.json"))
    return tmp_path


@pytest.fixture
def wait(data):
    import pocket.wait

    return importlib.reload(pocket.wait)


@pytest.fixture
def ranch(wait):
    return load(ROOT / "apps" / "ranch" / "app.py")


def say(data, **changes):
    (data / "state.json").write_text(json.dumps({**RECORDED, **changes}))


# The host's answer


def test_the_answer_is_words_and_counts_only(host, status):
    said = host.answer(status)
    assert said == RECORDED
    assert "SECRET" not in json.dumps(said)


@pytest.mark.parametrize("name", ["runs", "terminals", "pending", "pull_requests"])
@pytest.mark.parametrize("value", [None, {}, "SECRET"])
def test_another_shape_is_no_answer(host, status, name, value):
    status[name] = value
    with pytest.raises((KeyError, TypeError, ValueError)):
        host.answer(status)
    del status[name]
    with pytest.raises(KeyError):
        host.answer(status)


def makiba(tmp_path, monkeypatch, body):
    program = tmp_path / "makiba"
    program.write_text(f"#!{sys.executable}\nimport sys, time\n{body}\n")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")


def run_state():
    return subprocess.run(
        [sys.executable, str(ROOT / "host" / "state.py")], capture_output=True, text=True
    )


def test_state_prints_the_answer(tmp_path, monkeypatch):
    makiba(tmp_path, monkeypatch, "assert sys.argv[1:] == ['status', '--json']\n"
           f"print(open({str(FIXTURES / 'status.json')!r}).read())")
    done = run_state()
    assert (done.returncode, json.loads(done.stdout)) == (0, RECORDED)


@pytest.mark.parametrize("body", [
    "print('SECRET', file=sys.stderr); sys.exit(1)",
    "print('SECRET')",
    "print('{\"runs\": \"SECRET\"}')",
    "print('[]')",
])
def test_a_failing_makiba_says_nothing_private(tmp_path, monkeypatch, body):
    makiba(tmp_path, monkeypatch, body)
    done = run_state()
    assert (done.returncode, done.stdout) == (1, "")
    assert done.stderr == "state: makiba did not answer\n"


def test_a_makiba_that_never_ends_is_left(host, tmp_path, monkeypatch, capsys):
    makiba(tmp_path, monkeypatch, "time.sleep(600)")
    waits = host.state
    monkeypatch.setattr(host, "state", lambda: waits(timeout=0.2))
    with pytest.raises(SystemExit) as end:
        host.main()
    assert end.value.code == "state: makiba did not answer"
    assert capsys.readouterr().out == ""


# Reading it on the device


def test_read_gives_the_answer_and_its_age(wait, data):
    assert wait.read() == (None, None)
    say(data, version=1, tasks=["work", "SECRET", 3, []])
    answer, age = wait.read()
    assert answer == {"waiting": 3, "landed": 2, "tasks": ["work", "rest", "rest", "rest"]}
    assert 0 <= age < 60
    os.utime(data / "state.json", (time.time() - 600,) * 2)
    assert wait.read()[1] >= 600
    os.utime(data / "state.json", (time.time() + 600,) * 2)
    assert wait.read()[1] == 0


@pytest.mark.parametrize("text", [
    "", "[]", "3", '{"version": 1}',
    '{"waiting": 1, "landed": 1, "tasks": "work"}',
    '{"waiting": true, "landed": 1, "tasks": []}',
    '{"waiting": -1, "landed": 1, "tasks": []}',
    '{"waiting": 1, "landed": null, "tasks": []}',
])
def test_a_malformed_answer_is_none(wait, data, text):
    (data / "state.json").write_text(text)
    assert wait.read() == (None, None)


def test_a_landing_is_told_once_and_over_a_restart(wait):
    told = [wait.landing(count) for count in (5, 5, 6, 6, 3, 3, 4)]
    assert told == [False, False, True, False, False, False, True]
    importlib.reload(wait)
    assert [wait.landing(count) for count in (4, 5, 5)] == [False, True, False]


def test_a_landing_is_told_without_a_usable_folder(wait, data):
    (data / "data").write_text("a file")
    assert [wait.landing(count) for count in (1, 2, 2)] == [False, True, False]


# The scene


def see(ranch, *words, waiting=0, age=0, since=0, party=None, now=10):
    answer = {"waiting": waiting, "landed": 0, "tasks": list(words)}
    return ranch.scene(answer, age, [since] * len(words), party, now)


def poses(seen):
    return [one["pose"] for one in seen["sheep"]]


def test_each_word_has_its_pose(ranch):
    seen = see(ranch, "work", "wait", "rest", waiting=1)
    assert poses(seen) == ["graze", "call", "rest"]
    assert seen["counts"] == (1, 1)
    assert not seen["bell"] and seen["party"] is None and not seen["note"]


def test_a_sheep_runs_up_when_it_waits(ranch):
    start, half, there = (see(ranch, "wait", "work", waiting=1, since=10, now=now)
                          for now in (10, 11, 12))
    assert [poses(seen)[0] for seen in (start, half, there)] == ["run", "run", "call"]
    feet = [seen["sheep"][0]["y"] for seen in (start, half, there)]
    assert feet == sorted(set(feet))
    assert there["sheep"][0]["scale"] > start["sheep"][0]["scale"]


def test_a_bell_rings_when_no_sheep_is_the_one_that_calls(ranch):
    assert see(ranch, "work", waiting=1)["bell"]
    assert see(ranch, waiting=1)["bell"]
    assert not see(ranch, "work")["bell"]


def test_the_celebration_begins_and_ends(ranch):
    assert poses(see(ranch, "work", "wait", "rest", party=10, now=10)) == ["jump"] * 3
    assert see(ranch, party=10, now=14)["party"] == 4
    assert see(ranch, "work", party=10, now=15)["party"] is None


def test_an_old_answer_never_looks_like_work(ranch):
    seen = see(ranch, "work", "wait", waiting=2, age=185, party=10)
    assert poses(seen) == ["rest", "rest"]
    assert seen["counts"] is None and not seen["bell"] and seen["party"] is None
    assert "3分" in seen["note"]
    none = ranch.scene(None, None, [], None, 10)
    assert none["sheep"] == [] and none["note"]


def test_too_many_sheep_leave_out_none_that_calls(ranch):
    seen = see(ranch, *["work"] * 20, "wait", waiting=1)
    assert len(seen["sheep"]) == 12 and seen["more"] == 9
    assert poses(seen)[-1] == "call"
    assert len(see(ranch, *["wait"] * 40, waiting=40)["sheep"]) == 12


def test_what_is_seen_is_drawn(ranch):
    drawn = [ranch.draw(seen) for seen in (
        ranch.scene(None, None, [], None, 10),
        see(ranch),
        see(ranch, "work"),
        see(ranch, "rest"),
        see(ranch, "wait", waiting=1),
        see(ranch, "wait", waiting=1, since=9),
        see(ranch, "work", waiting=1),
        see(ranch, "work", age=100),
        see(ranch, "work", party=9),
        see(ranch, *["wait"] * 40, waiting=40),
    )]
    assert all(image.size == (320, 170) for image in drawn)
    assert len({image.tobytes() for image in drawn}) == len(drawn)


# In the frame


def test_the_ranch_runs_from_a_recorded_answer(wait, data, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(time, "monotonic", lambda: clock[0])
    frame = Frame()

    def open_ranch():
        frame.key("escape")
        frame.selected = frame.names().index("ranch")
        frame.key("enter")
        assert frame.name == "ranch"

    open_ranch()
    nothing = frame.image()
    say(data)
    recorded = frame.image()
    assert ImageChops.difference(nothing, recorded).getbbox()
    frame.key("x")
    clock[0] += 2
    assert frame.image().size == (320, 170) and frame.name == "ranch"
    assert frame.app.party is None
    say(data, landed=3)
    frame.image()
    assert frame.app.party == clock[0]
    frame.key("escape")
    say(data, landed=4)
    importlib.reload(wait)  # as after a restart
    open_ranch()
    frame.image()
    assert frame.app.party == clock[0]


def test_an_old_file_celebrates_only_once_it_is_new(wait, data):
    wait.landing(2)
    say(data, landed=3)
    os.utime(data / "state.json", (time.time() - 600,) * 2)
    frame = Frame()
    frame.selected = frame.names().index("ranch")
    frame.key("enter")
    frame.image()
    assert frame.app.party is None
    os.utime(data / "state.json")
    frame.image()
    assert frame.app.party is not None
