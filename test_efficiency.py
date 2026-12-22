import os
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
PACK, LOG, RUN = (ROOT / f"agent-{name}" for name in ("pack", "log", "run"))
PYTHON = sys.executable


class Efficiency(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)

    def call(self, *argv, code=0, data=b""):
        got = sp.run(argv, cwd=self.cwd, input=data, capture_output=True, timeout=8)
        self.assertEqual(got.returncode, code, got.stderr)
        return got

    def test_pack_merges_ranges_and_keeps_line_numbers(self):
        (self.cwd / "a file").write_text("one\ntwo\nthree\nfour\nfive\n")
        out = self.call(PACK, "a file:3-4", "./a file:2-3").stdout.decode()
        self.assertEqual(out, "--- 'a file' ---\n2: two\n3: three\n4: four\n")
        self.call(PACK, "a file:4-2", code=2)
        self.call(PACK, "a file:20", code=2)

    def test_pack_counts_physical_source_lines(self):
        text = "title = 'alpha\u2028beta'\r\n@cache\rdef parse():\n    pass\n"
        (self.cwd / "sample.py").write_bytes(text.encode())
        got = self.call(PACK, "sample.py:2-4")
        self.assertEqual(got.stdout, b"--- 'sample.py' ---\n2: @cache\n3: def parse():\n4:     pass\n")
        self.call(PACK, "sample.py:5", code=2)

    def test_pack_exact_bytes(self):
        (self.cwd / "a").write_text("café\n🍒\n")
        size = len(self.call(PACK, "a").stdout)
        self.assertEqual(len(self.call(PACK, "--bytes", str(size), "a").stdout), size)
        got = self.call(PACK, "--bytes", str(size - 1), "a", code=1)
        self.assertLess(len(got.stdout), size)
        self.assertTrue(got.stdout.decode().endswith("café\n"))
        self.assertIn(b"omitted", got.stderr)

    def test_pack_refuses_unsafe_inputs(self):
        (self.cwd / "good").write_text("ordinary")
        (self.cwd / ".env.local").write_text("never print this")
        (self.cwd / "alias").symlink_to(self.cwd / ".env.local")
        (self.cwd / "sub").symlink_to(self.cwd)
        (self.cwd / "binary").write_bytes(b"secret\0")
        (self.cwd / "invalid").write_bytes(b"\xff")
        (self.cwd / "nested").mkdir()
        (self.cwd / "nested/.env").touch()
        with (self.cwd / "large").open("wb") as f:
            f.truncate(4 * 1024 * 1024 + 1)
        os.mkfifo(self.cwd / "pipe")
        for item in [".env.local", "nested/.env", "alias", "sub/good", "../good", "binary",
                     "/etc/hosts", "invalid", "large", "pipe", "nested"]:
            with self.subTest(item=item):
                got = self.call(PACK, "good", item, code=2)
                self.assertEqual(got.stdout, b"")
                self.assertNotIn(b"never print this", got.stderr)

    def test_log_retains_diagnostics_and_tail(self):
        lines = ["start", "next"] + [f"compiling {i}" for i in range(300)]
        lines[21] = "ERROR missing file"
        lines[23] = "failure at line 5"
        lines += ["finished"]
        got = self.call(LOG, "--lines", "6", data="\n".join(lines).encode())
        self.assertIn(b"22 | ERROR missing file", got.stdout)
        self.assertIn(b"24 | failure", got.stdout)
        self.assertIn(b"303 | finished", got.stdout)
        self.assertLessEqual(len(got.stdout.splitlines()), 7)

    def test_log_repeats_and_large_input(self):
        got = self.call(LOG, data=b"\x1b[31mwarning\x1b[0m\n" * 2000 + b"x" * 900000 + b"END\xff")
        self.assertIn(b"warning [x2000]", got.stdout)
        self.assertIn(b"END", got.stdout)
        self.assertNotIn(b"\x1b", got.stdout)
        self.assertLess(len(got.stdout), 600)
        self.assertEqual(self.call(LOG).stdout, b"")

    def test_log_command_status_and_arguments(self):
        command = "import sys; print(sys.argv[1],file=sys.stderr); sys.exit(17)"
        got = self.call(LOG, "--", PYTHON, "-c", command, "--lines $HOME", code=17)
        self.assertIn(b"--lines $HOME", got.stdout)
        self.call(LOG, "--", "./missing", code=127)
        self.call(LOG, "--", code=2)

    def test_quiet_success_with_guard(self):
        self.call(LOG, "--quiet-success", code=2)
        args = [LOG, "--quiet-success", "--", PYTHON, "-c"]
        out = self.call(*args, "print('progress\\n' * 1000, end='')")
        self.assertEqual(out.stdout, b"OK (1000 output lines suppressed)\n")
        failed = self.call(*args, "print('ERROR bad input'); raise SystemExit(4)", code=4)
        self.assertIn(b"ERROR bad input", failed.stdout)
        if sys.platform == "linux":
            blocked = self.call(LOG, "--quiet-success", "--", RUN, "--min-disk", "999999999",
                                "--", PYTHON, "-c", "pass", code=75)
            self.assertIn(b"999999999 MiB disk", blocked.stdout)

    def test_parent_memory_limit(self):
        proc = self.cwd / "proc"
        (proc / "self").mkdir(parents=True)
        (proc / "meminfo").write_text("MemAvailable: 4096000 kB\n")
        (proc / "self/cgroup").write_text("0::/pool/job\n")
        root = self.cwd / "cgroup"
        (root / "pool/job").mkdir(parents=True)
        (root / "pool/job/memory.max").write_text("max")
        (root / "pool/memory.max").write_text(str(512 * 1024**2))
        (root / "pool/memory.current").write_text(str(400 * 1024**2))
        ram = runpy.run_path(str(RUN))["available_ram"]
        self.assertEqual(ram(proc, root), 112)
        (root / "pool/memory.current").write_text("unavailable")
        with self.assertRaises(ValueError):
            ram(proc, root)

    @unittest.skipUnless(sys.platform == "linux", "Linux job controls")
    def test_missing_headroom_never_starts_job(self):
        for flag in ("--min-ram", "--min-disk"):
            self.call(RUN, flag, "999999999", "--", PYTHON, "-c", "open('started','w')", code=75)
        self.assertFalse((self.cwd / "started").exists())
        self.call(RUN, "--cpus", "0", code=2)
        self.call(RUN, "--", code=2)

    @unittest.skipUnless(sys.platform == "linux", "Linux job controls")
    def test_job_duplicate_and_release(self):
        base = [RUN, "--min-ram", "0", "--min-disk", "0", "--cpus", "1"]
        self.assertIn(b"RAM", self.call(*base).stdout)
        command = base + ["--", PYTHON, "-c",
            "import os,sys; print(len(os.sched_getaffinity(0)),os.nice(0),flush=True); sys.stdin.readline()"]
        with sp.Popen(command, cwd=self.cwd, stdin=sp.PIPE, stdout=sp.PIPE) as first:
            try:
                cpus, priority = map(int, first.stdout.readline().split())
                self.assertEqual(cpus, 1)
                self.assertGreaterEqual(priority, 10)
                self.assertIn(b"already active", self.call(*command, code=75).stderr)
                self.call(*base, "--", PYTHON, "-c", "raise SystemExit(7)", code=7)
            finally:
                first.communicate(b"done\n", timeout=5)
        self.call(*command)
        self.call(*base, "--", "./missing", code=127)
        self.call(*base, "--", ".", code=126)


if __name__ == "__main__":
    unittest.main()
