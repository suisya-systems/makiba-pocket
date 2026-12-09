"""The look: the palette, the font, and Page, which draws a screen with few calls.

docs/apps.md shows how an app uses it.
"""
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

SIZE = (320, 170)
COLORS = {
    "cream": "#FFF5DC",  # the background
    "paper": "#FFFEFA",  # a card
    "sand": "#EFE3C4",  # a quiet edge or box
    "sprout": "#DCEBC0",  # a pale green
    "grass": "#B4D589",  # the hills
    "meadow": "#6FA84B",  # the main green
    "leaf": "#386A2C",  # dark green: titles and numbers
    "sky": "#BFE0E6",
    "sun": "#F7B93E",
    "peach": "#FBD9BE",
    "clay": "#D9603F",  # a warm accent, and trouble
    "bark": "#8A6645",
    "ink": "#40382B",  # text
    "shade": "#6E6450",  # quiet text
}
SMALLEST = 12  # the smallest legible text
FINE = 4  # shapes are drawn this much larger and shrunk: smooth edges
HINT_Y = 146  # the hint line and the hills are below this
NEVER_FIRST = "、。，．・：；！？」』）］ーぁぃぅぇぉっゃゅょァィゥェォッャュョ,.!?)"
_FONTS = Path(__file__).parent / "fonts"


def color(value):
    """A name of COLORS, or anything that Pillow takes."""
    return COLORS.get(value, value)


@lru_cache(maxsize=None)
def font(size=16, bold=False):
    """The Japanese font, M PLUS Rounded 1c."""
    weight = "Bold" if bold else "Medium"
    return ImageFont.truetype(str(_FONTS / f"MPLUSRounded1c-{weight}.ttf"), size)


def blank(color="cream"):
    """A new screen image and its ImageDraw."""
    image = Image.new("RGB", SIZE, COLORS.get(color, color))
    return image, ImageDraw.Draw(image)


class Page:
    """One screen. Draw on it, then give page.image.

    title is the header; keys is the hint line, pairs of a key and what it does.
    """

    def __init__(self, title="", keys=()):
        self.image = _pasture().copy()
        if title:
            self.box((12, 9, 17, 26), "sun", 2)
            self.text((24, 7), title, 18, "leaf", bold=True)
        self.hints(keys)

    def text(self, xy, text, size=16, fill="ink", bold=False, align="left",
             width=None, lines=1):
        """Text whose top is at xy. align is left, center or right of x. Text wider
        than width (else the screen) wraps to at most lines, gets smaller, and is cut."""
        x, y = xy
        if width is None:
            before, after = x - 12, SIZE[0] - 12 - x
            width = {"left": after, "right": before, "center": 2 * min(before, after)}[align]
        size, rows = fit(str(text), size, bold, width, lines)
        anchor = {"left": "ls", "center": "ms", "right": "rs"}[align]
        draw = ImageDraw.Draw(self.image)
        for number, row in enumerate(rows):
            base = y + size + round(number * size * 1.3)
            draw.text((x, base), row, color(fill), font(size, bold), anchor)

    def number(self, xy, text, unit="", size=56, fill="leaf", width=None):
        """A big number whose middle is at xy, and its unit."""
        x, y = xy
        text, unit = str(text), str(unit)
        width = width or 2 * min(x - 12, SIZE[0] - 12 - x)
        while True:
            big, small = font(size, True), font(max(round(size * 0.4), SMALLEST), True)
            gap = round(size * 0.08) if unit else 0
            total = big.getlength(text) + gap + small.getlength(unit)
            if total <= width or size <= SMALLEST:
                break
            size -= 1
        if total > width:  # a cut number says so
            _, (text,) = fit(text, size, True, width - gap - small.getlength(unit), 1)
            total = big.getlength(text) + gap + small.getlength(unit)
        draw = ImageDraw.Draw(self.image)
        left, base = x - total / 2, y + round(size * 0.365)
        draw.text((left, base), text, color(fill), big, "ls")
        draw.text((left + total, base), unit, color("shade"), small, "rs")

    def box(self, box, fill="sprout", radius=10):
        """A rounded box."""
        left, top, right, bottom = map(round, box)
        mask = _round(right - left, bottom - top, radius)
        self.image.paste(color(fill), (left, top), mask)

    def card(self, box, fill="paper", radius=14, edge=None):
        """A rounded card with a soft shadow. edge is the colour of its outline."""
        left, top, right, bottom = map(round, box)
        pad = 6
        mask = _shadow(right - left, bottom - top, radius, pad)
        self.image.paste(color("bark"), (left - pad, top - pad + 2), mask)
        if edge:
            self.box((left - 3, top - 3, right + 3, bottom + 3), edge, radius + 3)
        self.box(box, fill, radius)

    def icon(self, xy, shapes, size=64):
        """Shapes (docs/apps.md), in a square of size whose top left is xy."""
        drawn = icon(shapes, size)
        self.image.paste(drawn, tuple(map(round, xy)), drawn)

    def hints(self, keys, x=10, y=HINT_Y + 4):
        """Key caps and what each key does, from x on."""
        draw = ImageDraw.Draw(self.image)
        for key, does in keys:
            width = max(round(font(12, True).getlength(key)) + 10, 18)
            self.box((x, y + 1, x + width, y + 18), "bark", 5)
            self.box((x, y, x + width, y + 16), "paper", 5)
            draw.text((x + width / 2, y + 12), key, color("ink"), font(12, True), "ms")
            x += width + 4
            draw.text((x, y + 13), does, color("ink"), font(13), "ls")
            x += round(font(13).getlength(does)) + 10
        return x - 10


