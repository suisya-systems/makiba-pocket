# Starting the frame on the CardputerZero

**Unverified.** No part of this page, nor `pocket/device.py` or `pocket/boot.py`, has been tried on a device.

Needed: git, Python 3 and Pillow (`sudo apt install git python3-pil`), and a user in the groups `video` (for `/dev/fb0`) and `input` (for the keys).

```
sudo useradd --system --create-home --groups video,input pocket
sudo -u pocket -H git clone --bare https://github.com/suisya-systems/makiba-pocket /home/pocket/pocket.git
sudo mkdir -p /usr/local/lib/makiba-pocket
sudo -u pocket -H git --git-dir=/home/pocket/pocket.git show main:pocket/boot.py | sudo tee /usr/local/lib/makiba-pocket/boot.py >/dev/null
sudo -u pocket -H python3 /usr/local/lib/makiba-pocket/boot.py /home/pocket/pocket.git /home/pocket/versions
```

The last line tries it by hand. It takes the keyboard for itself, so start it over SSH and stop it there with Ctrl+C.

To start it at every boot, write `/etc/systemd/system/makiba-pocket.service`:

```
[Unit]
Description=makiba-pocket

[Service]
User=pocket
WorkingDirectory=/home/pocket
ExecStart=/usr/bin/python3 /usr/local/lib/makiba-pocket/boot.py /home/pocket/pocket.git /home/pocket/versions
KillMode=mixed
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
```

then `sudo systemctl daemon-reload` and `sudo systemctl enable --now makiba-pocket`. Its errors are in `journalctl -u makiba-pocket`.

## How a new version arrives

- Every 30 seconds `boot.py` fetches `main` into the bare clone, fast-forward only. A rewritten `main` is refused: to take one, clone again.
- A new version is unpacked beside the running one. It takes over when the home screen is shown and the text field is closed, and the home screen says so.
- It has 60 seconds to start: every app is loaded and shows an image, and the screen and keys are served once. If not, the device goes back to the last version that started, says so, and does not try that commit again. The next commit on `main` is tried. To try the same one again, delete `/home/pocket/versions/bad` and restart the service.
- Without a network, the device starts what it has.

## What this does not cover

- Only a failure to start. A version that starts and later crashes is started again until a fix lands. One that freezes after it has started stays until the device is restarted.
- Whether the screen really shows and the keys really arrive.
- `boot.py` does not update itself, so that no commit can break it. After a change to it, read the change, run the `git ... show` line above again and restart the service.
- A damaged `pocket.git` (a worn card, a power cut) may need cloning again.

## To check on the device

- The 320x170 screen is `/dev/fb0`, of 16 (RGB565) or 32 bits a pixel. Another framebuffer is named with `POCKET_FB=/dev/fb1`.
- The keyboard is an evdev device that sends the US key codes, with Tab, Esc and the arrows among them.
- Nothing else draws on the screen: a launcher or a console that came with the device has to be stopped.
