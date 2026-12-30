# Changelog: simwright

Every change to [SKILL.md](SKILL.md) and its companions, newest first, each with the reason. Reasons cite findings in [RESEARCH.md](RESEARCH.md) (`R-`), lessons in [LEARNINGS.md](LEARNINGS.md) (`L-`), and test runs in [TESTS.md](TESTS.md) (`T-`). State in `evergreen.json`. Protocol: MAINTENANCE.md.

Entry shape: `### C-YYYYMMDD-n · date · one-line summary`, then `because:` (IDs or "user request"), `files:` (file and section), and a sentence on what changed. Cite section headings, not line numbers.

### C-20261230-3 · 2026-12-30 · 0.6.0: Known answers for roads, rush hours and buses
- because: R-20261230-3
- files: scripts/sw.py (`KNOWN`: `random_wait`, `road_share`, `rush_wait`), references/method.md (Many who choose at once, new), tests
- Until now a model of drivers, commuters or riders had no analytic answer to be tested against. `random_wait` is the mean wait of someone who comes at a random moment when the gaps differ in length. `road_share` is how many take the first of two roads when nobody gains by changing. `rush_wait` is the longest line at one gate when everybody is due at the same moment and picks when to come.
- The method now warns of models in which everyone chooses again at once: they flip between the options for ever, and the mean can still look right. For the choice of an hour it says that learning agents do not settle, and how to test the line without them.
- `known` refuses values without end (`nan`, `inf`): `road_share` had answered that all take the first road.
- For the wiki: Commands (`known`).

### C-20261230-2 · 2026-12-30 · 0.5.0: The tolerance of a solver that picks its own step
- because: R-20261230-1
- files: scripts/sw.py (`sizes`, `run_checks`, `RULES`), references/solvers.md (new), references/method.md (Expose a hidden step), tests
- A model that runs on `solve_ivp`, `ode45` or the like has an error tolerance instead of a step. List it under `steps` with `"kind": "tol"` and `check` tries a tenth and a hundredth of it. Halving it, as before, passed 21 of 192 wrong answers on 594 random models and 18 of 116 on 399 others. Now it is 2 and 3, all of them 5.0 to 5.1% off. The last run costs about 1.6 to 3.6 times the first.
- Such a solver can step over a short event, such as a dose, at every tolerance. When the tolerance passes, the report now says so. The new references/solvers.md tells how to prevent it and how to test for it.
- For the wiki: The-trust-file (`steps`: `"kind": "tol"`), Reading-the-report (the line about short events).

