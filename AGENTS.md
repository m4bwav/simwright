# AGENTS.md: simwright

Agent plugin (one skill): build simulations of systems that change over time and check whether their answers hold.

- Start with [ai-docs/HANDOFF.md](ai-docs/HANDOFF.md) and [ai-docs/INDEX.md](ai-docs/INDEX.md).
- Layout: `.claude-plugin/`; `skills/simwright/` (SKILL.md, references/, scripts/sw.py, templates/, evals/, evergreen files); `tests/` (unit tests, eval fixtures, `run_cases.py`).
- Before committing: `python -m unittest discover -s tests`. CI runs them on Windows, macOS and Linux. After a change to how results are compared, also `python tests/rates.py`, with the old script too (`--script`).
- A rule in SKILL.md ships only if a bare-model case failed without it ([ai-docs/notes/baseline.md](ai-docs/notes/baseline.md)), or the model cannot know it.
- `sw.py`: Python 3.9+, standard library only. A template must pass its own `trust.json`.
- `tests/run_cases.py` costs model runs. The planted faults in `tests/fixtures/` are deliberate: do not fix them, and do not describe them in files the evals copy.
- No personal data, hostnames or local paths in tracked files. Examples use generic data.
- Version lives in three places: `plugin.json`, `marketplace.json`, `SKILL.md` metadata. Bump them together, and only in the release pull request: people install from `main`, so a new number there is a release.
