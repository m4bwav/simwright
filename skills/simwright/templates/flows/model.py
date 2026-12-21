"""Stocks and flows: a fish stock that grows, is caught, and feeds a store. Replace the rules, keep the parts marked KEEP.

Stocks: fish, store. Flows per year: growth, catch, eaten. Runge-Kutta 4 by default; `dt` in years.
"""
import argparse
import csv
import json
import random

DEFAULTS = dict(fish=400.0, store=50.0, r=0.8, room=1000.0, harvest=0.25, need=120.0, noise=0.1, years=60.0, dt=0.25, method="rk4")
FLOWS = {"growth": ("fish", 1), "catch": ("fish", -1), "landed": ("store", 1), "eaten": ("store", -1)}


def flows(s, p, weather):
    """Every change of a stock is a named flow, so nothing can appear from nowhere."""
    catch = p["harvest"] * s["fish"]
    return {"growth": p["r"] * weather * s["fish"] * (1 - s["fish"] / p["room"]), "catch": catch, "landed": catch,
            "eaten": min(p["need"], 4 * s["store"])}


def step(s, p, weather, dt):
    """KEEP: returns the new stocks and the amount each flow moved during the step."""
    def shift(rates, h):
        out = dict(s)
        for name, (stock, sign) in FLOWS.items():
            out[stock] += sign * h * rates[name]
        return out
    k1 = flows(s, p, weather)
    if p["method"] == "euler":
        rate = k1
    else:
        k2 = flows(shift(k1, dt / 2), p, weather)
        k3 = flows(shift(k2, dt / 2), p, weather)
        k4 = flows(shift(k3, dt), p, weather)
        rate = {n: (k1[n] + 2 * k2[n] + 2 * k3[n] + k4[n]) / 6 for n in FLOWS}
    return shift(rate, dt), {n: dt * rate[n] for n in FLOWS}


def run(seed=1, trace=None, **settings):
    p = {**DEFAULTS, **settings}
    s, rows, low = {"fish": p["fish"], "store": p["store"]}, [], p["fish"]
    luck = random.Random(seed)
    weather = [max(0.0, luck.gauss(1, p["noise"])) for _ in range(int(p["years"]) + 1)]  # drawn per year, not per step
    for i in range(round(p["years"] / p["dt"])):
        s, moved = step(s, p, weather[int(i * p["dt"])], p["dt"])
        low = min(low, s["fish"])
        rows.append({"time": round((i + 1) * p["dt"], 6), **s, **moved})
    if trace:
        with open(trace, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    return {"fish": round(s["fish"], 4), "store": round(s["store"], 4), "lowest": round(low, 4)}


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--trace", help="write one CSV row per step")
    for k, v in DEFAULTS.items():
        a.add_argument("--" + k, type=type(v), default=v)
    print(json.dumps(run(**vars(a.parse_args()))))
