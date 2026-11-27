#!/usr/bin/env python3
"""app_sessions.py — the role chats open in the Claude desktop app, read from the app's own records on disk.

    python3 tools/app_sessions.py [<chat name, e.g. "Book - Editor">]   # the open role chats, one per line

WHAT IT READS

    The desktop app keeps one JSON record per Code-tab session under
    ~/Library/Application Support/Claude/claude-code-sessions/<account>/<org>/local_<id>.json (macOS), with its title,
    cwd, isArchived, cliSessionId (the transcript's uuid), spawnedFrom and scheduledTaskId. A scheduled task is stored as
    ~/.claude/scheduled-tasks/<taskId>/SKILL.md. Only records whose folder is this vault count. BOOK_APP_SESSIONS and
    BOOK_SCHEDULED_TASKS point the tests (or another platform's app folder) elsewhere.

    These are the app's files, not a published interface: if the app changes them, the checks that read them find
    nothing and say nothing (they never block on what they cannot read). Run `python3 tools/app_sessions.py` after an
    app update to see that it still lists your role chats.

START CARDS

    When a chat proposes a session (start_session with initiation "own_initiative"), the tool's result reads
    Proposed "<title>" (task_id: task_…), and the card waits in that chat until the author starts or dismisses it. The
    start cards still waiting are those results, in the transcripts of the vault's sessions active in the last week, not
    withdrawn and not resolved in any session record.
"""
import glob
import json
import os
import re
import sys
import time
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import bookconfig as B  # noqa: E402
import chats as C  # noqa: E402

VAULT = os.path.realpath(str(B.VAULT))
BASE = os.environ.get("BOOK_APP_SESSIONS") or os.path.expanduser("~/Library/Application Support/Claude/claude-code-sessions")
TASKS = os.environ.get("BOOK_SCHEDULED_TASKS") or os.path.expanduser("~/.claude/scheduled-tasks")
#: Claude Code names a folder's transcript directory after its path, each character other than a letter or digit a dash
PROJECT = os.environ.get("BOOK_PROJECT_TRANSCRIPTS") or os.path.join(C.PROJECTS, re.sub(r"[^A-Za-z0-9]", "-", VAULT))
STATE = B.HANDOFFS / "respawn"
PROPOSED = re.compile(r'Proposed \\?"(?P<title>[^"\\]+)\\?" \(task_id: (?P<task>task_[0-9a-f]+)\)')
WITHDRAWN = re.compile(r"Task (task_[0-9a-f]+) withdrawn")
TITLE = C.TITLE


def records(base=None):
    out = []
    for p in glob.glob(os.path.join(base or BASE, "*", "*", "local_*.json")):
        try:
            with open(p, encoding="utf-8") as fh:
                raw = fh.read()
            if os.path.basename(VAULT) not in raw:     # a record of another folder: no parse
                continue
            d = json.loads(raw)
        except (OSError, ValueError):
            continue
        cwd = str(d.get("cwd") or d.get("originCwd") or "") if isinstance(d, dict) else ""
        if cwd and os.path.realpath(cwd) == VAULT:      # the vault by its real path, a symlinked folder included
            out.append(d)
    return out


def is_open(r):
    return str(r.get("isArchived")).lower() != "true"


def retired(title):
    return bool(re.search(r"·\s*retired\b", str(title or "")))


def role_chats(chat, recs=None, open_only=True):
    """[(n, title, sessionId)] for the chats titled "<chat> #n…", open and not retired when open_only."""
    out = []
    for r in records() if recs is None else recs:
        m = TITLE.match(str(r.get("title") or ""))
        if not m or m.group("chat") != chat:
            continue
        if open_only and (not is_open(r) or retired(r.get("title"))):
            continue
        out.append((int(m.group("n")), str(r.get("title")), str(r.get("sessionId"))))
    return sorted(out)


def by_cli(uuid, recs=None):
    """The record of the session whose transcript is <uuid>.jsonl, or None."""
    u = str(uuid or "").replace("-", "")
    if not u:
        return None
    hits = [r for r in (records() if recs is None else recs) if str(r.get("cliSessionId") or "").replace("-", "") == u]
    return max(hits, key=lambda r: int(r.get("createdAt") or 0)) if hits else None


def task_exists(task_id):
    return os.path.exists(os.path.join(TASKS, task_id, "SKILL.md"))


def start_cards(recs=None, days=7, project=None, cache=None):
    """[(title, task_id, proposing local_id)] for the start cards still waiting on the author. A transcript only grows,
    so each is read from where the last call stopped (Handoffs/respawn/start_cards.json)."""
    recs = records() if recs is None else recs
    resolved = set()
    for r in recs:
        resolved.update((r.get("resolvedBackgroundTaskSuggestions") or {}).keys())
    cut = time.time() - days * 86400
    cache_p = str(STATE / "start_cards.json") if cache is None else cache
    try:
        with open(cache_p, encoding="utf-8") as fh:
            memo = json.load(fh)
    except (OSError, ValueError):
        memo = {}
    pb, wb = re.compile(PROPOSED.pattern.encode()), re.compile(WITHDRAWN.pattern.encode())
    gone, found, keep = set(), [], {}
    for r in recs:
        cli = str(r.get("cliSessionId") or "")
        p = os.path.join(project or PROJECT, cli + ".jsonl")
        try:
            if not cli or os.path.getmtime(p) < cut:
                continue
            size = os.path.getsize(p)
            m0 = memo.get(p) or {}
            off = m0.get("off", 0) if m0.get("off", 0) <= size else 0
            props, wd = (list(m0.get("props", [])), list(m0.get("gone", []))) if off else ([], [])
            if size > off:
                with open(p, "rb") as fh:
                    fh.seek(off)
                    data = fh.read()
                data = data[:data.rfind(b"\n") + 1]
                props += [[m.group("title").decode("utf-8", "replace"), m.group("task").decode()] for m in pb.finditer(data)]
                wd += [m.group(1).decode() for m in wb.finditer(data)]
                off += len(data)
        except OSError:
            continue
        keep[p] = {"off": off, "props": props, "gone": wd}
        gone.update(wd)
        found += [(t, k, str(r.get("sessionId"))) for t, k in props]
    if keep and keep != memo:           # nothing read, nothing written: a vault with no app records gets no cache file
        try:
            os.makedirs(os.path.dirname(cache_p), exist_ok=True)
            with open(cache_p, "w", encoding="utf-8") as fh:
                json.dump(keep, fh)
        except OSError:
            pass
    out, seen = [], set()
    for t, k, who in found:
        if k in resolved or k in gone or k in seen:
            continue
        seen.add(k)
        out.append((t, k, who))
    return out


if __name__ == "__main__":
    pre = sys.argv[1] if len(sys.argv) > 1 else C.PREFIX
    rs = records()
    print(f"{len(rs)} app session record(s) for {VAULT} under {BASE}")
    for r in rs:
        t = str(r.get("title") or "")
        if t.startswith(pre) and TITLE.match(t) and is_open(r) and not retired(t):
            print(f"{t} | {r.get('sessionId')}")
