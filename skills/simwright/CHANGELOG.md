# Changelog: simwright

Every change to [SKILL.md](SKILL.md) and its companions, newest first, each with the reason. Reasons cite findings in [RESEARCH.md](RESEARCH.md) (`R-`), lessons in [LEARNINGS.md](LEARNINGS.md) (`L-`), and test runs in [TESTS.md](TESTS.md) (`T-`). State in `evergreen.json`. Protocol: MAINTENANCE.md.

Entry shape: `### C-YYYYMMDD-n · date · one-line summary`, then `because:` (IDs or "user request"), `files:` (file and section), and a sentence on what changed. Cite section headings, not line numbers.

### C-20261221-5 · 2026-12-21 · Unreleased: the smallest setting that is enough, options in a sweep, and a null that means "none"
- because: L-004
- files: scripts/sw.py (`Model.run`, `Model.many`, `cmd_sweep`), SKILL.md (Rules), references/method.md (trust.json, Another language), README.md, tests
- `sweep --smallest NAME` stands beside `--largest`; both refuse text values, which used to be compared by alphabet. `--set arm=A,B` compares the options, and a sweep that runs one option says which. A null stops the check only in the runs that need that number, so a day of death may be null in runs where nobody died. A model's own setting may be called `seeds`, `arms` or `trace`.

### C-20261221-4 · 2026-12-21 · Unreleased: models in any language start on Windows, and endless ones are stopped
- because: first runs of models written in JavaScript, C# and PowerShell
- files: scripts/sw.py (`words`, `program`, `start`, `stop`, `load_spec`, `cells`), references/method.md (Another language), tests
- A program beside the trust file is found by its relative path, with backslashes and as `.cmd`. A run past its time limit is stopped with everything it started. NaN as other languages write it, decimal commas and misshapen trust files get a message and exit code 2. `sweep` works on a trust file that waives its steps in words, such as the events template.

### C-20261221-3 · 2026-12-21 · 0.1.1: a rounded trace is no longer called a leak
- because: L-003
- files: scripts/sw.py (`balance`), tests, .github/workflows/tests.yml
- A trace written with 5 to 7 decimals and a nearly empty stock failed the balance check by millionths. The check now allows what the trace's own rounding can explain, per row and in the running total; larger and steady leaks still fail. Unit tests run in CI on Windows, macOS and Linux, Python 3.9 to 3.13.

### C-20261221-2 · 2026-12-21 · Checker rewritten where a review broke it
- because: L-001
- files: scripts/sw.py, references/method.md, tests
- Steps compared by paired seeds, NaN and crashed models refused, unused step settings flagged, every seed traced, slow leaks caught, sweep winner chosen on fresh seeds.

### C-20261221-1 · 2026-12-21 · Created as an evergreen unit
- because: user request
- files: SKILL.md, RESEARCH.md, LEARNINGS.md, evergreen.json (skills: also TESTS.md and evals/evals.json)
- Initial version. Tier `moderate`, interval 30d. See R-20261221-1 for the research basis; the first test run, for a skill, is logged in TESTS.md.
