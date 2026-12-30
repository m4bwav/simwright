#!/usr/bin/env python3
"""sw.py: can this simulation be trusted? Python 3.9+, standard library only.

  new DIR --kind agents|flows|events   one-file model plus a trust.json that passes
  check trust.json [--out DIR]         run every declared check, write report.json and report.md
  ledger TRACE.csv --stock S --in a,b --out c,d   first row where a total stops balancing
  sweep trust.json --set k=1,2,3 [--set ...] [--largest k | --smallest k]   grid over seeds, pick confirmed on fresh ones
  known [NAME k=v ...]                 analytic answers to test a model against

The model is any command, in any language, that prints a JSON object of numbers on its last JSON line.
The command starts in the folder of the trust file. Its program is looked for there, then on the PATH.
sw_model.py belongs beside this file.
Exit codes: 0 no check failed (the report may still say CHECKS INCOMPLETE), 1 a check failed, 2 bad input or the model did not run.
"""
import argparse
import array
import contextlib
import csv
import decimal
import functools
import hashlib
import itertools
import json
import math
import os
import pathlib
import re
import signal
import statistics as st
import sys
import tempfile
import traceback
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))  # some set-ups keep Python from looking beside the script
try:
    from sw_model import DUST, Bad, Model, differing, evaluate, is_rule, label, names_in, printed
except ModuleNotFoundError:
    print("sw.py: sw_model.py is missing; it belongs beside this file, so copy both", file=sys.stderr)
    sys.exit(2)

LUCK = 0.01  # the chance that luck alone fails an honest model in a whole check: this for means, claims and leads, as much again for spreads
CHECKS = ["repeat", "step", "ledger", "always", "extremes", "order", "known", "seeds"]
WHY_SKIPPED = {
    "step": "no \"steps\": the result may depend on the step size",
    "ledger": "no \"ledgers\": food, money or people may appear from nowhere",
    "always": "no \"always\" row rules (for example store >= 0)",
    "extremes": "no \"extremes\": behaviour at zero or huge inputs is unknown",
    "order": "no \"order\": acting in list order may favour the same agents",
    "known": "no \"known\": never compared with an analytic or published answer",
}
SKIPPABLE = {"steps": "step", "ledgers": "ledger", "always": "always", "extremes": "extremes", "order": "order", "known": "known"}
# what each entry must have, and what else it may have
SHAPES = {"steps": ("param value", "kind whole same_ok"), "ledgers": ("stock", "in out start tol tol_abs"), "extremes": ("set expect", "arms same_ok"),
          "order": ("param values", "same_ok"), "known": ("metric", "answer args value source arm set tol tol_abs")}
VERDICTS = ("DO NOT USE YET", "CHECKS INCOMPLETE", "PASSED THE CHECKS LISTED")
CURE = "write every digit, and keep the stock in 64 bits"
IDLE = ("every run gives exactly the same output, so the setting may not be wired into the model. If it is, print a number that it "
        "should change, or say why it changes nothing in \"same_ok\"")
STILL = "If the model has no randomness, say so in words: \"seeds\": \"no randomness, because ...\""
BARE = "the model prints only 0, 1 or 100, as for a yes or no, and "


# ---------- known answers ----------

def erlang_c(lam, mu, c):
    if lam < 0 or mu <= 0 or not 1 <= c <= 10 ** 6 or c % 1:
        raise Bad("a queue needs lam >= 0, mu > 0 and a whole number c from 1 to a million")
    a, lost = lam / mu, 1.0
    if a >= c:
        raise Bad("the queue is not stable: arrivals reach or exceed capacity")
    for k in range(1, int(c) + 1):  # Erlang's B, one server more each time
        lost = a * lost / (k + a * lost)
    return lost / (1 - a / c * (1 - lost))


def sir_final(r0, s0=1.0):
    z = 1.0
    for _ in range(10000):
        z = 1 - s0 * math.exp(-r0 * z)
    return z


def random_wait(gap, cv=0.0):
    if gap <= 0 or cv < 0:
        raise Bad("random_wait needs gap > 0 and cv >= 0 (the spread of the gaps, divided by their mean)")
    return gap / 2 * (1 + cv * cv)


def road_share(n, a1, b1, a2, b2):
    if min(n, a1, b1, a2, b2) < 0 or not b1 + b2:
        raise Bad("road_share needs numbers of 0 or more, and b1 or b2 above 0")
    return max(0.0, min(n, (a2 - a1 + b2 * n) / (b1 + b2)))


def rush_wait(n, cap, early, late, wait):
    if n < 0 or cap <= 0 or early <= 0 or late <= 0 or wait <= early:
        raise Bad("rush_wait needs n >= 0, cap, early and late > 0, and wait above early: else nobody minds the line and all come at once")
    return n / cap * early * late / (early + late) / wait


KNOWN = {
    "queue_wait": (lambda lam, mu, c=1: erlang_c(lam, mu, c) / (c * mu - lam), "mean wait in line, M/M/c: lam mu [c]"),
    "queue_length": (lambda lam, mu, c=1: lam * erlang_c(lam, mu, c) / (c * mu - lam), "mean number waiting, M/M/c: lam mu [c]"),
    "queue_busy": (lambda lam, mu, c=1: erlang_c(lam, mu, c) * 0 + lam / (c * mu), "share of time a server is busy: lam mu [c]"),
    "logistic": (lambda r, k, n0, t: k / (1 + (k - n0) / n0 * math.exp(-r * t)), "logistic growth at time t: r k n0 t"),
    "lotka_period": (lambda a, g: 2 * math.pi / math.sqrt(a * g), "predator-prey period for small swings: a (prey birth) g (predator death)"),
    "lotka_v": (lambda a, b, g, d, x, y: d * x - g * math.log(x) + b * y - a * math.log(y), "predator-prey constant of motion: a b g d x y"),
    "sir_final": (sir_final, "share infected by the end, counting those infected at the start: r0 [s0, the share susceptible at the start]"),
    "extinct": (lambda b, d, n0=1: 1.0 if b <= d else (d / b) ** n0, "chance a birth-death line dies out: b d [n0]"),
    "random_wait": (random_wait, "mean wait of those who come at random moments, for a bus or a delivery: gap [cv, the spread of the gaps / their mean]"),
    "road_share": (road_share, "how many of n take the first of two roads when all take the faster; a road's time is a + b * cars: n a1 b1 a2 b2"),
    "rush_wait": (rush_wait, "longest wait when n people pick when to pass one gate, all due at one moment: n cap (people per unit of time) early late wait "
                             "(cost of a unit of time too early, too late, in line); times wait = what the trip costs each of them"),
    "walk_var": (lambda n: float(n), "variance of a symmetric unit walk after n steps: n"),
}


def known_value(name, args):
    if name not in KNOWN:
        raise Bad(f"no known answer '{name}'; there are {', '.join(KNOWN)}")
    if any(isinstance(v, float) and not math.isfinite(v) for v in args.values()):
        raise Bad(f"{name} needs numbers that end, not {args}")
    try:
        value = KNOWN[name][0](**args)
        int(value)  # what is no number, or without end, stops here: every result agrees with it
        return value
    except TypeError:
        raise Bad(f"{name} takes {KNOWN[name][1]}")
    except (ZeroDivisionError, OverflowError, ValueError) as e:
        raise Bad(f"{name} cannot be worked out for {args}: {e}")


# ---------- luck ----------

@functools.lru_cache(maxsize=None)
def t_cut(n, miss):
    """How many standard errors the mean of n numbers lies from the truth, to either side, with chance `miss`. Student's t, from the
    finite sums in Abramowitz and Stegun, 26.7.3 and 26.7.4."""
    v, low, high = n - 1, 0.0, 1e7
    for _ in range(80):
        t = (low + high) / 2
        a = math.atan(t / math.sqrt(v))
        term = total = math.cos(a) if v % 2 else 1.0
        for j in range(2 + v % 2, v - 1, 2):
            term *= math.cos(a) ** 2 * (j - 1) / j
            total += term
        inside = 2 / math.pi * (a + math.sin(a) * total * (v > 1)) if v % 2 else math.sin(a) * total
        low, high = (t, high) if 1 - inside > miss else (low, t)
    return high


def luck(d, miss):
    """How far from zero the mean of these differences may lie by chance alone."""
    return t_cut(len(d), miss) * st.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else math.inf


def lead(x, y, miss):
    """The differences x - y of runs paired by seed, their mean, and its sign: 0 when chance or rounding dust can explain it."""
    d = [p - q for p, q in zip(x, y)]
    mean = st.mean(d)
    clear = abs(mean) > luck(d, miss) and not math.isclose(st.mean(x), st.mean(y), rel_tol=DUST, abs_tol=DUST)
    return d, mean, clear * (1 if mean > 0 else -1)


