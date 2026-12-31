# The app interface

An app is `apps/<name>/app.py`, a file with a name, an icon and a class `App`:

```python
from pocket import Page

NAME = "わりかん"
ICON = [
    ("circle", "clay", 40, 24, 18),
    ("circle", "sun", 26, 38, 22),
    ("text", "ink", "円", 26, 38, 22),
]


class App:
    def __init__(self):
        self.people = 3

    def key(self, key):      # a key was pressed
        if key in list("123456789"):
            self.people = int(key)

    def image(self):         # what to show now: a 320x170 Pillow image
        page = Page(NAME, keys=[("1-9", "人数"), ("Esc", "もどる")])
        page.card((12, 36, 308, 104))
        page.number((160, 70), f"{12800 // self.people:,}", "円")
        page.text((20, 113), f"12,800円 を {self.people}人 で")
        return page.image
```

- `App()` is made when the app is started from the home screen, and dropped when it is left.
- `key(key)` gets a string: one printable character (`"a"`, `"A"`, `" "`), or `"up"`, `"down"`, `"left"`, `"right"`, `"enter"` or `"backspace"`.
- `image()` is called after the keys and about ten times a second, so an app that shows the time needs nothing more. Both calls must return quickly: the frame waits for them.
- An app never opens the screen or the keyboard. It uses Python 3, Pillow and what `pocket` exports: `Page`, `COLORS`, `SIZE`, `blank(color)` and `font(size, bold=False)`. A character that the font lacks, such as a rare kanji in a name, is drawn from GNU Unifont.
- An app that raises an error is ended, and the home screen says so.

## The name and the icon

`NAME` is the Japanese name on the app's tile. Six characters fit at full size.

`ICON` is a list of shapes on a square of 64x64, the first one at the back. Draw two to ten large, round shapes; leave about 4 at each edge.

| Shape | |
|---|---|
| `("circle", color, x, y, radius)` | x, y is the middle |
| `("oval", color, left, top, right, bottom)` | |
| `("box", color, left, top, right, bottom, radius)` | a rounded box |
| `("line", color, width, x, y, x, y, ...)` | with round ends |
| `("poly", color, x, y, x, y, x, y, ...)` | |
| `("text", color, "円", x, y, size)` | x, y is the middle |

Both are read without running the file, so each is plain data at the top level: no calls, no variables. Without a `NAME` the tile shows the folder's name; without an `ICON` that can be drawn, its first letter.

## Page: the look

`Page(title, keys)` is a screen with the pasture behind it, a header, and the hint line: pairs of a key and what it does, about three pairs. Draw on it and return `page.image`. The space between the header and the hint line is x 12 to 308, y 36 to 140.

A box is `(left, top, right, bottom)`. These draw, the later over the earlier:

- `page.card(box, fill="paper", radius=14, edge=None)`: a rounded card with a shadow. `edge="sun"` marks the chosen one.
- `page.box(box, fill="sprout", radius=10)`: a flat rounded box, for a label, a bar or a field on a card.
- `page.number((x, y), text, unit="", size=56, fill="leaf", width=None)`: a big number with its middle at x, y.
- `page.text((x, y), text, size=16, fill="ink", bold=False, align="left", width=None, lines=1)`: text with its top at y. `align` is `"left"`, `"center"` or `"right"` of x. Text wider than `width` (else the screen) wraps to at most `lines`, then gets smaller, then is cut with `…`.
- `page.icon((x, y), shapes, size=64)`: shapes as in `ICON`, in a square whose top left is x, y.

For anything else, `ImageDraw.Draw(page.image)` is Pillow's own; pass it `COLORS["leaf"]`, not `"leaf"`.

The colours: `cream` the background, `paper` a card, `sand` a quiet edge, `sprout` `grass` `meadow` `leaf` greens from pale to dark, `sky`, `sun` `peach` `clay` warm accents, `bark`, `ink` text, `shade` quiet text. `color` and `fill` take these names or any Pillow colour.

The screen is 1.9 inches from corner to corner, so:

- One thing on a screen is big: a `number`, or a title of size 30 or more.
- Body text is 16 or more, and never under 13. Write little.
- Text is `ink`, `shade` or `leaf` on a pale colour. `sun` and `grass` are too pale for text.
- The hint line names the keys that do something now.

## Keys the frame keeps

An app never gets these:

- **Tab** opens the one-line text field, in the home screen and in every app. Enter sends the line, Esc closes the field, and the app gets no key while it is open.
- **Esc** leaves the app for the home screen. Held for about 2 seconds on the home screen (with no text field open), it ends the frame so that the launcher takes the screen and the keys back.
- **F12** (Fn+P on the device) puts the screen to sleep, on every screen: the backlight goes to 0 and nothing is drawn. Any key wakes it, and that key is not given to the app, the field or the home screen. The apps never see F12.

In the home screen, the arrows choose an app and Enter starts it.

## Taking what was typed

`Frame(on_text=f)` calls `f(text, app)` when a line is sent; `app` is the running app's folder name, or `None` in the home screen. The string it returns is shown until the next key; two lines of about 18 characters fit. Bad news is a `pocket.frame.Trouble("…")`. It should return quickly too. On the device it sends the line to your PC ([ask.md](ask.md)) and may wait for that. The PC back end plugs in nothing, and the frame then says that there is nowhere to send to.

## Trying an app on a PC

```
printf 'enter\nx\nshot hello\n' > keys.txt
python3 -m pocket.pc keys.txt out
```

writes `out/hello.png`: look at it. `pocket/pc.py` says what a key script may hold; a test calls `pocket.pc.run`.
