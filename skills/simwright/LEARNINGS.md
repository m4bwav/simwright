# Learnings: simwright

Procedural lessons for [SKILL.md](SKILL.md). Research findings live in [RESEARCH.md](RESEARCH.md); every change is logged in [CHANGELOG.md](CHANGELOG.md); test runs in [TESTS.md](TESTS.md); state in `evergreen.json`. Format and write-time gate: MAINTENANCE.md (LEARNINGS-FORMAT). Retired entries go to LEARNINGS-ARCHIVE.md with a reason.

Write an entry the moment a real signal happens: a user correction, the same error twice, a discovered workaround, an environment fact, a stated preference, a failed test or a failure in use. Check existing entries first, by meaning (`evergreen.py search "<the lesson>" --kinds learnings` finds near-duplicates in every registered unit): add / update / retire / none. Trigger and Hypothesis are required. Promote after three confirmations; retire when harmful > helpful.

## Active

### L-001 · 2026-12-21 · A checker that only knows its own fixtures passes faulty models
- Trigger: an independent review broke the first `check` 16 ways although all its tests passed
- Hypothesis: the tests were written by the author of the code, from the faults already in mind
- Rule: after changing a verdict in `sw.py`, have a fresh reader try to make it pass a faulty model, and keep each success as a test
- Evidence: C-20261221-2, T-20261221-1
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-21

### L-002 · 2026-12-21 · Agents see the symptom of a bad step and argue it away
- Trigger: bare runs of case H1 noticed the herd dying with no hunters and still ranked that plan last, "either way"
- Hypothesis: an explanation in words feels like a test
- Rule: a rejected option needs the smaller step as much as the winner does (SKILL.md, rule 1)
- Evidence: ai-docs/notes/baseline.md, T-20261221-1
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-21

### L-003 · 2026-12-21 · The balance check failed an honest model over its trace's rounding
- Trigger: a documentation example without a leak was reported as "LEAK ... off by -6e-06"; its trace had 6 decimals and the store was almost empty
- Hypothesis: tolerance scaled with the stock's size, so near zero it fell below the last decimal written
- Rule: a balance tolerance is never tighter than the rounding of the trace; test it on nearly empty stocks
- Evidence: C-20261221-3, `test_rounded_trace_is_not_a_slow_leak`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-21

### L-004 · 2026-12-21 · An honest model was refused because a null meant "none"
- Trigger: a model printed null for the day of the first death in runs without a death, and one `known` case on that value stopped the whole check; the fix for `known` left `extremes` with the same fault
- Hypothesis: the list of values that must be numbers was built once for all runs, not for the runs that test them
- Rule: demand a value only in the runs that test it, and when the rule of one check changes, try the same input on the other checks
- Evidence: C-20261221-5, `test_null_may_mean_none_except_where_a_number_is_due`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-21

### L-005 · 2026-12-22 · Output that stays the same is no proof of a fault
- Trigger: a rule that failed every model whose results do not change with the acting order also failed two honest settlements: in one all people are alike, in the other nobody runs short
- Hypothesis: "not wired in" and "cannot matter here" give the same output, and only the author can tell them apart
- Rule: when a changed setting changes nothing, say "tested nothing" and let the author give the reason; fail only where the report's own numbers rest on that setting (step, seed)
- Evidence: C-20261222-1, `test_an_order_that_changes_nothing`, `test_a_total_that_never_moves`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-006 · 2026-12-22 · A model that prints its settings back looks as if it used them
- Trigger: a shop model that ignored its seed, its step and its number of mechanics passed every check, because its output repeated all three
- Hypothesis: "did anything change" was asked of the whole output, and an echo always changes
- Rule: before two outputs count as different, leave out numbers that only repeat the setting that was changed; try every new check on a model that prints its settings, in the same unit and in another, and with the setting written as text
- Evidence: C-20261222-1, C-20261223-2 (options as text), `test_a_setting_printed_back_is_no_output`, `test_a_seed_column_in_the_trace_is_no_luck`, `test_options_with_one_output_are_named`
- Scope: skill
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-12-23

