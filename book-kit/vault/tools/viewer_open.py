#!/usr/bin/env python3
"""viewer_open.py — a file put to the author for an ok opens in the side viewer, or reaches the author by SendUserFile
with its full path as a link; a file left unopened is the next turn's first tool call.

    python3 tools/viewer_open.py --check <transcript.jsonl>     # the findings for the transcript's last turn
    python3 tools/viewer_open.py --test

WHY

    In the Claude desktop app, `show_pane` (pane "file") opens a file in the side viewer, where the author can read it
    and edit it in place. It answers "This session isn't open in any window right now" when the chat is not on the
    author's screen, and then nothing opens. In the system this kit comes from, three files in a row waited on the
    author that way, and the author had to ask for each. Two roads reach the author: the viewer, or SendUserFile with
    the file's full path as a link in the reply; and a file the last turn could not open is the next turn's first call.

WHAT IT FINDS (in the roles that talk to the author: book.toml [chats] talk_to_author)

    1. At the end of a turn: a file the turn put to the author (a show_pane "file" call, or a path in the closing text
       whose file name says "for your ok") that no show_pane in the turn opened ("Showing the file pane"), unless the
       turn sent it with SendUserFile and the closing text gives its full path as a link ([name](/full/path)).
    2. A turn after one that left such a file unopened, whose first tool call is not show_pane on that file.

    A file whose first lines say WITHDRAWN or ANSWERED with a date, or that no longer exists, waits on nobody.
    Read by the Stop hook (tools/claude-hook-recommends.sh). Mode: book.toml [gates] stop_viewer_open, "warn" (the
    default: a warning line) or "refuse" (the turn's end is blocked once, so the chat shows the file; the second stop
    in the same turn only warns, so a false finding never traps a chat).
"""
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import chats as C  # noqa: E402

OPENED = "Showing the file pane"
NO_WINDOW = "isn't open in any window"
FOR_OK = re.compile(r"(/[^\n)\]`\"<>]*?for (?:your|the author's|his|her|their) ok[^\n)\]`\"<>]*?\.md)", re.I)
CLOSED = re.compile(r"^[\s>*_#-]*(?:WITHDRAWN|ANSWERED)\b[\s*_:—–-]*\d{4}-\d{2}-\d{2}")
FIX = ("send it now with SendUserFile (files: [its full path], display \"render\") and give its full path as a link in "
       "your reply, and call show_pane (pane \"file\") on it again at the next turn")


def _is_prompt(d):
    if d.get("type") != "user":
        return False
    c = (d.get("message") or {}).get("content")
    return isinstance(c, str) or (isinstance(c, list) and not any(isinstance(x, dict) and x.get("type") == "tool_result" for x in c))


def turns(records):
    out, cur = [], []
    for d in records:
        if _is_prompt(d):
            if cur:
                out.append(cur)
            cur = [d]
        else:
            cur.append(d)
    if cur:
        out.append(cur)
    return out


def _result_text(x):
    t = x.get("content")
    return t if isinstance(t, str) else " ".join(str(y.get("text") or "") for y in t or [] if isinstance(y, dict))


def calls(turn):
    """[(name, input, result text)] for each tool call of the turn, in order."""
    uses, res = [], {}
    for d in turn:
        c = (d.get("message") or {}).get("content")
        for x in c if isinstance(c, list) else []:
            if isinstance(x, dict) and x.get("type") == "tool_use":
                uses.append(x)
            elif isinstance(x, dict) and x.get("type") == "tool_result":
                res[x.get("tool_use_id")] = _result_text(x)
    return [(u.get("name") or "", u.get("input") or {}, res.get(u.get("id"), "")) for u in uses]


def closing_text(turn):
    out = []
    for d in turn:
        if d.get("type") == "assistant":
            for x in (d.get("message") or {}).get("content") or []:
                if isinstance(x, dict) and x.get("type") == "text":
                    out.append(str(x.get("text") or ""))
    for name, inp, _r in calls(turn):
        if name.endswith("wrap_up"):
            out.append(str(inp.get("recap") or "") + " " + str(inp.get("ask") or ""))
    return "\n".join(out)


def _show(name, inp):
    return name.endswith("show_pane") and str(inp.get("pane") or "") == "file" and inp.get("path")


