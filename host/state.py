#!/usr/bin/python3
"""What the device may know of makiba: a few numbers, and one word per running task.

    {"waiting": 1, "landed": 7, "tasks": ["work", "wait", "rest"], "asks": [12]}

waiting: the questions put to the person. landed: the merged pull requests that
makiba lists. tasks: "wait" has a question put to the person, "work" has a worker
at work, "rest" is any other. asks: the ids of the pending entries the device may
answer (pocket-host `answer` checks an id with the same function). Nothing that
makiba says is copied into the answer: it holds these words, counts and ids only.
"""
import json
import subprocess
import sys

NOT_RUNNING = ("queued", "completed", "abandoned", "failed")
AT_WORK = ("in_use", "review")
MOST_ID = 10**18  # an id has at most 18 digits: pocket-host's command takes no more


def rows(status, name):
    found = status[name]
    if not isinstance(found, list):
        raise ValueError(f"{name} is not a list")
    return [row for row in found if isinstance(row, dict)]


def answerable(status):
    """The ids of the pending entries the device may answer, in order: questions put
    to the person, and not a stop of a range. A merge, a prompt or an entry of a
    range never is; nor is any entry when makiba does not say whether it is a stop
    of a range (a makiba without those keys). It raises as answer does."""
    ids = []
    for row in rows(status, "pending"):
        number = row.get("id")
        if (row.get("kind") == "question" and row.get("status") == "escalated"
                and "range_id" in row and row["range_id"] is None
                and "stop_line" in row and row["stop_line"] is None
                and type(number) is int and 0 < number < MOST_ID):
            ids.append(number)
    return sorted(set(ids))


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
    return {"waiting": len(waiting), "landed": len(merged), "tasks": tasks,
            "asks": answerable(status)}


def status(timeout=10):
    """What `makiba status --json` says, parsed. It raises OSError,
    subprocess.SubprocessError or ValueError when makiba does not answer."""
    done = subprocess.run(
        ["makiba", "status", "--json"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        timeout=timeout,
        check=True,
    )
    return json.loads(done.stdout)


def state(timeout=10):
    return answer(status(timeout))


def main():
    try:
        print(json.dumps(state()))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, ValueError, RecursionError):
        sys.exit("state: makiba did not answer")  # why may hold private words


if __name__ == "__main__":
    main()
