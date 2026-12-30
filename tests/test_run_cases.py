# harvestwright: simwright-pending-isolation https://github.com/ashishpatel26/harness-eval tier - 2026-12-30
import argparse, os, sys, tempfile, types, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_cases  # noqa: E402


class EvalRunner(unittest.TestCase):
    def test_nothing_of_the_persons_own_reaches_a_run(self):
        """"project" loads CLAUDE.md, AGENTS.md and rules from every folder above the run. Inside a repository, Claude Code adds the notes it keeps about it."""
        for plugin in (None, "x"):
            with self.subTest(plugin), tempfile.TemporaryDirectory() as t, mock.patch.object(
                    run_cases.subprocess, "run", return_value=types.SimpleNamespace(stdout="", stderr="")) as run:
                run_cases.one({"id": "1", "prompt": "hi"}, 1, argparse.Namespace(out=t, force=True, plugin_dir=plugin))
                cmd, env = run.call_args[0][0], run.call_args[1]["env"]
                self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "")
                self.assertEqual("--plugin-dir" in cmd, bool(plugin))
                self.assertEqual(env, {**os.environ, "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1"})


if __name__ == "__main__":
    unittest.main()
