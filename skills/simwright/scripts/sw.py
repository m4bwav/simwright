#!/usr/bin/env python3
"""sw.py: can this simulation be trusted? Python 3.9+, standard library only.

  new DIR --kind agents|flows|events   one-file model plus a trust.json that passes
  check trust.json [--out DIR]         run every declared check, write report.json and report.md
  ledger TRACE.csv --stock S --in a,b --out c,d   first row where a total stops balancing
  sweep trust.json --set k=1,2,3 [--set ...]      grid over seeds, winner confirmed on fresh seeds
  known [NAME k=v ...]                 analytic answers to test a model against

The model is any command that prints a JSON object of numbers on its last JSON line.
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
import statistics as st
import subprocess
import sys
import tempfile
import time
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


# ---------- known answers ----------

def erlang_c(lam, mu, c):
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
    "queue_busy": (lambda lam, mu, c=1: lam / (c * mu), "share of time a server is busy: lam mu [c]"),
    "logistic": (lambda r, k, n0, t: k / (1 + (k - n0) / n0 * math.exp(-r * t)), "logistic growth at time t: r k n0 t"),
    "lotka_period": (lambda a, g: 2 * math.pi / math.sqrt(a * g), "predator-prey period for small swings: a (prey birth) g (predator death)"),
    "lotka_v": (lambda a, b, g, d, x, y: d * x - g * math.log(x) + b * y - a * math.log(y), "predator-prey constant of motion: a b g d x y"),
    "sir_final": (sir_final, "share ever infected: r0 [s0]"),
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


# ---------- running the model ----------

class Model:
    def __init__(self, spec, folder):
        self.spec, self.folder = spec, folder
        self.base = dict(spec.get("params", {}))
        for s in spec.get("steps") or []:
            self.base.setdefault(s["param"], s["value"])
        self.runs = 0

    def run(self, arm, seed, trace=None, **over):
        vals = {**self.base, **over, "seed": seed}
        if arm is not None:
            vals["arm"] = arm
        cmd = self.spec["run"]
        parts = shlex.split(cmd) if isinstance(cmd, str) else list(cmd)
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
        if parts[0] in ("python", "python3"):
            parts[0] = sys.executable
        self.runs += 1
        try:
            r = subprocess.run(parts, cwd=self.folder, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", stdin=subprocess.DEVNULL, timeout=self.spec.get("timeout", 120))
        except FileNotFoundError:
            raise Bad(f"cannot start {parts[0]}")
        except subprocess.TimeoutExpired:
            raise Bad(f"the model ran past {self.spec.get('timeout', 120)} s: {' '.join(parts)}")
        for line in reversed(r.stdout.splitlines()):
            if line.strip().startswith("{"):
                try:
                    got = json.loads(line)
                except ValueError:
                    continue
                nums = {k: float(v) for k, v in got.items() if isinstance(v, (int, float, bool))}
                for k, v in vals.items():  # inputs can be named in "holds" and "expect"
                    if k in used and k not in nums and k not in ("seed", "trace") and isinstance(v, (int, float)):
                        nums[k] = float(v)
                return nums
        raise Bad(f"no JSON line from: {' '.join(parts)}\n{r.stderr[-600:]}")

    def many(self, arms, seeds, **over):
        jobs = [(a, s) for a in arms for s in seeds]
        with ThreadPoolExecutor(WORKERS) as ex:
            got = list(ex.map(lambda j: self.run(j[0], j[1], **over), jobs))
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


def verdict(runs, spec):
    """The conclusion the model supports: the leading arm with ties, and whether the claim holds."""
    sums = {a: summary(r, spec) for a, r in runs.items()}
    sign = -1 if spec.get("better", "higher") == "lower" else 1
    by_rate = bool(spec.get("holds")) and "metric_first" not in spec and len({round(s["holds"], 9) for s in sums.values()}) > 1

    def score(rows):
        return [float(bool(evaluate(spec["holds"], r))) for r in rows] if by_rate else [sign * x for x in values(rows, spec["metric"])]
    scores = {a: score(r) for a, r in runs.items()}
    top = max(scores, key=lambda a: st.mean(scores[a]))
    ties = []
    for a, v in scores.items():
        d = [x - y for x, y in zip(scores[top], v)]
        half = t95(len(d)) * st.stdev(d) / math.sqrt(len(d)) if len(d) > 1 else 0
        if a != top and st.mean(d) <= half:
            ties.append(a)
    need = spec.get("need", 0.95)
    claim = {a: s["holds"] >= need for a, s in sums.items()} if spec.get("holds") else {}
    return {"best": top, "ties": ties, "judged_by": "holds" if by_rate else spec["metric"], "claim": claim, "arms": sums}


# ---------- checks ----------

def balance(rows, led):
    """First row where stock change differs from in minus out."""
    names = [led["stock"]] + led.get("in", []) + led.get("out", [])
    if not rows:
        raise Bad("the trace is empty")
    for n in names:
        if n not in rows[0]:
            raise Bad(f"trace has no column '{n}'; it has {list(rows[0])}")
    label = list(rows[0])[0]
    bad, prev = [], led.get("start")
    for i, r in enumerate(rows):
        x = {n: float(r[n] or 0) for n in names}
        if prev is not None:
            gap = x[led["stock"]] - prev - sum(x[n] for n in led.get("in", [])) + sum(x[n] for n in led.get("out", []))
            size = max(1.0, abs(prev), *(abs(v) for v in x.values()))
            if abs(gap) > led.get("tol", 1e-6) * size:
                bad.append({"row": i + 1, label: r[label], "gap": round(gap, 6)})
        prev = x[led["stock"]]
    return bad


def read_csv(path):
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    except OSError as e:
        raise Bad(f"cannot read the trace: {e}")


def moved(a, b, tol):
    gap = abs(a["mean"] - b["mean"])
    noise = 4 * math.sqrt(a["sd"] ** 2 / a["n"] + b["sd"] ** 2 / b["n"])
    return gap > max(tol * max(abs(a["mean"]), abs(b["mean"])), noise, 1e-12)


def differs(old, new, tol, means=True):
    """Reasons the conclusion of two verdicts is not the same; means=False ignores a mean that moved."""
    why = []
    if old["best"] not in [new["best"]] + new["ties"] or new["best"] not in [old["best"]] + old["ties"]:
        why.append(f"best goes from {old['best']} to {new['best']}")
    for a in old["claim"]:
        if old["claim"][a] != new["claim"][a]:
            x, y = old["arms"][a], new["arms"][a]
            if x["holds95"][1] < y["holds95"][0] or y["holds95"][1] < x["holds95"][0]:
                why.append(f"{label(a)}claim holds in {x['holds']:.0%} of runs, then {y['holds']:.0%}")
    for a in old["arms"]:
        if means and moved(old["arms"][a], new["arms"][a], tol):
            why.append(f"{label(a)}mean goes from {old['arms'][a]['mean']:.4g} to {new['arms'][a]['mean']:.4g}")
    return why


def label(arm):
    return "" if arm is None else f"{arm}: "


def halve(value, times, kind):
    v = value / 2 ** times if kind != "per" else value * 2 ** times
    return int(v) if float(v).is_integer() else v


def run_checks(spec, folder):
    spec = {k: v for k, v in spec.items() if not (k in SKIPPABLE and isinstance(v, str))}
    m = Model(spec, folder)
    arms, seeds = spec.get("arms") or [None], range(spec.get("first_seed", 1), spec.get("first_seed", 1) + spec.get("seeds", 30))
    tol, res = spec.get("tol", 0.05), {}
    began = time.time()
    m.run(arms[0], seeds[0])
    one = time.time() - began
    n = len(seeds)
    varied = sum(2 for _ in spec.get("steps") or []) + len((spec.get("order") or {}).get("values", [])) + 1
    total = len(arms) * n * varied + len(arms) * (2 + 3 * bool(spec.get("trace_args")) + 3 * len(spec.get("extremes") or [])) + n * len(spec.get("known") or [])
    guess = total * one * (1.5 if spec.get("steps") else 1) / WORKERS
    print(f"about {total} runs at {one:.2g} s each, roughly {guess:.0f} s" + ("; use --seeds 6 while drafting, or speed the model up" if guess > 60 else ""), file=sys.stderr, flush=True)
    base_runs = m.many(arms, seeds)
    base = verdict(base_runs, spec)

    again = m.many(arms, list(seeds)[:2])
    same = all(again[a] == base_runs[a][:2] for a in arms)
    res["repeat"] = {"pass": same, "says": "same seed, same result" if same else "the same seed gives different results: look for an unseeded generator, set or dict order, or the clock"}

    spread = all(s["n"] >= 20 for s in base["arms"].values()) or all(s["sd"] == 0 for s in base["arms"].values())
    fixed = all(r == rows[0] for rows in base_runs.values() for r in rows)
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
                levels.append((v, verdict(m.many(arms, seeds, **{s["param"]: v}), spec)))
            if len(levels) < 2:
                raise Bad(f"step '{s['param']}' = {s['value']} cannot be halved as a whole number")
            why = differs(base, levels[-1][1], tol)
            still = differs(levels[-2][1], levels[-1][1], tol) if len(levels) > 2 else why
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
            jobs = [(a, s, os.path.join(tmp, f"{i}.csv")) for i, (a, s) in enumerate((a, s) for a in arms for s in list(seeds)[:3])]
            with ThreadPoolExecutor(WORKERS) as ex:
                list(ex.map(lambda j: m.run(j[0], j[1], trace=j[2]), jobs))
            for a, s, path in jobs:
                rows = read_csv(path)
                for led in spec.get("ledgers", []):
                    bad = balance(rows, led)
                    if bad:
                        leaks.append({"arm": a, "seed": s, "stock": led["stock"], "first": bad[0], "rows": len(bad), "total": round(sum(b["gap"] for b in bad), 4)})
                for rule in spec.get("always", []):
                    for j, r in enumerate(rows):
                        nums = {k: float(v) for k, v in r.items() if re.fullmatch(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?|[-+]?(nan|inf)", v or "")}
                        if not evaluate(rule, nums):
                            broken.append({"arm": a, "seed": s, "rule": rule, "row": j + 1, list(r)[0]: r[list(r)[0]]})
                            break
        if spec.get("ledgers"):
            res["ledger"] = {"pass": not leaks, "says": "every total balances at every row" if not leaks else "LEAK: " + "; ".join(
                f"{label(l['arm'])}seed {l['seed']}: {l['stock']} is off by {l['first']['gap']:+g} first at row {l['first']['row']} ({', '.join(f'{k} {v}' for k, v in l['first'].items() if k not in ('row', 'gap'))}), {l['rows']} rows, {l['total']:+g} in all" for l in leaks[:6]), "leaks": leaks}
        if spec.get("always"):
            res["always"] = {"pass": not broken, "says": "row rules hold" if not broken else "; ".join(f"{label(b['arm'])}\"{b['rule']}\" breaks at row {b['row']} (seed {b['seed']})" for b in broken[:6])}

    if spec.get("extremes"):
        fails = []
        for e in spec["extremes"]:
            for a, got_all in m.many(e.get("arms", arms), list(seeds)[:3], **e["set"]).items():
                for got in got_all:
                    if not evaluate(e["expect"], got):
                        fails.append(f"{label(a)}{e['set']} should give {e['expect']}, got {got}")
                        break
        res["extremes"] = {"pass": not fails, "says": f"{len(spec['extremes'])} extreme cases behave" if not fails else "; ".join(fails)}

    if spec.get("order"):
        o, why, note = spec["order"], [], []
        decided = bool(base["claim"]) or len(arms) > 1  # otherwise the mean itself is the answer
        for v in o["values"]:
            other = verdict(m.many(arms, seeds, **{o["param"]: v}), spec)
            hard = differs(base, other, tol, means=not decided)
            why += [f"{o['param']}={v}: {w}" for w in hard]
            note += [f"{o['param']}={v}: {w}" for w in differs(base, other, tol) if w not in hard]
        res["order"] = {"pass": not why, "says": ("the conclusion holds in every order" if not why else "the order agents act in changes the conclusion: " + "; ".join(why)) +
                        ("; numbers do move, so list the order as an assumption: " + "; ".join(note) if note else "")}

    if spec.get("known"):
        fails, good = [], []
        for k in spec["known"]:
            want = known_value(k["answer"], k["args"]) if "answer" in k else k["value"]
            v = values(m.many([k.get("arm", arms[0])], seeds, **k.get("set", {}))[k.get("arm", arms[0])], k["metric"])
            se = st.stdev(v) / math.sqrt(len(v)) if len(v) > 1 else 0
            room = max(4 * se, k.get("tol", 0.01) * abs(want))
            line = f"{k['metric']} {st.mean(v):.5g} against {want:.5g} ({k.get('answer', k.get('source', 'given'))}), allowed {room:.2g}"
            if se and 4 * se > 0.25 * abs(want):
                line += "; the runs are too noisy for this to mean much"
            (good if abs(st.mean(v) - want) <= room else fails).append(line)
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
    known = {"question", "run", "metric", "better", "holds", "need", "arms", "params", "seeds", "first_seed", "steps", "tol",
             "trace_args", "ledgers", "always", "extremes", "order", "known", "assumptions", "files", "timeout"}
    odd = [k for k in spec if k not in known and not k.startswith("_")]
    if odd:
        raise Bad(f"{p.name} has unknown keys {odd}; known keys are {sorted(known)}")
    if "{seed}" not in (spec["run"] if isinstance(spec["run"], str) else " ".join(spec["run"])):
        raise Bad("\"run\" has no {seed}: make the seed settable first")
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
           "result": base, "result_at_smaller_step": settled if settled is not base else None, "assumptions": spec.get("assumptions", []),
           "runs": m.runs, "seeds": spec.get("seeds", 30), "files": hashes, "python": sys.version.split()[0]}
    out = pathlib.Path(a.out) if a.out else folder
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8")
    lines = [f"# {word}", "", f"Question: {spec['question']}", "", "| Check | Result | What it says |", "|---|---|---|"]
    lines += [f"| {c} | {'pass' if res[c]['pass'] else '**FAIL**'} | {res[c]['says']} |" for c in CHECKS if c in res]
    lines += [f"| {c} | not run | {w} |" for c, w in skipped.items()]
    many = len(base["arms"]) > 1

    def block(title, v):
        lead = f"- Best: {v['best']}" + (f", not separable from {', '.join(map(str, v['ties']))}" if v["ties"] else "") + f" (judged by {v['judged_by']})"
        return ["", f"## {title}", ""] + ([lead] if many else []) + [f"- {x}" for x in say(v, spec)]
    lines += block("Result as the model stands", base)
    if settled is not base:
        lines += block("Result at the smaller step", settled)
    lines += ["", "## Assumptions", ""] + ([f"- {x}" for x in spec.get("assumptions", [])] or ["- none listed: add them to trust.json"])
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
    m = Model(spec, folder)
    arm = a.arm if a.arm is not None else (spec.get("arms") or [None])[0]
    n, first = a.seeds or spec.get("seeds", 30), spec.get("first_seed", 1)
    rows, sign = [], -1 if spec.get("better") == "lower" else 1
    for combo in itertools.product(*grid.values()):
        over = dict(zip(grid, combo))
        rows.append((over, summary(m.many([arm], range(first, first + n), **over)[arm], spec)))
    need = spec.get("need", 0.95)
    if a.largest:
        if not spec.get("holds"):
            raise Bad("--largest needs \"holds\" in the spec: what must stay true")
        ok = [r for r in rows if r[1]["holds"] >= need]
        order = sorted(ok, key=lambda r: r[0][a.largest], reverse=True)
    else:
        order = sorted(rows, key=lambda r: (r[1].get("holds", 0) >= need, sign * r[1]["mean"]), reverse=True)
    pick, tried = None, []
    for over, s in order[:5]:
        fresh = summary(m.many([arm], range(first + 100000, first + 100000 + 2 * n), **over)[arm], spec)
        tried.append({"set": over, "first": s, "fresh": fresh})
        if "holds" not in fresh or fresh["holds"] >= need:
            pick = tried[-1]
            break
    out = {"question": spec["question"], "grid": [{"set": o, **{k: s[k] for k in ("mean", "sd", "p10", "min", "holds") if k in s}} for o, s in rows],
           "pick": pick, "tried_on_fresh_seeds": len(tried), "need": need if spec.get("holds") else None, "runs": m.runs}
    if a.json:
        pathlib.Path(a.json).write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    for o, s in rows:
        print(f"{o}  {spec['metric']} {s['mean']:.4g} (sd {s['sd']:.2g}, worst {s['min']:.4g})" + (f"  holds {s['holds']:.0%}" if "holds" in s else ""))
    if pick:
        f = pick["fresh"]
        print(f"pick {pick['set']}: on {f['n']} fresh seeds {spec['metric']} {f['mean']:.4g}" + (f", holds {f['holds']:.1%} (needs {need:.0%})" if "holds" in f else ""))
        return 0
    print(f"no setting holds in {need:.0%} of runs" + (" once tried on fresh seeds" if tried else ""))
    return 1


def cmd_known(a):
    if not a.name:
        for k, (_, d) in KNOWN.items():
            print(f"{k:14} {d}")
        return 0
    print(json.dumps({"answer": a.name, "value": known_value(a.name, {k: float(v) for k, v in (x.split("=") for x in a.args)})}))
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
    c.add_argument("--seeds", type=int); c.add_argument("--largest", metavar="PARAM", help="largest value of PARAM that still holds"); c.add_argument("--json"); c.set_defaults(f=cmd_sweep)
    c = sub.add_parser("known"); c.add_argument("name", nargs="?"); c.add_argument("args", nargs="*"); c.set_defaults(f=cmd_known)
    a = p.parse_args(argv)
    try:
        return a.f(a)
    except Bad as e:
        print(f"sw.py: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
