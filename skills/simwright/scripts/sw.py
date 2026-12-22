#!/usr/bin/env python3
"""sw.py: can this simulation be trusted? Python 3.9+, standard library only.

  new DIR --kind agents|flows|events   one-file model plus a trust.json that passes
  check trust.json [--out DIR]         run every declared check, write report.json and report.md
  ledger TRACE.csv --stock S --in a,b --out c,d   first row where a total stops balancing
  sweep trust.json --set k=1,2,3 [--set ...] [--largest k | --smallest k]   grid over seeds, pick confirmed on fresh ones
  known [NAME k=v ...]                 analytic answers to test a model against

The model is any command, in any language, that prints a JSON object of numbers on its last JSON line.
The command starts in the folder of the trust file. Its program is looked for there, then on the PATH.
Exit codes: 0 no check failed (the report may still say CHECKS INCOMPLETE), 1 a check failed, 2 bad input or the model did not run.
"""
import argparse
import ast
import csv
import functools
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
DUST = 1e-12  # what adding up floating-point numbers leaves behind, as a share of their size
LUCK = 0.01  # the chance that a whole check fails an honest model because its runs happened to differ: this for means, claims and leads, as much again for spreads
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
IDLE = "every run gives exactly the same output, so the setting may not be wired into the model. If it should change nothing, say why in \"same_ok\""


class Bad(Exception):
    """Input the tool refuses (exit 2)."""


# ---------- expressions ----------

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.Not: operator.not_,
       ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
       ast.Eq: operator.eq, ast.NotEq: operator.ne}
NEAR = {ast.LtE: True, ast.GtE: True, ast.Eq: True, ast.NotEq: False}  # what these say when only dust is between two numbers
parse = functools.lru_cache(maxsize=None)(lambda text: ast.parse(text, mode="eval").body)


def evaluate(text, names, size=0.0, rest=1.0):
    """Arithmetic and comparisons over names; nothing else is allowed. >=, <=, == and != take two numbers for equal when only rounding
    dust is between them, measured by the largest number the rule names, now or before (`size`). Beside a zero, numbers that never
    were more than dust of the others (`rest`) are dust too: unmet >= 0, where unmet = need - eaten."""
    def go(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, bool)):
            return n.value
        if isinstance(n, ast.Name):
            return names[n.id]
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.left), go(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](go(n.operand))
        if isinstance(n, ast.BoolOp):  # the term that decides ends it, so one can guard the next: people == 0 or eaten / people <= 2
            ends = isinstance(n.op, ast.Or)
            return any(bool(go(v)) == ends for v in n.values) == ends
        if isinstance(n, ast.Compare) and all(type(op) in OPS for op in n.ops):
            left = go(n.left)
            for op, right in zip(n.ops, n.comparators):
                right = go(right)
                near = math.isclose(left, right, rel_tol=DUST, abs_tol=DUST * (size if left and right or size > DUST * rest else rest))
                if not (NEAR[type(op)] if near and type(op) in NEAR else OPS[type(op)](left, right)):
                    return False
                left = right
            return True
        raise Bad(f"\"{text}\": only numbers, names, + - * / % ** and comparisons")
    try:
        tree = parse(text)
        used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
        for k in used - set(names):
            raise Bad(f"'{k}' in \"{text}\" is not in the output; it has {sorted(names)}")
        size = max([size, *(abs(names[k]) for k in used if math.isfinite(names[k]))])
        return go(tree)
    except SyntaxError:
        raise Bad(f"cannot read the expression \"{text}\"")
    except (ZeroDivisionError, OverflowError, ValueError, TypeError) as e:
        raise Bad(f"\"{text}\" cannot be worked out: {e}" + (". Put the case that avoids it first: people == 0 or eaten / people <= 2" if isinstance(e, ZeroDivisionError) else ""))


def is_rule(text):
    """Does this read as a rule such as store >= 0, and not as a sentence?"""
    try:
        return any(isinstance(n, ast.Compare) and type(n.ops[0]) in OPS for n in ast.walk(parse(text)))
    except (SyntaxError, ValueError):
        return False


def names_in(rule):
    return re.findall(r"[A-Za-z_]\w*", rule or "")


def alike(x, y, changed, spec, rule="", but=(), step=False):
    """Do two lists of runs give the same output? Many models print their settings back, so a number that goes from a setting's
    old value to its new one (the pairs in `changed`) does not count, unless the metric or a rule asks for it. Nor does a `step`
    in another unit: minutes for hours, or steps a day."""
    asked = {spec["metric"], *names_in(spec.get("holds")), *names_in(rule)}

    def echo(p, q):
        return (p, q) in changed or step and p and q and any(math.isclose(p * a, q * b, rel_tol=0.01) for old, new in changed for a, b in ((new, old), (old, new)))
    return all(p.get(k) == q.get(k) or k in but or k not in asked and echo(p.get(k), q.get(k)) for p, q in zip(x, y) for k in {*p, *q})


