import argparse
import os
import sys
import platform
import re
import subprocess
from src.values.convert import python_to_omi
from src.values.types.dict import Dict
from src.values.types.number import Number
from src.values.types.string import String
from src.values.types.list import List
from src.values.types.module import Module
from src.values.function.stdlib import StdlibFunction
from src.run.runtime import RTResult
from src.main.symboltable import SymbolTable
from src.error.message.rt import RTError


_script_name = None
_script_args = []


def set_script_args(script_name, args):
    global _script_name, _script_args
    _script_name = script_name
    _script_args = list(args or [])


class SystemBuiltInFunction(StdlibFunction):
    def __init__(self, name):
        super().__init__(name)
        self.is_async = name not in ("parse_args", "stdout", "stderr", "exit")

    def copy(self):
        copy = SystemBuiltInFunction(self.name)
        copy.set_context(self.context)
        copy.set_pos(self.pos_start, self.pos_end)
        return copy

    def __repr__(self):
        return f"<built-in function system.{self.name}>"

    def _error(self, exec_ctx, message):
        return RTResult().failure(RTError(self.pos_start, self.pos_end, message, exec_ctx))

    def execute_exec(self, exec_ctx):
        cmd = exec_ctx.symbol_table.get("command")
        use_shell = isinstance(cmd, String)
        if use_shell:
            command = cmd.value
        elif isinstance(cmd, List) and cmd.elements and all(isinstance(arg, String) for arg in cmd.elements):
            command = [arg.value for arg in cmd.elements]
        else:
            return self._error(exec_ctx, "Command must be a string or a non-empty array of strings")

        encoding = "oem" if use_shell and os.name == "nt" else None
        try:
            result = subprocess.run(
                command, shell=use_shell, capture_output=True, text=True, encoding=encoding
            )
        except (OSError, ValueError) as error:
            return self._error(exec_ctx, f"Failed to execute command: {error}")

        if use_shell:
            output = result.stdout if result.returncode == 0 else result.stderr
            return RTResult().success(String(output.rstrip("\n")))
        return RTResult().success(python_to_omi({
            "stdout": result.stdout,
            "stderr": result.stderr,
            "code": result.returncode,
        }))
    execute_exec.arg_names = ["command"]

    def execute_parse_args(self, exec_ctx):
        description = exec_ctx.symbol_table.get("description")
        if not isinstance(description, String):
            return self._error(exec_ctx, "Description must be a string")

        parser = argparse.ArgumentParser(
            prog=os.path.basename(_script_name) if _script_name else "omi",
            description=description.value,
            allow_abbrev=False,
        )
        for group, pattern, settings in (
            ("positionals", r"[A-Za-z][A-Za-z0-9_-]*", {}),
            ("options", r"--[A-Za-z][A-Za-z0-9-]*", {}),
            ("flags", r"--[A-Za-z][A-Za-z0-9-]*", {"action": "store_true"}),
        ):
            declarations = exec_ctx.symbol_table.get(group)
            if not isinstance(declarations, Dict):
                return self._error(exec_ctx, f"{group} must be a dictionary of names and descriptions")
            for name, help_text in declarations.entries.items():
                if not re.fullmatch(pattern, name) or not isinstance(help_text, String):
                    return self._error(exec_ctx, f"Invalid argument declaration in {group}: {name!r}")

                kwargs = dict(settings)
                if group != "positionals":
                    kwargs["dest"] = name
                if group == "options":
                    kwargs["metavar"] = name[2:].upper()
                try:
                    parser.add_argument(name, help=help_text.value.replace("%", "%%"), **kwargs)
                except argparse.ArgumentError as error:
                    return self._error(exec_ctx, str(error))

        return RTResult().success(python_to_omi(vars(parser.parse_args(_script_args))))
    execute_parse_args.arg_names = []
    execute_parse_args.opt_names = ["positionals", "options", "flags", "description"]
    execute_parse_args.opt_defaults_factory = lambda: [Dict({}), Dict({}), Dict({}), String("")]

    def _write(self, exec_ctx, stream):
        value = exec_ctx.symbol_table.get("value")
        suffix = exec_ctx.symbol_table.get("suffix")
        if not isinstance(suffix, String):
            return self._error(exec_ctx, "Suffix must be a string")
        try:
            print(str(value), end=suffix.value, file=stream, flush=True)
        except (OSError, UnicodeError) as error:
            return self._error(exec_ctx, f"Failed to write output: {error}")
        return RTResult().success(Number.null)

    def execute_stdout(self, exec_ctx):
        return self._write(exec_ctx, sys.stdout)
    execute_stdout.arg_names = ["value"]
    execute_stdout.opt_names = ["suffix"]
    execute_stdout.opt_defaults_factory = lambda: [String("\n")]

    def execute_stderr(self, exec_ctx):
        return self._write(exec_ctx, sys.stderr)
    execute_stderr.arg_names = ["value"]
    execute_stderr.opt_names = ["suffix"]
    execute_stderr.opt_defaults_factory = lambda: [String("\n")]

    def execute_env(self, exec_ctx):
        name = exec_ctx.symbol_table.get("name")
        if not isinstance(name, String):
            return RTResult().failure(RTError(
                self.pos_start, self.pos_end,
                "Argument must be a string",
                exec_ctx
            ))
        value = os.environ.get(name.value, "")
        return RTResult().success(String(value))
    execute_env.arg_names = ["name"]

    def execute_set_env(self, exec_ctx):
        name = exec_ctx.symbol_table.get("name")
        value = exec_ctx.symbol_table.get("value")
        if not isinstance(name, String):
            return RTResult().failure(RTError(
                self.pos_start, self.pos_end,
                "First argument must be a string",
                exec_ctx
            ))
        if not isinstance(value, String):
            return RTResult().failure(RTError(
                self.pos_start, self.pos_end,
                "Second argument must be a string",
                exec_ctx
            ))
        os.environ[name.value] = value.value
        return RTResult().success(Number.null)
    execute_set_env.arg_names = ["name", "value"]

    def execute_exit(self, exec_ctx):
        code = exec_ctx.symbol_table.get("code")
        if not isinstance(code, Number):
            return self._error(exec_ctx, "Exit code must be a number")
        try:
            status = int(code.value)
        except (ValueError, OverflowError):
            return self._error(exec_ctx, "Exit code must be finite")
        sys.exit(status)
    execute_exit.arg_names = []
    execute_exit.opt_names = ["code"]
    execute_exit.opt_defaults_factory = lambda: [Number(0)]

    def execute_cwd(self, exec_ctx):
        return RTResult().success(String(os.getcwd()))
    execute_cwd.arg_names = []

    def execute_args(self, exec_ctx):
        return RTResult().success(List([String(arg) for arg in _script_args]))
    execute_args.arg_names = []

    def execute_argv(self, exec_ctx):
        values = []
        if _script_name is not None:
            values.append(_script_name)
        values.extend(_script_args)
        return RTResult().success(List([String(arg) for arg in values]))
    execute_argv.arg_names = []


def create_system_module():
    symbol_table = SymbolTable()

    funcs = ["exec", "env", "set_env", "exit", "cwd", "args", "argv", "parse_args", "stdout", "stderr"]
    for name in funcs:
        symbol_table.set(name, SystemBuiltInFunction(name))

    symbol_table.set("platform", String(platform.system()))
    
    try:
        username = os.getlogin()
    except OSError:
        username = os.environ.get("USERNAME", os.environ.get("USER", "unknown"))
    symbol_table.set("username", String(username))

    return Module("system", symbol_table)
