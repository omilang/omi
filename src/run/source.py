from codecs import BOM_UTF8
import os

from src.var.constant import SOURCE_FILE_ENCODINGS
from src.var.keyword import FILE_FORMAT


def read_source_file(path):
    source, _ = read_source_file_with_encoding(path)
    return source.replace("\r\n", "\n").replace("\r", "\n")


def read_source_file_with_encoding(path):
    last_decode_error = None
    with open(path, "rb") as handle:
        contents = handle.read()

    for encoding in SOURCE_FILE_ENCODINGS:
        if encoding == "utf-8-sig" and not contents.startswith(BOM_UTF8):
            continue
        try:
            return contents.decode(encoding), encoding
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
