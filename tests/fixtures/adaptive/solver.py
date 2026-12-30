"""Two models run by a solver that picks its own step (Bogacki-Shampine 3(2), written for this test).

harvestwright: simwright-pending-solver-tolerance https://github.com/ishandutta2007/Awesome-Neural-Ordinary-Differential-Equations tier - 2026-12-30

dose: a tank loses 5% an hour; 100 units flow in from hour 50 on, within `--hours`. herds: predators and prey, which circle for ever.
"""
import argparse
import json


def solve(f, y, t, end, tol):
    h = (end - t) / 100
    while t < end:
        h = min(h, end - t)
        last = t + h >= end
        k1 = f(t, y)
        k2 = f(t + h / 2, [a + h / 2 * b for a, b in zip(y, k1)])
        k3 = f(t + 3 * h / 4, [a + 3 * h / 4 * b for a, b in zip(y, k2)])
        new = [a + h * (2 * p + 3 * q + 4 * r) / 9 for a, p, q, r in zip(y, k1, k2, k3)]
        k4 = f(t + h, new)
        wrong = max(abs(h * (-5 * p / 72 + q / 12 + r / 9 - s / 8)) / (tol * 1e-3 + tol * max(abs(a), abs(b)))
                    for a, b, p, q, r, s in zip(y, new, k1, k2, k3, k4))
        if wrong <= 1:
            t, y = end if last else t + h, new
        h *= min(5, max(.2, .9 * max(wrong, 1e-9) ** (-1 / 3)))
    return y


def dose(tol, split, hours, **_):
    y, rate, end = [10.0, 0.0], 100 / hours, 50 + hours  # y: in the tank, delivered so far

    def flows(flow):
        return lambda t, y: [flow(t) - .05 * y[0], flow(t)]
    if not split:  # the solver has to notice the dose by itself
        return dict(zip(("left", "delivered"), solve(flows(lambda t: rate if 50 <= t < end else 0), y, 0, 100, tol)))
    for a, b, now in ((0, 50, 0), (50, end, rate), (end, 100, 0)):
        y = solve(flows(lambda t: now), y, a, b, tol)
    return dict(zip(("left", "delivered"), y))


def herds(tol, eat, years, **_):
    y = solve(lambda t, y: [y[0] - eat * y[0] * y[1], y[0] * y[1] - y[1]], [.5, .5], 0, years, tol)
    return {"prey": y[0]}


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("model", choices=["dose", "herds"])
    for name, default in dict(tol=1e-3, eat=1.0, years=60.0, hours=0.1).items():
        a.add_argument("--" + name, type=float, default=default)
    a.add_argument("--split", type=int, default=0)
    v = vars(a.parse_args())
    print(json.dumps({"dose": dose, "herds": herds}[v.pop("model")](**v)))