def span(p, n, miss=0.05):
    """The shares that p, seen in n runs, leaves open (Wilson)."""
    z = st.NormalDist().inv_cdf(1 - miss / 2)
    mid, w = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [max(0.0, mid - w), min(1.0, mid + w)]


def lacking(ok, n, need, first, k):
    """A claim held in `ok` of n runs of an option that was picked, as the best of k, on the `first` of them. In how many more would it have
    to hold before that is more than luck? 0 when it is already."""
    usual = min(need, 0.95)
    low = need - 0.6 * math.sqrt(usual * (1 - usual) / first)
    return next(j for j in itertools.count() if span((ok + j) / (n + j), n + j, 0.1 / k)[0] >= low)


def summary(rows, spec, more=()):
    fixed = isinstance(spec.get("seeds"), str)
    rows = rows[:1] if fixed else rows  # without randomness they are copies of one run
    v = [r[spec["metric"]] for r in rows]
    n, s = len(v), sorted(v)
    sd = 0.0 if math.isclose(s[0], s[-1], rel_tol=DUST) else st.stdev(v)
    out = {"n": n, "mean": st.mean(v), "sd": sd, "half95": luck(v, 0.05) if n > 1 else None,
           "min": s[0], "p10": s[int(0.1 * (n - 1))], "p90": s[-1 - int(0.1 * (n - 1))], "median": st.median(v), "max": s[-1]}
    if spec.get("holds"):
        ok, tried = sum(bool(evaluate(spec["holds"], r)) for r in [*rows, *more]), n + len(more)
        out["holds"] = ok / tried
        if not fixed:
            out["holds95"] = span(ok / tried, tried)
        if more:
            out["claim_runs"] = tried
    return out


def verdict(runs, spec, like=None, more=None):
    """The conclusion the model supports: the leading option with its ties, and which options meet the claim. Among those that meet it the
    metric decides; when none does, how often it holds, then the metric. `more` has further runs of some options, for their claim only.
    `like` is the verdict that this one will be compared with: it keeps that yardstick, and what further runs showed there counts here."""
    sums, pairs = {a: summary(r, spec, (more or {}).get(a, ())) for a, r in runs.items()}, max(1, len(runs) * (len(runs) - 1))
    sign, need = -1 if spec.get("better") == "lower" else 1, spec.get("need", 0.95)
    vals = {a: [r[spec["metric"]] for r in rows] for a, rows in runs.items()}
    good = {a: [sign * x for x in v] for a, v in vals.items()}
    held = {a: [float(bool(evaluate(spec["holds"], r))) for r in rows] for a, rows in runs.items()} if spec.get("holds") else {}
    claim, often = {a: sums[a]["holds"] >= need for a in held}, {a: sums[a]["holds"] for a in held}
    if like:
        claim.update({a: False for a, s in like["arms"].items() if "claim_runs" in s and not like["claim"][a]})
        often = {a: p + (like["arms"][a]["holds"] - st.mean(like["_held"][a])) for a, p in often.items()}
    by = like["judged_by"] if like else "holds" if held and not any(claim.values()) else "metric"
    score = held if by == "holds" else good
    # an option that misses the claim, but not by more than luck explains, stays in the contest
    pool = [a for a in runs if by == "holds" or claim.get(a, True) or sums[a].get("holds95", [0, 0])[1] >= need] or list(runs)
    top = max([a for a in pool if claim.get(a, True)] or pool, key=lambda a: (often[a] if by == "holds" else 0, st.mean(good[a])))
    ties = [a for a in pool if a != top and lead(*((good[top], good[a]) if score[top] == score[a] else (score[top], score[a])), 0.05 / pairs)[2] <= 0]
    return {"best": top, "ties": ties, "judged_by": by, "claim": claim, "arms": sums, "_vals": vals, "_held": held, "_score": score, "_pool": pool, "_rows": runs}


def dusty(sums, spec):
    """A note on a result so small that rounding dust could be all of it."""
    most = max(abs(s[k]) for s in sums for k in ("min", "max"))
    return f"{spec['metric']} is {short(most, 2)} at most, too small to tell from rounding dust. If it is a real amount, print it in a smaller unit; if it should be 0, round it in the model" if 0 < most < 20 * DUST and spec.get("tol_abs", 0) < DUST else ""


def joined(*parts):
    return "; ".join(filter(None, parts))


def public(v):
    return v and {k: x for k, x in v.items() if not k.startswith("_")}


# ---------- checks ----------

def balance(rows, led, hazy=None):
    """Rows where the stock change differs from in minus out, or else the row where the running total does. What their
    precision explains is no leak; the most of it goes in `hazy`, by stock: the share of its largest number, and the amount."""
    names = [led["stock"]] + led.get("in", []) + led.get("out", [])
    if len(rows) <= ("start" not in led):
        raise Bad(f"nothing to compare for {led['stock']}: the trace has {len(rows)} row(s)" + ("" if "start" in led else ", and \"start\" does not say what came before"))
    for n in [n for n in names if n not in rows[0]]:
        raise Bad(f"trace has no column '{n}'; it has {list(rows[0])}")
    first_col, tol, least = list(rows[0])[0], max(led.get("tol", 1e-6), DUST), led.get("tol_abs", 0)
    seen, end, prev, total, big, often = [], [], led.get("start"), 0.0, 0.0, []

    def entry(i, gap, **more):
        return {"row": i + 1, **({} if first_col in ("row", "gap", "why") else {first_col: rows[i][first_col]}), "gap": float(f"{gap:.6g}"), **more}

    def off(blur, creep, lost=0.0):
        """What is off by more than the tolerance and what `precision` explains."""
        return [entry(i, gap) for i, gap, size, big, _ in seen if abs(gap) > max(tol * size, least, DUST * big) + blur[i] + lost * size] or [
            entry(i, total, why="each row is within tolerance but the running total is not") for i, _, _, big, total in seen
            if abs(total) > max(tol * big, least) * max(1.0, 0.1 * math.sqrt(i + 1)) + creep[i] + lost * big * (i + 1)][:1]
    for i, r in enumerate(rows):
        if not (r[led["stock"]] or "").strip():
            raise Bad(f"trace row {i + 1} has nothing under '{led['stock']}'. Write the stock in every row; some tools leave a cell blank for NaN")
        try:
            x = {n: float(r[n] or 0) for n in names}
        except ValueError:
            raise Bad(f"trace row {i + 1} has a value that is not a number: {[r[n] for n in names]}")
        if not all(math.isfinite(v) for v in x.values()):
            end, rows = [entry(i, 0.0, why="a value is nan or infinite")], rows[:i]
            break
        if prev is not None:
            gap = x[led["stock"]] - prev - sum(x[n] for n in led.get("in", [])) + sum(x[n] for n in led.get("out", []))
            size = max(abs(prev), *(abs(v) for v in x.values()))
            total, big = total + gap, max(big, size)
            seen.append((i, gap, size, big, total))
            often += [abs(gap) > DUST * big] * any(x[n] for n in names[1:])
        prev = x[led["stock"]]
    bad = off([0.0] * len(rows), [0.0] * len(rows))
    if bad:
        many = sum(often) >= 0.05 * len(often)  # 32 bits lose something in many rows; what goes missing once is a leak
        bad = off(*precision(rows, led, many))
        if bad and not off(*precision(rows, led, many, doubt=True)):
            bad[0]["why"] = joined(bad[0].get("why"), f"few digits or 32-bit numbers could explain it: {CURE}")
        elif not bad and hazy is not None:
            most = max(abs(x) for s in seen for x in (s[1], s[4]))
            hazy[led["stock"]] = max(hazy.get(led["stock"], (0, 0)), (most / big, most))
    return bad + end


