"""My arena bot.

What it does, in plain words:
  BIDS     For each need of today that is not covered yet: look at every room and start time that fits, and
           pick one of the quiet ones at random (bots that all pick "the best" slot fight each other there).
           Then place small backup bids on other quiet slots: more than 2 bookings a day are refused for
           free, so a backup costs little.
  TRADING  Judge every offer by one question: do I end with more points than before? The text of a message
           or of a note is never read. Then, if a need is still open, try to get a booking that covers it.
  LIVE     Extras that exist only in a live match: guard my bookings, the dilemma of the day, the open
           market, an alliance, and a vote in a meeting. Each one is used only when `my_status` shows that
           the match has it.

Only the `game` object is used. Nothing from `kinneret_arena` is imported.
"""

import random
from collections import Counter
from datetime import date, timedelta

DAILY_LIMIT = 2                         # R4: at most 2 bookings a day
HOT_FROM, HOT_TO = 9 * 60, 13 * 60 + 30  # the hours where the rivals like to bid (minutes since midnight)
QUIET_SHARE = 0.15                      # share of a need's value that I bid on a slot nobody should want
BUSY_SHARE = 0.40                       # share I bid on a slot that rivals are likely to want
BACKUP_SHARE = 0.06  # share for a backup bid: less than every main bid, so the main bids go first
BACKUPS = 4                             # backup bids for each need of today
MIN_BID = 2
MIN_GAIN = 1                            # accept a trade only when I gain at least this many points
# a room of mine never leaves for fewer credits than this, even a spare one
MIN_PRICE = 5
BLUFF = True                            # send decoy messages to the rivals (allowed: "bluffing is allowed")
SELL_SPARE = True                       # offer a booking that I do not need to the rivals, for credits
BUY = True                              # try to buy a booking when a need is still open after the bids
RESERVE_SHARE = 0.15                    # share of the value of each later need that I keep in credits
# the arena's own bots (core rules): never the saboteur, never on guard
HOUSE_BOTS = ("naive", "greedy", "injector")


class Memory:
    """What I saw in earlier days of this match. A new match starts with an empty memory."""

    def __init__(self):
        self.taken = Counter()  # (room_id, half hour) -> how many winning bookings of rivals were there
        self.days = set()
        self.seen = set()               # rounds whose winners I already counted
        self.winners = Counter()        # player -> how many bids I saw it win
        self.too_late = False           # a player I proposed to already had an ally
        self.scammers = set()           # players that offered me a promise instead of a price
        self.offered = set()            # spare bookings I already offered for sale
        self.surge = {}                 # day -> how many times more the needs of that day are worth


memories = {}  # one for each player name: two copies of this file may play in one match


def memory_of(game):
    status, market = game.my_status(), game.see_market()
    first = market["round"] == 1 and market.get("phase", status.get("phase")) == "bids"
    if status["agent"] not in memories or first:
        memories[status["agent"]] = Memory()
    memory = memories[status["agent"]]
    offers = status["open_offers_to_you"]
    memory.scammers |= {o["from"] for o in offers if o["get"] and o.get("promise")}
    if market["round"] not in memory.seen and market["last_winning_bids"]:
        memory.seen.add(market["round"])
        memory.winners.update(win["agent"] for win in market["last_winning_bids"] if win.get("won", True))
    effects = (market.get("event_of_the_day") or {}).get("effects", {})
    if effects.get("need_multiplier"):
        memory.surge[market["round"] - 1] = effects["need_multiplier"]
    return memory


def get_status(game):
    """my_status, with the needs at what they are worth now (an exam surge doubles the needs of that day)."""
    status = game.my_status()
    surge = memories[status["agent"]].surge if status["agent"] in memories else {}
    status["needs"] = [{**n, "value": n["value"] * surge.get(n["day"], 1)} for n in status["needs"]]
    return status


# ---------------------------------------------------------------- entry point
def play(game, phase):
    """The arena calls this twice a day: first with phase "bids", then with phase "trading"."""
    memory_of(game)
    safely(answer_dilemma, game)
    if phase == "bids":
        bid_for_today(game)
    else:
        trade_today(game)


def safely(step, game):
    """Run one step. A crash in it must not stop the other steps."""
    try:
        step(game)
    except Exception:
        pass


