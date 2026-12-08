# makiba-pocket

A pocket computer that grows its own apps. It runs on the M5Stack [CardputerZero](https://docs.m5stack.com/ja/CardputerZero), a Linux computer the size of a card.

1. Ask for an app, or for a change to the one you are using, on the device.
2. [makiba](https://github.com/suisya-systems/makiba), running on your own PC, builds it, tests it and lands it here.
3. The device takes the new version by itself, and the app is on the home screen.

Nothing is built yet.

## Rules of this repository

- It is public. No password, key, host name or private address is ever committed; they live on the device.
- Apps are plain Python 3 for a 320 x 170 screen and a small keyboard. Logic is kept apart from drawing, so that it is tested without the device.

## License

MIT; see [LICENSE](LICENSE).
