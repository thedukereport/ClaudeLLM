#!/usr/bin/env python3
"""role_read_gate.py — a role session writes cards only after it has read its own role file; and text applied from
chat only after the chat wrote the twelve-principle prose list for those words.

    import role_read_gate
    role_read_gate.check_role_file("cards.py")             # tools/cards.py add_version calls this
    role_read_gate.check_prose_list(new_text, "my-tool")    # call it from any tool that writes text approved in chat
    python3 tools/role_read_gate.py <session uuid>          # did that session read its role file?
    python3 tools/role_read_gate.py prose-check --text-file F   # would this session's prose list cover the text in F?
    python3 tools/role_read_gate.py template [--text-file F]    # the list to fill, one line per sentence and principle
    python3 tools/role_read_gate.py --test

WHY

    1. THE ROLE FILE. In the system this kit comes from, a fresh Editor chat started from a list that named the core
       rules and its hand-off but not `Methodology/Rules — Editor.md`, and three cards reached the author before it had
       read the Editor's own rules. A start message can forget a file; a gate that reads the transcript cannot.
    2. THE PROSE LIST. Asked "Did you use the prose check?", a chat had called the neurolinguistic-prose skill and given
       a one-line summary in place of the per-principle list. A list that names each principle and quotes each sentence
       of the text being applied is the only proof the pass was done on those words.

WHAT COUNTS

    1. A Read tool call on `Methodology/Rules — <Role>.md` with no offset past line 1, or a Bash call that cats it.
       A role with no such file passes.
    2. The chat's own words (its reply text, or a `tools/say.py prose` call) name at least eleven of the twelve
       principles of the neurolinguistic-prose skill, quote six words in a row of the text being applied, and between
       them quote six words in a row of each sentence of it (a sentence under six words, whole). Unchanged sentences
       count too: an audit of a passage covers every sentence in it.

MODES: book.toml [gates] role_file_read and chat_prose_list, "warn" (the default) or "refuse".
"""
import os
import re
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)
import chats as C  # noqa: E402

#: the skill's own names (Skills/neurolinguistic-prose/SKILL.md, "Twelve Principles"); plain words beside each are fine
PRINCIPLES = [r"agent visibility", r"verb priority", r"negation discipline", r"quantifier discipline",
              r"modal restraint", r"comparison specificity", r"emergence language", r"complex equivalence",
              r"mind[- ]reading", r"(?:rhetorical )?flourish discipline|rhetorical flourish", r"telegraphing",
              r"epistemic framing"]
NAMES = ["Agent Visibility", "Verb Priority", "Negation Discipline", "Quantifier Discipline", "Modal Restraint",
         "Comparison Specificity", "No Emergence Language", "No Complex Equivalence", "No Mind Reading",
         "Rhetorical Flourish Discipline", "Telegraphing Discipline", "Epistemic Framing Discipline"]
Refused = C.Refused


def read_role_file(path, role):
    name = f"Rules — {role}.md"
    for d in C.records(path):
        if d.get("type") != "assistant":
            continue
        for c in (d.get("message") or {}).get("content") or []:
            if not isinstance(c, dict) or c.get("type") != "tool_use":
                continue
            inp = c.get("input") or {}
            if c.get("name") == "Read" and str(inp.get("file_path", "")).endswith(name) and int(inp.get("offset") or 0) <= 1:
                return True
            cmd = str(inp.get("command", ""))
            if c.get("name") == "Bash" and name in cmd and re.search(r"\bcat\b", cmd):
                return True
    return False


def check_role_file(tool="cards.py"):
    """Warn (or refuse) when this role session has not read its own role file."""
    p = C.transcript(C.session())
    if not p:
        return
    role = C.role_of(p)
    if not role or not C.role_file(role).exists() or read_role_file(p, role):
        return
    C.stop("role_file_read", f"role-file gate: this {C.chat_name(role)} session has not read its role file. Read "
           f"{C.role_file(role)} whole (the Read tool, from line 1), after `python3 tools/role_brief.py \"{role}\"`, "
           "then write again (Standing Rules §2.9).", tool)


