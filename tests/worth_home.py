"""Lay out a copy of the plugin for a with-and-without comparison: the skill, and only the cases a script can grade.

python tests/worth_home.py OUT
python <evergreen>/scripts/evergreen.py worth OUT/skills/simwright --ab --runs 3 --out RESULTS

What the cases expect is left out of the copy. The pattern a script grades by stays in its evals.json, so check in the
traces that no run opened the evals folder."""
import json
import pathlib
import shutil
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEEP = ("id", "kind", "prompt", "fixture", "evidence", "tools", "max_turns")


def main(out):
    out = pathlib.Path(out).resolve()
    if out.exists():
        sys.exit(f"{out} exists already")
    skip = shutil.ignore_patterns("evals", "__pycache__")
    shutil.copytree(ROOT / ".claude-plugin", out / ".claude-plugin")
    shutil.copytree(ROOT / "skills" / "simwright", out / "skills" / "simwright", ignore=skip)
    evals = out / "skills" / "simwright" / "evals"
    cases = [c for c in json.loads((ROOT / "skills/simwright/evals/evals.json").read_text(encoding="utf-8"))["evals"] if isinstance(c.get("evidence"), dict)]
    for c in cases:
        if c.get("fixture"):
            shutil.copytree(ROOT / "tests" / "fixtures" / c["fixture"], evals / "fixtures" / c["fixture"], ignore=skip)
    evals.mkdir(exist_ok=True)
    for f in (ROOT / "tests" / "checks").glob("*.py"):
        shutil.copy2(f, evals)
    (evals / "evals.json").write_text(json.dumps({"skill": "simwright", "evals": [{k: c[k] for k in KEEP if c.get(k) is not None} for c in cases]}, indent=1) + "\n", encoding="utf-8")
    print(f"{len(cases)} cases in {out}: {', '.join(c['id'] for c in cases)}")


if __name__ == "__main__":
    main(sys.argv[1])
