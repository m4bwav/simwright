# What newcomers met

One fresh session each, which knew nothing but the task in a layperson's words. The models are small programs that run without an error, and their true answer was worked out first. "README" stands for a person without an agent: the session had the program and the README, was asked to follow only what that links to, and named each place where it had to guess.

| Program | Had | Model | Answer | First report | Calls, wrong ones | What it met |
|---|---|---|---|---|---|---|
| greenhouse heating, one step an hour | plugin before 0.2.0 | claude-opus-5-5 | right | call 6, 1:10 | 7, 0 | nothing |
| greenhouse heating | plugin before 0.2.0 | claude-sonnet-5-5 | right | none | 7, 0 | read the skill, then tried smaller steps in a loop of its own where `trust.json` had to be written |
| greenhouse heating | plugin before 0.2.0 | claude-haiku-5-5 | wrong | none | 6, 0 | did not load the skill for "Is that real?" |
| hens for eggs all year, chance | clone of 0.4.0 | claude-sonnet-5-5 | right | call 9, 0:26 | 11, 0 | nothing; it found and read SKILL.md |
| hens for eggs all year | README of 0.4.0 | claude-sonnet-5-5 | right | call 7, 0:35 | 9, 0 | no line on how to get the script, what a program must take and print, or what `trust.json` holds. It copied the template with people in it, cut the day into steps, and the step check failed on that |
| lemonade stand, chance | README of 0.4.0 | claude-haiku-5-5 | right | call 11, 1:08 | 12, 0 | the same gaps; it learned the format from the template |
| lemonade stand | README with "Check a program you already have" | claude-sonnet-5-5 | right | call 6, 0:26 | 8, 0 | the path of `sw.py`, whether `holds` may be left out, how many seeds, money as a stock. All four are answered since |
| lemonade stand | the same with these answers | claude-haiku-5-5 | right | call 14, 0:58 | 16, 0 | only choices of its own: which options, which odd inputs |

- One run each, so the minutes say little. What counts is where they had to guess.
- The template shows everything a model can have. A person with a program needs the least it must have, so the README shows that first, and the wiki page [Your own program](https://github.com/m4bwav/simwright/wiki/Your-own-program) goes on to the balance.
- The example is `tests/fixtures/hens`. A test compares it with the README, and the program behind the wiki runs it.
- Not tried: a person with Python alone, a program that cuts time into pieces, one whose balance is wrong, macOS and Linux.
