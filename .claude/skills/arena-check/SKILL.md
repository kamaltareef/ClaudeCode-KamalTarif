---
name: arena-check
description: Runs the arena step-1 check on arena-bot, shows the first FAIL, and asks me for the reason before suggesting anything. Use when I ask to run the check, test my bot, or see why it fails.
allowed-tools: Read, Grep, Glob, Bash(*kinneret_arena.check*)
---

## The check
!`cd arena-bot && ../../ClaudeCode-WorkShop-Kinneret/kinneret-arena/.venv/Scripts/python.exe -m kinneret_arena.check 1 . 2>&1`

## What to do
1. Show the PASS/FAIL list in short form, with the score numbers.
2. Pick the FIRST `FAIL` line (ignore the DECISIONS.md one unless it is the only one). Quote it exactly.
3. Tell me which match to play (seed, and `--busy` if the FAIL says so) and which line of
   `matches/latest/match-log.jsonl` to look at.
4. **Ask me: "What do you think happened?"** Then stop and wait for my answer.
5. Do not name the cause, do not suggest a fix, and do not edit any file. Only after I answer, plan the change with me.

## How to answer
- The list of results
- The first FAIL, quoted
- The match to play and the log line to read
- Last line: the question "What do you think happened?"
