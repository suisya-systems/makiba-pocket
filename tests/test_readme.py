from pathlib import Path


def test_readme_names_the_project():
    assert Path("README.md").read_text(encoding="utf-8").startswith("# makiba-pocket\n")
