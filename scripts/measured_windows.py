"""Promote a tested Windows package only from this repository's performance workflow."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib


def run(*args):
    return subprocess.check_output(args, text=True, encoding="utf-8").strip()


def check_source(version, machine, parent, changes, run_info, repo):
    allowed = {"README.md", "docs/guide.md", "docs/benchmarks.md", "docs/feature-coverage.md",
               "docs/chromium-commands.md", "scripts/check-benchmarks.py", f".github/releases/v{version}.md",
               f"bench/windows-{version}.json"}
    if changes - allowed or machine["revision"] != parent or machine["luma"] != version:
        raise ValueError("Release source changed after measurement")
    if (run_info["head_sha"] != parent or run_info["conclusion"] != "success"
            or run_info["path"] != ".github/workflows/performance.yml"
            or run_info["event"] != "push" or run_info["head_repository"]["full_name"] != repo
            or str(run_info["id"]) != str(machine["run"])):
        raise ValueError("Expected the successful performance run on the previous commit")


def promote(source, target, digest):
    if source.is_symlink() or not source.is_file():
        raise ValueError("Missing regular Windows binary")
    if hashlib.sha256(source.read_bytes()).hexdigest() != digest.lower():
        raise ValueError("Windows package differs from the benchmarked executable")
    shutil.copyfile(source, target)


def main():
    version = tomllib.loads(Path("Cargo.toml").read_text(encoding="utf-8"))["package"]["version"]
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        return
    report = Path(f"bench/windows-{version}.json")
    changes = set(run("git", "diff", "--name-only", "HEAD^", "HEAD").splitlines())
    if report.as_posix() not in changes:
        return
    machine = json.loads(report.read_text(encoding="utf-8"))["machine"]
    run_id = str(machine["run"])
    if not re.fullmatch(r"[0-9]+", run_id):
        raise ValueError("Invalid performance run")
    repo = "DontCallMeShurley/luma-browser"
    info = json.loads(run("gh", "api", f"repos/{repo}/actions/runs/{run_id}"))
    check_source(version, machine, run("git", "rev-parse", "HEAD^"), changes, info, repo)
    with tempfile.TemporaryDirectory() as folder:
        run("gh", "run", "download", run_id, "--repo", repo, "--name", "measured-windows", "--dir", folder)
        promote(Path(folder) / "Luma.exe", Path("dist/Luma.exe"), machine["binary_sha256"])
    print("Verified the benchmarked EXE against its source revision and report")


if __name__ == "__main__":
    main()
