from pathlib import Path
import subprocess as sp
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent
MAP, PACK = ROOT / "agent-map", ROOT / "agent-pack"
LIMIT = 1024 * 1024

SAMPLE = '''\
import missing_module

@register
@options(
    size=3,
)
class Box:
    """hidden docstring"""

    @property
    def size(self, unit="hidden default"):
        def convert():
            return 1
        return convert()

    async def load(self):
        pass

    class Meta:
        pass


async def main():
    class Local:
        def run(self): return "hidden body"
'''


class Map(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)

    def call(self, source, *args, code=0):
        data = source.encode() if isinstance(source, str) else source
        got = sp.run([MAP, *args], cwd=self.cwd, input=data, capture_output=True, timeout=15)
        self.assertEqual(got.returncode, code, got.stderr)
        return got

    def rows(self, source, *args):
        got = self.call(source, *args)
        self.assertEqual(got.stderr, b"")
        return got.stdout.decode().splitlines()

    def test_outline_has_kinds_names_and_ranges_only(self):
        self.assertEqual(self.rows(SAMPLE), [
            "3-20 class Box",
            "10-14 method Box.size",
            "12-13 function Box.size.convert",
            "16-17 async method Box.load",
            "19-20 class Box.Meta",
            "23-25 async function main",
            "24-25 class main.Local",
            "25-25 method main.Local.run",
        ])

    def test_match_filters_qualified_names_ignoring_case(self):
        self.assertEqual(self.rows(SAMPLE, "--match", "BOX.S"),
                         ["10-14 method Box.size", "12-13 function Box.size.convert"])
        self.assertEqual(self.rows(SAMPLE, "--match", "absent"), [])

    def test_definitions_inside_blocks_stay_in_source_order(self):
        source = ("try:\n    def a(): pass\nexcept Exception:\n    def b(): pass\n"
                  "else:\n    def c(): pass\nfinally:\n    def d(): pass\n"
                  "match 1:\n    case 1:\n        def e(): pass\n"
                  "class C:\n    if True:\n        def f(self): pass\n")
        self.assertEqual(self.rows(source), [
            "2-2 function a", "4-4 function b", "6-6 function c", "8-8 function d",
            "11-11 function e", "12-14 class C", "14-14 method C.f"])

    def test_range_starts_at_a_wrapped_decorator(self):
        self.assertEqual(self.rows("x = 1\n@(  # note\n    wrap\n)\ndef f():\n    pass\n"),
                         ["2-6 function f"])

    def test_ranges_select_the_same_lines_in_agent_pack(self):
        source = "\ufeffx = 1\r\n\f\r\n# a\u2028b\r\ndef f():\r\n    return 1\r\n\r\ny = 2\r\n"
        (self.cwd / "a.py").write_bytes(source.encode())
        lines, _, name = self.rows(source)[0].split()
        got = sp.run([PACK, f"a.py:{lines}"], cwd=self.cwd, capture_output=True, timeout=8)
        self.assertEqual(got.returncode, 0, got.stderr)
        body = [row.split(": ", 1)[1] for row in got.stdout.decode().splitlines()[1:]]
        self.assertEqual((name, body), ("f", ["def f():", "    return 1"]))

    def test_input_is_never_executed(self):
        self.assertEqual(self.rows("open('created', 'w').close()\ndef f(x=1 / 0): pass\n"),
                         ["2-2 function f"])
        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_no_symbols_is_success(self):
        for source in ("", "# comment\n", "value = lambda: 1\n"):
            with self.subTest(source=source):
                self.assertEqual(self.rows(source), [])

    def test_symbol_limit(self):
        source = "".join(f"def f{i}(): pass\n" for i in range(100))
        self.assertEqual(len(self.rows(source)), 100)
        source += "def extra(): pass\n"
        got = self.call(source, code=1)
        self.assertEqual(len(got.stdout.splitlines()), 100)
        self.assertIn(b"limit reached", got.stderr)
        self.assertEqual(self.rows(source, "--match", "extra"), ["101-101 function extra"])

    def test_long_names_cannot_bypass_the_output_limit(self):
        source = f"class {'A' * 40000}:\n    def f(self): pass\n"
        got = self.call(source, code=1)
        self.assertEqual(len(got.stdout.splitlines()), 1)

    def test_input_size_limit(self):
        source = "def f(): pass\n#"
        source += "x" * (LIMIT - len(source))
        self.assertEqual(self.rows(source), ["1-1 function f"])
        self.assertEqual(self.call(source + "x", code=2).stdout, b"")

    def test_invalid_input_is_refused_without_quoting_it(self):
        cases = {
            "syntax": b"def good(): pass\nsecret_word = = 1\n",
            "unterminated": b"x = 'secret_word\n",
            "encoding": b"# secret_word \xff\n",
            "null": b"secret_word = 1\0\n",
            "nesting": b"secret_word = " + b"-" * 200000 + b"1\n",
        }
        for name, source in cases.items():
            with self.subTest(name=name):
                got = self.call(source, code=2)
                self.assertEqual(got.stdout, b"")
                self.assertNotIn(b"secret_word", got.stderr)
                self.assertNotIn(b"Traceback", got.stderr)

    def test_parser_warnings_do_not_quote_source(self):
        self.assertEqual(self.rows("def f():\n    return '\\q'\n"), ["1-2 function f"])

    def test_version(self):
        self.assertEqual(self.rows("", "--version"), ["agent-map 1.1.0"])


if __name__ == "__main__":
    unittest.main()
