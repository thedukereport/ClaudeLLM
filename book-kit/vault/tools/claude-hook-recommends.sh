#!/usr/bin/env python3
"""claude-hook-recommends.sh — the Stop hook: when a session ends its turn, the checks that read its last message and
its transcript.

Claude Code calls this on Stop (tools/claude-settings.example.json shows the wiring). It reads the hook JSON on stdin,
takes the session's last message (the payload's last_assistant_message, or the last assistant text in transcript_path),
and runs:

    tools/recommends.py   a message that names a problem with no recommendation (warn only)
    tools/inbox_wake.py   an item put in another role's Inbox this turn with no message sent after it (warn only)
    tools/viewer_open.py  a file put to the author for an ok that did not reach the side viewer (book.toml [gates]
                          stop_viewer_open: "warn", or "refuse" to block the stop once)

It runs no model and spends no tokens. It always exits 0. A finding prints a systemMessage (a warning line in the
chat); a refusal returns "decision": "block" with the fix, so the chat fixes it before its turn ends, but never when
the payload says stop_hook_active, so a false finding never traps a chat. One JSON object goes to stdout whatever the
checks find. A check that fails to run says nothing: the hook never stops a turn for its own fault.

Add a check of your own here the same way: import it, run it on the text, append its line to msgs.
"""
import json
import os
import sys

TOOLS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, TOOLS)


def last_message(payload):
    m = payload.get("last_assistant_message")
    if isinstance(m, str) and m.strip():
        return m
    path = payload.get("transcript_path") or ""
    if not path or not os.path.exists(path):
        return ""
    last = ""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if e.get("type") != "assistant":
                continue
            content = (e.get("message") or {}).get("content")
            text = content if isinstance(content, str) else "\n".join(
                c.get("text", "") for c in content or [] if isinstance(c, dict) and c.get("type") == "text")
            if text.strip():
                last = text
    return last


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return 0
    msgs, block = [], ""
    tp = payload.get("transcript_path") or ""
    text = ""
    try:
        text = last_message(payload)
    except Exception:  # noqa: BLE001
        pass
    role = None
    try:
        import chats as C
        role = C.role_of(tp) if tp else None
    except Exception:  # noqa: BLE001
        pass
    try:
        import inbox_wake
        import chats as C
        w = inbox_wake.warning(inbox_wake.posts_unanswered(C.records(tp))) if tp and os.path.exists(tp) else ""
        if w:
            msgs.append(w)
    except Exception:  # noqa: BLE001
        pass
    try:
        import viewer_open
        import bookconfig as B
        vf = viewer_open.stop_findings(text, tp, role)
        if vf:
            msgs.append(viewer_open.warning(vf))
            if B.gate_mode("stop_viewer_open") == "refuse" and not payload.get("stop_hook_active"):
                block = "Before you end the turn, show the author the file(s) waiting on an ok: " + " | ".join(
                    f"{p}: {w}" for p, w in vf[:4])
    except Exception:  # noqa: BLE001
        pass
    try:
        import recommends
        why = recommends.finding(text) if text else ""
        if why:
            msgs.append("Recommendation check (warn only): " + why)
    except Exception:  # noqa: BLE001
        pass
    if block:
        print(json.dumps({"decision": "block", "reason": block, "systemMessage": "\n".join(msgs)}))
    elif msgs:
        print(json.dumps({"systemMessage": "\n".join(msgs)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
