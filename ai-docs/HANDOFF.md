# simwright handoff

Status: 0.3.0 is public (2026-12-23): the best option and the pick of a sweep have to hold their claim on further seeds, and a balance is judged in any unit and format. See the [changelog](../skills/simwright/CHANGELOG.md).
Next work: the cases with and without the skill, which have not been run since 0.1.0.

- Before relying on "passes its tests", rerun `python -m unittest discover -s tests` (up to two minutes).
- How results are compared was measured, not guessed: `python tests/rates.py` (three minutes) tells how often a check is wrong about models whose truth is known, `--sizes` which change it finds, `--script` compares with another `sw.py`. Run it before and after a change to a limit or a ranking.
- At a release, the wiki is brought in line with a run of its verification program: [notes/2026-12-21-github-wiki.md](notes/2026-12-21-github-wiki.md).
- Unit tests run in CI on Windows, macOS and Linux and include a model in JavaScript. Models in C# (.NET 10), Perl and PowerShell 7 were run on Windows only. Untested: the with-and-without comparison on macOS and Linux.
- Cases H3 and H4 have not been run yet, with or without the skill.
- Known and open: a trace rounded to whole numbers is called a leak, without a hint that rounding could be the reason. An honest model that prints only a yes or no fails its step check as "not wired in" when no run changes, and that is 8 or 9 of 10 checks when each seed keeps its luck at every step. It passes once it prints another number. With a single option, the report leaves it to the reader whether the claim is met.
- Ideas, none proven needed: a second discrete-event template with interruptions (R-06), a check for repeated or colliding seeds (R-10), Morris ranking as a verb.
