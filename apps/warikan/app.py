"""Warikan: the total split among the people, and what is left over."""
from pocket import Page

NAME = "わりかん"
ICON = [
    ("circle", "clay", 17, 22, 12),
    ("circle", "meadow", 47, 22, 12),
    ("circle", "sun", 32, 39, 21),
    ("text", "ink", "円", 32, 39, 24),
]

DIGITS = tuple("0123456789")
LIMITS = (9, 3)  # the digits of the total and of the people


def split(total, people):
    """Each one's share in whole yen, rounded down, and what is left over."""
    return divmod(total, people)


class App:
    def __init__(self):
        self.typed = ["", ""]  # the total and the people
        self.field = 0  # which of the two the keys go to

    def key(self, key):
        text = self.typed[self.field]
        if key in DIGITS:
            text = "" if text == "0" else text
            if len(text) < LIMITS[self.field]:
                self.typed[self.field] = text + key
        elif key == "backspace":
            self.typed[self.field] = text[:-1]
        elif key in ("enter", "up", "down"):
            self.field = 1 - self.field

    def result(self):
        """(share, left over), or None until there are a total and people."""
        total, people = self.typed
        if not total or not people or int(people) == 0:
            return None
        return split(int(total), int(people))

    def rows(self):
        """What the screen says: (label, number, unit), "-" for no number yet."""
        values = [int(text) if text else None for text in self.typed]
        values += self.result() or (None, None)
        names = (("合計", "円"), ("人数", "人"), ("1人", "円"), ("あまり", "円"))
        return [
            (label, "-" if value is None else f"{value:,}", unit)
            for (label, unit), value in zip(names, values)
        ]

    def image(self):
        page = Page(NAME, keys=[("Enter", "きりかえ"), ("BS", "けす"), ("Esc", "もどる")])
        total, people, share, rest = self.rows()
        for field, (left, right, row) in enumerate(((12, 196, total), (204, 308, people))):
            label, number, unit = row
            page.card((left, 38, right, 80), edge="sun" if field == self.field else None)
            page.text((left + 10, 41), label, 13, "shade")
            page.text((right - 10, 55), number + unit, 20, "leaf", True, "right",
                      width=right - left - 20)
        page.card((12, 88, 308, 138))
        page.text((22, 103), share[0], 16, "shade")
        page.number((142, 113), share[1], share[2], size=40, width=176)
        page.text((298, 93), rest[0], 13, "shade", align="right")
        page.text((298, 110), rest[1] + rest[2], 18, "ink", True, "right", width=62)
        return page.image
