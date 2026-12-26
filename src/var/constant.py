import string
import logging as _logging

DIGITS = "0123456789"
LETTERS = string.ascii_letters
LETTERS_DIGITS = LETTERS + DIGITS

SOURCE_FILE_ENCODINGS = (
    "utf-8-sig",
    "utf-8",
    "cp1251",
)

VERSION = "2.0.0"

HELP_TEXT = f"""\
Omi {VERSION}
Copyright 2026 Qualsu. Distributed under the MIT License

USAGE
  omi [flags]
  omi run <file.omi> [flags] [--] [args...]
  omi build <file.omi> -o <output> [options]
  omi test <file.test.omi|directory> [flags]
  omi lint <file.omi|directory> [flags]
  omi fmt <file.omi|directory> [--check]
  
FLAGS
  main
  --version | -v   Print the Omi version and exit
  --help    | -h   Show this help message and exit
  --debug   | -d   Print the parsed AST result after execution
  --no-colors      Disable ANSI colors in all output (errors, lint, tests, logs)
  run
  --no-lint        Disable lint before execution
  --               Pass all following arguments to the script
  lint
  --fix            Apply auto-fixes when possible
  --json           Print lint report as JSON
  --fail-fast      Stop after lint errors when used with run --lint
  --level=<name>   Filter by severity level
  --rules=<list>   Comma-separated list of rule names
  --config[=path]  Load lint config from .omilint or the provided path
  fmt
  --check          List files that need formatting and exit with code 2
  test
  --fail-fast      Stop after first failed test
  --json           Print test report as JSON
  --save[=path]    Save JSON report to file

LINKS
  Website          https://omilang.fun
  Source code      https://github.com/omilang/omi
  Documentation    https://github.com/omilang/docs
  VS Code ext.     https://github.com/omilang/vscode-extension
"""

LEVEL_NAMES = {
    "DEBUG": _logging.DEBUG,
    "INFO": _logging.INFO,
    "WARNING": _logging.WARNING,
    "ERROR": _logging.ERROR,
    "CRITICAL": _logging.CRITICAL,
}

SIZE_UNITS = {
    "B": 1,
    "KB": 1024,
    "MB": 1024 * 1024,
    "GB": 1024 * 1024 * 1024,
}

DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_LOG_FILE = "omi.log"
DEFAULT_LOG_MODE = "a"
DEFAULT_MAX_SIZE = "10MB"
DEFAULT_BACKUP_COUNT = 5
