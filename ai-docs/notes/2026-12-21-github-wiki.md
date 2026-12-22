# GitHub wiki for 0.1.1

Eight pages: Home, Getting-Started, Install-Python, Commands, The-trust-file, Reading-the-report, Troubleshooting, Versions, plus sidebar and footer. The working copy is `simwright.wiki`, a sibling of the clone.

- Outputs come from [2026-12-21-wiki-verify.py](2026-12-21-wiki-verify.py), saved in [2026-12-21-wiki-verify.out.txt](2026-12-21-wiki-verify.out.txt). `wikiwright.py outputs`: 17 checked, 0 missing.
- State: written and checked. GitHub creates a wiki repository only when a first page is saved in the browser at `https://github.com/m4bwav/simwright/wiki/_new`; after that, push the working copy to `master` and run `wikiwright.py live`.
- At a release: run the script against the new tag, compare with the saved output, then update Versions, Home and the footer, which name the version.
- Not tested: installing on other agents, Python on macOS by the installer steps.
- Found while writing: the balance check called a rounded trace a leak (fixed in 0.1.1).
