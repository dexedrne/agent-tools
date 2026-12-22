import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parent / "agent-budget"
MAX_INPUT = 8 * 1024 * 1024
MARKER = "synthetic-marker"


def run(data=b"", *args, **kwargs):
    return subprocess.run([sys.executable, str(TOOL), *args], input=data,
                          capture_output=True, timeout=30, **kwargs)


class BudgetTests(unittest.TestCase):
    def report(self, data, *args):
        result = run(data, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, b"")
        return result.stdout.decode().splitlines()

    def assert_invalid(self, result, reason):
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(reason, result.stderr)
        self.assertNotIn(MARKER.encode(), result.stderr)
        self.assertNotIn(b"Traceback", result.stderr)

    def test_version_and_executable(self):
        result = run(b"", "--version")
        self.assertEqual((result.returncode, result.stdout), (0, b"agent-budget 1.1.0\n"))
        self.assertTrue(os.access(TOOL, os.X_OK))

    def test_empty_input(self):
        self.assertEqual(self.report(b""), [
            "bytes: 0", "lines: 0", "tokens: ~0 (approximate, bytes/4)",
            "repeated-line bytes: 0"])

    def test_counts_utf8_bytes_and_rounds_tokens_up(self):
        for data, size, lines, tokens in (
                (b"abcd", 4, 1, 1), (b"abcd\n", 5, 1, 2),
                ("\u00e9\u20ac\n\nx".encode(), 8, 3, 2), (b"\n\n", 2, 2, 1)):
            with self.subTest(size=size, lines=lines):
                self.assertEqual(self.report(data)[:3], [
                    f"bytes: {size}", f"lines: {lines}",
                    f"tokens: ~{tokens} (approximate, bytes/4)"])

    def test_top_repeats_are_ranked_but_total_covers_all(self):
        # Redundant bytes: aa=4, bbbbbbbb=8, c=1, dddd=4.
        data = b"aa\nbbbbbbbb\nc\ndddd\naa\nbbbbbbbb\nc\ndddd\naa\n"
        self.assertEqual(self.report(data)[3:], [
            "repeated-line bytes: 17",
            "  line 2: count 2, redundant bytes 8",
            "  line 1: count 3, redundant bytes 4",
            "  line 4: count 2, redundant bytes 4"])

    def test_repeats_must_be_exact_and_nonblank(self):
        data = "same\nsame \n Same\n\n\n  \n  \n\t\n\t\n\u00a0\n\u00a0\n".encode()
        self.assertEqual(self.report(data)[3:], ["repeated-line bytes: 0"])

    def test_line_endings_do_not_hide_repeats(self):
        self.assertEqual(self.report("\u00e9x\r\n\r\n\r\n\u00e9x\n\u00e9x".encode())[3:], [
            "repeated-line bytes: 6", "  line 1: count 3, redundant bytes 6"])

    def test_budget_boundary(self):
        self.assertEqual(self.report(b"12345", "--bytes", "5")[0], "bytes: 5")
        result = run(b"123456", "--bytes", "5")
        self.assertEqual(result.returncode, 1)
        self.assertIn(b"bytes: 6\n", result.stdout)
        self.assertEqual(result.stderr, b"agent-budget: over budget by 1 bytes (limit 5)\n")

    def test_prompt_text_is_never_printed(self):
        data = f"{MARKER}\n".encode() * 3
        for args, code in (((), 0), (("--bytes", "1"), 1)):
            result = run(data, *args)
            self.assertEqual(result.returncode, code)
            self.assertNotIn(MARKER.encode(), result.stdout + result.stderr)

    def test_bad_arguments_are_not_echoed(self):
        for args in ((MARKER,), (f"--{MARKER}",), ("--bytes", MARKER), ("--bytes",)):
            with self.subTest(args=args):
                self.assert_invalid(run(b"", *args), b"invalid arguments")
        for value in ("0", "-1", str(MAX_INPUT + 1)):
            with self.subTest(value=value):
                self.assert_invalid(run(b"", f"--bytes={value}"), b"--bytes must be between")

    def test_invalid_utf8(self):
        self.assert_invalid(run(MARKER.encode() + b"\xff"), b"not valid UTF-8")

    def test_input_size_limit(self):
        self.assertEqual(self.report(b"x" * MAX_INPUT)[0], f"bytes: {MAX_INPUT}")
        self.assert_invalid(run(b"x" * (MAX_INPUT + 1)), b"larger than 8 MiB")

    def test_line_limit(self):
        self.assertEqual(self.report(b"\n" * 100_000)[1], "lines: 100000")
        for data in (b"\n" * 100_001, b"\n" * 100_000 + b"x"):
            self.assert_invalid(run(data), b"more than 100000 lines")

    def test_creates_no_files(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(run(b"text\n", cwd=directory).returncode, 0)
            self.assertEqual(os.listdir(directory), [])


if __name__ == "__main__":
    unittest.main()
