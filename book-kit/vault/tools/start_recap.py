#!/usr/bin/env python3
"""start_recap.py — a role session writes five lines before any work, and `tools/cards.py add` warns about (or
refuses) a card from a role session whose transcript shows none (Standing Rules §2.9).

    import start_recap
    start_recap.check("cards.py")                # tools/cards.py add_version calls this
    python3 tools/start_recap.py <session uuid>  # what the gate says for that session
    python3 tools/start_recap.py template Editor # the five lines to fill
    python3 tools/start_recap.py say <<'EOF'     # the five lines, checked and printed back; the call is saved whole
    Role: Book - Editor #3
    …
    EOF
    python3 tools/start_recap.py --test

THE FIVE LINES (tools/role_brief.py --start-message tells each new session to write them), in its first reply:

    Role: <prefix><Role> #<n>
    Task: <its one task>
    Rules: §N.k, §N.k, … (the rules the task touches, one phrase each)
    First step: <what it does first>
    Blocking: <what blocks it, or "nothing">

WHY

    A fresh chat that starts on its task without saying what it is and what it will do has, more than once in the
    system this kit comes from, worked for an hour without ever reading its role's rules; the author found out from
    the cards. Five lines cost one message, and the author (or the next session) can see at a glance whether the chat
    knows its job.

WHAT COUNTS

    One text block of the session's own transcript (its assistant text, not a tool call) holding all five labels at
    line starts (a bullet, a number or bold marks before the label are fine), its Role line naming this session's role,
    its Rules line naming at least one §. A session with no role in its title passes: the gate says nothing.

    THE SAY ROAD. Claude Code does not always save a reply's text: text written before a tool call in the same response
    can reach the transcript only as a one-line summary, and the five lines are then nowhere on disk. A tool call is
    saved whole. So the five lines also count when the session passes them to `python3 tools/start_recap.py say`, which
    checks them with the same test and prints them back into the chat. No other tool call counts (an echo, a message to
    another session), and a thinking block never counts.

    Mode: book.toml [gates] start_recap, "warn" (the default) or "refuse".
"""
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import chats as C  # noqa: E402

LABELS = ("Role", "Task", "Rules", "First step", "Blocking")
LABEL = re.compile(r"^\s*(?:[-*•]\s*|\d+[.)]\s*)?(?:\*\*|__)?\s*(Role|Task|Rules|First step|Blocking)\s*(?:\*\*|__)?\s*:\s*(.*)$",
                   re.I | re.M)
#: the say road counts only a command whose first line calls it, after an optional `cd … &&` or a printf piped in;
#: a script that only mentions the road (an edit of this file) is no recap
SAY = re.compile(r"\A\s*(?:cd\s+(?:\"[^\"\n]*\"|\S+)\s*&&\s*)?(?:printf\s[^\n|]*\|\s*)?python3\s+(?:\S*/)?tools/start_recap\.py\s+say\b")
Refused = C.Refused


def texts(path):
    """The session's own text blocks, in order, and the five lines each Bash call passed to `start_recap.py say`."""
    out = []
    for d in C.records(path):
        if d.get("type") != "assistant":
            continue
        content = (d.get("message") or {}).get("content")
        if isinstance(content, str):
            out.append(content)
            continue
        for c in content or []:
            if not isinstance(c, dict):
                continue
            if c.get("type") == "text" and c.get("text"):
                out.append(c["text"])
            elif c.get("type") == "tool_use" and c.get("name") == "Bash":
                cmd = str((c.get("input") or {}).get("command") or "")
                if SAY.search(cmd):
                    out.append(cmd)
    return out


