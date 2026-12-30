# Research: simwright

Findings that back [SKILL.md](SKILL.md). Changes they caused are logged in [CHANGELOG.md](CHANGELOG.md); procedural lessons live in [LEARNINGS.md](LEARNINGS.md); test runs and their evidence in [TESTS.md](TESTS.md); schedule and state in `evergreen.json`. Protocol: MAINTENANCE.md.

Topic: Building and checking simulations of systems that change over time: agent-based, event, stock-and-flow. Tier `moderate`. Last refresh 2026-12-21; next due 2027-01-20.

## Current understanding

- Settled: most wrong simulations run without an error and look plausible; checks in a script find more than advice does (R-01, R-04, R-05 in the full notes).
- Settled: balance and step size are separate checks. A model can balance perfectly at a step that gives the wrong answer.
- Settled: intervals come from separate runs, never from the steps of one run (Law 2020).
- Settled: comparing two versions needs draws keyed by agent, step and decision; one shared seed drifts apart after the first extra draw.
- Contested: how often activation order changes conclusions. It is a check here, not a rule.
- Moving: Mesa 4 (seeding interface), library versions, and other agents' simulation skills.
- Measured here: without the skill the bare model already runs many seeds, knows queue formulas and finds a leak in one file. It fails on a step hidden in a subsystem and ships new models with no balance or step check ([baseline](../../ai-docs/notes/baseline.md)).

Full notes with links, licences, oracle table and what could not be confirmed: [ai-docs/notes/research.md](../../ai-docs/notes/research.md).

## Open questions

- Railsback and Grimm's book and Sterman's chapter 21 were not opened; their tests come through secondary sources.
- No published size at which a standard-library model should move to a library.
- No with/without measurement was found for any other simulation skill.

## Search plan

Four tracks; every refresh runs at least one query on each (scope each to the period since the last refresh; add the year). Protocol §4 explains the tracks and how tooling, practice and testing findings are judged.

Subject (the goal and the latest thinking on reaching it):

- `agent-based model time step OR verification OR conservation <year>`
- `LLM generated simulation silent failure benchmark <year>` (arXiv)
- Mesa HISTORY.md and issues: determinism, seeds, removed agents
- Official forums of each tool, platform or vendor this unit depends on (announcements, deprecations, breaking changes and known bugs often land there before the docs): `https://github.com/mesa/mesa/discussions`; a vendor Discourse, community site or the tool repository's GitHub Discussions. Search announcements first, then known issues, since the last check (`site:<forum host> <terms> <month>`, or Discourse `/latest.json`, a category `.rss`, `search.json?q=<terms> after:<date>`). Staff posts are primary sources; user posts are leads to confirm.

Tooling (skills, plugins, MCP servers, scripts, knowledge graphs built for this subject):

- `path:SKILL.md "agent-based simulation"` on GitHub code search, sorted by recently updated; `npx skills find "agent-based simulation"` and skills.sh for install counts
- `https://registry.modelcontextprotocol.io/v0/servers?search=agent-based simulation`; fallback `"agent-based simulation" mcp server site:glama.ai OR site:pulsemcp.com`
- `"agent-based simulation" skill OR plugin OR "mcp server" <year> site:github.com`
- Most used: skills.sh weekly and 24-hour installs for `agent-based simulation` (never all-time; exclude meta and installer skills); `anthropics/claude-plugins-official` and `claude-plugins-community` searched for `agent-based simulation` (record the tier)
- Practitioner test on every candidate: commit in the last 90 days, issues answered, no bundled `*.test.*` or `conftest.py` from an unknown author, author has other work in the area, ships `evals/` or paired results; `path:SKILL.md "agent-based simulation" evals OR benchmark`
- Provenance tiebreaker: which model and reasoning setting wrote each candidate (`evals.json` / frontmatter `model`, README or changelog credit, commit messages); prefer the latest frontier model at its highest reasoning setting, read over inferred
- Supersession sweep: `"agent-based simulation" skill deprecated OR superseded OR archived <year>`; archive flag on every tool already listed here

