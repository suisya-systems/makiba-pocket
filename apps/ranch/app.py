"""The ranch: each worker of makiba is a sheep. It shows the answer of pocket.wait,
and the last line sent from the device (pocket.wish). Enter answers one of the
person's pending entries (pocket.answer)."""
import math
import time
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw

from pocket import COLORS, SIZE, Page, font, wait, wish
from pocket import answer as reply
from pocket.frame import Trouble

NAME = "まきば"
ICON = [
    ("circle", "grass", 32, 32, 28),
    ("line", "ink", 4, 25, 42, 25, 53),
    ("line", "ink", 4, 40, 42, 40, 53),
    ("circle", "paper", 20, 35, 10),
    ("circle", "paper", 31, 27, 11),
    ("circle", "paper", 42, 33, 11),
    ("circle", "paper", 31, 38, 11),
    ("oval", "ink", 42, 18, 56, 37),
    ("circle", "paper", 45, 20, 5),
]

MOST = 12  # sheep that are drawn
STALE = 60  # seconds after which an answer is old
RUN = 2  # seconds to run up
PARTY = 5  # seconds of celebration
SKY, GRASS, BOTTOM = 36, 62, 146  # where the sky, the grass and the hint line begin

BODY = """
..www.www..
.wwwwwwwww.
wwwwwwwwwww
wwwwwwwwwww
wwwwwwwwwsw
.wswwwwsww.
..ss.sss...
"""
HEAD = """
.ww..
kkkk.
kekkk
kkkkk
.kkk.
"""
BELL = """
...o...
..ooo..
.ooooo.
.ooooo.
ooooooo
...k...
"""
INKS = {"w": "paper", "s": "sand", "k": "ink", "e": "cream", "o": "sun"}
# The top of the body and of the head, and the legs as (x at the body, x at the foot).
POSES = {
    "graze": ((2, 9, (4, 4), (10, 10)), (2, 8, (4, 4), (10, 10))),
    "run": ((1, 1, (4, 2), (10, 12)), (2, 2, (4, 6), (10, 8))),
    "call": ((2, 1, (4, 4), (10, 10)), (2, 2, (4, 4), (10, 10))),
    "rest": ((7, 7), (7, 7)),
    "jump": ((1, 0, (4, 2), (10, 12)), (1, 0, (4, 2), (10, 12))),
}


def _stamp(draw, grid, left, top):
    for y, row in enumerate(grid.split()):
        for x, char in enumerate(row):
            if char in INKS:
                draw.point((left + x, top + y), COLORS[INKS[char]])


@lru_cache(maxsize=None)
def sprite(pose, step, scale):
    """A sheep on 18x14 pixels, each drawn scale times as large."""
    body, head, *legs = POSES[pose][step]
    image = Image.new("RGBA", (18, 14))
    draw = ImageDraw.Draw(image)
    for top, foot in legs:
        draw.line((top, body + 6, foot, 13), COLORS["ink"])
    _stamp(draw, BODY, 1, body)
    _stamp(draw, HEAD, 11, head)
    return image.resize((18 * scale, 14 * scale), Image.Resampling.NEAREST)


@lru_cache(maxsize=None)
def bell():
    image = Image.new("RGBA", (7, 6))
    _stamp(ImageDraw.Draw(image), BELL, 0, 0)
    return image.resize((21, 18), Image.Resampling.NEAREST)


