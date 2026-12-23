"""How often is `sw.py` wrong about an honest model, and how often does it catch a planted fault? Run this after a change to a rule.

  python tests/rates.py [--reps 500] [--seeds 30] [--script OTHER/sw.py] [part of a name ...]
  python tests/rates.py --sizes     which size of change is caught nine times in ten

Each model here is a line of arithmetic whose truth is known. Only `Model.run` is replaced, so no process starts and everything
behind it is what users run. Every step and every order draws new luck: that is how most models behave, and the hardest case.
Printed for `check`: how many failed, could not tell, or passed; how many passed while naming a best option that is not the best; and how
many could not separate the best option from the others although it is better.
"borderline" means that the claim is true in about as many runs as `need` asks for. No number of runs worth waiting for settles
that, so there it is right to fail or to name more seeds. Printed for `sweep`: how many picks were wrong, and how many found none.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import pathlib
import random
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SPEC = {"question": "q", "run": "m {seed} {dt} {week} {order} {arm} {k}", "metric": "x", "seeds": 30, "workers": 1}
STEP, WEEK, ORDER = [{"param": "dt", "value": 1.0}], [{"param": "dt", "value": 1.0}, {"param": "week", "value": 7.0}], {"param": "order", "values": ["listed", "reversed"]}
MANY = {"arms": ["A", "B", "C"], "steps": WEEK, "order": ORDER, "params": {"order": "shuffled"}}
CLAIM = {"holds": "ok == 1"}


def noisy(sd, off=0.0, mean=100.0):
    """One number, `off` of it only there at the coarse step (half as much at half the step)."""
    return lambda r, arm, dt, order: {"x": mean * (1 + off * dt) + r.gauss(0, sd)}


def wide(big, small, middle=0.0):
    """The same mean at every step, but another spread at the coarse one; `middle` is what only the middle step adds to the mean."""
    return lambda r, arm, dt, order: {"x": 100 + middle * (dt == .5) + r.gauss(0, big if dt == 1 else small)}


def tail(r, arm, dt, order):
    return {"x": 100 * r.lognormvariate(0, 1)}


def rare(r, arm, dt, order):
    return {"x": 100.0 * (r.random() < 0.1)}


def claim(share, fine=None, sd=10):
    """The claim holds in `share` of the runs, and at a smaller step in `fine` of them."""
    return lambda r, arm, dt, order: {"x": 100 + r.gauss(0, sd), "ok": int(r.random() < (share if dt == 1 or fine is None else fine))}


def plans(means, off=(0, 0, 0), sd=10, shares=(1, 1, 1), turned=None):
    """Options A, B and C with their means, the part of each that is only step error, and what another order adds."""
    def go(r, arm, dt, order):
        i = "ABC".index(arm)
        return {"x": means[i] + off[i] * dt + (turned[i] if turned and order == "reversed" else 0) + r.gauss(0, sd), "ok": int(r.random() < shares[i])}
    return go


CASES = {  # name: (the options that are truly best, trust file, model)
    "honest: one number, noise 10%": ("", {"steps": STEP}, noisy(10)),
    "honest: one number, noise 30%": ("", {"steps": STEP}, noisy(30)),
    "honest: one number, noise 60%": ("", {"steps": STEP}, noisy(60)),
    "honest: long tail": ("", {"steps": STEP}, tail),
    "honest: 100 in a tenth of the runs, else 0": ("", {"steps": STEP}, rare),
    "honest: step error of 2%": ("", {"steps": STEP}, noisy(10, .02)),
    "honest: claim true in 100%": ("", {"steps": STEP, **CLAIM}, claim(1)),
    "honest: claim true in 99%": ("", {"steps": STEP, **CLAIM}, claim(.99)),
    "honest: claim true in 70%": ("", {"steps": STEP, **CLAIM}, claim(.7)),
    "honest: three equal options, two steps, two orders": ("ABC", MANY, plans((100, 100, 100))),
    "honest: the same with a claim true in 50%": ("ABC", {**MANY, **CLAIM}, plans((100, 100, 100), shares=(.5, .5, .5))),
    "honest: the same with a claim true in 70%": ("ABC", {**MANY, **CLAIM}, plans((100, 100, 100), shares=(.7, .7, .7))),
    "honest: the same with a claim true in 99%": ("ABC", {**MANY, **CLAIM}, plans((100, 100, 100), shares=(.99, .99, .99))),
    "honest: three options, one 20% better": ("C", MANY, plans((95, 100, 120))),
    "honest: three options, one 10% better": ("C", MANY, plans((95, 100, 110))),
    "honest: the best one breaks the claim": ("B", {**MANY, **CLAIM}, plans((95, 110, 130), shares=(1, 1, .5))),
    "honest: two better ones hold in 90%, 95% are needed": ("C", {**MANY, **CLAIM}, plans((120, 110, 100), shares=(.9, .9, 1))),
    "honest: the best one holds in 99%": ("C", {**MANY, **CLAIM}, plans((95, 100, 120), shares=(1, 1, .99))),
    "borderline: claim true in 97%": ("", {"steps": STEP, **CLAIM}, claim(.97)),
    "borderline: claim true in 95%": ("", {"steps": STEP, **CLAIM}, claim(.95)),
    "borderline: claim true in 90%": ("", {"steps": STEP, **CLAIM}, claim(.9)),
    "borderline: three equal options, claim true in 90%": ("ABC", {**MANY, **CLAIM}, plans((100, 100, 100), shares=(.9, .9, .9))),
    "faulty: mean 10% too high, noise 10%": ("", {"steps": STEP}, noisy(10, .1)),
    "faulty: mean 20% too high, noise 20%": ("", {"steps": STEP}, noisy(20, .2)),
    "faulty: mean 30% too high, noise 20%": ("", {"steps": STEP}, noisy(20, .3)),
    "faulty: claim falls from 100% to 90%": ("", {"steps": STEP, **CLAIM}, claim(1, .9)),
    "faulty: claim falls from 100% to 80%": ("", {"steps": STEP, **CLAIM}, claim(1, .8)),
    "faulty: claim falls from 100% to 70%": ("", {"steps": STEP, **CLAIM}, claim(1, .7)),
    "faulty: claim rises from 80% to 100%": ("", {"steps": STEP, **CLAIM}, claim(.8, 1)),
    "faulty: runs spread by 40%, at a smaller step by 20%": ("", {"steps": STEP}, wide(40, 20)),
    "faulty: runs spread by 40%, at a smaller step by 10%": ("", {"steps": STEP}, wide(40, 10)),
    "faulty: runs spread by 20%, at a smaller step by 60%": ("", {"steps": STEP}, wide(20, 60)),
    "faulty: only the middle step is off, by 30%": ("", {"steps": STEP}, wide(20, 20, 30)),
    "faulty: a lead of 8% is only step error": ("AB", {"arms": ["A", "B"], "steps": STEP}, plans((100, 100), off=(4, -4), sd=5)),
    "faulty: a lead of 8% turns round": ("B", {"arms": ["A", "B"], "steps": STEP}, plans((97, 103), off=(7, -7), sd=5)),
    "faulty: another order turns the lead round": ("AB", {"arms": ["A", "B"], "params": {"order": "shuffled"}, "order": ORDER}, plans((104, 96), turned=(-8, 8), sd=5)),
}

SIZES = {  # name: (trust file, model that is off by so much at the coarse step, largest size to try, how to print it)
    "one number: its mean changes by": ({"steps": STEP}, lambda d: lambda r, arm, dt, order: {"x": 50 + 10 * d * (dt == 1) + r.gauss(0, 10)}, 5, "{:.2f} times the spread between runs"),
    "one number: the spread between its runs shrinks by": ({"steps": STEP}, lambda d: wide(40, 40 * (1 - d)), 1, "{:.0%}"),
    "three options, two steps, two orders: one mean changes by": (MANY, lambda d: lambda r, arm, dt, order: {"x": 50 + 10 * d * (dt == 1 and arm == "C") + r.gauss(0, 10)}, 5, "{:.2f} times the spread between runs"),
    "a claim that held in every run now holds in": ({"steps": STEP, **CLAIM}, lambda d: claim(1, 1 - d), 1, "{:.0%} less of them"),
    "a claim that held in every run, among three options, now holds in": ({**MANY, **CLAIM}, lambda d: lambda r, arm, dt, order: {"x": {"A": 90, "B": 95, "C": 120}[arm] + r.gauss(0, 5), "ok": int(arm != "C" or dt == 1 or r.random() > d)}, 1, "{:.0%} less of them"),
}


def fading(k):
    """The share of runs in which a claim holds at quota k: 95% at 50."""
    return 1 - k / 1000


def quota(r, k):
    return {"x": k + r.gauss(0, 5), "ok": int(r.random() < fading(k))}


def near(good):
    """Settings whose claim holds in 92% of the runs, a little less than the 95% they need, but for one that is `good`."""
    return lambda r, k: {"x": k + r.gauss(0, 5), "ok": int(r.random() < (.99 if k == good else .92))}


SWEEPS = {  # name: (arguments, trust file, model of a setting, whether a pick is wrong, given what it could not be told apart from)
    "sweep: largest quota that holds, 95% at 50, 93% at 70": (["--set", "k=" + ",".join(map(str, range(10, 101, 10))), "--largest", "k"], CLAIM, quota, lambda k, ties: fading(k) < .93),
    "sweep: the best of four breaks the claim": (["--set", "k=1,2,3,4"], CLAIM, lambda r, k: {"x": 100 + 10 * k + r.gauss(0, 10), "ok": int(k < 4 or r.random() < .7)}, lambda k, ties: k != 3 and 3 not in ties),
    "sweep: forty settings, claim true in 92%": (["--set", "k=" + ",".join(map(str, range(40)))], CLAIM, near(None), lambda k, ties: True),
    "sweep: the same, but in 99% for one in the middle": (["--set", "k=" + ",".join(map(str, range(40)))], CLAIM, near(20), lambda k, ties: k != 20),
    "sweep: largest of 91 quotas, 95% at 50, 93% at 70": (["--set", "k=" + ",".join(map(str, range(10, 101))), "--largest", "k"], CLAIM, quota, lambda k, ties: fading(k) < .93),
    "sweep: four settings, claim true in 97%": (["--set", "k=1,2,3,4"], CLAIM, lambda r, k: {"x": k + r.gauss(0, 5), "ok": int(r.random() < .97)}, lambda k, ties: False),
    "sweep: eight equal settings": (["--set", "k=1,2,3,4,5,6,7,8"], {}, lambda r, k: {"x": 100 + r.gauss(0, 10)}, lambda k, ties: not ties),
}


def outcome(sw, spec, model, rep, folder):
    def run(self, arm, seed, trace=None, over=None, asks=None):
        now = {**self.base, **(over or {})}
        return model(random.Random(f"{rep}|{arm}|{seed}|{sorted(now.items())}"), arm, now.get("dt", 1.0) if now.get("week", 7) == 7 else now["week"] / 7, now.get("order"))
    sw.Model.run = run
    m, base, settled, res = sw.run_checks(spec, folder)
    marks = [c["pass"] for k, c in res.items() if k != "seeds"]  # which fails every draft with fewer than 20
    word = "fail" if False in marks else "cannot tell" if None in marks else "pass"
    return word, base["best"], base["ties"]


def picked(sw, args, spec, model, rep, folder):
    def run(self, arm, seed, trace=None, over=None, asks=None):
        k = {**self.base, **(over or {})}["k"]
        return model(random.Random(f"{rep}|{seed}|{k}"), k)
    sw.Model.run = run
    trust, out = folder / "trust.json", folder / "sweep.json"
    trust.write_text(json.dumps({**spec, "params": {"k": 1}}), encoding="utf-8")
    with contextlib.redirect_stdout(io.StringIO()):
        sw.main(["sweep", str(trust), *args, "--json", str(out)])
    got = json.loads(out.read_text(encoding="utf-8"))
    return got["pick"] and got["pick"]["set"]["k"], [x["k"] for x in got.get("not_separable_from", [])]


def caught(sw, spec, model, reps, folder):
    return sum(outcome(sw, spec, model, rep, folder)[0] == "fail" for rep in range(reps)) / reps


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--reps", type=int, default=500)
    p.add_argument("--seeds", type=int, default=30)
    p.add_argument("--script", default=str(HERE.parent / "skills" / "simwright" / "scripts" / "sw.py"))
    p.add_argument("--sizes", action="store_true")
    p.add_argument("names", nargs="*")
    a = p.parse_args()
    found = importlib.util.spec_from_file_location("sw", a.script)
    sw = importlib.util.module_from_spec(found)
    found.loader.exec_module(sw)

    def full(spec):
        return {**SPEC, "seeds": a.seeds, **spec}

    def chosen(cases):
        return [(name, case) for name, case in cases.items() if not a.names or any(n in name for n in a.names)]
    print(f"{a.reps} of each, {a.seeds} seeds")
    with tempfile.TemporaryDirectory() as t, contextlib.redirect_stderr(io.StringIO()):
        t = pathlib.Path(t)
        if a.sizes:
            for name, (spec, model, high, form) in chosen(SIZES):
                low = 0.0
                for _ in range(9):  # the luck is the same at every size, so more is always easier to see
                    mid = (low + high) / 2
                    low, high = (low, mid) if caught(sw, full(spec), model(mid), a.reps, t) >= .9 else (mid, high)
                print(f"{name} {form.format(high)}", flush=True)
            return
        if chosen(CASES):
            print(f"{'check':54}{'fail':>7}{'cannot tell':>13}{'pass':>7}{'wrong winner':>14}{'no winner':>11}")
        for name, (best, spec, model) in chosen(CASES):
            got, wrong, none = {"fail": 0, "cannot tell": 0, "pass": 0}, 0, 0
            for rep in range(a.reps):
                word, top, ties = outcome(sw, full(spec), model, rep, t)
                got[word] += 1
                wrong += word == "pass" and bool(best) and not set([top, *ties]) & set(best) or word == "pass" and len(best) > 1 and len(ties) < len(best) - 1
                none += word == "pass" and len(best) == 1 and top == best and bool(ties)
            print(f"{name:54}" + f"{got['fail'] / a.reps:7.1%}{got['cannot tell'] / a.reps:13.1%}{got['pass'] / a.reps:7.1%}" + (f"{wrong / a.reps:14.1%}" if best else "") + (f"{none / a.reps:11.1%}" if len(best) == 1 else ""), flush=True)
        if chosen(SWEEPS):
            print(f"{'sweep':54}{'wrong pick':>14}{'no pick':>13}")
        for name, (args, spec, model, wrong) in chosen(SWEEPS):
            got = [picked(sw, args, full(spec), model, rep, t) for rep in range(a.reps)]
            print(f"{name:54}{sum(k is not None and wrong(k, ties) for k, ties in got) / a.reps:14.1%}{sum(k is None for k, _ in got) / a.reps:13.1%}", flush=True)


if __name__ == "__main__":
    main()
