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

    def test_version_without_a_checkout_or_data(self):
        for name in ("agent-du", "git-leftovers"):
            self.assertRegex(self.invoke(TOOLS / name, "--version"), rf"^{name} \d+\.\d+\.\d+\n$")

    def test_worktrees(self):
        self.repo()
        check = TOOLS / "git-leftovers"
        self.assertIn("QUIET", self.invoke(check))
        self.invoke("git", "worktree", "add", "-b", "fix", "side tree")
        side = self.home / "side tree"
        self.assertEqual(self.invoke(check).count("QUIET"), 2)
        note = self.home / "note"
        note.touch()
        self.assertIn("untracked=1", self.invoke(check, code=1))
        note.unlink()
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

    def test_submodule_checkout(self):
        self.repo()
        self.invoke("git", "-c", "protocol.file.allow=always", "submodule", "add", str(self.home), "library")
        check = TOOLS / "git-leftovers"
        self.assertIn("QUIET", self.invoke(check, "library"))
        (self.home / "library/note").touch()
        self.assertIn("untracked=1", self.invoke(check, "library", code=1))

    def test_separate_git_directory(self):
        self.invoke("git", "init", "--separate-git-dir=metadata", "project")
        (self.home / "project/note").touch()
        report = self.invoke(TOOLS / "git-leftovers", "project", code=1)
        self.assertIn("untracked=1", report)

    def test_stashes(self):
        self.repo()
        check = TOOLS / "git-leftovers"
        self.assertIn("QUIET   stashes=0", self.invoke(check, "--stashes"))
        self.invoke("git", "worktree", "add", "-b", "fix", "side")
        for name in ("one", "two"):
            (self.home / name).touch()
            self.invoke("git", "add", name)
            self.invoke("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "stash", "push", "-m", f"secret {name}")
        self.assertNotIn("stash", self.invoke(check))
        for path in (".", "side", ".git"):
            report = self.invoke(check, "--stashes", path, code=1)
            self.assertIn("REVIEW  stashes=2", report)
            self.assertEqual(report.count("stashes="), 1)
            self.assertNotIn("secret", report)
        side = self.home / "side"
        side.rename(self.home / "gone")
        self.assertIn("REVIEW  stashes=2", self.invoke(check, "--stashes", code=2))
        (self.home / "gone").rename(side)
        self.invoke("git", "reflog", "expire", "--expire=all", "refs/stash")
        self.assertIn("could not count stashes", self.invoke(check, "--stashes", code=2))

    def test_symlink_root(self):
        base = self.home / "external"
        base.mkdir()
        link = self.home / ".codex"
        link.symlink_to(base)
        (base / "file").write_bytes(b"x" * 1024)
        (base / "loop").symlink_to(self.home)
        self.assertIn("Total logical size 1.0 KiB", self.invoke(TOOLS / "agent-du"))
        base.rename(self.home / "moved")
        self.assertIn("Codex", self.invoke(TOOLS / "agent-du", code=2))

    def test_unknown_home(self):
        self.env["CODEX_HOME"] = "~no-such-user-for-this-test/private"
        report = self.invoke(TOOLS / "agent-du", code=2)
        self.assertIn("CODEX_HOME", report)
        self.assertNotIn("private", report)
        self.assertNotIn("Traceback", report)

    def test_overlapping_roots(self):
        data = self.home / "private"
        nested = data / "nested"
        nested.mkdir(parents=True)
        (nested / "file").write_bytes(b"x" * 1024)
        alias = self.home / "alias"
        alias.symlink_to(data)
        for codex, claude in ((data, data), (data, nested), (nested, data), (data, alias),
                              (alias / "nested", data)):
            with self.subTest(codex=codex, claude=claude):
                self.env.update(CODEX_HOME=str(codex), CLAUDE_CONFIG_DIR=str(claude))
                report = self.invoke(TOOLS / "agent-du", code=2)
                self.assertIn("directories overlap", report)
                self.assertNotIn("Total", report)
                self.assertNotIn(str(self.home), report)
        self.env.update(CODEX_HOME=str(data), CLAUDE_CONFIG_DIR=str(data / "missing"))
        self.assertIn("Total logical size 1.0 KiB", self.invoke(TOOLS / "agent-du"))
        # Similar names, hard links and a link leading outside the other root are not overlap.
        separate = self.home / "private-2"
        separate.mkdir()
        os.link(nested / "file", separate / "file")
        (data / "link").symlink_to(separate)
        self.env.update(CODEX_HOME=str(data), CLAUDE_CONFIG_DIR=str(data / "link"))
        self.assertIn("Total logical size 2.0 KiB", self.invoke(TOOLS / "agent-du"))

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
