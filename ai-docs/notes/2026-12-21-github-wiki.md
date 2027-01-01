# GitHub wiki for 0.6.0

Nine pages: Home, Getting-Started, Install-Python, Your-own-program, Commands, The-trust-file, Reading-the-report, Troubleshooting, Versions, plus sidebar and footer. The working copy is `simwright.wiki`, a sibling of the clone, branch `master`.

- Outputs come from [2026-12-21-wiki-verify.py](2026-12-21-wiki-verify.py), saved in [2026-12-21-wiki-verify.out.txt](2026-12-21-wiki-verify.out.txt). `wikiwright.py outputs`: 52 checked, 0 missing.
- At a release: run the program against the new tag in an empty folder (one minute), compare with the saved output (`wikiwright.py diffout`), paste what changed, then update Versions, Home and the footer, which name the version. Run `check`, `outputs`, push, run `live`.
- Differ from run to run: the seconds in the line "about 158 runs at ...", every fish number in the case `fail-unseeded`, the number of runs in the case `tank-years`, and on another computer the number after `"workers":`.
- Not tested: installing on other agents, Python on macOS by the installer steps.
- 0.5.0: the program gave the same output but for the lines named above, so the saved output stands. No case in it uses `"kind": "tol"`; what the wiki says of it was read in `sw.py`.
- 0.6.0: rerun on 2027-01-01 with two more cases (`known-rush`, `known-bus`). Apart from the twelve-answer list only the seconds differed; the saved output keeps the older seconds, because the pages show them.
- Not in the README: what 0.3.0 and 0.4.0 judge differently or refuse (Versions), how options are compared on a claim and when the check runs further seeds (Reading-the-report), what "cannot tell" asks for, and options that a model seems to ignore (Reading-the-report), a trace with few digits (Troubleshooting), runs that share a file (Commands), `first_seed` (The-trust-file).
