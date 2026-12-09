import subprocess
from types import SimpleNamespace

import pytest

from pocket import ask
from pocket.frame import Frame


@pytest.mark.parametrize("status, trouble", [(0, False), (255, True), (3, True), (4, True)])
def test_a_wish_that_did_not_go_looks_like_trouble(tmp_path, monkeypatch, status, trouble):
    (tmp_path / ".config" / "pocket").mkdir(parents=True)
    (tmp_path / ask.CONFIG).write_text("Host pocket-pc\n")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: SimpleNamespace(returncode=status))
    frame = Frame(tmp_path, ask.send)
    for key in ("tab", "x", "enter"):
        frame.key(key)
    assert frame.notice and frame.trouble is trouble


def test_a_device_that_is_not_set_up_looks_like_trouble(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    frame = Frame(tmp_path, ask.send)
    for key in ("tab", "x", "enter"):
        frame.key(key)
    assert frame.notice and frame.trouble
