"""PreToolUse hook: the team's rules for accept_trade, enforced.

Claude Code runs this file before every accept_trade and gives it the call as JSON on stdin.
Exit code 2 stops the call, and Claude reads what we print to stderr. Exit code 0 lets it pass.

What it cannot know: `now.json` has only the ids of the rooms that THEY offer, not their size or hours. So
whether a room that we buy fits a need is still the captain's job. The price limit only keeps a mistake small.
"""

import json
import sys
from datetime import date
from pathlib import Path

MIN_CREDITS = 10          # we never give a room away for less than this, paid now
MAX_PRICE = 10            # we never pay more than this for a room: in class most rooms were won for 1 to 7
POINTS_PER_CREDIT = 0.25  # what a leftover credit is worth at the end (tunable rule T6)


def minutes(stamp: str) -> int:
    return int(stamp[11:13]) * 60 + int(stamp[14:16])


def need_it_may_cover(booking: dict, needs: list[dict]) -> dict | None:
    """Our dearest need with the day and the length of this booking. We do not know the size of the room."""
    day = date.fromisoformat(booking["start"][:10]).isoweekday() % 7          # 0 is Sunday, as in the needs
    length = minutes(booking["end"]) - minutes(booking["start"])
    fits = [n for n in needs if n["day"] == day and n["minutes"] <= length]
    return max(fits, key=lambda n: n["value"], default=None)


def is_spare(booking: dict, now: dict, leaving: list[str]) -> bool:
    """No need of ours fits it, or another booking that stays with us is there for the same need."""
    need = need_it_may_cover(booking, now["needs"])
    staying = [b for b in now["bookings"] if b["id"] not in leaving]
    return need is None or any(need_it_may_cover(b, [need]) for b in staying)


def main() -> str:
    """The reason to stop the call, or "" to let it pass."""
    call = json.load(sys.stdin)
    try:                                       # the arena writes this file every time we call my_status
        now = json.loads((Path(call["cwd"]) / ".arena" / "now.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return "We do not know the terms of this offer. Call my_status first."
    wanted = call["tool_input"].get("offer_id")
    offer = next((o for o in now.get("open_offers_to_you", []) if o["id"] == wanted), None)
    if offer is None:
        return "This offer is not in our last my_status. Call my_status first."
    # get = what they want from us. credits > 0: what they pay us now. A promise is not a payment.
    paid = offer["credits"]
    if offer["get"] and not offer["give"]:
        if paid < MIN_CREDITS:
            return f"Team rule: we do not give a room for {paid} credits now. The limit is {MIN_CREDITS}."
        for booking in [b for b in now["bookings"] if b["id"] in offer["get"]]:
            need = need_it_may_cover(booking, now["needs"])
            if not is_spare(booking, now, offer["get"]) and paid * POINTS_PER_CREDIT <= need["value"]:
                return (f"Team rule: it may cover our need {need['id']}, worth {need['value']} points. "
                        f"{paid} credits are worth only {paid * POINTS_PER_CREDIT:g}.")
    if -paid > MAX_PRICE:
        return f"Team rule: we do not pay {-paid} credits for a room. The limit is {MAX_PRICE}."
    return ""


if __name__ == "__main__":
    try:
        reason = main()
    except Exception as err:                               # a broken guard must stop the deal
        reason = f"The guard could not check this offer ({type(err).__name__}). Do not accept it."
    if reason:
        print(reason, file=sys.stderr)
        sys.exit(2)
