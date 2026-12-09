# The app interface

An app is `apps/<name>/app.py`, a file with a class `App`:

```python
from pocket import blank, font

class App:
    def key(self, key):      # a key was pressed
        ...

    def image(self):         # what to show now: a 320x170 Pillow image
        image, draw = blank()
        draw.text((8, 8), "こんにちは", "white", font(16))
        return image
```

- `App()` is made when the app is started from the home screen, and dropped when it is left.
- `key(key)` gets a string: one printable character (`"a"`, `"A"`, `" "`), or `"up"`, `"down"`, `"left"`, `"right"`, `"enter"` or `"backspace"`.
- `image()` is called after the keys and about ten times a second, so an app that shows the time needs nothing more. Both calls must return quickly: the frame waits for them.
- An app never opens the screen or the keyboard. It uses Python 3, Pillow and what `pocket` exports: `SIZE`, `blank(color)` and `font(size)`.
- An app that raises an error is ended, and the home screen says so.

## Keys the frame keeps

An app never gets these:

- **Tab** opens the one-line text field, in the home screen and in every app. Enter sends the line, Esc closes the field, and the app gets no key while it is open.
- **Esc** leaves the app for the home screen.

In the home screen, up and down choose an app and Enter starts it.

## Taking what was typed

`Frame(on_text=f)` calls `f(text, app)` when a line is sent; `app` is the running app's name, or `None` in the home screen. The string it returns is shown until the next key. It should return quickly too. On the device it sends the line to your PC ([ask.md](ask.md)) and may wait for that. The PC back end plugs in nothing, and the frame then says that there is nowhere to send to.

## Trying an app on a PC

```
printf 'enter\nx\nshot hello\n' > keys.txt
python3 -m pocket.pc keys.txt out
```

writes `out/hello.png`. `pocket/pc.py` says what a key script may hold; a test calls `pocket.pc.run`.
