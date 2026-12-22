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
