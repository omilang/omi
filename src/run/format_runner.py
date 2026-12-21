import os
from pathlib import Path
from re import error as RegexError
import stat
import sys
import tempfile

from src.formatter import format_source
from src.run.source import read_source_file_with_encoding
from src.var import ansi
from src.var.keyword import FILE_FORMAT


def _discover(target, report_error):
    if target.is_dir():
        files = []
        for root, _, names in os.walk(target, onerror=report_error):
            for name in names:
                path = Path(root, name)
                if path.suffix in FILE_FORMAT and not path.is_symlink() and path.is_file():
                    files.append(path)
        return sorted(files, key=os.fspath)
    if not target.is_file():
        raise OSError("Expected an Omi file or a directory")
    if target.suffix not in FILE_FORMAT:
        raise OSError("Expected a .omi or .test.omi file")
    return [target]


def _write_formatted(path, original, formatted, encoding):
    path = path.resolve(strict=True)
    mode = stat.S_IMODE(path.stat().st_mode)
    handle = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temporary = Path(handle.name)
    try:
        with handle:
            handle.write(formatted.encode(encoding))
        temporary.chmod(mode)
        if path.read_bytes() != original.encode(encoding):
            raise OSError("File changed during formatting")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def run_format(args):
    targets = [arg for arg in args if arg != "--check"]
    check = "--check" in args
    if len(targets) != 1 or targets[0].startswith("-") or args.count("--check") > 1:
        print("Usage: omi fmt <file.omi|directory> [--check]", file=sys.stderr)
        return 1

    target = Path(targets[0])
    changed = 0
    unchanged = 0
    errors = 0

    def report_error(error):
        nonlocal errors
        errors += 1
        print(ansi.wrap(f"{error.filename or target}:", "red"), error.strerror or error, file=sys.stderr)

    try:
        paths = _discover(target, report_error)
    except OSError as error:
        report_error(error)
        return 1

    for path in paths:
        try:
            source, encoding = read_source_file_with_encoding(path)
            formatted = format_source(os.fspath(path), source)
            if formatted == source:
                unchanged += 1
                continue
            if check:
                print(path)
            else:
                _write_formatted(path, source, formatted, encoding)
                print(ansi.wrap("Formatted:", "green"), path)
            changed += 1
        except (OSError, ValueError, RecursionError, RegexError) as error:
            errors += 1
            print(ansi.wrap(f"{path}:", "red"), error, file=sys.stderr)

    if not check:
        summary = (
            ansi.wrap(f"{changed} formatted", "green"),
            ansi.wrap(f"{unchanged} unchanged", "cyan"),
            ansi.wrap(f"{errors} failed", "red" if errors else "green"),
        )
        print(f"Summary: {', '.join(summary)}")
    if errors:
        return 1
    return 2 if check and changed else 0