def changes(x, y):
    """The numbers in which the runs y differ from the runs x."""
    return sorted({k for a in y for p, q in zip(x[a], y[a]) for k in {*p, *q} if p.get(k) != q.get(k)})


def unmoved(names, what, spec):
    """A note for a check that passes although no number the answer rests on ever changed."""
    asked = {spec["metric"], *names_in(spec.get("holds"))}
    return "" if asked & set(names) else f"{spec['metric']} is the same {what}" + (f" (what changes: {', '.join(names)})" if names else "")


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


def stamps(folder):
    """When the files near the trust file last changed, and the folders they are in."""
    out = {}
    for f in [folder, *folder.glob("*"), *folder.glob("*/*")]:
        try:
            out[f] = f.stat().st_mtime_ns, f.stat().st_size
        except OSError:
            pass
    return out


class Model:
    def __init__(self, spec, folder):
        spec = {k: v for k, v in spec.items() if not (k in SKIPPABLE and isinstance(v, str))}  # without the checks waived in words
        self.spec, self.folder = spec, folder
        self.fixed = isinstance(spec.get("seeds"), str)  # no randomness, says the author: two runs must agree
        self.workers = spec.get("workers", WORKERS)
        self.base = dict(spec.get("params", {}))
        self.asks = [spec["metric"]], [spec["holds"]] if spec.get("holds") else []
        self.nulls, self.settings, self.lock = Counter(), set(), threading.Lock()
        self.lucky = False  # has another seed ever changed anything?
        for s in spec.get("steps") or []:
            if self.base.setdefault(s["param"], s["value"]) != s["value"]:
                raise Bad(f"step '{s['param']}' is {s['value']} under \"steps\" but {self.base[s['param']]} under \"params\"; leave it out of params")
        rules = names_in(" ".join([*self.asks[1], *(e["expect"] for e in spec.get("extremes") or []), *(spec.get("always") or [])]))
        for k in self.base:
            if f"{{{k}}}" not in f"{spec['run']} {spec.get('trace_args')}" and k not in rules and not k.startswith("_"):
                raise Bad(f"'{k}' never reaches the model: \"run\" has no {{{k}}}")
        self.runs = 0

    def run(self, arm, seed, trace=None, over=None, asks=None):
        """`asks`: the metrics and the rules these runs are for, if not the metric and "holds"."""
        over, (metrics, rules) = over or {}, asks or self.asks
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
        parts = [re.sub(r"\{(\w+)\}", fill, str(p)) for p in parts]
        for name in over:
            if name not in used:
                raise Bad(f"'{name}' is varied but \"run\" has no {{{name}}}, so it would change nothing")
        if arm is not None and "arm" not in used:
            raise Bad("\"run\" has no {arm}, so every option would be the same run")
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
            raise Bad(f"the model stopped with exit code {code}: {' '.join(parts)}\n{stderr[-600:]}" + ("\nOther runs were going at the same time. If they share a file or a port, set \"workers\": 1" if self.workers > 1 and self.runs > 1 else ""))
        for line in reversed(stdout.splitlines()):
            if line.strip().startswith("{"):
                try:
                    got = json.loads(line)
                except ValueError:
                    continue
                nums = {k: float(v) for k, v in got.items() if isinstance(v, (int, float)) and math.isfinite(v)}
                nulls = [k for k, v in got.items() if v is None or isinstance(v, float) and not math.isfinite(v)]
                needs = {*metrics, *names_in(" ".join(rules))}
                due = sorted(needs & set(nulls))
                if due:  # where nothing asks for it, it may mean "none"
                    raise Bad("the model printed " + (f"null for {due}, which is how JavaScript and others write NaN or infinity" if got[due[0]] is None else f"a value that is not a number for {due}") + f": {' '.join(parts)}")
                for k in metrics:
                    if k not in nums:
                        raise Bad(f"metric '{k}' is not in the output; it has {sorted(nums)}")
                for rule in rules:
                    if not set(names_in(rule)) & set(nums):
                        raise Bad(f"\"{rule}\" names nothing that the model prints; it prints {sorted(nums)}")
                settings = {k: float(vals[k]) for k in needs - set(nums) if isinstance(vals.get(k), (int, float))}
                with self.lock:
                    self.nulls.update(nulls)
                    self.settings.update(settings)
                return {**nums, **settings}
        raise Bad(f"no JSON line from: {' '.join(parts)}\n{stderr[-600:]}")

    def alone(self, arm, seed, over=None):
        """One run with no other beside it, for its time. Runs share the folder: if this one writes there, they must take turns."""
        was, began = stamps(self.folder), time.time()
        self.run(arm, seed, over=over)
        took, now = time.time() - began, stamps(self.folder)
        if now != was and "workers" not in self.spec:
            self.run(arm, seed, over=over)  # the first run may only have filled a cache
            last = stamps(self.folder)
            if last != now:
                self.workers = 1
                wrote = sorted(str(f.relative_to(self.folder)) for f in last if last[f] != now.get(f) and f.is_file())
                print(f"runs go one at a time, because the model writes {', '.join(wrote[:3]) or 'a file'} in its own folder; if they may share it, set \"workers\": {WORKERS}", file=sys.stderr, flush=True)
        return took

    def many(self, arms, seeds, over=None, asks=None):
        use = seeds[:2] if self.fixed else seeds
        jobs = [(a, s) for a in arms for s in use]
        with ThreadPoolExecutor(self.workers) as ex:
            got = list(ex.map(lambda j: self.run(j[0], j[1], over=over, asks=asks), jobs))
        out = {a: [g for (b, _), g in zip(jobs, got) if b == a] for a in arms}
        for a, rows in out.items():
            other = [r for r, s in zip(rows, use) if not alike(rows, [r], [(use[0], s)], self.spec)]
            self.lucky |= bool(other)
            if self.fixed and other:
                raise Bad(f"\"seeds\" says why there is no randomness ({self.spec['seeds']}), but {label(a)}two runs give different results: {rows[0]} and {other[0]}")
        return {a: rows[:1] * len(seeds) for a, rows in out.items()} if self.fixed else out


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


