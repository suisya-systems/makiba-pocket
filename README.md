# makiba-pocket

A pocket computer that grows its own apps. It runs on the M5Stack [CardputerZero](https://docs.m5stack.com/ja/CardputerZero), a Linux computer the size of a card.

1. Ask for an app, or for a change to the one you are using, on the device.
2. [makiba](https://github.com/suisya-systems/makiba), running on your own PC, builds it, tests it and lands it here.
3. The device takes the new version by itself, and the app is on the home screen.

The frame is built: a home screen that starts the apps in `apps/`. It has been tried on a PC only, not yet on the device.

- [docs/apps.md](docs/apps.md): how an app is written and tried on a PC.
- [docs/device.md](docs/device.md): how the device starts the frame, takes new versions and falls back.
- [docs/ask.md](docs/ask.md): how a wish goes from the device to your PC.

## Rules of this repository

- It is public. No password, key, host name or private address is ever committed; they live on the device.
- Apps are plain Python 3 for a 320 x 170 screen and a small keyboard. Logic is kept apart from drawing, so that it is tested without the device.
- An existing test is changed only with the Edit tool, and only after the yes it needs, never by a script run through Bash.

## License

MIT; see [LICENSE](LICENSE).
