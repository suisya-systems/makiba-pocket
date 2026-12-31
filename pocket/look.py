"""The look: the palette, the font, and Page, which draws a screen with few calls.

docs/apps.md shows how an app uses it.
"""
import math
import struct
from functools import lru_cache
from itertools import groupby
from operator import itemgetter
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
_UNIFONT = _FONTS / "unifont_jp.otf"
# Variation selectors: they belong to the character before and are not drawn.
_SELECTORS = ((0x180B, 0x180D), (0x180F, 0x180F), (0xFE00, 0xFE0F), (0xE0100, 0xE01EF))


def color(value):
    """A name of COLORS, or anything that Pillow takes."""
    return COLORS.get(value, value)


@lru_cache(maxsize=None)
def font(size=16, bold=False):
    """The Japanese font, M PLUS Rounded 1c; what it lacks is drawn from Unifont."""
    weight = "Bold" if bold else "Medium"
    return _Font(_FONTS / f"MPLUSRounded1c-{weight}.ttf", size)


@lru_cache(maxsize=None)
def _glyphs(path):
    """The code points that a font has a glyph for: its cmap of format 12."""
    data = path.read_bytes()
    tables = {data[at : at + 4]: struct.unpack_from(">I", data, at + 8)[0]
              for at in range(12, 12 + 16 * struct.unpack_from(">H", data, 4)[0], 16)}
    cmap = tables[b"cmap"]
    for at in range(cmap + 4, cmap + 4 + 8 * struct.unpack_from(">H", data, cmap + 2)[0], 8):
        sub = cmap + struct.unpack_from(">I", data, at + 4)[0]
        if struct.unpack_from(">H", data, sub)[0] == 12:
            found = set()
            for group in range(struct.unpack_from(">I", data, sub + 12)[0]):
                first, last = struct.unpack_from(">II", data, sub + 16 + 12 * group)
                found.update(range(first, last + 1))
            return frozenset(found)
    raise ValueError(f"{path.name} has no cmap of format 12")


def _selector(char):
    return any(first <= ord(char) <= last for first, last in _SELECTORS)


def _borrowed(char, path):
    """Whether Unifont is to draw a character that the font at path lacks."""
    code = ord(char)
    if code in _glyphs(path) or not char.isprintable() or _selector(char):
        return False
    return code in _glyphs(_UNIFONT)


class _Font(ImageFont.FreeTypeFont):
    """A font that draws from Unifont each character that it lacks itself. Text with
    no such character goes to Pillow as it is."""

    def __init__(self, path, size):
        super().__init__(str(path), size)
        self._file = path
        self._own = ImageFont.truetype(str(path), size)
        self._other = ImageFont.truetype(str(_UNIFONT), size)

    def _pieces(self, text, direction):
        """(font, text, x) for each run of one font, or None when Pillow is to have
        the text as it is: this font has all of it, or it is not written left to right."""
        if isinstance(text, bytes) or direction not in (None, "ltr"):
            return None
        limit = getattr(ImageFont, "MAX_STRING_LENGTH", None)  # before the text is read
        if limit is not None and len(text) > limit:
            raise ValueError("too many characters in string")
        if not any(_borrowed(char, self._file) for char in text):
            return None
        chars = []
        for char in text:
            # A selector after a borrowed character would be drawn alone, as a box.
            if chars and chars[-1][1] and _selector(char):
                continue
            chars.append((char, _borrowed(char, self._file)))
        return [(self._other if other else self._own, "".join(char for char, _ in run))
                for other, run in groupby(chars, itemgetter(1))]

    def _place(self, pieces, anchor, mode, direction, features, language, stroke_width):
        """(font, text, x, y) of each run's baseline and the box around them all, seen
        from the point that anchor names."""
        x, runs, boxes = 0, [], []
        for face, run in pieces:
            # Without the stroke: the anchor must not move between outline and fill.
            left, top, right, bottom = face.getbbox(
                run, mode, direction, features, language, 0, "ls"
            )
            boxes.append((x + left, top, x + right, bottom))
            runs.append((face, run, x))
            x += face.getlength(run, mode, direction, features, language)
        lefts, tops, rights, bottoms = zip(*boxes)
        ascent, descent = self.getmetrics()
        across = {"l": 0, "m": -x / 2, "r": -x}[anchor[0]]
        down = {"a": ascent, "t": -min(tops), "m": (ascent - descent) / 2, "s": 0,
                "b": -max(bottoms), "d": -descent}[anchor[1]]
        box = (across + min(lefts) - stroke_width, down + min(tops) - stroke_width,
               across + max(rights) + stroke_width, down + max(bottoms) + stroke_width)
        return [(face, run, across + at, down) for face, run, at in runs], box

    def getlength(self, text, mode="", direction=None, features=None, language=None):
        pieces = self._pieces(text, direction)
        if pieces is None:
            return super().getlength(text, mode, direction, features, language)
        return sum(face.getlength(run, mode, direction, features, language)
                   for face, run in pieces)

    def getbbox(self, text, mode="", direction=None, features=None, language=None,
                stroke_width=0, anchor=None):
        pieces = self._pieces(text, direction)
        if pieces is None:
            return super().getbbox(
                text, mode, direction, features, language, stroke_width, anchor
            )
        return self._place(
            pieces, anchor or "la", mode, direction, features, language, stroke_width
        )[1]

    def getmask2(self, text, mode="", *args, **kwargs):
        # Pillow's versions differ in what follows mode, so it goes to super() just as
        # it came. Those that pass it by position use this order; 9.4 uses names.
        names = ("direction", "features", "language", "stroke_width", "anchor", "ink", "start")
        given = {**dict(zip(names, args)), **kwargs}
        direction, features, language = map(given.get, names[:3])
        pieces = self._pieces(text, direction)
        if pieces is None:
            return super().getmask2(text, mode, *args, **kwargs)
        stroke_width, ink = given.get("stroke_width", 0), given.get("ink", 0)
        runs, box = self._place(pieces, given.get("anchor") or "la", mode, direction,
                                features, language, stroke_width)
        start = given.get("start") or (0, 0)
        left, top = math.floor(box[0]) - 1, math.floor(box[1]) - 1
        size = math.ceil(box[2]) - left + 2, math.ceil(box[3]) - top + 2
        Image._decompression_bomb_check(size)  # as Pillow does for a text of its own
        mask = Image.new("L", size)
        draw = ImageDraw.Draw(mask)
        if mode == "1":
            draw.fontmode = "1"
        for face, run, x, y in runs:
            draw.text((x - left + start[0], y - top + start[1]), run, 255, face, "ls",
                      direction=direction, features=features, language=language,
                      stroke_width=stroke_width, stroke_fill=255)
        if mode == "RGBA":  # embedded_color: the colour is ink's, the shape the mask's
            image = Image.new("RGBA", size, tuple(ink >> shift & 255 for shift in (0, 8, 16, 24)))
            image.putalpha(mask)
            mask = image
        return mask.im, (left, top)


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
