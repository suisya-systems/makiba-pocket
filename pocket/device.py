"""The device back end: the framebuffer and the evdev keys.

    python3 -m pocket.device

UNVERIFIED as it stands: the facts it follows were found on a CardputerZero with
trial patches, but this code has been run on a PC only. docs/device.md says what
to check there.
"""
import fcntl
import mmap
import os
import select
import struct
import sys
import time
from glob import glob
from pathlib import Path

from PIL import Image, ImageChops

from pocket import SIZE, ask, live
from pocket.frame import Frame
from pocket.session import serve

EVENT = struct.Struct("llHHi")  # struct input_event
EV_KEY = 1
KEY_A = 30
KEY_ESC = 1
KEY_SLEEP = 88  # F12, which is Fn+P on the CardputerZero
LEAVE_HOLD = 2.0  # seconds of Esc held on the home screen that end the frame
EVIOCGRAB = 0x40044590
SHIFTS = {42, 54}


def _keymap():
    named = {1: "escape", 88: "f12", 14: "backspace", 15: "tab", 28: "enter", 96: "enter",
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

    def __init__(self, clock=time.monotonic, home=lambda: False, light=lambda on: None):
        """clock() gives seconds; home() says whether the frame shows the home
        screen with no text field open, which is where a hold of Esc may end it;
        light(on) puts the backlight on or off when the screen goes to sleep or wakes."""
        self.held = {}  # source of the events -> the shifts down on it
        self.clock, self.home = clock, home
        self.sent = False  # whether this read has given a key yet, from any device
        self.esc_since = None  # when an Esc that was pressed on the home screen went down
        self.light = light
        self.waking = set()  # (source, code) of the key that woke the screen, until it is released
        self.asleep = False  # F12 puts the screen to sleep; the next key press wakes it

    def leaving(self):
        """Whether Esc, pressed on the home screen, has been held long enough."""
        return self.esc_since is not None and self.clock() - self.esc_since >= LEAVE_HOLD

    def feed(self, data, source=None):
        keys = []
        for _, _, kind, code, value in EVENT.iter_unpack(data):
            if kind != EV_KEY:
                continue
            if code in SHIFTS:
                down = self.held.setdefault(source, set())
                (down.add if value else down.discard)(code)
            if (source, code) in self.waking:
                # The key that woke the screen, still held: none of it reaches the frame.
                if value == 0:
                    self.waking.discard((source, code))
                continue
            if self.asleep or code == KEY_SLEEP:
                # Taken here, before the frame sees it, whatever the screen shows.
                self.esc_since = None
                if value == 1:
                    if self.asleep:
                        self.waking.add((source, code))
                    self.asleep = not self.asleep
                    self.light(not self.asleep)
                continue
            if code == KEY_ESC:
                if value == 0:
                    self.esc_since = None  # released
                elif value == 1:
                    # Keys earlier in this batch may have changed what home() sees.
                    self.esc_since = self.clock() if not self.sent and self.home() else None
                # a repeat (2) changes nothing: a hold that began in an app is no hold
            elif value == 1:
                self.esc_since = None  # any other press ends the hold
            if code in SHIFTS:
                continue
            if value:  # 1 is a press, 2 a repeat
                key = (self.shifted if any(self.held.values()) else self.plain).get(code)
                if key:
                    keys.append(key)
                    self.sent = True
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
    """The panel, drawn through an mmap of the framebuffer: on the CardputerZero
    a pwrite to /dev/fb0 shows nothing, a write to the mapped bytes does."""

    def __init__(self, path):
        info = Path("/sys/class/graphics") / Path(path).name
        size = tuple(map(int, (info / "virtual_size").read_text().split(",")))
        if size[0] < SIZE[0] or size[1] < SIZE[1]:
            sys.exit(f"{path} is {size[0]}x{size[1]}, smaller than {SIZE[0]}x{SIZE[1]}")
        self.bits = int((info / "bits_per_pixel").read_text())
        self.stride = int((info / "stride").read_text())
        self.fd = os.open(path, os.O_RDWR)
        self.map = mmap.mmap(self.fd, self.stride * size[1])
        self.shown = None

    def show(self, image):
        data = pixels(image, self.bits)
        if data == self.shown:
            return
        row = SIZE[0] * self.bits // 8
        for y in range(SIZE[1]):
            self.map[y * self.stride : y * self.stride + row] = data[y * row : (y + 1) * row]
        self.shown = data


BACKLIGHT = "/sys/class/backlight/backlight/brightness"


def set_backlight(path=None, value=None):
    """Turn the backlight on (the launcher leaves it at 0 when idle). A missing or
    read-only file is not an error. Returns whether it was written."""
    path = path or os.environ.get("POCKET_BACKLIGHT", BACKLIGHT)
    try:
        if value is None:
            value = (Path(path).parent / "max_brightness").read_text().strip()
        Path(path).write_text(f"{value}\n")
    except (OSError, ValueError):
        return False
    return True


def open_keyboards():
    """Every input device with letter keys, taken so that the console gets none of them."""
    fds = []
    for path in sorted(glob("/dev/input/event*")):
        try:
            bits = Path("/sys/class/input", Path(path).name, "device/capabilities/key")
            if not int(bits.read_text().split()[-1], 16) >> KEY_A & 1:
                continue
            fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
        except (OSError, ValueError, IndexError):
            continue
        try:
            fcntl.ioctl(fd, EVIOCGRAB, 1)
        except OSError:
            os.close(fd)
            continue
        fds.append(fd)
    if not fds:
        sys.exit("no keyboard under /dev/input")
    return fds


def read_keys_from(fds, keyboard, timeout=0.1):
    """Keys from the devices that have some. A device that errors on read (ENODEV
    when a Bluetooth keyboard goes away, and the like) is closed and dropped from
    fds; the others go on."""
    try:
        ready = select.select(fds, [], [], timeout)[0]
    except (OSError, ValueError):  # a descriptor went bad: find which
        ready = []
        for fd in list(fds):
            try:
                select.select([fd], [], [], 0)
            except (OSError, ValueError):
                _drop(fds, fd, keyboard)
    keys = []
    keyboard.sent = False
    for fd in ready:
        try:
            data = os.read(fd, EVENT.size * 64)
        except BlockingIOError:
            continue
        except OSError:
            _drop(fds, fd, keyboard)
            continue
        if not data:  # end of file: the device is gone
            _drop(fds, fd, keyboard)
            continue
        keys += keyboard.feed(data, fd)
    return keys


def read_keys_or_leave(fds, keyboard, timeout=0.1):
    """read_keys_from, but when Esc has been held on the home screen long enough
    the keyboards are let go of and the process ends with status 0, so that the
    launcher can take the screen and the keys back. The backlight is left alone:
    the launcher sets it."""
    keys = read_keys_from(fds, keyboard, timeout)
    if keyboard.leaving():
        for fd in list(fds):
            try:
                fcntl.ioctl(fd, EVIOCGRAB, 0)
            except OSError:
                pass
            _drop(fds, fd, keyboard)
        sys.exit(0)
    return keys


def _drop(fds, fd, keyboard):
    keyboard.esc_since = None  # the Esc may have been on the lost device
    keyboard.waking = {w for w in keyboard.waking if w[0] != fd}  # its release will not come
    keyboard.held.pop(fd, None)  # a Shift that was down on the lost device would stick
    if fd in fds:
        fds.remove(fd)
    try:
        os.close(fd)
    except OSError:
        pass


def main():
    set_backlight()
    screen = Screen(os.environ.get("POCKET_FB", "/dev/fb0"))
    fds = open_keyboards()
    frame = Frame(on_text=ask.send)
    keyboard = Keyboard(
        home=lambda: frame.name is None and frame.field is None,
        light=lambda on: set_backlight(value=None if on else 0),
    )

    poller = live.Poller()

    def read_keys():
        if frame.name == "ranch" and not keyboard.asleep:
            poller.tick()
        return read_keys_or_leave(fds, keyboard)

    def show(image):
        if not keyboard.asleep:  # nothing is drawn while asleep
            screen.show(image)

    serve(frame, show, read_keys, os.environ)


if __name__ == "__main__":
    main()