def recap_in(text, role):
    """(the labels found, why the block is no recap or "") for one text block."""
    found = {}
    for m in LABEL.finditer(text or ""):
        key = m.group(1).strip().lower()
        key = {"first step": "First step"}.get(key, key.capitalize())
        found.setdefault(key, m.group(2).strip())
    missing = [l for l in LABELS if l not in found]
    if missing:
        return found, f"no line for {', '.join(missing)}"
    if role and C.role_of_title(re.sub(r"^\W+", "", found["Role"])) != role:
        return found, f"its Role line ({found['Role'][:60]!r}) does not name {C.chat_name(role)}"
    if "§" not in found["Rules"]:
        return found, "its Rules line names no § (the rules the task touches)"
    return found, ""


def recap(path, role):
    """(found, why) for the transcript: the best block, "" when one block is a full recap."""
    ts = texts(path)
    best, best_why = {}, "no text block of this session holds the five lines"
    for t in ts:
        found, why = recap_in(t, role)
        if not why:
            return found, ""
        if len(found) > len(best):
            best, best_why = found, why
    newest = ts[-1].strip().split("\n")[0][:80] if ts else ""
    best_why += (f"; the transcript holds {len(ts)} text block(s) of yours" + (f", the newest beginning {newest!r}" if newest else "")
                 + ". The five lines count as reply text, or passed to `python3 tools/start_recap.py say`; any other tool "
                 "call's input, a thinking block or a file does not count")
    return best, best_why


FIX = ("Write the five lines now, as one message, before any work: \"Role: {chat} #<n>\", \"Task: <your one task>\", "
       "\"Rules: §N.k, … (the rules the task touches)\", \"First step: …\", \"Blocking: … or nothing\" (Standing Rules "
       "§2.9). Pass them also to `python3 tools/start_recap.py say <<'EOF' … EOF`: Claude Code may save a reply's text only "
       "as a summary, and the say call is saved whole.")


def check(tool="cards.py"):
    """Warn (or refuse) when this role session has written no start recap."""
    p = C.transcript(C.session())
    if not p:
        return
    role = C.role_of(p)
    if not role:
        return
    _found, why = recap(p, role)
    if why:
        C.stop("start_recap", f"start-recap gate: this {C.chat_name(role)} session has written no start recap ({why}). "
               + FIX.format(chat=C.chat_name(role)), tool)


def template(role="<Role>"):
    return "\n".join([f"Role: {C.chat_name(role)} #<n>", "Task: <your one task>",
                      "Rules: §N.k, … (the rules the task touches, one phrase each)",
                      "First step: <what you do first>", "Blocking: <what blocks you, or nothing>"])


def say(text, role=None):
    """(ok, message) for five lines passed on the say road: the same test as a text block."""
    if role is None:
        p = C.transcript(C.session())
        role = C.role_of(p) if p else ""
    _found, why = recap_in(text, role or "")
    if why:
        return False, f"NOT RECORDED: {why}. " + FIX.format(chat=C.chat_name(role or "<Role>"))
    return True, "RECAP RECORDED (the five lines below are in this call, saved whole in the transcript):\n" + text.strip()


