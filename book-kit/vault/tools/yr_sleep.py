#!/usr/bin/env python3
"""yr_sleep.py — the You're Right Log, worked through between the author's sessions: grouped, promoted, prepared,
measured. It writes Methodology/Known Traps/: one brief per role, and a report.

    python3 tools/yr_sleep.py            # write the report and the briefs; print the report
    python3 tools/yr_sleep.py --dry-run  # print only
    python3 tools/yr_sleep.py --test

WHY

    Each catch the author makes ("you're right, that note retells the paragraph") goes into Methodology/You're Right
    Log.md the turn it happens (Standing Rules §7). A log nobody reads changes nothing: the next fresh chat makes the
    same mistake. Two ideas, put to work: a correction becomes a check (the Agile Monkeys' "Attention Is All You Have":
    the author's attention is the scarce thing, so measure what reaches it); and the time between questions is used to
    work through what changes slowly, so the next question costs less (Lin et al., "Sleep-time Compute", arXiv
    2504.13171). What this prepares is pointers and tests, never a fact about the book.

WHAT IT DOES

    1. GROUP. Reads the log whole and puts each entry in the group of the fault behind it (GROUPS below, first match
       wins, by the entry's own words). An entry no rule places is "Other": add a group when "Other" grows.
    2. PROMOTE. For each group, the checks its entries' "Closed … check <commit>: <what>" lines name; a group with no
       check is OPEN: the role's reading guards it.
    3. PREPARE. One brief per role, Methodology/Known Traps/<Role>.md: the groups that role has tripped on (by the
       role's name in the entry's heading, else anywhere in it), newest first, each with the one test to run before a
       card or report reaches the author, and the check that guards it. tools/role_brief.py rebuilds and prints it at
       each session start.
    4. MEASURE. Per group and ISO week: the entries, and those caught on something the author had approved; and, from
       the event log, the author's words calling a question needless or a thing asked again. The experiment works if
       they fall week on week.
    5. REPORT. Methodology/Known Traps/Report.md, and the same on screen.

    A section of a brief whose heading says "keep when this file is rebuilt" survives each rebuild.

THE LOG'S ENTRY FORMS

    ## 2026-01-05 — Book - Editor #3: the note retold its paragraph
    The author's words: "…"
    Closed 2026-01-05 by check 1a2b3c4: check-note-content.py flags a note that repeats its paragraph.

    or one line: - 2026-01-05 · Book - Editor #3: … (a "Closed …" line may follow within three lines)
"""
import collections
import datetime
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import bookconfig as B  # noqa: E402
import chats as C  # noqa: E402

LOG = B.METHODOLOGY / "You're Right Log.md"
OUT = B.METHODOLOGY / "Known Traps"

