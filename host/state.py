#!/usr/bin/python3
"""What the device may know of makiba: a few numbers, and one word per running task.

    {"waiting": 1, "landed": 7, "tasks": ["work", "wait", "rest"]}

waiting: the questions put to the person. landed: the merged pull requests that
makiba lists. tasks: "wait" has a question put to the person, "work" has a worker
at work, "rest" is any other. Nothing that makiba says is copied into the answer:
it holds these words and counts only.
"""
import json
import subprocess
import sys

NOT_RUNNING = ("queued", "completed", "abandoned", "failed")
AT_WORK = ("in_use", "review")


def rows(status, name):
    found = status[name]
    if not isinstance(found, list):
        raise ValueError(f"{name} is not a list")
    return [row for row in found if isinstance(row, dict)]


def answer(status):
    """The answer, from what `makiba status --json` says. It raises KeyError,
    TypeError or ValueError when that has another shape."""
    waiting = [row.get("task_id") for row in rows(status, "pending")
               if row.get("status") == "escalated"]
    working = [row.get("name") for row in rows(status, "terminals")
               if row.get("state") == "working"]
    merged = [row for row in rows(status, "pull_requests") if row.get("state") == "merged"]
    tasks = []
    for run in rows(status, "runs"):
        task, stage = run.get("task_id"), run.get("status")
        if not isinstance(task, str) or stage in NOT_RUNNING:
            continue
        if task in waiting:
            tasks.append("wait")
        elif stage in AT_WORK and f"w-{task}" in working:
            tasks.append("work")
        else:
            tasks.append("rest")
    return {"waiting": len(waiting), "landed": len(merged), "tasks": tasks}


def state(timeout=10):
    done = subprocess.run(
        ["makiba", "status", "--json"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        check=True,
    )
    return answer(json.loads(done.stdout))


def main():
    try:
        print(json.dumps(state()))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError, RecursionError):
        sys.exit("state: makiba did not answer")  # why may hold private words


if __name__ == "__main__":
    main()