### C-20261230-1 · 2026-12-30 · 0.5.0: Eval runs no longer load the instructions of the person who runs them
- because: the write-up of harness-eval by ashishpatel26 (https://github.com/ashishpatel26/harness-eval); own measurements
- files: tests/run_cases.py, tests/test_run_cases.py
- `run_cases.py` started its runs with `CLAUDE.md`, `AGENTS.md` and rules from every folder above the output folder, and inside a repository also with the notes Claude Code keeps about it. Both the runs with the skill and those without it got them. They now start with none. Results from before can differ for that reason alone.

### C-20261223-3 · 2026-12-23 · 0.4.0: a price does not show that a model uses its options
- because: own measurements; L-017
- files: scripts/sw.py (`telling`, `added_up`, `but_for`, `run_checks`, `cmd_check`, `cmd_sweep`, `verdict`, `joined`), scripts/sw_model.py (`differing`, which was `alike`; `Model.many`), references/method.md (trust.json), tests
- "Which is the cheapest pond whose frogs live through the summer?" A model that never uses the depth of the pond still prints another price for each depth, because the price is worked out from it. So the options seemed to differ, the model passed, and the cheapest pond was named best. That happened in every one of 200 checks with each of ten models of this kind. Now options count as different only in a number that luck or a smaller step changes, in the claim's own yes or no or, when there is no claim, in the metric. If they differ in none of these, the row `options` says "tested nothing: every option gives exactly the same output in every run but for cost, which luck never changes", and the verdict is CHECKS INCOMPLETE. If that is true of only some options, a line below the result names them. `sweep` says it too.
- A price that the model adds up over time (`cost += rent * dt`) moves with the step too: by rounding dust, or by one step more in a loop such as `while t < days`. It moves by the same share for every option, so it does not count either. Nor does dust that luck moves, as in wages added up from one event to the next.
- Without randomness, a result can move like such a price: what is left of a medicine is in proportion to the dose. There such a number counts if the claim asks for it, or if the step changes no number that is the same for every option.
- An honest model can meet this when every option is good enough and it prints only a price and a yes or no: nothing in its output shows that the option matters. Print one more number that the option changes, such as the lowest stock, and it passes. In a model without randomness whose results are all in proportion to the option, that is a number that is not: the hours above a level, say.
- When a profit differs between two options by the same amount in every run, perhaps only the price of the option was taken off. The report now names such options below the result. A larger stock at the start looks the same, so the verdict stays as it was.
- Not found: a model without randomness that ignores its options, when a smaller step changes nothing that it prints, or only the price, or when the claim asks for a price that is added up; and one where the option only sets a share of the result, such as a fee of 2 or 3%, a cost per kilo, or wages paid until the last customer leaves.
- Still missed, found after the release: a price with a fixed part and a part added up over time, when the run is one step longer at some step sizes. The part that is added up then moves the price by another share for each option, and the model that ignores its options passes.
- For the wiki: Reading-the-report (the row `options`, the lines on options that give the same output or differ by the same amount), Commands (`sweep`), Troubleshooting (every option gives exactly the same output).

### C-20261223-2 · 2026-12-23 · 0.4.0: a yes or no that never changes is no fault
- because: own measurements; L-006, L-016
- files: scripts/sw.py (`only_yes_or_no`, `run_checks`, `IDLE`), scripts/sw_model.py (`printed`, `alike`), references/method.md (trust.json), tests
- A seed brings the same winter at every step size, so whether the bees live through it seldom depends on the step. A model that prints only that, as 0 or 1, gave the same output at all three sizes in 44 to 83 of 100 honest checks. Each time the report said FAIL, "the setting may not be wired into the model", and the only way out it named was to write down why the step changes nothing. Now the rows `step` and `seeds` say "cannot tell" when all that is printed is a yes or no (0 or 1, 0 or 100), and the verdict is CHECKS INCOMPLETE. They ask for a number that the step and the seed do change, such as the honey that is left. With it the honest model passes, and one that ignores its step fails.
- Wherever a setting changes nothing, the report now asks for such a number first: at a step, in another order, in an extreme. A count that is the same in every run, such as "20 of 20 live", still fails, with that advice.
- A model that ignores its options passed when `trust.json` has them as text ("8000") and the model prints them back as numbers (8000). The report now says that every option gives the same output, as it always did for options written as numbers.
- For the wiki: Reading-the-report (one more reason for "cannot tell"), The-trust-file (When a setting changes nothing), Troubleshooting (every run gives exactly the same output).

### C-20261223-1 · 2026-12-23 · 0.3.0: about a claim, the report says only what its runs show
- because: C-20261222-9, tried on other models; L-015
- files: scripts/sw.py (`yardstick`, `verdict`, `tried_further`, `run_checks`, `cmd_check`), references/method.md (What counts as a difference), tests
- "No option meets the claim" now stands in the report only when every option holds too rarely for luck to explain it. Otherwise it says "no option met the claim in these runs, but more seeds may show that one does". Take two options that both hold in 96% of the runs, where 95% are needed. In 30 of 100 checks they were told that neither meets the claim, and in 54 when a seed that is bad for one is bad for the other. Now it is 0 and 3.
- The best option may have to hold its claim on further seeds, and the model may crash on one of them, never end, or have no more of them, as with years of the past. Then the row `seeds` says "cannot tell" and the verdict is CHECKS INCOMPLETE. It was a pass.
- In the table of step sizes, the column "Best" could change at the smaller steps although nothing else did, because only the first step had further runs. When no option met the claim, that happened in 13 to 18 of 100 checks. What the further runs showed now counts at every step.
- Under "Result at the smaller step", the words about the claim were those of the first step. They could say that no option meets the claim where all of them do.
- For the wiki: Reading-the-report (the new sentence, "cannot tell" in the row `seeds`).

### C-20261222-9 · 2026-12-22 · 0.3.0: the best option does not hold its claim by luck
- because: own measurements after C-20261222-8; L-014
- files: scripts/sw.py (`lacking`, `tried_further`, `summary`, `verdict`, `differs`, `run_checks`, `down`, `say`, `cmd_check`, `cmd_sweep`), references/method.md (What counts as a difference), tests (two new cases in `rates.py`)
- `check` judged the claim of every option on the seeds that chose the best one. Take three options that hold in 90% of the runs, where 95% are needed, and a fourth that always holds but earns less. In 46 of 100 checks one of the three was named best "among the options that meet the claim". Now the best option is tried on further seeds until its claim is sure or fails, and then the next best gets its turn. Options that hold in 90% of the runs get through in at most 3 of 100 checks, those that hold in 92% in at most 10, however many there are.
- The price: with 30 seeds and 95% needed, a clear winner takes 19 more runs among two options, 27 among three and 56 among eleven. With 100 seeds it takes none, or a few. When the claim has to hold in every run (`"need": 1`), it is 128 among two options and 156 among three. An option close to the limit of its claim can take some hundred more, and the time estimate says so. It also fails more often than before. Two options that both hold in 97% of the runs are both turned down in 11 of 100 checks; it was 5. When a seed that is bad for one is bad for the other, it is 33; it was 21. More seeds settle it: with 300 that is 0 and 2. Checks with fewer than 20 seeds, with one option or without a claim stay as they were.
- The report says how many runs a claim rests on, as in "94.9% of 239 runs". It also says why an option stands beside the best: "not separable from C (if its claim holds)". A needed share of 99.5% is printed as that, no longer as 100%.
- For the wiki: Reading-the-report ("if its claim holds", the count of runs, the row `seeds`), The-trust-file (`seeds`: the best option gets more), Commands (the estimate).

### C-20261222-8 · 2026-12-22 · 0.3.0: a sweep's pick no longer holds by luck
- because: own measurements after C-20261222-3; L-014
- files: scripts/sw.py (`cmd_sweep`, `known_value`, `load_spec`), scripts/sw_model.py (`Model.run`), tests (four new sweeps in `rates.py`)
- `sweep` goes from one setting to the next until one holds on fresh seeds. Among many settings that all miss their claim by a little, one nearly always did. With 200 settings that hold in 92% of the runs where 95% are needed, 59 of 60 sweeps picked one. Now the pick has to hold in more runs the more settings there are. With 30 seeds, settings that miss their claim by 3 points win fewer than 5 of 100 sweeps, however many of them there are. Among forty such settings, the one that holds in 99% of the runs is found in 95 of 100 sweeps (it was 64). The largest of 91 quotas, with the true limit at 50, comes out at 50 on average (it was 68).
- With 30 seeds, 95% needed and up to a dozen settings, a clear pick takes no more runs than before. Near its limit, a pick among many settings can take 50 times the number of seeds. A sweep with six seeds stays a draft: among forty settings at 92% it picks one in 28 of 100 sweeps (it was all of them).
- `sweep` says how many settings it tried on fresh seeds and how sure the claim is of each setting that it cannot separate from the pick. When none holds, it names the one that came nearest and says whether more seeds may help.
- A known answer that works out to NaN or infinity is refused. It used to pass, because no difference from NaN is larger than what is allowed.
- For the wiki: Commands (`sweep`: more fresh seeds with more settings, the new lines of its output).

### C-20261222-7 · 2026-12-22 · 0.3.0: a balance in any unit and format, and nothing left running
- because: findings 9 and 13 of the independent review; L-012, L-013
- files: scripts/sw.py (`balance`, `precision`, `explained`, `dusty`, `cmd_ledger`, `erlang_c`, `sizes`, `cmd_sweep`, the table of rules), scripts/sw_model.py (`start`, `stop`, `tie`, `evaluate`), references/method.md (trust.json, Another language), tests
- The balance check measures a gap by the numbers beside it. A pump that hides 1% of each dose now fails in moles as it does in nanomoles; it used to pass in moles, because everything below a millionth counted as rounding.
- Few digits and 32-bit numbers are no leak. A trace written with `%.6g`, with two decimals or by a game that keeps its store in a `float` often failed. When they explain what is off, the check passes and says how much it is: "food is off by up to 0.6 (0.12% of the largest number in its ledger), which few digits or 32-bit numbers explain". Above 1% a leak could hide behind them, so the check says "cannot tell" and the verdict is CHECKS INCOMPLETE. Tried on 500 traces of each kind, format and size: of 135,600 honest ones the old check failed 22% and this one none, and of 145,800 with a leak the old one passed 21% and this one none. It cannot tell in 0.7% and 2.4% of them.
- Two kinds of honest trace can still fail. One is a store in 32 bits that changes ten times or more between two rows and is written with 6 digits, which cannot show 32 bits. The other is a store in 32 bits between 100,000 and 17 million whose flows have more digits than it: 1 to 6 traces in 100. The report then says that few digits or 32-bit numbers could explain it, and what to do.
- A result below 2e-11 gets the row `scale`: too small to tell from rounding dust. Print it in a smaller unit.
- At the time limit a run ends with everything it started, also when the program that started the model has ended before. (Not on Linux and macOS if it left the model in a process group of its own, as `timeout 100 python model.py &` does.) When `sw.py` itself is stopped, its runs stop with it, and Ctrl+C ends at once. What a run leaves behind when it ends by itself, such as a build server, lives on.
- Numbers that would fill the memory or never come to an end are refused: more than 100,000 seeds or settings of a sweep, more than 256 workers, a time limit of 0 or of more than a million seconds, `9 ** 9 ** 9` in a rule, a whole step that no number up to a million divides. `known queue_wait` works for up to a million servers; it used to stop at about 150, and took 2.5 servers for 2.
- For the wiki: The-trust-file (`tol` is a share of the numbers, every digit, the limits), Reading-the-report (the note and "cannot tell" in the ledger row, the row `scale`), Commands (`ledger` prints `"pass": null` and a `note`; at most 100,000 settings in `sweep`).

### C-20261222-6 · 2026-12-22 · 0.3.0: the script in two files
- because: one file of 1,108 lines on two subjects, running a model and judging it
- files: scripts/sw_model.py (new: `evaluate`, `alike`, `program`, `start`, `Model`), scripts/sw.py (`about`, `load_spec`), AGENTS.md (Layout), tests
- `sw_model.py` starts the model and works out rules over its numbers. `sw.py` is still the one command and judges. No verdict and no message changes: 73 trust files, about 2,000 odd values in a trust file and the error rates give the same before and after. To take the script into a project, copy both files; `sw.py` alone says so and ends with exit code 2. Little could be cut: the keys of a trust file and the text "mean ± interval" are now written once. Two branches that no test reached have one: an option that comes to meet its claim at a smaller step, and a leader that may lose it there.

### C-20261222-5 · 2026-12-22 · 0.2.0: whole steps that fit the calendar
- because: a check of the change below, with new models; L-011
- files: scripts/sw.py (`sizes`, `run_checks`), references/method.md (Expose a hidden step, trust.json), tests
- A step with `"whole": true` is tried at sizes that divide it: 7 and 1, or 14, 7 and 2. It used to be rounded down, to 3 days for a week. No week ends on such a step, so an honest model with a weekly market failed. `"tol": 0` with a noisy result gives a verdict; it used to stop with a Python error. New advice: count the daily events and test the number. A model that paid 1 of 60 wages passed the step check, because it missed as many at every step size.

### C-20261222-4 · 2026-12-22 · 0.2.0: a worst case that only the big step makes, and a fault that only the middle step shows
- because: a herd model passed with "worst 10% at or below 142.6" where a smaller step gives 197.6; L-009, L-010
- files: scripts/sw.py (`differs`, `apart`, `summary`, `run_checks`), references/method.md (Expose a hidden step, trust.json, What counts as a difference), tests (`rates.py`)
- The spread between runs is compared between steps and orders, like the mean: "most runs lie between 142.6 and 235.9, then between 197.6 and 198.2". It counts when it is no luck, changes by more than `tol` of itself and moves the worst or the best tenth by more than the tolerance. A common fault now fails: noise scaled by the step and not by its square root. With 30 seeds a halved spread is found in 7 of 10 checks and one that shrinks by 60% in 9. About 2 honest models in 100 fail, before it was between 1 and 2.
- All three step sizes must agree. When only the middle one differs, the check fails and says so. A kiosk that asked `abs(t % 1) < dt / 2` missed half of its deliveries at the first and at the last size, so those two agreed.
- Words: with one seed the report no longer says that the result is the same with every seed. A change that would not show is given as a number when the mean is near zero. Rounding dust is no spread.

### C-20261222-3 · 2026-12-22 · 0.2.0: one rule for every comparison, and "cannot tell"
- because: an independent review of the script; L-008
- files: scripts/sw.py (`t_cut`, `luck`, `lead`, `span`, `verdict`, `differs`, `run_checks`, `cmd_check`, `cmd_sweep`), references/method.md (trust.json, What counts as a difference), SKILL.md (The report), tests (`rates.py`)
- Options that meet the claim are ranked by the metric. Of two that never fail, the one that earns 500 now beats the one that earns 100; they used to be "not separable". When none meets the claim, the share of runs in which it holds decides, then the metric. An option that misses the claim by no more than luck stays in the contest as a tie.
- A change between steps, orders or options counts when it exceeds the tolerance and is no luck. The limit is set for the check as a whole: it fails about 1 honest model in 100, however many options, steps and orders are compared. A lead that is mostly step error fails, or the option counts as a tie "(at dt 0.25)".
- A claim that crosses `need` at a smaller step by what may be luck fails with "CANNOT TELL ... use more seeds". One number that differs too much between runs is listed as "cannot tell", and the verdict is CHECKS INCOMPLETE. It used to pass. A known answer too noisy to test gets the same verdict; it used to fail.
- The report shows the result at every step size, the share a claim needs, and which change would not show. In `report.json` the entry `at` of each step replaces `means` and `best`.
- `sweep` compares the best settings on fresh seeds with a claim too. Among settings with the same edge it prefers the better metric. When the claim failed in one of the fresh runs, it looks again on twice as many seeds. It prints ranges, names settings it cannot separate, and says when the pick is the last value tried. A name given twice under `--set` adds its values.

### C-20261222-2 · 2026-12-22 · 0.2.0: honest models that were failed or refused
- because: an independent review of the script; L-007
- files: scripts/sw.py (`evaluate`, `breaks`, `balance`, `stamps`, `Model.alone`, `verdict`, `run_checks`), SKILL.md (The report), references/method.md (trust.json), tests
- Rounding dust (1e-12 of the numbers added) no longer breaks `>=`, `<=` or `==`, makes a winner of two equal options, or fails a known answer of 0. Amounts in tiny units are measured by their own size, so a limit such as `mol <= 2e-12` stays sharp. Spaces beside the commas of a trace are ignored. In a rule, `and` and `or` stop at the term that decides, so `people == 0 or eaten / people <= 2` works. A row rule may name settings from `params`, and a rule that breaks is shown with its numbers. A blank stock cell is refused, where it used to count as 0. A model that writes a file in its own folder runs one at a time by itself; `workers` sets the number by hand.

### C-20261222-1 · 2026-12-22 · 0.2.0: what was never tested no longer passes
- because: an independent review of the script; L-005, L-006
- files: scripts/sw.py (`Model`, `alike`, `unmoved`, `judged`, `run_checks`, `load_spec`, `clear`, `cmd_check`, `cmd_sweep`), references/method.md (trust.json), tests
- Refused with a reason: a metric or rule that names no printed number, a setting or option that `run` never passes on, and traces with nothing to compare. So are half-filled entries and a tolerance of 1 or more (5% is 0.05). A step or a seed that changes no output fails, and so does a model that gives another answer when it writes its trace. An extreme, an acting order or a set of options that changes nothing is listed as not run, like totals that never move: CHECKS INCOMPLETE. `known` is tested on every option, a whole step may be odd, and a refused run removes the old report. A model without randomness says so in words under `seeds`. A step printed in another unit (minutes for hours) is no output either, and a step or seeds check that passes although the metric never changed says so. `run` may be a list that holds numbers.

### C-20261221-5 · 2026-12-21 · 0.2.0: the smallest setting that is enough, options in a sweep, and a null that means "none"
- because: L-004
- files: scripts/sw.py (`Model.run`, `Model.many`, `cmd_sweep`), SKILL.md (Rules), references/method.md (trust.json, Another language), README.md, tests
- `sweep --smallest NAME` stands beside `--largest`; both refuse text values, which used to be compared by alphabet. `--set arm=A,B` compares the options, and a sweep that runs one option says which. A null stops the check only in the runs that need that number, so a day of death may be null in runs where nobody died. A model's own setting may be called `seeds`, `arms` or `trace`.

### C-20261221-4 · 2026-12-21 · 0.2.0: models in any language start on Windows, and endless ones are stopped
- because: first runs of models written in JavaScript, C# and PowerShell
- files: scripts/sw.py (`words`, `program`, `start`, `stop`, `load_spec`, `cells`), references/method.md (Another language), tests
- A program beside the trust file is found by its relative path, with backslashes and as `.cmd`. A run past its time limit is stopped with everything it started. NaN as other languages write it, decimal commas and misshapen trust files get a message and exit code 2. `sweep` works on a trust file that waives its steps in words, such as the events template.

### C-20261221-3 · 2026-12-21 · 0.1.1: a rounded trace is no longer called a leak
- because: L-003
- files: scripts/sw.py (`balance`), tests, .github/workflows/tests.yml
- A trace written with 5 to 7 decimals and a nearly empty stock failed the balance check by millionths. The check now allows what the trace's own rounding can explain, per row and in the running total; larger and steady leaks still fail. Unit tests run in CI on Windows, macOS and Linux, Python 3.9 to 3.13.

### C-20261221-2 · 2026-12-21 · Checker rewritten where a review broke it
- because: L-001
- files: scripts/sw.py, references/method.md, tests
- Steps compared by paired seeds, NaN and crashed models refused, unused step settings flagged, every seed traced, slow leaks caught, sweep winner chosen on fresh seeds.

### C-20261221-1 · 2026-12-21 · Created as an evergreen unit
- because: user request
- files: SKILL.md, RESEARCH.md, LEARNINGS.md, evergreen.json (skills: also TESTS.md and evals/evals.json)
- Initial version. Tier `moderate`, interval 30d. See R-20261221-1 for the research basis; the first test run, for a skill, is logged in TESTS.md.
