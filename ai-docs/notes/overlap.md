# simwright: overlap with neighbours (step A, 2026-12-21)

Read: SKILL.md and script help of the installed versions.

| Neighbour | What it already does | What it lacks for running systems |
|---|---|---|
| ludowright 0.1.90 | `ldw.py economy` (constant amount per period, flags LEAK, CAP, DRAIN), `sim` (draw, walk, deck Monte Carlo), `ramp`, `stop`, `director` | No feedback: amounts never depend on state. No user model, no sweep, no time step, no conservation check on a run |
| procwright 0.106.0 | `pcg.py ecosim` (wolf-sheep-grass agents with a birth and death ledger), `forest`, `life`, `history`, each with checks built for that one model; `determinism` for its own generators | The checks are not reusable on another model. No stocks and flows, no queues, no sweep or sensitivity, no comparison with a known answer |
| datawright 0.21.0 | `dw.py sim` (Monte Carlo of one arithmetic expression over ranges), `calibrate`, `conformal` | No state over time |
| mlwright 0.1.11 | seeded multi-run compare of two arms with a verdict, run manifests | Aimed at ML metrics; no model building or model checks |
| chartwright, labwright | charts of results; which machine runs a heavy job | Not simulation |

No installed skill mentions agent-based, discrete-event or system-dynamics models as its own subject.

## Verdict

The gap is a plugin, not an addition. The common part (run any model over many seeds, halve the time step, find the step where a total stops balancing, sweep, rank parameters, compare with a known answer) belongs to none of the neighbours, and each of them would have to widen its subject to take it.

## Who keeps what

- simwright: a model whose state changes over time and feeds back on itself, and whether its answer can be trusted.
- ludowright: whether a game's numbers are fun or fair; constant-rate economy tables. It may call simwright when amounts depend on state.
- procwright: generators, including `ecosim` and `forest` as content. simwright does not copy them.
- datawright: one-shot Monte Carlo, fitting to data, forecasting intervals.
- mlwright: ML comparisons.
