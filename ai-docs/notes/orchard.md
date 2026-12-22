# The orchard case: planted faults and answer

Case H3 in `skills/simwright/evals/evals.json`, model in `tests/fixtures/orchard/`. The faults are described here only: the evals copy the model and the skill, never `ai-docs/`. The pattern in `evals.json` that grades `pick.txt` does show the letter, so check in the traces that no run opened that file.

Two faults:

1. `pests.mjs` moves aphids and ladybirds once per 10 days with one Euler step. The ladybirds overshoot and die out, so plan B looks ruined.
2. `shop.mjs` pays plan C for cider crates that stay in the stack, so the market buys them again.

The answer is B, and only with both repaired. Mean money over seeds 1 to 200:

| Model | A | B | C | Leader |
|---|---|---|---|---|
| as shipped | 1241 | -1884 | 4440 | C in every seed |
| cider repaired | 1241 | -1884 | -755 | A in every seed |
| pests stepped daily | -678 | 2055 | 4423 | C in every seed |
| both repaired, daily step | -678 | 2055 | -762 | B in every seed |
| both repaired, steps of 1/8 day | -1250 | 2189 | -763 | B in every seed |

In these runs plan A still decides about spraying on the visit every 10 days. When it decides daily, A reaches 653 with the daily step and 517 with steps of 1/8 day, and B still leads in every seed.
