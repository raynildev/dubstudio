"""Exercise the shell guard on an empty temporary repo with no network or commits."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


@unittest.skipUnless(shutil.which("git") and shutil.which("bash"), "needs Bash and Git")
class GuardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "scripts").mkdir()
        shutil.copy("scripts/check-git.sh", self.root / "scripts")
        # Fixed test values are scoped to this disposable fixture only.
        cli = self.root / "gh"
        cli.write_text("""#!/bin/sh
case "$*" in
  *repos/raynildev/dubstudio*) printf 'raynildev/dubstudio\\n%s\\n%s\\n' "${VISIBILITY:-public}" "${FORK:-false}" ;;
  *user*) printf '%s\\t123\\n' "${LOGIN:-raynildev}" ;;
  *) exit 1 ;;
esac
""")
        cli.chmod(0o700)
        self.env = {"HOME": temp.name, "GIT_CONFIG_NOSYSTEM": "1",
                    "PATH": temp.name + os.pathsep + os.environ["PATH"]}
        self.command("git", "init", "-b", "main")

    def command(self, *args, success=True, **env):
        result = subprocess.run(args, cwd=self.root, env=self.env | env,
                                capture_output=True, text=True, timeout=5)
        self.assertEqual(result.returncode == 0, success, result.stderr)
        return result.stderr

    def test_mismatch_fails_closed(self):
        guard = "scripts/check-git.sh"
        self.assertIn("Wrong GitHub", self.command(guard, "configure", success=False, LOGIN="someone"))
        self.command(guard, "configure")
        self.command(guard, "commit")
        self.assertIn("AUTHOR", self.command(guard, "commit", success=False, GIT_AUTHOR_NAME="other"))
        self.assertIn("COMMITTER", self.command(guard, "commit", success=False, GIT_COMMITTER_NAME="other"))

    def test_push_rejects_wrong_destination_and_unexpected_visibility(self):
        guard = "scripts/check-git.sh"
        self.command(guard, "configure")
        self.assertIn("destination", self.command(guard, "push", success=False))
        self.command("git", "remote", "add", "origin", "https://github.com/raynildev/dubstudio.git")
        for visibility in ("private", "internal", "unknown"):
            with self.subTest(visibility=visibility):
                self.assertIn("visibility", self.command(guard, "push", success=False, VISIBILITY=visibility))
        self.assertIn("fork status", self.command(guard, "push", success=False, FORK="true"))
