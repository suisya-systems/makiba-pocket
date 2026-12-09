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
- When the frame ends with status 0 and no new version waits (the person held Esc on the home screen), `boot.py` ends with status 0 too, so that the launcher can take the screen back. Any other end is a crash, and the frame is started again.
- Without a network, the device starts what it has.

## What this does not cover

- Only a failure to start. A version that starts and later crashes is started again until a fix lands. One that freezes after it has started stays until the device is restarted.
- Whether the screen really shows and the keys really arrive.
- `boot.py` does not update itself, so that no commit can break it. After a change to it, read the change, run the `git ... show` line above again and restart the service.
- A damaged `pocket.git` (a worn card, a power cut) may need cloning again.

## To check on the device

- The 320x170 screen is `/dev/fb0`, of 16 (RGB565) or 32 bits a pixel. Another framebuffer is named with `POCKET_FB=/dev/fb1`.
- The keyboard is an evdev device that sends the US key codes, with Tab, Esc and the arrows among them.
- Nothing else draws on the screen: a launcher or a console that came with the device has to be stopped (next section).
- The screen is drawn through an mmap of the framebuffer, because on this panel a `pwrite` to `/dev/fb0` shows nothing. Check that the home screen appears.
- Keys: the arrows arrive as the arrow keys only while **Fn** is held (the internal keyboard is `/dev/input/cardputer-zero-internal`). The home screen says `Fn ←→`. Devices that error on read (the HDMI input, a Bluetooth keyboard that went away) are dropped; check that typing still works after a keyboard disconnects.
- The backlight: at start the frame writes `max_brightness` to `/sys/class/backlight/backlight/brightness` (the group `video` may write it). Without that file, or without the right to write it, it goes on. Check that the screen is lit after the launcher has been stopped. `POCKET_BACKLIGHT` names another file.
- Sleep: **Fn+P** sends F12 (evdev code 88). Check that it writes 0 to the backlight, that any key then writes `max_brightness` back and shows the old picture, and that this waking key does nothing else. The home help line does not show it: there is no room.

## The launcher

The launcher (the user service `APPLaunch`) owns the screen and the keys, and sets the brightness to 0 when idle. To run the frame by hand or as a service, stop it, as the user who runs it on the device:

```
systemctl --user stop APPLaunch
```

To keep it from starting at boot:

```
systemctl --user disable APPLaunch
```

and `systemctl --user enable --now APPLaunch` brings it back.

Instead, the frame may start from the launcher. The launcher skips an entry whose `Exec` holds shell characters (its journal says `unsafe Exec: Exec contains shell metacharacters`), repeats another entry's `Exec`, shadows a built-in app, or has an invalid `Icon`. So `Exec` is one absolute path of one executable file, with no arguments. Write the file `/usr/local/lib/makiba-pocket/run`:

```
#!/bin/sh
cd /home/pocket
exec /usr/bin/python3 /usr/local/lib/makiba-pocket/boot.py /home/pocket/pocket.git /home/pocket/versions
```

make it executable (`sudo chmod 755 /usr/local/lib/makiba-pocket/run`), and write `/usr/share/APPLaunch/applications/makiba-pocket.desktop`:

```
[Desktop Entry]
Name=makiba-pocket
Exec=/usr/local/lib/makiba-pocket/run
Icon=<absolute path of an icon image>
```

The user who runs the launcher must be able to read `/home/pocket` and write `/home/pocket/versions` (or change the paths in `run`). Whether `Icon` may be left out is not established: the entry above names one, as the launcher accepted a valid `Icon`; check the journal (`journalctl --user -u APPLaunch`) for `applications_load: skip` after the launcher is started again.

**Unverified:** whether the launcher hands the screen and the keys over to an app it starts, and whether it takes them back when the app ends. Check it on the device: start the entry from the launcher and see whether the home screen shows and keys arrive. If not, use the commands above.
