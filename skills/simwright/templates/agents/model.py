"""Agent model: people eat from a shared store and tend plots. Replace the rules, keep the parts marked KEEP.

Entities: people (energy, age). Shared stock: food. Time: `dt` days a step.
Order in a step: harvest, eat, births and deaths, spoilage. All rates are per day.
"""
import argparse
import csv
import json
import random

DEFAULTS = dict(people=20, plots=8, crop=8.0, meal=2.0, start=150.0, spoil=0.01, birth=0.004, days=200.0, dt=1.0, order="shuffled")


def draw(seed, *key):
    """KEEP: one draw per (agent, step, decision), so changing one rule does not reshuffle the luck of the rest."""
    return random.Random("|".join(map(str, (seed,) + key))).random()


def run(seed=1, trace=None, **settings):
    p = {**DEFAULTS, **settings}
    dt, food, rows = p["dt"], p["start"], []
    people = [{"id": i, "energy": 10.0} for i in range(int(p["people"]))]
    born = len(people)
    for step in range(round(p["days"] / dt)):
        before = len(people)
        day = int(step * dt)
        hands = min(1.0, len(people) / max(1, p["plots"]))
        grown = p["plots"] * p["crop"] * hands * (0.8 + 0.4 * draw(seed, "weather", day)) * dt
        food += grown
        turn = list(people)
        if p["order"] == "shuffled":
            turn.sort(key=lambda a: draw(seed, a["id"], step, "turn"))
        elif p["order"] == "reversed":
            turn.reverse()
        eaten = 0.0
        for a in turn:
            want = p["meal"] * dt
            got = min(want, food)
            food -= got
            eaten += got
            a["energy"] = min(10.0, a["energy"] + dt * (1.0 if got >= want else -1.0 * (1 - got / want)))
        dead = [a for a in people if a["energy"] <= 0]
        people = [a for a in people if a["energy"] > 0]
        births = sum(a["energy"] > 9 and draw(seed, a["id"], step, "birth") < 1 - (1 - p["birth"]) ** dt for a in people)
        for _ in range(births):
            people.append({"id": born, "energy": 6.0})
            born += 1
        spoiled = food * (1 - (1 - p["spoil"]) ** dt)
        food -= spoiled
        assert len(people) == before + births - len(dead), "people balance"
        # KEEP: one row a step with every flow into and out of each stock; sw.py checks that they add up.
        rows.append(dict(time=round((step + 1) * dt, 6), food=food, grown=grown, eaten=eaten, spoiled=spoiled,
                         people=len(people), births=births, deaths=len(dead)))
    if trace:
        with open(trace, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    return {"people": len(people), "food": round(food, 3)}


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--trace", help="write one CSV row per step")
    for k, v in DEFAULTS.items():
        a.add_argument("--" + k, type=type(v), default=v)
    print(json.dumps(run(**vars(a.parse_args()))))