#: (group, the words that place an entry in it, the one test before anything reaches the author). First match wins.
#: These come from the faults that recurred in the system this kit comes from; edit them to your book's.
GROUPS = [
    ("Hand-off and respawn", r"hand(?:ed)?[- ]off|successor|respawn|start card|compression|retired|second (?:chat|session) of",
     "Run tools/handoff.py <Role> before any start; start a successor only by its one start card, and only at the "
     "chat's first compression (Standing Rules §2.7, §2.8)."),
    ("Cutting instead of finding", r"for want of a source|cut (?:it )?because|cannot find .{0,80}(?:cut|remov)|unsourced .{0,40}cut",
     "Before any cut for want of a source, search the ledger, the Claims rows and the library, and log the search; only "
     "then ask the author for the source."),
    ("Notes holding body content", r"note[s]? (?:has|holds|with) (?:content|body)|body content|belongs in the body|retell",
     "Read each note on the card against its paragraph: a note gives where, never what; content the body lacks goes into "
     "the body."),
    ("Pointers to another part of the book", r"telegraph|see chapter|chapter pointer|points? (?:the reader )?to another",
     "Search the card's body and notes for Chapter N, Part …, Appendix X, \"see note N\": none may point inside the book."),
    ("Invented persons", r"invent\w* (?:a )?(?:person|people)|imaginary people|generic singular|strawman",
     "Read each subject: a named person, a body with documented members, or the plural class; never \"a person who\"."),
    ("Mind reading", r"mind[- ]reading|state of mind|inner act|what (?:he|she|they) (?:felt|wanted|intended)",
     "For each verb of thought or feeling, name the document that shows it; with none, write what the person did."),
    ("Universals and flourishes", r"universal|\"never\"|'never'|nothing else|flourish",
     "Mark each every, all, never, none, each, whole: keep it only where it holds for each case a reader could check."),
    ("Banned words", r"banned word|banned\b",
     "Run tools/check-card-words.py on the card's text and its own words before it goes out."),
    ("Abstraction and plain language", r"abstract|plain language|nominaliz|makes no sense",
     "Read each sentence for an actor and an act; a sentence about a thing or an idea doing something is rewritten "
     "with the person."),
    ("Recap and redundancy", r"recapitulat|redundan|restat|recap",
     "Read the place the idea already stands; a second telling that does the same job is cut."),
    ("Reading, not grepping; sources", r"\bread\b|grep|hallucinat|fact-check|Claims|ledger|source|search",
     "Open the Claims file and the source and read the unit whole before writing anything about it; a zero from a "
     "search is about the search."),
    ("Card desk and presses", r"card desk|press|Approve|Undo|withdraw",
     "Press through a copy of the desk (tests/card_desk_test.py) before a desk change goes live."),
    ("Collisions and routing", r"collision|wrong place|route|routing|relay|Inbox",
     "Send the question to its one asker: words on a card; process through the Managing Editor."),
    ("Asking instead of doing", r"permission|why (?:is this|do you keep|are you) (?:a question|asking)|not need to ask",
     "Before asking the author, read Standing Rules §2, §6, §8: reading, the prose audit and a role's own work need no ask."),
    ("The author's words changed", r"my words|verbatim|overwr|I did not tell you to",
     "Diff the author's words before and after: none of them change unless the card shows the fault and the fix."),
    ("Stated without checking the record", r"told me|you said there (?:were|was)|state of",
     "Read the thing the author sees (the desk, the file, the log) before stating its state."),
    ("Environment and installs", r"install|environment|brew|pip\b",
     "Read the computer's state and the tool's needs before proposing any install."),
]
NEEDLESS = re.compile(r"don't need (?:my|to ask)|do not need my|why (?:is this a question|do you keep asking|are you asking)|"
                      r"stop asking|I don't need to approve|you should not need to ask|just write it|without asking", re.I)
AGAIN = re.compile(r"\bagain\b|recurring|keeps? (?:happening|asking)|once again|for the (?:second|third) time", re.I)
KEEP = "keep when this file is rebuilt"


def head_role(text):
    """The role an entry's head names ("## 2026-01-05 — Book - Editor #3: …"), or None."""
    m = re.match(r"^(?:- |## )20\d\d-\d\d-\d\d(?: · |, |\s+[—–-]\s+)(" + re.escape(C.PREFIX) + r"[^:#(]+)", text)
    return C.role_of_title(m.group(1).strip()) if m else None


