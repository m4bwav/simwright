"""Fields, woodcutting, hunting, meals and trade."""


def strength(people):
    return sum((0.5 if p["sick"] else 1.0) * (1.0 if p["fed"] else 0.4) for p in people) / max(1, len(people))


def produce(cfg, plan, state, people, day, rng):
    share = len(people) / cfg["settlers"]
    hands = strength(people) * share
    winter = day % cfg["year_days"] >= cfg["year_days"] - cfg["winter_days"]
    cut = plan["cutters"] * hands * cfg["wood"]["per_cutter"] / 4
    state["wood"] += cut
    state["cut"] += cut
    if not winter:
        state["crop"] += plan["farmers"] / 2 * hands * rng.uniform(0.8, 1.2) / cfg["food"]["field_days"]
        while state["crop"] >= 1:
            state["crop"] -= 1
            state["food"] += cfg["food"]["field_yield"]
            state["grown"] += cfg["food"]["field_yield"]


def hunt(cfg, plan, state, people, day):
    """The deer herd is counted, bred and hunted once a season round (every herd_days)."""
    herd = cfg["herd"]
    if day % herd["herd_days"]:
        return
    n = state["deer"]
    growth = herd["breed"] * n * (1 - n / herd["range"]) * (n - herd["scatter"]) / herd["range"]
    taken = plan["hunters"] * herd["per_hunter"] * strength(people) * n
    state["deer"] = max(0.0, n + growth - taken)
    state["food"] += taken * herd["meals_per_deer"]
    state["hunted"] += taken * herd["meals_per_deer"]


def meals(cfg, state, people, rng):
    need = cfg["food"]["meals"]
    order = people[:]
    rng.shuffle(order)
    for p in order:
        got = min(need, state["food"])
        state["food"] -= got
        state["eaten"] += got
        p["fed"] = got >= need
        p["health"] = min(100, p["health"] + 3) if p["fed"] else p["health"] - 8
    lost = state["food"] * cfg["food"]["spoil"]
    state["food"] -= lost
    state["spoiled"] += lost


def caravan(cfg, plan, state, day):
    trade = cfg["trade"]
    if not plan["trade"] or day % trade["every"]:
        return
    lots = int(state["wood"] // trade["wood_per_lot"])
    state["wood"] = max(trade["keep_wood"], state["wood"] - lots * trade["wood_per_lot"])
    state["food"] += lots * trade["food_per_lot"]
    state["bought"] += lots * trade["food_per_lot"]
