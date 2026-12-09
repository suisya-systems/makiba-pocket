# Sending a wish from the device to the PC

Press **Tab** in the home screen or in an app, type the wish in romaji or English, and press Enter. The device runs `ssh` to your PC, and [`host/pocket-host`](../host/pocket-host) there hands the line to makiba's secretary with `makiba send`. The line begins `pocket: `, and `[<app>]` follows when it was typed in an app:

```
pocket: [hello] bigger letters
```

**Unverified.** None of this has been tried on a CardputerZero.

The device's key can do three things on the PC: `ask` (send a line), `state` (read the answer of [`host/state.py`](../host/state.py): a few numbers, one word for each running task, and the ids of the entries the device may answer, for the ranch) and `answer <id> yes|no [note]` (answer one of your pending questions; see [Answering from the ranch](#answering-from-the-ranch)). The host name, your user name and the key stay on the device and on your PC. Never commit any of them.

While the ranch is open, the device asks for `state` by itself, 10 seconds after the last answer or failure, without holding up the screen. When none arrives, the ranch says how old the last one is, and `journalctl -u makiba-pocket` has why.

## On the PC: install pocket-host

You need OpenSSH's `sshd`, Python 3 at `/usr/bin/python3`, and makiba. Read `host/pocket-host` and `host/state.py`, then copy both from this repository's folder into a folder of their own:

```
mkdir -p ~/.local/lib/pocket-host
install -m 755 host/pocket-host ~/.local/lib/pocket-host/pocket-host
install -m 644 host/state.py ~/.local/lib/pocket-host/state.py
```

These copies are what the device's key runs. To update them, read what changed and run the same lines again. Do not make them symbolic links, and never point the key at a checkout: a checkout that follows `main` would let a change landed here change what the key can do.

If you installed an earlier version at `~/.local/bin/pocket-host`, change the path in your line of `authorized_keys` as shown below, then delete that old copy.

## On the device: the key and the PC's name

The frame runs as the user `pocket` ([device.md](device.md)). Install the client and make a key for the device alone. It has no passphrase, because nobody is there to type one.

```
sudo apt install openssh-client
sudo -u pocket -H mkdir -p -m 700 /home/pocket/.config/pocket
sudo -u pocket -H ssh-keygen -t ed25519 -N '' -C pocket-device -f /home/pocket/.config/pocket/key
```

Then write `/home/pocket/.config/pocket/ssh_config` (for example with `sudo -u pocket -H nano`), with your PC's name and your user name on it:

```
Host pocket-pc
    HostName <your PC's name or address>
    User <your user on the PC>
    IdentityFile /home/pocket/.config/pocket/key
    IdentitiesOnly yes
    UserKnownHostsFile /home/pocket/.config/pocket/known_hosts
```

## On the PC: let the key in

Add one line to `~/.ssh/authorized_keys`. The end of it is the content of `/home/pocket/.config/pocket/key.pub` on the device.

```
restrict,command="/home/<you>/.local/lib/pocket-host/pocket-host" ssh-ed25519 <the device's public key> pocket-device
```

- `command=` makes sshd run pocket-host whatever the device asks for, `scp` and `sftp` included. `restrict` turns off the terminal, every forwarding and `~/.ssh/rc`.
- This key must be on no other line, here or in another file of keys that sshd reads.
- An SSH server that does not read this file does not apply these limits. Do not use one for this key.
- Do not let sshd accept more variables from the client (`AcceptEnv`).
- The startup files of your login shell must print nothing when sshd runs a command.
- If the device is lost, delete the line.

### makiba's environment

`makiba send` (for `ask`), `makiba status` (for `state` and `answer`) and `makiba answer` find makiba by `XDG_RUNTIME_DIR` or `MAKIBA_DOOR`, and a command run by sshd may have neither. When both are missing, pocket-host sets `XDG_RUNTIME_DIR` to `/run/user/<your user id>` if that folder exists. If yours is somewhere else, give it in the line of `authorized_keys`:

```
restrict,command="/usr/bin/env MAKIBA_DOOR=<your MAKIBA_DOOR> /home/<you>/.local/lib/pocket-host/pocket-host" ssh-ed25519 <the device's public key> pocket-device
```

pocket-host looks for `makiba` on sshd's `PATH`, then at `~/.local/bin/makiba`. If it is elsewhere, give `PATH=<its folder>:/usr/bin:/bin` after `/usr/bin/env` in the same way.

## Check it

On the device. The first command asks you to accept the PC's host key: compare it with the PC's own before you answer yes. The frame cannot answer that question, so this has to be done once by hand.

