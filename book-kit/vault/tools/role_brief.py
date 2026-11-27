#!/usr/bin/env python3
"""role_brief.py — the one-page start brief a role session reads first, and the start message for a new role chat.

    python3 tools/role_brief.py <Role>                    # the start brief, for the session that has just started
    python3 tools/role_brief.py <Role> --inbox 20         # up to 20 open Inbox items (default 12)
    python3 tools/role_brief.py <Role> --no-rebuild       # leave Methodology/Known Traps/ as it is
    python3 tools/role_brief.py <Role> --start-message --task "<task>" --title "Book - <Role> #k" [--except <id>]
                                                          # the first message of a new role chat: the start steps first,
                                                          # then the task; refused when #k is already held

WHY ONE SOURCE FOR EVERY START

    In the system this kit comes from, each retiring chat once wrote its successor's first message by hand, and each
    wrote a different list: one named the core rules and the hand-off and left out the role's own rule file, and the
    new Editor put three cards before the author before it had read the Editor's rules. Since then every start message
    comes from this command and no other place, so a fix to the start steps reaches every role at once.

WHAT THE BRIEF READS (it writes only Methodology/Known Traps/, through tools/yr_sleep.py)

    - Handoffs/<Role>.md: line 1 (WORKING), the items of "## Next session, in order", and the open Inbox items;
    - the card store (tools/cards.py): this role's cards in status yours, approved and held, each hold with its reason;
    - tools/role-wake.json: how each role wakes, so an Inbox item goes with a message;
    - tools/role-ownership.json: the files this role writes;
    - Methodology/Known Traps/<Role>.md, rebuilt just before it prints from Methodology/You're Right Log.md;
    - and it ends by sending the session to its role file, Methodology/Rules — <Role>.md, with that file's headings.
"""
import argparse
import json
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import bookconfig as B  # noqa: E402
import chats as C  # noqa: E402

CUT = 220
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
CLOSED = re.compile(r"~~|\b(?:DONE|CLOSED|ANSWERED|WITHDRAWN)\b")


def cut(s, n=CUT):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def rel(p):
    try:
        return str(Path(p).relative_to(B.VAULT))
    except ValueError:
        return str(p)


def rule_box(role):
    """The box at the top of the role file, word for word: a section whose heading says "Before every", up to the next
    rule (---) or heading; [] when the file has none. A new session reads it before anything else."""
    f = C.role_file(role)
    if not f.exists():
        return []
    lines = f.read_text(encoding="utf-8").split("\n")
    at = next((i for i, l in enumerate(lines) if l.startswith("## ") and re.search(r"before every", l, re.I)), None)
    if at is None:
        return []
    end = next((j for j in range(at + 1, len(lines)) if lines[j].strip() == "---" or lines[j].startswith("## ")), len(lines))
    return lines[at:end]


def start_message(role, task=""):
    chat = C.chat_name(role)
    box = rule_box(role)
    lines = ([f"You are {chat}. First, the box at the top of your role file, in full:", ""] + box +
             ["", "Then, before any task, in this order:"] if box else [f"You are {chat}. Before any task, in this order:"])
    lines += [
        f"1. Run `python3 tools/role_brief.py \"{role}\"` and read what it prints (its FIRST ACT comes first).",
        f"2. Read {rel(C.role_file(role))} whole, with the Read tool from line 1. tools/cards.py warns about (or refuses) "
        "a card from a role session that has not (tools/role_read_gate.py).",
        f"3. Read {rel(C.handoff_file(role))}: line 1 (WORKING), \"Next session, in order\" and the open Inbox.",
        "4. In your first reply, before any work, write the five-line start recap as one message, each line starting "
        f"with its label: \"Role: {chat} #<n>\"; \"Task: <your one task>\"; \"Rules: §N.k, … (the rules the task touches, "
        "one phrase each)\"; \"First step: <what you do first>\"; \"Blocking: <what blocks you, or nothing>\" (Standing "
        "Rules §2.9; tools/start_recap.py). Also pass the five lines to `python3 tools/start_recap.py say <<'EOF' … EOF` "
        "in the same response: Claude Code may save a reply's text only as a one-line summary, and the say call is saved whole.",
        "5. Pass each record a gate reads to its say command, which prints it back whole: the five lines to "
        "`python3 tools/start_recap.py say`, a prose list to `python3 tools/say.py prose`.",
        "Then the task" + (":" if task else ": the next item in your hand-off."),
    ]
    if task:
        lines.append(task)
    return "\n".join(lines)


def rebuild_traps():
    try:
        import contextlib
        import io
        import yr_sleep
        with contextlib.redirect_stdout(io.StringIO()):
            yr_sleep.run(write=True)
        return "Known Traps rebuilt now from Methodology/You're Right Log.md (tools/yr_sleep.py)."
    except Exception as e:  # noqa: BLE001
        return f"Known Traps NOT rebuilt ({type(e).__name__}: {str(e)[:160]}); the file below may be stale."


def handoff_parts(role, text=None):
    """(WORKING line, the queue: the items of "## Next session, in order", the open Inbox items)."""
    if text is None:
        p = C.handoff_file(role)
        text = p.read_text(encoding="utf-8") if p.exists() else ""
    lines = text.split("\n")
    working = lines[0] if lines else ""
    sections, cur = {}, None
    for ln in lines[1:]:
        if ln.startswith("## "):
            cur = ln[3:].strip()
            sections[cur] = []
        elif cur is not None:
            sections[cur].append(ln)

    def items(body):
        out = []
        for ln in body:
            if re.match(r"\s{0,3}(?:\d+[.)]|[-*])\s+(?!<!--)\S", ln):
                out.append(ln.strip())
            elif out and ln.startswith("   ") and ln.strip():
                out[-1] += " " + ln.strip()
        return out
    queue = next((items(b) for h, b in sections.items() if re.match(r"Next session\b", h, re.I)), [])
    inbox = [it for h, b in sections.items() if re.match(r"Inbox\b", h, re.I) for it in items(b) if not CLOSED.search(it)]
    inbox.sort(key=lambda it: max(DATE.findall(it[:120]), default=""), reverse=True)
    return working, queue, inbox


