import os

from pocket import device


def test_losing_a_keyboard_with_shift_down_does_not_stick_shift():
    gone_r, gone_w = os.pipe()
    good_r, good_w = os.pipe()
    keyboard = device.Keyboard()
    fds = [gone_r, good_r]
    os.write(gone_w, device.EVENT.pack(0, 0, device.EV_KEY, 42, 1))
    device.read_keys_from(fds, keyboard)
    assert keyboard.held
    os.close(gone_w)
    device.read_keys_from(fds, keyboard)
    assert fds == [good_r]
    os.write(good_w, device.EVENT.pack(0, 0, device.EV_KEY, 30, 1))
    assert device.read_keys_from(fds, keyboard) == ["a"]
    os.close(good_r)
    os.close(good_w)
