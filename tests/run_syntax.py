import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
OMI = [sys.executable, str(ROOT / "shell.py")]


def omi(*args, cwd=ROOT, input_text=None):
    return subprocess.run(
        [*OMI, *args], cwd=cwd, input=input_text, capture_output=True, text=True,
        encoding="utf-8", timeout=10,
    )


class SyntaxTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def source(self, text, name="main.omi", encoding="utf-8"):
        path = self.directory / name
        path.write_text(text, encoding=encoding)
        return path

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_prefer_const_fixes_only_declarations_in_loop_bodies(self):
        path = self.source(
            "for index = 1 to 3:\n"
            "    var<int> value = index\n"
            "    println(value)\n"
            "end\n"
            "for outer = 1 to 3: if outer > 0: var<int> inner = outer\n"
            "println(inner)\n"
        )
        result = omi("lint", str(path), "--fix", "--json", "--rules=prefer-const")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        issues = json.loads(result.stdout)["issues"]
        self.assertEqual(len(issues), 2)
        self.assertIn("for index = 1 to 3:\n    const<int> value", path.read_text())
        self.assertIn("for outer = 1 to 3: if outer > 0: const<int> inner", path.read_text())

    def test_old_iterable_loop_is_rejected(self):
        path = self.source("for item to [1, 2]: println(item)\n")
        result = omi("run", str(path), "--nolint")
        self.assertEqual(result.returncode, 1)
        self.assertIn("'in' for iterable form", result.stdout)

    def test_multiline_if_requires_end(self):
        for separator in ("", ":"):
            with self.subTest(separator=separator):
                path = self.source(f"if true{separator}\n    println(1)\n")
                result = omi("run", str(path), "--nolint")
                self.assertEqual(result.returncode, 1)
                self.assertIn("Expected 'end'", result.stdout)

    def test_comment_does_not_consume_header_line_break(self):
        path = self.source("if true // header\n    println(7)\nend\n")
        result = omi("run", str(path))
        self.assert_success(result)
        self.assertEqual(result.stdout.strip(), "7")

    def test_inline_block_requires_colon(self):
        for separator in (" ", "; "):
            with self.subTest(separator=separator):
                path = self.source(f"if true{separator}println(1)\n")
                result = omi("run", str(path), "--nolint")
                self.assertEqual(result.returncode, 1)
                self.assertIn("Expected ':' or a new line", result.stdout)

    def test_native_suites_are_discovered(self):
        result = omi("test", str(ROOT / "tests"), "--json", cwd=self.directory)
        self.assert_success(result)
        report = json.loads(result.stdout)
        self.assertGreater(report["summary"]["passed"], 0)
        self.assertEqual(report["summary"]["failed"], 0)


if __name__ == "__main__":
    unittest.main()
