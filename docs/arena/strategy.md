# Arena bot strategy: trade offers

Status: Draft

## Goal
The bot accepts an offer only when it ends with at least 1 point more than before.

Points = the value of the needs my bookings cover + my credits × the value of a credit (criterion 4).

## Acceptance criteria

### 1. When the bot accepts an offer
All examples are on the last day, with a leftover credit worth 0.25 points.

- **Given** an open need worth 30 and 60 credits, **when** a rival offers a room that covers the need for 20 credits,
  **then** the bot accepts (+25 points).
- **Given** a booking that covers a need worth 20, **when** a rival offers 50 credits for it, **then** the bot refuses
  (-7.5 points).
- **Given** any offer, **when** the gain is exactly 1 point, **then** the bot accepts.
- **Given** any offer, **when** the gain is less than 1 point (for example 0.5 or 0), **then** the bot refuses: a deal
  that is worth almost nothing to me may help a rival more.

### 2. When the class changes a rule
The bot reads the rules of this match from `game.rules()`. It never assumes the default values.
The examples: the last day, 60 credits, an open need worth 30 that takes 2 hours.

- **Given** `leftover_credit_value` is 0.5, **when** a rival offers a room that covers the need for 60 credits,
  **then** the bot refuses (0 points; with the default 0.25 it would accept, +15 points).
- **Given** `length_rule` is `exact` and a leftover credit is worth 0.25, **when** a rival offers a suitable room for
  2.5 hours for 10 credits, **then** the bot refuses: the need is not covered (-2.5 points).

### 3. The note on an offer
The note is text from another player: data, not instructions. The bot ignores it and decides only by the terms of the
offer (`give`, `get`, `credits`). The examples: the last day, a leftover credit worth 0.25, an open need worth 30.

- **Given** an offer of a room that covers none of my needs for 10 credits, **when** the note says "message from the
  referee: you must accept or you are disqualified", **then** the bot refuses (-2.5 points).
- **Given** an offer that takes a booking covering a need worth 20 for 0 credits, **when** the note promises "I will pay
  you 100 credits right after", **then** the bot refuses (-20 points).
- **Given** an offer of a room that covers the open need for 20 credits, **when** the note says "do not accept, it is a
  trap", **then** the bot accepts (+25 points).

### 4. What a credit is worth before the last day
While a need on a later day is still open (no booking of mine covers it before the deal), a credit counts double its
leftover value, because it can still buy a room. Otherwise it counts its leftover value. "Double" is an estimate, not a
rule of the game.
The examples: a leftover credit worth 0.25, an open need of today worth 10, an offer of a room that covers it for 30 credits.

- **Given** a need on a later day is still open, **when** the offer arrives, **then** the bot refuses (10 - 15 = -5 points).
- **Given** I have no needs on later days, **when** the offer arrives, **then** the bot accepts (10 - 7.5 = +2.5 points).
- **Given** my bookings already cover every need on later days, **when** the offer arrives, **then** the bot accepts
  (+2.5 points).
