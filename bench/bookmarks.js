async () => {
  // This code runs after the unmodified Luma shell has loaded.
  const get = id => document.getElementById(id);
  const wrap = get("barlinks"), panel = get("panel"), input = get("address");
  const assert = (ok, explanation) => {
    if (!ok) throw Error("QA: " + explanation);
  };
  const equal = (actual, expected, explanation) => {
    assert(JSON.stringify(actual) === JSON.stringify(expected), explanation);
  };
  const bookmarks = Array.from({ length: 1000 }, (_, index) => {
    const n = String(index).padStart(4, "0");
    return { title: "Bookmark " + n, url: "https://site-" + n + ".invalid/page", time: index };
  });
  const libraryMessage = stars => ({
    kind: "library",
    data: { stars, pins: [], history: [], show_bar: true, show_pins: true, theme: "system",
            engine: "Google", locale: "en", site_zoom: {}, startup: "new", save_passwords: false }
  });
  const targets = container => Array.from(container.querySelectorAll("[data-go]"), el => el.dataset.go);
  const inspect = () => {
    const buttons = Array.from(wrap.querySelectorAll("[data-go]")).filter(b => b.offsetWidth > 0);
    const edge = wrap.getBoundingClientRect().right;
    assert(wrap.clientWidth > 0 && get("overflow").offsetWidth > 0, "bar or overflow absent");
    assert(buttons.length > 0 && buttons.length < bookmarks.length, "incorrect visible count");
    assert(buttons.every(b => b.getBoundingClientRect().right <= edge + 0.5), "clipped bookmark");
    equal(buttons.map(b => b.dataset.go), bookmarks.slice(0, buttons.length).map(b => b.url), "visible order");
    return buttons.length;
  };
  const flush = () => {
    void wrap.scrollWidth;
    void get("bookmarkbar").offsetHeight;
  };
  await document.fonts.ready;
  await new Promise(requestAnimationFrame);
  flush();
  const message = libraryMessage(bookmarks);
  const start = performance.now();
  receive(message);
  flush();
  const render_ms = performance.now() - start;
  const visible = [inspect()];
  const resize_ms = [];
  // The matching start listener is registered before the app script loads.
  window.addEventListener("resize", () => {
    flush();
    resize_ms.push(performance.now() - window.qaResizeStart);
    window.qa.lastWidth = innerWidth;
  });
  function type(text) {
    input.value = text;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    void panel.offsetHeight;
  }
  window.qa = {
    lastWidth: innerWidth,
    checkResize() {
      visible.push(inspect());
    },
    finish() {
      assert(resize_ms.length === 4, "did not observe exactly four resize events");
      assert(visible[1] < visible[2] && visible[0] === visible[4], "resize did not restore visible links");
      const sequence = Array.from("Bookmark", (_, i) => "Bookmark".slice(0, i + 1));
      input.focus();
      const t = performance.now();
      for (const value of sequence) type(value);
      const suggestions_ms = performance.now() - t;
      // Validate the actual UI outside the timed regions. No network requests are allowed.
      equal(targets(panel), ["Bookmark", ...bookmarks.slice(0, 6).map(b => b.url)], "first six suggestions");
      type("BOOKMARK 0999");
      equal(targets(panel), ["BOOKMARK 0999", bookmarks[999].url], "late case-insensitive match");
      type("missing result");
      equal(targets(panel), ["missing result"], "suggestions for a miss");
      type("");
      assert(panel.hidden, "suggestions remained open");
      get("overflow").click();
      const more = get("moreFolder");
      for (let i = 0; more && !more.hidden && i < bookmarks.length; i += 80) more.click();
      equal(targets(panel), bookmarks.slice(visible[4]).map(b => b.url), "overflow is incomplete or reordered");
      hide();
      const mixed = [
        { ...bookmarks[0], folders: ["Alpha"] },
        { ...bookmarks[1], group: "other" },
        bookmarks[2],
        { ...bookmarks[3], folders: ["Beta"] },
        { ...bookmarks[4], group: "synced" },
        { ...bookmarks[5], folders: ["Alpha", "Subfolder"] },
      ];
      receive(libraryMessage(mixed));
      flush();
      equal(Array.from(wrap.querySelectorAll("button"), b => b.title), ["Alpha", bookmarks[2].title, "Beta"], "folders");
      assert(get("overflow").hidden, "small list should fit");
      wrap.querySelector("[data-folder]").click();
      equal(targets(panel), [bookmarks[0].url, bookmarks[5].url], "nested folder links");
      hide();
      receive(libraryMessage([]));
      flush();
      assert(!wrap.querySelector("button") && get("overflow").hidden, "empty bar");
      return { render_ms, resize4_ms: resize_ms.reduce((a,b) => a+b, 0), suggestions8_ms: suggestions_ms,
               resize_ms, visible };
    }
  };
}