@lru_cache(maxsize=None)
def field():
    """The ranch without its sheep, as pixels of 2x2."""
    width = SIZE[0] // 2
    image = Image.new("RGB", (width, (BOTTOM - SKY) // 2), COLORS["sky"])
    draw = ImageDraw.Draw(image)
    grass = (GRASS - SKY) // 2
    for x in range(width):
        hill = grass - 4 - round(4 * math.sin(x / 19))
        draw.line((x, hill, x, grass), COLORS["sprout"])
    draw.rectangle((0, grass, width, image.height), COLORS["grass"])
    for y in (grass - 5, grass - 2):
        draw.line((0, y, width, y), COLORS["bark"])
    for x in range(3, width, 16):
        draw.rectangle((x, grass - 8, x + 1, grass), COLORS["bark"])
    for n in range(40):  # blades of grass
        x, y = n * 37 % width, grass + 4 + n * 23 % (image.height - grass - 6)
        draw.line((x, y, x, y + 1), COLORS["meadow"])
    return image.resize((SIZE[0], BOTTOM - SKY), Image.Resampling.NEAREST)


def scene(answer, age, since, party, now):
    """What to draw. answer and age are of pocket.wait.read. since is when each word
    of the answer began, and party when the celebration did, or None; on now's clock."""
    if answer is None:
        return {"sheep": [], "more": 0, "counts": None, "bell": False, "party": None,
                "note": "まだ しらせが ありません"}
    words = answer["tasks"]
    stale = age > STALE
    celebrating = not stale and party is not None and 0 <= now - party < PARTY
    # Those that call the person are never among the ones left out.
    shown = sorted(sorted(range(len(words)), key=lambda i: words[i] != "wait")[:MOST])
    calling = [i for i in shown if words[i] == "wait"]
    sheep = []
    for place, i in enumerate(shown):
        row, column = divmod(place, 6)
        across = min(6, len(shown) - row * 6)
        x = round(160 + (column - (across - 1) / 2) * 50)
        y = 92 + row * 26 + column % 2 * 8  # the feet
        pose, step, scale = "rest", 0, 2
        if celebrating:
            pose = "jump"
            y -= round(14 * abs(math.sin((now - party) * 5 + place)))
        elif stale:
            pass
        elif words[i] == "work":
            pose, step = "graze", int(now * 1.5 + place * 0.7) % 2
        elif words[i] == "wait":
            part = min(max((now - since[i]) / RUN, 0), 1)
            front = 160 + (calling.index(i) - (len(calling) - 1) / 2) * min(56, 264 / len(calling))
            x, y = round(x + (front - x) * part), round(y + (143 - y) * part)
            pose, step = "run", int(now * 8) % 2
            if part == 1:
                pose, step, scale = "call", int(now * 3) % 2, 3
        sheep.append({"pose": pose, "step": step, "x": x, "y": y, "scale": scale})
    return {
        "sheep": sheep,
        "more": len(words) - len(shown),
        "counts": None if stale else (words.count("work"), answer["waiting"]),
        "bell": not stale and answer["waiting"] > 0 and not calling,
        "party": now - party if celebrating else None,
        "note": f"さいごの しらせ {int(age // 60)}分まえ" if stale else "",
        "now": now,
    }


def _asked(page, text, arrived):
    """The last line in the sky, and whether the PC has said that it took it."""
    word = "PCに届いた" if arrived else "届いた確認なし"
    page.box((8, 38, 278, 58), "paper")
    page.text((272, 40), word, 13, "leaf" if arrived else "shade", bold=True, align="right")
    face = font(14)
    room = 272 - round(font(13, True).getlength(word)) - 8 - 14
    # Cut here: Page.text would first make a long line smaller than is legible.
    if len(text) > 80 or face.getlength(text) > room:
        text = text[:80]
        while text and face.getlength(text + "…") > room:
            text = text[:-1]
        text += "…"
    page.text((14, 39), text, 14, width=room)


def _hints(answering):
    keys = [("Esc", "もどる"), ("Tab", "おねがい")]
    if answering is None:
        return keys
    card = answering.get("card")
    if answering.get("sending") or answering.get("result") is not None:
        return [("Esc", "もどる")]
    if card is None:
        return [("Enter", "こたえる"), *keys] if answering.get("ids") else keys
    if card["stage"] == "pick":
        return [("←→", "えらぶ"), ("Y/N", "はい/いいえ"), ("Esc", "もどる")]
    return [("Enter", "おくる"), ("BS", "もどる")]


def _card(page, answering):
    """The answer card over the field."""
    card, ids = answering.get("card"), answering.get("ids", [])
    page.card((20, 42, 300, 138), edge="sun")
    result = answering.get("result")
    if answering.get("sending"):
        page.text((160, 56), answering.get("line", ""), 18, "leaf", bold=True, align="center",
                  width=256)
        page.text((160, 92), "おくっています…", 16, "shade", align="center", width=256)
        return
    if result is not None:
        page.text((160, 72), str(result), 16, "clay" if isinstance(result, Trouble) else "leaf",
                  bold=True,
                  align="center", width=256, lines=2)
        return
    number = card["id"]
    if card["stage"] == "pick":
        page.text((34, 50), f"こたえる #{number}", 22, "leaf", bold=True, width=180)
        page.text((288, 54), f"{card['index'] + 1} / {len(ids)}", 14, "shade", align="right",
                  width=70)
        page.text((160, 98), "Y はい   N いいえ", 18, "ink", bold=True, align="center",
                  width=256)
        return
    word = "はい" if card["yes"] else "いいえ"
    page.text((34, 50), f"#{number} {word}", 20, "leaf", bold=True, width=250)
    page.box((32, 86, 288, 122), "sand")
    page.box((34, 88, 286, 120), "paper", 8)
    face, text = font(16), card["note"]
    while face.getlength(text) > 236:  # the end of a long note stays visible
        text = text[1:]
    if text:
        page.text((42, 94), text, 16, width=240)
    else:
        page.text((42, 95), "メモ (なくてもよい)", 14, "shade")


def draw(seen, asked=None, answering=None):
    """asked is what pocket.wish.read gave; answering what App shows of an answer."""
    page = Page(NAME, keys=_hints(answering))
    page.image.paste(field(), (0, SKY))
    if asked is not None:
        _asked(page, *asked)  # under the sheep and the confetti
    if seen["counts"] is not None:
        work, waiting = seen["counts"]
        page.text((308, 9), f"はたらく {work}  よんでいる {waiting}", 15, "ink",
                  bold=True, align="right", width=200)
    for one in sorted(seen["sheep"], key=lambda one: one["y"]):
        drawn = sprite(one["pose"], one["step"], one["scale"])
        left, top = one["x"] - drawn.width // 2, one["y"] - drawn.height
        page.image.paste(drawn, (left, top), drawn)
        if one["pose"] == "call":
            page.icon((one["x"] + 2, top - 22), [("line", "clay", 14, 32, 8, 32, 36),
                                                 ("circle", "clay", 32, 55, 8)], 22)
    if seen["more"]:
        page.text((308, 122), f"+{seen['more']}", 16, "leaf", bold=True, align="right")
    if seen["bell"]:
        swing = round(3 * math.sin(seen["now"] * 9))
        page.image.paste(bell(), (284 + swing, 40), bell())
    if seen["party"] is not None:
        paint = ImageDraw.Draw(page.image)
        for n in range(48):  # confetti
            x = n * 67 % SIZE[0] + round(5 * math.sin(seen["party"] * 4 + n))
            y = SKY + (n * 41 + seen["party"] * (40 + n % 5 * 8)) % (BOTTOM - SKY - 4)
            fill = ("clay", "sun", "paper", "leaf")[n % 4]
            paint.rectangle((x, y, x + 3, y + 3), ImageColor.getrgb(COLORS[fill]))
        page.card((56, 104, 264, 140), edge="sun")
        page.text((160, 107), "ひとつ できあがり!", 22, "leaf", bold=True, align="center", width=196)
    if seen["note"]:
        page.card((50, 106, 270, 138))
        page.text((160, 111), seen["note"], 16, "ink", align="center", width=208)
    if answering is not None and (answering.get("card") is not None
                                  or answering.get("sending")
                                  or answering.get("result") is not None):
        _card(page, answering)
    return page.image


class App:
    def __init__(self):
        self.words = []
        self.since = []
        self.party = None
        self.card = None  # {"stage": "pick" or "note", "id", "index", "yes", "note"}
        self.line = ""  # of the answer in flight

    def _follow(self, ids):
        """Keep the card on the entry it shows. A new answer of the PC may drop or move
        entries: the card closes when its entry is gone, and is never moved to
        another one, so that nothing typed for one entry goes to another."""
        if self.card is not None and self.card["id"] not in ids:
            self.card = None
        if self.card is not None:
            self.card["index"] = ids.index(self.card["id"])

    def key(self, key):
        if reply.sending():
            return
        if reply.result() is not None:  # seen: the next key puts it away
            reply.forget()
            return
        ids = wait.asks()
        if self.card is None:
            if key == "enter" and ids:
                self.card = {"stage": "pick", "id": ids[0], "index": 0, "yes": True, "note": ""}
            return
        self._follow(ids)
        card = self.card
        if card is None:
            return
        if card["stage"] == "pick":
            if key in ("left", "right"):
                step = -1 if key == "left" else 1
                card["index"] = min(max(card["index"] + step, 0), len(ids) - 1)
                card["id"] = ids[card["index"]]
            elif key in ("y", "Y", "n", "N"):
                card.update(stage="note", yes=key in ("y", "Y"))
            elif key == "backspace":
                self.card = None
        elif key == "enter":
            number, note = card["id"], reply.note_of(card["note"])
            self.line = reply.line(number, card["yes"], note)
            if reply.start(number, card["yes"], note):
                self.card = None
        elif key == "backspace":
            if card["note"]:
                card["note"] = card["note"][:-1]
            else:
                card["stage"] = "pick"
        elif len(key) == 1 and len(card["note"]) < reply.MOST:
            card["note"] += key

    def answering(self):
        """What draw shows of an answer, or None when there is nothing to show."""
        ids = wait.asks()
        self._follow(ids)
        shown = {"ids": ids, "card": self.card, "sending": reply.sending(),
                 "result": reply.result(), "line": self.line}
        if not ids and not shown["sending"] and shown["result"] is None:
            return None
        return shown

    def image(self):
        now = time.monotonic()
        answer, age = wait.read()
        if answer is not None:
            words = answer["tasks"]
            self.since = [
                self.since[i] if i < len(self.words) and self.words[i] == word else now
                for i, word in enumerate(words)
            ]
            self.words = words
            if age <= STALE and wait.landing(answer["landed"]):
                self.party = now
        return draw(scene(answer, age, self.since, self.party, now), wish.read(),
                    self.answering())
