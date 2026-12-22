#!/usr/bin/env python3
"""sw.py: can this simulation be trusted? Python 3.9+, standard library only.

  new DIR --kind agents|flows|events   one-file model plus a trust.json that passes
  check trust.json [--out DIR]         run every declared check, write report.json and report.md
  ledger TRACE.csv --stock S --in a,b --out c,d   first row where a total stops balancing
  sweep trust.json --set k=1,2,3 [--set ...] [--largest k | --smallest k]   grid over seeds, pick confirmed on fresh ones
  known [NAME k=v ...]                 analytic answers to test a model against

The model is any command, in any language, that prints a JSON object of numbers on its last JSON line.
The command starts in the folder of the trust file. Its program is looked for there, then on the PATH.
Exit codes: 0 all declared checks passed, 1 a check failed, 2 bad input or the model did not run.
"""
import argparse
import ast
import csv
import hashlib
import itertools
import json
import math
import operator
import os
import pathlib
import re
import shlex
import shutil
import signal
import statistics as st
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

WORKERS = max(2, min(24, (os.cpu_count() or 4) - 2))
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


SHAPES = {"steps": ("param", "value"), "ledgers": ("stock",), "extremes": ("set", "expect"), "known": ("metric",)}


class Bad(Exception):
    """Input the tool refuses (exit 2)."""


# ---------- expressions ----------

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.Not: operator.not_,
       ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
       ast.Eq: operator.eq, ast.NotEq: operator.ne}


def evaluate(text, names):
    """Arithmetic and comparisons over names; nothing else is allowed."""
    def go(n):
        if isinstance(n, ast.Expression):
            return go(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, bool)):
            return n.value
        if isinstance(n, ast.Name):
            if n.id not in names:
                raise Bad(f"'{n.id}' in \"{text}\" is not in the output; it has {sorted(names)}")
            return names[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.operand))
        if isinstance(n, ast.BoolOp):
            vals = [go(v) for v in n.values]
            return all(vals) if isinstance(n.op, ast.And) else any(vals)
        if isinstance(n, ast.Compare):
            left = go(n.left)
            for op, right in zip(n.ops, n.comparators):
                right = go(right)
                if type(op) not in OPS or not OPS[type(op)](left, right):
                    return False
                left = right
            return True
        raise Bad(f"\"{text}\": only numbers, names, + - * / % ** and comparisons")
    try:
        return go(ast.parse(text, mode="eval"))
    except SyntaxError:
        raise Bad(f"cannot read the expression \"{text}\"")
    except (ZeroDivisionError, OverflowError, ValueError) as e:
        raise Bad(f"\"{text}\" cannot be worked out: {e}")


def is_rule(text):
    """Does this read as a rule such as store >= 0, and not as a sentence?"""
    try:
        return any(isinstance(n, ast.Compare) and type(n.ops[0]) in OPS for n in ast.walk(ast.parse(text, mode="eval")))
    except (SyntaxError, ValueError):
        return False


def names_in(rule):
    return re.findall(r"[A-Za-z_]\w*", rule or "")


# ---------- known answers ----------

def erlang_c(lam, mu, c):
    if lam < 0 or mu <= 0 or c < 1:
        raise Bad("a queue needs lam >= 0, mu > 0 and c >= 1")
    a, c = lam / mu, int(c)
    if a >= c:
        raise Bad("the queue is not stable: arrivals reach or exceed capacity")
    top = a ** c / (math.factorial(c) * (1 - a / c))
    return top / (sum(a ** k / math.factorial(k) for k in range(c)) + top)


def sir_final(r0, s0=1.0):
    z = 1.0
    for _ in range(10000):
        z = 1 - s0 * math.exp(-r0 * z)
    return z


KNOWN = {
    "queue_wait": (lambda lam, mu, c=1: erlang_c(lam, mu, c) / (c * mu - lam), "mean wait in line, M/M/c: lam mu [c]"),
    "queue_length": (lambda lam, mu, c=1: lam * erlang_c(lam, mu, c) / (c * mu - lam), "mean number waiting, M/M/c: lam mu [c]"),
    "queue_busy": (lambda lam, mu, c=1: erlang_c(lam, mu, c) * 0 + lam / (c * mu), "share of time a server is busy: lam mu [c]"),
    "logistic": (lambda r, k, n0, t: k / (1 + (k - n0) / n0 * math.exp(-r * t)), "logistic growth at time t: r k n0 t"),
    "lotka_period": (lambda a, g: 2 * math.pi / math.sqrt(a * g), "predator-prey period for small swings: a (prey birth) g (predator death)"),
    "lotka_v": (lambda a, b, g, d, x, y: d * x - g * math.log(x) + b * y - a * math.log(y), "predator-prey constant of motion: a b g d x y"),
    "sir_final": (sir_final, "share infected by the end, counting those infected at the start: r0 [s0, the share susceptible at the start]"),
    "extinct": (lambda b, d, n0=1: 1.0 if b <= d else (d / b) ** n0, "chance a birth-death line dies out: b d [n0]"),
    "walk_var": (lambda n: float(n), "variance of a symmetric unit walk after n steps: n"),
}


