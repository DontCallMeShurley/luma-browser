// Embedded in the trusted local shell only for --self-test --benchmark-memory.
// Titles are fixed signals. Only the native loopback origin is used to open tabs.
(() => {
  let origin, stage = "one", next = 1;
  const report = stage => send("benchmarkMemory", { stage });
  const switches = [];
  let start, target;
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
    if (data.kind === "benchmarkShell") origin = data.url;
    else if (!["state", "tabUpdated", "tabInserted", "tabRemoved"].includes(data.kind)) return;
    if (!origin || current().busy || state.home) return;
    const tabs = state.tabs, title = current().title;
    try {
      if (stage === "one" && title === "Measure one") {
        stage = "more";
        report("one");
      } else if (stage === "more" && next < 8 && tabs.length === next && title === "Next " + next) {
        send("open", { url: origin + "page/" + next++ });
      } else if (stage === "more" && next === 8 && title === "Measure eight" &&
                 tabs.length === 8 && tabs.every(t => !t.busy && !t.sleeping)) {
        stage = "unload";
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
      send("finishCheck", { ok: false, error: String(error) });
    }
  });
})();
