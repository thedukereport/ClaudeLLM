#!/usr/bin/env python3
"""start_gate.py — no chat starts, schedules or asks the author to start a role chat whose number a session, scheduled
task or start card already holds; and no role chat starts from a scheduled task (Standing Rules §2.8).

    PreToolUse  mcp__ccd_session__start_session             a start titled "<prefix><Role> #k": refused (exit 2) when #k
                                                             is held. A start by proposal_id alone starts that card: passes.
    PreToolUse  mcp__scheduled-tasks__create_scheduled_task  a task book-<role>-<k>-start, or one titled "<prefix><Role>
                                                             #k": refused (a role chat starts by one start card)
    PreToolUse  mcp__ccd_turn__wrap_up                       a question or button that asks to start "<prefix><Role> #k"
                                                             while #k is held
    python3 tools/start_gate.py --test

    Wire it in .claude/settings.json (tools/claude-settings.example.json shows how). Mode: book.toml [gates]
    duplicate_start, "refuse" (the default here: a duplicate start costs the author a second chat on the same work) or
    "warn". A fault in the check itself never blocks the call; it says so.

WHY THE MOMENT OF THE CALL

    The duplicate check also runs when the start brief is built (tools/role_brief.py --start-message --title). In the
    system this kit comes from, that was not enough: one chat's closing box asked the author to start a successor
    while another chat's start card for the same successor already waited, and the author, seeing no new chat in the
    sidebar, pressed the button. The check has to run when the ask is made.
"""
import json
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import bookconfig as B  # noqa: E402
import chats as C  # noqa: E402
import handoff  # noqa: E402

TITLE_IN = re.compile("(" + re.escape(C.PREFIX) + r"[A-Z][A-Za-z-]*(?: [A-Z][A-Za-z-]*)* #\d+)")
ASK_START = re.compile(r"\b(?:start|open|launch|spawn|begin)\w*\b", re.I)
NO_SCHEDULED = ("a role chat starts by one start card in the chat that hands off, never by a scheduled task (Standing "
                "Rules §2.8): use start_session with initiation \"own_initiative\"")


def titles(name, inp):
    """[(title, keep ids)] the call would start or ask the author to start."""
    inp = inp or {}
    if name.endswith("start_session"):
        if inp.get("proposal_id") and not inp.get("title"):
            return []
        t = str(inp.get("title") or "")
        return [(t, {str(inp.get("proposal_id") or "")})] if TITLE_IN.search(t) else []
    if name.endswith("wrap_up"):
        texts = [str(inp.get("ask") or "")]
        acts = inp.get("actions")
        if isinstance(acts, str):
            try:
                acts = json.loads(acts)
            except ValueError:
                acts = []
        texts += [str(a.get("label") or "") for a in (acts or []) if isinstance(a, dict)]
        return [(m, set()) for tx in texts if ASK_START.search(tx) for m in TITLE_IN.findall(tx)]
    return []


def refusal(payload, recs=None, cards=None):
    name = str(payload.get("tool_name") or "")
    if name.endswith("create_scheduled_task"):
        inp = payload.get("tool_input") or {}
        if handoff.TASK_ID.match(str(inp.get("taskId") or "")) or TITLE_IN.search(str(inp.get("title") or "")):
            return str(inp.get("title") or inp.get("taskId")), NO_SCHEDULED
        return None
    chats_ = {c for _, c, _ in handoff.roles().values()}
    for t, keep in titles(name, payload.get("tool_input")):
        m = C.TITLE.match(t)
        if not m or m.group("chat") not in chats_:
            continue
        why = handoff.duplicate_refusal(t, keep=keep - {""}, recs=recs, cards=cards)
        if why:
            return t, why
    return None


def test():
    import tempfile
    bad = 0

    def ok_(c, label):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + label)
        bad += not c
    sy = C.chat_name("Systems")

    def rec(i, title):
        return {"sessionId": i, "title": title, "isArchived": False, "cwd": handoff.A.VAULT}
    with tempfile.TemporaryDirectory() as d:
        keep_tasks, handoff.A.TASKS = handoff.A.TASKS, d
        try:
            recs = [rec("local_s9", f"{sy} #9")]
            cards = [(f"{sy} #10", "task_d2", "local_me")]
            ask = {"tool_name": "mcp__ccd_turn__wrap_up",
                   "tool_input": {"recap": "…", "ask": f"Start {sy} #10 from this chat now?", "actions": [{"label": "Yes, start it"}]}}
            r = refusal(ask, recs, cards)
            ok_(bool(r) and "task_d2" in r[1], "an ask to start #10 while another chat's card for #10 waits: refused")
            ok_(refusal(ask, recs, []) is None, "the same ask with nothing holding #10: passes")
            st = {"tool_name": "mcp__ccd_session__start_session",
                  "tool_input": {"initiation": "own_initiative", "title": f"{sy} #10", "prompt": "…"}}
            ok_(bool(refusal(st, recs, cards)), "a second start card for #10: refused")
            ok_(refusal({"tool_name": "mcp__ccd_session__start_session", "tool_input": {"proposal_id": "task_d2"}},
                        recs, cards) is None, "starting the waiting card by its proposal_id: passes")
            ok_(bool(refusal(st, recs + [rec("local_s10", f"{sy} #10")], [])), "a second #10 while one is open: refused")
            sch = {"tool_name": "mcp__scheduled-tasks__create_scheduled_task",
                   "tool_input": {"taskId": "book-editor-36-start", "title": C.chat_name("Editor") + " #36", "prompt": "…"}}
            r = refusal(sch, recs, [])
            ok_(bool(r) and "start card" in r[1], "any scheduled start of a role chat: refused, even a new number")
            ok_(refusal({"tool_name": "mcp__scheduled-tasks__create_scheduled_task",
                         "tool_input": {"taskId": "nightly-self-test", "title": "Nightly self-test"}}, recs, []) is None,
                "a scheduled task that starts no role chat: passes")
            ok_(refusal({"tool_name": "mcp__ccd_turn__wrap_up", "tool_input": {"ask": f"Commit {sy} #10's fix?"}}, recs, cards)
                is None, "a question that names a chat but asks no start: passes")
        finally:
            handoff.A.TASKS = keep_tasks
    return 1 if bad else 0


def main(argv):
    if "--test" in argv:
        return test()
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        r = refusal(payload)
    except Exception as e:  # noqa: BLE001
        print(f"(start_gate did not run: {type(e).__name__}: {str(e)[:160]})", file=sys.stderr)
        return 0
    if not r:
        return 0
    if B.gate_mode("duplicate_start", "refuse") != "refuse":
        print(f"WARNING (tools/start_gate.py): {r[1]}.", file=sys.stderr)
        return 0
    print(f"REFUSED (tools/start_gate.py): {r[1]}.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
