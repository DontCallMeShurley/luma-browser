"""Windows comparison with eight real pages. Require verified foreground visibility."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from statistics import median
import json
import os

import memory
from servo_compare import plan


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--servo", type=Path, required=True)
    cli.add_argument("--luma", type=Path, required=True)
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--check", action="store_true", help="Validate the workload without publishing medians")
    args = cli.parse_args()
    if args.output.exists() or not memory.windows_memory.reader():
        cli.error("Choose a new output file and enable Windows private working set counters")
    paths = {key: getattr(args, key).resolve(strict=True) for key in ("luma", "servo", "chrome")}
    def hashes():
        return {k: sha256(v.read_bytes()).hexdigest() for k, v in paths.items()}
    report = dict(workload_sha256=sha256(memory.PAGE.encode()).hexdigest(), binaries=hashes(),
                  method="Three process-tree samples at 0.5, 1 and 1.5 seconds per stage. One warm-up per "
                         "browser. Timed from first tab release to verified eighth layout. No page-clock probes. "
                         "Only WebView2 unloads background tabs and restores the first page after measurement. "
                         "Compare one and eight tabs only. Servo and WebView2 follow page titles, Chrome opens links.",
                  warmup=[], samples=[], medians={})
    for i, order in enumerate([("servo", "luma", "chrome"), *([] if args.check else plan(6))]):
        for name in order:
            row = memory.run(name, paths[name], page_clocks=False)
            values = memory.stage_medians(row, "private_working_set_bytes")
            metrics = {f"{stage}_mib": round(values[stage] / 2**20, 2) for stage in ("one", "eight")}
            row.update(metrics)
            report["samples" if i else "warmup"].append(dict(browser=name, round=i, **row))
            print(i or "warmup", name, metrics, round(row["one_to_eight_ms"], 2), flush=True)
    if hashes() != report["binaries"]:
        raise ValueError("Binary changed during the run")
    if not args.check:
        for name in paths:
            group = [s for s in report["samples"] if s["browser"] == name]
            report["medians"][name] = {k: median(s[k] for s in group)
                                       for k in ("one_mib", "eight_mib", "one_to_eight_ms")}
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
