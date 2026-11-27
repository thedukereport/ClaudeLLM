#!/usr/bin/env python3
"""say.py — the say road for the records a gate reads from a session's reply. The session passes the record to this
command; the command prints it back into the chat whole; the call is saved whole in the transcript, and the gate reads
it there as it reads a reply's text.

    python3 tools/say.py prose <<'EOF'        # the neurolinguistic-prose list (tools/role_read_gate.py reads it)
    **The prose audit for Ch02/L14.**
    - "…six words of each sentence…": …
    - Principle 1 — Agent Visibility: …
    EOF
    python3 tools/say.py note <<'EOF'         # a note-pass record, for any note gate you add
    python3 tools/say.py quote <<'EOF'        # a source's words a card rests on, for any gate you add
    python3 tools/say.py --test

    The five-line start recap has its own command, `python3 tools/start_recap.py say`.

WHY

    Claude Code does not always save a reply's text. Text written before a tool call in the same response can reach the
    transcript only as a one-line summary ("All twelve principles pass, no fault found"), and the list itself is then
    nowhere on disk; a gate that reads the disk refuses work that was done. A tool call is saved whole. The gates still
    test the record exactly as before: a say record that misses a sentence or a principle is refused the same way.

WHAT COUNTS

    A Bash call whose command's first line calls `tools/say.py <kind>` with a heredoc, after an optional `cd … &&`, and
    any later say call in the same command that starts a line outside another heredoc's body. The record is the
    heredoc's body. A script that only mentions this command, an echo or a message to another session is no record; a
    thinking block never is.
"""
import os
import re
import subprocess
import sys

KINDS = {"prose": "prose list", "note": "note-pass record", "quote": "source quotation"}
_K = "|".join(KINDS)
FIRST = re.compile(r"\A\s*(?:cd\s+(?:\"[^\"\n]*\"|\S+)\s*&&\s*)?python3\s+(?:\S*/)?tools/say\.py\s+(" + _K + r")\b"
                   r"[^\n]*<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n")
LATER = re.compile(r"^\s*(?:cd\s+(?:\"[^\"\n]*\"|\S+)\s*&&\s*)?python3\s+(?:\S*/)?tools/say\.py\s+(" + _K + r")\b"
                   r"[^\n]*<<-?\s*['\"]?(\w+)['\"]?")
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?")


def calls(command):
    """[(kind, record)] for each say call in a command."""
    cmd = str(command or "")
    if not FIRST.match(cmd):
        return []
    lines = cmd.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = LATER.match(lines[i])
        h = HEREDOC.search(lines[i])
        if h:
            tag = m.group(2) if m else h.group(1)
            j = i + 1
            while j < len(lines) and lines[j].strip() != tag:
                j += 1
            if m:
                out.append((m.group(1), "\n".join(lines[i + 1:j]).rstrip("\n")))
            i = j + 1
            continue
        i += 1
    return out


def body(command, kind=None):
    return "\n\n".join(b for k, b in calls(command) if not kind or k == kind)


def bodies(records, kind=None):
    """The say records in a transcript's records (dicts), in order; of one kind when kind is given."""
    out = []
    for d in records:
        if d.get("type") != "assistant":
            continue
        for c in (d.get("message") or {}).get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Bash":
                for k, b in calls((c.get("input") or {}).get("command")):
                    if b.strip() and (not kind or k == kind):
                        out.append(b)
    return out


def test():
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    rec = "**The prose audit for Ch01/L3.**\n- Principle 1 — Agent Visibility: no fault."
    cmd = lambda k, t: f"cd \"/some/vault\" && python3 tools/say.py {k} <<'EOF'\n{t}\nEOF"  # noqa: E731
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "prose"], input=rec, capture_output=True, text=True)
    ok_(r.returncode == 0 and rec in r.stdout and r.stdout.startswith("RECORDED (prose list)"), "say prints the record back whole")
    ok_(body(cmd("prose", rec), "prose") == rec, "the record read from the saved call is the text written, byte for byte")
    ok_(calls("python3 - <<'EOF'\n# tools/say.py prose\nx = 1\nEOF") == [], "a script that only mentions say.py is no record")
    two = cmd("prose", rec) + "\npython3 tools/check-card-words.py\npython3 tools/say.py note <<'EOF'\nnote record\nEOF\n" \
        "python3 - <<'PY'\npython3 tools/say.py quote <<'EOF'\nPY"
    ok_([k for k, _b in calls(two)] == ["prose", "note"], "every say call of one command is read; a line inside a script's heredoc is not")
    recs = [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": two}}]}}]
    ok_(bodies(recs, "note") == ["note record"], "bodies() finds the records of one kind in a transcript")
    return 1 if bad else 0


def main(argv):
    if "--test" in argv:
        return test()
    if not argv or argv[0] not in KINDS:
        print(__doc__.split("WHY")[0].strip())
        return 2
    text = sys.stdin.read()
    if not text.strip():
        print(f"NOT RECORDED: no {KINDS[argv[0]]} on stdin; pass it in a heredoc: python3 tools/say.py {argv[0]} <<'EOF' … EOF")
        return 1
    print(f"RECORDED ({KINDS[argv[0]]}): the text below is in this call, saved whole in the transcript; the gate tests it "
          f"as it tests a reply.\n{text.rstrip()}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
