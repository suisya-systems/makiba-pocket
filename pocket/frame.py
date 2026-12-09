"""The frame: a home screen, the app that is running, and the text field.

A back end gives keys to Frame.key and shows Frame.image; see docs/apps.md.
"""
import ast
import importlib.util
import sys
import traceback
from functools import lru_cache
from pathlib import Path

from pocket.look import SIZE, Page, fit, font, icon

TEXT_KEY = "tab"
LEAVE_KEY = "escape"
APPS = Path(__file__).parent.parent / "apps"
TILES = 3  # that fit side by side
TILE = (92, 98)
GAP = 10
ICON = 60
SHEEP = [
    ("line", "ink", 4, 25, 44, 25, 55),
    ("line", "ink", 4, 40, 44, 40, 55),
    ("circle", "paper", 20, 36, 11),
    ("circle", "paper", 30, 28, 12),
    ("circle", "paper", 42, 32, 12),
    ("circle", "paper", 32, 39, 12),
    ("circle", "paper", 43, 39, 9),
    ("line", "ink", 5, 40, 22, 45, 25),
    ("oval", "ink", 42, 19, 57, 38),
    ("circle", "paper", 45, 20, 6),
    ("circle", "cream", 51, 27, 2),
]


@lru_cache(maxsize=256)
def _face(path, stamp):
    """An app's name and drawn icon, read from its file without running it: a
    broken or slow app must not harm the home screen."""
    said = {}
    try:
        for node in ast.parse(path.read_bytes()).body:
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                if node.targets[0].id in ("NAME", "ICON"):
                    try:
                        said[node.targets[0].id] = ast.literal_eval(node.value)
                    except ValueError:
                        pass  # not plain data
    except Exception:
        pass  # starting the app says what is wrong with its file
    name = said.get("NAME")
    if not isinstance(name, str) or not name.strip():
        name = path.parent.name
    name = " ".join(name.split())
    try:
        return name, icon([*said["ICON"]], ICON)
    except Exception:
        initial = [("circle", "grass", 32, 32, 28), ("text", "leaf", name[:1], 32, 32, 34)]
        return name, icon(initial, ICON)


def face(path):
    try:
        stat = path.stat()
        stamp = stat.st_mtime_ns, stat.st_size
    except OSError:
        stamp = None
    return _face(path, stamp)


class Trouble(str):
    """An answer of on_text that is bad news: it is shown as such."""


