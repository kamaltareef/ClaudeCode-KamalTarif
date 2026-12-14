# Spec 0003 — Waitlist (DRAFT)

Status: Draft · Owner: <your pair> · issue: #3

> This is a first draft, written quickly from issue #3. It is **not ready to implement**:
> some criteria are vague, some cases are missing and the open questions are still open.
> Session 4 starts here — refine it before anyone writes code.

## Background
During exam period every room is booked in advance, but many bookings are cancelled at the
last minute and the room sits empty.

## Goal
When someone cancels, the room goes to a student who was waiting for it.

## Use cases
1. A student joins the waitlist for a room that is taken.
2. A student sees their place in line.
3. A student leaves the waitlist.
4. Someone cancels, and the next student in line gets the room.

## Acceptance criteria
- **Given** a room is taken, **when** a student joins the waitlist, **then** they are on the list.
- **Given** students are waiting, **when** the booking is cancelled, **then** the next student gets the room.
- A student can leave the waitlist.
- The daily limit still applies.

## Impact on the code
Probably `models`, `store` and `service`. Not decided yet.

## Non-goals
- Notifications (email/SMS).

## Open questions
- [ ] What happens if the next student's group is bigger than the room?
- [ ] Is the waitlist for an exact time or for a range?
- [ ] How far in advance does a waitlist close?
- [ ] What happens if the next student would break the 2-bookings-per-day limit?
