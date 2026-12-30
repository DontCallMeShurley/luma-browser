"""Offline checks of the local page-sharing preview and QR renderer."""
import argparse
import json
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import ROOT, shell
from downloads import commands, deliver
from memory_settings import library
from page_history import CONTROLS, OTHER, TAB


CLEAN = "https://qr.invalid:8443/a%3Fb%23c&copy;"
RAW = CLEAN + "?secret=private-query#private-fragment"
ACTIVE = dict(TAB, title='<b data-probe="1">A & B</b>', url=RAW)
STATE = dict(CONTROLS, kind="state", tabs=[ACTIVE, OTHER])

# An asymmetric synthetic matrix catches mirroring, transposition and inverted
# colors. The native encoder is outside the scope of this shell test.
SIZE = 29
BITS = "".join("1" if (7*x + y*y + 3*y) % 11 < 5 else "0" for y in range(SIZE) for x in range(SIZE))

MOCK = """() => {
  window.copies = [];
  Object.defineProperty(navigator, "clipboard", {value:undefined});
  Object.defineProperty(navigator, "share", {value:undefined});
  Object.defineProperty(document, "execCommand", {value:command => {
    if (command !== "copy") throw Error("Unsupported clipboard operation");
    const field = document.activeElement;
    copies.push(field.value.slice(field.selectionStart, field.selectionEnd));
    return true;
  }});
}"""

PIXELS = """(canvas, {bits, size}) => {
  const width = canvas.width, scale = width / (size + 8);
  if (canvas.height !== width || !Number.isInteger(scale) || scale < 1) return false;
  const image = canvas.getContext("2d").getImageData(0, 0, width, width).data;
  for (let y = 0; y < width; y++) for (let x = 0; x < width; x++) {
    const row = Math.floor(y/scale) - 4, col = Math.floor(x/scale) - 4;
    const inside = row >= 0 && col >= 0 && row < size && col < size;
    const expected = inside && bits[row*size + col] === "1" ? 0 : 255;
    const i = 4*(y*width + x);
    if (image[i] !== expected || image[i+1] !== expected || image[i+2] !== expected ||
        image[i+3] !== 255) throw Error("Incorrect module at " + row + "," + col);
  }
  return true;
}"""


def fits(locator):
    assert locator.evaluate("""el => {
      const panel = el.closest("#panel"), p = panel.getBoundingClientRect(), r = el.getBoundingClientRect();
      const hit = document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
      return r.width && r.height && el.contains(hit) && p.left >= 0 && p.right <= innerWidth &&
        p.top >= 0 && p.bottom <= innerHeight && panel.scrollWidth <= panel.clientWidth + 1 &&
        r.left >= p.left && r.right <= p.right && r.top >= p.top && r.bottom <= p.bottom &&
        (el.tagName !== "CANVAS" || r.width === r.height);
    }"""), f"Clipped or obstructed {locator}"