def turn_files(turn, text=""):
    """{path: (opened, sent, linked)} for each file the turn put to the author."""
    cs = calls(turn)
    text = text or closing_text(turn)
    paths = [str(inp["path"]) for n, inp, _r in cs if _show(n, inp)] + [m.group(1) for m in FOR_OK.finditer(text)]
    out = {}
    for p in dict.fromkeys(paths):
        opened = any(_show(n, inp) and str(inp["path"]) == p and OPENED in r for n, inp, r in cs)
        sent = any(n == "SendUserFile" and any(os.path.basename(str(f)) == os.path.basename(p) for f in inp.get("files") or [])
                   for n, inp, _r in cs)
        linked = any(f"]({x}" in text or f"](<{x}" in text for x in (p, p.replace(" ", "%20")))
        out[p] = (opened, sent, linked)
    return out


def settled(path):
    """True when the file no longer waits on the author: gone from disk, or marked WITHDRAWN or ANSWERED with a date
    in its first lines."""
    if path and not os.path.exists(str(path)):
        return True
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            head = [l for l in (fh.readline() for _ in range(12)) if l.strip()][:4]
    except OSError:
        return False
    return any(CLOSED.match(l) for l in head)


def unopened(turn, text=""):
    return [p for p, (o, s, l) in turn_files(turn, text).items() if not o and not (s and l) and not settled(p)]


def left_waiting(turn):
    return [p for p, (o, _s, _l) in turn_files(turn).items() if not o and not settled(p)]


def findings(records, text=""):
    """[(path, finding)] for the transcript's last turn."""
    ts = turns(records)
    if not ts:
        return []
    last = ts[-1]
    out = [(p, f"a file put to {C.B.AUTHOR} for an ok did not open in the side viewer and was not sent with its full "
               f"path as a link: " + FIX) for p in unopened(last, text)]
    if len(ts) > 1:
        cs = calls(last)
        first = cs[0] if cs else None
        for p in left_waiting(ts[-2]):
            if p in [q for q, _ in out]:
                continue
            if not (first and _show(first[0], first[1]) and str(first[1]["path"]) == p):
                out.append((p, "the last turn left this file unopened in the side viewer, and this turn's first tool call "
                               "was not show_pane on it: call show_pane (pane \"file\") on it first; if no window is "
                               "open, " + FIX))
    return out


def stop_findings(text, transcript, role):
    if role not in C.TALK_TO_AUTHOR or not transcript or not os.path.exists(transcript):
        return []
    return findings(C.records(transcript), text)


def warning(fs):
    return "Viewer check: " + " | ".join(f"{os.path.basename(p)}: {w}" for p, w in fs)


def test():
    import tempfile
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "Ch02 L14 date for your ok 2026-01-05.md")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("# Ch02/L14\n\nProposed: …\n")
        nowin = "This session isn't open in any window right now, so its view was left alone."

        def turn(*items, text="Here it is."):
            recs = [{"type": "user", "message": {"content": "go"}}]
            for k, (name, inp, res) in enumerate(items):
                recs.append({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": f"t{k}", "name": name, "input": inp}]}})
                recs.append({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": f"t{k}", "content": res}]}})
            recs.append({"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}})
            return recs
        show = ("mcp__ccd_view__show_pane", {"pane": "file", "path": f})
        sent = ("SendUserFile", {"files": [f], "status": "normal"}, "sent")
        ok_(findings(turn(show + (nowin,))), "show_pane found no window, and nothing else: a finding")
        ok_(not findings(turn(show + ("Showing the file pane.",))), "the file opened: none")
        ok_(not findings(turn(show + (nowin,), sent, text=f"It is in [the file]({f.replace(' ', '%20')}).")),
            "no window, then SendUserFile and the full path as a link: none")
        ok_(findings(turn(show + (nowin,), sent, text="It is in the viewer.")), "SendUserFile without the path as a link: a finding")
        ok_(findings(turn(text=f"Your ok on {f}?")), "a for-your-ok path in the reply with no show_pane: a finding")
        two = turn(show + (nowin,), sent, text=f"[x]({f})") + turn(("Bash", {"command": "ls"}, ""), show + ("Showing the file pane.",))
        ok_(any("first tool call" in w for _p, w in findings(two)), "a file left unopened, the next turn's first call another: a finding")
        two = turn(show + (nowin,)) + turn(show + ("Showing the file pane.",))
        ok_(not [w for _p, w in findings(two) if "first tool call" in w], "the next turn opens it first: none")
        with open(f, "w", encoding="utf-8") as fh:
            fh.write("**WITHDRAWN 2026-01-05:** the author answered in chat.\n")
        ok_(not findings(turn(show + (nowin,))), "a file marked WITHDRAWN with a date waits on nobody")
    return 1 if bad else 0


def main(argv):
    if "--test" in argv:
        return test()
    if "--check" in argv:
        fs = findings(C.records(argv[argv.index("--check") + 1]))
        print(warning(fs) if fs else "ok")
        return 0
    print(__doc__.split("WHY")[0].strip())
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
