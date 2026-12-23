# Tests: simwright

Test runs for [SKILL.md](SKILL.md). Cases live in `evals/evals.json`. A failure that taught something is a lesson in [LEARNINGS.md](LEARNINGS.md); a fix it caused is logged in [CHANGELOG.md](CHANGELOG.md) with `because: T-...`; research it triggered is in [RESEARCH.md](RESEARCH.md); counts and the failing list are in `evergreen.json` under `tests`. Rules: MAINTENANCE.md (testing section) and the plugin's `protocol/TESTING.md`.

A test passes on evidence (a tool call in the trace, a file, a marker, a log line), never on the transcript's claim that something was done.

Entry shape: `### T-YYYYMMDD-n · date · harness · env · passed/total`, then one line per failing case (`id · kind · class · what the evidence showed`), then `led to:` (L-, C-, R- ids or none). Newest first. Budget 150 lines; archive older runs to `TESTS-ARCHIVE.md`.

## Runs

### T-20261223-2 · 2026-12-23 · unit tests and `tests/rates.py` · CI on Windows, macOS and Linux, Python 3.9 to 3.13 · 135/135 tests passed
- `tests/rates.py --reps 1000`: with 30 seeds every line is as in 0.3.0. With 6 seeds one has moved: an honest number that is 100 in a tenth of the runs and 0 in the others failed in 14.1% of the checks, and now in none.
- 200 checks each of 31 models of one line. Ten that ignore their option and print a price: all passed in 0.3.0, none does now. Of 18 honest ones, 16 are judged as before. The other two print nothing that shows the option: they passed, and now cannot tell in all checks and in 55%.
- eight models of 15 to 40 lines in Python, JavaScript and Perl, each with its option lost on the way and repaired, in 58 checks and 6 sweeps. The price in three of them is added up step by step, and in one from event to event.
- not covered: the cases in `evals/evals.json`, with and without the skill, were not run again. Not found: a model whose option only sets a share of the result, such as wages paid until the last customer leaves. An honest medicine model, in which every level is in proportion to the dose, gets "cannot tell" when every dose is safe, until it prints a number that is not in proportion, such as the hours above a level.
- critique: the first version of the rule passed all its tests and still named the largest fishing quota best in a lake that ignored it, because no case had a price added up over time. Its repair then turned down two honest tanks, which a second run of the same cases showed, and a savings plan in proportion to the deposit, which no case had until then
- led to: L-016, L-017, C-20261223-2, C-20261223-3

### T-20261223-1 · 2026-12-23 · unit tests and `tests/rates.py` · CI on Windows, macOS and Linux, Python 3.9 to 3.13 · 131/131 tests passed
- `tests/rates.py --reps 1000`, 30 seeds: honest models fail in 0.2 to 2.4% of the checks, 4.0% with a true step error of 2%, as in 0.2.0. Two better-looking options that hold in 90% of the runs, where 95% are needed, were never named instead of the good one. Among forty settings that hold in 92%, 1.7% of the sweeps picked one.
- on a rain tank in sizes whose true shares are known from 400,000 seasons, which the rules were not made with: 2.9 to 6.4% of 1,000 checks named a size that runs dry too often, 37% before. It is 24.8% when one of the sizes misses its claim by 0.3 points.
- not covered: the cases in `evals/evals.json`, with and without the skill, were not run again. The claim of a single option rests on its 30 seeds: one that holds in 90% looks like 95% in 18 of 100 checks.
- critique: the rates count how often the best option is a wrong one, and not how often a sentence of the report is false. "No option meets the claim" was false for two good options in 12 to 72 of 100 checks, and no case saw it
- led to: L-012 to L-015, C-20261222-6 to C-20261222-9, C-20261223-1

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
