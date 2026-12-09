"""The PC back end: a key script in, PNG files out.

    python3 -m pocket.pc SCRIPT OUT_DIR

One step a line: a key (docs/apps.md; the space key is written "space"),
"type TEXT" for each character of TEXT, "shot NAME" to write OUT_DIR/NAME.png,
or a comment that starts with "# ". An empty line is skipped.
"""
import sys
from pathlib import Path

from pocket.frame import Frame


def run(frame, script, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for line in script.splitlines():
        step, _, rest = line.partition(" ")
        if not line.strip() or line.startswith("# "):
            continue
        if step == "type":
            for char in rest:
                frame.key(char)
        elif step == "shot":
            frame.image().save(out / f"{rest}.png")
        else:
            key = line.strip()
            frame.key(" " if key == "space" else key)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python3 -m pocket.pc SCRIPT OUT_DIR")
    run(Frame(), Path(sys.argv[1]).read_text(encoding="utf-8"), sys.argv[2])
