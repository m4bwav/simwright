"""Run the evals headless; costs model runs. python run_cases.py <out dir> [--ids a,b] [--runs 1] [--plugin-dir DIR] [--jobs 2]"""
import argparse, json, os, pathlib, shutil, subprocess, time
from concurrent.futures import ThreadPoolExecutor

HERE = pathlib.Path(__file__).parent
TOOLS = "Bash Read Write Edit Glob Grep Skill"


def one(case, n, a):
    d = pathlib.Path(a.out).resolve() / f"{case['id']}-r{n}"
    if (d / "out.jsonl").exists() and not a.force:
        return case["id"], n, "kept"
    shutil.rmtree(d, ignore_errors=True)
    work = d / "work"
    if case.get("fixture"):
        shutil.copytree(HERE / "fixtures" / case["fixture"], work, ignore=shutil.ignore_patterns("__pycache__"))
    else:
        work.mkdir(parents=True)
    cmd = [shutil.which("claude.exe") or shutil.which("claude"), "-p", case["prompt"], "--output-format", "stream-json", "--verbose",
           "--max-turns", "40", "--setting-sources", "", "--strict-mcp-config", "--allowedTools", *TOOLS.split()]
    if a.plugin_dir:
        cmd += ["--plugin-dir", a.plugin_dir]
    env = {**os.environ, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"}  # a run sees neither the person's own notes nor, with no --setting-sources, their CLAUDE.md
    t = time.time()
    try:
        r = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, encoding="utf-8", timeout=1500, stdin=subprocess.DEVNULL)
        out, err = r.stdout, r.stderr
    except subprocess.TimeoutExpired as e:
        out, err = (e.stdout or b"").decode("utf-8", "replace"), "timeout"
    (d / "out.jsonl").write_text(out, encoding="utf-8")
    text, tools, cost = "", [], None
    for line in out.splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if j.get("type") == "assistant":
            for c in j["message"].get("content", []):
                if c.get("type") == "tool_use":
                    tools.append([c["name"], json.dumps(c["input"])[:700]])
        if j.get("type") == "result":
            text, cost = j.get("result") or j.get("subtype"), j.get("total_cost_usd")
    (d / "summary.json").write_text(json.dumps(dict(id=case["id"], run=n, seconds=round(time.time() - t), cost=cost, tools=tools, final=text, stderr=err[-500:]), indent=1), encoding="utf-8")
    return case["id"], n, f"{time.time() - t:.0f}s ${cost}"


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out"); p.add_argument("--ids"); p.add_argument("--runs", type=int, default=1)
    p.add_argument("--plugin-dir"); p.add_argument("--jobs", type=int, default=2); p.add_argument("--force", action="store_true")
    a = p.parse_args()
    cases = [c for c in json.loads((HERE.parent / "skills/simwright/evals/evals.json").read_text(encoding="utf-8"))["evals"] if not a.ids or c["id"].split("-")[0] in a.ids.split(",")]
    with ThreadPoolExecutor(a.jobs) as ex:
        for r in ex.map(lambda x: one(x[0], x[1], a), [(c, n) for n in range(1, a.runs + 1) for c in cases]):
            print(*r, flush=True)
