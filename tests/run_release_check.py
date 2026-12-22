import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
CLI = shutil.which("omi")
if CLI is None:
    raise SystemExit("Install Omi in the active environment before running this test.")

version = subprocess.check_output([CLI, "--version"], text=True).strip().removeprefix("Omi ")
checker = (
    [str(Path(sys.argv[1]).resolve())] if len(sys.argv) > 1
    else [CLI, "run", str(ROOT / "tools/release-check.omi"), "--"]
)

with TemporaryDirectory(prefix="omi release ") as workdir:
    directory = Path(workdir)
    manifest = directory / "package.json"
    artifacts = [
        directory / f"omilang-{version}-py3-none-any.whl",
        directory / f"omilang-{version}.tar.gz",
        directory / f"omilang-{version}.vsix",
    ]

    def run_check(expected_version=version, cli=CLI):
        result = subprocess.run(
            [*checker, expected_version, str(manifest), str(directory), "--cli", cli],
            cwd=directory, text=True, capture_output=True,
        )
        assert not result.stderr, result
        return result.returncode, json.loads(result.stdout)

    manifest.write_text(json.dumps({"version": version}), encoding="utf-8")
    for artifact in artifacts:
        artifact.write_bytes(b"fixture")

    code, report = run_check()
    assert code == 0 and report["ok"], report
    assert report["cli"]["actual"] == f"Omi {version}", report
    assert report["extension"]["actual"] == version, report
    assert report["artifacts"] == [
        {"file": artifact.name, "bytes": 7, "ok": True} for artifact in artifacts
    ], report

    other_version = "99.0.0" if version != "99.0.0" else "98.0.0"
    manifest.write_text(json.dumps({"version": other_version}), encoding="utf-8")
    artifacts[0].write_bytes(b"")
    artifacts[1].unlink()
    artifacts[1].mkdir()
    artifacts[2].unlink()
    code, report = run_check()
    assert code == 1 and not report["ok"], report
    assert report["cli"]["ok"] and not report["extension"]["ok"], report
    assert report["extension"]["actual"] == other_version, report
    assert [item["ok"] for item in report["artifacts"]] == [False, False, False], report
    assert [item["bytes"] for item in report["artifacts"]] == [0, None, None], report

    manifest.write_bytes(b"\xff")
    code, report = run_check(cli=str(directory / "missing-omi"))
    assert code == 1 and not report["ok"], report
    assert report["cli"]["error"] == "cli_unavailable", report
    assert report["extension"]["error"] == "extension_manifest_invalid", report

    code, report = run_check(expected_version=f"v{version}")
    assert code == 2 and report["error"] == "invalid_release_version", report

print("Omi release checker passed")
