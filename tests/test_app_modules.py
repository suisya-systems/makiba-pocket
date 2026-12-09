from pocket.frame import Frame


def test_an_app_may_use_dataclasses_with_postponed_annotations(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "app.py").write_text(
        "from __future__ import annotations\n"
        "from dataclasses import dataclass\n"
        "@dataclass\nclass App:\n    last: str = ''\n"
    )
    frame = Frame(tmp_path)
    frame.key("enter")
    assert frame.name == "data"
