"""The frame: a home screen, the app that is running, and the text field.

A back end gives keys to Frame.key and shows Frame.image; see docs/apps.md.
"""
import importlib.util
import sys
import traceback
from pathlib import Path

from PIL import ImageDraw

from pocket import SIZE, blank, font

TEXT_KEY = "tab"
LEAVE_KEY = "escape"
APPS = Path(__file__).parent.parent / "apps"
ROWS = 6
BAR = SIZE[1] - 22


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
        self.selected = 0

    def names(self):
        return sorted(p.parent.name for p in self.apps.glob("*/app.py"))

    def key(self, key):
        self.notice = ""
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
            # The end of a long line stays visible.
            text = self.field
            while font().getlength("> " + text + "_") > SIZE[0] - 8:
                text = text[1:]
            self._bar(image, "> " + text + "_")
        elif self.notice:
            self._bar(image, self.notice)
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
            self.notice = "まだ送り先がありません"
            return
        try:
            self.notice = self.on_text(text, self.name) or ""
        except Exception:
            traceback.print_exc()
            self.notice = "送れませんでした"

    def _home_key(self, key):
        names = self.names()
        if not names:
            return
        # The folder may have lost apps since the last key.
        self.selected = min(self.selected, len(names) - 1)
        if key == "up":
            self.selected = max(self.selected - 1, 0)
        elif key == "down":
            self.selected = min(self.selected + 1, len(names) - 1)
        elif key == "enter":
            self.name = names[self.selected]
            self.app = self._guard(self._load)

    def _home(self, notice=""):
        self.app = self.name = None
        self.notice = notice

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
            self._home(f"{self.name} が止まりました")

    def _home_image(self):
        image, draw = blank()
        draw.text((4, 2), "makiba-pocket", "lime", font())
        names = self.names()
        if not names:
            draw.text((4, 26), "アプリはまだありません", "white", font())
        selected = min(self.selected, len(names) - 1)
        top = max(0, selected - ROWS + 1)
        for row, name in enumerate(names[top : top + ROWS]):
            y = 24 + row * 20
            if top + row == selected:
                draw.rectangle((0, y, SIZE[0], y + 19), "navy")
            draw.text((8, y + 2), name, "white", font())
        return image

    def _bar(self, image, text):
        draw = ImageDraw.Draw(image)
        draw.fontmode = "1"
        draw.rectangle((0, BAR, SIZE[0], SIZE[1]), "white")
        draw.text((4, BAR + 3), text, "black", font())
