# Tests: simwright

Test runs for [SKILL.md](SKILL.md). Cases live in `evals/evals.json`. A failure that taught something is a lesson in [LEARNINGS.md](LEARNINGS.md); a fix it caused is logged in [CHANGELOG.md](CHANGELOG.md) with `because: T-...`; research it triggered is in [RESEARCH.md](RESEARCH.md); counts and the failing list are in `evergreen.json` under `tests`. Rules: MAINTENANCE.md (testing section) and the plugin's `protocol/TESTING.md`.

A test passes on evidence (a tool call in the trace, a file, a marker, a log line), never on the transcript's claim that something was done.

Entry shape: `### T-YYYYMMDD-n · date · harness · env · passed/total`, then one line per failing case (`id · kind · class · what the evidence showed`), then `led to:` (L-, C-, R- ids or none). Newest first. Budget 150 lines; archive older runs to `TESTS-ARCHIVE.md`.

## Runs

### T-20261222-1 · 2026-12-22 · unit tests and `tests/rates.py` · CI on Windows, macOS and Linux, Python 3.9 to 3.13 · 106/106 tests passed
- `tests/rates.py --reps 1000`, 30 seeds: honest models fail in 0.2 to 2.4% of the checks, 4.0% with a true step error of 2%. Found: a mean that is 10% too high with 10% noise in 57%, 30% too high with 20% noise in 95%; a claim that falls from 100% to 80% of the runs in 88%; a spread that halves in 70% and one that falls to a quarter in 99.9%; a fault at the middle step only in 97%.
- not covered: the cases in `evals/evals.json`, with and without the skill, were not run again for 0.2.0
- critique: a step check sees only what changes with the step. A model that missed its daily event at every step size passed until the number of events stood under `known`
- led to: L-005 to L-011, C-20261222-1 to C-20261222-5

### T-20261221-1 · 2026-12-21 · headless `claude -p`, tests/run_cases.py · Windows 11, Claude Code 2.1.341 · 14/14 cases passed
- H1 6/6, H2 2/2, S7 2/2, S1 to S6 6/6 (one run each), triggers 8/8 loaded, decoys 0/10 loaded. Without the skill: H1 1/3, H2 0/2, S7 0/1. Two runs a case for most, so the numbers are thin.
- not covered: macOS and Linux (untested elsewhere), a model in another language
- critique: H1 can be passed without `sw.py` (one run did), so it proves the answer, not the route; no case checks that `report.md` was made at full seeds
- led to: L-001, L-002, C-20261221-2