class Frame:
    def __init__(self, apps=APPS, on_text=None):
        """on_text(text, app_name or None) takes a line typed in the text field
        and returns a short message to show, or None."""
        self.apps = Path(apps)
        self.on_text = on_text
        self.name = None  # the running app's name; None is the home screen
        self.app = None
        self.field = None  # the text being typed; None is a closed field
        self.notice = ""  # shown at the bottom until the next key
        self.trouble = False  # whether the notice is bad news
        self.selected = 0

    def names(self):
        return sorted(p.parent.name for p in self.apps.glob("*/app.py"))

    def broken(self):
        """The names of the apps that do not start."""
        before, broken = (self.name, self.app), []
        for name in self.names():
            try:
                self.name = name
                self.app = self._load()
                self._app_image()
            except (Exception, SystemExit):
                traceback.print_exc()
                broken.append(name)
        self.name, self.app = before
        return broken

    def key(self, key):
        self._say("")
        if self.field is not None:
            self._field_key(key)
        elif key == TEXT_KEY:
            self.field = ""
        elif self.app is None:
            self._home_key(key)
        elif key == LEAVE_KEY:
            self._home()
        else:
            self._guard(lambda: self.app.key(key))

    def image(self):
        image = None
        if self.app is not None:
            image = self._guard(self._app_image)
        if image is None:
            image = self._home_image()
        if self.field is not None:
            self._field_panel(image)
        elif self.notice:
            self._notice_panel(image)
        return image

    def _field_key(self, key):
        if key == LEAVE_KEY:
            self.field = None
        elif key == "enter":
            text, self.field = self.field.strip(), None
            if text:
                self._send(text)
        elif key == "backspace":
            self.field = self.field[:-1]
        elif len(key) == 1:
            self.field += key

    def _send(self, text):
        if self.on_text is None:
            self._say("まだ送り先がありません", trouble=True)
            return
        try:
            answer = self.on_text(text, self.name) or ""
            self._say(answer, isinstance(answer, Trouble))
        except Exception:
            traceback.print_exc()
            self._say("送れませんでした", trouble=True)

    def _home_key(self, key):
        names = self.names()
        if not names:
            return
        # The folder may have lost apps since the last key.
        self.selected = min(self.selected, len(names) - 1)
        if key in ("left", "up"):
            self.selected = max(self.selected - 1, 0)
        elif key in ("right", "down"):
            self.selected = min(self.selected + 1, len(names) - 1)
        elif key == "enter":
            self.name = names[self.selected]
            self.app = self._guard(self._load)

    def _home(self):
        self.app = self.name = None

    def _say(self, notice, trouble=False):
        self.notice, self.trouble = notice, trouble

    def _face(self, name):
        return face(self.apps / name / "app.py")

    def _load(self):
        spec = importlib.util.spec_from_file_location(
            f"apps.{self.name}.app", self.apps / self.name / "app.py"
        )
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module  # dataclasses, for one, look it up there
        spec.loader.exec_module(module)
        return module.App()

    def _app_image(self):
        image = self.app.image()
        if image.size != SIZE:
            raise ValueError(f"image() gave {image.size}, not {SIZE}")
        return image.convert("RGB") if image.mode != "RGB" else image.copy()

    def _guard(self, call):
        """Run an app's code; a broken app ends in the home screen, not in a crash."""
        try:
            return call()
        except (Exception, SystemExit):
            traceback.print_exc()
            self._say(f"「{self._face(self.name)[0]}」が止まりました", trouble=True)
            self._home()

    def _home_image(self):
        names = self.names()
        keys = [("Tab", "おねがい")]
        if names:
            keys = [("Fn ←→", "えらぶ"), ("Enter", "ひらく"), *keys]
        page = Page("まきばポケット", keys)
        if not names:  # with the apps' hints the line runs to the right end: no sheep there
            page.icon((288, 137), SHEEP, 34)
            page.card((40, 48, 280, 118))
            page.text((160, 58), "アプリはまだありません", 18, "leaf", True, "center")
            page.text((160, 88), "Tab でおねがいできます", 14, "shade", align="center")
            return page.image
        selected = min(self.selected, len(names) - 1)
        if len(names) > TILES:
            page.text((308, 9), f"{selected + 1} / {len(names)}", 14, "shade", align="right")
        top = min(max(0, selected - 1), max(0, len(names) - TILES))
        shown = names[top : top + TILES]
        x = (SIZE[0] - len(shown) * (TILE[0] + GAP) + GAP) // 2
        for number, name in enumerate(shown, top):
            chosen = number == selected
            label, drawn = self._face(name)
            y = 36 if chosen else 39
            page.card((x, y, x + TILE[0], y + TILE[1]), edge="sun" if chosen else None)
            page.image.paste(drawn, (x + (TILE[0] - ICON) // 2, y + 8), drawn)
            page.text((x + TILE[0] // 2, y + 73), label, 15, "leaf" if chosen else "ink",
                      bold=True, align="center", width=TILE[0] - 8)
            x += TILE[0] + GAP
        return page.image

    def _field_panel(self, image):
        page = Page()
        page.image = image
        page.card((4, 91, 316, 200), "cream", edge="meadow")
        page.text((20, 96), "おねがい", 15, "leaf", bold=True)
        page.hints([("Enter", "おくる"), ("Esc", "やめる")], 139, 98)
        page.box((15, 123, 305, 160), "sand")
        page.box((17, 125, 303, 158), "paper", 8)
        # The end of a long line stays visible.
        face, text = font(18), self.field
        while face.getlength(text) > 258:
            text = text[1:]
        x = 28
        if text:
            page.text((x, 130), text, 18, width=270)
            x += face.getlength(text) + 1
        else:
            hint = "ほしいアプリは？" if self.name is None else "どう変える？"
            page.text((x + 8, 132), hint, 16, "shade")
        page.box((x, 131, x + 3, 152), "clay", 1)

    def _notice_panel(self, image):
        page = Page()
        page.image = image
        main = "clay" if self.trouble else "meadow"
        page.card((4, 112, 316, 200), "peach" if self.trouble else "sprout", edge=main)
        mark = [("line", "paper", 8, 18, 33, 28, 43, 46, 23)]
        if self.trouble:
            mark = [("line", "paper", 8, 32, 15, 32, 34), ("circle", "paper", 32, 48, 5)]
        page.icon((16, 125), [("circle", main, 32, 32, 32), *mark], 34)
        size, rows = fit(str(self.notice), 16, True, 240, 2)
        y = 142 - round(size * (0.62 + 0.65 * (len(rows) - 1)))
        page.text((60, y), self.notice, 16, bold=True, width=240, lines=2)
