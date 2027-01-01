"""Separate functionality probes, never included in the timed benchmark."""
import argparse
import json
import os
from pathlib import Path
from hashlib import sha256

import compare

NAMES = ("grid flex has localStorage sessionStorage indexedDB shadowDOM customElements "
         "dialog canvas webgl2 wasm worker modules history forms").split()


def fixture():
    return with_checks(Path(__file__).with_suffix(".js").read_bytes())


def with_checks(script):
    before = b"  const start = performance.now();"
    payload = b"state, geometry, scriptMs, domMs"
    if compare.PAGE.count(before) != 1 or compare.PAGE.count(payload) != 1:
        raise RuntimeError("Unexpected benchmark page")
    return compare.PAGE.replace(before, script + b"\n" + before).replace(payload, payload + b", checks")


def validate(result, names=NAMES):
    if not isinstance(result, dict) or set(result) != set(names) or not all(
            type(v) is bool for v in result.values()):
        raise ValueError("Incomplete compatibility checks")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--servo", type=Path, required=True)
    cli.add_argument("--luma", type=Path, required=True)
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if args.output.exists():
        cli.error("Choose a new output file")
    workload = fixture()
    report = {"fixture_sha256": sha256(workload).hexdigest(), "checks": {}, "binaries": {}}
    for key in ("luma", "chrome", "servo"):
        path = getattr(args, key).resolve(strict=True)
        report["binaries"][key] = sha256(path.read_bytes()).hexdigest()
        result = compare.run(key, path, workload=workload)
        checks = report["checks"][key] = validate(result["checks"])
        print(key, sum(checks.values()), "/", len(checks), [k for k, v in checks.items() if not v], flush=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
