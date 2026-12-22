import json
from pathlib import Path
import sys

from src.run.run import run
from src.run.source import read_source_file


def main():
    bundle = Path(__file__).resolve().parent
    try:
        entry = json.loads((bundle / "entry.json").read_text(encoding="utf-8"))
        source = str(bundle / "project" / entry)
        script = read_source_file(source)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"Failed to load bundled Omi script: {error}", file=sys.stderr)
        return 1

    result, error, file_flags = run(source, script, script_args=sys.argv[1:], script_name=sys.argv[0])
    if error:
        print(error.as_string())
        return 1
    if file_flags.get("debug", False) and result:
        print(repr(result.elements[0]) if len(result.elements) == 1 else repr(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
