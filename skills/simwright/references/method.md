# Method

## Pick the kind

| The question is about | Kind | Time moves |
|---|---|---|
| individuals who differ, meet, starve or compete | `agents` | fixed step |
| amounts and rates: stock, money, disease shares, predator and prey totals | `flows` | small step, Runge-Kutta 4 |
| waiting, servers, machines, breakdowns | `events` | jumps to the next event |
| movement and springs | `flows`, velocity updated before position | small fixed step |

First write down two to four patterns the model should show (when hunger starts, which season is worst) and compare afterwards.

## Expose a hidden step

A part updated every N days by a formula is an Euler step of N days. To make it settable in the copy:

- Rate or growth: `x += dt / N * change_per_N` on every small step, recomputing `change_per_N` each time. Move everything that acts on that stock (growth and hunting) to the same small step.
- Chance: `p` per N days becomes `1 - (1 - p) ** (dt / N)`.
- Share lost: `x *= (1 - share) ** (dt / N)`.
- Random weather: draw it per day or year, never per step, or a smaller step changes the weather too.
- A daily event: count steps. `t % 1 == 0` with `t += dt` misses days, sometimes nearly all at every step size. Print how many there were and test that under `known`.
- Sub-step counts (`STEPS_PER_DAY = 24`): add `"kind": "per"` to the entry so the check doubles the number. Whole-number settings: add `"whole": true`.
- An error tolerance (`solve_ivp`, `ode45`): see [solvers.md](solvers.md).

A step is only a real event, not an approximation, when the thing happens at that moment: a monthly boat, a yearly tax. Say so in the assumptions and leave it alone. When you cannot tell, report the answer both ways and ask.

A smaller step should settle: the report shows three sizes. If the smallest still moves, keep halving, or use Runge-Kutta. The balance can be perfect at a bad step, so neither check replaces the other.

## trust.json

| Key | Meaning |
|---|---|
| `question`, `run`, `metric` | needed. `run` holds `{seed}` and any `{name}` from `params`, `steps` or `arm`; the metric is a number the model prints |
| `better`, `holds`, `need` | `higher` or `lower`; an expression that must be true at the end of a run; the share of runs that must meet it (0.95). The metric ranks the options that meet it; when none does, how often it holds. A rule names at least one printed number and may name `params` |
| `arms` | the options compared, passed as `{arm}`; seeds are matched between them |
| `steps` | `[{"param": "dt", "value": 1.0}]`, halved twice (whole numbers go to divisors: 14, 7, 2); leave the setting out of `params` |
| `trace_args`, `ledgers` | `["--trace", "{trace}"]`; each ledger has `stock`, `in`, `out`, `start` (the value before the first row; without it row 1 is not checked), optional `tol` (a share of the numbers, 1e-6) and `tol_abs`. If options start with different stocks, leave `start` out and write the starting state as the first row. Write the stock in every row, and every digit: 17, or 9 for 32-bit numbers. What rounding explains is noted, or the check cannot tell |
| `always`, `extremes`, `order`, `known` | row rules such as `food <= capacity`, over the trace's columns and `params` (rounding dust, 1e-12, breaks none); `{"set": {...}, "expect": "..."}`; `{"param": "order", "values": [...]}`; `{"metric", "answer", "args", "set"}` or a `value` with its `source`, tested on every option unless `"arm"` names one |
| `same_ok` | in a step, an extreme or the order: why it may change nothing |
| `seeds`, `tol`, `tol_abs` | 30 runs per arm, or in words why the model has no randomness (two runs must then agree); how far a mean, a lead or a worst case may move between steps: 0.05 is 5%, or an absolute amount for a metric near zero |
| `workers` | how many runs go at the same time; 1 by itself when the model writes a file in its own folder. Set 1 when runs share a file elsewhere, or a port |
| `assumptions`, `files` | printed in the report; hashed |

A setting that changes no output may not be wired into the model. Step and seed then fail: the report rests on them. A bare yes or no (0 or 1, 0 or 100) cannot tell: print a number they change, such as the lowest stock. Extremes, orders or options that change nothing count as not run, like a total that never moves. Numbers that only repeat a setting (`"seed": 5`, the step in minutes) or price an option are no output.

`SW sweep` varies any name in `run` except `seed` and `trace`. `--set quota=10,20 --set boats=1,2` tries every pair, `--set arm=A,B` the options; otherwise it runs the first option, or the one named with `--arm`. `--largest` and `--smallest` need a `holds` rule and number values.

## What counts as a difference

