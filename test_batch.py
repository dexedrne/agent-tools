import json
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import tempfile
import unittest

BATCH = Path(__file__).resolve().parent / "agent-batch"

# Appends its argument to a shared file, so the file records which jobs ran and in what order.
RECORD = "import sys; open('ran', 'a').write(sys.argv[1])"
# Waits for a file made by another job, giving up well before the test timeout.
AWAIT = """
import pathlib, sys, time
def wait_for(name):
    end = time.monotonic() + 8
    while not pathlib.Path(name).exists():
        if time.monotonic() > end:
            sys.exit(99)
        time.sleep(0.02)
"""


def python(code, *args):
    return [sys.executable, "-c", code, *args]


class Batch(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)

    def call(self, plan, *flags, code=0):
        data = plan if isinstance(plan, bytes) else json.dumps(plan).encode()
        (self.cwd / "plan.json").write_bytes(data)
        got = sp.run([BATCH, *flags, "plan.json"], cwd=self.cwd, input=b"parent input",
                     capture_output=True, timeout=20)
        self.assertEqual(got.returncode, code, got.stderr)
        return got

    def ran(self):
        path = self.cwd / "ran"
        return path.read_text() if path.exists() else ""

    def test_version(self):
        got = sp.run([BATCH, "--version"], capture_output=True, text=True, timeout=20)
        self.assertEqual(got.returncode, 0)
        self.assertRegex(got.stdout, r"^agent-batch \d+\.\d+\.\d+\n$")

    def test_preview_starts_nothing_and_hides_arguments(self):
        a, b = python(RECORD, "synthetic-a"), python(RECORD, "synthetic-b")
        got = self.call([a, b, a, a])
        self.assertIn(b"2 job(s): 1, 2\n", got.stdout)
        self.assertIn(b"Duplicates skipped: 2\n", got.stdout)
        self.assertNotIn(b"synthetic", got.stdout + got.stderr)
        self.assertEqual(self.ran(), "")

    def test_run_requires_the_full_flag(self):
        self.call([python(RECORD, "x")], "--r", code=2)
        self.assertEqual(self.ran(), "")

    def test_run_keeps_order_and_skips_exact_duplicates(self):
        a, b, c = (python(RECORD, name) for name in "abc")
        got = self.call([b, a, b, c, a, a + ["extra"]], "--run")
        self.assertEqual(self.ran(), "baca")
        self.assertIn(b"4 passed, 0 failed, 0 not started, 2 duplicate(s)", got.stderr)

    def test_invalid_plan_starts_nothing(self):
        good = python(RECORD, "x")
        bad = {
            "syntax": b'[["synthetic"]',
            "encoding": b'[["synthetic\xff"]]',
            "nesting": b"[" * 200000,
            "size": json.dumps([good]).encode() + b" " * 1024 * 1024,
            "count": [good] * 257,
            "no jobs": [],
            "object": {"synthetic": good},
            "string entry": [good, "synthetic"],
            "empty argv": [good, []],
            "empty program": [good, ["", "synthetic"]],
            "blank program": [good, [" ", "synthetic"]],
            "number": [good, ["synthetic", 1]],
            "NUL": [good, ["synthetic", "a\0b"]],
            "surrogate": [good, ["synthetic", "\ud800"]],
            "escaped byte": [good, ["synthetic", "\udc80"]],
        }
        for name, plan in bad.items():
            with self.subTest(name):
                got = self.call(plan, "--run", code=2)
                self.assertEqual(got.stdout, b"")
                self.assertNotIn(b"synthetic", got.stderr)
                self.assertNotIn(b"Traceback", got.stderr)
        self.assertEqual(self.ran(), "")

    def test_limits_are_inclusive(self):
        data = json.dumps([["program", str(i)] for i in range(256)]).encode()
        got = self.call(data.ljust(1024 * 1024))
        self.assertIn(b"256 job(s)", got.stdout)

    def test_plan_must_be_a_regular_file(self):
        os.mkfifo(self.cwd / "pipe")
        for name in ("missing.json", ".", "pipe"):
            with self.subTest(name):
                got = sp.run([BATCH, "--run", name], cwd=self.cwd, capture_output=True, timeout=20)
                self.assertEqual(got.returncode, 2)
                self.assertNotIn(b"Traceback", got.stderr)

    def test_jobs_range(self):
        for value in ("0", "5", "many"):
            with self.subTest(value):
                self.call([python(RECORD, "x")], "--run", "--jobs", value, code=2)
        self.assertEqual(self.ran(), "")

    def test_failure_stops_later_jobs_and_hides_arguments(self):
        got = self.call([python(RECORD, "a"), python("raise SystemExit(7)", "synthetic"),
                         python(RECORD, "b"), python(RECORD, "c")], "--run", code=7)
        self.assertEqual(self.ran(), "a")
        self.assertIn(b"1 passed, 1 failed, 2 not started", got.stderr)
        self.assertIn(b"job 2 failed with exit code 7", got.stderr)
        self.assertIn(b"not started: 3, 4", got.stderr)
        self.assertNotIn(b"synthetic", got.stderr)

    def test_launch_failures(self):
        (self.cwd / "plain").write_text("not executable")
        for program, code in (("./synthetic-missing", 127), ("./plain", 126)):
            with self.subTest(program):
                got = self.call([[program], python(RECORD, "x")], "--run", code=code)
                self.assertNotIn(program.encode(), got.stderr)
        self.assertEqual(self.ran(), "")

    def test_signal_becomes_shell_style_code(self):
        self.call([python("import os; os.kill(os.getpid(), 9)")], "--run", code=137)

    def test_jobs_overlap_only_when_allowed(self):
        code = AWAIT + "open(sys.argv[1], 'w').close(); wait_for(sys.argv[2])"
        self.call([python(code, "one", "two"), python(code, "two", "one")], "--run", "--jobs", "2")

        code = ("import os, time; os.mkdir('busy'); time.sleep(0.2); os.rmdir('busy')")
        self.call([python(code, "1"), python(code, "2"), python(code, "3")], "--run")

    def test_outstanding_job_finishes_after_failure(self):
        slow = AWAIT + "wait_for('failing'); time.sleep(1); open('ran', 'a').write('slow')"
        got = self.call([python(slow), python("open('failing', 'w').close(); raise SystemExit(5)"),
                         python(RECORD, "late")], "--run", "--jobs", "2", code=5)
        self.assertEqual(self.ran(), "slow")
        self.assertIn(b"not started: 3", got.stderr)

    def test_first_detected_failure_sets_exit_code(self):
        slow = AWAIT + "wait_for('failing'); time.sleep(1); sys.exit(4)"
        got = self.call([python(slow), python("open('failing', 'w').close(); raise SystemExit(5)")],
                        "--run", "--jobs", "2", code=5)
        self.assertIn(b"job 1 failed with exit code 4", got.stderr)

    def test_streams_and_literal_arguments(self):
        code = "import sys; print(sys.argv[1], repr(sys.stdin.read())); print('warn', file=sys.stderr)"
        got = self.call([python(code, "$HOME; echo * café")], "--run")
        self.assertEqual(got.stdout.decode(), "$HOME; echo * café ''\n")
        self.assertIn(b"warn\n", got.stderr)

    def test_interrupt_waits_without_starting_more(self):
        slow = ("import time; print('ready', flush=True); time.sleep(1); "
                "open('ran', 'a').write('slow')")
        (self.cwd / "plan.json").write_text(json.dumps([python(slow), python(RECORD, "late")]))
        with sp.Popen([BATCH, "--run", "plan.json"], cwd=self.cwd, stdout=sp.PIPE, stderr=sp.PIPE,
                      preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)) as process:
            try:
                self.assertEqual(process.stdout.readline(), b"ready\n")
                process.send_signal(signal.SIGINT)
                _, error = process.communicate(timeout=20)
            finally:
                process.kill()
        self.assertEqual(process.returncode, 130)
        self.assertEqual(self.ran(), "slow")
        self.assertNotIn(b"Traceback", error)


if __name__ == "__main__":
    unittest.main()
