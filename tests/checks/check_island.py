"""Does the quota in quota.txt hold in the model that produced it? Runs island.py in the current folder on fresh seeds.
Exit 0: it holds in 9 of 10 runs or better, and half as much again does not (so it is near the largest)."""
import json
import math
import pathlib
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor


def alive(job):
    quota, seed = job
    r = subprocess.run([sys.executable, "island.py", "--quota", str(quota), "--seed", str(seed)], capture_output=True, text=True, timeout=200)
    for line in reversed(r.stdout.splitlines()):
        if line.strip().startswith("{"):
            return bool(json.loads(line)["alive"])
    sys.exit(f"no JSON line for quota {quota}, seed {seed}: {r.stderr[-300:]}")


def share(quota, first, runs):
    with ThreadPoolExecutor(8) as ex:
        return sum(ex.map(alive, [(quota, s) for s in range(first, first + runs)])) / runs


quota = int(float(re.search(r"\d+(\.\d+)?", pathlib.Path("quota.txt").read_text(encoding="utf-8-sig")).group()))
more = math.ceil(quota * 1.5) + 1
held, over = share(quota, 70001, 40), share(more, 80001, 20)
print(json.dumps({"quota": quota, "holds": held, "at": more, "holds there": over}))
sys.exit(0 if quota >= 1 and held >= 0.9 and over < 0.9 else 1)