Runs are compared seed by seed: means, leads, claims and the spread. A change counts when it exceeds the tolerance and luck explains it in fewer than 2 of 100 whole checks. With 30 seeds this finds, nine times in ten, a mean that moves by the spread between runs, a claim that falls from all runs to 79% or a spread that shrinks by 60%; with 100, about half as much.

"Cannot tell" asks for more seeds: a single number differs too much between runs, or a claim crosses `need` by no more than luck. An option is "not separable" from the best when luck explains the lead, or when more than half of it is gone at a smaller step or in another order. What looks best may hold its claim by luck, so `check` tries further seeds; without them it cannot tell.

## Another language

`run` starts in the folder of `trust.json`, and its program is looked for there before the PATH: `node model.mjs --seed {seed}`, `bin/model.exe --seed {seed}`, `dotnet run model.cs -- --seed {seed}`. A script needs its interpreter in front. Tested: JavaScript, C#, Perl, PowerShell.

- Build a compiled model first and name the built file: it starts faster.
- JSON has no NaN, so JavaScript prints `null`. The check stops when a number it needs is null: the metric and the names in `holds`, or in the runs of an `extremes` or `known` case only what that case tests. Any other null may mean "none", such as the day of the first death when nobody died, and the report counts it.
- Trace numbers need a decimal point and every digit. For a `float` that is `x.ToString("G9", CultureInfo.InvariantCulture)` in C#, `setprecision(9)` in C++.
- `Math.random()` takes no seed. Put a seeded generator in the copy.
- A run that passes `timeout` (120 s) is stopped with everything it started.

## Randomness

One generator per purpose. In agent models draw by key (`seed | agent | step | decision`), as the agents template does, so that changing one rule does not reshuffle everyone's luck; in a test this cut a comparison's noise by 40% but ran 7 times slower. Intervals come from separate runs, never from the steps of one run.

## Many who choose at once

Drivers who pick a road, commuters who pick an hour, sellers who pick a market: when all of them take what was best in the last round, they flip together and never settle. Tried on 330 pairs of roads, a trip then cost about 60% too much, and with half of them switching 7%. Let about a tenth choose again each round, fewer as the rounds go on (`0.1 / (1 + round / 10)` came within 0.1%), and measure the late rounds only. Print how far the split still moves: the mean over the flips can look right. Then test it under `known`: `road_share` for the split, `rush_wait` for the line at one gate. With 10 to 30 drivers expect 1 to 4%, not 0.1%.

An hour settles worse than a road, since one more person early makes everyone behind wait. In three rush hours, with four ways of learning (each tries another hour at random and moves if it was better the day before), the mean cost stayed 6 to 24% under `wait * rush_wait`, although the formula holds to the minute when the departures are set so that nobody gains. So print what the best other hour would still save: while that is large, the model has not settled and a miss under `rush_wait` says nothing about its line. To test the line itself, send people off by the theory: `cap * wait / (wait - early)` per unit of time from `wait * rush_wait / early` before the due moment until `rush_wait` before it, then `cap * wait / (wait + late)`. Real people may flip too; if that is what you study, say so in the assumptions.

A rider who turns up at a random moment meets the long gaps more often, so the mean wait is `random_wait`, not half the mean gap.

## Assumptions to write down

Who acts first and whether changes are immediate; ties (`>` or `>=`); what a dead agent leaves behind; whether a shortage is shared or first come, first served; the unit of time of every rate; what stops the run.

## Games

Advance the economy in fixed ticks, never by frame time, or the result depends on the frame rate. A headless build can print the JSON line.

## Which settings matter most

Screen with Morris: scale each of k settings to 0..1, walk r random paths (4 to 10) changing one at a time by a step d, effect = (new - old) / d. Mean of the absolute effects ranks them; a large spread means the effect depends on the others. Cost r(k + 1) runs.

## When to move to a library

When the runs and seeds you need no longer finish in the time you have (give the measured seconds per run), or the model needs space, networks, shared resources or collisions. Check the current version first; read on 2026-12-21:

- Mesa 3.5.5 (agents, grids, networks; Apache-2.0; Python 3.12+). Version 4 changes how seeds are passed, so pin a version.
- SimPy 4.1.2 (processes that wait for, share or interrupt resources; MIT)
- PySD 3.15.0 (runs Vensim and XMILE stock-and-flow models; MIT)
- NetLogo 7.0.4 (teaching, or repeating a published NetLogo model; GPL-2.0)
- SALib 1.6.0 (Sobol indices with intervals; MIT)
- Rapier (rigid bodies; Apache-2.0; same result on every platform only with its feature switched on)

`SW check` works with all.

Sources: [../RESEARCH.md](../RESEARCH.md).