def known_value(name, args):
    if name not in KNOWN:
        raise Bad(f"no known answer '{name}'; there are {', '.join(KNOWN)}")
    try:
        return KNOWN[name][0](**args)
    except TypeError:
        raise Bad(f"{name} takes {KNOWN[name][1]}")
    except (ZeroDivisionError, OverflowError, ValueError) as e:
        raise Bad(f"{name} cannot be worked out for {args}: {e}")


# ---------- running the model ----------

def words(command):
    """A command line as its words. On Windows a backslash separates folders, so it stays."""
    lex = shlex.shlex(command, posix=True)
    lex.whitespace_split, lex.commenters = True, ""
    if os.name == "nt":
        lex.escape = ""
    try:
        return list(lex)
    except ValueError as e:
        raise Bad(f"cannot read \"run\": {e}: {command}")


def program(name, folder):
    """What to start, seen from the trust file's folder. Left alone, Windows looks in the caller's folder and never finds a .cmd."""
    if name in ("python", "python3"):
        return sys.executable
    if os.name != "nt":
        return name
    here, ends = pathlib.Path(folder, name), (".exe", ".cmd", ".bat", ".com")
    for f in [here] if here.suffix.lower() in ends else [here.with_name(here.name + e) for e in ends]:
        if f.is_file():
            return str(f)
    found = shutil.which(name)
    if found and os.path.isabs(found):
        return found
    raise Bad(f"cannot start {name}: " + ("it is not a program; put its interpreter first, as in \"node model.mjs\"" if here.is_file() else f"it is not in {folder} and not on the PATH"))


