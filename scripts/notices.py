"""Write the Rust dependency notices included in each WebKit package."""
import json
from pathlib import Path
import subprocess
import sys

targets = sys.argv[2:] or [next(s[6:] for s in subprocess.check_output(
    ["rustc", "-vV"], text=True
).splitlines() if s.startswith("host: "))]
packages = {}
for target in targets:
    metadata = json.loads(subprocess.check_output([
        "cargo", "metadata", "--locked", "--format-version", "1",
        "--offline", "--filter-platform", target,
    ]))
    packages.update((crate["id"], crate) for crate in metadata["packages"])
notices = {}
for crate in sorted(packages.values(), key=lambda p: (p["name"], p["version"])):
    if not crate["source"]:
        continue
    folder = Path(crate["manifest_path"]).parent
    files = [file for file in sorted(folder.iterdir()) if file.is_file() and
             file.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE", "COPYRIGHT"))]
    if not files:
        raise RuntimeError("Missing notices for " + crate["name"])
    for file in files:
        key = file.read_text(encoding="utf-8").strip()
        notices.setdefault(key, []).append(crate["name"] + " " + crate["version"])
with Path(sys.argv[1]).open("w", encoding="utf-8") as output:
    for text, names in notices.items():
        print(", ".join(names), text, "", sep="\n\n", file=output)
