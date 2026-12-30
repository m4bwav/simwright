# A solver that picks its own step
<!-- harvestwright: simwright-pending-solver-tolerance https://github.com/ishandutta2007/Awesome-Neural-Ordinary-Differential-Equations tier - 2026-12-30 -->

`solve_ivp`, `ode45` and the like take an error tolerance instead of a step. The default of these two, 1e-3, is loose: a run that is long or swings drifts far from the answer.

1. **Give the copy one setting for both tolerances**: `rtol=tol, atol=tol * 1e-3`. When the amounts are far from 1, multiply `atol` by the size of the smallest one that matters.
2. **List it under `steps`**: `{"param": "tol", "value": 1e-3, "kind": "tol"}`. `SW check` then tries a tenth and a hundredth of it. Half of it, as for a step, often changes too little to show a wrong answer. Do not start below 1e-12: numbers have about 16 digits.
3. **Look for short events**, such as a dose, a delivery or a one-day frost. Between events the model is smooth, so the solver takes long steps and may step over an event at every tolerance. The check cannot see that.

## Short events

- Stop at the start and at the end of each event and start the solver again from there, with the rate of the event fixed in each part. Weather drawn for each day is an event every day.
- A cap on the step (`max_step`) below the shortest event makes the solver look inside, but it is slower and the amount can still be several percent off.
- Prove it: carry the total delivered as one more stock, print it, and give the right total under `known`. The balance cannot show a missed dose, because it is missing on both sides.
