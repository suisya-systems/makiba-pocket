"""The smallest app: a greeting and the last key."""
from pocket import Page

NAME = "あいさつ"
ICON = [
    ("circle", "sun", 32, 32, 28),
    ("circle", "ink", 23, 27, 4),
    ("circle", "ink", 41, 27, 4),
    ("circle", "peach", 16, 37, 5),
    ("circle", "peach", 48, 37, 5),
    ("line", "ink", 4, 23, 40, 28, 44, 32, 45, 36, 44, 41, 40),
]


class App:
    def __init__(self):
        self.last = "-"

    def key(self, key):
        self.last = key

    def image(self):
        page = Page(NAME, keys=[("Esc", "もどる"), ("Tab", "おねがい")])
        page.card((16, 38, 304, 136))
        page.text((160, 46), "こんにちは", 34, "leaf", bold=True, align="center")
        page.text((76, 104), "最後のキー", 15, "shade")
        page.box((166, 98, 246, 126), "sprout")
        page.text((206, 102), self.last, 17, "leaf", bold=True, align="center", width=72)
        return page.image
