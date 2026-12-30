"""Check the Chromium command inventory offline. Requires Python 3.9+."""

import argparse
import hashlib
from pathlib import Path
import re

DOC = Path(__file__).resolve().parents[1] / "docs" / "chromium-commands.md"
SOURCE = "https://github.com/chromium/chromium/blob/159.0.8154.113/chrome/app/chrome_command_ids.h"
HEADER_SHA = "4fd20dc98bf54fbca185c7d81d923620be5e0a43800f98b187a0a0560ce6faa6"
ROWS_SHA = "693fb1dbeecaba9de635dacfbd31cb4a56fe8c72568ebb0b5a88a201e8b87148"
LINK = re.compile(r'\[(\d+)\]\(' + re.escape(SOURCE) + r'#L\1 "(IDC_\w+)"\)')
STATES = {"Mapped", "Partial", "Gap", "Review", "Platform", "External", "Internal", "Marker"}


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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


if __name__ == "__main__":
    main()
