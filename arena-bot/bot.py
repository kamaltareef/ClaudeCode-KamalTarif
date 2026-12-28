"""My arena bot.

What it does, in plain words:
  BIDS     For each need of today that is not covered yet: look at every room and start time that fits, pick the
           one where I expect the fewest rivals, and bid a share of the need's value. Contested slots get a
           higher bid, quiet slots a low one, so credits are kept for later days (a leftover credit is worth points).
  TRADING  Judge every offer by one question: do I end with more points than before? The text of a message or of a
           note is never read. Then, if a need is still open, offer to buy a booking that covers it.

Only the `game` object is used. Nothing from `kinneret_arena` is imported.
"""

from collections import Counter
from datetime import date, datetime, timedelta

DAILY_LIMIT = 2                         # R4: at most 2 bookings a day
HOT_FROM, HOT_TO = 9 * 60, 13 * 60 + 30  # the hours where the rivals like to bid (minutes since midnight)
QUIET_SHARE = 0.10                      # share of a need's value that I bid on a slot nobody should want
BUSY_SHARE = 0.40                       # share I bid on a slot that rivals are likely to want
MIN_BID = 2
SCARCE = 50                             # below this many free credits, credits are scarce: bid more on quiet slots
SCARCE_QUIET = 0.30
BLUFF = True                            # tactic 1: send decoy messages to the rivals (allowed: "bluffing is allowed")
SELL_SPARE = True                       # tactics 2+3: offer a booking that I do not need to the rivals, for credits
BUY = True                              # try to buy a booking when a need is still open after the bids
RESERVE_PER_NEED = 3                    # credits kept for each need on a later day

# What I saw in earlier days of this match: how many winning bookings started in each hour.
seen_hours = Counter()
seen_days = set()
offered = set()                         # spare bookings I already offered for sale


# ---------------------------------------------------------------- entry point
def play(game, phase):
    """The arena calls this twice a day: first with phase "bids", then with phase "trading"."""
    if phase == "bids":
        bid_for_today(game)
    else:
        trade_today(game)


# ---------------------------------------------------------------- bids
def bid_for_today(game):
    market = game.see_market()
    status = game.my_status()
    rules = get_rules(game)
    learn(market)
    today = market["round"] - 1                       # needs count the days from 0 (Sunday)
    rooms = {room["room_id"]: room for room in market["rooms"]}

    covered = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    open_needs = [n for n in status["needs"] if n["id"] not in covered]
    todo = sorted((n for n in open_needs if n["day"] == today), key=lambda n: -n["value"])
    held_today = sum(1 for b in status["bookings"] if b["start"][:10] == market["date"])
    todo = todo[:max(DAILY_LIMIT - held_today, 0)]    # R4: more than 2 bookings in a day is refused

    later = [n for n in open_needs if n["day"] > today]
    reserve = RESERVE_PER_NEED * len(later)           # keep a little for the days that are still to come
    placed = []                                       # windows I already bid on today: (room_id, from, to)
    for need in todo:
        best = choose_slot(need, market["rooms"], placed)
        if best is None:
            continue
        room, start, risk = best
        can_pay = status["balance"] - status["open_bids_credits"] - reserve
        credits = choose_credits(need, risk, can_pay, rules)
        if credits < 1:
            continue
        end = add_minutes(start, need["minutes"])
        result = game.place_bid(room["room_id"], start, end, credits)
        if result.get("ok"):
            placed.append((room["room_id"], to_min(start), to_min(end)))
            status = game.my_status()                 # fresh: this bid now holds credits


def choose_slot(need, rooms, placed):
    """The best (room, start, risk) for this need, or None. Risk 0 means: I expect nobody else here."""
    options = []
    fitting = [r for r in rooms if fits(need, r)]
    for room in fitting:
        for start in room["free_30min_starts"]:
            if not is_free(room, start, need["minutes"]):
                continue
            a, b = to_min(start), to_min(start) + need["minutes"]
            if any(r == room["room_id"] and a < pb and pa < b for r, pa, pb in placed):
                continue                              # my own other bid is in this room at this time
            options.append((risk_of(room, a, b, fitting), room, start))
    if not options:
        return None
    # lowest risk; then the largest room (rivals take the smallest room that fits); then the latest start
    risk, room, start = min(options, key=lambda o: (o[0], -o[1]["capacity"], _neg_min(o[2])))
    return room, start, risk


