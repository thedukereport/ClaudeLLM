# You're Right Log

Each catch the author makes is written here the turn it happens (Standing Rules §7): what was caught, the author's words, and, once a check guards it, the commit of that check. `tools/yr_sleep.py` reads this file, groups the catches by the fault behind them, and writes one brief per role in `Methodology/Known Traps/`; `tools/role_brief.py` rebuilds and prints a role's brief at the start of each of its sessions. A catch nobody turns into a test is made again by the next fresh chat.

The two entries below are samples, so the tools have something to read.

---

## 2026-01-05 — Book - Editor #1: the note on the Paine card retold its paragraph
The author's words: "This note holds body content."
The card's note said what Common Sense argues; the paragraph already says it. A note gives where, never what.
Closed 2026-01-05 by check 0000000: tools/check-card-notes.py reports a note that retells its paragraph.

## 2026-01-09 — Book - QA #1: handed off two hours in, with no compression
The author's words: "Why is there a new QA chat?"
The chat wrote its hand-off and asked for a successor before its first compression; the successor started cold on Chapter 2.
