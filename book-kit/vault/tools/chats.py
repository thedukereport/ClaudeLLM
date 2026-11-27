#!/usr/bin/env python3
"""chats.py — what the chat-respawn tools share: the role chats' titles, their transcripts, and the gate modes.

    import chats as C
    C.PREFIX                         "Book - "            (book.toml [chats] prefix)
    C.ROLES                          ["Editor", "QA", …]  (book.toml [chats] roles)
    C.chat_name("Editor")            "Book - Editor"
    C.TITLE.match(t)                 groups chat, n, rest for "Book - Editor #3 · retired"
    C.role_of_title(t)               "Editor" for "Book - Editor #3: Chapter 2", None for a title with no role
    C.session()                      this Claude Code session's id (CLAUDE_CODE_SESSION_ID)
    C.transcript(uuid)               ~/.claude/projects/*/<uuid>.jsonl, or None
    C.records(path)                  the transcript's JSON records, in order
    C.title_of(path)                 the session's newest title
    C.role_file(role)                Methodology/Rules — <Role>.md (a Path)
    C.handoff_file(role)             Handoffs/<Role>.md (a Path)
    C.stop(key, why, tool)           refuse (raise Refused) or warn, as book.toml [gates] says for `key`

WHY TITLES

    Claude Code stores each session's title in its transcript ("custom-title"). A role chat is titled
    "<prefix><Role> #<n>": the number counts up with each successor, and " · retired" is added when the chat hands
    off. Every gate here learns the session's role from that title, and says nothing for a session with no role in
    its title (a reading agent, a scheduled run, a chat you opened for something else). So the gates cost nothing
    outside the role chats.

WHY TRANSCRIPTS

    A gate cannot see the chat. It can read the transcript Claude Code writes to disk, line by line, as the session
    works. Each check here reads that file: what the session said, which files it read, which tools it called.
"""
import glob
import json
import os
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import bookconfig as B  # noqa: E402

_chats = B.CONFIG.get("chats", {})
PREFIX = _chats.get("prefix", "Book - ")
ROLES = list(_chats.get("roles", ["Editor", "QA", "Production", "Fact-checker", "Managing Editor", "Systems"]))
#: the roles that put work to the author in chat (the viewer check reads these)
TALK_TO_AUTHOR = set(_chats.get("talk_to_author", ["Editor", "QA", "Managing Editor"]))
PROJECTS = os.environ.get("BOOK_PROJECTS") or os.path.expanduser("~/.claude/projects")

TITLE = re.compile(r"^(?P<chat>" + re.escape(PREFIX) + r".+?) #(?P<n>\d+)\b(?P<rest>.*)$")


class Refused(PermissionError):
    pass


def chat_name(role):
    return PREFIX + role


def role_of_title(title):
    """The role a title names ("Book - Editor #20: Chapter 18" → "Editor"), or None. The role is the words after the
    prefix up to the number, a colon, a dash, a dot or the end."""
    t = str(title or "")
    if not t.startswith(PREFIX):
        return None
    m = re.match(r"([A-Za-z][A-Za-z -]*?)\s*(?:#\d+|:|—|–|·|\(|$)", t[len(PREFIX):])
    if not m:
        return None
    name = m.group(1).strip()
    norm = {r.lower().replace("-", " "): r for r in ROLES}
    return norm.get(name.lower().replace("-", " "))


def session():
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or ""


def transcript(uuid):
    if not uuid:
        return None
    p = glob.glob(os.path.join(PROJECTS, "*", f"{uuid}.jsonl"))
    return p[0] if p else None


def records(path):
    out = []
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except (OSError, TypeError):
        pass
    return out


def title_of(path):
    title = None
    for d in records(path):
        if d.get("type") == "custom-title" and d.get("customTitle"):
            title = d["customTitle"]
    return title


def role_of(path):
    return role_of_title(title_of(path))


def role_file(role):
    return B.METHODOLOGY / f"Rules — {role}.md"


def handoff_file(role):
    return B.HANDOFFS / f"{role}.md"


def stop(key, why, tool=""):
    """Refuse or warn, as book.toml [gates] says for `key` (every gate here starts at "warn")."""
    if B.gate_mode(key) == "refuse":
        raise Refused(why)
    print(f"WARNING ({key}{', ' + tool if tool else ''}) {why}", file=sys.stderr)


def write_jsonl(path, recs):
    with open(path, "w", encoding="utf-8") as fh:
        for d in recs:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    print(f"prefix {PREFIX!r}; roles {', '.join(ROLES)}; this session {session() or '(none)'}")
    p = transcript(session())
    print(f"transcript {p or '(not found)'}; title {title_of(p) if p else '—'}; role {role_of(p) if p else '—'}")
