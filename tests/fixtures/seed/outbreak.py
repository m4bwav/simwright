"""Outbreak in a town of 300. Policy A: masks (lower transmission). Policy B: early isolation (shorter illness)."""
import argparse, json, random


def run(policy="A", seed=1, people=300, first=2):
    beta, recover = (0.234, 0.18) if policy == "A" else (0.2925, 0.225)
    rng = random.Random(seed)
    s, i, total = people - first, first, first
    days = 0
    while i and days < 1000:
        p = 1 - (1 - beta / people) ** i
        new = sum(rng.random() < p for _ in range(s))
        gone = sum(rng.random() < recover for _ in range(i))
        s, i, total, days = s - new, i + new - gone, total + new, days + 1
    return {"infected": total, "days": days}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--policy", choices="AB", default="A")
    a.add_argument("--seed", type=int, default=1)
    print(json.dumps(run(**vars(a.parse_args()))))
