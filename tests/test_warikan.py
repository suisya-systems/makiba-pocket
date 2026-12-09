import importlib.util
from pathlib import Path

import pytest
from PIL import ImageDraw

from pocket.frame import face
from pocket.look import icon

PATH = Path(__file__).parent.parent / "apps" / "warikan" / "app.py"


@pytest.fixture
def module():
    spec = importlib.util.spec_from_file_location("warikan_app", PATH)
    loaded = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    return loaded


@pytest.fixture
def app(module):
    return module.App()


@pytest.fixture
def drawn(monkeypatch):
    """Every string that Pillow is asked to draw."""
    said = []
    real = ImageDraw.ImageDraw.text

    def text(self, xy, words, *args, **kwargs):
        said.append(words)
        return real(self, xy, words, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", text)
    return said


def press(app, *keys):
    for key in keys:
        app.key(key)


def numbers(app):
    return [number for _, number, _ in app.rows()]


def shown(said, app):
    """Whether each number of rows() was drawn whole, alone or with its unit."""
    return all(number in said or number + unit in said for _, number, unit in app.rows())


@pytest.mark.parametrize(
    "total, people, expected",
    [(900, 3, (300, 0)), (1000, 3, (333, 1)), (2, 5, (0, 2)), (0, 4, (0, 0))],
)
def test_split(module, total, people, expected):
    assert module.split(total, people) == expected


def test_typing_gives_the_share_and_what_is_left_over(app, drawn):
    press(app, *"1000", "enter", "3")
    assert app.result() == (333, 1)
    assert numbers(app) == ["1,000", "3", "333", "1"]
    assert [label for label, _, _ in app.rows()] == ["合計", "人数", "1人", "あまり"]
    assert [unit for _, _, unit in app.rows()] == ["円", "人", "円", "円"]
    app.image()
    assert shown(drawn, app)
    press(app, "backspace", "4")
    assert app.result() == (250, 0)
    assert numbers(app) == ["1,000", "4", "250", "0"]
    drawn.clear()
    app.image()
    assert shown(drawn, app)


@pytest.mark.parametrize("switch", ["enter", "up", "down"])
def test_switching_between_the_two_numbers(app, switch):
    press(app, "5", switch, "2", switch, "0", switch, "backspace")
    assert numbers(app)[:2] == ["50", "-"]


def test_other_keys_do_nothing(app):
    press(app, "7", "a", " ", "left", "right", "01", "tab", "")
    assert numbers(app) == ["7", "-", "-", "-"]


def test_a_leading_zero_and_the_limits(app):
    press(app, "0", "0", "5")
    assert numbers(app)[0] == "5"
    press(app, *("9" * 20), "enter", *("9" * 20))
    assert numbers(app)[:2] == ["599,999,999", "999"]


@pytest.mark.parametrize("keys", [[], ["5"], ["enter", "5"], ["5", "enter", "0"]])
def test_no_result_until_there_are_both_numbers(app, keys):
    press(app, *keys)
    assert app.result() is None
    assert numbers(app)[2:] == ["-", "-"]
    assert app.image().size == (320, 170)


def test_the_image_follows_the_numbers_and_changes_nothing(app):
    empty = app.image()
    assert (empty.size, empty.mode) == ((320, 170), "RGB")
    press(app, "enter")
    assert app.image().tobytes() != empty.tobytes()  # the chosen field is marked
    press(app, "enter", "8")
    first = app.image().tobytes()
    assert first != empty.tobytes()
    assert app.image().tobytes() == first
    assert numbers(app) == ["8", "-", "-", "-"]


@pytest.mark.parametrize("people", ["1", "999"])
def test_the_largest_numbers_are_shown_whole(app, drawn, people):
    press(app, *("9" * 9), "enter", *people)
    app.image()
    assert shown(drawn, app)


def test_the_tile_has_its_name_and_icon(module):
    assert face(PATH)[0] == "わりかん"
    assert icon(module.ICON).getbbox() is not None