Most discussed and the converged thinking (comment volume over points; what the most-used and most-discussed sources agree on becomes a claim in Current understanding):

- `hn.algolia.com/api/v1/search_by_date?query=agent-based simulation` and `site:reddit.com/r/ClaudeAI OR r/ClaudeCode "agent-based simulation" <month>`
- OpenAlex `works?search=agent-based simulation agent&sort=cited_by_count:desc&filter=from_publication_date:<last check>`; the two most-cited through Semantic Scholar

Practice (how others use AI agents on this goal, and everything in between):

- `"how I use" OR "my workflow" "agent-based simulation" "claude code" OR codex OR cursor <year>`
- `site:arxiv.org "agent-based simulation" agent "case study" OR empirical OR telemetry <year>`
- `"agent-based simulation" site:simonwillison.net OR site:latent.space OR site:anthropic.com/engineering <year>`; hn.algolia.com `"agent-based simulation" agent` sorted by date

Testing (how work on this subject is verified, and how skills for it are tuned):

- `"agent-based simulation" verify OR validate OR "smoke test" OR checker agent <year>` (what evidence shows the job was done)
- `path:SKILL.md "agent-based simulation" test OR eval OR evals` on GitHub; `"agent-based simulation" evals OR "eval suite" OR regression "agent skill" <year>`
- `site:arxiv.org "agent-based simulation" agent evaluation OR benchmark <year>`; promptfoo, Inspect or DeepEval docs for assertion types that fit this subject

Best sources (primary first): JASSS, Winter Simulation Conference papers (informs-sim.org), Mesa and SimPy repositories, System Dynamics Society proceedings. Sources that proved noisy: listicles and scraped skill directories.

## Findings log

Newest first. One entry per material finding; a quiet refresh gets one entry saying so. `Track` is subject, tooling, practice, or testing.

### R-20261230-3 · 2026-12-30 · Travellers who choose: answers to test against
- Summary: with one gate, one due time and people who weigh the line against being early or late, the longest wait and the cost of the trip follow from the number of people, the gate's rate and three cost weights (Small and Verhoef, *The Economics of Urban Transportation*, 2007, section 3.4.3, after Vickrey 1969). In a network nobody gains by changing roads (section 3.4.4, after Wardrop 1952). Riders who come at random wait half the gap when gaps are even (section 3.2.4); for uneven gaps the wait grows with the square of their spread, a standard result on renewals, checked here.
- Checked against models written another way, 80 random settings each: gaps even, mixed, exponential and lognormal, at most 1.1% off, which is luck; drivers who move one by one until nobody gains, always within one car; a line filled step by step, at most 2.1% off, which is the step.
- In 330 random pairs of roads (seeds 3 and 4) with everyone switching to the road that was faster in the last round, the mean cost of a trip was 59 to 62% too high (median), 146% at worst. With half switching it was 7 to 8% too high. With a tenth, shrinking, it was within 0.1%.
- An independent check with other models: roads whose time grows with the fourth power of the load, two or three of them, a tenth shrinking: within 0.2% on average with 300 and 2,000 drivers, 1.0% with 30, 3.6% with 10 (worst 24%). Gaps between buses that depend on the gap before: 0.1% off. For the rush hour, departures set by the theory on an exact line gave the longest wait within 0.1% in four settings and the same cost for all; agents who learn from day to day did not get there (three settings, four schedules of learning, 2,500 days: mean cost 6 to 24% under, and the best other hour still far cheaper).
- Not in it: spread due times, a gate whose rate falls when the line is long, different people, more than two roads. The answers hold for the plain case; simplify the model to it for the test.
- Track: subject · m: 2 · led to: C-20261230-3

