#!/usr/bin/env python3
"""inbox_wake.py — at the end of a turn, warns a session that put an item in another role's Inbox and sent no message
that turn. Warn only: nothing is refused.

    python3 tools/inbox_wake.py <transcript.jsonl>   # what the Stop hook would warn, for one session
    python3 tools/inbox_wake.py --test

WHAT IT READS

    The session's transcript since its last incoming message. A post is an Edit or Write to another role's
    Handoffs/<Role>.md that adds a line starting "- " or "### " inside its "## Inbox" section (closing an item, which
    changes a line, is no post); or a Bash command that runs tools/inbox_post.py with --write, or appends (>>) to
    another role's hand-off file. A post is answered by any session message sent after it in the same turn.

    tools/claude-hook-recommends.sh (the Stop hook) runs it and prints each finding as a warning line, with the message
    to send. Why: see tools/inbox_post.py.
"""
import difflib
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import chats as C  # noqa: E402

SENDS = ("SendMessage", "mcp__ccd_session_mgmt__send_message")
HANDOFF = re.compile(r"Handoffs/([^/\"'\n]+?)\.md")


def _norm(r):
    return re.sub(r"[-\s]+", " ", str(r or "")).strip().lower()


def _incoming(d):
    if d.get("type") != "user":
        return False
    c = (d.get("message") or {}).get("content")
    if isinstance(c, str):
        return bool(c.strip())
    return any(isinstance(x, dict) and x.get("type") == "text" for x in c or [])


def _new_items(old, new):
    olds = [l.strip() for l in str(old or "").split("\n") if l.strip()]

    def changed_only(l):
        return any(l.startswith(o[:40]) or o.startswith(l[:40]) or difflib.SequenceMatcher(None, o, l).ratio() > 0.6
                   for o in olds)
    return [l.strip() for l in str(new or "").split("\n") if re.match(r"\s*(?:- |### )\S", l) and not changed_only(l.strip())]


def _in_inbox(file_text, snippet):
    i = file_text.find(snippet.strip()[:120]) if snippet.strip() else -1
    if i < 0:
        return False
    heads = list(re.finditer(r"^## .*$", file_text[:i], re.M))
    return bool(heads) and bool(re.match(r"##\s+Inbox\b", heads[-1].group(0)))


def posts_unanswered(recs, in_inbox=None):
    """[(role, the item's first words)] for each post this turn with no message sent after it."""
    in_inbox = in_inbox or _in_inbox
    recs = list(recs)
    title = None
    for d in recs:
        if d.get("type") == "custom-title" and d.get("customTitle"):
            title = d["customTitle"]
    me = _norm(C.role_of_title(title) or "")
    start = max((i for i, d in enumerate(recs) if _incoming(d)), default=-1)
    pending = []
    for d in recs[start + 1:]:
        if d.get("type") != "assistant":
            continue
        for c in (d.get("message") or {}).get("content") or []:
            if not isinstance(c, dict) or c.get("type") != "tool_use":
                continue
            name, inp = c.get("name"), c.get("input") or {}
            if name in SENDS:
                pending = []
                continue
            if name in ("Edit", "Write"):
                p = str(inp.get("file_path", ""))
                m = HANDOFF.search(p)
                if not m or _norm(m.group(1)) == me:
                    continue
                new = inp.get("new_string") if name == "Edit" else inp.get("content")
                items = _new_items(inp.get("old_string", "") if name == "Edit" else "", new)
                try:
                    text = open(p, encoding="utf-8").read()
                except OSError:
                    text = str(new or "")
                items = [x for x in items if in_inbox(text, x)]
                if items:
                    pending.append((m.group(1), items[0][:160]))
            elif name == "Bash":
                cmd = str(inp.get("command", ""))
                m = re.search(r"inbox_post\.py\s+[\"']?([^\"'\s]+(?: Editor)?)[\"']?", cmd)
                if m and "--write" in cmd:
                    pending.append((m.group(1), "an item posted with tools/inbox_post.py"))
                    continue
                for m in re.finditer(r">>\s*[\"']?[^\"'\n]*Handoffs/([^/\"'\n]+?)\.md", cmd):
                    if _norm(m.group(1)) != me:
                        pending.append((m.group(1), "an item appended by shell"))
    return pending


def warning(pending):
    if not pending:
        return ""
    import inbox_post
    out = []
    for role, item in pending:
        try:
            how, _note = inbox_post.wake(role)
        except Exception:  # noqa: BLE001
            how = "message"
        if how != "message":
            continue
        out.append(f"You put an item in the Inbox of Handoffs/{role}.md (\"{item}\") and sent no message this turn. "
                   f"{C.chat_name(role)} wakes by message (tools/role-wake.json): send it now, SendMessage to its live "
                   f"session: \"a new item in the Inbox of Handoffs/{role}.md: {item}\"")
    return ("Inbox wake check (warn only): " + " | ".join(out)) if out else ""


def test():
    def asst(*uses):
        return {"type": "assistant", "message": {"content": [dict(type="tool_use", **u) for u in uses]}}
    title = {"type": "custom-title", "customTitle": C.chat_name("Editor") + " #3"}
    msg = {"type": "user", "message": {"content": "do the thing"}}
    fc = "/vault/Handoffs/Fact-checker.md"
    edit = {"name": "Edit", "input": {"file_path": fc, "old_string": "## Inbox\n",
                                      "new_string": "## Inbox\n\n- 2026-01-05 · from Book - Editor #3: read the Ch02/L14 date"}}
    yes = lambda text, s: True  # noqa: E731
    cases = [
        ("an Inbox post, no message", [title, msg, asst(edit)], True),
        ("an Inbox post, then a message", [title, msg, asst(edit), asst({"name": "SendMessage", "input": {}})], False),
        ("a message, then the post", [title, msg, asst({"name": "SendMessage", "input": {}}), asst(edit)], True),
        ("inbox_post.py --write, no message",
         [title, msg, asst({"name": "Bash", "input": {"command": "python3 tools/inbox_post.py \"Fact-checker\" --from x --text y --write"}})], True),
        ("inbox_post.py dry run", [title, msg, asst({"name": "Bash", "input": {"command": "python3 tools/inbox_post.py Systems --from x --text y"}})], False),
        ("its own hand-off", [{"type": "custom-title", "customTitle": C.chat_name("Fact-checker") + " #9"}, msg, asst(edit)], False),
        ("closing an item", [title, msg, asst({"name": "Edit", "input": {"file_path": fc, "old_string": "- item one",
                                                                        "new_string": "- item one (DONE)"}})], False),
        ("a post in an earlier turn", [title, asst(edit), msg], False),
    ]
    bad = 0
    for name, recs, want in cases:
        got = bool(posts_unanswered(recs, in_inbox=yes))
        bad += got != want
        print(f"{'ok ' if got == want else 'BAD'}  {'warns' if got else 'quiet'}: {name}")
    text = "WORKING: nothing\n\n## Next session, in order\n\n1. x\n\n## Inbox\n\n- 2026-01-05 · from y: z\n"
    ok = _in_inbox(text, "- 2026-01-05 · from y: z") and not _in_inbox(text, "1. x")
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'}  the Inbox section is found, and a line outside it is not in it")
    return 1 if bad else 0


def main(argv):
    if "--test" in argv:
        return test()
    if not argv:
        print(__doc__.split("WHAT IT READS")[0].strip())
        return 2
    w = warning(posts_unanswered(C.records(argv[0])))
    print(w or "no Inbox post without its message")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
