"""Town growth over 20 years. Six settings; the output is the final population."""
import argparse, json, random

DEFAULTS = dict(birth=0.030, moves_in=20.0, houses_per_year=40.0, farm_yield=1.6, hospital=0.5, tax=0.10)


def run(seed=1, **kw):
    p = {**DEFAULTS, **kw}
    rng = random.Random(seed)
    people, houses, food = 400.0, 160.0, 300.0
    for _ in range(20):
        room = max(0.0, houses * 4 - people)
        food = min(2000.0, food + p["farm_yield"] * people ** 0.95 * rng.uniform(0.85, 1.15) - people)
        hungry = food < 0
        food = max(0.0, food)
        births = p["birth"] * people
        deaths = people * (0.020 - 0.008 * p["hospital"] + (0.25 if hungry else 0.0))
        arrivals = min(room, p["moves_in"] * (1.4 - 2 * p["tax"]))
        people = max(0.0, people + births - deaths + arrivals)
        houses += p["houses_per_year"] * (0.5 + p["tax"]) * 0.5
    return {"population": round(people, 1)}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--seed", type=int, default=1)
    for k, v in DEFAULTS.items():
        a.add_argument("--" + k.replace("_", "-"), type=float, default=v)
    print(json.dumps(run(**vars(a.parse_args()))))
