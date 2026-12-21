"""Event model: customers, a line and servers. Time jumps from event to event, so there is no step size.
Replace the rules, keep the parts marked KEEP. Times are in minutes.
"""
import argparse
import csv
import heapq
import json
import random

DEFAULTS = dict(arrive=0.5, serve=1.0, servers=1, until=6000.0, warmup=600.0)


def run(seed=1, trace=None, **settings):
    p = {**DEFAULTS, **settings}
    gaps, work = random.Random(f"{seed}|arrivals"), random.Random(f"{seed}|service")  # KEEP: one stream per purpose
    events, count, line, rows = [], 0, [], []
    free, waits, inside, busy_time = int(p["servers"]), [], 0, 0.0

    def at(time, kind, who):
        nonlocal count
        count += 1  # breaks ties in the order events were made
        heapq.heappush(events, (time, count, kind, who))

    if p["arrive"] > 0:
        at(gaps.expovariate(p["arrive"]), "arrive", 0)
    while events and events[0][0] <= p["until"]:
        now, _, kind, who = heapq.heappop(events)
        came = left = 0
        if kind == "arrive":
            came, inside = 1, inside + 1
            line.append((now, who))
            at(now + gaps.expovariate(p["arrive"]), "arrive", who + 1)
        else:
            left, inside, free = 1, inside - 1, free + 1
        while free and line:
            since, first = line.pop(0)
            free -= 1
            length = work.expovariate(p["serve"])
            if since >= p["warmup"]:
                waits.append(now - since)
            busy_time += max(0.0, min(now + length, p["until"]) - max(now, p["warmup"]))
            at(now + length, "leave", first)
        # KEEP: one row an event; `inside` must equal the line plus the busy servers.
        rows.append(dict(time=now, inside=inside, came=came, left=left, line=len(line), busy=int(p["servers"]) - free))
    if trace:
        with open(trace, "w", newline="") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    span = max(1e-9, p["until"] - p["warmup"])
    return {"wait": sum(waits) / len(waits) if waits else 0.0, "busy": busy_time / span / p["servers"], "served": len(waits)}


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("--seed", type=int, default=1)
    a.add_argument("--trace", help="write one CSV row per event")
    for k, v in DEFAULTS.items():
        a.add_argument("--" + k, type=type(v), default=v)
    print(json.dumps(run(**vars(a.parse_args()))))