def stop(pid):
    """Stop a model and everything it started: a child left alive would hold the pipe open, and sw.py with it."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
        return
    children = {}
    try:
        for line in subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True).stdout.splitlines():
            child, parent = map(int, line.split())
            children.setdefault(parent, []).append(child)
    except (OSError, ValueError):
        pass
    todo = [pid]
    while todo:
        one = todo.pop()
        todo += children.get(one, [])
        try:
            os.kill(one, signal.SIGKILL)
        except OSError:
            pass


def start(parts, folder, limit):
    """Run a command to its end, or stop all of it at the limit."""
    p = subprocess.Popen(parts, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace")
    try:
        out, err = p.communicate(timeout=limit)
    except BaseException:
        stop(p.pid)
        try:
            p.communicate(timeout=5)
        except (subprocess.TimeoutExpired, OSError, ValueError):
            pass
        raise
    return p.returncode, out, err


def declared(spec):
    """The spec without the checks its author waived in words."""
    return {k: v for k, v in spec.items() if not (k in SKIPPABLE and isinstance(v, str))}


class Model:
    def __init__(self, spec, folder):
        spec = declared(spec)
        self.spec, self.folder = spec, folder
        self.base = dict(spec.get("params", {}))
        self.wanted = {spec["metric"], *names_in(spec.get("holds"))}
        self.nulls, self.lock = Counter(), threading.Lock()
        for s in spec.get("steps") or []:
            if self.base.setdefault(s["param"], s["value"]) != s["value"]:
                raise Bad(f"step '{s['param']}' is {s['value']} under \"steps\" but {self.base[s['param']]} under \"params\"; leave it out of params")
        self.runs = 0

    def run(self, arm, seed, trace=None, over=None, needs=None):
        over = over or {}
        for name in ("seed", "trace"):
            if name in over:
                raise Bad(f"'{name}' is filled in for each run and cannot be varied; give the model's own setting another name in \"run\"")
        vals = {**self.base, **over, "seed": seed}
        if arm is not None and "arm" not in over:
            vals["arm"] = arm
        cmd = self.spec["run"]
        parts = words(cmd) if isinstance(cmd, str) else list(cmd)
        if trace:
            parts += self.spec.get("trace_args", [])
            vals["trace"] = trace
        used = set()

        def fill(m):
            if m.group(1) not in vals:
                raise Bad(f"{{{m.group(1)}}} in \"run\" has no value; add it to \"params\"")
            used.add(m.group(1))
            return str(vals[m.group(1)])
        parts = [re.sub(r"\{(\w+)\}", fill, p) for p in parts]
        for name in over:
            if name not in used:
                raise Bad(f"'{name}' is varied but \"run\" has no {{{name}}}, so it would change nothing")
        parts[0] = program(parts[0], self.folder)
        with self.lock:
            self.runs += 1
        try:
            code, stdout, stderr = start(parts, self.folder, self.spec.get("timeout", 120))
        except OSError as e:
            raise Bad(f"cannot start {parts[0]}: {e.strerror or e}. If it is a script, put its interpreter first, as in \"node model.mjs\"")
        except subprocess.TimeoutExpired:
            raise Bad(f"the model ran past {self.spec.get('timeout', 120)} s: {' '.join(parts)}")
        if code:
            raise Bad(f"the model stopped with exit code {code}: {' '.join(parts)}\n{stderr[-600:]}")
        for line in reversed(stdout.splitlines()):
            if line.strip().startswith("{"):
                try:
                    got = json.loads(line)
                except ValueError:
                    continue
                nums = {k: float(v) for k, v in got.items() if isinstance(v, (int, float, bool))}
                odd = [k for k, v in nums.items() if not math.isfinite(v)]
                if odd:
                    raise Bad(f"the model printed a value that is not a number for {odd}: {' '.join(parts)}")
                nulls = [k for k, v in got.items() if v is None]
                due = sorted(set(self.wanted if needs is None else needs) & set(nulls))
                if due:  # any other null may mean "none"
                    raise Bad(f"the model printed null for {due}, which is how JavaScript and others write NaN or infinity: {' '.join(parts)}")
                with self.lock:
                    self.nulls.update(nulls)
                for k, v in vals.items():  # inputs can be named in "holds" and "expect"
                    if k in used and k not in nums and k not in ("seed", "trace") and isinstance(v, (int, float)):
                        nums[k] = float(v)
                return nums
        raise Bad(f"no JSON line from: {' '.join(parts)}\n{stderr[-600:]}")

    def many(self, arms, seeds, over=None, needs=None):
        """`needs`: the values that must be numbers in these runs, if not the metric and what "holds" names."""
        jobs = [(a, s) for a in arms for s in seeds]
        with ThreadPoolExecutor(WORKERS) as ex:
            got = list(ex.map(lambda j: self.run(j[0], j[1], over=over, needs=needs), jobs))
        return {a: [g for (b, _), g in zip(jobs, got) if b == a] for a in arms}


T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 14: 2.14, 19: 2.09, 29: 2.05, 59: 2.00}


def t95(n):
    return next((v for k, v in reversed(sorted(T95.items())) if n - 1 >= k), 12.71) if n - 1 < 120 else 1.96


def values(rows, metric):
    out = []
    for r in rows:
        if metric not in r:
            raise Bad(f"metric '{metric}' is not in the output; it has {sorted(r)}")
        out.append(r[metric])
    return out


def summary(rows, spec):
    v = values(rows, spec["metric"])
    n, sd = len(v), st.stdev(v) if len(v) > 1 else 0.0
    s = sorted(v)
    out = {"n": n, "mean": st.mean(v), "sd": sd, "half95": t95(n) * sd / math.sqrt(n) if n > 1 else None,
           "min": s[0], "p10": s[int(0.1 * (n - 1))], "p90": s[-1 - int(0.1 * (n - 1))], "median": st.median(v), "max": s[-1]}
    if spec.get("holds"):
        ok = sum(bool(evaluate(spec["holds"], r)) for r in rows)
        p, z = ok / n, 1.96
        mid, w = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        out["holds"] = p
        out["holds95"] = [max(0.0, mid - w), min(1.0, mid + w)]
    return out


def verdict(runs, spec, by=None):
    """The conclusion the model supports: the leading arm with ties, and whether the claim holds.
    `by` keeps the yardstick (holds or metric) the same between verdicts that will be compared."""
    sums = {a: summary(r, spec) for a, r in runs.items()}
    sign = -1 if spec.get("better") == "lower" else 1
    if by is None:
        by = "holds" if spec.get("holds") and len({round(s["holds"], 9) for s in sums.values()}) > 1 else "metric"
    held = {a: [float(bool(evaluate(spec["holds"], r))) for r in rows] for a, rows in runs.items()} if spec.get("holds") else {}
    vals = {a: values(rows, spec["metric"]) for a, rows in runs.items()}
    scores = held if by == "holds" else {a: [sign * x for x in v] for a, v in vals.items()}
    top = max(scores, key=lambda a: st.mean(scores[a]))
    pairs = max(1, len(scores) * (len(scores) - 1))
    ties = []
    for a, v in scores.items():
        d = [x - y for x, y in zip(scores[top], v)]
        if a != top and st.mean(d) <= half_width(d, pairs):
            ties.append(a)
    need = spec.get("need", 0.95)
    claim = {a: s["holds"] >= need for a, s in sums.items()} if spec.get("holds") else {}
    return {"best": top, "ties": ties, "judged_by": by, "claim": claim, "arms": sums, "_vals": vals, "_held": held, "_rows": runs}


def half_width(d, looks=1):
    """Half of a 95% interval for a mean of paired differences, widened when many arms are compared."""
    n = len(d)
    if n < 2:
        return math.inf
    wide = st.NormalDist().inv_cdf(1 - 0.025 / looks) / st.NormalDist().inv_cdf(0.975)
    return t95(n) * wide * st.stdev(d) / math.sqrt(n)


def public(v):
    return v and {k: x for k, x in v.items() if not k.startswith("_")}


# ---------- checks ----------

def balance(rows, led):
    """Rows where the stock change differs from in minus out, plus a slow leak that only shows in the running total."""
    names = [led["stock"]] + led.get("in", []) + led.get("out", [])
    if not rows:
        raise Bad("the trace is empty")
    for n in names:
        if n not in rows[0]:
            raise Bad(f"trace has no column '{n}'; it has {list(rows[0])}")
    first_col = list(rows[0])[0]
    bad, prev, drift, slow = [], led.get("start"), 0.0, None
    written = rounding(rows, led)

    def entry(i, r, gap, **more):
        e = {"row": i + 1}
        if first_col not in ("row", "gap", "why"):
            e[first_col] = r[first_col]
        return {**e, "gap": round(gap, 6), **more}
    for i, r in enumerate(rows):
        try:
            x = {n: float(r[n] or 0) for n in names}
        except ValueError:
            raise Bad(f"trace row {i + 1} has a value that is not a number: {[r[n] for n in names]}")
        if not all(math.isfinite(v) for v in x.values()):
            bad.append(entry(i, r, 0.0, why="a value is nan or infinite"))
            break
        if prev is not None:
            gap = x[led["stock"]] - prev - sum(x[n] for n in led.get("in", [])) + sum(x[n] for n in led.get("out", []))
            size = max(1.0, abs(prev), *(abs(v) for v in x.values()))
            room = max(led.get("tol", 1e-6) * size, led.get("tol_abs", 0), written if written <= 1e-4 else 0)
            drift += gap
            if abs(gap) > room:
                bad.append(entry(i, r, gap))
            elif slow is None and not bad and abs(drift) > max(room * max(1.0, 0.1 * math.sqrt(i + 1)), min(written, room) * math.sqrt(i + 1)):
                slow = entry(i, r, drift, why="each row is within tolerance but the running total is not")
        prev = x[led["stock"]]
    return bad or ([slow] if slow else [])


def rounding(rows, led):
    """How far off a row can be only because the trace was written with few decimals."""
    room = 0.0
    for n in [led["stock"], led["stock"]] + led.get("in", []) + led.get("out", []):
        places = 0
        for r in rows:
            m = re.fullmatch(r"[-+]?\d+(?:\.(\d+))?(?:[eE]([-+]?\d+))?", r[n] or "")
            if m:
                places = max(places, len(m.group(1) or "") - int(m.group(2) or 0))
        room += 0.5 * 10 ** -places if places > 0 else 0
    return room


def read_csv(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise Bad(f"cannot read the trace: {e}")
    for i, r in enumerate(rows):
        if None in r:
            raise Bad(f"trace row {i + 1} has more values than the header has names. A decimal comma does that: write 1.5, not 1,5")
    return rows


def cells(row, rule, i):
    """The numbers in a trace row, and whether those the rule names are finite. NaN and infinity are read as each language writes them."""
    nums = {k: float(v) for k, v in row.items() if re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?|[-+]?(nan|inf|infinity)", v or "", re.I)}
    named = [k for k in names_in(rule) if k in row]
    for k in named:
        if k not in nums:
            raise Bad(f"trace row {i + 1} has '{row[k]}' under '{k}', which is not a number")
    return nums, all(math.isfinite(nums[k]) for k in named)


def differs(old, new, spec, means=True):
    """Reasons the conclusions of two verdicts differ. Runs are paired by seed; means=False ignores a mean that moved."""
    why = []
    if old["best"] not in [new["best"]] + new["ties"] or new["best"] not in [old["best"]] + old["ties"]:
        why.append(f"best goes from {old['best']} to {new['best']}")
    for a in old["_held"]:
        x, y = old["_held"][a], new["_held"][a]
        lost, won = sum(p > q for p, q in zip(x, y)), sum(p < q for p, q in zip(x, y))
        if abs(lost - won) > max(2 * math.sqrt(lost + won), 0.05 * len(x)):
            why.append(f"{label(a)}claim holds in {st.mean(x):.0%} of runs, then {st.mean(y):.0%}")
    for a in old["_vals"]:
        x, y = old["_vals"][a], new["_vals"][a]
        d = [p - q for p, q in zip(x, y)]
        noise = 4 * st.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else 0
        room = max(spec.get("tol", 0.05) * max(abs(st.mean(x)), abs(st.mean(y))), spec.get("tol_abs", 0), noise, 1e-12)
        if means and abs(st.mean(d)) > room:
            why.append(f"{label(a)}mean goes from {st.mean(x):.4g} to {st.mean(y):.4g}")
    return why


def label(arm):
    return "" if arm is None else f"{arm}: "


def halve(value, times, kind):
    v = value / 2 ** times if kind != "per" else value * 2 ** times
    return int(v) if float(v).is_integer() else v


def run_checks(spec, folder):
    m = Model(spec, folder)
    spec = m.spec
    arms, seeds = spec.get("arms") or [None], range(spec.get("first_seed", 1), spec.get("first_seed", 1) + spec.get("seeds", 30))
    res = {}
    began = time.time()
    m.run(arms[0], seeds[0])
    one = time.time() - began
    n = len(seeds)
    varied = sum(2 for _ in spec.get("steps") or []) + len((spec.get("order") or {}).get("values", [])) + 1
    total = len(arms) * n * varied + len(arms) * (2 + n * bool(spec.get("trace_args")) + 3 * len(spec.get("extremes") or [])) + n * len(spec.get("known") or [])
    guess = total * one * (1.5 if spec.get("steps") else 1) / WORKERS
    print(f"about {total} runs at {one:.2g} s each, roughly {guess:.0f} s" + ("; use --seeds 6 while drafting, or speed the model up" if guess > 60 else ""), file=sys.stderr, flush=True)
    base_runs = m.many(arms, seeds)
    base = verdict(base_runs, spec)

    again = m.many(arms, list(seeds)[:2])
    same = all(again[a] == base_runs[a][:2] for a in arms)
    res["repeat"] = {"pass": same, "says": "same seed, same result" if same else "the same seed gives different results: look for an unseeded generator, set or dict order, or the clock"}

    spread = len(seeds) >= 20
    fixed = len(seeds) > 1 and all(r == rows[0] for rows in base_runs.values() for r in rows)
    spread = spread or fixed
    res["seeds"] = {"pass": spread, "says": ("every seed gives the same number: the model has no randomness, or {seed} is not used" if fixed else f"{len(seeds)} seeds per arm") + ("" if spread else "; a draft, use 20 or more for an answer")}

    settled = base
    if spec.get("steps"):
        parts, ok = [], True
        for s in spec["steps"]:
            levels = [(s["value"], base)]
            for k in (1, 2):
                v = halve(s["value"], k, s.get("kind"))
                if s.get("whole") and not isinstance(v, int):
                    break
                levels.append((v, verdict(m.many(arms, seeds, {s["param"]: v}), spec, base["judged_by"])))
            if len(levels) < 2:
                raise Bad(f"step '{s['param']}' = {s['value']} cannot be halved as a whole number")
            why = differs(base, levels[-1][1], spec)
            still = differs(levels[-2][1], levels[-1][1], spec) if len(levels) > 2 else why
            strip = [{a: [{k: x for k, x in row.items() if k != s["param"]} for row in rows] for a, rows in lev["_rows"].items()} for _, lev in levels]
            if all(x == strip[0] for x in strip) and not s.get("same_ok"):
                why = ["every run gives exactly the same output, so the setting may not be wired into the model; if that is right, say why in \"same_ok\""]
            if why:
                ok, settled = False, levels[-1][1]
            parts.append({"param": s["param"], "tried": [v for v, _ in levels], "changed": why, "settled": not still,
                          "means": [{str(a): round(x["mean"], 4) for a, x in l["arms"].items()} for _, l in levels],
                          "best": [l["best"] for _, l in levels]})
        res["step"] = {"pass": ok, "says": "smaller steps give the same conclusion" if ok else
                       "UNRELIABLE at this step: " + "; ".join(f"{p['param']} {p['tried'][0]} to {p['tried'][-1]}: " + ", ".join(p["changed"]) +
                       ("" if p["settled"] else " (still moving at the smallest step)") for p in parts if p["changed"]), "steps": parts}

    if spec.get("ledgers") or spec.get("always"):
        if not spec.get("trace_args"):
            raise Bad("\"ledgers\" and \"always\" need \"trace_args\", for example [\"--trace\", \"{trace}\"]")
        leaks, broken = [], []
        with tempfile.TemporaryDirectory() as tmp:
            jobs = [(a, s, os.path.join(tmp, f"{i}.csv")) for i, (a, s) in enumerate((a, s) for a in arms for s in seeds)]
            with ThreadPoolExecutor(WORKERS) as ex:
                list(ex.map(lambda j: m.run(j[0], j[1], trace=j[2]), jobs))
            for a, s, path in jobs:
                rows = read_csv(path)
                for led in spec.get("ledgers", []):
                    bad = balance(rows, led)
                    if bad and "why" not in bad[0] and all(abs(b["gap"]) <= rounding(rows, led) for b in bad):
                        bad[0]["why"] = "no more than the trace's rounding: write full precision, or set tol_abs on the ledger"
                    if bad:
                        leaks.append({"arm": a, "seed": s, "stock": led["stock"], "first": bad[0], "rows": len(bad), "total": round(sum(b["gap"] for b in bad), 4)})
                for rule in spec.get("always", []):
                    for j, r in enumerate(rows):
                        nums, finite = cells(r, rule, j)
                        if not finite or not evaluate(rule, nums):
                            broken.append({"arm": a, "seed": s, "rule": rule, "row": j + 1, list(r)[0]: r[list(r)[0]]})
                            break
        if spec.get("ledgers"):
            res["ledger"] = {"pass": not leaks, "says": f"every total balances at every row ({len(jobs)} runs traced)" + "".join(f"; {x['stock']} row 1 not checked, no \"start\"" for x in spec["ledgers"] if "start" not in x) if not leaks else "LEAK: " + "; ".join(
                f"{label(l['arm'])}seed {l['seed']}: {l['stock']} is off by {l['first']['gap']:+g} first at row {l['first']['row']} ({', '.join(f'{k} {v}' for k, v in l['first'].items() if k not in ('row', 'gap'))}), {l['rows']} row(s), {l['total']:+g} in all" for l in leaks[:6]), "leaks": leaks}
        if spec.get("always"):
            res["always"] = {"pass": not broken, "says": "row rules hold" if not broken else "; ".join(f"{label(b['arm'])}\"{b['rule']}\" breaks at row {b['row']} (seed {b['seed']})" for b in broken[:6])}

    if spec.get("extremes"):
        fails = []
        for e in spec["extremes"]:
            for a, got_all in m.many(e.get("arms", arms), list(seeds)[:3], e["set"], names_in(e["expect"])).items():
                for got in got_all:
                    if not evaluate(e["expect"], got):
                        fails.append(f"{label(a)}{e['set']} should give {e['expect']}, got {got}")
                        break
        res["extremes"] = {"pass": not fails, "says": f"{len(spec['extremes'])} extreme cases behave" if not fails else "; ".join(fails)}

    if spec.get("order"):
        o, why, note = spec["order"], [], []
        decided = bool(base["claim"]) or len(arms) > 1  # otherwise the mean itself is the answer
        for v in o["values"]:
            other = verdict(m.many(arms, seeds, {o["param"]: v}), spec, base["judged_by"])
            hard = differs(base, other, spec, means=not decided)
            why += [f"{o['param']}={v}: {w}" for w in hard]
            note += [f"{o['param']}={v}: {w}" for w in differs(base, other, spec) if w not in hard]
        res["order"] = {"pass": not why, "says": ("the conclusion holds in every order" if not why else "the order agents act in changes the conclusion: " + "; ".join(why)) +
                        ("; numbers do move, so list the order as an assumption: " + "; ".join(note) if note else "")}

    if spec.get("known"):
        fails, good = [], []
        for k in spec["known"]:
            want = known_value(k["answer"], k["args"]) if "answer" in k else k["value"]
            v = values(m.many([k.get("arm", arms[0])], seeds, k.get("set"), [k["metric"]])[k.get("arm", arms[0])], k["metric"])
            se = st.stdev(v) / math.sqrt(len(v)) if len(v) > 1 else 0
            room = max(4 * se, k.get("tol", 0.01) * abs(want), k.get("tol_abs", 0))
            line = f"{k['metric']} {st.mean(v):.5g} against {want:.5g} ({k.get('answer', k.get('source', 'given'))}), allowed {room:.2g}"
            noisy = bool(se and want and 4 * se > 0.25 * abs(want))
            if noisy:
                line += "; too noisy to test, use longer runs or more seeds"
            (good if abs(st.mean(v) - want) <= room and not noisy else fails).append(line)
        res["known"] = {"pass": not fails, "says": "; ".join(fails or good)}

    return m, base, settled, res


def say(v, spec):
    out = []
    for a, s in v["arms"].items():
        t = f"{label(a)}{spec['metric']} {s['mean']:.4g}"
        t += f" ± {s['half95']:.2g} (95%), worst 10% at or {'above' if spec.get('better') == 'lower' else 'below'} {(s['p10'] if spec.get('better') != 'lower' else s['p90']):.4g}, range {s['min']:.4g} to {s['max']:.4g}" if s["sd"] else ""
        if "holds" in s:
            t += f"; \"{spec['holds']}\" in {s['holds']:.0%} of runs ({s['holds95'][0]:.0%} to {s['holds95'][1]:.0%})"
        out.append(t)
    return out


def load_spec(path):
    p = pathlib.Path(path)
    try:
        spec = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        raise Bad(f"cannot read {path}: {e}")
    for need in ("question", "run", "metric"):
        if need not in spec:
            raise Bad(f"{p.name} needs \"{need}\"")
    if not isinstance(spec["run"], (str, list)) or not spec["run"]:
        raise Bad("\"run\" is a command, or a list of its words")
    known = {"question", "run", "metric", "better", "holds", "need", "arms", "params", "seeds", "first_seed", "steps", "tol", "tol_abs",
             "trace_args", "ledgers", "always", "extremes", "order", "known", "assumptions", "files", "timeout"}
    if spec.get("better", "higher") not in ("higher", "lower"):
        raise Bad("\"better\" is \"higher\" or \"lower\"")
    odd = [k for k in spec if k not in known and not k.startswith("_")]
    if odd:
        raise Bad(f"{p.name} has unknown keys {odd}; known keys are {sorted(known)}")
    if "{seed}" not in (spec["run"] if isinstance(spec["run"], str) else " ".join(map(str, spec["run"]))):
        raise Bad("\"run\" has no {seed}: make the seed settable first")
    for key, needs in SHAPES.items():
        v = spec.get(key)
        if v and not isinstance(v, str) and not (isinstance(v, list) and all(isinstance(x, dict) and all(n in x for n in needs) for x in v)):
            raise Bad(f"\"{key}\" is a list of objects, each with " + " and ".join(f"\"{n}\"" for n in needs) + f", or a reason in words why the check does not apply; it is {json.dumps(v)[:120]}")
    for keys, kind, name in ((("arms", "trace_args", "assumptions", "files"), list, "a list"), (("params",), dict, "an object of names and values"),
                             (("seeds", "first_seed"), int, "a whole number"), (("need", "tol", "tol_abs", "timeout"), (int, float), "a number")):
        for key in keys:
            if key in spec and (not isinstance(spec[key], kind) or isinstance(spec[key], bool)):
                raise Bad(f"\"{key}\" is {name}; it is {json.dumps(spec[key])[:120]}")
    if spec.get("seeds", 30) < 1:
        raise Bad("\"seeds\" must be 1 or more")
    if isinstance(spec.get("always"), str) and is_rule(spec["always"]):
        raise Bad(f"\"always\" is a list of rules: [\"{spec['always']}\"]. A plain string means the check does not apply")
    return spec, p.resolve().parent


def cmd_check(a):
    spec, folder = load_spec(a.spec)
    if a.seeds:
        spec["seeds"] = a.seeds
    m, base, settled, res = run_checks(spec, folder)
    skipped = {c: WHY_SKIPPED[c] for c in CHECKS if c not in res}
    stated = {SKIPPABLE[k]: v for k, v in spec.items() if k in SKIPPABLE and isinstance(v, str)}
    skipped.update({c: f"does not apply, says the model's author: {v}" for c, v in stated.items()})
    failed = [c for c in CHECKS if c in res and not res[c]["pass"]]
    core = [c for c in ("step", "ledger") if c in skipped and c not in stated]
    word = "DO NOT USE YET" if failed else ("CHECKS INCOMPLETE" if core else "PASSED THE CHECKS LISTED")
    hashes = {f: hashlib.sha256((folder / f).read_bytes()).hexdigest()[:16] for f in spec.get("files", []) if (folder / f).is_file()}
    rep = {"question": spec["question"], "verdict": word, "failed": failed, "checks": {c: res[c] for c in CHECKS if c in res}, "not_run": skipped,
           "result": public(base), "result_at_smaller_step": public(settled) if settled is not base else None, "assumptions": spec.get("assumptions", []),
           "runs": m.runs, "seeds": spec.get("seeds", 30), "files": hashes, "python": sys.version.split()[0]}
    out = pathlib.Path(a.out) if a.out else folder
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    lines = [f"# {word}", "", f"Question: {spec['question']}", "", "| Check | Result | What it says |", "|---|---|---|"]
    lines += [f"| {c} | {'pass' if res[c]['pass'] else '**FAIL**'} | {res[c]['says']} |" for c in CHECKS if c in res]
    lines += [f"| {c} | not run | {w} |" for c, w in skipped.items()]
    many = len(base["arms"]) > 1

    def block(title, v):
        lead = f"- Best: {v['best']}" + (f", not separable from {', '.join(map(str, v['ties']))}" if v["ties"] else "") + f" (judged by {spec['metric'] if v['judged_by'] == 'metric' else 'how often the claim holds'})"
        return ["", f"## {title}", ""] + ([lead] if many else []) + [f"- {x}" for x in say(v, spec)]
    lines += block("Result as the model stands", base)
    if settled is not base:
        lines += block("Result at the smaller step", settled)
    lines += ["", "## Assumptions", ""] + ([f"- {x}" for x in spec.get("assumptions", [])] or ["- none listed: add them to trust.json"])
    if m.nulls:
        lines += ["", "Printed as null, which is how JavaScript and others write NaN: " + ", ".join(f"{k} in {n} of {m.runs} runs" for k, n in m.nulls.items()) + "."]
    lines += ["", f"{m.runs} runs. Files: {hashes or 'not hashed; list them under files'}.", ""]
    (out / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print(f"written: {out / 'report.md'} and report.json")
    return 1 if failed else 0


def cmd_ledger(a):
    led = {"stock": a.stock, "in": [x for x in a.inp.split(",") if x], "out": [x for x in a.out.split(",") if x], "tol": a.tol}
    if a.start is not None:
        led["start"] = a.start
    bad = balance(read_csv(a.trace), led)
    print(json.dumps({"pass": not bad, "stock": a.stock, "first": bad[0] if bad else None, "rows_off": len(bad),
                      "total_gap": round(sum(b["gap"] for b in bad), 6), "all": bad[:20],
                      "note": None if a.start is not None else "row 1 has nothing before it; pass --start to check it"}, indent=1))
    return 1 if bad else 0


def number(x):
    try:
        return int(x)
    except ValueError:
        try:
            return float(x)
        except ValueError:
            return x


def cmd_sweep(a):
    spec, folder = load_spec(a.spec)
    grid = {}
    for s in a.set:
        k, _, v = s.partition("=")
        if not v:
            raise Bad(f"--set {s}: write name=1,2,3")
        grid[k] = [number(x) for x in v.split(",")]
    edge, end = a.largest or a.smallest, "largest" if a.largest else "smallest"
    if edge and (not spec.get("holds") or edge not in grid):
        raise Bad(f"--{end} needs \"holds\" in the spec and the same name under --set")
    text = [v for v in grid.get(edge, []) if isinstance(v, str)]
    if text:
        raise Bad(f"--{end} {edge} compares numbers, and '{text[0]}' is not one. Leave --{end} out to pick by {spec['metric']}")
    m = Model(spec, folder)
    arm = a.arm if a.arm is not None else (spec.get("arms") or [None])[0]
    if arm is not None and "arm" not in grid:
        print(f"option {arm} only; --arm picks another, --set arm=... compares them")
    n, first = a.seeds or spec.get("seeds", 30), spec.get("first_seed", 1)
    rows, sign = [], -1 if spec.get("better") == "lower" else 1
    for combo in itertools.product(*grid.values()):
        over = dict(zip(grid, combo))
        rows.append((over, summary(m.many([arm], range(first, first + n), over)[arm], spec)))
    need = spec.get("need", 0.95)
    if edge:
        order = sorted((x for x in rows if x[1]["holds"] >= need), key=lambda x: x[0][edge], reverse=bool(a.largest))
    elif spec.get("holds"):
        order = sorted((x for x in rows if x[1]["holds"] >= need), key=lambda x: sign * x[1]["mean"], reverse=True)
    else:
        order = sorted(rows, key=lambda x: sign * x[1]["mean"], reverse=True)[:5]
    pick, tried = None, []
    for over, s in order:
        fresh = summary(m.many([arm], range(first + 100000, first + 100000 + 2 * n), over)[arm], spec)
        tried.append({"set": over, "first": s, "fresh": fresh})
        if spec.get("holds") and fresh["holds"] >= need:
            pick = tried[-1]
            break
    if tried and not spec.get("holds"):  # the winner is the best on fresh seeds, not the luckiest on the first ones
        pick = max(tried, key=lambda x: sign * x["fresh"]["mean"])
    out = {"question": spec["question"], "grid": [{"set": o, **{k: s[k] for k in ("mean", "sd", "p10", "min", "holds") if k in s}} for o, s in rows],
           "pick": pick, "tried_on_fresh_seeds": len(tried), "need": need if spec.get("holds") else None, "arm": None if "arm" in grid else arm, "runs": m.runs}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for o, s in rows:
        print(f"{o}  {spec['metric']} {s['mean']:.4g} (sd {s['sd']:.2g}, worst {s['max' if sign < 0 else 'min']:.4g})" + (f"  holds {s['holds']:.0%}" if "holds" in s else ""))
    if pick:
        f = pick["fresh"]
        if pick["set"] != tried[0]["set"]:
            t = tried[0]
            print(f"{t['set']} looked best first ({t['first']['mean']:.4g}) but gave {t['fresh']['mean']:.4g} on fresh seeds")
        print(f"pick {pick['set']}: on {f['n']} fresh seeds {spec['metric']} {f['mean']:.4g}" + (f", holds {f['holds']:.1%} (needs {need:.0%})" if "holds" in f else ""))
        return 0
    print(f"no setting holds in {need:.0%} of runs" + (" once tried on fresh seeds" if tried else ""))
    return 1


def cmd_known(a):
    if not a.name:
        for k, (_, d) in KNOWN.items():
            print(f"{k:14} {d}")
        return 0
    try:
        args = {k: float(v) for k, v in (x.split("=") for x in a.args)}
    except ValueError:
        raise Bad(f"write each value as name=number; {a.name} takes {KNOWN[a.name][1] if a.name in KNOWN else '?'}")
    print(json.dumps({"answer": a.name, "value": known_value(a.name, args)}))
    return 0


def cmd_new(a):
    src = pathlib.Path(__file__).resolve().parent.parent / "templates" / a.kind
    dst = pathlib.Path(a.dir)
    clash = [f.name for f in src.iterdir() if (dst / f.name).exists()]
    if clash:
        raise Bad(f"{dst} already has {clash}; nothing written")
    dst.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        if f.is_file():
            (dst / f.name).write_bytes(f.read_bytes())
    print(f"wrote {', '.join(sorted(f.name for f in src.iterdir() if f.is_file()))} in {dst}. Replace the rules in model.py, keep its trace columns true, then: sw.py check {dst / 'trust.json'}")
    return 0


def main(argv=None):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="verb", required=True)
    c = sub.add_parser("new"); c.add_argument("dir"); c.add_argument("--kind", choices=["agents", "flows", "events"], required=True); c.set_defaults(f=cmd_new)
    c = sub.add_parser("check"); c.add_argument("spec"); c.add_argument("--out"); c.add_argument("--seeds", type=int, help="override the number of seeds, for a quick draft"); c.set_defaults(f=cmd_check)
    c = sub.add_parser("ledger"); c.add_argument("trace"); c.add_argument("--stock", required=True)
    c.add_argument("--in", dest="inp", default=""); c.add_argument("--out", default=""); c.add_argument("--start", type=float)
    c.add_argument("--tol", type=float, default=1e-6); c.set_defaults(f=cmd_ledger)
    c = sub.add_parser("sweep"); c.add_argument("spec"); c.add_argument("--set", action="append", required=True); c.add_argument("--arm")
    c.add_argument("--seeds", type=int); c.add_argument("--json")
    e = c.add_mutually_exclusive_group(); e.add_argument("--largest", metavar="PARAM", help="largest value of PARAM that still holds"); e.add_argument("--smallest", metavar="PARAM", help="smallest value of PARAM that still holds"); c.set_defaults(f=cmd_sweep)
    c = sub.add_parser("known"); c.add_argument("name", nargs="?"); c.add_argument("args", nargs="*"); c.set_defaults(f=cmd_known)
    a = p.parse_args(argv)
    try:
        return a.f(a)
    except Bad as e:
        print(f"sw.py: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # exit 1 is kept for a failed check
        traceback.print_exc()
        print(f"sw.py: stopped by {type(e).__name__}: {e}. Look at the shape of the trust file first; if it is right, this is a fault in sw.py", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