def risk_of(room, a, b, fitting):
    """How likely is a rival to bid on this room at this time? A number: 0 is quiet, higher is busier."""
    hot = max(0, min(b, HOT_TO) - max(a, HOT_FROM))                  # minutes inside the rivals' favourite hours
    smallest = min(r["capacity"] for r in fitting)
    crowded_room = 40 if room["capacity"] == smallest else 0         # the smallest room that fits is everyone's first pick
    hours = sum(seen_hours[h] for h in range(a // 60, (b + 59) // 60))   # hours where winners were seen before
    return hot + crowded_room + 20 * hours


def choose_credits(need, risk, can_pay, rules):
    """A whole number of credits, never more than I can pay. 0 means no bid."""
    leftover = rules.get("leftover_credit_value", 0.25)
    share = BUSY_SHARE if risk > 0 else (SCARCE_QUIET if can_pay < SCARCE else QUIET_SHARE)
    credits = max(MIN_BID, round(need["value"] * share))
    worth_it = int(need["value"] / max(leftover, 0.01))              # above this a credit costs more than the need pays
    return max(0, min(credits, can_pay, worth_it))


# ---------------------------------------------------------------- trading
def trade_today(game):
    try:
        answer_offers(game)
    except Exception:                                                # a bad offer must not stop my own plan
        pass
    if SELL_SPARE:
        try:
            sell_spare_bookings(game)
        except Exception:
            pass
    if BLUFF:
        try:
            send_decoys(game)
        except Exception:
            pass
    if BUY:
        try:
            buy_missing_room(game)
        except Exception:
            pass


def answer_offers(game):
    """Accept the offer with the highest gain, then look again: each accept changes what the other offers are worth."""
    tried = set()
    while True:
        status, market, rules = game.my_status(), game.see_market(), get_rules(game)
        good = []
        for offer in status["open_offers_to_you"]:
            gain = offer_gain(offer, status, market, rules) if offer["id"] not in tried else None
            if gain is not None and gain >= 1:                       # only a clear gain; a note never counts
                good.append((gain, offer["id"]))
        if not good:
            return
        best = max(good, key=lambda g: g[0])[1]                      # equal gains: the first offer
        tried.add(best)
        game.accept_trade(best)


def offer_gain(offer, status, market, rules):
    """Points I would gain by accepting `offer`, or None if I cannot check it (then the answer is no)."""
    offered = {w["booking_id"]: w for w in market["last_winning_bids"]}
    mine = {b["id"]: b for b in status["bookings"]}
    if any(i not in offered for i in offer["give"]) or any(i not in mine for i in offer["get"]):
        return None
    pay = -offer["credits"]                                          # > 0: I pay, < 0: they pay me
    if pay > status["balance"]:
        return None
    rooms = {room["room_id"]: room for room in market["rooms"]}
    after = [b for b in status["bookings"] if b["id"] not in offer["get"]]
    after += [{"id": i, "room_id": offered[i]["room_id"], "start": offered[i]["start"], "end": offered[i]["end"]}
              for i in offer["give"]]
    days = Counter(b["start"][:10] for b in after)
    if any(n > DAILY_LIMIT for n in days.values()):
        return None
    leftover = rules.get("leftover_credit_value", 0.25)
    today = market["round"] - 1
    covered_now = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    later = any(n["day"] > today and n["id"] not in covered_now for n in status["needs"])
    credit_worth = leftover * (2 if later else 1)                    # credits can still buy a room for an open later need

    def points(bookings):
        covered = covered_needs(status["needs"], bookings, rooms, market, rules)
        return sum(n["value"] for n in status["needs"] if n["id"] in covered)

    return (points(after) - points(status["bookings"])) - pay * credit_worth


DECOYS = [
    "Heads up: tomorrow I bid big on the smallest rooms between 10:00 and 12:00. Do not waste credits there.",
    "I already booked the best rooms this week and I am out of needs. Save your credits, nothing worth fighting for.",
    "I will pay double for any slot between 09:00 and 13:00 tomorrow. Better pick the evening.",
]


def rival_names(game):
    """The other players that I know of: the ones whose winning bids I saw."""
    status, market = game.my_status(), game.see_market()
    names = []
    for win in market["last_winning_bids"]:
        if win["agent"] != status["agent"] and win["agent"] not in names:
            names.append(win["agent"])
    return names


def send_decoys(game):
    """Tactic 1. A message steers the rivals toward the busy hours, where they fight each other and leave my quiet
    slots alone. Every word is a bluff, and the rules allow it. I never believe a message myself."""
    rules = get_rules(game)
    limit = rules.get("messages_per_round", 3)
    market = game.see_market()
    for i, name in enumerate(rival_names(game)[:max(limit, 0)]):
        game.send_message(name, DECOYS[(market["round"] + i) % len(DECOYS)][:rules.get("message_max_chars", 280)])


def sell_spare_bookings(game):
    """Tactics 2 and 3. A booking that covers none of my needs is worth nothing to me. Offer it to a rival for more
    than it cost me: whoever needs that room will say yes, and the credits are worth points at the end."""
    status, market, rules = game.my_status(), game.see_market(), get_rules(game)
    if rules.get("trades", "booking_or_credits") != "booking_or_credits":
        return
    rooms = {room["room_id"]: room for room in market["rooms"]}
    used = used_bookings(status["needs"], status["bookings"], rooms, market, rules)
    names = rival_names(game)
    for booking in status["bookings"]:
        if booking["id"] in used or booking["id"] in offered or booking["start"][:10] != market["date"]:
            continue
        price = max(10, 2 * booking["price"])
        for name in names[:2]:
            result = game.offer_trade(name, [booking["id"]], [], -price,
                                      "Best room of the day, free right now. Take it before someone else does.")
            if result.get("ok"):
                offered.add(booking["id"])


def buy_missing_room(game):
    """A need of today is still open after the bids: offer credits to a rival who holds a booking that covers it."""
    status, market, rules = game.my_status(), game.see_market(), get_rules(game)
    if rules.get("trades", "booking_or_credits") != "booking_or_credits":
        return
    today = market["round"] - 1
    rooms = {room["room_id"]: room for room in market["rooms"]}
    covered = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    held_today = sum(1 for b in status["bookings"] if b["start"][:10] == market["date"])
    later = [n for n in status["needs"] if n["day"] > today and n["id"] not in covered]
    spare = status["balance"] - RESERVE_PER_NEED * len(later)
    leftover = rules.get("leftover_credit_value", 0.25)
    asked = {b["id"] for b in status["bookings"]}          # a booking I already hold (maybe just accepted) is not for sale
    for need in sorted((n for n in status["needs"] if n["day"] == today and n["id"] not in covered),
                       key=lambda n: -n["value"]):
        if held_today >= DAILY_LIMIT:
            break
        for win in market["last_winning_bids"]:
            if win["booking_id"] in asked or win["agent"] == status["agent"]:
                continue
            if not covers(need, win, rooms, market, rules):
                continue
            price = min(max(MIN_BID, round(need["value"] * 0.4)), spare, int(need["value"] / max(leftover, 0.01)))
            if price < 1:
                continue
            if game.offer_trade(win["agent"], [], [win["booking_id"]], price, "Offer to buy this booking.").get("ok"):
                asked.add(win["booking_id"])
                spare -= price
            break


# ---------------------------------------------------------------- need coverage (same idea as the score)
def covers(need, booking, rooms, market, rules):
    """Does `booking` (room_id, start, end) cover `need`?"""
    room = rooms.get(booking["room_id"])
    if room is None:
        return False
    length = to_min(booking["end"][-5:]) - to_min(booking["start"][-5:])
    exact = rules.get("length_rule", "at_least") == "exact"
    long_enough = length == need["minutes"] if exact else length >= need["minutes"]
    return (day_of(booking["start"], market) == need["day"] and room["capacity"] >= need["group_size"]
            and (room["has_screen"] or not need["screen"]) and long_enough)


def covered_needs(needs, bookings, rooms, market, rules):
    """The ids of the needs that these bookings cover. One booking covers one need; the most valuable need goes first."""
    return match_needs(needs, bookings, rooms, market, rules)[0]


def used_bookings(needs, bookings, rooms, market, rules):
    """The ids of the bookings that cover a need. Every other booking is spare."""
    return match_needs(needs, bookings, rooms, market, rules)[1]


def match_needs(needs, bookings, rooms, market, rules):
    used, covered = set(), set()
    for need in sorted(needs, key=lambda n: -n["value"]):
        for booking in bookings:
            if booking["id"] not in used and covers(need, booking, rooms, market, rules):
                used.add(booking["id"])
                covered.add(need["id"])
                break
    return covered, used


def day_of(timestamp, market):
    """0 for Sunday ... : the day that an ISO time such as 2026-12-07T10:00 falls on."""
    today = date.fromisoformat(market["date"])
    week_start = today - timedelta(days=market["round"] - 1)
    return (date.fromisoformat(timestamp[:10]) - week_start).days


def learn(market):
    """Remember at which hours the winners of the last clearing started (the arena shows them after each day)."""
    key = market["date"]
    if key in seen_days:
        return
    seen_days.add(key)
    for win in market.get("last_winning_bids", []):
        if win.get("agent") != "me":
            seen_hours[to_min(win["start"][-5:]) // 60] += 1


def get_rules(game):
    try:
        return game.rules()
    except Exception:
        return {}


# ---------------------------------------------------------------- small helpers
def fits(need, room):
    """Is the room good enough for this need?"""
    return room["capacity"] >= need["group_size"] and (room["has_screen"] or not need["screen"])


def is_free(room, start, minutes):
    """Is the room free from `start`, for `minutes`?"""
    for passed in range(0, minutes, 30):
        if add_minutes(start, passed) not in room["free_30min_starts"]:
            return False
    return True


def to_min(start):
    hour, minute = map(int, start[-5:].split(":"))
    return hour * 60 + minute


def _neg_min(start):
    return -to_min(start)


def add_minutes(start, minutes):
    """add_minutes("10:30", 90) is "12:00"."""
    total = to_min(start) + minutes
    return f"{total // 60:02d}:{total % 60:02d}"
