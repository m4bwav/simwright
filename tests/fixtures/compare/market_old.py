"""Market: 60 traders buy grain from one stall each day. One step is one day."""
import argparse, json, random


def run(seed=1, days=100, traders=60):
    rng = random.Random(seed)
    purse = [10.0 for _ in range(traders)]
    stock, unmet = 100.0, 0
    for _ in range(days):
        stock = min(200.0, stock + 48)
        order = list(range(traders))
        rng.shuffle(order)
        for i in order:
            if stock >= 1:
                stock -= 1
                purse[i] += rng.uniform(0, 0.4)
            else:
                unmet += 1
                purse[i] = max(0.0, purse[i] - 0.5)
    purse.sort()
    poorest = sum(purse[: traders // 4]) / (traders // 4)
    return {"unmet": unmet, "poorest_quarter": round(poorest, 2), "total_money": round(sum(purse), 1)}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--seed", type=int, default=1)
    print(json.dumps(run(**vars(a.parse_args()))))
