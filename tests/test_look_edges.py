import pytest
from PIL import ImageChops

import pocket


def span(page):
    left, _, right, _ = ImageChops.difference(page.image, pocket.Page().image).getbbox()
    return right - left


@pytest.mark.parametrize("text", ["円", "1」"])
def test_a_wide_character_gets_smaller(text):
    page = pocket.Page()
    page.text((160, 40), text, 56, align="center", width=30)
    assert span(page) <= 30


def test_a_number_too_long_at_the_smallest_size_is_cut():
    page = pocket.Page()
    page.number((160, 70), "1" * 90, "円", width=100)
    assert span(page) <= 102


def test_an_icon_takes_any_pillow_colour():
    page = pocket.Page()
    page.icon((0, 0), [("box", (1, 2, 3), 0, 0, 64, 64, 0), ("circle", "red", 60, 60, 2)])
    assert page.image.getpixel((20, 20)) == (1, 2, 3)
