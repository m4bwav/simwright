"""Run every command the wiki shows against a released copy, in a scratch folder.

usage: python 2026-12-21-wiki-verify.py RELEASE_CLONE EMPTY_SCRATCH_DIR
Paths are printed relative; the scratch folder is masked as <folder>.
"""
import json, os, pathlib, shutil, subprocess, sys

rel, work = (pathlib.Path(p).resolve() for p in sys.argv[1:3])
sys.stdout.reconfigure(encoding="utf-8", newline="\n")
SW = rel / "skills/simwright/scripts/sw.py"
ENV = {**os.environ, "PYTHONUTF8": "1", "COLUMNS": "100"}


def case(name, command):
    args = [sys.executable if a == "python" else str(SW) if a == "sw.py" else a for a in command.split(" ")]
    r = subprocess.run(args, cwd=work, env=ENV, capture_output=True, text=True, encoding="utf-8")
    text = (r.stdout + r.stderr).replace(str(work), "<folder>").replace(str(SW), "sw.py").replace(chr(92), "/").rstrip()
    print(f"### {name}\n$ {command}\n{text}\nexit {r.returncode}\n")


LEAK = {"question": "How many of 12 settlers live through 112 days with two farms?",
        "run": "python colony.py --farms 2 --seed {seed}", "metric": "survivors",
        "steps": "one step is one day of eating", "seeds": 30, "trace_args": ["--trace", "{trace}"],
        "ledgers": [{"stock": "store", "in": ["harvested"], "out": ["eaten", "spoiled"], "start": 120}]}
shutil.copy(rel / "tests/fixtures/leak/colony.py", work / "colony.py")
for file, change in (("leak", {}), ("typo", {"ledger": []}), ("noseed", {"run": "python colony.py"}), ("nometric", {"metric": "alive"})):
    (work / f"{file}.json").write_text(json.dumps({**LEAK, **change}, indent=1), encoding="utf-8")

case("version", "python --version")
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
