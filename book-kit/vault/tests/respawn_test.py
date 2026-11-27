#!/usr/bin/env python3
"""respawn_test.py — the chat-respawn tools (Standing Rules §2.7–§2.9), each on a copy of the sample vault.

    python3 vault/tests/respawn_test.py

It proves:
  1. each tool's own self-test passes: start_recap, role_read_gate, say, retire_gate, handoff, start_gate,
     inbox_wake, viewer_open, yr_sleep, recommends;
  2. role_brief.py prints the FIRST ACT, the wake list, the role's files and its role file's headings, and rebuilds
     Methodology/Known Traps/ from the You're Right Log;
  3. role_brief.py --start-message gives the five steps and the task, and refuses a title an open chat already holds
     (a made app record);
  4. inbox_post.py --write appends one Inbox item, and the next brief lists it;
  5. the start hook refuses (exit 2) a start card for a held title, and passes a free one;
  6. the retire hook refuses a retiring line 1 from a chat with no compression (handoff_retire = "refuse"), and passes
     it after one;
  7. the Stop hook prints one JSON object, with the recommendation check's line for a report that names a problem;
  8. cards.py add from a role chat (a made transcript titled "Book - Editor #1") is refused with start_recap and
     role_file_read at "refuse" until the transcript shows a Read of the role file and the five lines; then it goes in.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cardtest as T  # noqa: E402

bad = []
TOOLS = T.TOOLS


def run(v, tool, *args, stdin=None, **env):
    e = dict(os.environ, BOOK_VAULT=str(v), BOOK_SESSION="test-respawn")
    e.pop("CLAUDE_CODE_SESSION_ID", None)
    e.update({k: str(x) for k, x in env.items()})
    return subprocess.run([sys.executable, str(TOOLS / tool), *map(str, args)], cwd=v, env=e, input=stdin,
                          capture_output=True, text=True, timeout=150)


def check(cond, name, detail=""):
    print(("ok " if cond else "BAD") + "  " + name)
    if not cond:
        bad.append(name + (": " + detail[-600:] if detail else ""))


def gate(v, key, mode):
    p = v / "book.toml"
    t = p.read_text(encoding="utf-8")
    lines = [l for l in t.splitlines() if not l.startswith(key + " ")]
    i = lines.index("[gates]") + 1
    lines.insert(i, f'{key} = "{mode}"')
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")


def app_record(d, v, local_id, title, cli=""):
    p = Path(d) / "acct" / "org"
    p.mkdir(parents=True, exist_ok=True)
    (p / f"{local_id}.json").write_text(json.dumps({"sessionId": local_id, "title": title, "cwd": str(v),
                                                    "isArchived": False, "cliSessionId": cli, "createdAt": 1}))


with T.sample_copy() as v, tempfile.TemporaryDirectory() as d:
    apps, tasks, projects = Path(d) / "apps", Path(d) / "tasks", Path(d) / "projects"
    for p in (apps, tasks, projects / "-vault"):
        p.mkdir(parents=True)
    iso = dict(BOOK_APP_SESSIONS=apps, BOOK_SCHEDULED_TASKS=tasks, BOOK_PROJECTS=projects)

    # 1
    for tool in ("start_recap.py", "role_read_gate.py", "say.py", "retire_gate.py", "handoff.py", "start_gate.py",
                 "inbox_wake.py", "viewer_open.py", "yr_sleep.py", "recommends.py"):
        r = run(v, tool, "--test", **iso)
        check(r.returncode == 0 and "BAD" not in r.stdout, f"1: {tool} --test", r.stdout + r.stderr)

    # 2
    r = run(v, "role_brief.py", "Editor", **iso)
    out = r.stdout
    check(r.returncode == 0 and "FIRST ACT" in out and "HOW EACH ROLE WAKES" in out and "YOU WRITE" in out
          and "## A proposal without the current text" in out, "2: the brief prints its parts", out + r.stderr)
    traps = v / "Methodology" / "Known Traps" / "Editor.md"
    check(traps.exists() and "Notes holding body content" in traps.read_text(encoding="utf-8")
          and "Known Traps rebuilt now" in out, "2: Known Traps rebuilt from the sample's You're Right Log", out)
    qa = v / "Methodology" / "Known Traps" / "QA.md"
    check(qa.exists() and "Hand-off and respawn" in qa.read_text(encoding="utf-8"), "2: QA's brief holds QA's own catch")

    # 3
    r = run(v, "role_brief.py", "Editor", "--start-message", "--task", "Chapter 2, the attribution cards",
            "--title", "Book - Editor #2", **iso)
    check(r.returncode == 0 and "five-line start recap" in r.stdout and r.stdout.rstrip().endswith("attribution cards")
          and "start_recap.py say" in r.stdout, "3: the start message gives the steps, then the task", r.stdout + r.stderr)
    app_record(apps, v, "local_ed2", "Book - Editor #2")
    r = run(v, "role_brief.py", "Editor", "--start-message", "--title", "Book - Editor #2", **iso)
    check(r.returncode == 1 and "REFUSED" in r.stdout and "local_ed2" in r.stdout,
          "3: a start message for a title an open chat holds is refused", r.stdout + r.stderr)

    # 4
    r = run(v, "inbox_post.py", "Fact-checker", "--from", "Book - Editor #1", "--text", "read the Ch02/L3 heading", "--write", **iso)
    hand = (v / "Handoffs" / "Fact-checker.md").read_text(encoding="utf-8")
    check(r.returncode == 0 and "from Book - Editor #1: read the Ch02/L3 heading" in hand.split("## Inbox", 1)[-1]
          and "SendMessage" in r.stdout, "4: inbox_post appends to the Inbox and prints the message", r.stdout + r.stderr)
    r = run(v, "role_brief.py", "Fact-checker", "--no-rebuild", **iso)
    check("read the Ch02/L3 heading" in r.stdout, "4: the next brief lists the item", r.stdout)

    # 5
    held = json.dumps({"tool_name": "mcp__ccd_session__start_session",
                       "tool_input": {"initiation": "own_initiative", "title": "Book - Editor #2", "prompt": "…"}})
    r = run(v, "start_gate.py", stdin=held, **iso)
    check(r.returncode == 2 and "REFUSED" in r.stderr, "5: the start hook refuses a held title", r.stderr)
    r = run(v, "start_gate.py", stdin=held.replace("#2", "#3"), **iso)
    check(r.returncode == 0, "5: the start hook passes a free title", r.stderr)

    # 6
    gate(v, "handoff_retire", "refuse")
    plain, comp = Path(d) / "plain.jsonl", Path(d) / "comp.jsonl"
    plain.write_text(json.dumps({"type": "user", "message": {"content": "go"}}) + "\n")
    comp.write_text(json.dumps({"type": "system", "subtype": "compact_boundary"}) + "\n")
    ed = v / "Handoffs" / "Editor.md"
    first = ed.read_text(encoding="utf-8").split("\n", 1)[0]
    pay = lambda tp: json.dumps({"tool_name": "Edit", "transcript_path": str(tp), "tool_input": {  # noqa: E731
        "file_path": str(ed), "old_string": first,
        "new_string": "WORKING: nothing — 2026-01-05T10:00Z, handed off to Book - Editor #3 (Book - Editor #2 · retired)"}})
    r = run(v, "claude-hook-retire-gate.sh", stdin=pay(plain), **iso)
    check(r.returncode == 2 and "compression" in r.stderr, "6: a retiring line 1 with no compression is refused", r.stderr)
    r = run(v, "claude-hook-retire-gate.sh", stdin=pay(comp), **iso)
    check(r.returncode == 0, "6: the same edit after a compression passes", r.stderr)

    # 7
    r = run(v, "claude-hook-recommends.sh", stdin=json.dumps({"last_assistant_message": "Two notes are missing their page."}), **iso)
    try:
        o = json.loads(r.stdout)
    except ValueError:
        o = {}
    check(r.returncode == 0 and "Recommendation check" in o.get("systemMessage", ""), "7: the Stop hook warns, as one JSON object",
          r.stdout + r.stderr)
    r = run(v, "claude-hook-recommends.sh", stdin=json.dumps({"last_assistant_message": "Done.\n\nRecommendation: approve it."}), **iso)
    check(r.returncode == 0 and r.stdout.strip() == "", "7: nothing to say, nothing printed", r.stdout)

    # 8
    gate(v, "start_recap", "refuse")
    gate(v, "role_file_read", "refuse")
    uuid = "11111111-2222-3333-4444-555555555555"
    tr = projects / "-vault" / f"{uuid}.jsonl"
    title = {"type": "custom-title", "customTitle": "Book - Editor #1"}
    T.ledger(v, 2, "Reflection and Choice") if hasattr(T, "ledger") else None
    para = ("Alexander Hamilton addressed the first *Federalist* paper \"To the People of the State of New York.\""
            "[^fed1_heading]")
    rec = {"id": "t-role-chat", "title": "Ch 02 · t-role-chat", "chapter": "Ch 02", "where": "Ch02/L3 (block 0bdbc7)",
           "status": "yours", "current": [{"where": "Ch02/L3 (block 0bdbc7)", "text": para}], "proposedPara": para}
    cf = v / "tmp-card.json"
    cf.write_text(json.dumps(rec), encoding="utf-8")
    tr.write_text(json.dumps(title) + "\n" + json.dumps({"type": "assistant", "message": {"content": [
        {"type": "text", "text": "Building the card now."}]}}) + "\n")
    r = run(v, "cards.py", "add", cf, "--why", "test", "--by", "Editor", CLAUDE_CODE_SESSION_ID=uuid, **iso)
    check(r.returncode == 1 and "role-file gate" in r.stdout, "8: a role chat that has not read its role file is refused", r.stdout + r.stderr)
    with tr.open("a") as fh:
        fh.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read",
                 "input": {"file_path": str(v / "Methodology" / "Rules — Editor.md")}}]}}) + "\n")
    r = run(v, "cards.py", "add", cf, "--why", "test", "--by", "Editor", CLAUDE_CODE_SESSION_ID=uuid, **iso)
    check(r.returncode == 1 and "start-recap gate" in r.stdout, "8: then, with no start recap, refused again", r.stdout + r.stderr)
    five = ("Role: Book - Editor #1\nTask: the Ch02/L3 card\nRules: §5.1 current then proposed, §2.9 the recap\n"
            "First step: read Chapter 2 end to end\nBlocking: nothing")
    with tr.open("a") as fh:
        fh.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash",
                 "input": {"command": "python3 tools/start_recap.py say <<'EOF'\n" + five + "\nEOF"}}]}}) + "\n")
    r = run(v, "cards.py", "add", cf, "--why", "test", "--by", "Editor", CLAUDE_CODE_SESSION_ID=uuid, **iso)
    check(r.returncode == 0 and "t-role-chat v1 written" in r.stdout, "8: with both, the card goes in", r.stdout + r.stderr)

print("\n" + ("respawn_test: all pass" if not bad else f"respawn_test: {len(bad)} FAILED\n  " + "\n  ".join(bad)))
sys.exit(1 if bad else 0)