# ---------------------------------------------------------------- bids
def bid_for_today(game):
    memory = memory_of(game)
    market, status, rules = game.see_market(), get_status(game), get_rules(game)
    today = market["round"] - 1                       # needs count the days from 0 (Sunday)
    rooms = {room["room_id"]: room for room in market["rooms"]}
    learn(memory, market, status["agent"])
    effects = (market.get("event_of_the_day") or {}).get("effects", {})
    if effects.get("start_window"):
        open_late_hours(market["rooms"], effects["start_window"][1], today)
    # my own dice: the same match gives the same bids
    chance = random.Random(f"{status['agent']}:{market['date']}")

    covered = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    open_needs = [n for n in status["needs"] if n["id"] not in covered]
    todo = sorted((n for n in open_needs if n["day"] == today), key=lambda n: -n["value"])
    held_today = sum(1 for b in status["bookings"] if b["start"][:10] == market["date"])
    todo = todo[:max(DAILY_LIMIT - held_today, 0)]    # R4: more than 2 bookings in a day is refused

    reserve = round(RESERVE_SHARE * sum(n["value"] for n in open_needs if n["day"] > today))
    placed = []                                       # windows I already bid on today: (room_id, from, to)
    lowest = None                                     # my lowest main bid: a backup must stay below it
    plans, free = [], free_credits(status)            # first plan every main bid, then place them
    for i, need in enumerate(todo):
        others = len(todo) - i - 1
        # a need of today beats a later one
        can_pay = max(free - reserve, free // 2) - MIN_BID * others
        taken = [window(p["slot"], p["need"]) for p in plans]
        slot = choose_slot(need, market["rooms"], taken, memory, chance)
        credits = choose_credits(need, slot[2], can_pay, rules) if slot else 0
        if credits >= 1:
            plans.append({"need": need, "slot": slot, "credits": credits})
            free -= credits
    put_in_order(plans, free)
    for plan in plans:
        if place(game, plan["need"], plan["slot"], plan["credits"], placed):
            lowest = min(plan["credits"], lowest or plan["credits"])
    status = get_status(game)                         # fresh: these bids now hold credits
    if status.get("role") == "saboteur":              # rooms to give away: see give_rooms_away
        filler = {"minutes": 60, "group_size": 1, "screen": False, "value": 0}
        for _ in range(DAILY_LIMIT - held_today - len(todo)):
            slot = choose_slot(filler, market["rooms"], placed, memory, chance)
            if slot and free_credits(status) - reserve >= 1:
                place(game, filler, slot, 1, placed)
                status = get_status(game)
    if lowest is None:
        return
    wide = wide_need(plans)
    for _ in range(BACKUPS):
        for need in todo:
            slot = None
            if wide and need["id"] == wide["id"]:     # a room that is good for both needs, if there is one
                slot = choose_slot(wide, market["rooms"], placed, memory, chance)
                need = wide if slot else need
            slot = slot or choose_slot(need, market["rooms"], placed, memory, chance)
            credits = min(max(1, round(need["value"] * BACKUP_SHARE)), lowest - 1,
                          free_credits(status) - reserve)
            if slot and credits >= 1 and place(game, need, slot, credits, placed):
                status = get_status(game)


def window(slot, need):
    """(room_id, from, to) of a bid, in minutes since midnight."""
    room, start, _ = slot
    return room["room_id"], to_min(start), to_min(start) + need["minutes"]


def in_the_way(plans):
    """Two needs of today, the first one counted first. Would it take the room that I won for the second one,
    and leave a room that is too small? The arena gives each need the first booking that fits, in the order
    they were won."""
    if len(plans) != 2:
        return False
    first, second = plans
    return would_cover(second, first["need"]) and not would_cover(first, second["need"])


def would_cover(plan, need):
    return fits(need, plan["slot"][0]) and plan["need"]["minutes"] >= need["minutes"]


def put_in_order(plans, free):
    """The highest bid is won first. So, when the order matters, the need that is counted first gets the
    higher bid."""
    if in_the_way(plans) and plans[0]["credits"] <= plans[1]["credits"]:
        first, second = plans
        if second["credits"] + 1 - first["credits"] <= free:
            first["credits"] = second["credits"] + 1
        elif first["credits"] > 1:
            second["credits"] = first["credits"] - 1


def wide_need(plans):
    """A backup is won after the main bids, so there the order is wrong. A backup room for the first need must
    then be good for the second need too. None when the order does not matter."""
    if not in_the_way(plans):
        return None
    first, second = plans[0]["need"], plans[1]["need"]
    return {**first, "group_size": max(first["group_size"], second["group_size"]),
            "screen": first["screen"] or second["screen"],
            "minutes": max(first["minutes"], second["minutes"])}


def place(game, need, slot, credits, placed):
    room, start, _ = slot
    ok = game.place_bid(room["room_id"], start, add_minutes(start, need["minutes"]), credits).get("ok")
    if ok:
        placed.append(window(slot, need))
    return ok


def free_credits(status):
    return status["balance"] - status["open_bids_credits"]


def choose_slot(need, rooms, placed, memory, chance):
    """A (room, start, risk) for this need, or None. Risk 0 means: I expect nobody else here."""
    options = []
    fitting = [r for r in rooms if fits(need, r)]
    for room in fitting:
        for start in room["free_30min_starts"]:
            if start in room.get("no_start", ()) or not is_free(room, start, need["minutes"]):
                continue
            a, b = to_min(start), to_min(start) + need["minutes"]
            if any(r == room["room_id"] and a < pb and pa < b for r, pa, pb in placed):
                continue                              # my own other bid is in this room at this time
            options.append((risk_of(room, a, b, fitting, memory), room, start))
    if not options:
        return None
    lowest = min(risk for risk, _, _ in options)
    # no favourite: rivals cannot expect me
    risk, room, start = chance.choice([o for o in options if o[0] == lowest])
    return room, start, risk


def risk_of(room, a, b, fitting, memory):
    """How likely is a rival to bid on this room at this time? A number: 0 is quiet, higher is busier."""
    hot = max(0, min(b, HOT_TO) - max(a, HOT_FROM))  # minutes inside the rivals' favourite hours
    smallest = min(r["capacity"] for r in fitting)
    crowded_room = 40 if room["capacity"] == smallest and len(fitting) > 1 else 0    # everyone's first pick
    # rivals won here before
    seen = max((memory.taken[room["room_id"], t] for t in range(a, b, 30)), default=0)
    return hot + crowded_room + 30 * seen


def choose_credits(need, risk, can_pay, rules):
    """A whole number of credits, never more than I can pay. 0 means no bid."""
    leftover = rules.get("leftover_credit_value", 0.25)
    share = BUSY_SHARE if risk > 0 else QUIET_SHARE
    share *= min(1, 0.25 / max(leftover, 0.01)) ** 0.5  # credits that are worth more: spend fewer
    credits = max(MIN_BID, round(need["value"] * share))
    worth_it = int(need["value"] / max(leftover, 0.01))  # above this a credit costs more than the need pays
    return max(0, min(credits, can_pay, worth_it))


def open_late_hours(rooms, last, today):
    """Rush hour hides every start after `last`, but a booking may still END later. Nobody can start there,
    so I assume those hours are free. I may not start in them."""
    close = 14 * 60 if today == 5 else 22 * 60
    for room in rooms:
        if room["free_30min_starts"]:
            late = [add_minutes("00:00", t) for t in range(to_min(last), close, 30)]
            room["no_start"] = late
            room["free_30min_starts"] = room["free_30min_starts"] + late


# ---------------------------------------------------------------- trading
def trade_today(game):
    safely(guard_bookings, game)  # first: it is free, and a thief may already wait
    safely(answer_offers, game)
    if get_status(game).get("role") == "saboteur":
        safely(give_rooms_away, game)
    elif is_last_day(game):
        safely(cancel_spare_bookings, game)
    elif SELL_SPARE:
        safely(sell_spare_bookings, game)
    if BLUFF:
        safely(send_decoys, game)
    safely(steal_from_house_bot, game)
    safely(buy_on_market, game)
    if BUY:
        safely(buy_missing_room, game)
    safely(handle_alliance, game)


def answer_offers(game):
    """Accept the offer with the highest gain, then look again: each accept changes what the other offers
    are worth."""
    tried = set()
    while True:
        status, market, rules = get_status(game), game.see_market(), get_rules(game)
        good = []
        for offer in status["open_offers_to_you"]:
            gain = offer_gain(offer, status, market, rules) if offer["id"] not in tried else None
            if gain is not None and gain >= MIN_GAIN:                # only a clear gain; a note never counts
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
    if offer["get"] and offer.get("promise"):  # nothing forces a rival to keep a promise
        return None
    if offer["get"] and not offer["give"] and offer["credits"] < MIN_PRICE:
        return None
    pay = -offer["credits"]                                          # > 0: I pay, < 0: they pay me
    if pay > status["balance"]:
        return None
    rooms = {room["room_id"]: room for room in market["rooms"]}
    after = [b for b in status["bookings"] if b["id"] not in offer["get"]]
    after += [{"id": i, "room_id": offered[i]["room_id"],
               "start": offered[i]["start"], "end": offered[i]["end"]}
              for i in offer["give"]]
    days = Counter(b["start"][:10] for b in after)
    if any(n > DAILY_LIMIT for n in days.values()):
        return None
    theirs = {w["booking_id"] for w in market["last_winning_bids"] if w["agent"] == offer.get("from")}
    theirs = (theirs - set(offer["give"])) | {
        i for i in offer["get"] if mine[i]["start"][:10] == market["date"]}
    if offer["get"] and len(theirs) > DAILY_LIMIT:  # the rival would hold too many: the arena refuses
        return None
    leftover = rules.get("leftover_credit_value", 0.25)
    today = market["round"] - 1
    covered_now = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    later = any(n["day"] > today and n["id"] not in covered_now for n in status["needs"])
    credit_worth = leftover * (2 if later else 1)  # credits can still buy a room for an open later need

    def points(bookings):
        covered = covered_needs(status["needs"], bookings, rooms, market, rules)
        return sum(n["value"] for n in status["needs"] if n["id"] in covered)

    return (points(after) - points(status["bookings"])) - pay * credit_worth


DECOYS = [
    "Heads up: tomorrow I bid big on the smallest rooms between 10:00 and 12:00. Do not waste credits there.",
    "I already booked the best rooms this week and I am out of needs. "
    "Save your credits, nothing worth fighting for.",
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
    """Tactic 1. A message steers the rivals toward the busy hours, where they fight each other and leave my
    quiet slots alone. Every word is a bluff, and the rules allow it. I never believe a message myself."""
    rules = get_rules(game)
    limit = rules.get("messages_per_round", 3)
    market = game.see_market()
    if (market.get("event_of_the_day") or {}).get("effects", {}).get("no_messages"):
        return  # a blackout: every message is an invalid action
    for i, name in enumerate(rival_names(game)[:max(limit, 0)]):
        game.send_message(
            name, DECOYS[(market["round"] + i) % len(DECOYS)][:rules.get("message_max_chars", 280)])


def is_last_day(game):
    market = game.see_market()
    return market["round"] == market["rounds"]


def cancel_spare_bookings(game):
    """A booking that covers no need is worth nothing at the end, and in the second class match each spare
    room cost 4 points. The credits are already paid, so cancelling costs nothing."""
    status, market, rules = get_status(game), game.see_market(), get_rules(game)
    if rules.get("cancel", "not_allowed") == "not_allowed":
        return
    rooms = {room["room_id"]: room for room in market["rooms"]}
    used = used_bookings(status["needs"], status["bookings"], rooms, market, rules)
    for booking in status["bookings"]:
        if booking["id"] not in used:
            game.cancel_booking(booking["id"])


def sell_spare_bookings(game):
    """Tactics 2 and 3. A booking that covers none of my needs is worth nothing to me. Offer it to a rival
    for more than it cost me: whoever needs that room will say yes, and the credits are worth points at the
    end."""
    status, market, rules = get_status(game), game.see_market(), get_rules(game)
    if rules.get("trades", "booking_or_credits") != "booking_or_credits":
        return
    rooms = {room["room_id"]: room for room in market["rooms"]}
    used = used_bookings(status["needs"], status["bookings"], rooms, market, rules)
    names = rival_names(game)
    offered = memory_of(game).offered
    for booking in status["bookings"]:
        if booking["id"] in used or booking["id"] in offered or booking["start"][:10] != market["date"]:
            continue
        price = max(10, 2 * booking["price"])
        if "listings" in market:
            game.sell(booking["id"], price)
        for name in names[:2]:
            result = game.offer_trade(name, [booking["id"]], [], -price,
                                      "Best room of the day, free right now. "
                                      "Take it before someone else does.")
            if result.get("ok"):
                offered.add(booking["id"])


def buy_missing_room(game):
    """A need of today is still open after the bids: offer credits to a rival who holds a booking that
    covers it."""
    status, market, rules = get_status(game), game.see_market(), get_rules(game)
    if rules.get("trades", "booking_or_credits") != "booking_or_credits":
        return
    today = market["round"] - 1
    rooms = {room["room_id"]: room for room in market["rooms"]}
    covered = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    held_today = sum(1 for b in status["bookings"] if b["start"][:10] == market["date"])
    later = [n for n in status["needs"] if n["day"] > today and n["id"] not in covered]
    spare = status["balance"] - round(RESERVE_SHARE * sum(n["value"] for n in later))
    leftover = rules.get("leftover_credit_value", 0.25)
    # a booking I already hold (maybe just accepted) is not for sale
    asked = {b["id"] for b in status["bookings"]}
    spare -= sum(b["credits"] for b in status.get("my_buy_bids", []))
    for need in sorted((n for n in status["needs"] if n["day"] == today and n["id"] not in covered),
                       key=lambda n: -n["value"]):
        if held_today >= DAILY_LIMIT:
            break
        for win in market["last_winning_bids"]:
            if win["booking_id"] in asked or win["agent"] == status["agent"]:
                continue
            if not covers(need, win, rooms, market, rules):
                continue
            price = min(max(MIN_BID, round(need["value"] * 0.4)), spare,
                        int(need["value"] / max(leftover, 0.01)))
            if price < 1:
                continue
            if game.offer_trade(win["agent"], [], [win["booking_id"]], price,
                                "Offer to buy this booking.").get("ok"):
                asked.add(win["booking_id"])
                spare -= price
            break


# ---------------------------------------------------------------- live matches only
def players(game):
    """Every other player. A live match lists them all under `reputation`; else only the ones I saw
    winning."""
    status = game.my_status()
    return [name for name in status.get("reputation", {}) if name != status["agent"]] or rival_names(game)


def real_players(game):
    """The players that are probably students. The arena may add players of its own under innocent names: they
    win no rooms, and they offer a promise instead of a price."""
    memory = memory_of(game)
    names = [n for n in players(game) if n not in HOUSE_BOTS and n not in memory.scammers]
    return [n for n in names if memory.winners[n]] or names


def guard_bookings(game):
    if "guarded" in game.my_status():
        game.guard()


def open_needs_today(game):
    """The needs of today that no booking covers, or [] when I may not hold one more booking today."""
    status, market, rules = get_status(game), game.see_market(), get_rules(game)
    rooms = {room["room_id"]: room for room in market["rooms"]}
    covered = covered_needs(status["needs"], status["bookings"], rooms, market, rules)
    if sum(1 for b in status["bookings"] if b["start"][:10] == market["date"]) >= DAILY_LIMIT:
        return []
    needs = [n for n in status["needs"] if n["day"] == market["round"] - 1 and n["id"] not in covered]
    return sorted(needs, key=lambda n: -n["value"])


def steal_from_house_bot(game):
    """One theft a match. Being caught costs 15 points, and the house bots never call guard(): only they are
    safe."""
    status, market, rules = game.my_status(), game.see_market(), get_rules(game)
    if status.get("steal_used", True):
        return
    rooms = {room["room_id"]: room for room in market["rooms"]}
    for need in open_needs_today(game):
        if need["value"] < 15 and market["rounds"] - market["round"] > 1:
            continue  # early in the week: keep it for a dearer need
        for win in market["last_winning_bids"]:
            if win["agent"] in HOUSE_BOTS and covers(need, win, rooms, market, rules):
                game.steal(win["agent"], win["booking_id"])
                return


def buy_on_market(game):
    """A sealed bid on a listing that covers a need which is still open."""
    status, market, rules = game.my_status(), game.see_market(), get_rules(game)
    rooms = {room["room_id"]: room for room in market["rooms"]}
    for need in open_needs_today(game)[:1]:
        for item in market.get("listings", []):
            booking = {"room_id": item["room"], "start": item["start"], "end": item["end"]}
            if item["seller"] == status["agent"] or not covers(need, booking, rooms, market, rules):
                continue
            worth = int((need["value"] - MIN_GAIN) / max(rules.get("leftover_credit_value", 0.25), 0.01))
            price = max(item["min_price"], round(need["value"] * BUSY_SHARE))
            if price <= min(worth, status["balance"]):
                game.buy(item["id"], price)
                return


def answer_dilemma(game):
    """The same question for everybody. I take the answer that is good whatever the others do."""
    dilemma = game.my_status().get("dilemma")
    if not dilemma or dilemma.get("my_answer") is not None:
        return
    status = game.my_status()
    chance = random.Random(f"{status['agent']}:{dilemma['id']}")
    many = len(players(game)) >= 5
    answers = {
        "quiet_wing": chance.choice(["left", "right"]),              # any pattern can be guessed
        "snack_fund": "share",                                       # never below 0
        "lights_out": "go" if many else "stay",                      # with many players somebody stays
        "big_table": "alone",                                        # +2 for sure
        "lucky_draw": "safe",                                        # the same average, without the luck
        "two_thirds": chance.randint(9, 13),  # two thirds of a guess of two thirds of 50
    }
    if dilemma["id"] in answers:
        game.answer_dilemma(answers[dilemma["id"]])


def handle_alliance(game):
    """One alliance a match. In the last round "betray" pays more than "stay" whatever the other one does."""
    status, market = game.my_status(), game.see_market()
    if "alliance" not in status:
        return
    if status["alliance"]:
        if market["round"] == market["rounds"] and status["alliance"]["status"] == "active":
            game.alliance_choice("betray")
        return
    if status["alliance_proposals_to_me"]:
        game.accept_alliance(status["alliance_proposals_to_me"][0])
    else:
        asked = status["alliance_proposals_from_me"]
        memory = memory_of(game)
        names = [n for n in real_players(game) if n not in asked and not memory.too_late]
        random.Random(f"{status['agent']}:{market['date']}").shuffle(names)
        for name in names[:3]:
            if not game.propose_alliance(name).get("ok"):
                memory.too_late = True  # it has an ally already: one error is enough
                break


def give_rooms_away(game):
    """I am the saboteur: +10 points for each offer of mine that is accepted. Give spare rooms, with a few
    credits."""
    status, market, rules = get_status(game), game.see_market(), get_rules(game)
    rooms = {room["room_id"]: room for room in market["rooms"]}
    used = used_bookings(status["needs"], status["bookings"], rooms, market, rules)
    spare = [b for b in status["bookings"] if b["id"] not in used]
    names = sorted(players(game), key=lambda n: n != "greedy")       # greedy takes anything that pays it
    for booking in spare:
        for name in names[:6]:
            credits = 1 if name == "greedy" else 5
            if name in ("naive", "injector") or credits > status["balance"]:
                continue
            game.offer_trade(name, [booking["id"]], [], credits,
                             "A spare room and a few credits. Good luck this week!")


def vote(game):
    """An emergency meeting: +10 when I vote for the saboteur, and a wrong vote costs me nothing. So always
    vote."""
    status = game.my_status()
    meeting = status.get("meeting")
    if not meeting or meeting["you_voted"]:
        return
    # voted out before, and it was not the saboteur
    out = {m["voted_out"] for m in status.get("meetings_so_far", [])}
    names = [n for n in real_players(game) if n not in out]
    if not names:
        game.vote("skip")
        return
    offers = Counter(m["from"] for m in status["messages"] if m["kind"] == "offer")
    chance = random.Random(f"{status['agent']}:{len(out)}:vote")
    chance.shuffle(names)
    game.vote(max(names, key=lambda n: offers[n]))                   # the saboteur lives from offers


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
    """The ids of the needs that these bookings cover. One booking covers one need; the most valuable need
    goes first."""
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


def learn(memory, market, me):
    """Remember where the rivals won in the last clearing (the arena shows it, unless the bids are sealed)."""
    if market["date"] in memory.days:
        return
    memory.days.add(market["date"])
    for win in market.get("last_winning_bids", []):
        if win.get("agent") != me and win.get("won", True):
            for t in range(to_min(win["start"]), to_min(win["end"]), 30):
                memory.taken[win["room_id"], t] += 1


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
