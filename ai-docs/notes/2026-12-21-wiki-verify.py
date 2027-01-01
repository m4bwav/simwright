"""Run every command the wiki shows against a released copy, in a scratch folder.

usage: python 2026-12-21-wiki-verify.py RELEASE_CLONE EMPTY_SCRATCH_DIR
Paths are printed relative; the scratch folder is masked as <folder>.
"""
import json, os, pathlib, shutil, subprocess, sys

rel, work = (pathlib.Path(p).resolve() for p in sys.argv[1:3])
sys.stdout.reconfigure(encoding="utf-8", newline="\n")
SW = rel / "skills/simwright/scripts/sw.py"
ENV = {**os.environ, "PYTHONUTF8": "1", "COLUMNS": "100"}
NODE = shutil.which("node")


def case(name, command):
    args = [{"python": sys.executable, "sw.py": str(SW), "node": NODE}.get(a, a) for a in command.split(" ")]
    r = subprocess.run(args, cwd=work, env=ENV, capture_output=True, text=True, encoding="utf-8")
    text = (r.stdout + r.stderr).replace(str(work), "<folder>").replace(str(SW), "sw.py").replace(NODE, "node").replace(sys.executable, "python").replace(chr(92), "/").rstrip()
    print(f"### {name}\n$ {command}\n{text}\nexit {r.returncode}\n")


LEAK = {"question": "How many of 12 settlers live through 112 days with one farm?",
        "run": "python colony.py --farms 1 --seed {seed}", "metric": "survivors",
        "steps": "one step is one day of eating", "seeds": 30, "trace_args": ["--trace", "{trace}"],
        "ledgers": [{"stock": "store", "in": ["harvested"], "out": ["eaten", "spoiled"], "start": 120}]}
shutil.copy(rel / "tests/fixtures/leak/colony.py", work / "colony.py")
for file, change in (("leak", {}), ("typo", {"ledger": []}), ("noseed", {"run": "python colony.py"}), ("nometric", {"metric": "alive"})):
    (work / f"{file}.json").write_text(json.dumps({**LEAK, **change}, indent=1), encoding="utf-8")

# The JavaScript port of the flows template, and the same model with one fault at a time.
flows = json.loads((rel / "skills/simwright/templates/flows/trust.json").read_text(encoding="utf-8"))
(work / "js").mkdir()
shutil.copy(rel / "tests/fixtures/js/model.mjs", work / "js/model.mjs")
run = flows["run"].replace("python model.py", "node model.mjs")
for file, change in (("trust", {}), ("null", {"run": run + " --fault null"}), ("comma", {"run": run + " --fault comma"}),
                     ("noprogram", {"run": run.replace("node ", "")}), ("nowhere", {"run": run.replace("node model.mjs", "bin/model.exe")})):
    (work / f"js/{file}.json").write_text(json.dumps({**flows, "run": run, "files": ["model.mjs"], **change}, indent=1), encoding="utf-8")
(work / "endless.py").write_text("while True:\n    pass\n", encoding="utf-8")
(work / "endless.json").write_text(json.dumps({"question": "q", "run": "python endless.py {seed}", "metric": "x", "timeout": 2}), encoding="utf-8")


# What a report says when a step is too big, when luck hides a change, and when a setting does nothing.
(work / "faults").mkdir()
shutil.copy(rel / "skills/simwright/templates/flows/model.py", work / "faults/model.py")
shutil.copy(rel / "tests/fixtures/js/model.mjs", work / "faults/model.mjs")
(work / "faults/deaf.py").write_text("import json, random, sys\nseed, dt = int(sys.argv[1]), float(sys.argv[2])\nprint(json.dumps({'stock': 100 + random.Random(seed).gauss(0, 5)}))\n", encoding="utf-8")
(work / "faults/noisy.py").write_text("import json, random, sys\nprint(json.dumps({'profit': random.Random(' '.join(sys.argv)).gauss(100, 60)}))\n", encoding="utf-8")
(work / "faults/notes.py").write_text("import json, random, sys\nopen('notes.txt', 'w').write(sys.argv[1])\nprint(json.dumps({'stock': random.Random(open('notes.txt').read()).gauss(100, 5)}))\n", encoding="utf-8")
(work / "faults/crash.py").write_text("import sys\nsys.exit('no such village' if sys.argv[1] == '3' else print('{\"stock\": %s}' % sys.argv[1]))\n", encoding="utf-8")
short = {"question": "q", "run": "python deaf.py {seed} {dt}", "metric": "stock", "steps": [{"param": "dt", "value": 1.0}], "ledgers": "no stock is kept"}
for file, spec in (("bigstep", {**flows, "run": flows["run"] + " --method euler", "steps": [{"param": "dt", "value": 4}], "known": "tested at a small step", "extremes": "tested at a small step"}),
                   ("unseeded", {**flows, "run": run + " --fault unseeded", "files": ["model.mjs"]}),
                   ("unwired", {**flows, "run": flows["run"].replace(" --dt {dt}", "")}),
                   ("deaf", short), ("noisy", {**short, "run": "python noisy.py {seed} {dt}", "metric": "profit"}),
                   ("notes", {**short, "run": "python notes.py {seed}", "steps": "nothing is stepped"}),
                   ("crash", {**short, "run": "python crash.py {seed}", "steps": "nothing is stepped"}),
                   ("percent", {**short, "tol": 5})):
    (work / f"faults/{file}.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")

