"""Compare settlement plans. python run.py [--plan A] [--seeds 5]"""
import argparse, json, pathlib, random

import climate, health, work

HERE = pathlib.Path(__file__).parent


def simulate(cfg, plan, seed):
    rng = random.Random(seed)
    people = [{"health": 100, "fed": True, "sick": False, "immune": 0} for _ in range(cfg["settlers"])]
    state = dict(cfg["start"], crop=0.0, house_temp=18.0, dead=0, grown=0, eaten=0, spoiled=0, bought=0, hunted=0, cut=0, burned=0)
    for day in range(cfg["years"] * cfg["year_days"]):
        out = climate.outside(cfg, day, rng)
        cold = climate.warm_houses(cfg, plan, state, out)
        work.produce(cfg, plan, state, people, day, rng)
        work.hunt(cfg, plan, state, people, day)
        work.caravan(cfg, plan, state, day)
        work.meals(cfg, state, people, rng)
        health.spread(cfg, people, rng)
        people = health.deaths(cfg, state, people, cold, rng)
    return {"alive": len(people), "food": round(state["food"]), "wood": round(state["wood"]), "deer": round(state["deer"])}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--plan")
    a.add_argument("--seeds", type=int, default=5)
    args = a.parse_args()
    cfg = json.loads((HERE / "config.json").read_text())
    plans = json.loads((HERE / "plans.json").read_text())
    for name, plan in plans.items():
        if args.plan in (None, name):
            runs = [simulate(cfg, plan, s) for s in range(args.seeds)]
            mean = {k: round(sum(r[k] for r in runs) / len(runs), 1) for k in runs[0]}
            print(name, plan["label"], mean)
