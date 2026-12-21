"""Sickness and deaths."""


def spread(cfg, people, rng):
    sick = sum(p["sick"] for p in people)
    risk = 1 - (1 - cfg["sickness"]["spread"] / max(1, len(people))) ** sick
    for p in people:
        if p["sick"]:
            if rng.random() < cfg["sickness"]["recover"]:
                p["sick"], p["immune"] = False, 40
        elif p["immune"] > 0:
            p["immune"] -= 1
        elif rng.random() < risk:
            p["sick"] = True
    if rng.random() < cfg["sickness"]["import_chance"] and people:
        rng.choice(people)["sick"] = True


def deaths(cfg, state, people, cold_hours, rng):
    alive = []
    for p in people:
        if cold_hours > 0:
            p["health"] -= 0.6 * cold_hours
        risk = 0.0
        if p["sick"]:
            risk = cfg["sickness"]["death_weak"] if p["health"] < 50 else cfg["sickness"]["death"]
        if p["health"] <= 0 or rng.random() < risk:
            state["dead"] += 1
        else:
            alive.append(p)
    return alive