def card_parts(role):
    try:
        import cards
    except Exception:  # noqa: BLE001
        return {}
    now = cards.fold()
    mine = {}
    for cid, c in now.items():
        st = c.get("status")
        if st not in ("yours", "approved", "held"):
            continue
        if role.lower() in str(c.get("_by") or "").lower() or role.lower() in str(c.get("heldBy") or "").lower():
            mine[cid] = (st, c)
    return mine


def writes(role):
    try:
        d = json.loads((TOOLS / "role-ownership.json").read_text(encoding="utf-8"))
        return d.get("roles", {}).get(role, [])
    except (OSError, ValueError):
        return []


def brief(role, inbox_n=12, rebuild=True):
    out = []
    p = out.append
    chat = C.chat_name(role)
    p(f"START BRIEF — {chat} (tools/role_brief.py; then read {rel(C.role_file(role))} whole, then {rel(C.handoff_file(role))})")
    p("")
    p("FIRST ACT, before anything else: if another session started this one, call detach_session with \"self\"")
    p("  (mcp__ccd_session_mgmt__detach_session; load it with ToolSearch first), so this session moves to top level and")
    p("  archiving the retired chat that started it never archives this one (Standing Rules §2.8).")
    p("")
    if role in C.TALK_TO_AUTHOR:
        p(f"EACH TURN: a file you put to {B.AUTHOR} for an ok opens in the side viewer (show_pane, pane \"file\"). When it")
        p("  answers that the session isn't open in any window, send the file with SendUserFile and give its full path as")
        p("  a link; the next turn's first tool call is show_pane on that file (tools/viewer_open.py, read by the Stop hook).")
        p("")
    try:
        import inbox_post
        p("HOW EACH ROLE WAKES (tools/role-wake.json):")
        for ln in inbox_post.wake_lines():
            p("  " + ln)
    except Exception as e:  # noqa: BLE001
        p(f"HOW EACH ROLE WAKES: tools/role-wake.json unreadable ({e})")
    w = writes(role)
    if w:
        p(f"YOU WRITE (tools/role-ownership.json, from Methodology/Roles.md): {', '.join(w)}; plus the shared places.")
    p("")
    working, queue, inbox = handoff_parts(role)
    p(f"WORKING ({rel(C.handoff_file(role))} line 1):")
    p("  " + cut(working or "(no hand-off file)", 400))
    p("")
    mine = card_parts(role)
    for st, label in (("yours", "On the desk or waiting for its last checks (status yours)"),
                      ("approved", "Approved, to clear to Production"), ("held", "Held, and why")):
        rows = [(cid, c) for cid, (s, c) in sorted(mine.items()) if s == st]
        p(f"{label}: {len(rows)}")
        for cid, c in rows:
            why = c.get("heldReason") or ""
            p(f"  - {cid} v{c.get('_version')} {c.get('chapter', '')}" + (f": {cut(str(why), 160)}" if why else ""))
    p("")
    p(f"Next session, in order ({len(queue)} item(s)):")
    for q in queue[:15]:
        p("  " + cut(q))
    if len(queue) > 15:
        p(f"  … {len(queue) - 15} more in the hand-off file")
    p("")
    p(f"Open Inbox items, newest first: {len(inbox)} (showing {min(len(inbox), inbox_n)})")
    for it in inbox[:inbox_n]:
        p("  " + cut(it))
    p("")
    if rebuild:
        p(rebuild_traps())
    traps = B.METHODOLOGY / "Known Traps" / f"{role}.md"
    if traps.exists():
        p(f"Known Traps ({rel(traps)}):")
        for ln in traps.read_text(encoding="utf-8").strip().split("\n"):
            if ln.strip():
                p("  " + ln)
    p("")
    rf = C.role_file(role)
    p(f"NEXT: read {rel(rf)} whole, with the Read tool from line 1. tools/cards.py warns about (or refuses) a card from")
    p("  a role session that has not (tools/role_read_gate.py). Its rules:")
    if rf.exists():
        for ln in rf.read_text(encoding="utf-8").split("\n"):
            if re.match(r"^#{2,3}\s", ln):
                p("  " + cut(ln, 160))
    else:
        p("  (no such file)")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("role")
    ap.add_argument("--inbox", type=int, default=12)
    ap.add_argument("--no-rebuild", action="store_true")
    ap.add_argument("--start-message", action="store_true")
    ap.add_argument("--task", default="")
    ap.add_argument("--title", default="", help="with --start-message: the new chat's title; refused when it is held")
    ap.add_argument("--except", dest="keep", action="append", default=[])
    a = ap.parse_args(argv)
    import handoff
    role = handoff.role_of(a.role)
    if a.start_message:
        why = ""
        if a.title:
            try:
                why = handoff.seat_refusal(C.chat_name(role), keep=a.keep, title=a.title)
            except Exception as e:  # noqa: BLE001
                print(f"(the duplicate check did not run: {type(e).__name__}: {str(e)[:120]})", file=sys.stderr)
        else:
            print(f"(no --title: the duplicate check needs the successor's title, e.g. --title \"{C.chat_name(role)} #4\")",
                  file=sys.stderr)
        if why:
            print(f"REFUSED: {why}. No start message written.")
            return 1
        print(start_message(role, a.task))
        return 0
    print("\n".join(brief(role, a.inbox, rebuild=not a.no_rebuild)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
