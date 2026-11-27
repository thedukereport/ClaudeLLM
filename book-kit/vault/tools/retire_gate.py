#!/usr/bin/env python3
"""retire_gate.py — a role session retires only at its chat's first compression (Standing Rules §2.7).

    python3 tools/retire_gate.py --test

WHAT IT REFUSES (book.toml [gates] handoff_retire; "warn" by default)

    A write to Handoffs/<Role>.md that puts into line 1 a retirement ("handed off", "hands off", "retired", "· retired")
    line 1 did not hold before, from a session whose transcript shows no compression (a "compact_boundary" record).
    "WORKING: nothing — <time>, on call" with no retirement passes: a role with no work stays in the same chat and waits.
    No token count enters it.

    tools/claude-hook-retire-gate.sh (a PreToolUse hook on Edit, Write and Bash) gives it the old and new text of an
    edit, or the command, which it refuses when the command writes a file under Handoffs/ and the WORKING line it
    writes carries a retirement word.

WHY

    A chat that hands off early loses nothing it knew to compression, and its successor starts cold: the work slows and
    the author meets a new chat every hour. A chat that runs long past its compression works from a summary of its own
    reading, and its skills and rules reach it cut short. The one trigger that is neither too early nor too late, and
    that any script can see, is the compression itself.
"""
import json
import os
import re
import sys

RETIRE = re.compile(r"\bhanded off\b|\bhands off\b|·\s*retired\b|\bretired\b", re.I)
HANDOFF = re.compile(r"^Handoffs/[^/]+\.md$")
WHY = ("a role session retires only at its chat's first compression (Standing Rules §2.7), and this chat's transcript "
       "shows none. Stay in this chat: finish the task, then set line 1 to \"WORKING: nothing — <time>, on call\" and "
       "wait for the next message")


def compacted(transcript):
    """True when the session's transcript holds a compression record."""
    if not transcript or not os.path.exists(transcript):
        return True        # no record to read: never block on what cannot be read
    try:
        with open(transcript, encoding="utf-8", errors="replace") as fh:
            return any('"compact_boundary"' in line for line in fh)
    except OSError:
        return True


def _retires(t):
    return len(RETIRE.findall(t or ""))


def check_write(rel, cur, new, transcript):
    """The refusal, or "", for a write of `new` over `cur` at the vault-relative path `rel`."""
    if not HANDOFF.match(rel or ""):
        return ""
    if _retires((new or "").split("\n", 1)[0]) <= _retires((cur or "").split("\n", 1)[0]):
        return ""
    return "" if compacted(transcript) else f"{rel}, line 1: {WHY}"


HPATH = r"""[^\s'"]*Handoffs/[^\s'"/]+\.md"""


def writes_handoff(c):
    """True when the command writes a file under Handoffs/: a redirect or tee into it, sed -i on it, a Python open of it
    for writing or a write_text on it, or a tool's --write on a command line that names it. A command whose text only
    names the path (a docstring, a sample line in code) writes nothing there."""
    c = c or ""
    q = r"""['"]?"""
    if re.search(r"(?<![<0-9&>=-])>{1,2}\s*" + q + HPATH, c) or re.search(r"\btee\b(?:\s+-a)?\s+" + q + HPATH, c):
        return True
    if re.search(r"\bsed\s+-i\b[^\n;&|]*" + HPATH, c):
        return True
    lit = r"""[rbf]?['"]""" + HPATH + r"""['"]"""
    if re.search(r"open\(\s*(?:\w+\s*/\s*)?" + lit + r"""\s*,\s*['"][wa+]""", c) or \
            re.search(r"Path\(\s*(?:[^()]*?/\s*)?" + lit + r"\s*\)\s*\.write_text\(", c):
        return True
    for m in re.finditer(r"\b(\w+)\s*=\s*(?:Path\()?\s*(?:\w+\s*/\s*)?" + lit, c):
        v = re.escape(m.group(1))
        if re.search(r"open\(\s*" + v + r"""\s*,\s*['"][wa+]""", c) or re.search(r"\b" + v + r"\.write_text\(", c):
            return True
    return any("--write" in part and re.search(HPATH, part) for part in re.split(r"\n|&&|;|\|", c))


def command_refusal(command, transcript):
    """The refusal, or "", for a Bash command that writes a hand-off file with a retirement in its WORKING line."""
    c = command or ""
    if not writes_handoff(c) or not any(RETIRE.search(m.group(0)) for m in re.finditer(r"WORKING:[^\n]*", c)):
        return ""
    return "" if compacted(transcript) else f"a write to a hand-off file that retires this session: {WHY}"


def test():
    import tempfile
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    with tempfile.TemporaryDirectory() as d:
        plain, comp = os.path.join(d, "plain.jsonl"), os.path.join(d, "comp.jsonl")
        with open(plain, "w") as fh:
            fh.write(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
        with open(comp, "w") as fh:
            fh.write(json.dumps({"type": "system", "subtype": "compact_boundary"}) + "\n")
        cur = "WORKING: Chapter 2 cards — 2026-01-05T10:00Z\n\nrest"
        new = "WORKING: nothing — 2026-01-05T10:40Z, handed off to Book - Editor #5 (Book - Editor #4 · retired)\n\nrest"
        ok_(bool(check_write("Handoffs/Editor.md", cur, new, plain)), "a retirement in line 1 with no compression: refused")
        ok_(not check_write("Handoffs/Editor.md", cur, new, comp), "the same write after a compression: passes")
        ok_(not check_write("Handoffs/Systems.md", cur, "WORKING: nothing — 2026-01-05T11:00Z, on call\n", plain),
            "\"WORKING: nothing … on call\" with no retirement: passes")
        ok_(not check_write("Handoffs/Editor.md", "x\n", "x\n\nBook - Editor #2 retired on 2026-01-02.\n", plain),
            "a retirement word below line 1: passes")
        ok_(not check_write("Methodology/Roles.md", cur, new, plain), "a file outside Handoffs/: passes")
        ok_(not command_refusal("grep -n retired Handoffs/Editor.md", plain), "a read of a hand-off file: passes")
        false = ("python3 - <<'EOF'\np='tools/x.py'\ns=open(p).read()\n# writes Handoffs/Editor.md line 1, e.g. "
                 "\"WORKING: nothing — handed off (Book - Editor #4 · retired)\"\nopen(p,'w').write(s)\nEOF")
        ok_(not command_refusal(false, plain), "a write to tools/ whose text names Handoffs/Editor.md and a sample line: passes")
        for name, cmd in (("a redirect", "echo 'WORKING: nothing, handed off (Book - QA #3 · retired)' > Handoffs/QA.md"),
                          ("tee -a", "echo 'WORKING: nothing, handed off (Book - QA #3 · retired)' | tee -a \"Handoffs/QA.md\""),
                          ("sed -i", "sed -i '' '1s/.*/WORKING: nothing, handed off (Book - QA #3 · retired)/' Handoffs/QA.md"),
                          ("open(…, 'w')", "python3 - <<'EOF'\np='Handoffs/QA.md'\nopen(p,'w').write('WORKING: nothing, "
                                           "handed off (Book - QA #3 · retired)')\nEOF")):
            ok_(bool(command_refusal(cmd, plain)), f"{name} into a hand-off file with a retirement: refused")
            ok_(not command_refusal(cmd, comp), f"{name}, after a compression: passes")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(test() if "--test" in sys.argv else 2)
