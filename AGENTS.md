# Omi

Omi is an interpreted language with runtime type checking, async execution, a built-in linter, and native tests. The interpreter requires Python 3.11+ and has no external runtime dependencies. Use `python shell.py` from the repository root or the installed `omi` command.

## Repository rules

- Do not add comments to source files, including Python and Omi.
- Put shared tests, CI checks, and their fixtures in `tests/` so they can be tracked in Git. Use native `.test.omi` suites or Python runners named `tests/run_*.py`. Do not use pytest for these checks.
- Use `.tests/` for local agent testing. Create scratch scripts, temporary fixtures, reproducible examples, and other experiments in any format or layout. Git ignores this directory.
- The language documentation lives in the separate `OmiLang/docs` repository. The README and `example.omi` are the local starting points for syntax.

## Working on the language

- Source goes through preprocessing, lexing, parsing, and interpretation. `@set` substitutions happen before lexing. The interpreter evaluates AST nodes in a `Context` with a `SymbolTable` and drains pending async tasks before a successful run finishes.
- Interpreter visitors follow `visit_<NodeName>(self, node, context)` and return `RTResult`. Preserve the existing result contracts. Check errors explicitly before using returned values and propagate exceptions, returns, breaks, and continues. Use `RTResult.should_return()` when a visitor can receive a control-flow signal.
- For syntax or AST changes, check the lexer, parser, interpreter, and linter as applicable. Preserve source positions for diagnostics. For runtime type changes, check `src/run/typecheck.py` and any corresponding lint diagnostics.
- Type checking is enabled by default. `@off types` disables it, and `@off async` changes async behavior. When changing either feature, check the corresponding directive path.
- Local imports run the imported file and expose its declarations under the import alias. Standard library modules use the `omi:` namespace and are registered in `BUILTIN_MODULES` in `src/var/builtin.py`. Use the shared source loader for files so UTF-8, UTF-8 with BOM, and CP1251 remain supported.

## Verification

- Run shared native tests with `python shell.py test tests` and local native tests with `python shell.py test .tests`, or pass a specific `.test.omi` file. The directory command discovers native suites only. Run relevant Python runners separately and check that native suites were actually discovered.
- `python shell.py run <file.omi>` lints before execution by default. Use `--no-lint` to isolate runtime behavior. Use `python shell.py lint <target>` to verify static analysis and `python shell.py --help` for current CLI options.
