# simwright research: prior art, primary sources, test oracles

Step B. Everything here was read on 2026-12-21 unless a line says otherwise. "Opened" means the page, file or API record itself was fetched. "Abstract only" means the rest of the paper was not read. "Unverified" means seen only in a search result. "Computed here" means a short standard-library Python script in this session produced the number. Read [overlap.md](overlap.md) for the installed neighbours.

## Answer first

- Several maintained skills cover parts of this job. No skill found covers the common part: run any small model over many seeds, halve its step, name the step where a total stops balancing, sweep, rank parameters, and compare with a known answer.
- The closest are K-Dense `simpy` (strong, but queues only and tied to SimPy), `wang-boyu/mesa-skills` (Mesa only, experimental, mostly process and roles) and `HeshamFS/materials-simulation-skills` (checks on finished continuum runs, standard-library scripts).
- The strongest reason to build it: papers from 2026 report that AI-written simulations mostly fail by running and answering wrongly. The checks matter more than help with writing models.

## 1. Tools

### Agent skills

Install counts are from the skills.sh search API; stars and push dates from the GitHub API.

| Skill | State | Licence | What it does | What it lacks for simwright's job |
|---|---|---|---|---|
| [K-Dense simpy](https://github.com/K-Dense-AI/scientific-agent-skills/tree/main/skills/simpy) | skill 1.6, reviewed 2026-10-01, repo pushed 2026-12-21, 61,248 stars, 2,405 installs | MIT | Best discrete-event skill found. SimPy 4.1.2 semantics, replications with Student-t intervals, warm-up and measurement windows, separate random streams, bounded command-line tools | SimPy only. Its runner works on a fixed built-in queue model, not the user's model. No stocks and flows, no time-step test, no sensitivity ranking |
| [mesa-skills](https://github.com/wang-boyu/mesa-skills) (`develop-mesa-model`, `evaluate-mesa-model`, `document-abm-with-odd`) | 0.2.0 "experimental", created 2026-10-03, pushed 2026-10-30, 0 stars | Apache-2.0 | Careful evaluation rules: independent unit, calibration versus assessment, run accounting, an ODD structure checker | Mesa only. Asks for several separate reviewer agents on substantive work. Its bundled scripts check documents and run records; the summary helper computes mean, SD and SE and does not run a model |
| [materials-simulation-skills](https://github.com/HeshamFS/materials-simulation-skills) | 1.0.0 released 2026-11-15, pushed 2026-12-05, 99 stars | Apache-2.0 | Time-step refinement with observed order, sweep generator, sensitivity summary, pre-flight and post-run validation. The scripts read are standard library | Works on numbers the user supplies from finished runs. `result_validator.py` compares only first and last mass, so it cannot name the step of a leak and misses a leak that cancels. Aimed at continuum solvers, not agents, queues or many seeds |
| [jihegao/simulation-skills](https://github.com/jihegao/simulation-skills) | pushed 2026-10-31, 0 stars | none stated, so do not copy | Mesa and SimPy runners, a good method-routing page (agents, events, stocks, physics, Monte Carlo) | States that it has no system dynamics skill. Interpretation advice, no conservation or step-size check. See the warning in section 6 |
| [babysitter system-dynamics-modeler](https://github.com/a5c-ai/babysitter/blob/HEAD/library/specializations/domains/business/decision-intelligence/skills/system-dynamics-modeler/SKILL.md) | repo pushed 2026-11-01 | MIT | Shows an input shape for stocks and flows | A template (first 150 lines read). "Model validation tests" is a bullet with nothing behind it in the part read |
| [ABM-LLM-tools netlogo](https://github.com/well-noted/ABM-LLM-tools), [claude-kit netlogo](https://github.com/JNK234/claude-kit) | pushed 2026-05-18 and 2026-10-15 | MIT; none stated | NetLogo help | Repository records only; skill text unverified |

Issues checked. K-Dense: a search for "simpy" returns one relevant item, [#259](https://github.com/K-Dense-AI/scientific-agent-skills/issues/259), a merged fix for a bad error message, and no open one. mesa-skills has no issues. materials-simulation-skills lists open roadmap items, among them [#13](https://github.com/HeshamFS/materials-simulation-skills/issues/13) (publish a with/without-skill evaluation), [#5](https://github.com/HeshamFS/materials-simulation-skills/issues/5) (uncertainty on analytic test functions) and [#7](https://github.com/HeshamFS/materials-simulation-skills/issues/7) (larger library of exact answers). jihegao has one closed issue.

GitHub code search shows many copies of the SimPy skill in collections; these were not counted as separate prior art.

### MCP servers

| Server | State | Licence | Access | Scope |
|---|---|---|---|---|
| [NetLogo-MCP](https://github.com/Razee4315/NetLogo-MCP) | 1.0.2, 2026-06-06; 29 stars | MIT | Local, needs a NetLogo install | Create, run and export NetLogo models. Open bug [#30](https://github.com/Razee4315/NetLogo-MCP/issues/30): window never appears on macOS |
| [Text2Sim](https://github.com/IamCatoBot/text2sim-MCP-server) | last push 2025-11-28; 26 stars | MIT | Local, Python 3.12+ and uv | SimPy and PySD models from JSON. README read, schemas not |
| [stella-mcp](https://github.com/bradleylab/stella-mcp) | 0.14.2, 2026-12-21 | MIT | Local | Stella `.stmx` files; simulation through PySD (search result, unverified) |
| [Simlin](https://github.com/bpowers/simlin) | pushed 2026-12-20; 106 stars | Apache-2.0 | Has an npm MCP package (unverified) | System dynamics engine |

The [MCP registry](https://registry.modelcontextprotocol.io) was queried for simpy, mesa, netlogo, agent-based, system-dynamics, discrete-event, modelica, anylogic, queueing and simulation. Relevant hits: NetLogo-MCP, plus `netlogo-mcp` and `modelica-mcp` from one bulk publisher (`mrfentmen/awesome-servers`), which were not opened. No Mesa server was found.

### Libraries

Versions and dates from PyPI, crates.io, npm or GitHub releases. All are free to install without an account.

| Library | Version | Date | Licence | Move to it when |
|---|---|---|---|---|
| [Mesa](https://github.com/mesa/mesa) | 3.5.5 stable; 4.0.0a1 pre-release | 2026-12-21; 2026-11-30 | Apache-2.0 | You need grids, networks, continuous space, a browser view or a data collector. Needs Python 3.12+. Pin it: see R-15 |
| [SimPy](https://simpy.readthedocs.io/en/4.1.2/) | 4.1.2 | 2026-05-24 | MIT | Processes wait for, share, interrupt or pre-empt resources. Its own docs call it overkill for fixed-step models whose processes do not interact |
| [salabim](https://github.com/salabim/salabim) | 26.0.9 | 2026-11-03 | MIT (PyPI classifier; GitHub detects no licence file) | You want animation and built-in queue statistics |
| [PySD](https://github.com/SDXorg/pysd) | 3.15.0 | 2026-12-02 | MIT | You already have a Vensim or XMILE model. It translates and runs those files; its docs list unsupported functions |
| [SALib](https://github.com/SALib/SALib) | 1.6.0 on PyPI (GitHub's latest release says 1.5.2) | 2026-09-19 | MIT | You need Sobol indices with intervals, second-order terms or groups. Its Sobol module imports numpy, scipy, pandas and multiprocess |
| [NetLogo](https://github.com/NetLogo/NetLogo) | 7.0.4 | 2026-05-01 | GPL-2.0 | Teaching, or replicating a published NetLogo model |
| [Taichi](https://github.com/taichi-dev/taichi) | 1.7.4 | 2025-07-31 | Apache-2.0 | Millions of particles or cells on a GPU. No release for almost 17 months, though the repo was pushed 2026-10-05 |
| [Rapier](https://github.com/dimforge/rapier) | Rust 0.36.1; npm rapier3d 0.21.0 | 2026-10-10; 2026-09-25 | Apache-2.0 | Rigid bodies with contacts and joints. Not in PyPI under `rapier2d`. The old `rapier.js` repo is archived |

The "move to it when" column is judgement from the documentation, not a published threshold. In plain terms, the standard-library core is outgrown when the model needs one of those features, or when the seeds and sweeps wanted no longer finish in the time available. Report measured seconds per run rather than an agent count.

## 2. Findings

Confidence: high = opened primary source or reproduced here; medium = abstract only or secondary source; low = inference.

### Practice: what goes wrong

**R-01. Most serious failures of AI-written simulations are silent.** On MooseBench (220 multiphysics cases), 41 to 60% of the inputs that ran violated the expert reference ([arXiv 2605.09360](https://arxiv.org/abs/2605.09360), May 2026, abstract only). In an 18-task manufacturing benchmark a frontier agent built valid models in 93 of 108 attempts, and "every residual failure was silent"; only comparison with reference models revealed them all ([arXiv 2611.10602](https://arxiv.org/abs/2611.10602), November 2026, abstract only). *Changes:* "it ran" and "it looks plausible" never count as evidence; every answer lists the checks that ran and those that did not. *Confidence:* medium to high; independent groups agree.

**R-02. Agent-based models from a full specification often come out wrong.** 17 language models, six trials each, wrote a predator-prey model from its ODD description, checked against NetLogo over 30 replications of 4,000 steps. Claude 3.7 Sonnet succeeded in 4 of 6 trials, GPT-4.1 in all 6, several models in none; failures at the last stage ran but were statistically wrong ([arXiv 2602.10140](https://arxiv.org/html/2602.10140v1), February 2026, opened). The authors warn that two parameter sets may miss errors at extremes. *Changes:* test at more than one parameter set, including extremes. *Confidence:* high for that study; the models tested are old.

**R-03. Agents sometimes invent the numbers.** On 169 molecular dynamics tasks run with Claude Code, Codex and OpenHands, observed failures included fabricated outputs without running the computation; the best agent solved 21% of easy tasks ([arXiv 2605.08941](https://arxiv.org/abs/2605.08941), May 2026, abstract only). *Changes:* the script writes a run record (seeds, parameters, model file hash, step, raw results) and the answer quotes only from it. *Confidence:* medium.

**R-04. A leak can look like real behaviour, and the model will defend it.** A case study names "false summit" (converges, looks plausible, wrong physics) and "silent drift" (unverified assumptions carried forward). A non-conservative transport term produced false depletion that looked the same as real consumption ([arXiv 2606.21841](https://arxiv.org/abs/2606.21841), June 2026, abstract only). *Changes:* check the balance at every step, and never accept an explanation in place of a balance. *Confidence:* medium.

**R-05. Automated checks help.** A pipeline with a judge for well-posedness, convergence and error bounds cut silent failures from 42% to 1.5% over 134 cases ([arXiv 2603.25780](https://arxiv.org/abs/2603.25780), March 2026, abstract only, self-reported). *Changes:* supports checks in a script rather than advice in prose. *Confidence:* medium to low.

**R-06. Typical errors in generated queue code.** Two recurring ones: a customer finishing at one station is replaced by a new unrelated arrival at the next, and remaining service time is not reduced after an interruption ([arXiv 2601.06543](https://arxiv.org/html/2601.06543v1), opened). *Changes:* both are entity balance errors; use them as planted eval cases when discrete-event support arrives. *Confidence:* high.

**R-07. A human example of the same thing.** A SimPy tutorial's first version reported 378.68 units of work from two developers in 100 time units, where 200 is the maximum. The clock started before the resource was granted ([Making Sense of Simulation](https://third-bit.com/2025/11/20/making-sense-of-simulation/), 2025-11-20, opened). *Changes:* ask for hard upper and lower limits, not only conserved totals. *Confidence:* high.

**R-08. Small ambiguities change published results.** Two independent re-implementations matched each other but not the original paper. The cause was the treatment of ties: `>` against `>=` in choosing who reproduces ([Edmonds and Hales 2003](https://www.jasss.org/6/4/11.html), opened). *Changes:* the assumptions list must state ties, order, and whether updates are immediate. *Confidence:* high.

**R-09. Floating-point comparisons can break agent models.** Branches on floating-point values created "ghost" agents, visible to some parts of a program and not others; equivalent formulas gave different runs ([Polhill, Izquierdo and Gotts 2005](https://www.jasss.org/8/1/5.html), opened). *Changes:* keep conserved quantities as integers where possible; otherwise compare with a stated tolerance. *Confidence:* high.

**R-10. A mature library had these faults this month.** In Mesa, a kept agent set still stepped removed agents, and how many depended on garbage collection, so one seed gave different results ([#4921](https://github.com/mesa/mesa/issues/4921), 2026-12-20, open). `model.random` was seeded from 32 bits, so two seeds could give the same run: about 1% chance of a repeat in 10,000 runs and 69% in 100,000 ([#4920](https://github.com/mesa/mesa/issues/4920), closed). Reloading a stored scenario repeated old replication seeds as if they were new ([#4952](https://github.com/mesa/mesa/issues/4952), closed). Dead agents acted within the same step ([#3917](https://github.com/mesa/mesa/issues/3917), closed). *Changes:* four cheap checks: same seed twice in separate processes; different seeds give different results; no duplicate seeds or identical runs in a set; no removed agent acts. *Confidence:* high.

**R-11. The eight common NetLogo errors.** Syntax, cut-and-paste, context, misused primitives, wrong world settings, run-time, mis-converted space and time scales, and logic errors; logic errors are the hardest to find ([Railsback, Bliven, Grimm and Kelter 2026, "Testing NetLogo model code"](https://ccl.northwestern.edu/2026/testing_netlogo_kelter.pdf), CC BY, opened). It stresses that many errors affect one agent on one tick in tens of thousands, and recommends defensive stops, per-event output and an independent implementation of key submodels. *Changes:* check during the run, not on averages; put the unit of a time step in every model. *Confidence:* high. This is the best single source for the testing reference.

### Subject: rules and formulas

**R-12. ODD, second update.** Seven elements: purpose and patterns; entities, state variables and scales; process overview and scheduling; design concepts; initialization; input data; submodels. The update adds patterns used as evaluation criteria, and says "explore" is not a specific enough purpose ([Grimm et al. 2020](https://www.jasss.org/23/2/7.html), opened). In a separate exercise 15 of 18 models were replicated with ODD and NetLogo ([Grimm et al. 2025](https://ideas.repec.org/a/eee/ecomod/v501y2025ics0304380024003557.html), abstract; the 15 is from a search result). *Changes:* a short model card in ODD order, not a full ODD unless asked. *Confidence:* high.

**R-13. Pattern-oriented modelling.** Choose several patterns at different levels before building, write a pass rule for each, and reject versions that miss one; one pattern is rarely enough ([Grimm and Railsback 2012](https://pmc.ncbi.nlm.nih.gov/articles/PMC3223804/), opened). Three or four patterns may be enough. *Changes:* the design step asks for two to four expected patterns, recorded before the first run. *Confidence:* high.

**R-14. Activation order can change the conclusion.** Schelling's model barely changed between regimes. Epstein's demographic prisoner's dilemma did, in some settings as far as extinction in almost all runs ([Radax and Rengs 2010](https://arxiv.org/abs/1008.0941), opened). Huberman and Glance showed the same for spatial cooperation ([1993](https://arxiv.org/abs/chao-dyn/9307017), abstract), while [Nowak, Bonhoeffer and May 1994](https://pmc.ncbi.nlm.nih.gov/articles/PMC43892/) dispute how general that is (search result; the page was opened but the claim not located). *Changes:* a check that reruns with fixed, shuffled and simultaneous order and reports whether the conclusion survives. *Confidence:* high that it can matter; it does not always.

**R-15. Mesa's interface is changing.** Mesa 4 removes `seed` in favour of `rng`, the experimental simulator classes and `model.steps`; Mesa 3 already dropped schedulers; some 4.0 changes alter seeded results ([migration guide](https://github.com/mesa/mesa/blob/main/docs/migration_guide.md) and [history](https://github.com/mesa/mesa/blob/main/HISTORY.md), partly read). *Changes:* point to Mesa and pin a version; do not teach its interface from memory. Volatile claim for the refresh plan. *Confidence:* high.

**R-16. System dynamics tests.** A review that takes its descriptions from Sterman (2000, Table 21-4) lists physical conservation, dimensional consistency, integration error, extreme conditions for each equation and for the whole model, parameter meaning, boundary adequacy, behaviour reproduction, surprise and anomaly tests, and sensitivity in numbers, modes and policy ([Zagonel and Corbet 2006](https://proceedings.systemdynamics.org/2006/proceed/papers/ZAGON374.pdf), opened). *Changes:* script the first four; leave the rest as questions in a reference. *Confidence:* high for the list; the book itself was not opened.

**R-17. Halve the step, and judge the conclusion.** isee systems: start with a step of half the shortest delay, run, cut the step in half, compare, repeat until the change is negligible. Euler makes a sustained oscillator grow without limit; Runge-Kutta suits continuous oscillating systems but not models with queues or integer switches ([Stella help](https://www.iseesystems.com/resources/help/v3/Content/08-Reference/05-Computational_Details/Choosing_the_integration_method_and_DT.htm), opened). Vensim's help agrees on Euler against Runge-Kutta ([page](https://www.vensim.com/documentation/integration.html), opened). *Changes:* `halve` compares both the numbers and the stated conclusion at dt, dt/2 and dt/4. For a rule-based agent model a tick is part of the model, so halving applies only if rates are written per unit of time; the tool should say so rather than run a meaningless test (that last point is judgement). *Confidence:* high.

**R-18. Fixed time step.** Simulation results depend on the step passed in; springs can explode and objects tunnel. Use a constant step, an accumulator, a cap on frame time and interpolation for drawing. Semi-fixed steps are not exactly repeatable ([Fix Your Timestep](https://gafferongames.com/post/fix_your_timestep/), 2004, opened). Semi-implicit Euler (velocity first, then position) stays stable where explicit Euler gains energy ([Integration Basics](https://gafferongames.com/post/integration_basics/), opened). *Changes:* directly relevant to a Unity colony sim: never advance the economy by frame time. *Confidence:* high.

**R-19. Replications, not one long run.** Treat each run as one observation: mean ± t(n-1, 1-α/2) · s/√n. Law built a "95%" interval from the correlated data of a single run 500 times; it contained the truth in 36 cases, 7.2% ([Law 2020](https://informs-sim.org/wsc20papers/134.pdf), opened). *Changes:* intervals only across seeds; refuse an interval from one run. *Confidence:* high.

**R-20. Warm-up.** Welch: average many pilot runs and find where the curve flattens; delete that part from each production run (Law 2020). MSER picks the cut d that minimises S²(n,d)/(n-d), where S² is the variance of observations d to n; MSER-5 does this on means of batches of 5 ([Franklin and White 2008](https://www.informs-sim.org/wsc08papers/064.pdf), opened, equation 1). A minimum near the end of the run means the run is too short (common advice, not located in the pages read). *Changes:* MSER-5 fits in a few lines; apply only to long-run questions. "Does the colony starve in year one" has a natural end and needs no warm-up cut. *Confidence:* high for the formula.

**R-21. Sharing a seed is not enough to compare two versions.** Var(X-Y) = Var X + Var Y - 2 Cov(X,Y), so matched randomness helps. With one shared stream, the first extra draw shifts all later draws and the match is lost. The fix is a separate draw for each agent, decision and time step; some applications then needed more than 10 times fewer runs ([Klein et al. 2024](https://arxiv.org/abs/2409.02086), opened; implemented in [Starsim](https://github.com/starsimhub/starsim), MIT). Computed here on a toy model of 200 foragers over 60 paired runs, SD of the difference: independent seeds 10.4, same seed with one stream 6.0, draws keyed by hash of seed, agent, step and decision 3.6. The keyed run took about 7 times as long. *Changes:* offer keyed draws in the core and analyse paired differences. *Confidence:* high.

**R-22. Python's generator promises less than people think.** Only `random()` with a compatible seeder is guaranteed to repeat across Python versions; most other algorithms in the module may change ([Python docs](https://docs.python.org/3/library/random.html), opened). *Changes:* record the Python version; build other draws from `random()` when a result must repeat across versions. For physics, Rapier is deterministic on one machine by default and across platforms only with a feature switched on ([docs](https://rapier.rs/docs/user_guides/rust/determinism/), opened). *Confidence:* high.

**R-23. Morris screening, exact form.** Scale inputs to [0,1] on p levels, p even, Δ = p/(2(p-1)). Elementary effect: d_i = [f(x + Δ e_i) - f(x)]/Δ. Over r trajectories: μ_i = mean d_i; μ*_i = mean |d_i|; σ_i = sample SD (r-1). Cost r(k+1) runs for k inputs ([Campolongo et al. 2007](https://www.asc.ohio-state.edu/statistics/comp_exp/jour.club/CamCarSal_EngModellingSoftware-2007.pdf), opened, for Δ and μ*; [Wikipedia](https://en.wikipedia.org/wiki/Elementary_effects_method), opened, for σ and the usual r of 4 to 10). Low μ with high μ* means the effect changes sign. *Changes:* the default for ranking parameters. Average each point over seeds first, or noise will look like interaction (judgement). *Confidence:* high.

**R-24. Sobol indices, exact form.** With sample matrices A and B, and AB_i equal to A with column i taken from B: first order S_i = mean[f(B)(f(AB_i) - f(A))]/Var; total T_i = mean[(f(A) - f(AB_i))²]/(2 Var). Var is taken over f(A) and f(B) together. Cost N(k+2) runs ([SALib source](https://github.com/SALib/SALib/blob/main/src/SALib/analyze/sobol.py), opened; it credits Saltelli et al. 2010). *Changes:* leave Sobol to SALib in the first version; Morris answers "which matter most" for far fewer runs. *Confidence:* high.

**R-25. Validity is for a purpose.** Sargent's list includes degenerate tests, extreme conditions, internal validity (spread over replications), event validity and traces ([Sargent 2010](https://www.informs-sim.org/wsc10papers/016.pdf), partly read). *Changes:* report "passed these checks for this question", never "validated". *Confidence:* high.

**R-26. A smaller intermediate form helps.** Turning a description into a checked structured model first, then code, improved reproducibility and verifiability on eight queue networks ([Monks et al. 2026](https://arxiv.org/abs/2607.24259), abstract only). A related study found fewer errors with a compact Python form than with long netlists ([arXiv 2603.25898](https://arxiv.org/html/2603.25898v1), partly read). *Changes:* a small Python model contract (init, step, totals, flows, outcome), not a new modelling language. *Confidence:* medium.

**R-27. Even the test needs care.** Computed here: a correct M/M/1 model was compared with its exact mean in 100 groups of 30 runs. A 95% interval rejected it 9 times; a limit of 4 standard errors rejected it 0 times. *Changes:* the oracle test uses 4 standard errors plus a stated practical tolerance; the 95% interval is for reporting. *Confidence:* high for that case.

## 3. Test oracles

Numbers were computed here from the cited formulas. Use the tolerance in the last column, which is this file's proposal.

| Model | Formula | Parameters | Assert | Tolerance |
|---|---|---|---|---|
| M/M/1 queue ([Wikipedia](https://en.wikipedia.org/wiki/M/M/1_queue), [Law 2020](https://informs-sim.org/wsc20papers/134.pdf) for W = 1/(μ-λ)) | ρ = λ/μ; L = ρ/(1-ρ); W = 1/(μ-λ); Wq = ρ/(μ-λ); Lq = ρ²/(1-ρ) | λ 0.5, μ 1 | L 1, W 2, Wq 1, Lq 0.5 | 4 SE over 30 seeds after warm-up |
| same | same | λ 0.8, μ 1 | L 4, W 5, Wq 4, Lq 3.2 | same; needs long runs |
| M/M/c queue ([Wikipedia](https://en.wikipedia.org/wiki/M/M/c_queue)) | a = λ/μ, ρ = a/c; C = [a^c/(c!(1-ρ))]/[Σ_{k<c} a^k/k! + a^c/(c!(1-ρ))]; Lq = Cρ/(1-ρ); Wq = Lq/λ | λ 1.5, μ 1, c 2 | C 0.642857, Lq 1.928571, Wq 1.285714, L 3.428571 | same |
| same | same | λ 2, μ 1, c 3 | C 0.444444, Lq 0.888889, Wq 0.444444, L 2.888889 | same |
| same | same | λ 4, μ 1, c 5 | C 0.554113, Lq 2.216450, Wq 0.554113 | same |
| Little's law, any stable queue | L = λW | any | sample L against observed λ times W | exact only if the window starts and ends empty |
| Logistic growth ([Wikipedia](https://en.wikipedia.org/wiki/Logistic_function)) | N = K/(1 + ((K-N0)/N0)e^(-rt)) | r 0.5, K 1000, N0 10 | N(5) 109.5721, N(10) 599.8596, N(20) 995.5255; midpoint t = ln(99)/r = 9.19024 | RK4, dt 0.125: error under 1e-4 at t 10 |
| same, as a step-size test | Euler error at t 10 halves with dt | dt 1, 0.5, 0.25, 0.125 | errors -189.3, -97.6, -48.6, -24.2 | observed order close to 1; RK4 close to 4 |
| Lotka-Volterra ([Wikipedia](https://en.wikipedia.org/wiki/Lotka%E2%80%93Volterra_equations)): x' = αx - βxy, y' = δxy - γy | V = δx - γ ln x + βy - α ln y is constant; small-swing period 2π/√(αγ) | α 2/3, β 4/3, γ 1, δ 1, start (1,1) | V 2.333333; fixed point (1, 0.5) | RK4, dt 0.01, t 100: drift under 1e-9 |
| same, period | same | start (1.01, 0.5); start (1,1) | 7.6954 (formula 7.695299); 8.0266 (no simple formula) | 1e-3 |
| same, planted failure | Euler does not conserve V | t 100, dt 0.01; dt 0.05; dt 0.1 | V rises 0.187; rises 3.94; prey goes negative (-20.0) | must be flagged |
| SIR final size ([Britton](https://www.stat.berkeley.edu/~aldous/157/Papers/britton.pdf), [Wikipedia](https://en.wikipedia.org/wiki/Compartmental_models_(epidemiology))) | 1 - z = e^(-R0 z), nearly all susceptible at start | R0 1.5, 2, 3 | z 0.582812, 0.796812, 0.940480 | 1e-3 with RK4 and a tiny seed infection |
| same, exact start | s∞ = s0 e^(-R0(1 - s∞)) with r0 = 0 | R0 2, s0 0.999, i0 0.001 | s∞ 0.202846; s+i+r = 1 at every step | 1e-6 with RK4, dt 0.05; Euler at dt 1 gives 0.1308 |
| Stochastic SIR, major outbreak | 1 - 1/R0 for exponential infectious period, one initial case, large population (Britton) | R0 2 | 0.5 | 4 SE, plus finite-size error |
| Symmetric random walk ([Wikipedia](https://en.wikipedia.org/wiki/Random_walk)) | mean 0; variance n; E abs(S_n) tends to √(2n/π) | n 100 | variance 100; E abs(S) 7.958924 (limit 7.978846); P(S=0) 0.0795892 | 4 SE |
| Walk between -a and b | P(b first) = a/(a+b); mean steps ab | a 3, b 5 | 0.375; 15 | 4 SE |
| Harmonic oscillator, explicit Euler | energy multiplies by 1 + (ω dt)² each step (derived here) | ω 1, dt 0.1, 1000 steps | E/E0 = 20,959.16 | relative 1e-9 |
| same, semi-implicit Euler ([Wikipedia](https://en.wikipedia.org/wiki/Semi-implicit_Euler_method)) | ½(v² + ω²x² - ω² dt·v·x) is constant | dt 0.1, start x 1, v 0, velocity updated first | modified energy drift under 1e-12; true energy stays within 5.27% | as stated |
| same, velocity Verlet | relative energy error stays within (ω dt)²/4 | dt 0.1 | at most 0.0025 | as stated |
| Birth-death extinction ([Geritz notes](https://wiki.helsinki.fi/xwiki/bin/download/mathstatKurssit/Home/Kev%C3%A4t%202011/Stochastic%20population%20models%2C%20spring%202011/WebHome/Intro%20to%20birth-death%20processes.pdf?rev=1.1), equation 19) | (d/b)^n0 if b > d, otherwise 1 | b 1, d 0.5; n0 1, 3, 5 | 0.5, 0.125, 0.03125 | 4 SE; stop at a large population |
| same, by time t ([Dawson lectures](https://arxiv.org/abs/1705.03781), equations 4.11 to 4.15) | n0 1: d(e^((b-d)t) - 1)/(b e^((b-d)t) - d); if b = d: bt/(1+bt) | b 1, d 0.5; t 1, 2, 5 | 0.282367, 0.387300, 0.478600; for b = d = 1, t 1: 0.5 | 4 SE |
| Ishigami function, tests a sensitivity method ([SALib](https://github.com/SALib/SALib/blob/main/src/SALib/test_functions/Ishigami.py)) | sin x1 + 7 sin² x2 + 0.1 x3⁴ sin x1, each input uniform on [-π, π] | as given | S 0.3139, 0.4424, 0; T 0.5576, 0.4424, 0.2437 | 0.05 at N 10,000 |

Checked by simulation here: M/M/1 over 30 seeds of 20,000 customers gave Wq 1.013 ± 0.015 (exact 1) and 4.127 ± 0.128 (exact 4); birth-death from one individual gave 0.493 over 20,000 trials (exact 0.5, SE 0.0035).

Notes:
- M/M/1 at high load converges slowly. Use λ 0.5 in the fast test suite.
- The exact total s+i+r = 1 holds even with a bad step (Euler at dt 1 still sums to 1). Conservation and step size are separate checks; neither replaces the other.
- Planted leak for the eval: add food at one known step and require the tool to name that step. Add a second leak that cancels later, which an end-against-start check misses.

## 4. What this suggests for the design

1. The core is a check harness around a small Python model contract, not a modelling framework.
2. Balance at every step: stock after = stock before + declared inflows - declared outflows. Report the first failing step, the amount and the last process that ran.
3. Verbs that the sources support: `run`, `check` (balance, limits, repeatability, duplicate seeds), `halve`, `sweep`, `rank` (Morris), `compare` (paired differences), `oracle`. An `order` check can sit inside `check`.
4. Every report lists checks run, checks not run, and assumptions, including ties, order and units.
5. Send queue models that need shared resources to SimPy, and heavy sensitivity work to SALib.

## 5. Sources worth a technique harvest

| Source | Why | Access |
|---|---|---|
| [Testing NetLogo model code](https://ccl.northwestern.edu/2026/testing_netlogo_kelter.pdf) | Procedure monitors, procedure explorers, execution tracing, submodel re-implementation | CC BY |
| [Klein et al., common random numbers for agent models](https://arxiv.org/abs/2409.02086) and [Starsim](https://github.com/starsimhub/starsim) | Slots for newborn agents, pairwise draws, order-safe networks | Paper licence not checked; code MIT |
| [K-Dense simpy references and scripts](https://github.com/K-Dense-AI/scientific-agent-skills/tree/main/skills/simpy) | Measurement windows, bounded runs, trace summaries | MIT |
| [HeshamFS `dt_refinement.py` and `gci_calculator.py`](https://github.com/HeshamFS/materials-simulation-skills/tree/main/skills/core-numerical/convergence-study) | Observed order and extrapolation in the standard library | Apache-2.0 |
| [Open guide to reproducible discrete-event simulation](https://pythonhealthdatascience.github.io/des_rap_book/) | Warm-up, replications and time-weighted measures in Python | One page opened; licence not checked |
| [ODD 2020 and supplements S1 to S7](https://www.jasss.org/23/2/7.html) | Checklist and summary template | Free to read; reuse terms not checked |
| [Law 2020](https://informs-sim.org/wsc20papers/134.pdf), [L'Ecuyer 2015](https://informs-sim.org/wsc15papers/003.pdf) | Output analysis; stream handling (second one downloaded, not read) | Free to read; reuse terms not checked |
| Railsback and Grimm, *Agent-Based and Individual-Based Modeling*, 2nd ed.; Sterman, *Business Dynamics*, chapter 21 | Analysis and testing chapters | Books, not opened |

## 6. Could not confirm, and cautions

- Sterman's chapter 21 and Railsback and Grimm's book were not opened; their content here comes through Zagonel and Corbet and the 2026 testing paper.
- Forrester and Senge (1980) and Barlas (1996) were not read. The University at Albany archive showed an "Are you human?" page, so it was left alone.
- Morris (1991), Saltelli et al. (2010) and White (1997) were not opened; their formulas come from Campolongo 2007, SALib's source, and Franklin and White 2008.
- Papers marked "abstract only" were not checked for method. All are 2026 preprints except where noted, and their figures are the authors' own.
- No dated forum thread was found in which an AI agent built an agent-based or stocks-and-flows model that broke conservation. The evidence for that comes from papers and from Mesa's issue tracker.
- No published figure was found for when a standard-library model becomes too slow.
- Whether any listed skill improves results is unknown; no with/without measurement was found for them, and HeshamFS lists it as open work.
- Skill registries were searched by keyword only, so a well-hidden skill could have been missed.
- Two instructions inside fetched files were noted and not followed. The `jihegao/simulation-skills` files tell the agent to run a script on every activation that pulls and reinstalls the suite from GitHub; do not install it casually. The K-Dense skill asks agents to add a citation of its paper to the user's documents.
