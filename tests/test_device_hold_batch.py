import os

import pytest

from pocket import device
from tests.test_device_hold import ENTER, ESC, TAB, rig  # noqa: F401

# SystemExit(0) passes a pytest test, so a hold that must not end the frame is
# checked here with an explicit failure.


def keeps_going(rig, seconds=3):
    for _ in range(seconds):
        try:
            rig.after(1.0)
        except SystemExit:
            pytest.fail("the frame ended")


def read(rig):
    for key in device.read_keys_or_leave(rig.fds, rig.keyboard, 0):
        rig.frame.key(key)


def test_tab_then_escape_in_one_read_does_not_arm_the_hold(rig):  # noqa: F811
    os.write(rig.write, device.EVENT.pack(0, 0, device.EV_KEY, TAB, 1) + device.EVENT.pack(0, 0, device.EV_KEY, ESC, 1))
    read(rig)
    assert rig.frame.field is None
    keeps_going(rig)


def test_tab_and_escape_from_two_keyboards_in_one_poll_do_not_arm_the_hold(rig):  # noqa: F811
    other_r, other_w = os.pipe()
    rig.fds.insert(0, other_r)
    os.write(other_w, device.EVENT.pack(0, 0, device.EV_KEY, TAB, 1))
    os.write(rig.write, device.EVENT.pack(0, 0, device.EV_KEY, ESC, 1))
    read(rig)
    assert rig.frame.field is None
    keeps_going(rig)
    os.close(other_w)


def test_escape_held_in_an_app_never_ends_the_frame(rig):  # noqa: F811
    rig.send(ENTER, 1)
    rig.send(ESC, 1)
    assert rig.frame.name is None
    keeps_going(rig, 5)


def test_escape_held_in_the_text_field_never_ends_the_frame(rig):  # noqa: F811
    rig.send(TAB, 1)
    rig.send(ESC, 1)
    keeps_going(rig, 5)


def test_another_key_during_the_hold_cancels_it(rig):  # noqa: F811
    rig.send(ESC, 1)
    rig.after(1.0)
    rig.send(ENTER, 1)
    keeps_going(rig, 5)