### L-007 · 2026-12-22 · Runs that share a folder mix their numbers, often without an error
- Trigger: an honest model that writes its settings to a file with a fixed name gave a yield of 107.7 instead of 99.6; by chance the check failed, crashed or could have passed
- Hypothesis: each run is a process of its own, but all of them start in the folder of the trust file
- Rule: run the model once by itself and look at what it wrote there, before running many at once
- Evidence: C-20261222-2, `test_a_model_that_writes_in_its_folder`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-008 · 2026-12-22 · A limit chosen by feel is wrong in both directions
- Trigger: with three options, two steps and two orders the check failed a third of the honest models. A mean that was 10% too high passed five times in six. The first repair then called two thirds of the true winners a tie
- Hypothesis: every comparison had a limit of its own (2 or 4 standard errors), and nobody had counted how often the whole check is wrong
- Rule: run `tests/rates.py` before and after a change to a limit or a ranking, and read all its columns. What a rule gains on faulty models it often costs on honest ones
- Evidence: C-20261222-3, `test_how_often_a_check_is_wrong`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-009 · 2026-12-22 · A number that is printed but never compared looks checked
- Trigger: two faulty models passed while their own report showed the fault: a worst tenth of 142.6 that becomes 197.6 at a smaller step, and a table with 2440, 1240 and 2399 under "smaller steps give the same conclusion"
- Hypothesis: the check compared the mean at the first and the last step size; the report had grown by numbers nobody compared
- Rule: when a number is added to the report, compare it too or say beside it that nothing did. Read the whole report of a faulty model that passes: the fault is often in it
- Evidence: C-20261222-4, `test_a_spread_that_is_only_step_error`, `test_a_fault_that_only_the_middle_step_shows`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-010 · 2026-12-22 · Differences that are all equal look certain
- Trigger: the new comparison of spreads failed honest models with six seeds. Three of six runs gave 100 and three gave 0, so every run lay 50 from the point half way, the differences did not vary, and nothing counted as luck
- Hypothesis: with few runs and an outcome of two values, the estimate of luck can be zero by accident
- Rule: try a new comparison with 6 seeds and a yes-or-no outcome before the usual cases (`tests/rates.py --seeds 6 tenth`), and look at each check whose verdict changed
- Evidence: C-20261222-4, `test_a_spread_that_is_only_step_error`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-011 · 2026-12-22 · A setting that the check picks itself must be one an honest model can run at
- Trigger: a shop with a weekly market was refused, because the check tried steps of 3 days, on which no week ends; at 7 days and at 1 day its answer was the same
- Hypothesis: the sizes came from arithmetic, half and rounded down, and nobody asked what the interval stands for
- Rule: for each value the check chooses, try one honest model that cannot use it, before a difference there counts as a fault
- Evidence: C-20261222-5, `test_a_whole_step_goes_to_sizes_that_divide_it`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-012 · 2026-12-22 · A limit has to know the unit and the digits of the numbers it judges
- Trigger: a pump that hid 1% of each dose passed in moles and failed in nanomoles, and more than a fifth of the honest traces with few digits or in 32 bits were called leaks
- Hypothesis: the tolerance had only met stocks between 1 and 1,000 with every digit, as our own templates write them
- Rule: try a new limit on the same trace times 1e-9 and times 1e9, written with 6 digits, 7 digits and 2 decimals, and in 32 bits, with the flows in 32 and in 64. Count how often a whole check is wrong: it reads 30 traces, so an error in 1 of 100 traces fails 1 check in 4. For every new excuse, write first the faulty model that would hide behind it, such as a purse that drops its cents or a tank that is always full
- Evidence: C-20261222-7, the tests in `Units`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-013 · 2026-12-22 · A child whose parent has ended can no longer be found from the parent
- Trigger: at the time limit an endless model went on running, because the script that had started it was gone. Stopping `sw.py` left every model running
- Hypothesis: the search went from parent to child, and no test had a launcher that leaves first
- Rule: tie a run together before it begins, a job on Windows and a session elsewhere. Test with a launcher that waits, one that leaves, and with `sw.py` stopped while runs are going
- Evidence: C-20261222-7, `test_endless_model_is_stopped_with_its_children`, `test_models_end_with_the_script`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-22

