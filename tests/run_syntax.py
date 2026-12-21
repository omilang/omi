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

    def test_native_suites_are_discovered(self):
        result = omi("test", str(ROOT / "tests"), "--json", cwd=self.directory)
        self.assert_success(result)
        report = json.loads(result.stdout)
        self.assertGreater(report["summary"]["passed"], 0)
        self.assertEqual(report["summary"]["failed"], 0)


if __name__ == "__main__":
    unittest.main()
