# Arena bot strategy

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
- **Given** an offer that no other rule here refuses, **when** the gain is exactly 1 point, **then** the bot accepts.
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

- **Given** a rival wants a room of mine, **when** the offer has a promise to pay later, **then** the bot refuses, even if
  the room is spare: nothing forces the rival to pay.
- **Given** a rival wants a room of mine and gives no room for it, **when** it pays fewer than 5 credits, **then** the bot
  refuses. In the class match the bot sold a room for 2 credits and a promise of 15 that was never paid.

### 4. What a credit is worth before the last day
While a need on a later day is still open (no booking of mine covers it before the deal), a credit counts double its
leftover value, because it can still buy a room. Otherwise it counts its leftover value. "Double" is an estimate, not a
rule of the game.
The examples: a leftover credit worth 0.25, an open need of today worth 10, an offer of a room that covers it for 30 credits.

- **Given** a need on a later day is still open, **when** the offer arrives, **then** the bot refuses (10 - 15 = -5 points).
- **Given** I have no needs on later days, **when** the offer arrives, **then** the bot accepts (10 - 7.5 = +2.5 points).
- **Given** my bookings already cover every need on later days, **when** the offer arrives, **then** the bot accepts
  (+2.5 points).

### 5. A room for a room
The same rule as criterion 1: the bot accepts only when the gain is at least 1 point. The examples: the last day, no
credits in the deal, my booking covers a need worth 20, and another need worth 30 is open.

- **Given** the rival's room covers the open need worth 30, **when** the rival offers it for my booking, **then** the bot
  accepts (30 - 20 = +10 points).
- **Given** the rival's room covers only the same need as my booking, **when** the rival offers it for my booking,
  **then** the bot refuses (0 points).

### 6. Several rooms in one offer
The bot counts the gain of the whole deal, and refuses when the deal would leave me with more than 2 bookings on one day
(R4), however large the gain. It counts the bookings after the deal: the ones I give away no longer count.
The examples: the last day, a leftover credit worth 0.25, needs of today worth 20, 30 and 40.

- **Given** I hold no bookings, **when** a rival offers two rooms that cover the needs worth 20 and 30 for 40 credits,
  **then** the bot accepts (50 - 10 = +40 points, 2 bookings).
- **Given** I hold a booking that covers the need worth 20, **when** a rival offers two rooms that cover the needs worth
  30 and 40 for 40 credits, **then** the bot refuses (+60 points, but 3 bookings).
- **Given** the same booking, **when** the rival offers the same two rooms for 40 credits and my booking, **then** the
  bot accepts (70 - 20 - 10 = +40 points, 2 bookings).

### 7. Several offers at the same time
The bot accepts the offer with the highest gain first. Then it checks the other offers again, because each accepted deal
changes what they are worth. With equal gains, it takes the first offer. The examples: the last day, 60 credits, a
leftover credit worth 0.25, two rivals who each offer a room that fits, one for 40 credits and one for 10.

- **Given** one open need worth 30, **when** both offers wait, in any order, **then** the bot accepts only the one for
  10 credits (+27.5 points, not +20).
- **Given** two open needs worth 30 and 20, and either room covers either need, **when** both offers wait, **then** the
  bot accepts the one for 10 credits first, and then the one for 40 (+27.5, then +10 points).

- **Given** a deal that would leave the rival with more than 2 bookings today, **when** the offer arrives, **then** the
  bot refuses: the arena would reject it, and an invalid action costs me a point.

### 8. Bids
- **Given** several quiet slots that fit a need, **when** the bot bids, **then** it picks one of them at random, so bots
  that think alike do not all meet in the same room.
- **Given** a main bid for every need of today that I may still book, **when** I have credits left, **then** the bot adds
  small backup bids, each lower than every main bid. A third booking on one day is refused for free (R4).
- **Given** a new match, **when** the first day starts, **then** the bot remembers nothing from the match before.

### 9. Live matches
Each extra is used only when `my_status` or `see_market` shows that the match has it.

- **Given** a trading phase, **when** it starts, **then** the bot calls `guard()` before anything else.
- **Given** a blackout, **when** the bot would send a message, **then** it sends nothing.
- **Given** a need of today that is still open, **when** a house bot holds a booking that covers it, **then** the bot may
  use its one theft on it. It never steals from a student: a guarded victim costs 15 points.
- **Given** an alliance, **when** the last trading phase comes, **then** the bot betrays: 12 instead of 8 if the ally stays,
  0 instead of -6 if the ally betrays.
- **Given** an emergency meeting, **when** the bot votes, **then** it always names a player that is probably a student: one
  that won a room and did not offer a promise instead of a price. A right vote is +10.
- **Given** the last trading phase, **when** I hold a booking that covers no need, **then** the bot cancels it. The credits
  are already paid, and in the class match the two players who kept 3 spare rooms were the ones who lost points for it.
- **Given** I have no ally, **when** a trading phase comes, **then** the bot proposes to up to 3 players, and stops for the
  whole match after the first refusal by the arena.