def precision(rows, led, bits32, doubt=False):
    """What the writing of its numbers explains in a trace: how far off each row can be, and the running total at each row, because of few
    digits; and, if it can be in `bits32`, the share of a stock that a row loses by adding small amounts to it. Flows with fewer digits
    than the rest, 0.25 beside 50.1234, count as exact, and 32 bits have to show; with `doubt` it is the other way round."""
    stock, blur, creep, told = led["stock"], [0.0] * len(rows), [0.0] * len(rows), {}
    cells = {n: [decimal.Decimal(r[n] or 0) for r in rows] for n in [*led.get("in", []), *led.get("out", []), stock]}
    if all(d == d.to_integral_value() for x in cells.values() for d in x) and not any("e" in (r[n] or "").lower() for r in rows for n in cells):
        return blur, creep, 0.0  # whole numbers are exact
    ends = {n: [d.as_tuple().exponent for d in x] for n, x in cells.items()}  # the place of the last digit
    digits = {n: max(len(d.as_tuple().digits) for d in x) for n, x in cells.items()}
    most_digits, finest = max(digits.values()), min(map(min, ends.values()))
    for n, x in cells.items():
        last, size, repeats = min(ends[n]), [abs(float(d)) for d in x], len(x) / len(set(x))
        half = [0.5 * 10.0 ** max(last, d.adjusted() + 1 - digits[n] if d else last) for d in x]
        for i, (now, before, most) in enumerate(zip(half, half[:1] + half, itertools.accumulate(half, max))):
            if n == stock or doubt or digits[n] == most_digits or last == finest:
                blur[i] += now + before * (n == stock)
                creep[i] += most * (2 if n == stock else min(i + 1, 3 * math.sqrt((i + 1) * repeats)))  # a random walk, but an amount that comes back is wrong by as much each time
        # how many of its numbers have digits enough to show 32 bits, or -1 when one does not fit in 32
        told[n] = sum(2.0 ** (math.frexp(v)[1] - 25) > 0.5 * 10.0 ** d.normalize().as_tuple().exponent for v, d in zip(size, x)) if all(
            abs(short - v) <= 0.5001 * 10.0 ** end for short, v, end in zip(array.array("f", size), size, ends[n])) else -1
    # in the millions 32 bits go in large steps: equal changes within a row leave the stock (the last column) few digits, and jumps that share a factor
    jumps = [int(b - a) for a, b in zip(size, size[1:])]
    steps = max(size) > 1e6 and array.array("f", size).tolist() == size and sum(a and b and math.gcd(a, b) > 2 for a, b in zip(jumps, jumps[1:])) > len(jumps) / 2
    # seven digits show nothing, but where a large number and a small one both have seven, C# may have written them
    seven = (steps or digits[stock] == 7) and len({d.as_tuple().exponent for x in cells.values() for d in x if len(d.as_tuple().digits) == 7}) > 1
    return blur, creep, 2e-4 * (bits32 and told[stock] >= 0 and (doubt or seven or steps and min(told.values()) < 0 or sum(max(0, k) for k in told.values()) > 9))


def explained(hazy):
    """In words what few digits or 32-bit numbers explain in the ledgers, and whether it is so much that a leak could hide behind it."""
    much = any(share > 0.01 for share, _ in hazy.values())
    text = "; ".join(f"{n} is off by up to {short(most, 2)} ({short(100 * share, 2)}% of the largest number in its ledger)" for n, (share, most) in hazy.items())
    return much, text and text + (f". Few digits or 32-bit numbers explain that, and so would a small leak: {CURE}" if much
                                  else ", which few digits or 32-bit numbers explain")


