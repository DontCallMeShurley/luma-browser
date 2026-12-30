"""Check the Chromium command inventory offline. Requires Python 3.9+."""

import argparse
from collections import Counter
import hashlib
from pathlib import Path
import re

DOC = Path(__file__).resolve().parents[1] / "docs" / "chromium-commands.md"
SOURCE = "https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h"
HEADER_SHA = "4fd20dc98bf54fbca185c7d81d923620be5e0a43800f98b187a0a0560ce6faa6"
ROWS_SHA = "693fb1dbeecaba9de635dacfbd31cb4a56fe8c72568ebb0b5a88a201e8b87148"
WORKFLOWS_SHA = "bf381825aec8efaa4e8bd13f45777b1b083b809636925745c1d71cee0d28ca35"
WORKFLOW_STATES = {"Route", "Partial", "Gap", "Review", "Service"}
PLATFORMS = ("Windows", "macOS", "Linux")
LINK = re.compile(r'\[(\d+)\]\(' + re.escape(SOURCE) + r'#L\1 "(IDC_\w+)"\)')
STATES = {"Mapped", "Partial", "Gap", "Review", "Platform", "External", "Internal", "Marker"}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def check_workflows(parser):
    doc = DOC.with_name("feature-coverage.md").read_text(encoding="utf-8")
    names = []
    counts = [Counter() for _ in PLATFORMS]
    for index, line in enumerate(doc.splitlines(), 1):
        if not line.startswith("| ") or line.startswith(("| --- |", "| Workflow |")):
            continue
        cells = [item.strip() for item in line.strip("|").split(" | ")]
        if len(cells) != 5 or not cells[0] or not cells[4] or not set(cells[1:4]) <= WORKFLOW_STATES:
            parser.error(f"Invalid workflow, evidence or status on feature-coverage.md line {index}")
        names.append(cells[0])
        for column, status in zip(counts, cells[1:4]):
            column[status] += 1
    if len(set(names)) != len(names) or digest("".join(name + "\n" for name in names)) != WORKFLOWS_SHA:
        parser.error("Workflow name, order or count changed. Review the workflow baseline.")
    print(f"Verified {len(names)} desktop workflows.")
    for platform, column in zip(PLATFORMS, counts):
        print(platform, " ".join(f"{state}={column[state]}" for state in sorted(WORKFLOW_STATES)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", type=Path, help="Optional local chrome_command_ids.h")
    args = parser.parse_args()
    doc = DOC.read_text(encoding="utf-8")
    refs = set(re.findall(r"^\[([\w-]+)\]: \S+", doc, re.M))
    rows = []
    for index, line in enumerate(doc.splitlines(), 1):
        if not line.startswith("| ["):
            continue
        cells = line.strip("|").split(" | ")
        if len(cells) != 6:
            parser.error(f"Expected six cells on Markdown line {index}")
        source, label, windows, mac, linux, note = map(str.strip, cells)
        link = LINK.fullmatch(source)
        states = {windows, mac, linux}
        if not link or not label or not states <= STATES:
            parser.error(f"Invalid reference, label or status on Markdown line {index}")
        used = set(re.findall(r"\[[^\]]+\]\[([\w-]+)\]", note))
        if used - refs or (states & {"Mapped", "Partial"} and not used):
            parser.error(f"Missing evidence on Markdown line {index}")
        rows.append((int(link[1]), link[2]))

    identity = "".join(f"{number} {name}\n" for number, name in rows)
    if len(rows) != 448 or digest(identity) != ROWS_SHA:
        parser.error("Definition count, order, identifier or line differs from the baseline")
    if args.header:
        header = args.header.read_text(encoding="utf-8")
        expected = [(i, m[1]) for i, line in enumerate(header.splitlines(), 1)
                    if (m := re.match(r"^#define\s+(IDC_\w+)\b", line))]
        if expected != rows or digest(header) != HEADER_SHA:
            parser.error("Header differs from Chromium 159.0.8154.113")
    print(f"Verified {len(rows)} command definitions and their inventory rows.")
    check_workflows(parser)


if __name__ == "__main__":
    main()