case("version", "python --version")
case("node-version", "node --version")
for kind in ("agents", "flows", "events"):
    case(f"new-{kind}", f"python sw.py new {kind} --kind {kind}")
    case(f"check-{kind}", f"python sw.py check {kind}/trust.json")
case("new-again", "python sw.py new agents --kind agents")
case("model", "python flows/model.py --seed 1")
case("trace", "python colony.py --farms 1 --seed 1 --trace trace.csv")
case("ledger", "python sw.py ledger trace.csv --stock store --in harvested --out eaten,spoiled --start 120")
case("leak-check", "python sw.py check leak.json")
case("sweep", "python sw.py sweep flows/trust.json --set harvest=0.2,0.3,0.4,0.5,0.6 --largest harvest")
case("known", "python sw.py known")
case("known-queue", "python sw.py known queue_wait lam=0.5 mu=1")
case("known-sir", "python sw.py known sir_final r0=2")
case("known-rush", "python sw.py known rush_wait n=2000 cap=40 early=0.5 late=2 wait=1")
case("known-bus", "python sw.py known random_wait gap=10 cv=0.8")
case("err-typo", "python sw.py check typo.json")
case("err-noseed", "python sw.py check noseed.json")
case("err-nometric", "python sw.py check nometric.json")
case("err-missing", "python sw.py check nothere.json")
case("js-model", "node js/model.mjs --seed 1")
case("js-check", "python sw.py check js/trust.json")
case("err-null", "python sw.py check js/null.json")
case("err-comma", "python sw.py check js/comma.json")
case("err-noprogram", "python sw.py check js/noprogram.json")
case("err-nowhere", "python sw.py check js/nowhere.json")
case("err-endless", "python sw.py check endless.json")
case("sweep-events", "python sw.py sweep events/trust.json --set servers=1,2")

# The smallest number of servers that keeps the wait short, in a busier shop.
events = json.loads((work / "events/trust.json").read_text(encoding="utf-8"))
events["params"]["arrive"] = 1.5
(work / "events/staff.json").write_text(json.dumps({**events, "holds": "wait < 0.5"}, indent=1), encoding="utf-8")
case("sweep-smallest", "python sw.py sweep events/staff.json --set servers=1,2,3,4 --smallest servers")

case("fail-bigstep", "python sw.py check faults/bigstep.json --out faults/bigstep")
case("cannot-tell", "python sw.py check faults/noisy.json --out faults/noisy")
case("fail-unseeded", "python sw.py check faults/unseeded.json --out faults/unseeded")
case("fail-deaf", "python sw.py check faults/deaf.json --out faults/deaf")
case("one-at-a-time", "python sw.py check faults/notes.json --out faults/notes")
case("err-unwired", "python sw.py check faults/unwired.json --out faults/unwired")
case("err-percent", "python sw.py check faults/percent.json --out faults/percent")
case("err-crash", "python sw.py check faults/crash.json --out faults/crash")

# Which rain tank is the cheapest that is hardly ever empty? One option is clear, then none is, then there are no more seeds.
(work / "tank").mkdir()
(work / "tank/tank.py").write_text('''"""The rain tank of a mountain hut, in a season of 120 days."""
import argparse, json, random

a = argparse.ArgumentParser()
a.add_argument("--seed", type=int, default=1)
a.add_argument("--litres", type=float, default=10000)
a.add_argument("--dt", type=float, default=0.25)
p = a.parse_args()
luck, water, empty = random.Random(p.seed), p.litres, 0.0
for day in range(120):
    rain = luck.expovariate(1 / 840) if luck.random() < 0.32 else 0.0
    need = 28 * luck.randint(2, 14)
    for _ in range(round(1 / p.dt)):
        water += (rain - need) * p.dt
        empty += p.dt * (water < 0)
        water = min(p.litres, max(0.0, water))
print(json.dumps({"cost": 400 + 0.11 * p.litres, "empty_days": empty, "left": round(water, 3)}))
''', encoding="utf-8")
(work / "tank/years.py").write_text('''"""The same with the longest dry spell of each year from 1996 to 2025, in days."""
import json, sys

SPELL = [22, 31, 17, 25, 36, 20, 28, 33, 19, 24, 38, 27, 21, 30, 16, 35, 23, 29, 26, 18, 34, 22, 40, 25, 31, 20, 27, 37, 24, 32]
year, litres = int(sys.argv[1]), float(sys.argv[2])
if not 1996 <= year <= 2025:
    sys.exit(f"no weather for {year}")
print(json.dumps({"cost": 400 + 0.11 * litres, "empty_days": max(0, SPELL[year - 1996] - litres / 224)}))
''', encoding="utf-8")
tank = {"question": "Which is the cheapest tank that is never empty in 95 of 100 seasons?", "run": "python tank.py --seed {seed} --litres {arm} --dt {dt}",
        "metric": "cost", "better": "lower", "holds": "empty_days == 0", "steps": [{"param": "dt", "value": 0.25}]}
