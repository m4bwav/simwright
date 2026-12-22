# simwright design (one page)

**Covers:** a model whose state changes over time (agents, events and queues, stocks and flows, simple physics), and whether its answer can be trusted.
**Leaves:** fun and fairness and constant-rate economy tables to ludowright; generators to procwright; one-shot Monte Carlo and fitting to datawright; ML comparisons to mlwright; charts to chartwright; heavy runs to labwright.

## Why it exists

The bare model already runs many seeds, knows the queue formulas and spots a leak in one file ([baseline](../notes/baseline.md)). It fails in two places, and research says the same (R-01, R-04 in [research](../notes/research.md)): it does not test the step hidden in a subsystem, and the models it writes ship with no balance check and no step test. So the plugin is a check that runs, not advice.

## Script verbs (`sw.py`, standard library)

| Verb | Does | Proof |
|---|---|---|
| `check trust.json` | same seed repeats, step halving per declared step, balance at every row, row rules, extremes, activation order, known answer, spread over seeds; writes a report that lists checks run and not run | H1, H2, S7 |
| `new DIR --kind agents\|flows\|events` | one-file model with step, seed and trace settable, its balance recorded, and a trust.json that passes | H2, S7 |
| `ledger TRACE` | names the first row where a total stops balancing | proof case "planted leak" |
| `sweep trust.json --set k=...` | grid over seeds; the winner is confirmed on fresh seeds | H2 (headline quota failed on its own seeds) |
| `known` | list of analytic answers, used by `check` | proof case "known model" |

The model is any command that prints a JSON line, so C#, Rust or Unity headless work too.

## Settled small choices (flagged)

- No parameter ranking and no version comparison verb: the bare model passed both cases. Formulas for Morris screening sit in the reference.
- No physics template: no case needs it. The step check covers it.
- Oracles pass at 4 standard errors; intervals are reported at 95% (R-27).
- Between steps, orders and options a difference counts when luck explains it in fewer than 1 of 100 whole checks, and for the spread between runs in 1 more. The spread has a limit of its own because a shared one found fewer wrong means: 45% instead of 57% of those that were 10% too high. "Cannot tell" fails only where the numbers seen speak against the conclusion; noise alone leaves the check incomplete.
- The word "validated" is not used: a report says which checks passed for which question (R-25).

## Rule and proof

1. Every update interval is a step; halve each one before accepting or rejecting a result (H1, H2).
2. A total that must balance is checked at every step, by the script (H2, S7).
3. Headline the number that holds over seeds, confirmed on fresh ones (H2).
