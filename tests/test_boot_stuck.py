"""A version that hangs while starting, outside a trial, must not keep a fix out."""
from test_boot import ROOT, wait, world  # noqa: F401  (world is a fixture)

HANG = "import time\ntime.sleep(10000)\n"


def frame():
    return (ROOT / "pocket" / "frame.py").read_text(encoding="utf-8")


def test_a_first_version_that_hangs_is_replaced_by_its_fix(world):  # noqa: F811
    world.commit("v2", {"pocket/frame.py": HANG})
    world.git("fetch", "-q", str(world.hub), "main:main", cwd=world.clone)
    world.start(limit=3)
    # The trial fails; with nothing else there, the same version is run again.
    wait(lambda: world.record("bad") is not None, "the first version is refused")
    fixed = world.commit("v3", {"pocket/frame.py": frame()})
    world.runs("v3")
    world.good(fixed)


def test_a_good_version_that_now_hangs_is_replaced_by_a_new_one(world):  # noqa: F811
    flag = world.shared / "hang"
    hangs_if_told = (
        "import os, time\n"
        "if os.path.exists(os.path.join(os.environ['STAND_IN'], 'hang')):\n"
        "    time.sleep(10000)\n"
    )
    first = world.commit("v2", {"pocket/frame.py": hangs_if_told + frame()})
    world.git("fetch", "-q", str(world.hub), "main:main", cwd=world.clone)
    world.start(limit=3)
    world.runs("v2")
    world.good(first)
    world.stop()
    flag.write_text("")
    world.start(limit=3)
    fixed = world.commit("v3", {"pocket/frame.py": frame()})
    world.runs("v3")
    world.good(fixed)