years = {**tank, "run": "python years.py {seed} {arm}", "steps": "one number a year", "first_seed": 1996, "arms": ["8000", "10000"]}
for file, spec in (("tanks", {**tank, "arms": ["8000", "9000", "10000"]}), ("near", {**tank, "arms": ["8800", "9000"]}), ("small", {**tank, "arms": ["5000", "6000"]}),
                   ("years", years), ("years90", {**years, "need": 0.9})):
    (work / f"tank/{file}.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    case(f"tank-{file}", f"python sw.py check tank/{file}.json --out tank/{file}")
case("tank-near-300", "python sw.py check tank/near.json --out tank/near --seeds 300")

# The same tank when its size never reaches the rules, only the price. Then one that prints nothing but whether it lasted.
source = (work / "tank/tank.py").read_text(encoding="utf-8")
(work / "tank/ignored.py").write_text(source.replace("p.litres, 0.0", "10000, 0.0").replace("min(p.litres", "min(10000"), encoding="utf-8")
(work / "tank/lasted.py").write_text(source[:source.index("print(")] + 'print(json.dumps({"lasted": int(empty == 0)}))' + chr(10), encoding="utf-8")
lasted = {"question": "Does a tank of 10000 litres last the season?", "run": "python lasted.py --seed {seed} --dt {dt}", "metric": "lasted", "steps": tank["steps"]}
for file, spec in (("ignored", {**tank, "run": "python ignored.py --seed {seed} --litres {arm}", "steps": "rain and use are spread evenly over the day", "arms": ["8000", "9000", "10000"]}),
                   ("lasted", lasted)):
    (work / f"tank/{file}.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    case(f"tank-{file}", f"python sw.py check tank/{file}.json --out tank/{file}")
case("sweep-ignored", "python sw.py sweep tank/ignored.json --set arm=8000,10000")

# A program of one's own: the example of the README, then the same with a balance.
shutil.copytree(rel / "tests/fixtures/hens", work / "hens")
case("hens-run", "node hens/hens.js 2 7")
case("hens-check", "python sw.py check hens/trust.json")
case("hens-balance", "python sw.py check hens/balance.json")

# A sweep whose best setting fails on fresh seeds, and one in which none is good enough.
case("sweep-lucky", "python sw.py sweep flows/trust.json --set harvest=0.5,0.51,0.52,0.53,0.54,0.55,0.56 --largest harvest")
case("sweep-none", "python sw.py sweep flows/trust.json --set harvest=0.54,0.55,0.56 --largest harvest")

# The trace of the fish stock with fewer digits: one decimal, two digits, whole numbers.
case("trace-fish", "python flows/model.py --seed 1 --trace fish.csv")
head, *rows = [x.split(",") for x in (work / "fish.csv").read_text(encoding="utf-8").split()]
for file, form in (("one", ".1f"), ("two", ".2g"), ("whole", ".0f")):
    (work / f"{file}.csv").write_text("\n".join([",".join(head)] + [",".join([r[0], *(format(float(x), form) for x in r[1:])]) for r in rows]), encoding="utf-8")
    case(f"ledger-{file}", f"python sw.py ledger {file}.csv --stock fish --in growth --out catch --start 400")

(work / "faults/digits.py").write_text((work / "faults/model.py").read_text(encoding="utf-8").replace(
    "w.writerows(rows)", "w.writerows({k: format(v, '.2g') for k, v in r.items()} for r in rows)"), encoding="utf-8")
(work / "faults/digits.json").write_text(json.dumps({**flows, "run": flows["run"].replace("model.py", "digits.py")}, indent=1), encoding="utf-8")
case("cannot-tell-digits", "python sw.py check faults/digits.json --out faults/digits")

(work / "alone").mkdir()
shutil.copy(SW, work / "alone/sw.py")
case("err-alone", "python alone/sw.py known")
(work / "faults/dose.py").write_text("import json, random, sys\nprint(json.dumps({'dose': random.Random(int(sys.argv[1])).gauss(4e-12, 1e-13)}))\n", encoding="utf-8")
(work / "faults/dose.json").write_text(json.dumps({**short, "run": "python dose.py {seed}", "metric": "dose", "steps": "nothing is stepped"}, indent=1), encoding="utf-8")
case("cannot-tell-scale", "python sw.py check faults/dose.json --out faults/dose")
