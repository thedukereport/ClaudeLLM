#!/usr/bin/env python3
"""claude-hook-retire-gate.sh — the PreToolUse hook on Edit, Write and Bash that runs tools/retire_gate.py: a role
session puts a retirement into line 1 of its hand-off file only after its chat's first compression (Standing Rules §2.7).

Claude Code calls this before each Edit, Write and Bash call (tools/claude-settings.example.json shows the wiring). It
reads the hook JSON on stdin. Mode: book.toml [gates] handoff_retire, "warn" (the default: a line on stderr, the call
goes through) or "refuse" (exit 2: the call does not run, and the chat sees why). A fault in the check never blocks.
"""
import json
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)


def refusal(payload):
    import bookconfig as B
    import retire_gate as R
    name = str(payload.get("tool_name") or "")
    inp = payload.get("tool_input") or {}
    tp = payload.get("transcript_path") or ""
    if name == "Bash":
        return R.command_refusal(str(inp.get("command") or ""), tp)
    if name not in ("Edit", "Write", "MultiEdit"):
        return ""
    path = str(inp.get("file_path") or "")
    try:
        rel = os.path.relpath(os.path.realpath(path), os.path.realpath(str(B.VAULT)))
    except ValueError:
        return ""
    cur = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    if name == "Write":
        new = str(inp.get("content") or "")
    else:
        edits = inp.get("edits") or [inp]
        new = cur
        for e in edits:
            old_s, new_s = str(e.get("old_string") or ""), str(e.get("new_string") or "")
            if old_s:
                new = new.replace(old_s, new_s, -1 if e.get("replace_all") else 1)
    return R.check_write(rel.replace(os.sep, "/"), cur, new, tp)


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    try:
        why = refusal(payload)
    except Exception as e:  # noqa: BLE001
        print(f"(retire gate did not run: {type(e).__name__}: {str(e)[:160]})", file=sys.stderr)
        return 0
    if not why:
        return 0
    import bookconfig as B
    if B.gate_mode("handoff_retire") == "refuse":
        print(f"REFUSED (tools/retire_gate.py): {why}.", file=sys.stderr)
        return 2
    print(f"WARNING (tools/retire_gate.py): {why}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