def exercise(page):
    find, press = page.locator, page.keyboard.press
    site, menu, addr = find("#site"), find("#menu"), find("#address")
    entry = find('#panel [data-action="sharePage"]')
    dialog, address, create = find("#sharePage"), find("#shareAddress"), find("#createQr")
    qr, status, copy = find("#pageQr"), find("#shareStatus"), find("#copyShare")
    raw_copy = find('#panel [data-action="copy"]')
    requests = set()

    def quiet():
        assert not commands(page)
        assert not page.evaluate("copies.length")

    def preview(origin, cleaned=CLEAN, trimmed=True):
        origin.click()
        expect(entry).to_be_enabled()
        entry.press("Enter")
        expect(dialog).to_have_role("dialog")
        expect(address).to_be_focused()
        expect(address).not_to_be_editable()
        expect(address).to_have_attribute("dir", "ltr")
        expect(address).to_have_value(cleaned)
        assert find("#shareTrimmed").is_visible() == trimmed
        assert "private-" not in dialog.inner_html()
        assert not dialog.locator("[data-go], [data-probe], [href], [src], script, iframe").count()
        expect(qr).to_have_count(0)
        fits(address)
        quiet()

    def submit():
        create.press("Enter")
        packet, = commands(page)
        number = packet["request"]
        assert type(number) is int and 0 < number < 2**53 and number not in requests
        requests.add(number)
        assert packet == dict(cmd="pageQr", id=ACTIVE["id"], url=RAW, request=number)
        expect(create).to_be_disabled()
        expect(qr).to_have_count(0)
        return dict(kind="pageQr", request=number, id=ACTIVE["id"], address=CLEAN, size=SIZE, bits=BITS)

    def rendered():
        expect(qr).to_have_role("img")
        expect(qr).to_be_focused()
        assert qr.evaluate(PIXELS, dict(size=SIZE, bits=BITS))
        fits(qr)
        quiet()

    page.evaluate(MOCK)
    deliver(page, library(1), STATE)
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")

    # Copy the actual page, never an unfinished address draft. The preview's
    # separate Copy button shares only the exact cleaned address shown.
    draft = "unfinished search & <draft>"
    addr.fill(draft)
    site.click()
    quiet()
    raw_copy.click()
    assert page.evaluate("copies.splice(0)") == [RAW]
    expect(addr).to_have_value(draft)
    preview(site)
    copy.click()
    assert page.evaluate("copies.splice(0)") == [CLEAN]
    expect(address).to_have_value(CLEAN)
    press("Escape")
    quiet()

    preview(menu)
    old = submit()
    press("Escape")
    expect(menu).to_be_focused()
    preview(site)
    request = submit()
    create.evaluate("button => button.click()")
    for stale in (old, dict(request, id=OTHER["id"]), dict(request, request=str(request["request"]))):
        deliver(page, stale)
        expect(qr).to_have_count(0)
        expect(create).to_be_disabled()
    deliver(page, request)
    rendered()
    press("Escape")
    expect(site).to_be_focused()

    # Exact IDs alone do not authorize another address or a malformed grid.
    preview(site)
    for bad in (dict(address=RAW), dict(address=OTHER["url"]), dict(bits=BITS[:-1]),
                dict(bits="2" + BITS[1:]), dict(size=22, bits="0"*484), dict(size=str(SIZE)),
                dict(size=93, bits="1"*(93*93)), dict(error="unavailable")):
        request = submit()
        reply = dict(request, **bad)
        if "error" in bad:
            reply = {key: reply[key] for key in ("kind", "id", "request", "error")}
        deliver(page, reply)
        expect(qr).to_have_count(0)
        expect(status).to_have_role("alert")
        expect(status).to_have_text("QR code unavailable for this address.")
        expect(create).to_be_enabled()
        expect(create).to_be_focused()
    deliver(page, submit())
    rendered()
    press("Escape")

    # Detached controls must not copy or encode either the old or the new URL.
    preview(site)
    detached = dialog.element_handle()
    deliver(page, dict(STATE, tabs=[dict(ACTIVE, url=OTHER["url"]), OTHER]))
    expect(dialog).to_have_count(0)
    detached.evaluate("""el => {
      el.querySelector("#createQr").click();
      el.querySelector("#copyShare").click();
    }""")
    quiet()

    # Even a query-only navigation invalidates a pending response. A title
    # update or an unrelated background load may leave the preview open.
    for change in (dict(CONTROLS, kind="selection", active=OTHER["id"]),
                   dict(CONTROLS, kind="tabUpdated", index=0, revision=2, tab=dict(ACTIVE, busy=True)),
                   dict(STATE, tabs=[dict(ACTIVE, url=CLEAN+"?changed"), OTHER]),
                   dict(kind="dismiss")):
        deliver(page, STATE)
        preview(menu)
        request = submit()
        deliver(page, dict(STATE, tabs=[dict(ACTIVE, title="Renamed"), dict(OTHER, busy=True)]))
        expect(dialog).to_be_visible()
        deliver(page, change, request)
        expect(dialog).to_have_count(0)
        expect(qr).to_have_count(0)
        quiet()

    for tab in (dict(ACTIVE, busy=True), dict(ACTIVE, url="file:///blocked"),
                dict(ACTIVE, url="https://user:secret@qr.invalid/")):
        deliver(page, dict(STATE, tabs=[tab, OTHER]))
        for origin in (site, menu):
            origin.click()
            expect(entry).to_be_disabled()
            if origin == site:
                expect(raw_copy).to_be_disabled()
            press("Escape")
        quiet()
    deliver(page, dict(STATE, home=True, tabs=[dict(ACTIVE, url=""), OTHER]))
    menu.click()
    expect(entry).to_have_count(0)
    press("Escape")

    # Independent limits apply before and after removing the query and fragment.
    plain = "http://qr.invalid/"
    for url, cleaned, allowed in (
        (plain.ljust(512, "x"), plain.ljust(512, "x"), True),
        (plain.ljust(513, "x"), plain.ljust(513, "x"), False),
        ((plain + "?").ljust(8192, "x"), plain, True),
        ((plain + "?").ljust(8193, "x"), plain, False),
        ("HTTP://QR.INVALID:80#private-fragment", plain, True),
    ):
        deliver(page, dict(STATE, tabs=[dict(ACTIVE, url=url), OTHER]))
        preview(site, cleaned, trimmed=url != cleaned)
        assert create.is_enabled() == allowed
        if not allowed:
            expect(status).to_have_role("alert")
            create.evaluate("button => button.click()")
            quiet()
        expect(copy).to_be_enabled()
        press("Escape")

    page.set_viewport_size(dict(width=480, height=320))
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    for lang in ("es", "ru"):
        labels = json.loads((ROOT / "locales" / (lang + ".json")).read_text("utf-8"))
        deliver(page, dict(kind="locale", locale=lang, labels=labels), STATE)
        preview(menu)
        expect(dialog).to_have_accessible_name(labels["Share page"])
        expect(create).to_have_accessible_name(labels["Create QR code"])
        for key in ("Tab", "Shift+Tab"):
            for _ in range(5):
                press(key)
                assert dialog.evaluate("el => el.contains(document.activeElement)")
        quiet()
        deliver(page, submit())
        rendered()
        press("Escape")
        expect(menu).to_be_focused()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--browser", choices=("chromium", "webkit"))
    args = cli.parse_args()
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            if args.browser and args.browser != engine.name:
                continue
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    with offline(browser, document(html, host), host) as page:
                        exercise(page)
                    print(engine.name, host, "share page PASS", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
