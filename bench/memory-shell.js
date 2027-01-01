// Embedded in the trusted local shell only for --self-test --benchmark-memory.
// Titles are fixed signals. Only the native loopback origin is used to open tabs.
(() => {
  let origin, stage = "one", next = 1;
  const report = stage => send("benchmarkMemory", { stage });
  const switches = [];
  let start, target;
  let typed, opened, wake;
  function fail(error) {
    stage = "failed";
    send("finishCheck", { ok: false, error: String(error) });
  }
  function typePage() {
    const id = state.active, url = origin + "page/" + next;
    function checkDraft(value) {
      if (!state.home || state.active !== id || current().url !== "" || current().busy ||
          current().sleeping || state.tabs.length !== next + 1 || state.tabs[next].id !== id ||
          document.activeElement !== addr || addr.value !== value) throw Error("Incorrect address draft");
    }
    function input(text) {
      addr.value += text;
      const inputType = typed.paste ? "insertFromPaste" : "insertText";
      addr.dispatchEvent(new InputEvent("input", { bubbles: true, inputType, data: text }));
    }
    checkDraft("");
    if (!Number.isSafeInteger(id) || id <= 0 || state.tabs[0].id === id || typed.ids.includes(id))
      throw Error("Expected a new tab");
    typed.ids.push(id);
    stage = "draft";
    if (next === 1 && !typed.paste) send("benchmarkDraft", { id });
    input(typed.paste ? url : url[0]);
    const draft = performance.now();
    function submit() {
      try {
        checkDraft(typed.paste ? url : url[0]);
        typed.delays.push(performance.now() - draft);
        if (!typed.paste) input(url.slice(1));
        checkDraft(url);
        const enter = new KeyboardEvent("keydown", { key: "Enter", code: "Enter", bubbles: true, cancelable: true });
        stage = "loading";
        start = performance.now();
        addr.dispatchEvent(enter);
      } catch (error) {
        fail(error);
      }
    }
    if (typed.paste) submit();
    else setTimeout(submit, 300);
  }
  function switchPage() {
    target = switches.length % 2 ? 7 : switches.length / 2;
    const id = state.tabs[target].id;
    if (id === state.active || state.tabs.some(t => t.busy || t.sleeping))
      throw Error("Incorrect warm switch");
    stage = "switching";
    start = performance.now();
    send("select", {id});
  }
  function unload() {
    stage = "checking";
    tabNodes.get(state.active).dispatchEvent(new MouseEvent("contextmenu", { bubbles: true, cancelable: true }));
    $('#tabContext [data-action="unloadBackground"]:enabled').click();
    if ($("#unloadBackgroundCount").textContent.trim() !== "7") throw Error("Incorrect unload count");
    $("#confirmUnloadBackground").click();
  }
  bridge.addEventListener("message", ({data}) => {
    try {
      if (data.kind === "benchmarkShell") {
        origin = data.url;
        wake = data.wake === true;
        if (data.typing === true) {
          typed = { times: [], delays: [], ids: [], paste: data.paste === true };
          if (data.homePaste === true && typed.paste) Object.assign(typed, {lead: [], opening: []});
        }
      } else if (data.kind === "benchmarkNoSpare") {
        if (stage !== "expire" || !typed?.opening || data.id !== state.active ||
            state.tabs.length !== next || current().busy || current().title !== "Next " + next)
          throw Error("Unexpected tab before Home paste");
        stage = "new tab";
        opened = performance.now();
        send("new");
        return;
      } else if (stage === "new tab" && data.kind === "action" && data.cmd === "address") {
        if (!typed.lead) return typePage();
        const focused = performance.now(), id = state.active;
        stage = "before paste";
        // Same pause for both variants. No clipboard or advance page request.
        setTimeout(() => {
          try {
            if (stage !== "before paste" || id !== state.active) throw Error("Lost new tab before paste");
            typed.lead.push(performance.now() - focused);
            typePage();
          } catch (error) {
            fail(error);
          }
        }, 120);
        return;
      } else if (!["state", "tabUpdated", "tabActivated", "tabInserted", "tabRemoved"].includes(data.kind)) return;
      if (!origin || current().busy || state.home) return;
      const tabs = state.tabs, title = current().title;
      // The title and the end of loading can arrive in either order.
      if (stage === "loading") {
        if (title !== (next === 7 ? "Measure eight" : "Next " + (next + 1))) return;
        const now = performance.now(), elapsed = now - start;
        if (!Number.isFinite(elapsed) || elapsed <= 0 || tabs.length !== next + 1 ||
            state.active !== typed.ids[next - 1] || tabs[next].id !== state.active ||
            current().url !== origin + "page/" + next || current().sleeping)
          throw Error("Incorrect typed navigation");
        typed.times.push(elapsed);
        if (typed.opening) typed.opening.push(now - opened);
        next++;
        stage = "more";
      }
      if (stage === "one" && title === "Measure one") {
        stage = wake ? "queue" : "more";
        report("one");
        if (wake) {
          for (let i = 1; i < 8; ++i)
            send("openBackground", {id:state.active, url:origin + "page/" + i});
        }
      } else if (stage === "queue" && tabs.length === 8) {
        if (state.active !== tabs[0].id || tabs.slice(1).some((t, i) =>
            t.busy || !t.sleeping || t.url !== origin + "page/" + (i + 1)))
          throw Error("Incorrect deferred queue");
        stage = "more";
        report("queued");
      } else if (stage === "more" && next < 8 && tabs.length === (wake ? 8 : next) && title === "Next " + next) {
        if (wake) {
          if (state.active !== tabs[next - 1].id || tabs.some((t,i) => t.busy || t.sleeping !== (i >= next)))
            throw Error("Incorrect sleeping tabs before selection");
          send("select", {id:tabs[next++].id});
          return;
        }
        if (typed?.opening) {
          stage = "expire";
          send("benchmarkExpireSpare", {id:state.active});
        } else if (typed) {
          stage = "new tab";
          send("new");
        } else send("open", { url: origin + "page/" + next++ });
      } else if (stage === "more" && next === 8 && title === "Measure eight" &&
                 tabs.length === 8 && tabs.every(t => !t.busy && !t.sleeping)) {
        stage = "unload";
        if (typed) send("benchmarkTyped", typed);
        report("eight");
      } else if (stage === "unload" && title === "Unload seven") {
        unload();
      } else if (stage === "unload" && title === "Switch pages") {
        switchPage();
      } else if (stage === "switching" && state.active === tabs[target].id &&
                 title === "Shown " + target + " " + (target === 7 ? (switches.length + 1) / 2 : 1)) {
        switches.push(performance.now() - start);
        if (switches.length < 14) return switchPage();
        send("benchmarkSwitches", {times:switches});
        unload();
      } else if (stage === "checking" && tabs.filter(t => t.sleeping).length === 7) {
        stage = "restore";
        report("released");
      } else if (stage === "restore" && title === "Restore first") {
        stage = "checking restore";
        send("select", { id: tabs[0].id });
      } else if (stage === "checking restore" && title === "Restored first" &&
                 state.active === tabs[0].id && !tabs[0].sleeping) {
        stage = "done";
        report("restored");
      }
    } catch (error) {
      fail(error);
    }
  });
})();
