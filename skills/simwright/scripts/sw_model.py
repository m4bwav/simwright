"""The model that sw.py checks: how it is started, what it prints, and the rules over its numbers."""
import ast
import contextlib
import functools
import json
import math
import operator
import os
import pathlib
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

WORKERS = max(2, min(24, (os.cpu_count() or 4) - 2))
DUST = 1e-12  # what adding up floating-point numbers leaves behind, as a share of their size


class Bad(Exception):
    """Input the tool refuses (exit 2)."""


def label(arm):
    return "" if arm is None else f"{arm}: "


# ---------- rules over numbers ----------

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.Mod: operator.mod, ast.Pow: operator.pow, ast.USub: operator.neg, ast.Not: operator.not_,
       ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
       ast.Eq: operator.eq, ast.NotEq: operator.ne}
NEAR = {ast.LtE: True, ast.GtE: True, ast.Eq: True, ast.NotEq: False}  # what these say when only dust is between two numbers
parse = functools.lru_cache(maxsize=None)(lambda text: ast.parse(text, mode="eval").body)


def evaluate(text, names, size=0.0, rest=1.0):
    """Arithmetic and comparisons over names. >=, <=, == and != take two numbers for equal when only rounding
    dust is between them, measured by the largest number the rule names, now or before (`size`). Beside a zero, numbers that never
    were more than dust of the others (`rest`) are dust too: unmet >= 0, where unmet = need - eaten."""
    def go(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float, bool)):
            return float(n.value)  # as a whole number of any length, 9 ** 9 ** 9 would never be done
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


def printed(x):
    """A setting as a model prints it back. Options are often written as text, and "8000" comes back as 8000."""
    try:
        return float(x)
    except (TypeError, ValueError, OverflowError):
        return x


def differing(x, y, changed, spec, rule="", but=(), step=False):
    """The numbers in which two lists of runs differ. Many models print their settings back, so a number that goes from a setting's
    old value to its new one (the pairs in `changed`) does not count, unless the metric or a rule asks for it. Nor does a `step`
    in another unit: minutes for hours, or steps a day."""
    asked = {spec["metric"], *names_in(spec.get("holds")), *names_in(rule)}
    changed = [*changed, *((printed(p), printed(q)) for p, q in changed)]

    def echo(p, q):
        return (p, q) in changed or step and p and q and any(math.isclose(p * a, q * b, rel_tol=0.01) for old, new in changed for a, b in ((new, old), (old, new)))
    return {k for p, q in zip(x, y) for k in {*p, *q} if p.get(k) != q.get(k) and k not in but and (k in asked or not echo(p.get(k), q.get(k)))}


# ---------- running the model ----------

def words(command):
    """A command line as its words. On Windows a backslash separates folders, so it stays."""
    lex = shlex.shlex(command, posix=True)
    lex.whitespace_split, lex.commenters, lex.escape = True, "", "" if os.name == "nt" else "\\"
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


if os.name == "nt":
    import ctypes
    KERNEL, NT = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    KERNEL.CreateJobObjectW.restype = ctypes.c_void_p


def tie(job, *limits):
    """What Windows does with a job, a run and all that it starts, when sw.py is gone."""
    KERNEL.SetInformationJobObject(job, 9, (ctypes.c_uint32 * 36)(*limits), 144 if sys.maxsize > 2 ** 32 else 112)


def stop(pid, job):
    """Stop a run and everything it started: a child left alive would hold the pipe open."""
    if os.name == "nt":
        return KERNEL.TerminateJobObject(job, 1) or subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    family, rows = {pid}, []  # its group, which a child stays in when its parent ends, and what went to another group, as `timeout` does
    with contextlib.suppress(OSError, ValueError):  # a small container has no ps
        rows = [[*map(int, r.split())] for r in subprocess.run(["ps", "-A", "-o", "pid=", "-o", "ppid=", "-o", "pgid="], capture_output=True, text=True).stdout.splitlines()]
    for _ in range(20):  # generations
        family |= {one for one, *links in rows if family & {*links}}
    for one in (-pid, *family):
        with contextlib.suppress(OSError):
            os.kill(one, signal.SIGKILL)


