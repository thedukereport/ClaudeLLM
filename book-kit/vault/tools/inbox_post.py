#!/usr/bin/env python3
"""inbox_post.py — appends one item to a role's Inbox and prints the message that wakes the role.

    python3 tools/inbox_post.py "Fact-checker" --from "Book - Editor #3" --text "<the item>"           # dry run
    python3 tools/inbox_post.py "Fact-checker" --from "Book - Editor #3" --text-file <f> --write     # append it

WHY

    A role chat acts only on a turn: the author's typing, a message from another session, or a scheduled run. An item
    in a hand-off file's Inbox is a record; nobody reads it until something wakes the role. In the system this kit
    comes from, a read request sat a day in the Fact-checker's Inbox because no message went with it. So the post and
    the message go together: this command appends the item and prints the message; the writing chat sends it the same
    turn (a script cannot send a session message). tools/inbox_wake.py warns at the end of a turn that posted an item
    and sent none.

WHAT IT DOES

    1. Appends "- <date> · from <who>: <the item>" to the "## Inbox" section of Handoffs/<Role>.md. Nothing else in the
       file changes.
    2. Prints how the role wakes (tools/role-wake.json) and the message to send: SendMessage to the role's live session.
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import bookconfig as B  # noqa: E402
import chats as C  # noqa: E402

WAKE = TOOLS / "role-wake.json"


def wake(role):
    """(how the role wakes, its note) from tools/role-wake.json."""
    r = json.loads(WAKE.read_text(encoding="utf-8"))["roles"].get(role) or {}
    return r.get("wakes", "message"), r.get("note", "")


def wake_lines():
    d = json.loads(WAKE.read_text(encoding="utf-8"))["roles"]
    msg = [r for r, v in d.items() if v.get("wakes") == "message"]
    awake = [r for r, v in d.items() if v.get("wakes") != "message"]
    return [f"Awake (a scheduled run or watcher reads its Inbox): {', '.join(awake) or 'none'}",
            f"Wake only by message: {', '.join(msg) or 'none'}",
            "An Inbox item to a role that wakes by message needs a message the same turn (tools/inbox_post.py prints it)."]


def append(path, line):
    lines = path.read_text(encoding="utf-8").split("\n")
    at = next((i for i, l in enumerate(lines) if re.match(r"##\s+Inbox\s*$", l.strip())), None)
    if at is None:
        lines += ["", "## Inbox", "", line]
    else:
        end = next((j for j in range(at + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
        while end > at + 1 and not lines[end - 1].strip():
            end -= 1
        lines.insert(end, line)
    import vaultlog
    vaultlog.write_file(path, "\n".join(lines).rstrip("\n") + "\n", tool="tools/inbox_post.py", why="an Inbox item",
                        backup=False)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("role", help="the hand-off file's name: Fact-checker, Systems, Managing Editor, Editor, …")
    ap.add_argument("--from", dest="who", required=True, help="the writer, e.g. \"Book - Editor #3\"")
    ap.add_argument("--text")
    ap.add_argument("--text-file")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    path = C.handoff_file(a.role)
    if not path.exists():
        print(f"REFUSED: no hand-off file {path}. Nothing written.")
        return 1
    text = a.text or (Path(a.text_file).read_text(encoding="utf-8") if a.text_file else "")
    text = " ".join(text.split())
    if not text:
        print("REFUSED: --text or --text-file is needed. Nothing written.")
        return 1
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    line = f"- {day} · from {a.who}: {text}"
    how, note = wake(a.role)
    if a.write:
        append(path, line)
        print(f"Appended to the Inbox of {path}:\n  {line[:300]}")
    else:
        print(f"Dry run; nothing written. Add --write. The line:\n  {line[:300]}")
    print("")
    print(f"{C.chat_name(a.role)} wakes by {how}" + (f" ({note})" if note else "") + ".")
    if how == "message":
        print("NOW, THIS TURN: send the message. Find the role's live session (list_sessions), then SendMessage to it:")
        print(f"  \"From {a.who}: a new item in the Inbox of {path}, dated {day}: {text[:400]}\"")
        print("Until that message goes, the role does not know the item is there.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