```
sudo -u pocket -H ssh -F /home/pocket/.config/pocket/ssh_config pocket-pc state
printf check | sudo -u pocket -H ssh -F /home/pocket/.config/pocket/ssh_config pocket-pc ask
sudo -u pocket -H ssh -F /home/pocket/.config/pocket/ssh_config pocket-pc id
sudo -u pocket -H ssh -F /home/pocket/.config/pocket/ssh_config pocket-pc 'answer 0 no'
```

1. The first prints one line such as `{"waiting": 0, "landed": 2, "tasks": ["work", "rest"], "asks": []}`. If it says `state: makiba did not answer`, see "makiba's environment" above.
2. The second prints `ok`, **and** `pocket: check` reaches makiba's secretary. If it says `makiba send failed` or `makiba could not be run`, see "makiba's environment" above.
3. The third is refused: `only ask, state and answer are accepted`.
4. The fourth is refused with status 5: `pending entry 0 cannot be answered from the pocket`. It answers nothing, as no entry has the id 0. If it says `makiba did not say what is pending`, see "makiba's environment" above.

Then send one wish with the keys of the device, from the home screen and from an app.

## What the ranch says of it

The ranch (the app まきば) shows the last line sent, also after a restart, and one of two words:

- `PCに届いた`: the PC acknowledged it, which pocket-host does only once `makiba send` has taken the line. It does not say that anyone has read it or that anything is built.
- `届いた確認なし`: no acknowledgement came. The line may still have arrived, for example when the answer was too late.

The device keeps that one line, as plain text, in `wish.json` in `~/.local/state/makiba-pocket` of the user `pocket` (or in `$POCKET_DATA`). If the device loses its power in the instant after Enter, or its storage fails, the ranch may show the line before it, with that line's own word, or none.

## When a wish does not go

The screen says what happened, and `journalctl -u makiba-pocket` on the device has what `ssh` said. A wish that was not sent is not sent again by itself: type it again. The screen does not change while it is being sent, which can take up to 30 seconds. The text may hold at most 500 characters, `[<app>] ` included.

## Answering from the ranch

When makiba has put a question to you, the ranch's hint line shows `Enter こたえる`. Press Enter: a card shows the entry's id, such as `#12`, the same id that `makiba status` and makiba's notices give. Choose the entry with ← and →, press `y` (yes) or `n` (no), type a short note if you like (romaji or English, at most 100 characters), and press Enter. Backspace on an empty note goes back to choosing; Esc leaves the ranch and sends nothing.

The device sends `answer <id> yes|no [note]`, and pocket-host on the PC runs `makiba answer <id> yes|no`, with `--note=pocket: <note>` when there is a note, as one argument and without a shell. Before that it reads `makiba status --json` and answers the entry only when it is a question put to you (escalated), that is not a stop of a range. It never answers:

- a pending merge: it lands only with `makiba merge approve` on your key;
- a range: a range is approved with `makiba range approve` on your key, and a stop of a range (an entry with a `range_id` or a `stop_line`) is answered at the PC;
- a prompt of a worker's screen, or an entry still with the secretary (open, not escalated);
- any entry, when the installed makiba does not say whether an entry is a stop of a range.

The command has no word for a merge or a range, and the device is offered only the ids that pocket-host would take (`asks` of `state`); the device sees ids only, never the words of a question. Answer those other entries at the PC.

### authorized_keys stays as it is

Nothing changes in your line of `authorized_keys`: the same `restrict,command="…/pocket-host"`. To give the key `answer`, install the new `pocket-host` and `state.py` as in "On the PC: install pocket-host" above; until then the old copy refuses `answer` and the card says `PCが答えを受け付けません`. There is no PIN and no other secret: the device's key is the only gate, as for `ask`. If the device is lost, delete the line.

### What the screen says

The ranch shows the answer in the sky as the last line sent, such as `こたえ #12 はい: ok`, with `PCに届いた` only once pocket-host said that `makiba answer` took it, also after a restart. Otherwise:

| Status of pocket-host | The card says | |
|---|---|---|
| 0 | `PCに届きました` | `makiba answer` took it |
| 2 | `PCが答えを受け付けません` | the command was refused (or pocket-host is older) |
| 3 | `メモが送れません` | the note is empty, too long or not UTF-8 |
| 4 | `PCで受け取れませんでした` | makiba did not answer, or `makiba answer` failed (the entry was answered meanwhile, for one) |
| 5 | `もう答えられません` | the id is not a question put to you now |
| 255 | `PCにつながりません` | ssh did not reach the PC |

No answer within 40 seconds says `返事がありません。届いたかは不明です`. An answer that did not go is not sent again by itself. One answer goes at a time; a wish typed with Tab meanwhile goes as usual and keeps its own word.

**Unverified.** Whether the CardputerZero's keyboard gives `y`, `n` and Backspace to the ranch as the PC back end does, and how the card reads on its screen, has not been tried.
