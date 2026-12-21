import os
from pathlib import Path
import subprocess
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parent


class Tools(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(HOME=temp.name, PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1",
                        GIT_CONFIG_GLOBAL=os.devnull, LC_ALL="C")

    def invoke(self, *args, code=0):
        result = subprocess.run(args, cwd=self.home, env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def repo(self):
        self.invoke("git", "init", "-b", "main")
        self.invoke("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "--allow-empty", "-m", "start")
        self.invoke("git", "update-ref", "refs/remotes/origin/main", "HEAD")

    def test_worktrees(self):
        self.repo()
        check = TOOLS / "git-leftovers"
        self.assertIn("QUIET", self.invoke(check))
        (self.home / ".git/info/exclude").write_text("/side tree/\n")
        self.invoke("git", "worktree", "add", "-b", "fix", "side tree")
        side = self.home / "side tree"
        (side / "changes").write_text("new")
        self.invoke("git", "-C", side, "add", "changes")
        (side / "quiet\nfile").touch()
        report = self.invoke(check, side, code=1)
        self.assertIn("tracked=1, untracked=1", report)
        self.assertNotIn("quiet", report)
        self.invoke("git", "-C", side, "-c", "user.name=Test", "-c",
                    "user.email=test@example.invalid", "commit", "-m", "local")
        (side / "quiet\nfile").unlink()
        self.invoke("git", "-C", side, "switch", "--detach")
        report = self.invoke(check, code=1)
        self.assertIn("outside-remotes=1", report)
        self.assertIn("detached HEAD", report)
        self.invoke("git", "worktree", "lock", "side tree")
        self.assertIn("locked", self.invoke(check, code=1))
        self.invoke("git", "worktree", "unlock", "side tree")
        side.rename(self.home / "gone")
        self.assertIn("ERROR", self.invoke(check, code=2))

    def test_unborn_and_invalid(self):
        self.assertIn("ERROR", self.invoke(TOOLS / "git-leftovers", code=2))
        self.invoke("git", "init", "-b", "main")
        self.assertIn("no initial commit", self.invoke(TOOLS / "git-leftovers", code=1))

    def test_space(self):
        self.assertIn("No regular files", self.invoke(TOOLS / "agent-du", code=1))
        base = self.home / "private"
        self.env["CODEX_HOME"] = str(base)
        (base / "sessions").mkdir(parents=True)
        log = base / "sessions" / "secret.jsonl"
        log.write_bytes(b"x" * 1024)
        os.utime(log, (1, 1))
        (base / "secret.sqlite").write_bytes(b"x" * 2048)
        (base / "link").symlink_to(self.home)
        project = self.home / ".claude/projects/secret"
        project.mkdir(parents=True)
        (project / "data").write_bytes(b"x" * 1024)
        report = self.invoke(TOOLS / "agent-du")
        self.assertIn("Total logical size 4.0 KiB", report)
        self.assertRegex(report, r"1.0 KiB\s+1.0 KiB\s+1  Codex / sessions")
        self.assertIn("Codex / databases", report)
        self.assertIn("Claude Code / projects", report)
        self.assertNotIn("secret", report)
        self.assertNotIn("private", report)
