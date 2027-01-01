// Run on an isolated loopback page. Only boolean outcomes leave this document.
const checks = {};
async function test(name, action) {
  try {
    const timeout = new Promise(resolve => setTimeout(() => resolve(false), 1500));
    checks[name] = (await Promise.race([Promise.resolve().then(action), timeout])) === true;
  } catch (_) {
    checks[name] = false;
  }
}
const fixture = document.createElement("section");
fixture.style.cssText = "position:absolute;top:24px;left:0;width:300px";
document.body.append(fixture);
await test("grid", () => {
  fixture.innerHTML = '<section style="display:grid;grid-template-columns:1fr 2fr"><b></b><b></b></section>';
  return fixture.querySelector("b").offsetWidth === 100;
});
await test("flex", () => {
  fixture.innerHTML = '<section style="display:flex;gap:10px"><b style="flex:1"></b><b style="flex:1"></b></section>';
  return fixture.querySelector("b").offsetWidth === 145;
});
await test("has", () => fixture.matches("section:has(b)"));
await test("localStorage", () => {
  localStorage.setItem("luma-probe", "ok");
  return localStorage.getItem("luma-probe") === "ok";
});
await test("sessionStorage", () => {
  sessionStorage.setItem("luma-probe", "ok");
  return sessionStorage.getItem("luma-probe") === "ok";
});
await test("indexedDB", () => new Promise(resolve => {
  const req = indexedDB.open("luma-probe", 1);
  req.onupgradeneeded = () => req.result.createObjectStore("entries");
  req.onerror = () => resolve(false);
  req.onsuccess = () => {
    const db = req.result;
    const store = db.transaction("entries", "readwrite").objectStore("entries");
    store.put(37, "key");
    const value = store.get("key");
    value.onsuccess = () => { db.close(); resolve(value.result === 37); };
  };
}));
await test("shadowDOM", () => {
  const node = document.createElement("section");
  const shadow = node.attachShadow({ mode: "open" });
  shadow.innerHTML = "<b>Test</b>";
  fixture.append(node);
  return node.shadowRoot.firstChild.offsetWidth > 0;
});
await test("customElements", () => {
  customElements.define("luma-card", class extends HTMLElement {
    connectedCallback() { this.textContent = "Card"; }
  });
  const node = document.createElement("luma-card");
  fixture.append(node);
  return node.textContent === "Card";
});
await test("dialog", () => {
  const dlg = document.createElement("dialog");
  fixture.append(dlg);
  dlg.showModal();
  const opened = dlg.open;
  dlg.close();
  return opened && !dlg.open;
});
await test("canvas", () => {
  const ctx = document.createElement("canvas").getContext("2d");
  ctx.fillStyle = "red";
  ctx.fillRect(0,0,2,2);
  return ctx.getImageData(0,0,1,1).data[0] === 255;
});
await test("webgl2", () => !!document.createElement("canvas").getContext("webgl2"));
await test("wasm", async () => {
  const module = await WebAssembly.instantiate(new Uint8Array([0,97,115,109,1,0,0,0]));
  return module.instance instanceof WebAssembly.Instance;
});
await test("worker", async () => {
  const url = URL.createObjectURL(new Blob(["postMessage(37)"], {type:"text/javascript"}));
  const worker = new Worker(url);
  try { return await new Promise(resolve => {
    worker.onmessage = event => resolve(event.data === 37);
    worker.onerror = () => resolve(false);
    setTimeout(() => resolve(false), 1300);
  }); } finally { worker.terminate(); URL.revokeObjectURL(url); }
});
await test("modules", async () => (await import("data:text/javascript,export default 37")).default === 37);
await test("history", () => {
  history.replaceState({n:37}, "", "#checked");
  const ok = history.state.n === 37 && location.hash === "#checked";
  history.replaceState(null, "", "/");
  return ok;
});
await test("forms", () => {
  fixture.innerHTML = '<form><input name="email" type="email" required></form>';
  const form = fixture.firstChild;
  if (form.checkValidity()) return false;
  form.firstChild.value = "ok@example.org";
  return form.checkValidity() && new FormData(form).get("email") === "ok@example.org";
});
fixture.remove();
