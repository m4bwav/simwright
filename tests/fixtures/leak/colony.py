"""Settlement model: settlers eat from a shared store, farmers fill it. One step is one day."""
import argparse, csv, json, random


def run(settlers=12, farms=1, days=112, seed=1, trace=None):
    rng = random.Random(seed)
    people = [{"health": 100.0, "fed": 1.0} for _ in range(settlers)]
    store, rows, field = 120.0, [], [0.0] * farms
    for day in range(1, days + 1):
        winter = (day - 1) % 56 >= 42
        harvested = eaten = 0.0
        hands = sum(p["fed"] if p["fed"] > 0.5 else 0.25 for p in people)
        for i in range(farms):
            crew = max(0.0, min(2.0, hands - 2 * i)) / 2
            if not winter:
                field[i] += crew * rng.uniform(0.8, 1.2)
            if field[i] >= 3:
                field[i] -= 3
                harvested += 48
        store += harvested
        alive = []
        for p in sorted(people, key=lambda q: q["health"]):
            ration = min(2.0, store)
            store -= ration
            eaten += ration
            p["fed"] = ration / 2.0
            p["health"] = min(100.0, p["health"] + 3) if ration >= 2 else p["health"] - 8 * (1 - ration / 2)
            if p["health"] <= 0:
                store += 24.0  # the dead settler's pack goes back to the store
            else:
                alive.append(p)
        people = alive
        spoiled = 0.01 * store
        store -= spoiled
        rows.append([day, len(people), round(store, 6), harvested, round(eaten, 6), round(spoiled, 6)])
    if trace:
        with open(trace, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["day", "settlers", "store", "harvested", "eaten", "spoiled"])
            w.writerows(rows)
    return {"survivors": len(people), "store": round(store, 2), "seed": seed}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--settlers", type=int, default=12)
    a.add_argument("--farms", type=int, default=1)
    a.add_argument("--days", type=int, default=112)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--trace")
    print(json.dumps(run(**vars(a.parse_args()))))
