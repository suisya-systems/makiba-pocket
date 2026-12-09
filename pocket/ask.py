"""Sends a line of the text field to the PC; docs/ask.md says how to set it up.

The host name, the user and the key are in an ssh configuration file on the
device, never here.
"""
import subprocess
from pathlib import Path

from pocket import wish
from pocket.frame import Trouble

CONFIG = ".config/pocket/ssh_config"  # under the home folder
HOST = "pocket-pc"  # the Host entry of that file


def command(config, verb):
    """The ssh command that asks pocket-host on the PC for verb."""
    return ["ssh", "-F", str(config), "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
            HOST, verb]


def send(text, app):
    """Frame's on_text. Returns what to show; ssh's own errors go to the journal."""
    mark = wish.save(text, False)  # for the ranch; before anything can end the send
    config = Path.home() / CONFIG
    if not config.is_file():
        return Trouble("未設定です (docs/ask.md)")
    line = text if app is None else f"[{app}] {text}"
    try:
        status = subprocess.run(
            command(config, "ask"),
            input=line.encode("utf-8"),
            stdout=subprocess.DEVNULL,
            timeout=30,
        ).returncode
    except subprocess.TimeoutExpired:
        return Trouble("返事がありません。届いたかは不明です")
    except OSError:
        return Trouble("送れませんでした")
    if status == 0:
        wish.save(text, True, after=mark)  # pocket-host ends with 0 only once makiba has it
        return "送りました"
    # 255 is ssh's own failure; 3 is pocket-host's refusal of the text.
    answers = {255: "PCにつながりません", 3: "送れません: 空か長すぎます"}
    return Trouble(answers.get(status, "PCで受け取れませんでした"))
