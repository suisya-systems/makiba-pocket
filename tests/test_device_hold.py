import os

import pytest

from pocket import device
from pocket.frame import Frame

ESC, TAB, ENTER = 1, 15, 28


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Rig:
    """A frame, a keyboard on a pipe and a clock the test sets."""

    def __init__(self, apps):
        self.clock = Clock()
        self.frame = Frame(apps=apps)
        self.keyboard = device.Keyboard(self.clock, lambda: self.frame.name is None and self.frame.field is None)
        self.read, self.write = os.pipe()
        self.fds = [self.read]

    def send(self, code, value):
        os.write(self.write, device.EVENT.pack(0, 0, device.EV_KEY, code, value))
        for key in device.read_keys_or_leave(self.fds, self.keyboard, 0):
            self.frame.key(key)

    def after(self, seconds, code=ESC, value=2):
        self.clock.now += seconds
        self.send(code, value)

    def close(self):
        for fd in [self.write, *self.fds]:
            try:
                os.close(fd)
            except OSError:
                pass


@pytest.fixture
def rig(tmp_path):
    folder = tmp_path / "apps" / "one"
    folder.mkdir(parents=True)
    (folder / "app.py").write_text(
        "from PIL import Image\nclass App:\n    def key(self, key): pass\n"
        "    def image(self): return Image.new('RGB', (320, 170))\n",
        encoding="utf-8",
    )
    made = Rig(tmp_path / "apps")
    yield made
    made.close()


def test_holding_escape_on_home_for_two_seconds_ends_with_status_0(rig):
    rig.send(ESC, 1)
    rig.after(1.0)
    rig.after(0.9)
    with pytest.raises(SystemExit) as ended:
        rig.after(0.2)
    assert ended.value.code == 0


def test_a_shorter_hold_or_a_release_before_two_seconds_does_not_end(rig):
    rig.send(ESC, 1)
    rig.after(1.9)
    rig.after(0.05, value=0)
    rig.after(5.0, value=2)  # a stray repeat after the release
    rig.send(ESC, 1)  # a new press starts a new hold
    rig.after(1.0)
    assert rig.frame.name is None


def test_a_tap_of_escape_on_home_does_nothing(rig):
    rig.send(ESC, 1)
    rig.after(0.05, value=0)
    assert rig.frame.name is None and rig.frame.field is None and not rig.frame.notice


def test_escape_held_inside_an_app_goes_home_and_does_not_end(rig):
    rig.send(ENTER, 1)
    assert rig.frame.name == "one"
    rig.send(ESC, 1)
    assert rig.frame.name is None
    for _ in range(5):
        rig.after(1.0)  # held far past two seconds, now on the home screen


def test_escape_in_the_text_field_only_closes_it(rig):
    rig.send(TAB, 1)
    assert rig.frame.field == ""
    rig.send(ESC, 1)
    assert rig.frame.field is None
    for _ in range(5):
        rig.after(1.0)


def test_another_key_pressed_during_the_hold_cancels_it(rig):
    rig.send(ESC, 1)
    rig.after(1.0)
    rig.send(TAB, 1)
    for _ in range(3):
        rig.after(1.0)


def test_the_hold_is_judged_even_when_no_event_arrives(rig):
    rig.send(ESC, 1)
    rig.clock.now += 2.5
    with pytest.raises(SystemExit) as ended:
        device.read_keys_or_leave(rig.fds, rig.keyboard, 0)
    assert ended.value.code == 0


def test_ending_lets_go_of_the_keyboards(rig):
    rig.send(ESC, 1)
    rig.clock.now += 2.5
    fds = list(rig.fds)
    with pytest.raises(SystemExit):
        device.read_keys_or_leave(rig.fds, rig.keyboard, 0)
    assert rig.fds == []
    for fd in fds:
        with pytest.raises(OSError):
            os.fstat(fd)