def read_csv(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            head, *rows = [[c.strip() for c in r] for r in csv.reader(f, skipinitialspace=True) if r] or [[]]
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise Bad(f"cannot read the trace: {e}")
    for i in [i for i, r in enumerate(rows) if len(r) > len(head)]:
        raise Bad(f"trace row {i + 1} has more values than the header has names. A decimal comma does that: write 1.5, not 1,5")
    return [dict(itertools.zip_longest(head, r, fillvalue="")) for r in rows]


def cells(row):
    """The numbers in a trace row. NaN and infinity are read as each language writes them."""
    return {k: float(v) for k, v in row.items() if re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?|[-+]?(nan|inf|infinity)", (v or "").strip(), re.I)}


def breaks(rows, rule, settings):
    """The first row that breaks a rule such as store >= 0, and the numbers behind it.
    Dust is measured by the largest number so far in its columns, or by up to 1 in the others: see `evaluate`."""
    named, size, rest = set(names_in(rule)), 0.0, 0.0
    for i, r in enumerate(rows):
        x, columns = cells(r), named & set(r)
        size = max([size, *(abs(v) for k, v in x.items() if k in named and math.isfinite(v))])
        rest = max([rest, *(min(1.0, abs(v)) for k, v in x.items() if k not in named and k != list(r)[0] and math.isfinite(v))])
        if not columns:
            raise Bad(f"\"{rule}\" names no column of the trace; it has {list(r)}")
        for k in columns - set(x):
            raise Bad(f"trace row {i + 1} has '{r[k]}' under '{k}', which is not a number")
        if not all(math.isfinite(x[k]) for k in columns) or not evaluate(rule, {**settings, **x}, size, rest):
            return i, {k: v for k, v in sorted({**settings, **x}.items()) if k in named}
    return None


def differs(old, new, spec, m=1):
    """How two verdicts differ, their runs paired by seed, in a check that makes m such comparisons: what turns the conclusion, what else
    moved, what turns it but may be luck, and which options have come so near to the best that it may lead by a step error alone. A change
    below the tolerance is none, unless another option takes the lead. Last, for the mean that luck hides most: the change that would not
    show as a share of it and as a number, and whether that is five times the tolerance."""
    turned, moved, maybe, near, need, k, top = [], [], [], [], spec.get("need", 0.95), len(old["_vals"]), old["best"]
    miss, pair, hidden = LUCK / (m * (k * (2 if old["_held"] else 1) + k - 1)), 0.05 / max(1, k * (k - 1)), (0.0, 0.0, False)
    size = {a: max(abs(st.mean(x)), abs(st.mean(new["_vals"][a]))) for a, x in old["_vals"].items()}
    room = {a: max(spec.get("tol", 0.05) * x, spec.get("tol_abs", 0), DUST) for a, x in size.items()}
    for a, x in old["_held"].items():
        y = new["_held"][a]
        d, _, _ = lead(x, y, miss)
        p, q = st.mean(x), st.mean(y)
        turns, text = (p >= need) != (q >= need), f"{label(a)}claim holds in {p:.0%} of runs, then {q:.0%}"
        if abs(p - q) > max(luck(d, miss), 0 if turns else 0.05):
            (turned if turns else moved).append(text)
        elif turns and a == top and any(not low <= need <= high for low, high in (span(p, len(x), 0.05 / m), span(q, len(x), 0.05 / m))):
            maybe.append(f"{text}, and {down(need)} are needed: that may be luck, so use more seeds")
    for b in [b for b in new["_pool"] if b != top]:
        if top not in new["_pool"]:
            near.append(b)
            continue
        was, x, s = lead(old["_score"][top], old["_score"][b], pair)
        now, y, t = lead(new["_score"][top], new["_score"][b], pair)
        if b not in old["_pool"]:  # it missed the claim, and now that it holds more often it may meet it
            near += [b] * (t <= 0 and sum(new["_held"][b]) > sum(old["_held"][b]))
            continue
        melts, d = s > 0 and y < x / 2, [i - j for i, j in zip(was, now)]
        least = 0.05 if new["judged_by"] == "holds" else max(room[top], room[b])
        if s * t < 0 or abs(x - y) > max(luck(d, miss), least) and (s != t or melts):
            (turned if s != t else moved).append(f"best goes from {top} to {b}" if t < 0 else f"the lead of {top} over {b} goes from " + (f"{x:.0%} to {y:.0%} of the runs" if new["judged_by"] == "holds" else f"{short(x)} to {short(y)}"))
        elif melts:
            near.append(b)
    for a, x in old["_vals"].items():
        y = new["_vals"][a]
        d, move, _ = lead(x, y, miss)
        chance = luck(d, miss)
        shows = max(room[a], chance)
        far, close, ends = apart(x), apart(y), [v["arms"][a][k] for v in (old, new) for k in ("p10", "p90")]
        d, wider, _ = lead(far, close, miss)
        if abs(move) > shows:
            moved.append(f"{label(a)}mean goes from {short(st.mean(x))} to {short(st.mean(y))}")
        elif abs(wider) > max(luck(d, miss), spec.get("tol", 0.05) * max(st.mean(far), st.mean(close))) and max(abs(ends[0] - ends[2]), abs(ends[1] - ends[3])) > room[a]:
            moved.append("{}most runs lie between {} and {}, then between {} and {}".format(label(a), *map(short, ends)))
        if size[a]:
            hidden = max(hidden, (shows / size[a], shows, chance > 5 * room[a]))
    return turned, moved, maybe, near, hidden


def apart(v):
    """How far each run lies from the middle one: a run, for half way between 0 and 100 every run would be 50 away and luck nothing."""
    middle = st.median_low(v)
    return [abs(x - middle) for x in v]


def short(x, digits=4):
    """The digits that count, and no exponent below ten million: 1.3e+02 is 130."""
    text = f"{x:.{digits}g}"
    return f"{float(text):.0f}" if "e+" in text and abs(x) < 1e7 else text


def changes(x, y):
    """The numbers in which the runs y differ from the runs x."""
    return sorted({k for a in y for p, q in zip(x[a], y[a]) for k in {*p, *q} if p.get(k) != q.get(k)})


def telling(moved, m, spec, runs):
    """The numbers that show whether a model uses its options: what luck or a smaller step has `moved`, the yes or no of a claim or, without
    a claim, the metric. A price shows nothing: a model that ignores the option prints it too."""
    claim = names_in(spec.get("holds"))
    asked = {k: {r[0].get(k) for r in runs} for k in claim or [spec["metric"]] if k in runs[0][0] and k not in m.settings}
    if not moved and (m.fixed or len(runs[0]) == 1):
        return set()
    return moved | {k for k, v in asked.items() if not claim or len(v) == 1 or v <= {0, 1}}


def added_up(ends):
    """Does a smaller step change a number, (before, after) for each option, like a price added up day by day, if the run ends a step later:
    by the same share, as far as its digits show? What is free shows no share, and what all agree on is no price."""
    unit = 10.0 ** min(decimal.Decimal(f"{x:.11g}").as_tuple().exponent for e in ends for x in e)
    shares = [(q / p, unit / abs(p)) if p else (1 + q, 0) for p, q in ends if p or q]
    same = max(s - blur for s, blur in shares) <= min(s + blur for s, blur in shares)
    return same and len({*ends}) > 1 and (len(shares) == len(ends) or abs(shares[0][0] - 1) < 0.01)


def but_for(names):
    return f" but for {', '.join(sorted(names))}, which luck never changes" if names else ""


def unmoved(names, what, spec):
    """A note for a check that passes although no number the answer rests on ever changed."""
    asked = {spec["metric"], *names_in(spec.get("holds"))}
    return "" if asked & set(names) else f"{spec['metric']} is the same {what}" + (f" (what changes: {', '.join(names)})" if names else "")


def judged(fault, good, idle, tries):
    """The result of a check that changes a setting. `idle` holds the tries that changed no output, each with the author's reason or None.
    When they are all there is, nothing was tested."""
    blind = [name for name, why in idle if not why]
    dull = f"with {', '.join(blind)} {IDLE}" if blind else ""
    if fault or len(blind) == tries:
        return {"pass": False if fault else None, "says": fault or "tested nothing: " + dull}
    return {"pass": True, "says": good + "".join(f"; {name} changes nothing, says the model's author: {why}" for name, why in idle if why) + (dull and "; but " + dull)}


def sizes(step):
    """The step sizes to try: halved twice, or doubled when it counts steps. A whole number goes to numbers that divide it, because
    what happens every 7 days is missed by steps of 3 days. A solver's error tolerance goes to a tenth and a hundredth."""
    v, tried = step["value"], [step["value"]]
    for k in (10, 100) if step.get("kind") == "tol" else (2, 4):
        x = v * k if step.get("kind") == "per" else v / k if not step.get("whole") else next((v // f for f in range(math.ceil(2 * v / tried[-1]), int(min(v, 10 ** 6)) + 1) if v % f == 0), 0)
        tried += [int(x) if float(x).is_integer() else x] * bool(x)
    return tried


def tried_further(m, runs, spec):
    """The verdict on these runs, once the best option has shown on further seeds that its claim holds. If it fails there, the next
    best gets its turn. Also what to say about these seeds, and why there were no more."""
    base, more, stuck, need = verdict(runs, spec), {}, "", spec.get("need", 0.95)
    first, n = spec.get("first_seed", 1), len(runs[base["best"]])
    while base["claim"][base["best"]]:
        a = base["best"]
        tried = n + len(more.get(a, []))
        lack = lacking(round(base["arms"][a]["holds"] * tried), tried, need, n, len(runs))
        if not lack:
            break
        try:  # all of them at once: every look between is one more chance to fail by luck
            more[a] = more.get(a, []) + m.many([a], range(first + tried, first + tried + lack))[a]
        except Bad as e:  # a seed may be a year of the past, and there are no more
            stuck = f"the claim of arm {a} may hold by luck, because it could not be tried on more seeds: {str(e).splitlines()[0]}"
            break
        base = verdict(runs, spec, more=more)
    counts = ", ".join(f"{len(rows)} more for arm {a}" for a, rows in more.items())
    return base, f", and {counts}, because what looks best may hold its claim by luck" if more else "", stuck


def run_checks(spec, folder):
    spec = declared(spec)
    m = Model(spec, folder)
    arms, first, n = spec.get("arms") or [None], spec.get("first_seed", 1), 30 if m.fixed else spec.get("seeds", 30)
    seeds, each = range(first, first + n), 2 if m.fixed else n
    others = [v for v in (spec.get("order") or {}).get("values", []) if v != m.base.get(spec["order"]["param"])]
    if spec.get("order") and not others:
        raise Bad(f"\"order\" needs another value than the one in \"params\", or there is nothing to compare; it is {json.dumps(spec['order'])[:120]}")
    traced = bool(spec.get("ledgers") or spec.get("always"))
    looks = len(spec.get("steps") or []) + len(others)  # the more verdicts are compared, the more often luck sets two apart
    single = len(arms) == 1 and not spec.get("holds")  # one option and no claim: the mean itself is the answer
    res, later = {}, {}  # options that come too near to the best at a smaller step or in another order, and where
    lucky = False  # does a trace change with the seed?
    one = m.alone(arms[0], seeds[0])
    varied = 1 + looks + len(spec.get("steps") or []) + traced
    total = len(arms) * (each * varied + 2) + sum(min(3, each) * len(e.get("arms", arms)) for e in spec.get("extremes") or []) + sum(each * (1 if "arm" in k else len(arms)) for k in spec.get("known") or [])
    choice = n >= 20 and len(arms) > 1 and spec.get("holds") and not m.fixed  # fewer than 20 seeds are a draft
    total += lacking(n, n, spec.get("need", 0.95), n, len(arms)) if choice else 0
    guess = total * one * (1.5 if spec.get("steps") else 1) / m.workers
    longer = ", longer if the claim of the best option is close to its limit" if choice else ""
    advice = "; use --seeds 6 while drafting, or speed the model up" if guess > 60 else ""
    print(f"about {total} runs at {one:.2g} s each, roughly {guess:.0f} s{longer}{advice}", file=sys.stderr, flush=True)
    base_runs = m.many(arms, seeds)
    base, further, stuck = tried_further(m, base_runs, spec) if choice else (verdict(base_runs, spec), "", "")

    def normal(runs, now, rule="", step=False):
        """Is this the output of the normal run again, with the settings `now`?"""
        pairs = [(m.base.get(k), v) for k, v in now.items()]
        return not any(a not in base_runs or differing(base_runs[a], rows, pairs, spec, rule, m.settings, step) for a, rows in runs.items())

    echoes, stepped = set(), set()  # numbers that repeat the step in another unit, or change with it

    def only_yes_or_no():
        """Do the normal runs print nothing but yes or no, as 0 and 1 or 0 and 100? Then all of them often agree by chance, which
        says nothing about a setting. A number that nothing asks for does not count when it repeats one."""
        asked = {spec["metric"], *names_in(spec.get("holds"))} - m.settings
        return {v for a, rows in base_runs.items() for s, row in zip(seeds, rows) for k, v in row.items()
                if k in asked or k not in echoes and v not in map(printed, (a, s, *m.base.values()))} <= {0, 1, 100}

    again = m.many(arms, seeds[:2])
    off = changes(base_runs, again)
    res["repeat"] = {"pass": not off, "says": f"the same seed gives different results for {', '.join(off)}: look for an unseeded generator, set or dict order, the clock, or a file that runs at the same time share (\"workers\": 1)" if off else "same seed, same result"}

    def unseen(hidden, where):
        """What comparisons that found nothing may have missed, and whether they could tell at all (None if not)."""
        share, size, wide = hidden
        if not (single and wide):
            return "" if share < 0.0501 else f"a change in a mean below {short(size, 2) if share >= 1 else format(share, '.0%')} would not show" if size < math.inf else "even a doubled mean would not show", True
        more = 1.3 * n * (share / 5 / max(spec.get("tol", 0.05), spec.get("tol_abs", 0) * share / size, DUST)) ** 2 if n > 1 else 20
        more = f"Use more seeds, about {math.ceil(more / 10) * 10}, or set" if more < 1000 else "Set"
        return f"runs differ so much that {spec['metric']} could be {short(size, 2)} ({share:.0%}) off {where} without a sign of it. {more} \"tol_abs\" to the change that matters", None

    settled = base
    if spec.get("steps"):
        parts, ok, sure, mute, notes, blur = [], True, False, False, [], (0, 0, False)
        for s in spec["steps"]:
            name, levels, idle, felt = s["param"], [(s["value"], base)], True, set()
            for v in sizes(s)[1:]:
                last = verdict(m.many(arms, seeds, {name: v}), spec, base)
                levels.append((v, last))
                idle &= normal(last["_rows"], {name: v}, step=True)
                felt.update(changes(base_runs, last["_rows"]))
            if len(levels) < 2:
                raise Bad(f"step '{name}' = {s['value']} cannot go to a smaller whole number: none from 2 to a million divides it")
            for k in felt:
                ends = [(x[0].get(k, 0), last["_rows"][a][0].get(k, 0)) for a, x in base_runs.items()]
                if idle:
                    echoes.add(k)
                elif not all(math.isclose(*e, rel_tol=1e-9) for e in ends) and (m.fixed and k in names_in(spec.get("holds")) or not added_up(ends)):
                    stepped.add(k)  # beyond dust, and not like a price
            turned, moved, maybe, near, hidden = differs(base, last, spec, looks)
            why, still = turned + moved + maybe, any(differs(levels[-2][1], last, spec, looks)[:3])
            odd = [] if why or len(levels) < 3 else sum(differs(base, levels[1][1], spec, 10 * looks)[:2], [])  # for a tenth of the luck
            if odd:  # the last size agrees with the first and the middle one does not
                why = [f"at {short(levels[1][0])} only: " + ", ".join(odd) + "; look for an event that some step sizes miss"]
            elif why and still:
                why[-1] += " (still moving at the smallest step)"
            if idle and s.get("same_ok"):
                notes.append(f"{name} changes nothing, says the model's author: {s['same_ok']}")
            elif idle and only_yes_or_no():
                mute = True
                notes.append(f"{name} {short(s['value'])} to {short(v)}: {BARE}{IDLE}")
            elif idle:
                ok, sure, why = False, True, [IDLE.replace("output", "output apart from " + ", ".join(sorted(felt))) if felt else IDLE]
            elif why:
                ok, sure, settled = False, sure or bool(turned + moved + odd), settled if odd else last
            else:
                later, blur = {**dict.fromkeys(near, f"at {name} {short(v)}"), **later}, max(blur, hidden)
                notes += [unmoved(sorted(felt), f"at every {name}", spec), "a short event, such as a dose, may be stepped over at every size: test its total under \"known\"" * (s.get("kind") == "tol")]
            parts.append({"param": name, "tried": [v for v, _ in levels], "changed": why, "settled": not still, "at": [public(l) for _, l in levels]})
        note, told = unseen(blur, "at a smaller step")
        told = None if mute else told
        res["step"] = {"pass": ok and told, "says": joined("smaller steps give the same conclusion" if told else "", *dict.fromkeys(notes), note) if ok else
                       ("UNRELIABLE" if sure else "CANNOT TELL") + " at this step: " + "; ".join(f"{p['param']} {short(p['tried'][0])} to {short(p['tried'][-1])}: " + ", ".join(p["changed"]) for p in parts if p["changed"]), "steps": parts}

    if traced:
        if not spec.get("trace_args"):
            raise Bad("\"ledgers\" and \"always\" need \"trace_args\", for example [\"--trace\", \"{trace}\"]")
        leaks, broken, lines, compared, moved, firsts, hazy, books = [], [], 0, set(), set(), {}, {}, spec.get("ledgers", [])
        with tempfile.TemporaryDirectory() as tmp:
            jobs = [(a, s, os.path.join(tmp, f"{i}.csv")) for i, (a, s) in enumerate((a, s) for a in arms for s in seeds[:each])]
            with ThreadPoolExecutor(m.workers) as ex:
                got = list(ex.map(lambda j: m.run(j[0], j[1], trace=j[2]), jobs))
            for (a, s, path), now in zip(jobs, got):
                was = base_runs[a][s - first]
                off = [k for k in was if k in now and not math.isclose(was[k], now[k], rel_tol=1e-9, abs_tol=1e-12)]
                if off and res["repeat"]["pass"]:
                    res["repeat"] = {"pass": False, "says": f"{label(a)}seed {s} gives {off[0]} {was[off[0]]:.10g}, but {now[off[0]]:.10g} when it writes the trace: the rows checked belong to another simulation"}
                rows = read_csv(path)
                lines += len(rows)
                one = firsts.setdefault(a, rows)
                lucky = lucky or m.moved or len(one) != len(rows) or differing(one, rows, [(str(first), str(s))], spec)
                for led in books:
                    if len(rows) <= ("start" not in led):  # one run without events is fine, not all of them
                        continue
                    compared.add(led["stock"])
                    bad = balance(rows, led, hazy)
                    if bad or len({r[led["stock"]] for r in rows}) > 1 or any(float(r[c] or 0) for r in rows for c in led.get("in", []) + led.get("out", [])):
                        moved.add(led["stock"])
                    if bad:
                        leaks.append({"arm": a, "seed": s, "stock": led["stock"], "first": bad[0], "rows": len(bad), "total": float(f"{sum(b['gap'] for b in bad):.6g}")})
                given = {k: float(v) for k, v in {**m.base, "arm": a}.items() if isinstance(v, (int, float))}
                for rule in spec.get("always", []):
                    hit = breaks(rows, rule, given)
                    if hit:
                        broken.append({"arm": a, "seed": s, "rule": rule, "row": hit[0] + 1, "values": hit[1]})
        if not lines or {x["stock"] for x in books} - compared:
            raise Bad(f"the traces hold nothing to compare ({lines} rows in {len(jobs)} runs): write one row a step, and give each ledger its \"start\"")
        still = "; ".join(f"{x['stock']} never moves in any run, so its balance was not tested" for x in books if x["stock"] not in moved)
        if books and not moved:
            res["ledger"] = {"pass": None, "says": "tested nothing: " + still}
        elif books:
            much, note = explained(hazy)
            good = [f"every total balances at every row ({len(jobs)} runs traced, {lines} rows)", *(f"{x['stock']} row 1 not checked, no \"start\"" for x in books if "start" not in x), still, note]
            res["ledger"] = {"pass": False if leaks else None if much else True, "says": joined(*good) if not leaks and not much else "cannot tell whether every total balances: " + note if not leaks else "LEAK: " + "; ".join(
                f"{label(l['arm'])}seed {l['seed']}: {l['stock']} is off by {l['first']['gap']:+g} first at row {l['first']['row']} ({', '.join(f'{k} {v}' for k, v in l['first'].items() if k not in ('row', 'gap'))}), {l['rows']} row(s), {l['total']:+g} in all" for l in leaks[:6]), "leaks": leaks}
        if spec.get("always"):
            res["always"] = {"pass": not broken, "says": "row rules hold" if not broken else "; ".join(f"{label(b['arm'])}\"{b['rule']}\" breaks at row {b['row']} (seed {b['seed']}): " + ", ".join(f"{k} {v:.6g}" for k, v in b["values"].items()) for b in broken[:6])}

    if spec.get("extremes"):
        fails, idle = [], []
        for e in spec["extremes"]:
            runs = m.many(e.get("arms", arms), seeds[:3], e["set"], ([], [e["expect"]]))
            if normal(runs, e["set"], e["expect"]):
                idle.append((str(e["set"]), e.get("same_ok")))
            for a, rows in runs.items():
                fails += [f"{label(a)}{e['set']} should give {e['expect']}, got {r}" for r in rows if not evaluate(e["expect"], r)][:1]
        res["extremes"] = judged("; ".join(fails), f"{len(spec['extremes'])} extreme cases behave", idle, len(spec["extremes"]))

    if spec.get("order"):
        o, why, note, idle, sure, blur = spec["order"], [], [], [], False, (0, 0, False)
        for v in others:
            other = verdict(m.many(arms, seeds, {o["param"]: v}), spec, base)
            if normal(other["_rows"], {o["param"]: v}):
                idle.append((f"{o['param']}={v}", o.get("same_ok")))
                continue
            turned, moved, maybe, near, hidden = differs(base, other, spec, looks)
            hard = turned + moved * single
            why += [f"{o['param']}={v}: {w}" for w in hard + maybe]
            note += [f"{o['param']}={v}: {w}" for w in moved * (not single)]
            sure |= bool(hard)
            if not hard + maybe:
                later, blur = {**dict.fromkeys(near, f"with {o['param']}={v}"), **later}, max(blur, hidden)
        moves = "; numbers do move, so list the order as an assumption: " + "; ".join(note) if note else ""
        fault = ("the order agents act in changes the conclusion: " if sure else "CANNOT TELL whether the order agents act in matters: ") + "; ".join(why) + moves if why else ""
        note, told = unseen(blur, "in another order")
        res["order"] = judged(fault, "the conclusion holds in every order" + moves, idle, len(others)) if fault or told else {"pass": None, "says": note}

    if spec.get("known"):
        fails, dim, good = [], [], []
        for k in spec["known"]:
            want = known_value(k["answer"], k["args"]) if "answer" in k else k["value"]
            for a, rows in m.many([k["arm"]] if "arm" in k else arms, seeds, k.get("set"), ([k["metric"]], [])).items():
                v = [r[k["metric"]] for r in rows]
                se = st.stdev(v) / math.sqrt(len(v)) if len(v) > 1 else 0
                own = max(k.get("tol", 0.01) * abs(want), k.get("tol_abs", 0), DUST * abs(want or 1))
                off, noisy = abs(st.mean(v) - want) > max(4 * se, own), want and 4 * se > max(own, 0.25 * abs(want))
                line = f"{label(a)}{k['metric']} {st.mean(v):.5g} against {want:.5g} ({k.get('answer', k.get('source', 'given'))}), allowed {max(4 * se, own):.2g}"
                (fails if off else dim if noisy else good).append(line + ("; too noisy to test, use longer runs or more seeds" if noisy and not off else ""))
        hint = "; if an answer is for one option only, name it with \"arm\"" if fails and good and len(arms) > 1 else ""
        res["known"] = {"pass": False if fails else None if dim else True, "says": "; ".join(fails or dim or good) + hint}

    draft = "" if n >= 20 else "a draft, use 20 or more for an answer"
    if m.fixed:
        res["seeds"] = {"pass": True, "says": f"two runs agree; there is no randomness, says the model's author: {spec['seeds']}"}
    elif n > 1 and not (m.moved or lucky):
        rare = only_yes_or_no()
        says = (BARE if rare else "") + "every seed gives exactly the same output. Either {seed} never "
        says += "reaches the generator, or luck changes no number that is printed: then print one that it does change. " + STILL
        res["seeds"] = {"pass": None if rare and not draft else False, "says": joined(says, draft)}
    else:
        same = unmoved(sorted(m.moved), "with every seed", spec) if n > 1 else ""
        notes = [f"{n} seeds per arm{further}", stuck, draft, same]
        res["seeds"] = {"pass": None if stuck else not draft, "says": joined(*notes)}

    base["caught_up"] = {a: where for a, where in later.items() if a not in base["ties"]}
    base["ties"] += base["caught_up"]
    base["twins"], base["shifted"], names = {}, {}, set()
    show = telling(m.real | stepped, m, spec, [*base_runs.values()])
    for (a, x), (b, y) in itertools.combinations(base_runs.items(), 2):
        felt = differing(x, y, [(a, b)], spec)
        told = felt & (show or felt)
        gap = lambda k: {short(q.get(k, 0) - p.get(k, 0), 6) for p, q in zip(x, y)}
        if not told:
            base["twins"].setdefault(b, a)
            names |= felt
        elif all(len(gap(k)) == 1 < len({p.get(k) for p in x}) for k in told):  # luck moves both, but never the gap
            base["shifted"].setdefault(b, (a, ", ".join(sorted(told))))
    base["twins_differ_in"] = sorted(names)
    return m, base, settled, res


# ---------- the trust file ----------

def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def share(x):
    return number(x) and 0 <= x < 1


def reason(x):
    return isinstance(x, str) and any(c.isalpha() for c in x)


RULES = [  # keys, what their value must be, and that in words
    ("run", lambda v: isinstance(v, (str, list)) and v, "is a command, or a list of its words"),
    ("better", lambda v: v in ("higher", "lower"), "is \"higher\" or \"lower\""),
    ("trace_args assumptions files", lambda v: isinstance(v, list), "is a list"),
    ("params", lambda v: isinstance(v, dict), "is an object of names and values"),
    ("metric holds", lambda v: isinstance(v, str), "is text"),
    ("tol", share, "is a share below 1: 5% is 0.05"),
    ("tol_abs", number, "is a number"),
    ("timeout", lambda v: number(v) and 0 < v <= 10 ** 6, "is a number of seconds above 0, a million at most"),
    ("first_seed", lambda v: type(v) is int, "is a whole number"),
    ("workers", lambda v: type(v) is int and 1 <= v <= 256, "is a whole number from 1 to 256: how many runs go at the same time"),
    ("seeds", lambda v: reason(v) or type(v) is int and 1 <= v <= 10 ** 5, "is a whole number, 1 or more and 100,000 at most, or the reason in words why the model has no randomness"),
    ("need", lambda v: number(v) and 0 < v <= 1, "is a number above 0 and at most 1: the share of the runs"),
    ("arms", lambda v: isinstance(v, list) and all(isinstance(x, str) or number(x) for x in v) and len(set(map(str, v))) == len(v), "is a list of names or numbers, each one different"),
    ("always", lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v), "is a list of rules such as \"store >= 0\""),
    ("steps", lambda v: all(number(x["value"]) and x["value"] > 0 and x.get("kind", "per") in ("per", "tol") and reason(x.get("same_ok", "none")) for x in v),
     "has a \"value\" above 0; its \"kind\" is \"per\", \"tol\" or left out, its \"same_ok\" a reason in words"),
    ("order", lambda v: isinstance(v["values"], list) and reason(v.get("same_ok", "none")), "has a list of \"values\"; its \"same_ok\" is a reason in words"),
    ("ledgers", lambda v: all(isinstance(x.get(k, []), list) for x in v for k in ("in", "out")) and all(number(x.get(k, 0)) for x in v for k in ("start", "tol_abs")) and all(share(x.get("tol", 0)) for x in v),
     "has lists of columns under \"in\" and \"out\", a number under \"start\" and \"tol_abs\", and under \"tol\" a share below 1: 5% is 0.05"),
    ("extremes", lambda v: all(isinstance(x["set"], dict) and x["set"] and isinstance(x["expect"], str) and isinstance(x.get("arms", []), list) and reason(x.get("same_ok", "none")) for x in v),
     "has an object under \"set\" that says what to change, and a rule under \"expect\"; its \"arms\" is a list, its \"same_ok\" a reason in words"),
    ("known", lambda v: all(isinstance(x.get("set", {}), dict) and share(x.get("tol", 0)) and (number(x.get("value")) or "answer" in x and "args" in x) for x in v),
     "has a number under \"value\", or an \"answer\" with its \"args\"; \"set\" is an object, \"tol\" a share below 1: 5% is 0.05"),
]


def load_spec(path, seeds=None):
    p = pathlib.Path(path)
    try:
        spec = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise Bad(f"cannot read {path}: {e}")
    if not isinstance(spec, dict):
        raise Bad(f"{p.name} must hold one JSON object")
    spec = {k: v for k, v in spec.items() if v is not None}  # null is the same as leaving it out
    for need in [k for k in ("question", "run", "metric") if k not in spec]:
        raise Bad(f"{p.name} needs \"{need}\"")
    known = {"question", *" ".join(keys for keys, _, _ in RULES).split()}
    odd = [k for k in spec if k not in known and not k.startswith("_")]
    if odd:
        raise Bad(f"{p.name} has unknown keys {odd}; known keys are {sorted(known)}")
    if seeds is not None and not isinstance(spec.get("seeds"), str):
        spec["seeds"] = seeds
    for key in [k for k in SKIPPABLE if isinstance(spec.get(k), str) and not reason(spec[k])]:
        raise Bad(f"\"{key}\" is {json.dumps(spec[key])}: say in words why the check does not apply, or leave it out")
    for key, shape in SHAPES.items():
        v, (needs, may) = spec.get(key), map(str.split, shape)
        if not v or isinstance(v, str):
            continue
        entries, what = ([v], "an object") if key == "order" else (v, "a list of objects, each")
        if not isinstance(entries, list) or not all(isinstance(x, dict) and all(n in x for n in needs) for x in entries):
            raise Bad(f"\"{key}\" is {what} with " + " and ".join(f"\"{n}\"" for n in needs) + f", or a reason in words why the check does not apply; it is {json.dumps(v)[:120]}")
        odd = sorted({n for x in entries for n in x if n not in needs + may and not n.startswith("_")})
        if odd:
            raise Bad(f"\"{key}\" has unknown keys {odd}; it takes {needs + may}")
    for keys, ok, rule in RULES:
        for key in keys.split():
            waived = key in SKIPPABLE and (not spec.get(key) or isinstance(spec[key], str))
            if key in spec and not waived and not ok(spec[key]):
                raise Bad(f"\"{key}\" {rule}; it is {json.dumps(spec[key])[:120]}")
    if "{seed}" not in str(spec["run"]) and not isinstance(spec.get("seeds"), str):
        raise Bad("\"run\" has no {seed}: make the seed settable first. " + STILL)
    if isinstance(spec.get("always"), str) and is_rule(spec["always"]):
        raise Bad(f"\"always\" is a list of rules: [\"{spec['always']}\"]. A plain string means the check does not apply")
    return spec, p.resolve().parent


def declared(spec):
    """The trust file without the checks that its author waives."""
    return {k: v for k, v in spec.items() if not (k in SKIPPABLE and isinstance(v, str))}


# ---------- commands ----------

def about(s):
    """The mean with its 95% interval."""
    return short(s["mean"]) + (f" ± {short(s['half95'], 2)}" if s["sd"] else "")


def down(share):
    """A share of the runs in percent, never rounded up: 94.98% is not the 95% that are needed."""
    return f"{math.floor(1000 * share + 1e-6) / 10:g}%"


def say(v, spec):
    out, side, tenth = [], *(("above", "p90") if spec.get("better") == "lower" else ("below", "p10"))
    for a, s in v["arms"].items():
        t = f"{label(a)}{spec['metric']} {about(s)}"
        t += f" (95%), worst 10% at or {side} {short(s[tenth])}, range {short(s['min'])} to {short(s['max'])}" if s["sd"] else ""
        if "holds95" in s:
            often = f"{down(s['holds'])} of {s['claim_runs']}" if "claim_runs" in s else f"{s['holds']:.0%} of"
            t += f"; \"{spec['holds']}\" in {often} runs ({s['holds95'][0]:.0%} to {s['holds95'][1]:.0%}), needs {down(spec.get('need', 0.95))}"
        elif "holds" in s:
            t += f"; \"{spec['holds']}\" " + ("holds" if s["holds"] else "does not hold")
        out.append(t)
    return out


def yardstick(v, spec, first):
    """How the best option was judged, in words. A smaller step keeps the yardstick of the `first` one."""
    met = any(v["claim"].values())
    if v["judged_by"] == "metric":
        among = " among the options that meet the claim" if met else ", though no option met the claim here"
        return f"judged by {spec['metric']}" + (among if v["claim"] else "")
    if not first:
        return f"judged by how often the claim holds, then by {spec['metric']}"
    perhaps = any(s.get("holds95", [0, 0])[1] >= spec.get("need", 0.95) for s in v["arms"].values())
    none = "no option met the claim in these runs, but more seeds may show that one does;" if perhaps else "no option meets the claim, so"
    return f"{none} judged by how often it holds, then by {spec['metric']}"


def clear(out):
    """Remove the last report, or a run that is refused leaves its verdict standing."""
    old = [f for f in (out / "report.md", out / "report.json") if f.is_file()]
    for f in old:
        text = f.read_text(encoding="utf-8", errors="replace")
        if not any(text.startswith(f"# {w}\n") or f'"verdict": "{w}"' in text for w in VERDICTS):
            raise Bad(f"{f} is not a report of sw.py, so it stays as it is; put the report in another folder with --out")
    for f in old:
        f.unlink()


def cmd_check(a):
    out = pathlib.Path(a.out) if a.out else pathlib.Path(a.spec).resolve().parent
    if pathlib.Path(a.spec).is_file():
        clear(out)
    spec, folder = load_spec(a.spec, a.seeds)
    m, base, settled, res = run_checks(spec, folder)
    skipped = {c: WHY_SKIPPED[c] for c in CHECKS if c not in res}
    stated = {SKIPPABLE[k]: v for k, v in spec.items() if k in SKIPPABLE and isinstance(v, str)}
    skipped.update({c: f"does not apply, says the model's author: {v}" for c, v in stated.items()})
    sizes = res.get("step", {}).get("steps", [])
    void = [c for c in CHECKS if c in res and res[c]["pass"] is None]  # declared and run, but without an answer
    skipped.update({c: res.pop(c)["says"] for c in void})
    but = but_for(base["twins_differ_in"])
    twins = [f"- {b} gives exactly the same output as {a} in every run{but}: the model may ignore the difference, or print nothing that shows it"
             for b, a in base["twins"].items()]
    if len(twins) == len(base["arms"]) - 1 > 0:
        void.append("options")
        twins = []
        skipped["options"] = f"tested nothing: every option gives exactly the same output in every run{but}, so the option may not be wired into the "
        skipped["options"] += "model. If it is, print another number that it should change, such as the lowest stock"
    for by in dict.fromkeys(base["shifted"].values()):
        others = ", ".join(str(b) for b, x in base["shifted"].items() if x == by)
        twins.append(f"- {others} and {by[0]} differ in {by[1]} by the same amount in every run. A price or a starting stock does that; anything "
                     "else may not be wired into the model")
    small = dusty(base["arms"].values(), spec)
    if small:
        void.append("scale")
        skipped["scale"] = small
    failed = [c for c in CHECKS if c in res and not res[c]["pass"]]
    core = void + [c for c in ("step", "ledger") if c in skipped and c not in stated]
    word = VERDICTS[0 if failed else 1 if core else 2]
    hashes = {f: hashlib.sha256((folder / f).read_bytes()).hexdigest()[:16] for f in spec.get("files", []) if (folder / f).is_file()}
    rep = {"question": spec["question"], "verdict": word, "failed": failed, "checks": {c: res[c] for c in CHECKS if c in res}, "not_run": skipped,
           "result": public(base), "result_at_smaller_step": public(settled) if settled is not base else None, "assumptions": spec.get("assumptions", []),
           "runs": m.runs, "seeds": spec.get("seeds", 30), "files": hashes, "python": sys.version.split()[0]}
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    lines = [f"# {word}", "", f"Question: {spec['question']}", "", "| Check | Result | What it says |", "|---|---|---|"]
    lines += [f"| {c} | {'pass' if res[c]['pass'] else '**FAIL**'} | {res[c]['says']} |" for c in CHECKS if c in res]
    lines += [f"| {c} | {'cannot tell' if c in void else 'not run'} | {w} |" for c, w in skipped.items()]
    many = len(base["arms"]) > 1

    def block(title, v):
        doubt = {a: "if its claim holds" for a in v["ties"] if v["judged_by"] == "metric" and not v["claim"].get(a, True)}
        where = {**doubt, **v.get("caught_up", {})}
        lead = f"- Best: {v['best']}" + (", not separable from " + ", ".join(f"{a} ({where[a]})" if a in where else str(a) for a in v["ties"]) if v["ties"] else "")
        lead += f"; {yardstick(v, spec, v is base)}"
        return ["", f"## {title}", ""] + ([lead] if many else []) + [f"- {x}" for x in say(v, spec)]
    lines += block("Result as the model stands", base) + twins
    if settled is not base:
        lines += block("Result at the smaller step", settled)
    if sizes:
        names = [*(["Best"] if many else []), *(spec["metric"] if a is None else str(a) for a in base["arms"])]
        lines += ["", f"## {spec['metric']} at each step size", "", f"| Step | {' | '.join(names)} |", "|---" * (len(names) + 1) + "|"]

        def cell(x):
            if "holds95" in x:
                return f"{about(x)}, holds " + (f"{down(x['holds'])} of {x['claim_runs']} runs" if "claim_runs" in x else f"{x['holds']:.0%}")
            return about(x) + ("" if "holds" not in x else ", holds" if x["holds"] else ", does not hold")
        lines += [f"| {s['param']} {short(v)} | " + (f"{l['best']} | " if many else "") + " | ".join(map(cell, l["arms"].values())) + " |"
                  for s in sizes for v, l in zip(s["tried"], s["at"])]
    lines += ["", "## Assumptions", ""] + ([f"- {x}" for x in spec.get("assumptions", [])] or ["- none listed: add them to trust.json"])
    if m.nulls:
        lines += ["", "Printed as null, NaN or infinity where no check needed the number: " + ", ".join(f"{k} in {n} of {m.runs} runs" for k, n in m.nulls.items()) + "."]
    if m.settings:
        lines += ["", "Named in a rule but not printed by the model, so read from the settings: " + ", ".join(sorted(m.settings)) + "."]
    lines += ["", f"{m.runs} runs. Files: {hashes or 'not hashed; list them under files'}.", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"written: {out / 'report.md'} and report.json")
    return 1 if failed else 0


def cmd_ledger(a):
    led = {"stock": a.stock, "in": [x for x in a.inp.split(",") if x], "out": [x for x in a.out.split(",") if x], "tol": a.tol, **({} if a.start is None else {"start": a.start})}
    hazy = {}
    bad = balance(read_csv(a.trace), led, hazy)
    much, note = explained(hazy)
    print(json.dumps({"pass": False if bad else None if much else True, "stock": a.stock, "first": bad[0] if bad else None, "rows_off": len(bad),
                      "total_gap": float(f"{sum(b['gap'] for b in bad):.6g}"), "all": bad[:20],
                      "note": joined(note, "" if a.start is not None else "row 1 has nothing before it; pass --start to check it") or None}, indent=1))
    return 1 if bad else 0


def parsed(x):
    for kind in (int, float):
        with contextlib.suppress(ValueError):
            return kind(x)
    return x


def cmd_sweep(a):
    spec, folder = load_spec(a.spec, a.seeds)
    grid = {}
    for s in a.set:
        k, _, v = s.partition("=")
        if not v:
            raise Bad(f"--set {s}: write name=1,2,3")
        grid[k] = list(dict.fromkeys([*grid.get(k, []), *map(parsed, v.split(","))]))  # --set k=1 --set k=2 is --set k=1,2
    edge, end = a.largest or a.smallest, "largest" if a.largest else "smallest"
    if edge and (not spec.get("holds") or edge not in grid):
        raise Bad(f"--{end} needs \"holds\" in the spec and the same name under --set")
    text = [v for v in grid.get(edge, []) if isinstance(v, str)]
    if text:
        raise Bad(f"--{end} {edge} compares numbers, and '{text[0]}' is not one. Leave --{end} out to pick by {spec['metric']}")
    m = Model(declared(spec), folder)
    arm = a.arm if a.arm is not None else (spec.get("arms") or [None])[0]
    if arm is not None and "arm" not in grid:
        print(f"option {arm} only; --arm picks another, --set arm=... compares them")
    n, first = 2 if m.fixed else spec.get("seeds", 30), spec.get("first_seed", 1)
    rows, firsts, felt, sign = [], [], set(), -1 if spec.get("better") == "lower" else 1
    if math.prod(map(len, grid.values())) > 10 ** 5:
        raise Bad(f"--set asks for {math.prod(map(len, grid.values())):,} settings; try 100,000 at most")
    combos = [dict(zip(grid, c)) for c in itertools.product(*grid.values())]
    m.alone(arm, first, combos[0])
    for over in combos:
        runs = m.many([arm], range(first, first + n), over)[arm]
        rows.append((over, summary(runs, spec)))
        one = runs if len(rows) == 1 else one
        firsts.append(runs[:2])
        felt |= differing(one, runs, [(rows[0][0][k], v) for k, v in over.items()], spec)
    show = telling(m.real, m, spec, firsts)
    need, meets = spec.get("need", 0.95), lambda s: s.get("holds", 1) >= need
    order = sorted((x for x in rows if meets(x[1])), key=lambda x: ((x[0][edge] if a.largest else -x[0][edge]) if edge else 0, sign * x[1]["mean"]), reverse=True)
    pick, tried, ties, looked = None, [], [], len(order)
    more = lambda over, used: m.many([arm], range(first + 100000 + used, first + 100000 + used + 2 * n), over)[arm]  # on seeds this setting has not seen
    # Some of many settings hold by luck, so the more there are, the more runs the pick has to hold in.
    sure = lambda a, b: not lacking(a["holds"] * n + b["holds"] * b["n"], n + b["n"], need, n, len(rows))
    while order and not pick:  # five at a time; the best on fresh seeds wins, not the luckiest on the first ones
        few = [x for x in order if not edge or x[0][edge] == order[0][0][edge]][:5]
        order, got = [x for x in order if x not in few], {}
        for i, (over, s) in enumerate(few, len(tried)):
            got[i] = more(over, 0)
            tried.append({"set": over, "first": s, "fresh": summary(got[i], spec)})
        vals = {i: [sign * r[spec["metric"]] for r in got[i]] for i in got if meets(tried[i]["fresh"])}
        while vals and not pick:
            top = max(vals, key=lambda i: st.mean(vals[i]))
            ties = [i for i in vals if i != top and lead(vals[top], vals[i], 0.05 / len(vals) / (len(vals) - 1))[2] <= 0]
            t = tried[top]
            while "holds95" in t["fresh"] and meets(t["fresh"]) and not sure(t["first"], t["fresh"]):
                got[top] += more(t["set"], t["fresh"]["n"])
                t["fresh"] = summary(got[top], spec)
            pick = t if meets(t["fresh"]) else None
            vals.pop(top)
    out = {"question": spec["question"], "grid": [{"set": o, **{k: s[k] for k in ("mean", "sd", "p10", "min", "holds") if k in s}} for o, s in rows],
           "pick": pick, "not_separable_from": [tried[i]["set"] for i in ties], "tried_on_fresh_seeds": len(tried), "need": need if spec.get("holds") else None, "arm": None if "arm" in grid else arm, "runs": m.runs}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for o, s in rows:
        print(f"{o}  {spec['metric']} {short(s['mean'])} (sd {short(s['sd'], 2)}, worst {short(s['max' if sign < 0 else 'min'])})" + (f"  holds {s['holds']:.0%}" if "holds" in s else ""))
    notes = [dusty([s for _, s in rows], spec), "" if len(rows) == 1 or (show & felt if show else felt) else
             f"every setting gives exactly the same output{but_for(felt)}, so none of them may be wired into the model",
             "every seed gives exactly the same output, so {seed} may not reach the generator" if n > 1 and not m.fixed and not m.moved else ""]
    t = pick or max(tried or [{"set": o, "fresh": s} for o, s in rows], key=lambda x: x["fresh"].get("holds", 1))  # or what came nearest
    f, was = t["fresh"], tried[0] if tried else None
    held = lambda s, form: form.format(f"holds {down(s['holds'])} ({s['holds95'][0]:.0%} to {s['holds95'][1]:.0%})") if "holds95" in s else ""
    if pick:
        notes += [f"{was['set']} looked best first" + (f" ({short(was['first']['mean'])}) but gave {short(was['fresh']['mean'])}" if meets(was["fresh"])
                                                       else f", but the claim held in only {down(was['fresh']['holds'])} of the runs") +
                  f" on fresh seeds; {len(tried)} of {len(rows)} settings were tried on them" if was is not pick else "",
                  f"pick {t['set']}: " + ("" if m.fixed else f"on {f['n']} fresh seeds ") +
                  f"{spec['metric']} {about(f)}" + held(f, f", {{}}, needs {down(need)}"),
                  f"not separable from {', '.join(str(tried[i]['set']) + held(tried[i]['fresh'], ', which {}') for i in ties)} on these seeds" if ties else "",
                  f"{edge}={t['set'][edge]} is the {end} value tried, so the limit may lie beyond it" if edge and t["set"][edge] == (max if a.largest else min)(grid[edge]) else ""]
    else:
        notes += [f"no setting holds in {down(need)} of runs" +
                  (f": of {len(rows)} settings {looked} met the claim on the first {n} seeds, none of them on fresh ones" if tried else ""),
                  f"{t['set']} came nearest: it {held(f, '{}')}" + (", so more seeds may show that it is enough" if f["holds95"][1] >= need else "") if f["holds"] else ""]
    print("\n".join(filter(None, notes)))
    return 0 if pick else 1


def cmd_known(a):
    if not a.name:
        print("\n".join(f"{k:14} {d}" for k, (_, d) in KNOWN.items()))
        return 0
    try:
        args = {k: float(v) for k, v in (x.split("=") for x in a.args)}
    except ValueError:
        raise Bad(f"write each value as name=number; {a.name} takes {KNOWN[a.name][1] if a.name in KNOWN else '?'}")
    print(json.dumps({"answer": a.name, "value": known_value(a.name, args)}))
    return 0


def cmd_new(a):
    dst, files = pathlib.Path(a.dir), sorted(f for f in (pathlib.Path(__file__).resolve().parent.parent / "templates" / a.kind).iterdir() if f.is_file())
    clash = [f.name for f in files if (dst / f.name).exists()]
    if clash:
        raise Bad(f"{dst} already has {clash}; nothing written")
    dst.mkdir(parents=True, exist_ok=True)
    for f in files:
        (dst / f.name).write_bytes(f.read_bytes())
    print(f"wrote {', '.join(f.name for f in files)} in {dst}. Replace the rules in model.py, keep its trace columns true, then: sw.py check {dst / 'trust.json'}")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="verb", required=True)
    c = sub.add_parser("new"); c.add_argument("dir"); c.add_argument("--kind", choices=["agents", "flows", "events"], required=True)
    c = sub.add_parser("check"); c.add_argument("spec"); c.add_argument("--out"); c.add_argument("--seeds", type=int, help="override the number of seeds, for a quick draft")
    c = sub.add_parser("ledger"); c.add_argument("trace"); c.add_argument("--stock", required=True)
    c.add_argument("--in", dest="inp", default=""); c.add_argument("--out", default=""); c.add_argument("--start", type=float)
    c.add_argument("--tol", type=float, default=1e-6)
    c = sub.add_parser("sweep"); c.add_argument("spec"); c.add_argument("--set", action="append", required=True); c.add_argument("--arm")
    c.add_argument("--seeds", type=int); c.add_argument("--json")
    e = c.add_mutually_exclusive_group()
    for end in ("largest", "smallest"):
        e.add_argument("--" + end, metavar="PARAM", help=end + " value of PARAM that still holds")
    c = sub.add_parser("known"); c.add_argument("name", nargs="?"); c.add_argument("args", nargs="*")
    a = p.parse_args(argv)
    try:
        return {"new": cmd_new, "check": cmd_check, "ledger": cmd_ledger, "sweep": cmd_sweep, "known": cmd_known}[a.verb](a)
    except Bad as e:
        print(f"sw.py: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # exit 1 is kept for a failed check
        traceback.print_exc()
        print(f"sw.py: stopped by {type(e).__name__}: {e}. Look at the shape of the trust file first; if it is right, this is a fault in sw.py", file=sys.stderr)
        return 2


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.SIG_DFL)  # Ctrl+C is the end at once, and the runs end with sw.py
    sys.exit(main())
