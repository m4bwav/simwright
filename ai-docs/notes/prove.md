# simwright with the skill (2026-12-21)

Claude Code 2.1.341 headless, `--plugin-dir`, fresh copy of the fixture per run, runner [tests/run_cases.py](../../tests/run_cases.py). Same grader as the [baseline](baseline.md): one, reading replies and files, not blind.

| Case | Without | With | Notes |
|---|---|---|---|
| H1 pick a plan | 1/3 | 3/3 | all picked B; one also found that hunters bring home deer that do not exist. About $0.61 against $0.33, 113 to 194 s against 75 to 99 s |
| H1 again, after the review fixes | | 3/3 | one run did the checks by hand and never called `sw.py`; about $0.66 on average |
| H2 build an island | 0/2 | 2/2 | balances on every stock, step halved, quota confirmed on fresh seeds. An earlier run hit the runner's 15-minute limit; the checker now uses all cores, estimates its time and has `--seeds` for drafts |
| S7 build a village | 0/1 | 2/2 | balance kept; one run found and fixed its own fault through the check |
| S1 to S6 | 6/6 | 6/6 | one run each; S6 passed without loading the skill, S2 and S3 by hand without `sw.py` |
| T1, T2 trigger | | 4/4 loaded | again 4/4 after the description was shortened |
| D1, D2, D3 decoys | | 0/4 loaded | card balance, one-shot ranges, cave map; again 0/6 after the shorter description |

## Independent review

A fresh reader with only the task text found 23 faults in the first version, among them: a claim that collapsed at a smaller step still passed, a model that crashed after printing was accepted, and a sweep "confirmed" its winner without comparing. All are fixed; each script fault has a test (`Critic` in [tests/test_sw.py](../../tests/test_sw.py)).

## Not covered

More than one run of S1 to S6, macOS and Linux, models in another language, runs on other agents, discrete-event models beyond the template.
