"""The ranch's answer card stays on the entry it shows while the PC's answer changes.

A new `state` may drop or move pending entries while the person types a note:
the answer must go to the entry the card showed, or nowhere.
"""
import importlib
import json
import os
from pathlib import Path

import pytest

from pocket import answer, wait
from pocket.frame import Frame


@pytest.fixture
def ranch(tmp_path, monkeypatch):
    monkeypatch.setenv("POCKET_DATA", str(tmp_path / "data"))
    monkeypatch.setenv("POCKET_STATE", str(tmp_path / "data" / "state.json"))
    importlib.reload(wait)
    importlib.reload(answer)
    sent = []
    monkeypatch.setattr(answer, "start", lambda number, yes, note="": sent.append(
        (number, yes, note)) or True)
    frame = Frame()
    frame.selected = frame.names().index("ranch")
    frame.key("enter")
    assert frame.name == "ranch"
    return frame, sent


def say(asks):
    path = Path(os.environ["POCKET_STATE"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"waiting": len(asks), "landed": 0, "tasks": [], "asks": asks}))


def press(frame, *keys):
    for key in keys:
        frame.key(key)


@pytest.mark.parametrize("refresh_by_image", [True, False])
def test_an_entry_that_goes_while_a_note_is_typed_is_answered_by_none(ranch, refresh_by_image):
    frame, sent = ranch
    say([12, 19])
    frame.image()
    press(frame, "enter", "y", "o", "k")
    say([19])
    if refresh_by_image:
        frame.image()
    press(frame, "enter")
    assert sent == []
    press(frame, "enter", "n", "enter")  # the card was closed: a new one starts at #19
    assert sent == [(19, False, "")]


def test_an_entry_that_moves_keeps_its_answer(ranch):
    frame, sent = ranch
    say([5, 12, 19])
    press(frame, "enter", "right", "y", "o", "k")
    say([12, 19])
    frame.image()
    press(frame, "enter")
    assert sent == [(12, True, "ok")]


def test_choosing_follows_the_shown_entry(ranch):
    frame, sent = ranch
    say([5, 12, 19])
    press(frame, "enter", "right")
    say([3, 5, 12, 19])
    press(frame, "right", "n", "enter")
    assert sent == [(19, False, "")]


def test_a_card_whose_entry_went_while_choosing_closes(ranch):
    frame, sent = ranch
    say([12, 19])
    press(frame, "enter")
    say([19])
    press(frame, "y")
    assert sent == []
    assert frame.app.card is None