def test():
    import tempfile
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    ed = C.chat_name("Editor")
    five = (f"- **Role:** {ed} #20\n- **Task:** the fact read of Chapter 2, one paragraph a card\n"
            "- **Rules:** §1.1 read the text, §5.1 current then proposed\n"
            "- **First step:** read Chapter 2 end to end from disk\n- **Blocking:** nothing")
    title = {"type": "custom-title", "customTitle": f"{ed} #20"}
    txt = lambda t: {"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}}  # noqa: E731
    bash = lambda cmd: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}  # noqa: E731
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.jsonl")
        C.write_jsonl(p, [title, txt("I read the hand-off. Building the Ch02/L10 card now.")])
        ok_(bool(recap(p, "Editor")[1]), "a role session that starts on its task with no recap: no recap found")
        C.write_jsonl(p, [title, txt("Starting."), txt(five), txt("Reading Chapter 2.")])
        ok_(recap(p, "Editor")[1] == "", "the five lines, in bold with bullets, pass")
        C.write_jsonl(p, [title, txt(re.sub(r"- \*\*Rules:\*\*[^\n]*\n", "", five))])
        ok_("no line for Rules" in recap(p, "Editor")[1], "four lines: refused, and the refusal names Rules")
        C.write_jsonl(p, [title, txt(five.replace(f"{ed} #20", C.chat_name("QA") + " #12"))])
        ok_("does not name" in recap(p, "Editor")[1], "a recap for another role is refused")
        C.write_jsonl(p, [title, txt(five.replace("§1.1", "rule 1.1").replace("§5.1", "rule 5.1"))])
        ok_("names no §" in recap(p, "Editor")[1], "a Rules line with no § is refused")
        lost = [title, {"type": "assistant", "message": {"content": [{"type": "thinking", "thinking": five}]}},
                bash("echo '" + five + "'")]
        C.write_jsonl(p, lost)
        ok_(bool(recap(p, "Editor")[1]), "the five lines only in a thinking block and an echo: not found")
        C.write_jsonl(p, lost + [bash("python3 tools/start_recap.py say <<'EOF'\n" + five + "\nEOF")])
        ok_(recap(p, "Editor")[1] == "", "the same five lines passed to start_recap.py say: found")
        C.write_jsonl(p, lost + [bash("python3 - <<'EOF'\n# tools/start_recap.py say\nx = '''" + five + "'''\nEOF")])
        ok_(bool(recap(p, "Editor")[1]), "a script that only mentions the say road, five lines inside it, is no recap")
        # the gate itself, through the session id and a projects folder of its own
        os.makedirs(os.path.join(d, "proj"))
        uuid = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
        C.write_jsonl(os.path.join(d, "proj", f"{uuid}.jsonl"), [title, txt("no recap here")])
        keep_p, keep_s, keep_mode = C.PROJECTS, os.environ.get("CLAUDE_CODE_SESSION_ID"), C.B.gate_mode
        C.PROJECTS, os.environ["CLAUDE_CODE_SESSION_ID"] = d, uuid
        C.B.gate_mode = lambda k, default="warn": "refuse"
        try:
            try:
                check("test")
                ok_(False, "refuse mode: a role session with no recap is refused")
            except Refused as e:
                ok_("no text block" in str(e), "refuse mode: a role session with no recap is refused")
            C.write_jsonl(os.path.join(d, "proj", f"{uuid}.jsonl"), [txt("a reading agent with no title")])
            check("test")
            ok_(True, "a session with no role in its title passes")
        finally:
            C.PROJECTS, C.B.gate_mode = keep_p, keep_mode
            if keep_s is None:
                os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
            else:
                os.environ["CLAUDE_CODE_SESSION_ID"] = keep_s
    ok1, msg = say(five.replace("- **", "").replace(":**", ":"), "Editor")
    ok2, msg2 = say(re.sub(r"- \*\*Rules:\*\*[^\n]*\n", "", five), "Editor")
    ok_(ok1 and "RECAP RECORDED" in msg and not ok2 and "no line for Rules" in msg2,
        "say prints the five lines back, and refuses four lines naming the missing one")
    return 1 if bad else 0


def main(argv):
    if argv and argv[0] == "say":
        ok, msg = say(sys.stdin.read() if len(argv) < 2 else " ".join(argv[1:]))
        print(msg)
        return 0 if ok else 1
    if argv and argv[0] == "template":
        print(template(argv[1] if len(argv) > 1 else "<Role>"))
        return 0
    if "--test" in argv:
        return test()
    if not argv:
        print(__doc__.split("THE FIVE LINES")[0].strip())
        return 2
    p = C.transcript(argv[0])
    if not p:
        print("no transcript for that session")
        return 2
    role = C.role_of(p)
    found, why = recap(p, role) if role else ({}, "no role in the title; the gate says nothing")
    print(f"role: {role}; recap: {'found' if role and not why else why}")
    for k in LABELS:
        if k in found:
            print(f"  {k}: {found[k][:120]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
