import argparse
from importlib.machinery import PathFinder
from importlib.util import find_spec
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from src.main.lexer import Lexer
from src.main.parser.parser import Parser
from src.preprocessor import process
from src.run.source import find_local_module, read_source_file
from src.var.builtin import BUILTIN_MODULES
from src.var.keyword import FILE_FORMAT
from src.var.token import TT_AT, TT_KEYWORD, TT_STRING


class BuildError(Exception):
    pass


def project_path(path, root):
    normalized = Path(os.path.abspath(path))
    resolved = Path(path).resolve()
    if not normalized.is_relative_to(root) or not resolved.is_relative_to(root.resolve()):
        raise BuildError(f"Path is outside the project root '{root}': {path}")
    if resolved != normalized.resolve():
        raise BuildError(f"Path changes meaning through a symbolic link: {path}")
    return normalized


def collect_sources(entry, root):
    sources = set()
    pending = [entry]
    while pending:
        source = pending.pop()
        if source in sources:
            continue
        sources.add(source)
        tokens, error = Lexer(str(source), process(read_source_file(source))).make_tokens()
        if error is None:
            error = Parser(tokens).parse().error
        if error:
            raise BuildError(error.as_string())

        for marker, directive, name in zip(tokens, tokens[1:], tokens[2:]):
            if marker.type != TT_AT or not directive.matches(TT_KEYWORD, "import") or name.type != TT_STRING:
                continue
            module_name = name.value
            if module_name in BUILTIN_MODULES:
                continue
            if module_name.startswith(("omi:", "omi/")):
                raise BuildError(f"Unknown standard library module '{module_name}' in '{source}'")
            if Path(module_name).anchor:
                raise BuildError(f"Local import '{module_name}' in '{source}' must use a relative path")
            module_file = find_local_module(module_name, source)
            if module_file is None:
                raise BuildError(f"Module '{module_name}' imported by '{source}' was not found")
            pending.append(project_path(module_file, root))
    return sources


def resource_files(path, root):
    path = project_path(path, root)
    if path.is_file():
        yield path
    elif path.is_dir() and not path.is_symlink():
        for child in path.iterdir():
            yield from resource_files(child, root)
    else:
        raise BuildError(f"Resource must be a file or a directory without a symbolic link: {path}")


def python_module_options(names, root):
    options = []
    for name in dict.fromkeys(names):
        parts = name.split(".")
        if not all(part.isidentifier() for part in parts):
            raise BuildError(f"Invalid Python module name: {name!r}")

        spec = PathFinder.find_spec(parts[0], [str(root), *sys.path]) or find_spec(parts[0])
        for end in range(2, len(parts) + 1):
            if spec is None or spec.submodule_search_locations is None:
                spec = None
                break
            spec = PathFinder.find_spec(".".join(parts[:end]), spec.submodule_search_locations)
        if spec is None:
            raise BuildError(f"Python module '{name}' was not found in the build environment")

        options.extend(["--hidden-import", name])
        if spec.submodule_search_locations is not None:
            options.extend(["--collect-all", name])
    return options


def build(entry, output, root, resources, python_modules, *, icon=None):
    if sys.platform not in ("linux", "win32"):
        raise BuildError("Building executables is supported on Linux and Windows")

    entry = Path(os.path.abspath(entry))
    root = Path(os.path.abspath(root)) if root else entry.parent
    if not root.is_dir():
        raise BuildError(f"Project root is not a directory: {root}")
    entry = project_path(entry, root)
    if entry.suffix not in FILE_FORMAT or not entry.is_file():
        raise BuildError(f"Expected an existing .omi entry point: {entry}")

    output = Path(os.path.abspath(output))
    if sys.platform == "win32" and output.suffix.lower() != ".exe":
        output = output.with_name(output.name + ".exe")
    if output.is_dir() or output.suffix.lower() in FILE_FORMAT:
        raise BuildError(f"Output must be an executable file path: {output}")

    icon = Path(icon).absolute() if icon is not None else Path(__file__).with_name("build.ico")
    icon_suffix = icon.suffix.lower()
    if icon_suffix not in (".ico", ".png") or not icon.is_file():
        raise BuildError(f"Expected an existing .ico or .png icon file: {icon}")
    if output.resolve() == icon.resolve():
        raise BuildError(f"Output would overwrite the icon file: {output}")

    files = collect_sources(entry, root)
    for resource in resources:
        files.update(resource_files(root / resource, root))
    if output.resolve() in {file.resolve() for file in files}:
        raise BuildError(f"Output would overwrite a project file: {output}")

    if find_spec("PyInstaller") is None:
        raise BuildError('PyInstaller is required. Install it with: pip install "omilang[build]"')
    module_options = python_module_options(python_modules, root)

    with TemporaryDirectory(prefix="omi-build-") as directory:
        staging = Path(directory)
        for file in sorted(files):
            target = staging / "project" / file.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, target)
        (staging / "entry.json").write_text(json.dumps(entry.relative_to(root).as_posix()), encoding="utf-8")

        icon_name = f"app-icon{icon_suffix}"
        shutil.copyfile(icon, staging / icon_name)
        icon_options = ["--icon", icon_name] if sys.platform == "win32" else ["--add-data", f"{icon_name}:."]

        launcher = Path(__file__).with_name("built_app.py")
        pyinstaller = (
            "import sys\n"
            "from PyInstaller.__main__ import run\n"
            "sys.path.append(sys.argv[1])\n"
            "run(sys.argv[2:])\n"
        )
        command = [
            sys.executable, "-c", pyinstaller, str(root), "--onefile", "--noupx", "--name", "omi-app",
            "--paths", str(launcher.resolve().parents[2]), "--paths", str(root),
            "--add-data", "project:project", "--add-data", "entry.json:.",
            *icon_options, *module_options, str(launcher),
        ]
        result = subprocess.run(command, cwd=staging, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, errors="replace")
        artifact = staging / "dist" / ("omi-app.exe" if sys.platform == "win32" else "omi-app")
        if result.returncode or not artifact.is_file():
            raise BuildError(f"PyInstaller did not produce an executable:\n{result.stdout.rstrip()}")

        output.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".omi-build-", dir=output.parent) as publish_dir:
            assembled = Path(publish_dir) / output.name
            shutil.copy2(artifact, assembled)
            assembled.replace(output)
    return output


def run_build(args):
    parser = argparse.ArgumentParser(prog="omi build", description="Build a standalone Omi executable",
                                     allow_abbrev=False)
    parser.add_argument("entry", type=Path, help="Omi entry point (.omi)")
    parser.add_argument("-o", "--output", required=True, type=Path, help="Output executable path")
    parser.add_argument("--icon", type=Path, metavar="PATH",
                        help="Use a custom .ico or .png icon (defaults to the Omi build icon)")
    parser.add_argument("--project-root", type=Path, help="Project root (defaults to the entry point's directory)")
    parser.add_argument("--add-data", action="append", default=[], type=Path, metavar="PATH",
                        help="Include a file or directory relative to the project root (repeatable)")
    parser.add_argument("--python-module", action="append", default=[], metavar="MODULE",
                        help="Include a dynamically imported Python module or package (repeatable)")
    options = parser.parse_args(args)

    try:
        output = build(options.entry, options.output, options.project_root, options.add_data, options.python_module,
                       icon=options.icon)
    except (BuildError, OSError, ValueError, RuntimeError) as error:
        print(f"omi build: {error}", file=sys.stderr)
        return 1
    print(output)
    return 0