def summary(rows, spec):
    fixed = isinstance(spec.get("seeds"), str)
    rows = rows[:1] if fixed else rows  # without randomness they are copies of one run
    v = [r[spec["metric"]] for r in rows]
    n, s = len(v), sorted(v)
    sd = 0.0 if math.isclose(s[0], s[-1], rel_tol=DUST) else st.stdev(v)
    out = {"n": n, "mean": st.mean(v), "sd": sd, "half95": luck(v, 0.05) if n > 1 else None,
           "min": s[0], "p10": s[int(0.1 * (n - 1))], "p90": s[-1 - int(0.1 * (n - 1))], "median": st.median(v), "max": s[-1]}
    if spec.get("holds"):
        ok = sum(bool(evaluate(spec["holds"], r)) for r in rows)
        out["holds"] = ok / n
        if not fixed:
            out["holds95"] = span(ok / n, n)
    return out


def verdict(runs, spec, by=None):
    """The conclusion the model supports: the leading option with its ties, and which options meet the claim. Among those that meet it the
    metric decides; when none does, how often it holds, then the metric. `by` keeps this yardstick the same for verdicts to be compared."""
    sums, pairs = {a: summary(r, spec) for a, r in runs.items()}, max(1, len(runs) * (len(runs) - 1))
    sign, need = -1 if spec.get("better") == "lower" else 1, spec.get("need", 0.95)
    vals = {a: [r[spec["metric"]] for r in rows] for a, rows in runs.items()}
    good = {a: [sign * x for x in v] for a, v in vals.items()}
    held = {a: [float(bool(evaluate(spec["holds"], r))) for r in rows] for a, rows in runs.items()} if spec.get("holds") else {}
    claim = {a: sums[a]["holds"] >= need for a in held}
    by = by or ("holds" if held and not any(claim.values()) else "metric")
    score = held if by == "holds" else good
    # an option that misses the claim, but not by more than luck explains, stays in the contest
    pool = [a for a in runs if by == "holds" or claim.get(a, True) or sums[a].get("holds95", [0, 0])[1] >= need] or list(runs)
    top = max([a for a in pool if claim.get(a, True)] or pool, key=lambda a: (st.mean(score[a]), st.mean(good[a])))
    ties = [a for a in pool if a != top and lead(*((good[top], good[a]) if score[top] == score[a] else (score[top], score[a])), 0.05 / pairs)[2] <= 0]
    twins = {}  # options whose every run is the same as another's
    for a, b in itertools.combinations(runs, 2):
        if alike(runs[a], runs[b], [(a, b)], spec):
            twins.setdefault(b, a)
    return {"best": top, "ties": ties, "judged_by": by, "claim": claim, "twins": twins, "arms": sums, "_vals": vals, "_held": held, "_score": score, "_pool": pool, "_rows": runs}


def public(v):
    return v and {k: x for k, x in v.items() if not k.startswith("_")}


# ---------- checks ----------