def _words(t):
    return re.findall(r"[a-z0-9']+", re.sub(r"<!--.*?-->|\[\^[^\]]+\]", " ", str(t or "").lower()))


ABBR = re.compile(r"(?:\b(?:Mr|Mrs|Ms|Dr|St|vs|p|pp|ed|eds|vol|cf|no|ch)|\b[A-Z])\.$", re.I)


def sentences(text):
    """The sentences of a paragraph; common abbreviations and initials kept whole."""
    t = re.sub(r"<!--.*?-->|\[\^[^\]]+\]", " ", str(text or ""))
    out = []
    for piece in re.split(r"(?<=[.!?])[\"”’)]?\s+(?=[\"“‘(]?[A-Z0-9])", t):
        if out and ABBR.search(out[-1].rstrip()):
            out[-1] = out[-1].rstrip() + " " + piece
        else:
            out.append(piece)
    return [x for x in out if x.strip()]


def own_texts(path):
    """The chat's reply text blocks, then the records it passed to `tools/say.py`."""
    recs = C.records(path)
    out = []
    for d in recs:
        if d.get("type") != "assistant":
            continue
        content = (d.get("message") or {}).get("content") or []
        for c in content if isinstance(content, list) else []:
            if isinstance(c, dict) and c.get("type") == "text":
                out.append(c.get("text") or "")
    try:
        import say
        out.extend(say.bodies(recs))
    except Exception:  # noqa: BLE001
        pass
    return out


def coverage(path, new_text):
    """(principles named by the list that quotes the text, the sentences no list quotes)."""
    texts = own_texts(path)
    w = _words(new_text)
    runs = {" ".join(w[i:i + 6]) for i in range(0, max(0, len(w) - 5))} or {" ".join(w)}
    best = []
    for t in texts:
        flat = " ".join(_words(t))
        if not any(r and r in flat for r in runs):
            continue
        named = [p for p in PRINCIPLES if re.search(p, t.lower())]
        if len(named) > len(best):
            best = named
    lists = " ".join(" ".join(_words(t)) for t in texts if sum(1 for p in PRINCIPLES if re.search(p, t.lower())) >= 11)
    uncovered = []
    for s in sentences(new_text):
        sw = _words(s)
        if len(sw) < 3:
            continue
        need = [" ".join(sw[i:i + 6]) for i in range(0, max(1, len(sw) - 5))] if len(sw) >= 6 else [" ".join(sw)]
        if not any(r in lists for r in need):
            uncovered.append(s.strip()[:80])
    return best, uncovered


def prose_list_fault(path, new_text):
    """"" when the chat's list covers the text, else the fault."""
    named, uncovered = coverage(path, new_text)
    if len(named) < 11:
        have = {NAMES[i] for i, rx in enumerate(PRINCIPLES) if rx in named}
        lacking = [x for x in NAMES if x not in have]
        return ("no reply of this chat quotes six words in a row of the text being applied and names the twelve "
                f"principles (the best names {len(named)}; not named: {', '.join(lacking)}). Write the "
                "neurolinguistic-prose check as reply text, one line per principle by its skill name and one line per "
                "sentence quoting six of its words, or pass it to `python3 tools/say.py prose <<'EOF' … EOF`")
    if uncovered:
        return (f"the list names the principles, and {len(uncovered)} sentence(s) of the text are quoted by no line of it: "
                + " | ".join(f"\"{u}…\"" for u in uncovered[:6]) + ". An audit of a passage covers every sentence in it")
    return ""


def check_prose_list(new_text, tool=""):
    p = C.transcript(C.session())
    if not p or not C.role_of(p):
        return
    why = prose_list_fault(p, new_text)
    if why:
        C.stop("chat_prose_list", "prose-list gate: " + why + ".", tool)


