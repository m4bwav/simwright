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