def balance(rows, led):
    """Rows where the stock change differs from in minus out, plus a slow leak that only shows in the running total."""
    names = [led["stock"]] + led.get("in", []) + led.get("out", [])
    if len(rows) <= ("start" not in led):
        raise Bad(f"nothing to compare for {led['stock']}: the trace has {len(rows)} row(s)" + ("" if "start" in led else ", and \"start\" does not say what came before"))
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
        if not (r[led["stock"]] or "").strip():
            raise Bad(f"trace row {i + 1} has nothing under '{led['stock']}'. Write the stock in every row; some tools leave a cell blank for NaN")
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
            head, *rows = [[c.strip() for c in r] for r in csv.reader(f, skipinitialspace=True) if r] or [[]]
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise Bad(f"cannot read the trace: {e}")
    for i, r in enumerate(rows):
        if len(r) > len(head):
            raise Bad(f"trace row {i + 1} has more values than the header has names. A decimal comma does that: write 1.5, not 1,5")
    return [dict(itertools.zip_longest(head, r, fillvalue="")) for r in rows]


def cells(row):
    """The numbers in a trace row. NaN and infinity are read as each language writes them."""
    return {k: float(v) for k, v in row.items() if re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?|[-+]?(nan|inf|infinity)", (v or "").strip(), re.I)}


def breaks(rows, rule, settings):
    """The first row that breaks a rule such as store >= 0, and the numbers behind it. A rule may name settings beside its columns.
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
    show as a share of it and as a number, and whether that is five times the tolerance. A spread that changes counts like a mean: how
    bad it can get may be all step error while the mean stays."""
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
            maybe.append(f"{text}, and {need:.0%} are needed: that may be luck, so use more seeds")
    for b in [b for b in new["_pool"] if b != top]:
        if top not in new["_pool"]:
            near.append(b)
            continue
        was, x, s = lead(old["_score"][top], old["_score"][b], pair)
        now, y, t = lead(new["_score"][top], new["_score"][b], pair)
        if b not in old["_pool"]:  # it missed the claim and now it may meet it
            near += [b] * (t <= 0)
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


def label(arm):
    return "" if arm is None else f"{arm}: "


def short(x, digits=4):
    """The digits that count, and no exponent below ten million: 1.3e+02 is 130."""
    text = f"{x:.{digits}g}"
    return f"{float(text):.0f}" if "e+" in text and abs(x) < 1e7 else text


def judged(fault, good, idle, tries):
    """The result of a check that changes a setting. `idle` holds the tries that changed no output, each with the author's reason or None.
    When they are all there is, nothing was tested; that is no fault, since agents that are all alike give it too."""
    blind = [name for name, why in idle if not why]
    dull = f"with {', '.join(blind)} {IDLE}" if blind else ""
    if fault or len(blind) == tries:
        return {"pass": False if fault else None, "says": fault or "tested nothing: " + dull}
    return {"pass": True, "says": good + "".join(f"; {name} changes nothing, says the model's author: {why}" for name, why in idle if why) + (dull and "; but " + dull)}


def sizes(step):
    """The step sizes to try: halved twice, or doubled when it counts steps. A whole number goes to numbers that divide it, because
    what happens every 7 days is missed by steps of 3 days, whatever the model does."""
    v, tried = step["value"], [step["value"]]
    for k in (2, 4):
        x = v * k if step.get("kind") == "per" else v / k if not step.get("whole") else next((d for d in range(int(tried[-1] // 2), 0, -1) if v % d == 0), 0)
        tried += [int(x) if float(x).is_integer() else x] * bool(x)
    return tried


def run_checks(spec, folder):
    m = Model(spec, folder)
    spec = m.spec
    arms, first, n = spec.get("arms") or [None], spec.get("first_seed", 1), 30 if m.fixed else spec.get("seeds", 30)
    seeds, each = range(first, first + n), 2 if m.fixed else n
    others = [v for v in (spec.get("order") or {}).get("values", []) if v != m.base.get(spec["order"]["param"])]
    if spec.get("order") and not others:
        raise Bad(f"\"order\" needs another value than the one in \"params\", or there is nothing to compare; it is {json.dumps(spec['order'])[:120]}")
    traced = bool(spec.get("ledgers") or spec.get("always"))
    looks = len(spec.get("steps") or []) + len(others)  # the more often two verdicts are compared, the more often luck sets them apart
    single = len(arms) == 1 and not spec.get("holds")  # one option and no claim: the mean itself is the answer
    res, later = {}, {}  # later: options that come too near to the best at a smaller step or in another order, and where
    one = m.alone(arms[0], seeds[0])
    varied = 1 + 2 * len(spec.get("steps") or []) + len(others) + traced
    total = len(arms) * (each * varied + 2) + sum(min(3, each) * len(e.get("arms", arms)) for e in spec.get("extremes") or []) + sum(each * (1 if "arm" in k else len(arms)) for k in spec.get("known") or [])
    guess = total * one * (1.5 if spec.get("steps") else 1) / m.workers
    print(f"about {total} runs at {one:.2g} s each, roughly {guess:.0f} s" + ("; use --seeds 6 while drafting, or speed the model up" if guess > 60 else ""), file=sys.stderr, flush=True)
    base_runs = m.many(arms, seeds)
    base = verdict(base_runs, spec)

    def normal(runs, now, rule="", step=False):
        """Is this the output of the normal run again, although the settings changed to `now`?"""
        return all(a in base_runs and alike(base_runs[a], rows, [(m.base.get(k), v) for k, v in now.items()], spec, rule, m.settings, step) for a, rows in runs.items())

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
        parts, ok, sure, notes, blur = [], True, False, [], (0, 0, False)
        for s in spec["steps"]:
            levels, idle, felt = [(s["value"], base)], True, set()
            for v in sizes(s)[1:]:
                levels.append((v, verdict(m.many(arms, seeds, {s["param"]: v}), spec, base["judged_by"])))
                idle &= normal(levels[-1][1]["_rows"], {s["param"]: v}, step=True)
                felt.update(changes(base_runs, levels[-1][1]["_rows"]))
            if len(levels) < 2:
                raise Bad(f"step '{s['param']}' = {s['value']} has no smaller whole number that divides it")
            last = levels[-1][1]
            turned, moved, maybe, near, hidden = differs(base, last, spec, looks)
            why, still = turned + moved + maybe, any(differs(levels[-2][1], last, spec, looks)[:3])
            odd = [] if why or len(levels) < 3 else sum(differs(base, levels[1][1], spec, 10 * looks)[:2], [])  # for a tenth of the luck
            if odd:  # the last size agrees with the first and the middle one does not
                why = [f"at {short(levels[1][0])} only: " + ", ".join(odd) + "; look for an event that some step sizes miss"]
            elif why and still:
                why[-1] += " (still moving at the smallest step)"
            if idle and s.get("same_ok"):
                notes.append(f"{s['param']} changes nothing, says the model's author: {s['same_ok']}")
            elif idle:
                ok, sure, why = False, True, [IDLE.replace("output", "output apart from " + ", ".join(sorted(felt))) if felt else IDLE]
            elif why:
                ok, sure, settled = False, sure or bool(turned + moved + odd), settled if odd else last
            else:
                later, blur = {**dict.fromkeys(near, f"at {s['param']} {short(levels[-1][0])}"), **later}, max(blur, hidden)
                notes.append(unmoved(sorted(felt), f"at every {s['param']}", spec))
            parts.append({"param": s["param"], "tried": [v for v, _ in levels], "changed": why, "settled": not still, "at": [public(l) for _, l in levels]})
        note, told = unseen(blur, "at a smaller step")
        res["step"] = {"pass": ok and told, "says": "; ".join(filter(None, ["smaller steps give the same conclusion" if told else "", *notes, note])) if ok else
                       ("UNRELIABLE" if sure else "CANNOT TELL") + " at this step: " + "; ".join(f"{p['param']} {short(p['tried'][0])} to {short(p['tried'][-1])}: " + ", ".join(p["changed"]) for p in parts if p["changed"]), "steps": parts}

    if traced:
        if not spec.get("trace_args"):
            raise Bad("\"ledgers\" and \"always\" need \"trace_args\", for example [\"--trace\", \"{trace}\"]")
        leaks, broken, lines, compared, moved, firsts = [], [], 0, Counter(), set(), {}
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
                m.lucky = m.lucky or len(one) != len(rows) or not alike(one, rows, [(str(first), str(s))], spec)
                for led in spec.get("ledgers", []):
                    if len(rows) <= ("start" not in led):  # one run in which nothing happens is fine, all of them are not
                        continue
                    compared[led["stock"]] += 1
                    bad = balance(rows, led)
                    if bad or len({r[led["stock"]] for r in rows}) > 1 or any(float(r[c] or 0) for r in rows for c in led.get("in", []) + led.get("out", [])):
                        moved.add(led["stock"])
                    if bad and "why" not in bad[0] and all(abs(b["gap"]) <= rounding(rows, led) for b in bad):
                        bad[0]["why"] = "no more than the trace's rounding: write full precision, or set tol_abs on the ledger"
                    if bad:
                        leaks.append({"arm": a, "seed": s, "stock": led["stock"], "first": bad[0], "rows": len(bad), "total": round(sum(b["gap"] for b in bad), 4)})
                given = {k: float(v) for k, v in {**m.base, "arm": a}.items() if isinstance(v, (int, float))}
                for rule in spec.get("always", []):
                    hit = breaks(rows, rule, given)
                    if hit:
                        broken.append({"arm": a, "seed": s, "rule": rule, "row": hit[0] + 1, "values": hit[1]})
        if not lines or any(not compared[x["stock"]] for x in spec.get("ledgers", [])):
            raise Bad(f"the traces hold nothing to compare ({lines} rows in {len(jobs)} runs): write one row a step, and give each ledger its \"start\"")
        still = "; ".join(f"{x['stock']} never moves in any run, so its balance was not tested" for x in spec.get("ledgers", []) if x["stock"] not in moved)
        if spec.get("ledgers") and not moved:
            res["ledger"] = {"pass": None, "says": "tested nothing: " + still}
        elif spec.get("ledgers"):
            res["ledger"] = {"pass": not leaks, "says": f"every total balances at every row ({len(jobs)} runs traced, {lines} rows)" + "".join(f"; {x['stock']} row 1 not checked, no \"start\"" for x in spec["ledgers"] if "start" not in x) + (still and "; " + still) if not leaks else "LEAK: " + "; ".join(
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
            other = verdict(m.many(arms, seeds, {o["param"]: v}), spec, base["judged_by"])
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
                own = max(k.get("tol", 0.01) * abs(want), k.get("tol_abs", 0), DUST)
                off, noisy = abs(st.mean(v) - want) > max(4 * se, own), want and 4 * se > max(own, 0.25 * abs(want))
                line = f"{label(a)}{k['metric']} {st.mean(v):.5g} against {want:.5g} ({k.get('answer', k.get('source', 'given'))}), allowed {max(4 * se, own):.2g}"
                (fails if off else dim if noisy else good).append(line + ("; too noisy to test, use longer runs or more seeds" if noisy and not off else ""))
        hint = "; if an answer is for one option only, name it with \"arm\"" if fails and good and len(arms) > 1 else ""
        res["known"] = {"pass": False if fails else None if dim else True, "says": "; ".join(fails or dim or good) + hint}

    if m.fixed:
        res["seeds"] = {"pass": True, "says": f"two runs agree; there is no randomness, says the model's author: {spec['seeds']}"}
    elif n > 1 and not m.lucky:
        res["seeds"] = {"pass": False, "says": "every seed gives exactly the same output. Either {seed} never reaches the generator, or no number printed depends on luck: then print one that does. If the model has no randomness, say so in words: \"seeds\": \"no randomness, because ...\""}
    else:
        res["seeds"] = {"pass": n >= 20, "says": f"{n} seeds per arm" + ("" if n >= 20 else "; a draft, use 20 or more for an answer") + "".join(f"; {x}" for x in [unmoved(changes({a: r[:1] * n for a, r in base_runs.items()}, base_runs), "with every seed", spec)] if x and n > 1)}

    base["caught_up"] = {a: where for a, where in later.items() if a not in base["ties"]}
    base["ties"] += base["caught_up"]
    return m, base, settled, res


def say(v, spec):
    out = []
    for a, s in v["arms"].items():
        t = f"{label(a)}{spec['metric']} {short(s['mean'])}"
        t += f" ± {short(s['half95'], 2)} (95%), worst 10% at or {'above' if spec.get('better') == 'lower' else 'below'} {short(s['p10'] if spec.get('better') != 'lower' else s['p90'])}, range {short(s['min'])} to {short(s['max'])}" if s["sd"] else ""
        if "holds" in s:
            t += f"; \"{spec['holds']}\" " + (f"in {s['holds']:.0%} of runs ({s['holds95'][0]:.0%} to {s['holds95'][1]:.0%}), needs {spec.get('need', 0.95):.0%}" if "holds95" in s else "holds" if s["holds"] else "does not hold")
        out.append(t)
    return out


def number(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def share(x):
    return number(x) and 0 <= x < 1


def reason(x):
    return isinstance(x, str) and any(c.isalpha() for c in x)


RULES = [  # keys, what their value must be, and that in words
    ("trace_args assumptions files", lambda v: isinstance(v, list), "is a list"),
    ("params", lambda v: isinstance(v, dict), "is an object of names and values"),
    ("metric holds", lambda v: isinstance(v, str), "is text"),
    ("tol", share, "is a share below 1: 5% is 0.05"),
    ("tol_abs timeout", number, "is a number"),
    ("first_seed", lambda v: type(v) is int, "is a whole number"),
    ("workers", lambda v: type(v) is int and v >= 1, "is a whole number, 1 or more: how many runs go at the same time"),
    ("seeds", lambda v: reason(v) or type(v) is int and v >= 1, "is a whole number, 1 or more, or the reason in words why the model has no randomness"),
    ("need", lambda v: number(v) and 0 < v <= 1, "is a number above 0 and at most 1: the share of the runs"),
    ("arms", lambda v: isinstance(v, list) and all(isinstance(x, str) or number(x) for x in v) and len(set(map(str, v))) == len(v), "is a list of names or numbers, each one different"),
    ("always", lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v), "is a list of rules such as \"store >= 0\""),
    ("steps", lambda v: all(number(x["value"]) and x["value"] > 0 and x.get("kind", "per") == "per" and reason(x.get("same_ok", "none")) for x in v),
     "has a \"value\" above 0; its \"kind\" is \"per\" or left out, its \"same_ok\" a reason in words"),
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
    for need in ("question", "run", "metric"):
        if need not in spec:
            raise Bad(f"{p.name} needs \"{need}\"")
    if not isinstance(spec["run"], (str, list)) or not spec["run"]:
        raise Bad("\"run\" is a command, or a list of its words")
    known = {"question", "run", "metric", "better", "holds", "need", "arms", "params", "seeds", "first_seed", "steps", "tol", "tol_abs",
             "trace_args", "ledgers", "always", "extremes", "order", "known", "assumptions", "files", "timeout", "workers"}
    if spec.get("better", "higher") not in ("higher", "lower"):
        raise Bad("\"better\" is \"higher\" or \"lower\"")
    odd = [k for k in spec if k not in known and not k.startswith("_")]
    if odd:
        raise Bad(f"{p.name} has unknown keys {odd}; known keys are {sorted(known)}")
    if seeds is not None and not isinstance(spec.get("seeds"), str):
        spec["seeds"] = seeds
    for key in SKIPPABLE:
        if isinstance(spec.get(key), str) and not reason(spec[key]):
            raise Bad(f"\"{key}\" is {json.dumps(spec[key])}: say in words why the check does not apply, or leave it out")
    if "{seed}" not in str(spec["run"]) and not isinstance(spec.get("seeds"), str):
        raise Bad("\"run\" has no {seed}: make the seed settable first. If the model has no randomness, say so in words: \"seeds\": \"no randomness, because ...\"")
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
    if isinstance(spec.get("always"), str) and is_rule(spec["always"]):
        raise Bad(f"\"always\" is a list of rules: [\"{spec['always']}\"]. A plain string means the check does not apply")
    return spec, p.resolve().parent


def clear(out):
    """Remove the last report, or a run that is refused leaves its verdict standing. A file that is not ours is never touched."""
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
    void = [c for c in CHECKS if c in res and res[c]["pass"] is None]  # declared and run, but it tested nothing or cannot tell
    skipped.update({c: res.pop(c)["says"] for c in void})
    if len(base["twins"]) == len(base["arms"]) - 1 > 0:
        void.append("options")
        skipped["options"] = "tested nothing: every option gives exactly the same output in every run, so the option may not be wired into the model. If it is, print a number that it should change"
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
        where = v.get("caught_up", {})
        lead = f"- Best: {v['best']}" + (", not separable from " + ", ".join(f"{a} ({where[a]})" if a in where else str(a) for a in v["ties"]) if v["ties"] else "")
        lead += f"; no option meets the claim, so judged by how often it holds, then by {spec['metric']}" if v["judged_by"] == "holds" else f"; judged by {spec['metric']}" + " among the options that meet the claim" * bool(v["claim"])
        twins = [f"- {b} gives exactly the same output as {a} in every run: two names for one thing, or an option the model ignores" for b, a in v["twins"].items()]
        return ["", f"## {title}", ""] + ([lead] if many else []) + twins + [f"- {x}" for x in say(v, spec)]
    lines += block("Result as the model stands", base)
    if settled is not base:
        lines += block("Result at the smaller step", settled)
    if sizes:
        names = [*(["Best"] if many else []), *(spec["metric"] if a is None else str(a) for a in base["arms"])]
        lines += ["", f"## {spec['metric']} at each step size", "", f"| Step | {' | '.join(names)} |", "|---" * (len(names) + 1) + "|"]
        lines += [f"| {s['param']} {short(v)} | " + (f"{l['best']} | " if many else "") + " | ".join(short(x["mean"]) + (f" ± {short(x['half95'], 2)}" if x["sd"] else "") + (f", holds {x['holds']:.0%}" if "holds95" in x else "" if "holds" not in x else ", holds" if x["holds"] else ", does not hold") for x in l["arms"].values()) + " |"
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
    led = {"stock": a.stock, "in": [x for x in a.inp.split(",") if x], "out": [x for x in a.out.split(",") if x], "tol": a.tol}
    if a.start is not None:
        led["start"] = a.start
    bad = balance(read_csv(a.trace), led)
    print(json.dumps({"pass": not bad, "stock": a.stock, "first": bad[0] if bad else None, "rows_off": len(bad),
                      "total_gap": round(sum(b["gap"] for b in bad), 6), "all": bad[:20],
                      "note": None if a.start is not None else "row 1 has nothing before it; pass --start to check it"}, indent=1))
    return 1 if bad else 0


def parsed(x):
    for kind in (int, float):
        try:
            return kind(x)
        except ValueError:
            pass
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
    m = Model(spec, folder)
    arm = a.arm if a.arm is not None else (spec.get("arms") or [None])[0]
    if arm is not None and "arm" not in grid:
        print(f"option {arm} only; --arm picks another, --set arm=... compares them")
    n, first = 2 if m.fixed else spec.get("seeds", 30), spec.get("first_seed", 1)
    rows, idle, sign = [], True, -1 if spec.get("better") == "lower" else 1
    combos = [dict(zip(grid, c)) for c in itertools.product(*grid.values())]
    m.alone(arm, first, combos[0])
    for over in combos:
        runs = m.many([arm], range(first, first + n), over)[arm]
        rows.append((over, summary(runs, spec)))
        one = runs if len(rows) == 1 else one
        idle = idle and alike(one, runs, [(rows[0][0][k], v) for k, v in over.items()], spec)
    need, meets = spec.get("need", 0.95), lambda s: s.get("holds", 1) >= need
    order = sorted((x for x in rows if meets(x[1])), key=lambda x: ((x[0][edge] if a.largest else -x[0][edge]) if edge else 0, sign * x[1]["mean"]), reverse=True)
    pick, tried, ties, seeds = None, [], [], range(first + 100000, first + 100000 + 6 * n)
    while order and not pick:  # five at a time; the winner is the best on fresh seeds, not the luckiest on the first ones
        few = [x for x in order if not edge or x[0][edge] == order[0][0][edge]][:5]
        order, got = [x for x in order if x not in few], {}
        for i, (over, s) in enumerate(few, len(tried)):
            got[i] = m.many([arm], seeds[:2 * n], over)[arm]
            tried.append({"set": over, "first": s, "fresh": summary(got[i], spec)})
        vals = {i: [sign * r[spec["metric"]] for r in got[i]] for i in got if meets(tried[i]["fresh"])}
        while vals and not pick:
            top = max(vals, key=lambda i: st.mean(vals[i]))
            ties = [tried[i]["set"] for i in vals if i != top and lead(vals[top], vals[i], 0.05 / len(vals) / (len(vals) - 1))[2] <= 0]
            if tried[top]["fresh"].get("holds", 1) < 1:  # near its limit a claim often holds by luck: look again, on twice as many
                tried[top]["fresh"] = summary(got[top] + m.many([arm], seeds[2 * n:], tried[top]["set"])[arm], spec)
            pick = tried[top] if meets(tried[top]["fresh"]) else None
            vals.pop(top)
    out = {"question": spec["question"], "grid": [{"set": o, **{k: s[k] for k in ("mean", "sd", "p10", "min", "holds") if k in s}} for o, s in rows],
           "pick": pick, "not_separable_from": ties, "tried_on_fresh_seeds": len(tried), "need": need if spec.get("holds") else None, "arm": None if "arm" in grid else arm, "runs": m.runs}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for o, s in rows:
        print(f"{o}  {spec['metric']} {short(s['mean'])} (sd {short(s['sd'], 2)}, worst {short(s['max' if sign < 0 else 'min'])})" + (f"  holds {s['holds']:.0%}" if "holds" in s else ""))
    if len(rows) > 1 and idle:
        print("every setting gives exactly the same output, so none of them may be wired into the model")
    if n > 1 and not m.fixed and not m.lucky:
        print("every seed gives exactly the same output, so {seed} may not reach the generator")
    if pick:
        f, t = pick["fresh"], tried[0]
        if t is not pick:
            print(f"{t['set']} looked best first" + (f" ({short(t['first']['mean'])}) but gave {short(t['fresh']['mean'])}" if meets(t["fresh"]) else f", but the claim held in only {t['fresh']['holds']:.1%} of the runs") + " on fresh seeds")
        print(f"pick {pick['set']}: " + ("" if m.fixed else f"on {f['n']} fresh seeds ") + f"{spec['metric']} {short(f['mean'])}" + (f" ± {short(f['half95'], 2)}" if f["sd"] else "") +
              (f", holds {f['holds']:.1%} ({f['holds95'][0]:.0%} to {f['holds95'][1]:.0%}), needs {need:.0%}" if "holds95" in f else ""))
        if ties:
            print(f"not separable from {', '.join(map(str, ties))} on these seeds")
        if edge and pick["set"][edge] == (max if a.largest else min)(grid[edge]):
            print(f"{edge}={pick['set'][edge]} is the {end} value tried, so the limit may lie beyond it")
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
