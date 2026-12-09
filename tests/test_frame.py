import os
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageChops

import pocket
from pocket import device, pc
from pocket.frame import Frame

ECHO = """
from PIL import Image
class App:
    def __init__(self):
        self.keys = []
    def key(self, key):
        self.keys.append(key)
    def image(self):
        return Image.new("RGB", (320, 170), (len(self.keys), 0, 200))
"""


@pytest.fixture
def apps(tmp_path):
    def add(name, source):
        folder = tmp_path / "apps" / name
        folder.mkdir(parents=True)
        (folder / "app.py").write_text(source, encoding="utf-8")

    add("echo", ECHO)
    add("later", ECHO)
    add.root = tmp_path / "apps"
    return add


def same(a, b):
    return ImageChops.difference(a, b).getbbox() is None


def press(frame, *keys):
    for key in keys:
        frame.key(key)


def test_home_lists_apps_and_starts_the_chosen_one(apps):
    (apps.root / "not-an-app").mkdir()
    frame = Frame(apps.root)
    assert frame.names() == ["echo", "later"]
    home = frame.image()
    assert home.size == (320, 170)
    press(frame, "down")
    assert not same(frame.image(), home)
    press(frame, "down", "enter")
    assert frame.name == "later"
    press(frame, "escape")
    assert frame.name is None
    press(frame, "up")
    assert same(frame.image(), home)


def test_home_with_no_app_and_with_more_than_fit(tmp_path, apps):
    empty = Frame(tmp_path / "none")
    press(empty, "up", "down", "enter")
    assert empty.image().size == (320, 170)
    for n in range(10):
        apps(f"z{n}", ECHO)
    frame = Frame(apps.root)
    seen = set()
    for _ in frame.names():
        seen.add(frame.image().tobytes())
        press(frame, "down")
    assert len(seen) == 12


def test_the_app_gets_keys_and_gives_the_image(apps):
    frame = Frame(apps.root)
    press(frame, "enter", "a", "up", "backspace")
    assert frame.app.keys == ["a", "up", "backspace"]
    assert frame.image().getpixel((0, 0)) == (3, 0, 200)


def test_text_field_opens_in_home_and_in_an_app(apps):
    sent = []
    frame = Frame(apps.root, lambda text, app: sent.append((text, app)))
    press(frame, "tab", *"hi x", "backspace", "enter")
    press(frame, "enter", "tab")
    shown = frame.image()
    assert shown.getpixel((0, 0)) == (0, 0, 200)
    press(frame, *"more")
    assert not same(frame.image(), shown)
    press(frame, "enter")
    assert sent == [("hi", None), ("more", "echo")]
    assert frame.app.keys == []
    press(frame, "tab", "n", "escape", "tab", "enter", "k")
    assert len(sent) == 2
    assert frame.name == "echo"
    assert frame.app.keys == ["k"]


def test_a_long_line_shows_its_end(apps):
    frame = Frame(apps.root)
    press(frame, "tab", *("a" * 100))
    before = frame.image()
    press(frame, "b")
    assert not same(frame.image(), before)


def test_the_answer_to_a_line_is_shown_until_the_next_key(apps):
    frame = Frame(apps.root, lambda text, app: "受け取りました")
    plain = frame.image()
    press(frame, "tab", "x", "enter")
    assert not same(frame.image(), plain)
    press(frame, "escape")
    assert same(frame.image(), plain)


@pytest.mark.parametrize("taker", [None, lambda text, app: 1 / 0])
def test_a_line_that_goes_nowhere_is_said(apps, taker):
    frame = Frame(apps.root, taker)
    plain = frame.image()
    press(frame, "tab", "x", "enter")
    assert not same(frame.image(), plain)


@pytest.mark.parametrize(
    "source",
    [
        "syntax error",
        "class App:\n    def __init__(self): raise ValueError",
        ECHO.replace("self.keys.append(key)", "raise SystemExit"),
        "class App:\n    def key(self, key): pass\n    def image(self): return None",
        "from PIL import Image\nclass App:\n    def key(self, key): pass\n"
        "    def image(self): return Image.new('RGB', (10, 10))",
    ],
)
def test_a_broken_app_ends_in_the_home_screen(apps, source):
    apps("aa", source)
    frame = Frame(apps.root)
    plain = frame.image()
    press(frame, "enter")
    frame.image()
    press(frame, "x")
    assert frame.image().size == (320, 170)
    if frame.name is not None:
        pytest.fail("the broken app is still running")
    press(frame, "x")
    assert same(frame.image(), plain)


def test_key_script_in_png_out(apps, tmp_path):
    script = "# a comment\n\nshot home\nenter\ntype ab\nspace\n#\nshot app\n"
    frame = Frame(apps.root)
    pc.run(frame, script, tmp_path / "out")
    assert frame.app.keys == ["a", "b", " ", "#"]
    assert Image.open(tmp_path / "out" / "home.png").size == (320, 170)
    assert Image.open(tmp_path / "out" / "app.png").getpixel((0, 0)) == (4, 0, 200)