### R-20261230-2 · 2026-12-30 · Inner solvers that stop early: covered, no new rule
- Summary: a loop that settles prices, pressures or flows within a step has a budget of its own. With a fixed number of rounds its error grows as the mesh gets finer: at 10 rounds a step, one classical solver left a hanging beam about 160% too long on the finest of three meshes (Neural Deformable Optimizer, Zhou et al. 2026, section 4.5, https://github.com/zhojyu/nedo; the authors' figure, not rerun). Tried here on a made-up tank that is filled through one of two pipes, whose pressures are settled in 40 rounds a step. With only the time step under `steps`, `check` passed the model, with its balance and 30 seeds, and named the wrong pipe. With the rounds there too, and `"kind": "per"`, it failed and named the right one.
- A sentence about such loops in SKILL.md and method.md was tried on 2026-12-22 and left out. Three runs with the skill as it was (Sonnet 5.6) and three with the sentence all found the loop and picked the right route. The model was one short file with the loop in plain sight. A loop hidden in a subsystem, as in case H1, was not tried.
- Track: testing · m: 0 · led to: nothing; `steps` with `"kind": "per"` already does the check

### R-20261230-1 · 2026-12-30 · Solvers that pick their own step
- Summary: `solve_ivp` uses a relative tolerance of 1e-3 and no limit on the step unless told otherwise ([SciPy](https://docs.scipy.org/doc/scipy/reference/generated/scipy.integrate.solve_ivp.html)). Computed here with SciPy 1.18.1 on 594 random models of five kinds (Brusselator, FitzHugh-Nagumo, pendulum, SEIR, draining tank; RK23, RK45 and LSODA): 192 answers at 1e-3 were over 5% off. Halving the tolerance twice passed 21 of them, a tenth and a hundredth passed 2. Of the 402 right answers the halves failed 1, the tenths none. On 399 models of five other kinds (predators and prey, Van der Pol, a forced oscillator, grazing, an infused drug) halves passed 18 of 116 wrong answers and failed 3 of 283 right ones, tenths 3 and none. What tenths pass is 5.0 to 5.1% off, at the limit itself. At a hundredth 23 of the 594 answers were still wrong, 82 at a quarter; the check with tenths passed none of them.
- One dose of 0.05 to 3 hours at a random time in 100 hours, 75 runs: at 1e-3 the amount was over 5% off in 46, and 23 of these passed the step check, the worst 91% too low. Runs split at the dose were right in all 75, runs with a cap on the step just below the length of the dose in 65.
- SciPy goes no lower than a relative tolerance of 2.2e-14. Started at 1e-12, its six solvers still gave three different answers, all within 1e-9 of the reference. In a unit that makes the amounts a thousand times smaller, 41 of 106 answers were wrong instead of 26 of 107 when the absolute tolerance stayed as it was, and the same 26 when it was scaled with them.
- Found through a list on neural differential equations, whose models run on such solvers ([Awesome-Neural-Ordinary-Differential-Equations](https://github.com/ishandutta2007/Awesome-Neural-Ordinary-Differential-Equations)).
- Track: subject · m: 2 · led to: `"kind": "tol"` in `steps`, references/solvers.md

### R-20261221-1 · 2026-12-21 · Creation pass, practice
- Summary: AI-written simulations fail mostly in silence (arXiv 2611.10602, 2605.09360, abstracts) and models written from a full specification still come out wrong in some trials (arXiv 2602.10140, opened). Cost of the pass: 76 tool calls in one research agent.
- Track: practice · m: 2 · led to: rule 2, the report's list of checks not run

### R-20261221-2 · 2026-12-21 · Step size
- Summary: halve the step and judge the conclusion, not the curve (isee systems help; Zagonel and Corbet 2006).
- Track: subject · m: 2 · led to: rule 1, `check` step

### R-20261221-3 · 2026-12-21 · Existing tools
- Summary: no maintained skill does this whole job. K-Dense `simpy` covers queues only, `mesa-skills` is Mesa only, HeshamFS checks finished continuum runs and compares only first and last mass. One found suite reinstalls itself from GitHub on every activation; avoid it.
- Track: tooling · m: 1 · led to: building it; the balance is checked at every row

### R-20261221-4 · 2026-12-21 · Oracles
- Summary: a 95% interval rejected a correct queue model in 9 of 100 groups, 4 standard errors in none; analytic values tabulated.
- Track: testing · m: 2 · led to: `known`, 4 standard errors
