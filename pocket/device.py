"""The device back end: the framebuffer and the evdev keys.

    python3 -m pocket.device

UNVERIFIED: it has not been tried on a CardputerZero. docs/device.md says what
to check there.
"""
import fcntl
import os
import select
import struct
import sys
from glob import glob
from pathlib import Path

from PIL import Image, ImageChops

from pocket import SIZE, ask, live
from pocket.frame import Frame
from pocket.session import serve

EVENT = struct.Struct("llHHi")  # struct input_event
EV_KEY = 1
KEY_A = 30
EVIOCGRAB = 0x40044590
SHIFTS = {42, 54}


def _keymap():
    named = {1: "escape", 14: "backspace", 15: "tab", 28: "enter", 96: "enter",
             103: "up", 105: "left", 106: "right", 108: "down"}
    plain, shifted = {}, {}
    # US layout: the first key code of each run, and its characters.
    for first, low, high in (
        (2, "1234567890-=", "!@#$%^&*()_+"),
        (16, "qwertyuiop[]", "QWERTYUIOP{}"),
        (30, "asdfghjkl;'`", 'ASDFGHJKL:"~'),
        (43, "\\zxcvbnm,./", "|ZXCVBNM<>?"),
        (57, " ", " "),
    ):
        plain.update(enumerate(low, first))
        shifted.update(enumerate(high, first))
    return {**plain, **named}, {**shifted, **named}


class Keyboard:
    """Turns bytes of evdev events into keys."""

    plain, shifted = _keymap()

    def __init__(self):
        self.held = set()

    def feed(self, data):
        keys = []
        for _, _, kind, code, value in EVENT.iter_unpack(data):
            if kind != EV_KEY:
                continue
            if code in SHIFTS:
                (self.held.add if value else self.held.discard)(code)
            elif value:  # 1 is a press, 2 a repeat
                key = (self.shifted if self.held else self.plain).get(code)
                if key:
                    keys.append(key)
        return keys


def pixels(image, bits):
    """An RGB image as framebuffer bytes: 16 bits is RGB565, 32 is BGRX."""
    if bits == 32:
        return image.tobytes("raw", "BGRX")
    if bits != 16:
        raise ValueError(f"a framebuffer of {bits} bits a pixel is not supported")
    r, g, b = image.split()
    high = ImageChops.add(r.point(lambda v: v & 0xF8), g.point(lambda v: v >> 5))
    low = ImageChops.add(g.point(lambda v: (v & 0x1C) << 3), b.point(lambda v: v >> 3))
    return Image.merge("LA", (low, high)).tobytes()


class Screen:
    def __init__(self, path):
        info = Path("/sys/class/graphics") / Path(path).name
        size = tuple(map(int, (info / "virtual_size").read_text().split(",")))
        if size[0] < SIZE[0] or size[1] < SIZE[1]:
            sys.exit(f"{path} is {size[0]}x{size[1]}, smaller than {SIZE[0]}x{SIZE[1]}")
        self.bits = int((info / "bits_per_pixel").read_text())
        self.stride = int((info / "stride").read_text())
        self.fd = os.open(path, os.O_WRONLY)
        self.shown = None

    def show(self, image):
        data = pixels(image, self.bits)
        if data == self.shown:
            return
        row = SIZE[0] * self.bits // 8
        for y in range(SIZE[1]):
            os.pwrite(self.fd, data[y * row : (y + 1) * row], y * self.stride)
        self.shown = data


def open_keyboards():
    """Every input device with letter keys, taken so that the console gets none of them."""
    fds = []
    for path in sorted(glob("/dev/input/event*")):
        bits = Path("/sys/class/input", Path(path).name, "device/capabilities/key")
        if int(bits.read_text().split()[-1], 16) >> KEY_A & 1:
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
            fcntl.ioctl(fd, EVIOCGRAB, 1)
            fds.append(fd)
    if not fds:
        sys.exit("no keyboard under /dev/input")
    return fds


def main():
    screen = Screen(os.environ.get("POCKET_FB", "/dev/fb0"))
    fds = open_keyboards()
    keyboard, frame = Keyboard(), Frame(on_text=ask.send)

    poller = live.Poller()

    def read_keys():
        if frame.name == "ranch":
            poller.tick()
        ready = select.select(fds, [], [], 0.1)[0]
        return [key for fd in ready for key in keyboard.feed(os.read(fd, EVENT.size * 64))]

    serve(frame, screen.show, read_keys, os.environ)


if __name__ == "__main__":
    main()