def test_every_app_here_runs_from_the_command_line(tmp_path):
    names = Frame().names()
    assert "hello" in names
    script = tmp_path / "keys"
    for row, name in enumerate(names):
        script.write_text("down\n" * row + f"enter\na\nshot {name}\n")
        result = subprocess.run(
            [sys.executable, "-m", "pocket.pc", script, tmp_path],
            cwd=Path(pocket.__file__).parent.parent,
            capture_output=True,
            text=True,
        )
        assert (result.returncode, result.stderr) == (0, "")
        assert Image.open(tmp_path / f"{name}.png").size == (320, 170)


def test_japanese_is_shown_with_a_font_and_its_licence():
    def drawn(text):
        image, draw = pocket.blank()
        draw.text((0, 0), text, "white", pocket.font())
        return image.tobytes()

    missing = drawn("\U0010fffd")
    glyphs = [drawn(char) for char in "日本語ひらがなカタ漢字。ー"]
    assert len(set(glyphs)) == len(glyphs)
    assert missing not in glyphs
    fonts = Path(pocket.__file__).parent / "fonts"
    assert "SIL OPEN FONT LICENSE" in (fonts / "OFL.txt").read_text(encoding="utf-8")


def test_device_pixels():
    image = Image.new("RGB", (2, 1))
    image.putdata([(255, 0, 0), (8, 100, 255)])
    assert device.pixels(image, 16) == struct.pack("<HH", 0xF800, 1 << 11 | 25 << 5 | 31)
    assert device.pixels(image, 32)[0:3] == bytes([0, 0, 255])
    assert len(device.pixels(image, 32)) == 8
    with pytest.raises(ValueError):
        device.pixels(image, 8)


def test_device_keys():
    def event(code, value, kind=1):
        return struct.pack("llHHi", 0, 0, kind, code, value)

    keyboard = device.Keyboard()
    a, shift = 30, 42
    data = event(a, 1) + event(0, 0, 0) + event(a, 0) + event(a, 2)
    data += event(shift, 1) + event(a, 1) + event(3, 1) + event(shift, 0) + event(a, 1)
    data += b"".join(event(c, 1) for c in (57, 15, 1, 28, 14, 103, 108, 105, 106, 53, 44, 25, 500))
    assert keyboard.feed(data) == [
        "a", "a", "A", "@", "a",
        " ", "tab", "escape", "enter", "backspace", "up", "down", "left", "right", "/", "z", "p",
    ]


def test_screen_draws_into_the_mapped_bytes(tmp_path, monkeypatch):
    import mmap

    class Fixed(device.Screen):
        def __init__(self):
            self.bits, self.stride, self.shown = 16, 660, None
            self.fd = os.open(tmp_path / "fb", os.O_RDWR | os.O_CREAT)
            os.ftruncate(self.fd, self.stride * 170)
            self.map = mmap.mmap(self.fd, self.stride * 170)

    screen = Fixed()
    screen.show(Image.new("RGB", (320, 170), (255, 0, 0)))
    assert bytes(screen.map[0:4]) == struct.pack("<HH", 0xF800, 0xF800)
    assert bytes(screen.map[640:660]) == bytes(20)  # padding is left alone
    assert bytes(screen.map[169 * 660 : 169 * 660 + 640]) == struct.pack("<H", 0xF800) * 320


def test_a_keyboard_that_fails_to_read_is_dropped():
    good_r, good_w = os.pipe()
    bad_r, bad_w = os.pipe()
    os.close(bad_w)  # reads give end of file: the device is gone
    fds = [bad_r, good_r]
    os.write(good_w, device.EVENT.pack(0, 0, device.EV_KEY, 30, 1))
    assert device.read_keys_from(fds, device.Keyboard()) == ["a"]
    assert fds == [good_r]
    os.write(good_w, device.EVENT.pack(0, 0, device.EV_KEY, 48, 1))
    assert device.read_keys_from(fds, device.Keyboard()) == ["b"]
    os.close(good_r)
    os.close(good_w)


def test_a_reading_error_drops_the_device(monkeypatch):
    r, w = os.pipe()
    os.write(w, b"x")

    def read(fd, n):
        raise OSError(19, "No such device")

    monkeypatch.setattr(os, "read", read)
    fds = [r]
    assert device.read_keys_from(fds, device.Keyboard()) == []
    assert fds == []
    os.close(w)


def test_backlight_is_set_when_writable_and_never_an_error(tmp_path):
    (tmp_path / "max_brightness").write_text("255\n")
    light = tmp_path / "brightness"
    light.write_text("0\n")
    assert device.set_backlight(str(light))
    assert light.read_text() == "255\n"
    assert not device.set_backlight(str(tmp_path / "missing" / "brightness"))
    light.chmod(0o400)
    if os.geteuid():
        assert not device.set_backlight(str(light))