def entries(text=None):
    """[(date, text, closed line)] for each entry, in the heading form and the one-line form."""
    if text is None:
        text = LOG.read_text(encoding="utf-8") if LOG.exists() else ""
    lines = text.split("\n")
    out = []
    for i, l in enumerate(lines):
        m = re.match(r"## (20\d\d-\d\d-\d\d)\s+[—–-]\s+\S", l)
        if m:
            end = next((j for j in range(i + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
            body = [x for x in lines[i + 1:end] if x.strip()]
            closed = next((x for x in body if re.search(r"\bClosed 20", x)), "")
            out.append((m.group(1), l + " " + " ".join(x for x in body if x != closed), closed))
            continue
        m2 = re.match(r"- (20\d\d-\d\d-\d\d)(?: · |, )", l)
        if m2:
            closed = next((x for x in lines[i + 1:i + 4] if re.search(r"\bClosed 20", x)), "")
            out.append((m2.group(1), l, closed))
    return out


def role_hit(text, role):
    h = head_role(text)
    if h:
        return h == role
    return bool(re.search(r"\b" + re.escape(role) + r"\b", text))


def group_of(text):
    for name, rx, _ in GROUPS:
        if re.search(rx, text, re.I):
            return name
    return "Other"


def week(d):
    y, w, _ = datetime.date.fromisoformat(d).isocalendar()
    return f"{y}-W{w:02d}"


def keep_marked(old, new):
    kept = []
    for m in re.finditer(r"(?ms)^(##[^\n]*" + re.escape(KEEP) + r"[^\n]*\n.*?)(?=^## |\Z)", str(old or "")):
        sec = m.group(1).rstrip()
        if sec.split("\n", 1)[0].strip() not in new:
            kept.append(sec)
    return new.rstrip() + ("\n\n" + "\n\n".join(kept) if kept else "")


def run(write=True, text=None):
    es = entries(text)
    groups = collections.OrderedDict((g[0], []) for g in GROUPS)
    groups["Other"] = []
    for d, t, c in es:
        groups[group_of(t)].append((d, t, c))
    tests = {g[0]: g[2] for g in GROUPS}
    tests["Other"] = "Read the entry itself; it fits no group yet."
    checks = {}
    for g, rows in groups.items():
        hs = collections.OrderedDict()
        for _d, _t, c in rows:
            for m in re.finditer(r"check ([0-9a-f]{7,40}):? (.*?)(?:\.\s|\.$|$)", c):
                hs.setdefault(m.group(1)[:7], m.group(2).strip())
        checks[g] = hs
    per = {g: collections.Counter(week(d) for d, _, _ in rows) for g, rows in groups.items()}
    after = {g: collections.Counter(week(d) for d, t, _ in rows if re.search(r"approv", t, re.I)) for g, rows in groups.items()}
    needless, twice = collections.Counter(), collections.Counter()
    try:
        import vaultlog
        for e in vaultlog.fold("decision.recorded"):
            if e.get("actor") != B.AUTHOR_ACTOR or not str(e.get("ts") or "")[:10]:
                continue
            t = " ".join(str(e.get(k) or "") for k in ("text", "words", "note"))
            if NEEDLESS.search(t):
                needless[week(str(e["ts"])[:10])] += 1
            if AGAIN.search(t):
                twice[week(str(e["ts"])[:10])] += 1
    except Exception:  # noqa: BLE001
        pass
    weeks = sorted({week(d) for d, _, _ in es} | set(needless) | set(twice))[-6:]
    today = datetime.date.today().isoformat()
    rep = ["# Known traps — the You're Right Log, grouped, promoted and measured", "",
           f"Written {today} by tools/yr_sleep.py. Pointers and tests only, no claim about the book.", "",
           f"{len(es)} entries in the log.", "",
           "## The groups", "", "| Group | Entries | Check that stops it | Open? |", "|---|---|---|---|"]
    for g, rows in groups.items():
        if rows:
            ch = "; ".join(f"{h} ({w[:70]})" for h, w in checks[g].items()) or "—"
            rep.append(f"| {g} | {len(rows)} | {ch} | {'OPEN: the role reading guards it' if not checks[g] else ''} |")
    rep += ["", "## Week by week (entries · caught on something approved)", "",
            "| Group | " + " | ".join(weeks) + " |", "|---|" + "---|" * len(weeks)]
    for g in groups:
        if any(per[g][w] for w in weeks):
            rep.append(f"| {g} | " + " | ".join(f"{per[g][w]} · {after[g][w]}" for w in weeks) + " |")
    rep.append("| **The author's words: a question needless** | " + " | ".join(str(needless[w]) for w in weeks) + " |")
    rep.append("| **The author's words: asked or caught again** | " + " | ".join(str(twice[w]) for w in weeks) + " |")
    rep += ["", "The experiment works if these counts fall week on week. The last two rows come from the author's own "
                "words in the event log, matched by phrase: each match is a place to read, not a verdict.", ""]
    briefs = {}
    for role in C.ROLES:
        mine = [(g, rows) for g, rows in groups.items() if any(role_hit(t, role) for _, t, _ in rows)]
        b = [f"# Known traps — {role}", "",
             f"Read at session start, beside your hand-off file (tools/role_brief.py prints it). Written by "
             f"tools/yr_sleep.py from Methodology/You're Right Log.md ({today}). Each section: the fault, how often it "
             f"reached the author, the one test to run before your card or report reaches the author, and the check "
             f"that guards it.", ""]
        if not mine:
            b.append("No entry of the log names this role yet.")

        def key(x):
            ds = [d for d, t, _ in x[1] if role_hit(t, role)]
            return (max(ds), len(ds))
        for g, rows in sorted(mine, key=key, reverse=True):
            n = sum(1 for _, t, _ in rows if role_hit(t, role))
            last = max(d for d, t, _ in rows if role_hit(t, role))
            b += [f"## {g} — {n} time(s), last {last}", "", f"- Test: {tests[g]}",
                  f"- Check: {', '.join(checks[g]) or 'none: your reading guards it'}", ""]
        briefs[role] = "\n".join(b)
    report = "\n".join(rep)
    if write:
        import vaultlog
        OUT.mkdir(parents=True, exist_ok=True)
        old = lambda f: f.read_text(encoding="utf-8") if f.exists() else ""  # noqa: E731
        vaultlog.write_file(OUT / "Report.md", keep_marked(old(OUT / "Report.md"), report) + "\n", tool="tools/yr_sleep.py",
                            why="the You're Right Log grouped, promoted and measured", backup=False)
        for role, t in briefs.items():
            vaultlog.write_file(OUT / f"{role}.md", keep_marked(old(OUT / f"{role}.md"), t) + "\n", tool="tools/yr_sleep.py",
                                why=f"the known-traps brief for {role}", backup=False)
    return report, groups, checks, briefs


def test():
    bad = 0

    def ok_(c, name):
        nonlocal bad
        print(("ok " if c else "BAD") + "  " + name)
        bad += not c
    ed, qa = C.chat_name("Editor"), C.chat_name("QA")
    log = (f"# You're Right Log\n\n## 2026-01-05 — {ed} #3: the note retold its paragraph\n"
           "The author's words: \"the note holds body content\".\n"
           "Closed 2026-01-05 by check 1a2b3c4: check-note-content.py flags a note that repeats its paragraph.\n\n"
           f"## 2026-01-12 — {qa} #2: handed off long before its compression\nThe successor started cold.\n\n"
           f"- 2026-01-13 · {ed} #4: asked the author whether to run the prose audit; routed through the Managing Editor\n")
    es = entries(log)
    ok_(len(es) == 3, f"both entry forms are read ({len(es)} entries)")
    ok_(group_of(es[0][1]) == "Notes holding body content" and group_of(es[1][1]) == "Hand-off and respawn",
        "each entry lands in the group of its fault")
    _r, groups, checks, briefs = run(write=False, text=log)
    ok_("1a2b3c4" in checks["Notes holding body content"], "the check its Closed line names is promoted")
    ok_("Notes holding body content" in briefs["Editor"] and "Hand-off and respawn" not in briefs["Editor"]
        and "Hand-off and respawn" in briefs["QA"], "each role's brief holds the groups that role tripped on")
    ok_("Managing Editor" not in [r for r in briefs if "Asking" in briefs[r]] or "Asking" not in briefs["Managing Editor"],
        "an entry whose heading names the Editor is the Editor's, though it names the Managing Editor")
    old = "# Known traps — Editor\n\n## House rule — keep when this file is rebuilt\n\n- Test: read the style sheet.\n"
    ok_("House rule" in keep_marked(old, briefs["Editor"]), "a section marked to keep survives the rebuild")
    return 1 if bad else 0


def main(argv):
    if "--test" in argv:
        return test()
    report, _g, _c, briefs = run(write="--dry-run" not in argv)
    print(report)
    if "--dry-run" not in argv:
        print("Briefs: " + ", ".join(str((OUT / f"{r}.md").relative_to(B.VAULT)) for r in briefs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
