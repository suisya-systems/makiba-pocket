import re
from pathlib import Path

import pytest
from PIL import ImageChops, ImageStat

import pocket
from pocket.frame import Frame

ROOT = Path(pocket.__file__).parent.parent
APP = "class App:\n    def key(self, key): pass\n    def image(self): pass\n"


def home(tmp_path, source, name="one"):
    folder = tmp_path / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "app.py").write_text(source, encoding="utf-8")
    return Frame(tmp_path).image().tobytes()


def test_a_tile_shows_the_name_and_the_icon_an_app_gives(tmp_path):
    plain = home(tmp_path / "a", APP)
    named = home(tmp_path / "b", 'NAME = "わりかん"\n' + APP)
    icon = 'ICON = [("circle", "sun", 32, 32, 28)]\n'
    both = home(tmp_path / "c", 'NAME = "わりかん"\n' + icon + APP)
    assert len({plain, named, both}) == 3
    # The name is the app's own, not the folder's.
    assert home(tmp_path / "d", 'NAME = "わりかん"\n' + icon + APP, "other") == both


def test_a_tile_changes_with_the_app(tmp_path):
    before = home(tmp_path, 'NAME = "まえ"\n' + APP)
    frame = Frame(tmp_path)
    assert frame.image().tobytes() == before
    home(tmp_path, 'NAME = "あたらしい"\n' + APP)
    assert frame.image().tobytes() != before


def test_the_home_screen_does_not_run_an_app(tmp_path):
    ran = tmp_path / "ran"
    home(tmp_path / "apps", f'NAME = "わ"\nopen({str(ran)!r}, "w")\n' + APP)
    assert not ran.exists()


@pytest.mark.parametrize(
    "top",
    ["NAME = 3", "NAME = ''", "NAME = str(1)", "ICON = 5", "ICON = [()]", "ICON = [1]",
     "ICON = [('star', 'sun', 1, 2, 3)]", "ICON = [('circle', 'no such', 1, 2, 3)]",
     "ICON = [('circle', 'sun', 'x')]", "syntax error"],
)
def test_a_bad_name_or_icon_leaves_the_plain_tile(tmp_path, top):
    plain = home(tmp_path / "a", APP)
    assert home(tmp_path / "b", top + "\n" + APP) == plain


def test_left_and_right_choose_an_app(tmp_path):
    for name in "abc":
        home(tmp_path, APP, name)
    frame = Frame(tmp_path)
    for key in ("right", "right", "left"):
        frame.key(key)
    frame.key("enter")
    assert frame.name == "b"


def test_the_kit_draws_a_screen():
    def page(title="わりかん", keys=(("Enter", "計算"),)):
        return pocket.Page(title, keys)

    screens = [page("", ()), page(), page("ほか"), page(keys=[("Esc", "もどる")])]
    for draw in (
        lambda p: p.card((12, 36, 308, 104)),
        lambda p: p.card((12, 36, 308, 104), edge="sun"),
        lambda p: p.box((12, 36, 308, 104), "sprout"),
        lambda p: p.number((160, 70), "1,280"),
        lambda p: p.number((160, 70), 1280, "円"),
        lambda p: p.text((20, 60), "ひとり"),
        lambda p: p.text((20, 60), "ひとり", 24, "leaf", bold=True),
        lambda p: p.icon((20, 60), [("box", "clay", 4, 4, 60, 60, 12), ("line", "ink", 4, 8, 8, 40, 40),
                                    ("poly", "sun", 8, 8, 50, 8, 8, 50), ("oval", "sky", 9, 9, 30, 20)]),
    ):
        screens.append(page())
        draw(screens[-1])
    assert all(s.image.size == (320, 170) and s.image.mode == "RGB" for s in screens)
    assert len({s.image.tobytes() for s in screens}) == len(screens)


@pytest.mark.parametrize("align", ["left", "center", "right"])
def test_long_text_and_numbers_stay_inside(align):
    plain = pocket.Page().image
    for lines in (1, 2):
        page = pocket.Page()
        page.text((160, 40), "ながい文章、" * 30, 20, align=align, width=120, lines=lines)
        left, _, right, _ = ImageChops.difference(page.image, plain).getbbox()
        assert right - left <= 124
    page = pocket.Page()
    page.number((160, 70), "1,234,567,890,123", "円")
    left, _, right, _ = ImageChops.difference(page.image, plain).getbbox()
    assert left >= 8 and right <= 312


@pytest.mark.parametrize("answer", ["とても長い返事です。" * 20, "二行\nの\n返事\n", "a" * 200])
def test_any_answer_can_be_shown(tmp_path, answer):
    frame = Frame(tmp_path, lambda text, app: answer)
    for key in ("tab", "x", "enter"):
        frame.key(key)
    assert frame.image().size == (320, 170)


def test_the_screens_are_light_and_warm(tmp_path):
    for image in (Frame().image(), Frame(tmp_path).image(), pocket.blank()[0], pocket.Page("あ").image):
        red, green, blue = ImageStat.Stat(image).mean
        assert min(red, green) > 190 and blue < min(red, green)


def test_the_font_is_smooth_and_has_the_everyday_kanji():
    def drawn(char, bold):
        return bytes(pocket.font(20, bold).getmask(char))

    for bold in (False, True):
        assert any(0 < value < 255 for value in drawn("あ", bold))
        missing = drawn("\U0010fffd", bold)
        level_1 = (bytes([row, cell]) for row in range(0xB0, 0xD0) for cell in range(0xA1, 0xFF))
        kanji = [code.decode("euc_jp", "ignore") for code in level_1]
        kanji = [char for char in kanji if char]
        assert len(kanji) == 2965
        assert [char for char in kanji if drawn(char, bold) == missing] == []
    licence = (ROOT / "pocket" / "fonts" / "OFL.txt").read_text(encoding="utf-8")
    assert "Copyright 2016 The Rounded M+ Project Authors" in licence
    assert "SIL OPEN FONT LICENSE" in licence


def test_the_app_in_the_docs_runs(tmp_path):
    docs = (ROOT / "docs" / "apps.md").read_text(encoding="utf-8")
    home(tmp_path, re.search(r"```python\n(.*?)```", docs, re.S).group(1))
    frame = Frame(tmp_path)
    frame.key("enter")
    frame.key("4")
    frame.image()
    assert frame.name == "one"
