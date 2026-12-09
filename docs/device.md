# Starting the frame on the CardputerZero

**Unverified.** No part of this page, nor `pocket/device.py`, has been tried on a device.

Needed: Python 3 and Pillow (`sudo apt install git python3-pil`), and a user in the groups `video` (for `/dev/fb0`) and `input` (for the keys).

```
sudo useradd --system --create-home --groups video,input pocket
sudo git clone https://github.com/suisya-systems/makiba-pocket /opt/makiba-pocket
sudo chown -R pocket: /opt/makiba-pocket
cd /opt/makiba-pocket && sudo -u pocket python3 -m pocket.device
```

The last line tries it by hand. It takes the keyboard for itself, so start it over SSH and stop it there with Ctrl+C.

To start it at every boot, write `/etc/systemd/system/makiba-pocket.service`:

```
[Unit]
Description=makiba-pocket

[Service]
User=pocket
WorkingDirectory=/opt/makiba-pocket
ExecStart=/usr/bin/python3 -m pocket.device
Restart=always
RestartSec=2

[Install]
WantedBy=multi-user.target
```

then `sudo systemctl daemon-reload` and `sudo systemctl enable --now makiba-pocket`. Its errors are in `journalctl -u makiba-pocket`.

## To check on the device

- The 320x170 screen is `/dev/fb0`, of 16 (RGB565) or 32 bits a pixel. Another framebuffer is named with `POCKET_FB=/dev/fb1`.
- The keyboard is an evdev device that sends the US key codes, with Tab, Esc and the arrows among them.
- Nothing else draws on the screen: a launcher or a console that came with the device has to be stopped.