def template(text=""):
    lines = ["**The prose audit for <Ch##/L##>.**"]
    for s in sentences(text) if text else ["<each sentence of the paragraph>"]:
        lines.append(f"- \"{' '.join(_words(s)[:6])}…\": <what the principles found in this sentence, or no fault>")
    lines += [f"- Principle {i} — {n}: <found | no fault>" for i, n in enumerate(NAMES, 1)]
    return "\n".join(lines)


def test():
    import tempfile
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    ed = C.chat_name("Editor")
    title = {"type": "custom-title", "customTitle": f"{ed} #4"}
    use = lambda name, inp: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}  # noqa: E731
    txt = lambda t: {"type": "assistant", "message": {"content": [{"type": "text", "text": t}]}}  # noqa: E731
    para = ("Thomas Paine published Common Sense in Philadelphia in January 1776. "
            "The pamphlet argued that society and government have different origins.")
    rows = "\n".join(f"- Principle {i} — {n}: no fault." for i, n in enumerate(NAMES, 1))
    full = ("**The prose audit for Ch01/L3.**\n- \"thomas paine published common sense in\": the subject is Paine.\n"
            "- \"the pamphlet argued that society and\": the subject is the pamphlet, a document.\n" + rows)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.jsonl")
        C.write_jsonl(p, [title, use("Read", {"file_path": "/x/Methodology/Rules — Editor.md"})])
        ok_(read_role_file(p, "Editor"), "a Read of the role file from line 1 counts")
        C.write_jsonl(p, [title, use("Read", {"file_path": "/x/Methodology/Rules — Editor.md", "offset": 200})])
        ok_(not read_role_file(p, "Editor"), "a Read that starts at line 200 does not")
        C.write_jsonl(p, [title, use("Bash", {"command": "cat \"Methodology/Rules — Editor.md\""})])
        ok_(read_role_file(p, "Editor"), "a cat of the role file counts")
        C.write_jsonl(p, [title, use("Read", {"file_path": "/x/Methodology/Rules — QA.md"})])
        ok_(not read_role_file(p, "Editor"), "another role's file does not")
        C.write_jsonl(p, [title, txt(full)])
        ok_(prose_list_fault(p, para) == "", "a full list quoting both sentences covers the paragraph")
        C.write_jsonl(p, [title, txt(full.replace("- \"the pamphlet argued that society and\": the subject is the pamphlet, a document.\n", ""))])
        f = prose_list_fault(p, para)
        ok_("The pamphlet argued" in f, "a list that skips the second sentence names that sentence")
        C.write_jsonl(p, [title, txt("All twelve principles pass on Thomas Paine published Common Sense in Philadelphia.")])
        ok_("not named" in prose_list_fault(p, para), "a one-line summary in place of the list is refused")
        C.write_jsonl(p, [title, use("Bash", {"command": "python3 tools/say.py prose <<'EOF'\n" + full + "\nEOF"})])
        ok_(prose_list_fault(p, para) == "", "the same list passed to say.py prose counts")
    ok_(len(sentences("Dr. Rush read it. J. Adams did not. It sold.")) == 3, "the sentence split keeps Dr. and initials whole")
    return 1 if bad else 0


def main(argv):
    if argv and argv[0] == "template":
        text = open(argv[argv.index("--text-file") + 1], encoding="utf-8").read() if "--text-file" in argv else ""
        print(template(text))
        return 0
    if argv and argv[0] == "prose-check":
        text = open(argv[argv.index("--text-file") + 1], encoding="utf-8").read()
        p = C.transcript(C.session())
        why = prose_list_fault(p, text) if p else "no transcript for this session"
        print(f"NOT COVERED: {why}" if why else "ok: this chat's prose list covers every sentence of the text")
        return 1 if why else 0
    if "--test" in argv:
        return test()
    if not argv:
        print(__doc__.split("WHY")[0].strip())
        return 2
    p = C.transcript(argv[0])
    if not p:
        print("no transcript for that session")
        return 2
    role = C.role_of(p)
    print(f"role: {role}; read its role file: {read_role_file(p, role) if role else 'n/a'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
