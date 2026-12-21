import os

from src.var.constant import SOURCE_FILE_ENCODINGS
from src.var.keyword import FILE_FORMAT


def read_source_file(path):
    last_decode_error = None

    for encoding in SOURCE_FILE_ENCODINGS:
        try:
            with open(path, "r", encoding=encoding) as f:
                return f.read()
        except UnicodeDecodeError as exc:
            last_decode_error = exc

    raise UnicodeError(
        f"Could not decode '{path}'. Save the file as UTF-8 or UTF-8 with BOM."
    ) from last_decode_error


def find_local_module(module_path, importing_file):
    if importing_file and importing_file != "<stdin>":
        base_dir = os.path.dirname(os.path.abspath(importing_file))
    else:
        base_dir = os.getcwd()

    for extension in FILE_FORMAT:
        candidate = os.path.join(base_dir, module_path + extension)
        if os.path.isfile(candidate):
            return candidate
    return None
