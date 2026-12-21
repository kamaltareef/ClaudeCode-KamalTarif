---
name: review-diff
description: description: Checks my code changes against booking rules R1-R5 and runs the tests. Use when I ask to review changes, before a commit, or ask if a change is ready.
allowed-tools: Read, Grep, Glob, Bash(git diff *), Bash(python -m pytest *)
---

## The changes
!`git diff HEAD`

## What to do
1. Read docs/specs/0000-booking-rules.md.
2. Does a change break one of the rules R1-R5? Quote the rule.
3. Run the tests: `python -m pytest -q`
4. Do not edit any file. This is only a review.

## How to answer
- **Blocking**: what must be fixed before the commit, with file and line
- **Tests**: passed or failed
- Last line: "Ready to commit" or "Not ready to commit"
