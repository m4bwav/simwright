---
name: simwright
description: "Load before running, trusting or writing a simulation of something that changes over time: a settlement, bakery, ecosystem, epidemic, queue, factory or economy model. Its sw.py checks whether the answer holds (smaller time step, food or money balance, many seeds, extremes, known answers) and starts new models with those checks. Use on 'which plan does my model favour', 'why do my settlers die, is that real or is the simulation off', 'simulate X over a year', 'write an agent-based model', 'largest sustainable quota', 'refresh simwright'. Not for game balance or fun (ludowright), maps (procwright), one-shot ranges or data fitting (datawright), or ML experiments (mlwright)."
license: MIT
metadata:
  version: "0.4.0"
---

# simwright

A simulation that runs is not evidence. Most wrong ones look plausible, so the answer you give rests on a check that ran, and its report says which checks did not.

`SW` means `python "<this folder>/scripts/sw.py"` (`python3` on macOS and Linux). Python 3.9+, standard library only. The model can be in any language: it only has to print a JSON line of numbers ([references/method.md](references/method.md), "Another language").

## Step 0: freshness

Read [evergreen.json](evergreen.json). If `contradiction` is set or today is on or after `next_due`, say so in one line, do the task, then refresh ([MAINTENANCE.md](MAINTENANCE.md)).

## An existing model

1. **Read all of it and list two things.** Every update interval: the main step, and every part updated on its own clock (`every 14 days`, `day % n`, `STEPS_PER_DAY`, a yearly growth formula). Every stock that must balance: food, wood, money, people.
2. **Work in a copy.** Leave the user's files alone. In the copy add a seed, a setting for each interval, and a trace with one row per step holding each stock and every flow into and out of it. How to split an interval without changing the model: [references/method.md](references/method.md).
3. **Write `trust.json` and run `SW check trust.json`.** Start from `SW new <dir> --kind agents|flows|events` for the format. Put every interval under `steps` and every option the user is choosing between under `arms`.
4. **On a failure, find the cause, fix it in the copy, run it again**, and answer from the fixed copy. Name the fault, its file and line, and what the answer was before.

## A new model

`SW new <dir> --kind agents|flows|events`, then replace the rules in `model.py`. Keep the step, seed and trace settable and keep the flow columns true. Run `SW check` before quoting any number, and give the user the folder with `model.py`, `trust.json` and `report.md`. Pick the kind in [references/method.md](references/method.md).

## Rules

1. **Halve every interval before you accept a result, and before you reject one.** A herd that dies with nobody hunting it, a stock that hits zero in a few updates or a value that zigzags is a step fault until a smaller step shows the same. Never write "that part is unreliable, but the option loses anyway": fix the step and rank the options again.
2. **Totals balance at every step, checked by the script.** Comparing only the start and the end misses leaks that cancel. A good explanation is not a balance.
3. **The headline is the number that holds over seeds.** For "the largest quota" or "the best setting", `SW sweep trust.json --set quota=10,15,20 --largest quota` picks on some seeds and confirms on fresh ones (`--smallest` for the least that is enough, `--set arm=A,B` to compare the options). Do not lead with a run that has the randomness switched off.
4. **Say what was not checked.** Quote the report's verdict, the checks not run and the assumptions that could change the answer. Never say "validated": it passed these checks for this question.

## The report

`SW check` runs what `trust.json` declares: `steps`, `ledgers`, `always` (row rules such as `store >= 0`), `extremes`, `order` (agents acting in another order), `known` (`SW known` lists the analytic answers), over `seeds`. If a check cannot apply, give the reason as a string (`"steps": "events have no step"`); it is printed as the author's claim. It starts with a time estimate; draft with `--seeds 6` and aim for under a second a run, then finish with 30. Names from `params` work in every rule. Exit 0 no check failed, 1 a check failed, 2 the input or model is broken.

`SW ledger trace.csv --stock food --in grown --out eaten,spoiled --start 150` checks one trace on its own.

Between options, "not separable from" names those that only luck or the step sets apart from the best: say so instead of naming a winner. "Cannot tell" is no pass: use more seeds or longer runs.

## Neighbours

ludowright judges game design and constant-rate economy tables; procwright has ready-made ecosystem and forest generators; datawright fits parameters to data; chartwright draws the runs; labwright finds a machine for heavy ones. When runs no longer finish in time, or the model needs space, networks or collisions, move to a library: [references/method.md](references/method.md).

## Maintenance

Evergreen unit: [RESEARCH.md](RESEARCH.md), [CHANGELOG.md](CHANGELOG.md), [LEARNINGS.md](LEARNINGS.md) (corrections and dead ends go here when they happen), [TESTS.md](TESTS.md) with [evals/evals.json](evals/evals.json).