### L-014 · 2026-12-22 · Trying until one passes finds luck
- Trigger: `sweep` confirmed its pick on fresh seeds and still, among 200 settings that all miss their claim by a little, named one in 59 of 60 sweeps
- Hypothesis: the confirmation was strict enough for one setting, and nobody had counted how many get their turn
- Rule: where code goes on until something passes, divide the chance of an error by the number of candidates. Measure with 1, 20 and 200 candidates that are all a little too bad, then put a good one among them: it still has to be found. Do both. Fetch the runs that are lacking in one go, because every look between is one more chance to fail by luck
- Evidence: C-20261222-8; C-20261222-9, where `check` had the same fault. Its first repair was measured with a good option among the bad ones only, and without one it still let two options at 90% through in 14 of 100 checks. With a look after every 30 runs, an option that holds in 99.5% where 99% are needed was kept in 62 of 100 checks, not in 75. Tests: `test_a_sweep_of_many_settings_is_not_won_by_luck`, `test_the_best_option_does_not_hold_its_claim_by_luck`, tests/rates.py
- Scope: skill
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-12-22

### L-015 · 2026-12-23 · "Not shown" is not "shown not"
- Trigger: two honest options that hold in 97% of the runs, where 95% are needed, got the sentence "no option meets the claim". Beside it stood ranges that reach 97%
- Hypothesis: the measurements counted how often the best option is a wrong one, not how often a sentence of the report is false. Their options each had luck of their own, while real options run on the same seeds, so a bad seed is bad for all
- Rule: for every sentence that the report states as a fact, count how often it is false for honest models, with options that share their luck as well. Where luck can explain the numbers, say what more seeds may show
- Evidence: C-20261223-1, `test_what_is_said_about_the_claim_is_true`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-23

### L-016 · 2026-12-23 · "Nothing changed" means little when the output can hardly change
- Trigger: an honest yes/no model failed its step check as "not wired in", in 7 of 100 checks with new luck at every step and in 8 or 9 of 10 with the luck of each seed kept
- Hypothesis: the rule was made for numbers with many digits, where the same output in 90 runs cannot be chance
- Rule: before a check calls "no change" a fault, count how often an honest model shows none. When that is often, say "cannot tell" and name what to print. Measure with the luck of each seed kept, as models are told to do it
- Evidence: C-20261223-2, `test_a_yes_or_no_that_never_changes`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-23

### L-017 · 2026-12-23 · A number worked out from an input looks like a result
- Trigger: a pond model that ignored the depth of the pond passed every check, because its price, worked out from the depth, differed between the options
- Hypothesis: L-006 left out numbers that equal a setting, and a price is a setting times a constant. No list of formulas is long enough
- Rule: do not ask what a number looks like, ask what moves it, and by how much. One that neither luck nor a smaller step ever changes shows only that the input was read. Try each check on a model that prints something worked out from the setting under test, once at the end and once added up step by step, and on an honest one whose results are all in proportion to it
- Evidence: C-20261223-3, `test_a_price_does_not_show_that_an_option_is_used`, `test_options_that_differ_by_a_price_only`. The first repair still passed a lake whose licence was added up day by day: the step moved it by 1e-13. The second one doubted an honest medicine model, in which every level is in proportion to the dose (`test_a_price_added_up_day_by_day_does_not_show_it_either`)
- Scope: skill
- Status: active · helpful 2 · harmful 0 · last_confirmed 2026-12-23

### L-018 · 2026-12-23 · A newcomer copies the example, and with it what the model does not need
- Trigger: a session with the README alone had a sound daily model of hens and eggs. The only example of `trust.json` it could find was the template with people in it, so it cut the day into smaller steps as well, and the step check failed on eggs eaten in fractions
- Hypothesis: an example is read as a list of requirements
- Rule: show the least that a program must have before the template that has everything, and say when a part is not needed (`"steps": "a day is a real day here"`)
- Evidence: README.md, "Check a program you already have"; the runs in ai-docs/notes/first-use.md; `test_the_example_in_the_readme`
- Scope: skill
- Status: active · helpful 1 · harmful 0 · last_confirmed 2026-12-23
