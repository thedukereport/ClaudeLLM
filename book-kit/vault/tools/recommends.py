#!/usr/bin/env python3
"""recommends.py — a report or audit going to the author ends on a recommendation.

    python3 tools/recommends.py --file <report.md>      # exit 0 when it ends on one, 1 (with the finding) when not
    echo "<report text>" | python3 tools/recommends.py  # the same, from stdin

WHY

    Standing Rules §3: a problem goes to the author with a proposed solution. A report that lists faults and stops
    leaves the author to work out what to do; the author of the system this kit comes from asked, of such a report,
    where the recommendation was. Warn only: a finding for the writer, never a refusal.

WHAT COUNTS

    In the last section (after the last markdown heading) or the last five non-empty lines: a line that opens
    "Recommendation", "Recommended", "My recommendation" or "I recommend" (after any bullet, number or bold marks); or a
    list of choices whose first is marked "(Recommended)". A text that names no problem needs none: has_problem() looks
    for fault, finding, refused, fails, broken, missing, wrong, error, problem.
"""
import re
import sys
from pathlib import Path

OPENS = re.compile(r"^\s*(?:[-*>]|\d+[.)])?\s*(?:\*\*|__)?\s*(?:my\s+)?(?:recommendation|recommended|i recommend)\b", re.I)
CHOICE = re.compile(r"^\s*(?:[-*]|\d+[.)]|\(?[a-dA-D][.)])\s*.*\brecommended\b", re.I)
PROBLEM = re.compile(r"\b(?:faults?|findings?|refused|refuses|fails?|failed|broken|missing|wrong|errors?|problems?)\b", re.I)


def has_problem(text):
    return bool(PROBLEM.search(str(text or "")))


def ends_on_recommendation(text):
    lines = str(text or "").split("\n")
    heads = [i for i, l in enumerate(lines) if re.match(r"^#{1,6}\s", l)]
    last_section = [l for l in lines[(heads[-1] if heads else 0):] if l.strip()]
    tail = [l for l in lines if l.strip()][-5:]
    for block in (last_section, tail):
        if any(OPENS.match(l) for l in block):
            return True
        opts = [l for l in block if re.match(r"^\s*(?:[-*]|\d+[.)]|\(?[a-dA-D][.)])\s", l)]
        if opts and CHOICE.match(opts[0]):
            return True
    return False


def finding(text):
    """"" when the text may go to the author; otherwise the finding for the writer."""
    if not has_problem(text) or ends_on_recommendation(text):
        return ""
    return ("this report names a problem and does not end on a recommendation (Standing Rules §3): end it with a line "
            "that opens \"Recommendation:\" or \"I recommend\", or with choices whose first is marked (Recommended)")


def main(argv):
    if "--test" in argv:
        cases = [("Two notes are missing their page.", True), ("Two notes are missing their page.\n\nRecommendation: add them.", False),
                 ("All twelve notes check out.", False), ("## Faults\n- one\n\n## Choices\n1. Fix it (Recommended)\n2. Leave it", False)]
        bad = sum(bool(finding(t)) != want for t, want in cases)
        for t, want in cases:
            print(("ok " if bool(finding(t)) == want else "BAD") + f"  {'finding' if want else 'none'}: {t[:50]!r}")
        return 1 if bad else 0
    t = Path(argv[argv.index("--file") + 1]).read_text(encoding="utf-8") if "--file" in argv else sys.stdin.read()
    f = finding(t)
    print(f"WARNING {f}" if f else "ok: it ends on a recommendation, or names no problem")
    return 1 if f else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
