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
