"""A character that M PLUS Rounded 1c has no glyph for is drawn from Unifont."""
from pathlib import Path

import PIL
import pytest
from PIL import Image, ImageDraw, ImageFont

import pocket

FONTS = Path(pocket.__file__).parent / "fonts"


def plain(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


def drawn(pieces):
    """An image of (text, font, x) pieces on one baseline."""
    image = Image.new("L", (320, 60))
    draw = ImageDraw.Draw(image)
    for text, face, x in pieces:
        draw.text((10 + x, 40), text, 255, face, "ls")
    return image.tobytes()


def level_2():
    codes = (bytes([row, cell]) for row in range(0xD0, 0xF5) for cell in range(0xA1, 0xFF))
    return [char for char in (code.decode("euc_jp", "ignore") for code in codes) if char]


@pytest.mark.parametrize("bold, weight", [(False, "Medium"), (True, "Bold")])
def test_a_kanji_the_round_font_lacks_is_drawn_from_unifont(bold, weight):
    round_font = plain(f"MPLUSRounded1c-{weight}.ttf", 16)
    unifont = plain("unifont_jp.otf", 16)
    missing = drawn([("\U0010fffd", round_font, 0)])
    lacking = [char for char in level_2() if drawn([(char, round_font, 0)]) == missing]
    assert len(lacking) == 1447
    face = pocket.font(16, bold)
    assert [c for c in lacking if drawn([(c, face, 0)]) != drawn([(c, unifont, 0)])] == []


NAME = "渡邉さん"  # only 邉 is not in the round font


def runs(weight="Medium"):
    """NAME cut into (text, font, x), each in the font that has it, and its length."""
    round_font = plain(f"MPLUSRounded1c-{weight}.ttf", 20)
    unifont = plain("unifont_jp.otf", 20)
    pieces, x = [], 0
    for text, one in (("渡", round_font), ("邉", unifont), ("さん", round_font)):
        pieces.append((text, one, x))
        x += one.getlength(text)
    return pieces, x


@pytest.mark.parametrize("bold, weight", [(False, "Medium"), (True, "Bold")])
def test_only_the_character_that_is_lacking_changes(bold, weight):
    face = pocket.font(20, bold)
    pieces, length = runs(weight)
    assert face.getlength(NAME) == length
    assert drawn([(NAME, face, 0)]) == drawn(pieces)
    round_font = plain(f"MPLUSRounded1c-{weight}.ttf", 20)
    text = "渡辺さん Abc 1,280…\u180b\ufe0f\U000e0100"
    assert drawn([(text, face, 0)]) == drawn([(text, round_font, 0)])
    # Bytes go to Pillow as they are, and Pillow 9.4.0 takes none.
    if PIL.__version__ == "9.4.0":
        for one in (face, round_font):
            with pytest.raises(TypeError, match="expected string"):
                one.getlength(b"Abc")
    else:
        assert face.getlength(b"Abc") == round_font.getlength(b"Abc")


@pytest.mark.parametrize("align, part", [("left", 0), ("center", 0.5), ("right", 1)])
def test_the_kit_aligns_a_line_with_a_rare_kanji(align, part):
    pieces, length = runs()
    page, expected = pocket.Page(), pocket.Page()
    page.text((160, 40), NAME, 20, align=align)
    draw = ImageDraw.Draw(expected.image)
    for text, one, x in pieces:
        draw.text((160 - length * part + x, 60), text, pocket.COLORS["ink"], one, "ls")
    assert page.image.tobytes() == expected.image.tobytes()


@pytest.mark.parametrize("anchor, edge, y", [("lt", 1, 10), ("lb", 3, 50)])
def test_a_line_hangs_from_its_top_or_stands_on_its_bottom(anchor, edge, y):
    pieces, _ = runs()
    edges = [one.getbbox(text, anchor="ls")[edge] for text, one, _ in pieces]
    baseline = y - (min(edges) if anchor == "lt" else max(edges))
    image, expected = Image.new("L", (320, 60)), Image.new("L", (320, 60))
    ImageDraw.Draw(image).text((10, y), NAME, 255, pocket.font(20), anchor)
    draw = ImageDraw.Draw(expected)
    for text, one, x in pieces:
        draw.text((10 + x, baseline), text, 255, one, "ls")
    assert image.tobytes() == expected.tobytes()


def test_embedded_color_draws_a_rare_kanji_too():
    pieces, _ = runs()
    image, expected = Image.new("RGBA", (320, 60)), Image.new("RGBA", (320, 60))
    red = (255, 0, 0, 255)
    ImageDraw.Draw(image).text((10, 40), NAME, red, pocket.font(20), "ls", embedded_color=True)
    draw = ImageDraw.Draw(expected)
    for text, one, x in pieces:
        draw.text((10 + x, 40), text, red, one, "ls", embedded_color=True)
    assert image.tobytes() == expected.tobytes()


def test_unifont_comes_with_its_licence():
    licence = (FONTS / "OFL-unifont.txt").read_text(encoding="utf-8")
    for words in ("GNU Unifont", "Roman Czyborra", "SIL OPEN FONT LICENSE Version 1.1"):
        assert words in licence
