# When a chat gets long or compresses

A chat holds a limited amount of conversation. When it fills up, Claude compresses the earlier part into a summary and keeps going. A summary keeps the gist and loses detail: the rules the chat read at the start, the rulings you gave, the exact place it stopped, and the skills it called (they come back cut short). The system plans for this. The hand-off files and the rule files hold what a chat needs, so a new chat can pick up the work in minutes.

The prompts for each step are in `Chat Prompts.md` in your vault. Set it up once: replace `<VAULT>` with the full path to your vault.

## Name each chat for its role and number

Title each role chat `Book - <Role> #<n>`: `Book - Editor #1`, `Book - QA #1`. The prefix is yours to set (`book.toml` `[chats] prefix`). The tools read a chat's role from its title, so a chat titled this way gets the start brief, the gates and the hand-off steps below, and a chat with any other title is left alone.

## The first message, and the first reply

A new role chat's first message comes from one command:

```bash
python3 tools/role_brief.py Editor --start-message --task "Chapter 3, the cards from the Fact-checker's reads" --title "Book - Editor #4"
```

It tells the chat to read its brief (`tools/role_brief.py Editor`), its role file whole, and its hand-off file, and then to write five lines before any work: Role, Task, Rules, First step, Blocking. Check that first reply: if a chat starts work without the five lines, it has not read its rules. `tools/cards.py` warns about a card from such a chat, or refuses it once you set `start_recap` and `role_file_read` to "refuse" in `book.toml` `[gates]`.

## At the first compression: hand off

When a role chat compresses, it does not carry on from the summary. It finishes the card in hand, writes its own part of its hand-off file, and runs `python3 tools/handoff.py <Role>`. That command checks and prints each step:

1. If it has already started a successor, start nothing.
2. The successor's number: one past the highest any chat, scheduled task or waiting start card of the role holds.
3. The successor's first message, built by `role_brief.py --start-message` and saved in `Handoffs/respawn/`.
4. One start card in this chat. You start it with a click.
5. Line 1 of the hand-off file, naming the successor and its card.
6. Its own new title, `Book - <Role> #<n> · retired`, and unpinned. The successor archives it.

A chat that has nothing to do and has not compressed stays where it is, on call, with `WORKING: nothing — <time>, on call` in line 1. Handing off early costs you a cold start for nothing; `tools/retire_gate.py` warns about (or refuses) a hand-off from a chat whose transcript shows no compression.

If the chat does not start the hand-off by itself, paste **Hand off** from `Chat Prompts.md`. **Recover** stays for a vault without these tools.

## The hooks

Copy the `hooks` block of `tools/claude-settings.example.json` into `.claude/settings.json` in your vault:

- `tools/start_gate.py` refuses a second start of the same successor: a start card, a scheduled task, or a question in the closing box asking you to start a chat that already exists or already has a card waiting. You should never have to check the sidebar for duplicates. Two chats of one role on separate work are fine; two chats with the same number are not. It also refuses a role chat started by a scheduled task, which opens hidden and can wait on a prompt nobody sees.
- `tools/claude-hook-retire-gate.sh` runs the compression check on each write to a hand-off file.
- The Stop hook, `tools/claude-hook-recommends.sh`, warns when a reply names a problem with no recommendation, when an item went into another role's Inbox with no message to wake it, and when a file put to you for your ok did not open in your side viewer.

These read the Claude desktop app's own session records (`tools/app_sessions.py`). If an app update moves them, the checks find nothing and block nothing; run `python3 tools/app_sessions.py` after an update to see that it still lists your role chats.

## When to start fresh before a compression

- It repeats a mistake you already corrected.
- It forgets a ruling you gave.

Then:

1. Send **Close** and wait for it to write its hand-off file.
2. Open `Handoffs/<Role>.md` and check the top: today's date, the WORKING line, and the next step.
3. Rename the old chat `Book - <Role> #<n> · retired`.
4. Open a new chat in the same project, title it `Book - <Role> #<n+1>`, and paste the first message from `role_brief.py --start-message`.
5. Check its first reply for the five lines.
6. Write the catch in `Methodology/You're Right Log.md`. The next brief for that role lists it under Known Traps (`tools/yr_sleep.py`), so the next chat runs the test before the fault reaches you again.

## Keep the hand-off files short

A new chat reads its hand-off file whole, so the file holds the current state only, under 2,000 words. When it grows past that, ask the Managing Editor or the role itself to move the history into a dated log beside it (`Handoffs/Editor — Log 2026-10-13.md`), with one line per open item pointing to the log. When two chats of one role work at once, each writes its own section headed with its title (`## Next — Book - Editor #4`), and each successor takes its task from its own predecessor's section.
