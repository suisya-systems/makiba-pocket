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


def test_losing_an_idle_keyboard_keeps_shift_held_on_another():
    idle_r, idle_w = os.pipe()
    shift_r, shift_w = os.pipe()
    keyboard = device.Keyboard()
    fds = [idle_r, shift_r]
    os.write(shift_w, device.EVENT.pack(0, 0, device.EV_KEY, 42, 1))
    device.read_keys_from(fds, keyboard)
    os.close(idle_w)
    device.read_keys_from(fds, keyboard)
    assert fds == [shift_r]
    os.write(shift_w, device.EVENT.pack(0, 0, device.EV_KEY, 30, 1))
    assert device.read_keys_from(fds, keyboard) == ["A"]
    os.close(shift_r)
    os.close(shift_w)


def test_the_home_hint_line_fits_the_panel_and_has_no_sheep_under_it(monkeypatch):
    from pocket import frame as frame_module, look

    ends, icons = [], []
    real = look.Page.hints

    def hints(self, keys, *rest):
        end = real(self, keys, *rest)
        ends.append((len(keys), 10 + end))
        return end

    monkeypatch.setattr(look.Page, "hints", hints)
    monkeypatch.setattr(look.Page, "icon", lambda self, *a, **k: icons.append(a))
    frame = frame_module.Frame()
    assert frame.names()
    frame._home_image()
    assert max(end for n, end in ends if n == 3) <= 320 - 12
    assert icons == []