def start(parts, folder, limit):
    """Run a command to its end, or stop all of it at the limit. What outlives a run that ends by itself
    lives on: it may be a build server."""
    nt, job, guard = os.name == "nt", None, None
    p = subprocess.Popen(parts, cwd=folder, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", start_new_session=True, creationflags=4 * nt)  # 4: asleep until it is in its job, or a child could be born outside
    try:
        if nt:
            job = ctypes.c_void_p(KERNEL.CreateJobObjectW(None, None))
            tie(job, 0, 0, 0, 0, 0x2000)  # stop what is in it
            job = job if KERNEL.AssignProcessToJobObject(job, ctypes.c_void_p(p._handle)) else None
            NT.NtResumeProcess(ctypes.c_void_p(p._handle))
        else:  # the same without jobs: a shell that waits for a word from us, and hears it when we are gone
            with contextlib.suppress(OSError):  # the smallest containers have none
                guard = subprocess.Popen(["sh", "-c", f"read x || kill -9 -{p.pid}"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        out, err = p.communicate(timeout=limit)
    except BaseException:
        stop(p.pid, job)
        with contextlib.suppress(subprocess.TimeoutExpired, OSError, ValueError):
            p.communicate(timeout=5)
        raise
    finally:
        if nt:
            tie(job)  # let it be
            KERNEL.CloseHandle(job)
        elif guard:
            guard.communicate(b"\n")
    return p.returncode, out, err


def stamps(folder):
    """When the files and folders near the trust file last changed."""
    out = {}
    for f in [folder, *folder.glob("*"), *folder.glob("*/*")]:
        with contextlib.suppress(OSError):
            out[f] = f.stat().st_mtime_ns, f.stat().st_size
    return out


class Model:
    def __init__(self, spec, folder):
        self.spec, self.folder = spec, folder
        self.fixed = isinstance(spec.get("seeds"), str)  # no randomness, says the author: two runs must agree
        self.workers = spec.get("workers", WORKERS)
        self.base = dict(spec.get("params", {}))
        self.asks = [spec["metric"]], [spec["holds"]] if spec.get("holds") else []
        self.nulls, self.settings, self.lock = Counter(), set(), threading.Lock()
        self.runs, self.moved, self.real = 0, set(), set()  # the printed numbers that another seed has changed in any run, and by more than dust
        for s in spec.get("steps") or []:
            if self.base.setdefault(s["param"], s["value"]) != s["value"]:
                raise Bad(f"step '{s['param']}' is {s['value']} under \"steps\" but {self.base[s['param']]} under \"params\"; leave it out of params")
        rules = names_in(" ".join([*self.asks[1], *(e["expect"] for e in spec.get("extremes") or []), *(spec.get("always") or [])]))
        for k in self.base:
            if f"{{{k}}}" not in f"{spec['run']} {spec.get('trace_args')}" and k not in rules and not k.startswith("_"):
                raise Bad(f"'{k}' never reaches the model: \"run\" has no {{{k}}}")

    def run(self, arm, seed, trace=None, over=None, asks=None):
        """`asks`: the metrics and the rules these runs are for, if not the metric and "holds"."""
        over, (metrics, rules) = over or {}, asks or self.asks
        for name in {"seed", "trace"} & {*over}:
            raise Bad(f"'{name}' is filled in for each run and cannot be varied; give the model's own setting another name in \"run\"")
        vals = {**self.base, **({} if arm is None else {"arm": arm}), **over, "seed": seed}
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
        for name in [k for k in over if k not in used]:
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
                for k in [k for k in metrics if k not in nums]:
                    raise Bad(f"metric '{k}' is not in the output; it has {sorted(nums)}")
                for rule in [r for r in rules if not set(names_in(r)) & set(nums)]:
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
            moved = set().union(*(differing(rows, [r], [(use[0], s)], self.spec) for r, s in zip(rows, use)))
            self.moved |= moved
            self.real |= {k for k in moved if len({f"{r.get(k, 0):.9g}" for r in rows}) > 1}
            if self.fixed and moved:
                raise Bad(f"\"seeds\" says why there is no randomness ({self.spec['seeds']}), but {label(a)}two runs give different results: {rows[0]} and {rows[1]}")
        return {a: rows[:1] * len(seeds) for a, rows in out.items()} if self.fixed else out
