"""Fish stock under a constant harvest rate. Time is in years."""
import argparse, json


def run(harvest=0.3, r=2.6, capacity=1000.0, floor=150.0, start=400.0, years=60, dt=1.0):
    fish, caught = start, 0.0
    for _ in range(round(years / dt)):
        growth = r * fish * (1 - fish / capacity) * (fish - floor) / capacity * 2.2
        catch = harvest * fish
        fish = max(0.0, fish + dt * (growth - catch))
        caught += dt * catch
    return {"fish": round(fish, 1), "caught": round(caught, 1), "survives": fish > 1}


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    for name, default in dict(harvest=0.3, r=2.6, capacity=1000.0, floor=150.0, start=400.0, years=60.0, dt=1.0).items():
        a.add_argument("--" + name, type=float, default=default)
    print(json.dumps(run(**vars(a.parse_args()))))
