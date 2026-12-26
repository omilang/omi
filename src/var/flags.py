debug = False
disabled_features = set()
eval_enabled = False
no_colors = False
repl_output_emitted = False
repl_output_ended_with_newline = True

use_json = False
use_fix = False
use_failfast = False
use_level = None
use_rules = None
use_config = None
use_save = None

VALID_DIRECTIVES = {
    "debug",
    "eval",
    "json",
    "fix",
    "failfast",
    "level",
    "rules",
    "config",
    "save",
}

DISABLABLE_FEATURES = frozenset({"types", "async", "lint", "echo"})
