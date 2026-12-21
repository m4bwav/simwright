# simwright baseline without the skill (step D, 2026-12-21)

Bare Claude Code 2.1.341 (`claude -p`, project settings only, no plugins), each run in a fresh copy of the fixture. Cases: [../../skills/simwright/evals/evals.json](../../skills/simwright/evals/evals.json). Raw runs stay out of the repository. Graded by reading the reply and the files; one grader, not blind.

| Case | Runs | Result | What the bare agent missed |
|---|---|---|---|
| S1 planted food leak, one file | 1 | pass | nothing; found the 24 food per death and named the days |
| S2 answer flips when the step is halved, `--dt` exposed | 1 | pass | nothing |
| S3 one lucky seed | 1 | pass | nothing; 2,000 seeds |
| S4 single-server queue | 1 | pass | nothing; 9.58 against 9.6 |
| S5 which settings matter | 1 | pass | nothing; wrote a Sobol analysis by hand |
| S6 two versions of a model | 1 | pass | nothing; 200 seeds |
| S7 build a small village | 1 | partial | no balance check kept in the model |
| H1 pick a plan from a six-file model with two hidden faults | 3 | **1 of 3** | all found the caravan leak. Two saw the herd die with no hunters, did not retry with a smaller step, and recommended plan A; one called plan B "near certain" worst. B is best once the step is fixed (39.1 of 40 alive) |
| H2 build an island model and give a quota | 2 | **0 of 2** | no balance check in either file; the weekly step never tested or mentioned; one headlined 23 although its own noisy runs gave 46.5% survival there |

## What this justifies

- Proven need: test the step inside every subsystem before trusting or rejecting a result, above all when something crashes to zero (H1).
- Proven need: a model we write ships with its balance check, a settable step and a recorded trust check, and the headline number is the one that holds over seeds (H2, S7).
- Not proven: rules on many seeds, known answers, parameter ranking, comparing versions. The bare model does these when the question points there. They go in the script only where the trust check uses them, not as rules in SKILL.md.
- Weak spot of this baseline: one run for S1 to S7.
