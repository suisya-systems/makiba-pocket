import os

from pocket import device
from tests.test_device_hold import ESC, TAB, rig  # noqa: F401


def test_tab_then_escape_in_one_read_does_not_arm_the_hold(rig):  # noqa: F811
    batch = device.EVENT.pack(0, 0, device.EV_KEY, TAB, 1) + device.EVENT.pack(0, 0, device.EV_KEY, ESC, 1)
    os.write(rig.write, batch)
    for key in device.read_keys_or_leave(rig.fds, rig.keyboard, 0):
        rig.frame.key(key)
    assert rig.frame.field is None
    for _ in range(3):
        rig.after(1.0)
