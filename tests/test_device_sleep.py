import os

import pytest

from pocket import device
from pocket.frame import Frame

F12, TAB, ENTER, ESC, RIGHT = 88, 15, 28, 1, 106


@pytest.fixture
def rig(tmp_path):
    folder = tmp_path / "apps" / "one"
    folder.mkdir(parents=True)
    (folder / "app.py").write_text(
        "from PIL import Image\nclass App:\n    def key(self, key): self.last = key\n"
        "    def image(self): return Image.new('RGB', (320, 170))\n",
        encoding="utf-8",
    )
    frame = Frame(apps=tmp_path / "apps")
    lights, given = [], []
    now = [100.0]
    keyboard = device.Keyboard(lambda: now[0], lambda: frame.name is None and frame.field is None, lights.append)
    read, write = os.pipe()

    def press(code, value=1):
        os.write(write, device.EVENT.pack(0, 0, device.EV_KEY, code, value))
        for key in device.read_keys_or_leave([read], keyboard, 0):
            given.append(key)
            frame.key(key)

    yield frame, keyboard, lights, given, press, now
    os.close(read)
    os.close(write)


def test_f12_is_named_in_the_key_map():
    assert device.Keyboard.plain[88] == "f12"


def test_the_key_sleeps_the_next_wakes_and_is_swallowed_the_one_after_reaches_the_app(rig):
    frame, keyboard, lights, given, press, now = rig
    press(ENTER)  # opens the app
    assert frame.name == "one"
    press(F12)
    assert keyboard.asleep and lights == [False] and given == ["enter"]
    state = (frame.name, frame.field, frame.notice, frame.selected)
    press(TAB, 0)
    press(TAB)  # wakes, is not given to the field
    assert not keyboard.asleep and lights == [False, True]
    assert frame.field is None and given == ["enter"]
    assert (frame.name, frame.field, frame.notice, frame.selected) == state
    press(RIGHT)
    assert given == ["enter", "right"] and frame.app.last == "right"


def test_the_key_is_taken_on_every_screen(rig):
    frame, keyboard, lights, given, press, now = rig
    press(TAB)  # the text field
    press(F12)
    assert keyboard.asleep and frame.field == "" and given == ["tab"]
    press(ENTER)
    assert frame.field == "" and not keyboard.asleep


def test_a_held_key_while_asleep_does_not_wake_or_pass(rig):
    frame, keyboard, lights, given, press, now = rig
    press(F12)
    press(F12, 2)
    press(ENTER, 2)
    press(ENTER, 0)
    assert keyboard.asleep and lights == [False] and given == []


def test_esc_that_wakes_does_not_start_the_hold_that_ends_the_frame(rig):
    frame, keyboard, lights, given, press, now = rig
    press(F12)
    press(ESC)
    now[0] += 5
    press(ESC, 2)
    assert not keyboard.leaving() and given == []  # the held waking key reaches nothing
    press(ESC, 0)
    press(ESC)  # a fresh press after the release is given again
    assert given == ["escape"]


def test_a_held_enter_that_wakes_does_not_submit_an_open_text_field(rig):
    frame, keyboard, lights, given, press, now = rig
    press(TAB)  # the text field
    press(30)
    press(48)
    typed, notice = frame.field, frame.notice
    assert typed == "ab"
    press(F12)
    press(ENTER)  # wakes
    press(ENTER, 2)
    press(ENTER, 2)
    assert frame.field == typed and frame.notice == notice and given == ["tab", "a", "b"]
    press(ENTER, 0)
    press(ENTER)  # a new press is the person's again
    assert given[-1] == "enter" and frame.field != typed


def test_a_held_esc_that_wakes_does_not_leave_an_app(rig):
    frame, keyboard, lights, given, press, now = rig
    press(ENTER)
    assert frame.name == "one"
    press(F12)
    press(ESC)  # wakes
    now[0] += 5
    press(ESC, 2)
    press(ESC, 2)
    assert frame.name == "one" and given == ["enter"]
    press(ESC, 0)
    press(ESC)
    assert frame.name is None  # the next press does leave it


def test_the_swallowed_repeats_are_per_source_and_key(rig):
    keyboard = rig[1]

    def event(code, value):
        return device.EVENT.pack(0, 0, device.EV_KEY, code, value)

    keyboard.asleep = True
    assert keyboard.feed(event(ENTER, 1), "a") == []  # wakes on source a
    assert keyboard.feed(event(ENTER, 2), "a") == []
    assert keyboard.feed(event(ENTER, 2), "b") == ["enter"]  # the same code on another source
    assert keyboard.feed(event(TAB, 2), "a") == ["tab"]  # another code on the same source
