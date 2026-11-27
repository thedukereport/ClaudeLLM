#!/usr/bin/env python3
"""handoff.py — a compressed role chat starts its own successor, once, in one turn (Standing Rules §2.7, §2.8).

    python3 tools/handoff.py <Role> [--task "<the task>"]                    # the steps, in order, for this chat
    python3 tools/handoff.py <Role> --seat --title "Book - <Role> #k"         # the duplicate check alone
    python3 tools/handoff.py --test

WHY

    In the system this kit comes from, the hand-off between chats failed three ways before it worked: a chat handed off
    long before it needed to; two chats each started a successor with the same number, so two Editors worked one
    chapter; and a successor started by a scheduled task opened hidden, waited on a permission prompt nobody saw, and
    ran on the wrong model. What works: the chat that compresses starts its own successor, by one start card the author
    clicks, in the same turn; and nothing starts a successor whose number a session, a task or a waiting card already
    holds. Two chats of one role on separate work are no fault.

WHAT IT DOES (it calls no app tool itself: it reads, checks, and prints each call for the chat to make)

    0. The chat is found in the app's records by its transcript (CLAUDE_CODE_SESSION_ID); it must be titled
       "<prefix><Role> #n", and its transcript must hold a compression (§2.7), or nothing goes on.
    1. A successor already started by this chat (a session the app records as spawned from it, or a start recorded in
       Handoffs/respawn/starts.jsonl whose session or card still exists): start nothing; print line 1 and the rename.
    2. The duplicate check: the successor's number is one past the highest any session, scheduled task or waiting start
       card of the role holds, and a start refuses when that title is already held.
    3. The brief: `tools/role_brief.py <Role> --start-message --task "…" --title "…"`, saved to
       Handoffs/respawn/<role>-<k>-brief.md.
    4. The start: one start card in this chat (start_session, initiation "own_initiative", context "fresh"); never a
       scheduled task (tools/start_gate.py refuses one).
    5. Line 1 of Handoffs/<Role>.md, once the card is up: "WORKING: nothing — <time>, handed off at the chat's first
       compression (§2.7) to <chat> #k (start card task_…) (<chat> #n · retired)".
    6. Rename itself "<chat> #n · retired" and unpin itself; the successor archives it.

    The same duplicate check runs in tools/role_brief.py --start-message --title and, at the moment of the call, in
    tools/start_gate.py (the PreToolUse hook on start_session, the scheduling tool and wrap_up).
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import app_sessions as A  # noqa: E402
import chats as C  # noqa: E402

STARTS = A.STATE / "starts.jsonl"
#: a scheduled task named for a role chat's start: book-<role>-<k>-start
TASK_ID = re.compile(r"^book-(?P<slug>[a-z-]+)-(?P<n>\d+)-start$")


def slug(role):
    return re.sub(r"[^a-z]+", "-", role.lower()).strip("-")


def roles():
    """role → (Handoffs file name, chat name, slug)."""
    return {r: (r, C.chat_name(r), slug(r)) for r in C.ROLES}


def role_of(arg):
    for r in C.ROLES:
        if r.lower().replace("-", " ") == str(arg).lower().replace("-", " "):
            return r
    raise SystemExit(f"REFUSED: no role \"{arg}\" in book.toml [chats] roles; one of {', '.join(C.ROLES)}")


def numbers_used(chat, sl, recs=None, cards=None):
    """Every number of "<chat> #k" a session (any state), a scheduled start task or a waiting start card holds."""
    used = {k for k, _, _ in A.role_chats(chat, recs, open_only=False)}
    try:
        for d in os.listdir(A.TASKS):
            m = TASK_ID.match(d)
            if m and m.group("slug") == sl:
                used.add(int(m.group("n")))
    except OSError:
        pass
    for t, _, _ in (A.start_cards(recs) if cards is None else cards):
        m = A.TITLE.match(t)
        if m and m.group("chat") == chat:
            used.add(int(m.group("n")))
    return used


def duplicate_refusal(title, keep=(), recs=None, cards=None):
    """"" when nothing holds `title` ("<chat> #k…") yet, else the refusal: a session titled "<chat> #k" in any state
    (ids in `keep` pass), a scheduled task book-<role>-<k>-start, or a start card titled "<chat> #k" still waiting
    (card ids in `keep` pass). A chat of the role with another number is no fault."""
    m = A.TITLE.match(str(title or "").strip())
    if not m:
        return ""
    chat, k = m.group("chat"), int(m.group("n"))
    sl = next((s for _, c, s in roles().values() if c == chat), None)
    keep = set(keep)
    recs = A.records() if recs is None else recs
    held = [f"the session {t} ({i})" for n, t, i in A.role_chats(chat, recs, open_only=False) if n == k and i not in keep]
    if sl and A.task_exists(f"book-{sl}-{k}-start"):
        held.append(f"the scheduled task book-{sl}-{k}-start")
    for t, tid, who in (A.start_cards(recs) if cards is None else cards):
        mm = A.TITLE.match(t)
        if mm and mm.group("chat") == chat and int(mm.group("n")) == k and tid not in keep:
            held.append(f"the start card {tid} (\"{t}\", proposed in {who})")
    if not held:
        return ""
    return (f"{chat} #{k} already exists or waits on the author: {'; '.join(held)}. A second start of the same "
            f"successor is a conflicting respawn (Standing Rules §2.8): start nothing and ask nothing; that start stands")


def seat_refusal(chat, keep=(), recs=None, title=None, cards=None):
    """The check role_brief --start-message runs: the duplicate check on `title` alone (no title, no refusal)."""
    return duplicate_refusal(title, keep, recs, cards) if title else ""


def record_start(pred_id, title, succ_id=""):
    STARTS.parent.mkdir(parents=True, exist_ok=True)
    with open(STARTS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "pred": pred_id,
                             "title": title, "succ": succ_id}) + "\n")


def successor(chat, n, recs=None, my_id=None, starts=None, cards=None):
    """(title, id) of a successor this chat already started, or None."""
    recs_ = A.records() if recs is None else recs
    for r in recs_:
        m = A.TITLE.match(str(r.get("title") or ""))
        if my_id and (r.get("spawnedFrom") or {}).get("sessionId") == my_id and m and m.group("chat") == chat \
                and int(m.group("n")) > n:
            return str(r.get("title")), str(r.get("sessionId"))
    if starts is None:
        starts = []
        try:
            for line in STARTS.read_text(encoding="utf-8").splitlines():
                try:
                    starts.append(json.loads(line))
                except ValueError:
                    pass
        except OSError:
            pass
    for row in reversed(starts):
        if not my_id or row.get("pred") != my_id:
            continue
        t = str(row.get("title") or "")
        m = A.TITLE.match(t)
        if not m:
            continue
        k = int(m.group("n"))
        for kk, tt, i in A.role_chats(chat, recs_, open_only=False):
            if kk == k:
                return tt, i
        for ct, cid, _ in (A.start_cards(recs_) if cards is None else cards):
            if ct == t:
                return t, f"start card {cid}"
    return None


NUMBERED = re.compile(r"^\s*(?:1[.)]|[-*])\s+(?!<!--)(.+)$")


def own_next(text, chat, n):
    """The successor's task, from the hand-off file: the first item of a section whose heading names "<chat> #n" (two
    chats of one role may share a file), else, when no heading names any chat of the role, the first item of
    "## Next session, in order". "" when there is none: another chat's Next is never this chat's task."""
    blocks, cur = [], None
    for line in str(text or "").split("\n"):
        if line.startswith("#"):
            cur = [line]
            blocks.append(cur)
        elif cur is not None:
            cur.append(line)
    own = re.compile(re.escape(chat) + rf" #{n}(?!\d)")
    any_chat = re.compile(re.escape(chat) + r" #\d+")

    def first_item(b):
        for line in b[1:]:
            m = NUMBERED.match(line)
            if m and m.group(1).strip():
                return m.group(1).strip().rstrip(".;")[:600]
        return ""
    for b in blocks:
        if own.search(b[0]) and re.search(r"\bnext\b", b[0], re.I):
            t = first_item(b)
            if t:
                return t
    if any(any_chat.search(b[0]) for b in blocks):
        return ""
    for b in blocks:
        if re.match(r"##\s+Next session\b", b[0], re.I):
            return first_item(b)
    return ""


def line_one(chat, n, succ_id, now=None, k=None):
    t = (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%MZ")
    return (f"WORKING: nothing — {t}, handed off at the chat's first compression (§2.7) to {chat} #{k or n + 1} "
            f"({succ_id}) ({chat} #{n} · retired)")


def plan(role, me, transcript, task="", recs=None, now=None, brief=None, starts=None, cards=None, handoff_text=None):
    """(exit code, [lines to print])."""
    file, chat, sl = roles()[role]
    if handoff_text is None:
        try:
            handoff_text = C.handoff_file(file).read_text(encoding="utf-8")
        except OSError:
            handoff_text = ""
    m = A.TITLE.match(str((me or {}).get("title") or ""))
    if not me or not m or m.group("chat") != chat:
        return 1, [f"REFUSED: this chat is not an open \"{chat} #n\" in the app's records (title "
                   f"\"{(me or {}).get('title', 'not found')}\"); run handoff.py from the role chat that compressed."]
    n, my_id = int(m.group("n")), me.get("sessionId")
    import retire_gate
    if not retire_gate.compacted(transcript):
        return 1, [f"REFUSED: {chat} #{n} has no compression in its transcript; a role chat hands off at its first "
                   f"compression and not before (§2.7). Nothing to do."]
    s = successor(chat, n, recs, my_id=my_id, starts=starts, cards=cards)
    if s:
        km = A.TITLE.match(s[0])
        return 0, [f"STEP 1: the successor exists, {s[0]} ({s[1]}). Start nothing.",
                   f"STEP 5, line 1 of Handoffs/{file}.md: {line_one(chat, n, s[1], now, int(km.group('n')) if km else None)}",
                   f"STEP 6: rename this session \"{chat} #{n} · retired\" and unpin it."]
    k = max(numbers_used(chat, sl, recs, cards) | {n}) + 1
    title = f"{chat} #{k}"
    why = duplicate_refusal(title, keep={my_id}, recs=recs, cards=cards)
    if why:
        return 1, [f"REFUSED (STEP 2, the duplicate check): {why}."]
    task = task or own_next(handoff_text, chat, n)
    if not task:
        return 1, [f"REFUSED: Handoffs/{file}.md gives {chat} #{n} no next item: write this chat's hand-off (a \"## Next "
                   f"session, in order\" section, or one whose heading names {chat} #{n} when two chats share the file), "
                   f"then run this again."]
    full = (f"{task}. After the start steps, archive {chat} #{n} ({my_id}), which unpinned itself (§2.8). Pin yourself "
            f"so the author sees you in the sidebar, and say in one line of your first reply where you are.")
    if brief is None:
        r = subprocess.run([sys.executable, str(TOOLS / "role_brief.py"), role, "--start-message", "--task", full,
                            "--title", title, "--except", str(my_id)], capture_output=True, text=True)
        if r.returncode:
            return 1, [f"REFUSED: role_brief.py would not write the brief: {r.stdout.strip()[-400:]} {r.stderr.strip()[-400:]}"]
        brief = r.stdout.strip()
    bp = A.STATE / f"{sl}-{k}-brief.md"
    if recs is None:
        bp.parent.mkdir(parents=True, exist_ok=True)
        bp.write_text(brief + "\n", encoding="utf-8")
        record_start(my_id, title)
    return 0, [f"STEP 3: the brief, by role_brief.py, is in {bp} (pass it whole as the prompt below).",
               f"STEP 4: start_session with initiation \"own_initiative\", context \"fresh\", title \"{title}\", and the "
               f"brief as its prompt: one start card in this chat, which the author starts with a click. One card only, "
               f"and no start question in the turn's closing box.",
               f"STEP 5, once the card is up, line 1 of Handoffs/{file}.md: "
               f"{line_one(chat, n, 'start card <the task_… id start_session returns>', now, k)}",
               f"STEP 6: rename this session \"{chat} #{n} · retired\" and unpin it."]


def test():
    import tempfile
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    ed = C.chat_name("Editor")

    def rec(i, title, archived=False):
        return {"sessionId": i, "title": title, "isArchived": archived, "cliSessionId": i, "cwd": A.VAULT, "createdAt": 1}
    with tempfile.TemporaryDirectory() as d:
        keep_tasks, A.TASKS = A.TASKS, d
        try:
            comp, plain = os.path.join(d, "comp.jsonl"), os.path.join(d, "plain.jsonl")
            C.write_jsonl(comp, [{"type": "system", "subtype": "compact_boundary"}])
            C.write_jsonl(plain, [{"type": "user", "message": {"content": "go"}}])
            recs = [rec("local_32", f"{ed} #32"), rec("local_31", f"{ed} #31 · retired", True)]
            ok_(seat_refusal(ed, recs=recs, title=f"{ed} #33 (endnotes)", cards=[]) == "",
                "a second Editor (#33) on separate work while #32 works: passes")
            ok_(seat_refusal(ed, recs=recs, cards=[]) == "", "no title, no refusal")
            card33 = [(f"{ed} #33 (endnotes)", "task_aa11", "local_me")]
            ok_("task_aa11" in seat_refusal(ed, recs=recs, title=f"{ed} #33", cards=card33),
                "a second card for #33, while the first waits on the author: refused")
            ok_(seat_refusal(ed, recs=recs, title=f"{ed} #33", cards=card33, keep={"task_aa11"}) == "",
                "starting the waiting card itself: passes")
            ok_(seat_refusal(ed, recs=[rec("local_10", f"{ed} #10 · retired", True)], title=f"{ed} #10", cards=[]) != "",
                "a number an archived chat held is never used again")
            hand = ("WORKING: Chapter 2 — x\n\n# Hand-off — Editor\n\n## Next session, in order\n\n"
                    "<!-- 1. The next task -->\n1. Chapter 2, L14 onward: the attribution cards.\n2. Chapter 3.\n\n## Inbox\n")
            ok_(own_next(hand, ed, 32) == "Chapter 2, L14 onward: the attribution cards", "the task is the first Next item")
            shared = hand.replace("## Next session, in order", f"## Next session, in order — {ed} #31") + \
                f"\n## Next — {ed} #32\n\n1. Chapter 5 endnotes.\n"
            ok_(own_next(shared, ed, 32) == "Chapter 5 endnotes" and own_next(shared, ed, 30) == "",
                "two chats share the file: each takes its own Next, never the other's")
            me = recs[0]
            code, out = plan("Editor", me, plain, task="x", recs=recs, brief="B", starts=[], cards=[], handoff_text=hand)
            ok_(code == 1 and "no compression" in out[0], "a chat with no compression hands off nothing (§2.7)")
            wiki = rec("local_33", f"{ed} #33 (endnotes)")
            code, out = plan("Editor", me, comp, recs=recs + [wiki], brief="B", starts=[], cards=[], handoff_text=hand)
            ok_(code == 0 and any(f"\"{ed} #34\"" in x and "own_initiative" in x for x in out),
                "#32 hands off while #33 works: one start card, for #34")
            own = rec("local_34", f"{ed} #34")
            code, out = plan("Editor", me, comp, recs=recs + [wiki, own], brief="B", cards=[], handoff_text=hand,
                             starts=[{"pred": "local_32", "title": f"{ed} #34"}])
            ok_(code == 0 and "successor exists" in out[0], "this chat's own successor is open: start nothing")
            code, out = plan("Editor", me, comp, recs=recs, brief="B", starts=[], handoff_text=hand,
                             cards=[(f"{ed} #33", "task_bb22", "local_other")])
            ok_(code == 0 and any(f"\"{ed} #34\"" in x for x in out), "a card for #33 from elsewhere: the next number is past it")
            code, out = plan("Editor", me, comp, recs=recs, brief="B", starts=[], cards=[], handoff_text="WORKING: x\n")
            ok_(code == 1 and "no next item" in out[0], "a hand-off with no Next item: refused")
            os.makedirs(os.path.join(d, "book-editor-33-start"))
            open(os.path.join(d, "book-editor-33-start", "SKILL.md"), "w").close()
            ok_("book-editor-33-start" in seat_refusal(ed, recs=recs, title=f"{ed} #33", cards=[]),
                "a start of #33 while a scheduled task for it exists: refused")
            named = [f for f in ("handoff.py", "role_brief.py", "app_sessions.py")
                     if "create_" + "scheduled_task" in (TOOLS / f).read_text(encoding="utf-8")]
            ok_(not named, f"no hand-off code names the scheduling tool ({', '.join(named) or 'none'})")
        finally:
            A.TASKS = keep_tasks
    return 1 if bad else 0


def main(argv):
    if "--test" in argv:
        return test()
    ap = argparse.ArgumentParser()
    ap.add_argument("role")
    ap.add_argument("--task", default="")
    ap.add_argument("--seat", action="store_true")
    ap.add_argument("--title", default="")
    ap.add_argument("--except", dest="keep", action="append", default=[])
    a = ap.parse_args(argv)
    role = role_of(a.role)
    if a.seat:
        why = seat_refusal(roles()[role][1], keep=a.keep, title=a.title)
        print(f"REFUSED: {why}." if why else (f"ok: nothing holds {a.title}" if a.title else
                                              "ok: no title given; two chats of a role on separate work may run"))
        return 1 if why else 0
    cli = C.session()
    me = A.by_cli(cli)
    code, out = plan(role, me, C.transcript(cli), a.task)
    print("\n".join(out))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
