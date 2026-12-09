"""The smallest app: a greeting and the last key."""
from pocket import blank, font


class App:
    def __init__(self):
        self.last = "-"

    def key(self, key):
        self.last = key

    def image(self):
        image, draw = blank()
        draw.text((16, 24), "こんにちは", "white", font(32))
        draw.text((16, 80), f"最後のキー: {self.last}", "yellow", font())
        return image