def icon(shapes, size=64):
    """Shapes on a 64x64 square, as an image of size with a clear background."""
    scale = size * FINE / 64
    image = Image.new("RGBA", (size * FINE, size * FINE))
    draw = ImageDraw.Draw(image)
    for kind, fill, *rest in shapes:
        fill = color(fill)
        if isinstance(fill, str):
            fill = ImageColor.getrgb(fill)
        if kind == "text":
            text, x, y, height = rest
            face = font(round(height * scale), True)
            draw.text((x * scale, (y + height * 0.38) * scale), text, fill, face, "ms")
            continue
        n = [value * scale for value in rest]
        if kind == "circle":
            x, y, r = n
            draw.ellipse((x - r, y - r, x + r, y + r), fill)
        elif kind == "oval":
            draw.ellipse(n, fill)
        elif kind == "box":
            draw.rounded_rectangle(n[:4], n[4], fill)
        elif kind == "poly":
            draw.polygon(n, fill)
        elif kind == "line":
            width, *points = n
            draw.line(points, fill, round(width), "curve")
            for x, y in (points[:2], points[-2:]):
                draw.ellipse((x - width / 2, y - width / 2, x + width / 2, y + width / 2), fill)
        else:
            raise ValueError(f"no shape is called {kind!r}")
    return image.resize((size, size), Image.Resampling.BOX)


@lru_cache(maxsize=256)
def fit(text, size, bold, width, lines):
    """The largest size up to this one at which the text fits, and its lines."""
    text = (" " if lines == 1 else "\n").join(text.splitlines())
    while True:
        face = font(size, bold)
        rows = []
        for part in text.split("\n"):
            rows.append("")
            for char in part:
                if rows[-1] and face.getlength(rows[-1] + char) > width:
                    keep = rows[-1]
                    if char in NEVER_FIRST and len(keep) > 1:  # it takes the last one along
                        rows[-1], char = keep[:-1], keep[-1] + char
                    rows.append("")
                rows[-1] += char
        if len(rows) <= lines and all(face.getlength(row) <= width for row in rows):
            return size, rows
        if size <= SMALLEST:
            break
        size -= 1
    rows = rows[:lines]
    while rows[-1] and face.getlength(rows[-1] + "…") > width:
        rows[-1] = rows[-1][:-1]
    rows[-1] += "…"
    return size, rows


@lru_cache(maxsize=256)
def _round(width, height, radius):
    mask = Image.new("L", (width * FINE, height * FINE))
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, width * FINE - 1, height * FINE - 1), radius * FINE, 255
    )
    return mask.resize((width, height), Image.Resampling.BOX)


@lru_cache(maxsize=256)
def _shadow(width, height, radius, pad):
    mask = Image.new("L", (width + 2 * pad, height + 2 * pad))
    mask.paste(_round(width, height, radius).point(lambda v: v * 5 // 16), (pad, pad))
    return mask.filter(ImageFilter.GaussianBlur(pad / 3))


@lru_cache(maxsize=None)
def _pasture():
    """The background: cream above, hills below."""
    width, height = SIZE[0] * FINE, SIZE[1] * FINE
    image = Image.new("RGB", (width, height), color("cream"))
    draw = ImageDraw.Draw(image)
    for fill, top, swell, length, shift in (
        ("sprout", HINT_Y - 14, 9, 210, 1.1),
        ("grass", HINT_Y - 1, 3, 150, 4.0),
    ):
        hill = [
            (x, (top + swell * math.sin(x / FINE / length * 2 * math.pi + shift)) * FINE)
            for x in range(0, width + FINE, FINE)
        ]
        draw.polygon([(0, height), *hill, (width, height)], color(fill))
    return image.resize(SIZE, Image.Resampling.BOX)
