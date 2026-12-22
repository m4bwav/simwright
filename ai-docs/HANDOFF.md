# simwright handoff

Status: 0.1.1 is public (2026-12-21) and the name simwright is final. `main` holds unreleased changes (top of the [changelog](../skills/simwright/CHANGELOG.md)).
Next work: faults that a second independent review found in `sw.py`, then release 0.2.0. Among them: an input can stand in for a metric the model never prints, a setting the model ignores can pass, no check ever says "cannot tell", and rounding dust breaks a row rule such as `food >= 0`.

- Before relying on "passes its tests", rerun `python -m unittest discover -s tests` (a minute and a half).
- Unit tests run in CI on Windows, macOS and Linux and include a model in JavaScript. Models in C# (.NET 10) and PowerShell 7 were run on Windows only. Untested: the with-and-without comparison on macOS and Linux.
- Cases H3 and H4 have not been run yet, with or without the skill.
- Ideas, none proven needed: a second discrete-event template with interruptions (R-06), a check for repeated or colliding seeds (R-10), Morris ranking as a verb.
