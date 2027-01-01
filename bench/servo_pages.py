"""Check offline layout on public HTML, without executing site scripts or loading external resources."""
from argparse import ArgumentParser
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
import json
import os
from pathlib import Path
from urllib.request import urlopen

import compare
import servo_compat

# Each case needs a matching visible heading and minimum paragraph/link counts.
CASES = {
    "iana": ("https://www.iana.org/help/example-domains", "Example Domains", 2, 4),
    "rust": ("https://doc.rust-lang.org/book/ch01-01-installation.html", "Installation", 8, 5),
    "grid": ("https://www.w3.org/TR/css-grid-1/", "CSS Grid Layout Module Level 1", 100, 100),
}


class ReadingCopy(HTMLParser):
    """Preserve document structure for layout, never scripts, URLs or interactive content."""
    tags = set(("main article aside nav header footer section div span p pre code b i strong em small mark "
                "ul ol li dl dt dd a table thead tbody tfoot tr td th caption blockquote figcaption figure "
                "h1 h2 h3 h4 h5 h6 kbd sub sup cite br hr abbr var dfn samp time label details summary").split())
    attrs = {"colspan", "rowspan", "dir", "lang", "open"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.skip = None

    def handle_starttag(self, tag, attrs):
        if self.skip:
            return
        if tag in {"script", "style", "title", "template", "noscript", "iframe", "svg"}:
            self.skip = tag
        elif tag in self.tags:
            safe = "".join(f' {k}="{escape(v or "")}"' for k, v in attrs if k in self.attrs)
            self.parts.append(f"<{tag}{safe}>")

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip = None
        elif tag in self.tags:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(escape(data))


def fixture(inputs):
    cases = {}
    for name, (_, heading, paragraphs, anchors) in CASES.items():
        parser = ReadingCopy()
        parser.feed(inputs[name].decode("utf-8"))
        parser.close()
        cases[name] = [heading, paragraphs, anchors, "".join(parser.parts)]
    data = json.dumps(cases, ensure_ascii=True).replace("<", r"\u003c")
    script = """
const checks = {};
const container = document.createElement("article");
container.style.cssText = "width:800px;position:absolute;top:100px";
const root = container.attachShadow({mode:"open"});
document.body.append(container);
for (const [key, [title, paragraphs, anchors, markup]] of Object.entries(CASES_JSON)) {
  root.innerHTML = markup;
  const ps = [...root.querySelectorAll("p")];
  const links = root.querySelectorAll("a");
  const visible = el => el && el.offsetWidth > 0 && el.offsetHeight > 0;
  const heading = [...root.querySelectorAll("h1,h2")].find(el =>
    el.textContent.trim().includes(title) && visible(el));
  checks[key] = !!heading && ps.length >= paragraphs && links.length >= anchors &&
    ps.filter(visible).length >= paragraphs && container.offsetHeight > heading.offsetHeight;
}
container.remove();
""".replace("CASES_JSON", data)
    return servo_compat.with_checks(script.encode("ascii"))


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--luma", type=Path, required=True)
    cli.add_argument("--servo", type=Path, required=True)
    chrome = Path(os.environ.get("ProgramFiles", "")) / "Google/Chrome/Application/chrome.exe"
    cli.add_argument("--chrome", type=Path, default=chrome)
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    if args.output.exists():
        cli.error("Choose a new output file")
    report = {"pages": {}, "checks": {}, "binaries": {},
              "method": "Same HTML structure offline. No site CSS, scripts or external resources. "
                        "Check heading layout, visible paragraphs and anchor counts in a shadow root."}
    inputs = {}
    for name, (url, *_) in CASES.items():
        with urlopen(url, timeout=20) as response:
            data = response.read(2_000_001)
            if len(data) > 2_000_000 or response.url != url or response.status != 200:
                raise ValueError("Unexpected page response")
            inputs[name] = data
            report["pages"][name] = dict(url=url, sha256=sha256(data).hexdigest())
    page = fixture(inputs)
    report["fixture_sha256"] = sha256(page).hexdigest()
    for name in ("luma", "chrome", "servo"):
        exe = getattr(args, name).resolve(strict=True)
        report["binaries"][name] = sha256(exe.read_bytes()).hexdigest()
        result = compare.run(name, exe, workload=page)
        checks = servo_compat.validate(result["checks"], CASES)
        report["checks"][name] = checks
        print(name, checks, flush=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
