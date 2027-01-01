# simwright

![A miniature village under a glass dome beside a brass balance](.github/images/banner.jpg)

An agent plugin for simulations of things that change over time: settlements, ecosystems, epidemics, queues, fish stocks. It checks whether the answer holds before you act on it, and it starts new models that carry their own checks.

Most wrong simulations run without an error and look plausible. Two faults cause a lot of them, and both are easy to miss:

- **A step that is too big.** A deer herd updated once a fortnight can overshoot and die on paper while the real one thrives.
- **Something from nothing.** Food, money or people appear in a corner of the code and quietly keep everyone alive.

## Install

Claude Code:

```
claude plugin marketplace add m4bwav/simwright
claude plugin install simwright@simwright
```

Google Antigravity: `agy plugin install https://github.com/m4bwav/simwright`.

Other agents (Copilot, Codex, Cursor, Gemini CLI): copy `skills/simwright` into the agent's skills folder.

Python 3.9 or later. `sw.py` uses the standard library only. Your model can be in [any language](#check-a-program-you-already-have), as long as it prints a line of JSON.

## Quick start

With an agent, ask "which plan does my model favour?", "can I trust this simulation?" or "simulate a bakery over a year".

Without one, get the script and start a model:

```
git clone https://github.com/m4bwav/simwright
python simwright/skills/simwright/scripts/sw.py new village --kind agents
python simwright/skills/simwright/scripts/sw.py check village/trust.json
```

Below, `sw.py` stands for `python` with that path. `new` writes `model.py` and `trust.json`. `check` runs the model under every check that `trust.json` declares and writes `report.md`, which also lists the checks that did not run.

## Check a program you already have

"How many hens do we need so that we never run out of eggs?" A program that plays through one year for each number of hens answers that by luck. It needs two changes: it takes a random seed and the option from the command line, and the last line it prints is JSON. Here `2` is the seed and `7` the number of hens:

```
node hens.js 2 7
{"hens":7,"empty_days":0,"fewest_eggs":3}
```

Next to it goes a `trust.json`:

```json
{
  "question": "How many hens do we need so that we never run out of eggs?",
  "run": "node hens.js {seed} {arm}",
  "arms": [6, 7, 8, 9],
  "metric": "hens",
  "better": "lower",
  "holds": "empty_days == 0",
  "steps": "a day is a real day here"
}
```

`sw.py check trust.json` plays 30 years or more for each option in `arms`. Among those that meet the rule in `holds`, the lowest `metric` wins. Leave `holds` out when nothing has to be met, as in "which price earns the most?"

```
- Best: 8; judged by hens among the options that meet the claim
- 6: hens 6; "empty_days == 0" in 10% of runs (3% to 26%), needs 95%
- 7: hens 7; "empty_days == 0" in 83% of runs (66% to 93%), needs 95%
- 8: hens 8; "empty_days == 0" in 100% of 63 runs (94% to 100%), needs 95%
- 9: hens 9; "empty_days == 0" in 100% of runs (89% to 100%), needs 95%
```

The verdict above it is CHECKS INCOMPLETE, because nothing has checked yet that no eggs appear from nowhere. The report names what is missing. Three things to know:

- `steps` says in words that a day is no approximation. A program that cuts time into pieces, such as an hour for a tank that fills all day, takes the piece from the command line too: `"steps": [{"param": "dt", "value": 1.0}]`, with `{dt}` in `run`. A solver that picks its own step (`solve_ivp`, `ode45`) has an error tolerance instead; add `"kind": "tol"` and `check` tries a tenth and a hundredth of it.
- The report says `not separable` when luck alone could explain which option comes out best. `sw.py check trust.json --seeds 200` plays more years.
- JavaScript's `Math.random()` takes no seed. [The page for your own program](https://github.com/m4bwav/simwright/wiki/Your-own-program) has a generator to copy, and shows how to check the balance.

The wiki explains [every key of trust.json](https://github.com/m4bwav/simwright/wiki/The-trust-file), [the report](https://github.com/m4bwav/simwright/wiki/Reading-the-report) and [the error messages](https://github.com/m4bwav/simwright/wiki/Troubleshooting).

## Commands

| Command | What it does |
|---|---|
| `new DIR --kind agents\|flows\|events` | a one-file model whose step, seed and trace are settable, plus checks that pass |
| `check trust.json` | same seed repeats, smaller steps, balance at every row, row rules, extreme inputs, acting order, known answers, spread over seeds |
| `ledger trace.csv --stock food --in grown --out eaten` | the first row where a total stops balancing |
| `sweep trust.json --set quota=10,20,30 --largest quota` | tries settings over many seeds, confirms the pick on fresh ones. `--smallest` looks for the least that is enough, `--set arm=A,B` compares the options |
| `known` | the analytic answers a model can be tested against: queue waits, epidemic sizes, predator and prey, the wait for a bus, how drivers split between two roads, the line at a rush hour |

## Evidence

The same prompts, in fresh sessions, with and without the skill. Small numbers, graded by reading the replies and the files, not blind. Details: [ai-docs/notes/prove.md](ai-docs/notes/prove.md).

| Task | Without | With |
|---|---|---|
| Pick one of three plans from a six-file model with two hidden faults | 1 of 3 right | 6 of 6 |
| Build an island model and give a sustainable quota: checks kept, step tested, quota confirmed over seeds | 0 of 2 | 2 of 2 |
| Build a small village model with a balance check kept in it | 0 of 1 | 2 of 2 |
| Six short questions where the prompt points at the problem | 6 of 6 | 6 of 6 |

The last row matters: on a one-file model with an obvious question, a strong model does not need this plugin. It costs roughly twice as much per answer on the plan task.

The checker itself is tested on models whose truth is known ([tests/rates.py](tests/rates.py)). With 30 seeds it fails about 2 honest models in 100. It finds a mean that moves by the spread between runs nine times in ten, and its report says which smaller change would not show.

## What it is not for

Whether a game is fun or a card is fair, generating maps or creatures, one-shot Monte Carlo over ranges, fitting data, or machine learning experiments. A pass means the listed checks passed for one question. It does not mean the model matches the world.

## Licence

MIT. Problems: see [SECURITY.md](SECURITY.md).
