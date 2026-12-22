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
        for name in ("agent-du", "git-leftovers", "agent-clean", "agent-handoff", "agent-pack",
                     "agent-log", "agent-run", "agent-map", "agent-budget", "agent-batch"):
            self.assertRegex(self.invoke(TOOLS / name, "--version"), rf"^{name} \d+\.\d+\.\d+\n$")

    def commit(self, message="test"):
        self.invoke("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", message)

    def test_handoff(self):
        tool = TOOLS / "agent-handoff"
        self.invoke(tool, code=2)
        self.invoke("git", "init", "-b", "main")
        self.assertIn("no commits yet", self.invoke(tool))
        note = self.home / "draft"
        note.write_text("private contents")
        self.invoke("git", "add", "draft")
        self.commit("private subject")
        self.invoke("git", "update-ref", "refs/remotes/origin/main", "HEAD")
        self.invoke("git", "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        self.invoke("git", "branch", "-u", "origin/main")
        note.write_text("staged contents")
        self.invoke("git", "add", "draft")
        note.write_text("private edits")
        (self.home / "odd`name\n## header").touch()
        index = self.home / ".git/index"
        before = index.read_bytes()
        report = self.invoke(tool, "--goal", "Ship", "--checks", "unit tests passed",
                             "--blocker", "approval", "--next", "Review")
        self.assertIn("1 staged, 1 unstaged, 1 untracked", report)
        self.assertIn("origin/main", report)
        self.assertIn("0 ahead, 0 behind", report)
        for text in ("Ship", "unit tests passed", "approval", "Review"):
            self.assertIn(text, report)
        for text in ("private", "draft", "header", str(self.home)):
            self.assertNotIn(text, report)
        paths = self.invoke(tool, "--paths")
        self.assertIn("MM draft", paths)
        self.assertIn(r"odd\u0060name\n## header", paths)
        self.assertNotIn("private", paths)
        self.assertEqual(index.read_bytes(), before)
        self.commit("private subject")
        self.invoke("git", "switch", "--detach")
        detached = self.invoke(tool)
        self.assertIn("detached", detached)
        self.assertIn("Outside local remote-tracking refs", detached)
        self.assertNotIn("private", detached)

    def test_conflict(self):
        self.repo()
        path = self.home / "two words"
        for branch in ("other", "main"):
            self.invoke("git", "switch", *(["-c"] if branch == "other" else []), branch)
            path.write_text(branch)
            self.invoke("git", "add", path.name)
            self.commit()
        self.invoke("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "merge", "other", code=1)
        report = self.invoke(TOOLS / "agent-handoff")
        self.assertIn("1 conflict", report)
        self.assertNotIn(path.name, report)
        self.assertIn("AA two words", self.invoke(TOOLS / "agent-handoff", "--paths"))
        self.assertNotIn("REVIEW", self.invoke(TOOLS / "agent-clean", "--days", "0"))

    def test_clean_protects_worktrees(self):
        self.repo()
        tool = TOOLS / "agent-clean"
        self.invoke("git", "worktree", "add", "-b", "side", "trial")
        side = self.home / "trial"
        def scan():
            return self.invoke(tool, "--days", "0")
        self.assertNotIn("REVIEW", self.invoke(tool))
        self.assertIn(f"REVIEW  {str(side)!r}", scan())
        self.assertNotIn("REVIEW", self.invoke(tool, side, "--days", "0"))
        self.invoke("git", "worktree", "lock", side)
        self.assertNotIn("REVIEW", scan())
        self.invoke("git", "worktree", "unlock", side)
        note = side / "local"
        note.write_text("keep")
        self.assertNotIn("REVIEW", scan())
        self.invoke("git", "-C", side, "add", "local")
        self.assertNotIn("REVIEW", scan())
        self.invoke("git", "-C", side, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "local")
        self.assertIn("outside local remote", scan())
        self.invoke("git", "-C", side, "switch", "--detach")
        self.assertIn("detached", scan())
        self.assertEqual(note.read_text(), "keep")
        side.rename(self.home / "moved")
        self.assertIn("incomplete", self.invoke(tool, code=2))

    def test_clean_ignored_outputs(self):
        self.repo()
        tool = TOOLS / "agent-clean"
        (self.home / ".git/info/exclude").write_text("dist/\nbuild\n*.tmp\ntarget\n.env\n")
        build = self.home / "dist"
        build.mkdir()
        file = build / "asset"
        file.write_bytes(b"x" * 1024)
        (self.home / "build").symlink_to(build)
        (self.home / ".env").touch()
        (self.home / "target").write_text("ordinary file")
        os.utime(self.home / "target", (1, 1))
        scratch = self.home / "old.tmp"
        scratch.write_text("test")
        self.assertNotIn("REVIEW", self.invoke(tool))
        self.assertEqual(self.invoke("git", "status", "--porcelain"), "")
        for item in (file, build, scratch):
            os.utime(item, (1, 1))
        report = self.invoke(tool)
        self.assertIn("1,024 bytes", report)
        self.assertIn("old.tmp", report)
        self.assertEqual(report.count("REVIEW"), 2)
        self.assertNotIn(".env", report)
        self.assertNotIn("target", report)
        self.assertEqual(file.read_bytes(), b"x" * 1024)
        self.assertTrue(scratch.exists())
        (build / ".git").touch()
        self.assertNotIn(str(build), self.invoke(tool, "--days", "0"))
        self.invoke(tool, "--days", "-1", code=2)

    def test_clean_keeps_ignored_work_and_hidden_edits(self):
        self.repo()
        self.invoke("git", "worktree", "add", "-b", "trial", "side")
        side = self.home / "side"
        (self.home / ".git/info/exclude").write_text(".env\n")
        (side / ".env").touch()
        tool = TOOLS / "agent-clean"
        self.assertIn("contains ignored files", self.invoke(tool, "--days", "0"))
        self.invoke("git", "-C", side, "add", "-f", ".env")
        self.invoke("git", "-C", side, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                    "commit", "-qm", "tracked")
        self.invoke("git", "update-ref", "refs/remotes/origin/trial", "trial")
        self.invoke("git", "-C", side, "update-index", "--assume-unchanged", ".env")
        (side / ".env").write_text("keep")
        self.assertNotIn("REVIEW", self.invoke(tool, "--days", "0"))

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
