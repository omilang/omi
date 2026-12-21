import json
import os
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
        encoding="utf-8", timeout=10, env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


class SyntaxTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def source(self, text, name="main.omi", encoding="utf-8"):
        path = self.directory / name
        path.write_text(text, encoding=encoding, newline="")
        return path

    def assert_success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_cli_arguments_and_streams(self):
        source = self.source(
            '@off lint\n'
            '@import "omi:system" as sys\n'
            'const args: dict = sys.parse_args(\n'
            '  positionals={"path": "Input path"},\n'
            '  options={"--output": "Output path", "--version": "Version label"},\n'
            '  flags={"--no-colors": "Disable colors"},\n'
            '  description="Inspect files"\n'
            ')\n'
            'sys.stdout(args["path"], suffix="|")\n'
            'sys.stdout(args["--output"])\n'
            'sys.stderr(args["--version"], suffix="|")\n'
            'sys.stderr(args["--no-colors"])\n'
            'sys.exit(7)\n'
            'sys.stdout("unreachable")\n',
            "inspect files.omi",
        )
        command = ("run", str(source), "--")
        input_path = str(self.directory / "путь с пробелами")
        output_path = str(self.directory / "output file")
        result = omi(*command, "--no-colors", "--version", "v2", f"--output={output_path}", input_path)
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertEqual(result.stdout, f"{input_path}|{output_path}\n")
        self.assertEqual(result.stderr, "v2|true\n")

        result = omi(*command, "--", "--help")
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assertEqual(result.stdout, "--help|null\n")
        self.assertEqual(result.stderr, "null|false\n")

        for help_flag in ("--help", "-h"):
            result = omi(*command, help_flag)
            self.assert_success(result)
            self.assertIn("Inspect files", result.stdout)
            self.assertIn("--no-colors", result.stdout)
            self.assertEqual(result.stderr, "")

        for arguments in ((), ("--output",), ("--out", output_path, input_path)):
            with self.subTest(arguments=arguments):
                result = omi(*command, *arguments)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertIn("error:", result.stderr)

        exit_source = self.source('@off lint\n@import "omi:system" as sys\nsys.exit()\n', "exit.omi")
        self.assert_success(omi("run", str(exit_source)))

    def test_cli_exec_array(self):
        source = self.source(
            '@off lint\n'
            '@import "omi:system" as sys\n'
            'const result: dict = sys.exec(sys.args())\n'
            'sys.stdout(result.stdout, suffix="")\n'
            'sys.stderr(result.stderr, suffix="")\n'
            'sys.exit(result.code)\n',
            "run child.omi",
        )
        child = self.directory / "дочерний процесс.py"
        child.write_text(
            "import json, sys\n"
            "print(json.dumps(sys.argv[1:]))\n"
            "print('child diagnostic', file=sys.stderr)\n"
            "sys.exit(9)\n",
            encoding="utf-8",
        )
        arguments = [str(self.directory / "path with spaces"), 'embedded "quote"', "a&b|c", "", "trail \\"]
        result = omi("run", str(source), "--", sys.executable, str(child), *arguments)
        self.assertEqual(result.returncode, 9, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), arguments)
        self.assertTrue(result.stdout.endswith("\n"))
        self.assertEqual(result.stderr, "child diagnostic\n")

        for arguments, message in (([], "non-empty array"), (["unavailable-program.omi"], "Failed to execute command")):
            with self.subTest(arguments=arguments):
                result = omi("run", str(source), "--", *arguments)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(message, result.stdout + result.stderr)

        shell_source = self.source(
            '@off lint\n@import "omi:system" as sys\nsys.stdout(sys.exec("echo legacy"))\n',
            "shell command.omi",
        )
        result = omi("run", str(shell_source))
        self.assert_success(result)
        self.assertEqual(result.stdout, "legacy\n")

    def test_fmt_preserves_block_forms_and_normalizes_punctuation(self):
        source = (
            " func < T > choose (\n"
            "first : T,second : T\n"
            "   ) : T :\n"
            "if first<second\n"
            "return   first\n"
            " else : return second\n"
            " end\n"
            "  end\n\n"
            " for item in [ 2 , 3 ] :\n"
            "// Loop body  \n"
            "  println ( item )\n"
            "end\n"
            "const ids : [ int ] ( 3 )=[1, 2,3]\n"
            "const result=ids [ 0 : - 1 ] ; println( - -result[ 0 ] )\n"
            "  if true : ; println ( 7 ) ; end\n"
        )
        expected = (
            "func<T> choose(\n"
            "    first: T, second: T\n"
            "): T:\n"
            "    if first < second\n"
            "        return first\n"
            "    else: return second\n"
            "    end\n"
            "end\n\n"
            "for item in [2, 3]:\n"
            "    // Loop body  \n"
            "    println(item)\n"
            "end\n"
            "const ids: [int](3) = [1, 2, 3]\n"
            "const result = ids[0:-1]; println(- -result[0])\n"
            "if true:; println(7); end\n"
        )
        path = self.source(source)
        check = omi("fmt", str(path), "--check")
        self.assertEqual(check.returncode, 2, check.stderr)
        self.assertEqual(check.stdout.splitlines(), [str(path)])
        self.assertEqual(path.read_bytes(), source.encode())
        result = omi("fmt", str(path))
        self.assert_success(result)
        self.assertEqual(result.stdout.splitlines(), [
            f"Formatted: {path}", "Summary: 1 formatted, 0 unchanged, 0 failed",
        ])
        self.assertEqual(path.read_text(), expected)

        before = path.stat().st_mtime_ns
        check = omi("fmt", str(path), "--check")
        self.assert_success(check)
        self.assertEqual(check.stdout, "")
        result = omi("fmt", str(path))
        self.assert_success(result)
        self.assertEqual(result.stdout.strip(), "Summary: 0 formatted, 1 unchanged, 0 failed")
        self.assertEqual(path.stat().st_mtime_ns, before)

    def test_fmt_preserves_substitutions_directives_and_literal_contents(self):
        source = (
            "@set obj.field as 7\n"
            "@set if as F\n"
            "   F  true :\n"
            "  @off    lint  \n"
            " /{ Unchanged\n  indented comment  \n}/\n"
            '  println ( "  ~(1  +  2)\n  indented string  " )//Keep  spacing  \n'
            "  println( obj . field , obj.field )\n"
            "  end"
        )
        expected = (
            "@set obj.field as 7\n"
            "@set if as F\n"
            "F true:\n"
            "    @off    lint  \n"
            "    /{ Unchanged\n  indented comment  \n}/\n"
            '    println("  ~(1  +  2)\n  indented string  ") //Keep  spacing  \n'
            "    println(obj . field, obj.field)\n"
            "end"
        )
        path = self.source(source)
        self.assert_success(omi("fmt", str(path)))
        self.assertEqual(path.read_bytes(), expected.encode())
        self.assert_success(omi("fmt", str(path), "--check"))

    def test_fmt_accepts_source_that_lexes_after_preprocessing(self):
        prefix = '@set X as "}/"\n/{ X ; "\n'
        path = self.source(prefix + "   println(  2 )\n")
        self.assert_success(omi("fmt", str(path)))
        self.assertEqual(path.read_text(), prefix + "println(2)\n")
        self.assert_success(omi("fmt", str(path), "--check"))

    def test_fmt_preserves_encodings_and_mixed_line_endings(self):
        for encoding in ("utf-8", "utf-8-sig", "cp1251"):
            with self.subTest(encoding=encoding):
                original = ' if true\r\nprintln ( "Оми" )\n end\r  println(  2 )'
                expected = 'if true\r\n    println("Оми")\nend\rprintln(2)'
                path = self.directory / "encoding.omi"
                path.write_bytes(original.encode(encoding))
                self.assert_success(omi("fmt", str(path)))
                self.assertEqual(path.read_bytes(), expected.encode(encoding))
                self.assert_success(omi("fmt", str(path), "--check"))

    def test_fmt_discovers_nested_omi_files_and_skips_links(self):
        project = self.directory / "project"
        nested = project / "nested"
        nested.mkdir(parents=True)
        main_path = self.source("println( 4 )\n", "project/a.omi")
        test_path = self.source(
            'suite "Nested":\ntest "Example":\nexpect   true\nend\nend\n',
            "project/nested/c.test.omi",
        )
        other = self.source("println( 5 )\n", "project/nested/notes.txt")
        outside = self.source("println( 6 )\n", "outside.omi")
        elsewhere = self.directory / "elsewhere"
        elsewhere.mkdir()
        outside_suite = self.source("println( 7 )\n", "elsewhere/unrelated.omi")
        try:
            (project / "linked.omi").symlink_to(outside)
            (project / "linked-directory").symlink_to(elsewhere, target_is_directory=True)
        except (OSError, NotImplementedError):
            pass

        result = omi("fmt", str(project), "--check")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(main_path), str(test_path)])
        self.assertIn("expect   true", test_path.read_text())
        self.assert_success(omi("fmt", str(project)))
        self.assertEqual(main_path.read_text(), "println(4)\n")
        self.assertEqual(
            test_path.read_text(),
            'suite "Nested":\n    test "Example":\n        expect true\n    end\nend\n',
        )
        self.assertEqual(other.read_text(), "println( 5 )\n")
        self.assertEqual(outside.read_text(), "println( 6 )\n")
        self.assertEqual(outside_suite.read_text(), "println( 7 )\n")
        self.assert_success(omi("fmt", str(project), "--check"))

    def test_fmt_errors_take_priority_and_other_files_are_processed(self):
        empty = self.directory / "empty"
        empty.mkdir()
        self.assert_success(omi("fmt", str(empty), "--check"))
        self.assert_success(omi("fmt", str(empty)))

        broken = self.source("if true\nprintln( 5 )\n", "a.omi")
        good = self.source("println( 6 )\n", "b.omi")
        result = omi("fmt", str(self.directory), "--check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Expected 'end'", result.stderr)
        self.assertIn(str(broken), result.stderr)
        self.assertEqual(result.stdout.splitlines(), [str(good)])
        self.assertEqual(good.read_text(), "println( 6 )\n")

        result = omi("fmt", str(self.directory))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            f"Formatted: {good}", "Summary: 1 formatted, 0 unchanged, 1 failed",
        ])
        self.assertEqual(broken.read_text(), "if true\nprintln( 5 )\n")
        self.assertEqual(good.read_text(), "println(6)\n")

        for arguments in ((), (str(good), "--unknown"), (str(self.directory / "missing.omi"),)):
            self.assertEqual(omi("fmt", *arguments).returncode, 1)

    def test_prefer_const_fixes_only_declarations_in_loop_bodies(self):
        path = self.source(
            "for index = 1 to 3:\n"
            "    var value: int = index\n"
            "    println(value)\n"
            "end\n"
            "for outer = 1 to 3: if outer > 0: var inner: int = outer\n"
            "println(inner)\n"
        )
        result = omi("lint", str(path), "--fix", "--json", "--rules=prefer-const")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        issues = json.loads(result.stdout)["issues"]
        self.assertEqual(len(issues), 2)
        self.assertIn("for index = 1 to 3:\n    const value: int", path.read_text())
        self.assertIn("for outer = 1 to 3: if outer > 0: const inner: int", path.read_text())

    def test_old_iterable_loop_is_rejected(self):
        path = self.source("for item to [1, 2]: println(item)\n")
        result = omi("run", str(path), "--no-lint")
        self.assertEqual(result.returncode, 1)
        self.assertIn("'in' for iterable form", result.stdout)

    def test_multiline_if_requires_end(self):
        for separator in ("", ":"):
            with self.subTest(separator=separator):
                path = self.source(f"if true{separator}\n    println(1)\n")
                result = omi("run", str(path), "--no-lint")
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
                result = omi("run", str(path), "--no-lint")
                self.assertEqual(result.returncode, 1)
                self.assertIn("Expected ':' or a new line", result.stdout)

    def test_old_type_annotations_are_rejected(self):
        for source in (
            "var<int> value = 1",
            "const[int] values = [1]",
            "func<int> value() -> 1",
            "func value(arg<int>): int -> arg",
            "type Person = { name<string> }",
            "trait Named = { func<string> name() }",
        ):
            with self.subTest(source=source):
                path = self.source(source + "\n")
                result = omi("lint", str(path), "--json")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stdout)["issues"][0]["rule"], "syntax-error")

    def test_type_checks_apply_to_new_annotations(self):
        for source in (
            'var value: int = "text"',
            'func value(): int -> "text"\nprintln(value())',
            'func value(arg: int): int -> arg\nprintln(value("text"))',
            'const values: [int](1) = [1, 2]',
            'type Person = { name: string }\nconst person: Person = {"name": 1}',
        ):
            with self.subTest(source=source):
                path = self.source(source + "\n")
                result = omi("run", str(path), "--no-lint")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("Runtime Error", result.stdout)

    def test_local_imports_execute_and_expose_names_under_alias(self):
        for encoding in ("utf-8-sig", "cp1251"):
            with self.subTest(encoding=encoding):
                self.source('const label: string = "Оми"\n', "labels.omi", encoding=encoding)
                self.source(
                    '@import "labels" as labels\nprintln(labels.label)\nconst answer: int = 42\n',
                    "library.omi",
                )
                path = self.source('@import "library" as lib\nprintln(lib.answer)\n')
                self.assert_success(omi("lint", str(path), "--level=error"))
                result = omi("run", str(path), cwd=ROOT)
                self.assert_success(result)
                self.assertEqual(result.stdout.splitlines(), ["Оми", "42"])

        path = self.source('@import "library" as lib\nprintln(answer)\n')
        result = omi("run", str(path), "--no-lint")
        self.assertEqual(result.returncode, 1)
        self.assertIn("'answer' is not defined", result.stdout)

    def test_import_failures_are_reported_by_lint_and_run(self):
        self.source("const =\n", "broken.omi")
        for module, message in (("absent", "not found"), ("broken", "Error in module")):
            with self.subTest(module=module):
                path = self.source(f'@import "{module}" as lib\nprintln(lib)\n')
                for args in (("lint", str(path)), ("run", str(path), "--no-lint")):
                    result = omi(*args)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn(message, result.stdout)

    def test_old_module_directive_is_rejected(self):
        result = omi("run", str(self.source("@use module\n")), "--no-lint")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unknown directive", result.stdout)

    def test_off_lint_bypasses_automatic_lint_with_failfast(self):
        path = self.source(
            '@use failfast\n@off lint // Disable lint for this file\n@off types\n'
            'const answer: int = "text"\nprintln(answer)\n'
        )
        result = omi("run", str(path))
        self.assert_success(result)
        self.assertEqual(result.stdout.strip(), "text")

        result = omi(input_text=f'run "{path}"\n')
        self.assertIn("text", result.stdout)
        self.assertNotIn("type-mismatch", result.stdout)

        result = omi("lint", str(path))
        self.assertEqual(result.returncode, 1)
        self.assertIn("type-mismatch", result.stdout)

    def test_off_lint_skips_lint_before_a_lexer_error(self):
        path = self.source("@use failfast\n@off lint\n#\n")
        result = omi("run", str(path))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unsupported character", result.stdout)
        self.assertNotIn("[syntax-error]", result.stdout)

    def test_off_lint_in_comments_and_strings_does_not_skip_lint(self):
        for text in ('/{\n@off lint\n}/', 'println("line\n@off lint\nline")'):
            with self.subTest(text=text):
                path = self.source(
                    f'@use failfast\n@off types\n{text}\nconst answer: int = "text"\nprintln(answer)\n'
                )
                result = omi("run", str(path))
                self.assertEqual(result.returncode, 1)
                self.assertIn("type-mismatch", result.stdout)

    def test_off_async_executes_a_call_synchronously(self):
        path = self.source(
            '@off async\nasync func value(): int -> 7\n'
            'const answer: int = async value()\nprintln(answer)\n'
        )
        result = omi("run", str(path))
        self.assert_success(result)
        self.assertIn("@off async", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "7")

    def test_off_echo_is_reset_for_the_next_file(self):
        muted = self.source('@off echo\nprintln("muted")\n', "muted.omi")
        audible = self.source('println("audible")\n', "audible.omi")
        result = omi("run", str(muted))
        self.assert_success(result)
        self.assertEqual(result.stdout, "")

        result = omi(input_text='run muted.omi\nrun audible.omi\n', cwd=self.directory)
        self.assertIn("audible", result.stdout)
        self.assertNotIn("muted", result.stdout)

    def test_old_disable_directives_and_invalid_off_forms_are_rejected(self):
        for directive in (
            "@use notypes", "@use noecho", "@use noasync", "@use nolint",
            "@off", "@off unknown", "@off lint as true",
        ):
            with self.subTest(directive=directive):
                path = self.source(directive + "\n")
                result = omi("lint", str(path), "--json")
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(json.loads(result.stdout)["issues"][0]["rule"], "syntax-error")

    def test_syntax_example(self):
        path = ROOT / "tests" / "syntax.omi"
        result = omi("run", str(path), cwd=self.directory)
        self.assert_success(result)
        output = [line for line in result.stdout.splitlines() if not line.startswith("Warning:")]
        self.assertEqual(output, [
            "Result: Doubled sum = 12",
            "Factorial 1 = 1",
            "Factorial 2 = 2",
            "Factorial 3 = 6",
            "Matched 12",
            "Caught: example error",
            "Finished the try block",
            "Async result: 13",
            "Types disabled from here",
            "Synchronous result: 4",
        ])

    def test_native_suites_are_discovered(self):
        result = omi("test", str(ROOT / "tests"), "--json", cwd=self.directory)
        self.assert_success(result)
        report = json.loads(result.stdout)
        self.assertGreater(report["summary"]["passed"], 0)
        self.assertEqual(report["summary"]["failed"], 0)


if __name__ == "__main__":
    unittest.main()
