"""What an app may use: the screen's size, a blank image and the font. See docs/apps.md."""
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = (320, 170)
_FONT = str(Path(__file__).parent / "fonts" / "unifont_jp.otf")


@lru_cache(maxsize=None)
def font(size=16):
    """The Japanese font. It is a 16-pixel bitmap design: 16, 32, 48 are sharp."""
    return ImageFont.truetype(_FONT, size)


def blank(color="black"):
    """A new screen image and its ImageDraw."""
    image = Image.new("RGB", SIZE, color)
    draw = ImageDraw.Draw(image)
    draw.fontmode = "1"
    return image, draw
