"""Exercise folder confirmation and compact tab appends in three offline Luma shells."""
import os

import psutil
from playwright.sync_api import expect, sync_playwright

from bookmark_folder import document, offline
from bookmarks import shell
from downloads import commands, deliver
from marked_tabs import fixture
from memory_settings import library


CHECK_PACKETS = """async tabs => {
  const check = (ok, why) => { if (!ok) throw Error(why); };
  const emit = m => deliver(JSON.parse(JSON.stringify(m)));
  const commands = () => sent.splice(0).filter(m => m.cmd !== "panel");
  const idle = () => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)));
  let active = tabs[2], revision = 30, seq = 62000;
  const controls = t => ({active:t.id, home:!t.url, back:!!t.url && !t.busy, forward:false,
    max:false, full:false, recovery:0, zoom:100, reopen:false});
  const full = () => emit({kind:"state", tabs, revision, ...controls(active)});
  function packet(n, background) {
    const added = Array.from({length:n}, (_, i) => {
      const busy = !background && i === 0;
      return {id:++seq, title:"Guide <i data-fake> " + seq, url:"https://guide.invalid/" + i%10,
              busy, sleeping:!busy, pinned:false, mute:false, icon:""};
    });
    return {kind:"tabsAppended", revision:revision+1, added, index:tabs.length, count:tabs.length+n,
            ...controls(background ? active : added[0])};
  }
  emit({kind:"dismiss"});
  full();
  await idle();
  const group = {id:nextGroupId++, name:"Study", color:"blue", members:new Set()};
  tabGroups.set(group.id, group);
  for (const i of [1,3]) assignTabGroup(tabs[i].id, group);
  refresh();
  markTab(tabs[1].id, false);

  function verify() {
    check(state.kind === "state" && state.revision === revision &&
          !["index","count","added"].some(k => k in state) &&
          Object.entries(controls(active)).every(([k,v]) => state[k] === v) &&
          JSON.stringify(state.tabs) === JSON.stringify(tabs) &&
          tabs.every((t,i) => tabIndex(t.id) === i), "Changed state, order or tab index");
    check((tabs.length > 128 ? tabPositions?.size === tabs.length : !tabPositions) &&
          strip.pinned === 1 && groupedTabs.size === 2 && [1,3].every(i => groupedTabs.get(tabs[i].id) === group) &&
          markedTabs.size === 1 && markedTabs.has(tabs[1].id), "Index, pins, group or mark lost");
    const selected = $$('#tabs [aria-selected="true"]');
    check(selected.length === 1 && +selected[0].dataset.tab === active.id && selected[0].offsetWidth &&
          $("#reload").dataset.action === (active.busy ? "stop" : "reload") &&
          tabNodes.size <= 128 && !$("#tabs [data-fake]"), "Incorrect strip, escaping or toolbar");
    const area = tablist.getBoundingClientRect(), rowBox = selected[0].getBoundingClientRect();
    check(rowBox.left >= area.left-0.6 && rowBox.right <= area.right+0.6, "Clipped active tab");
    const visible = tabs.filter(t => !hiddenMember(t.id));
    check(strip.count === visible.length && strip.windowed === (visible.length > 128), "Wrong strip mode");
    let last = -1;
    for (const el of tablist.children) {
      const i = +el.getAttribute("aria-posinset")-1, row = visible[i];
      check(i > last && row.id === +el.dataset.tab && +el.getAttribute("aria-setsize") === visible.length &&
            el.classList.contains("pinned") === row.pinned && el.classList.contains("sleeping") === row.sleeping &&
            el.title.includes(row.title), "Incorrect visible row " + i);
      last = i;
    }
    check(!commands().length, "Unexpected host action");
  }
  function reject(m) {
    const prior = state, positions = tabPositions, before = tablist.innerHTML;
    emit(m);
    check(JSON.stringify(commands()) === '[{"cmd":"syncTabs"}]' && state === prior &&
          tabPositions === positions && tablist.innerHTML === before, "Invalid append changed the strip");
    verify();
  }
  function append(m) {
    const prior = state.tabs, positions = tabPositions;
    emit(m);
    revision = m.revision;
    tabs.push(...m.added);
    if (m.added[0].busy) active = m.added[0];
    check(state.tabs === prior && (!positions || positions === tabPositions), "Unnecessary index rebuild");
    verify();
  }
  function update(index, changes) {
    const tab = tabs[index];
    Object.assign(tab, changes);
    emit({kind:"tabUpdated", revision:++revision, index, tab, ...controls(active)});
    verify();
  }

  const bg = packet(3,true), fg = packet(3,false);
  for (const patch of [{revision:undefined}, {revision}, {revision:revision+2}, {index:0}, {index:tabs.length+1},
       {count:bg.count-1}, {count:bg.count+1}, {count:tabs.length,added:[]}, {added:null}, {added:{}},
       {added:undefined}, {added:[...bg.added.slice(0,2),null]}, {active:tabs[1].id}, {active:bg.added[0].id},
       {tabs:[]}, {tab:active}, {id:active.id}, {from:0}, {to:1}, {target:active.id}, {zoom:0}, {home:true},
       {forward:0}]) reject({...bg,...patch});
  reject({...bg, added:[{...bg.added[0], id:tabs[0].id}, ...bg.added.slice(1)]});
  reject({...bg, added:[bg.added[0], bg.added[2], bg.added[1]]});
  for (const patch of [{id:bg.added[1].id}, {id:0}, {id:seq+0.5}, {id:2**53},
       {title:null}, {url:""}, {url:"file:///tmp/notes"}, {url:"https://a@b.invalid/"},
       {icon:undefined}, {mute:0}, {busy:true},
       {sleeping:false}, {pinned:true}])
    reject({...bg, added:[...bg.added.slice(0,2), {...bg.added[2], ...patch}]});
  reject({...fg, active:active.id});
  reject({...fg, active:fg.added[1].id});
  reject({...fg, added:[{...fg.added[0], busy:false}, ...fg.added.slice(1)]});
  reject({...bg, added:[{...bg.added[0], busy:true}, ...bg.added.slice(1)]});
  reject({kind:"selection", revision, added:bg.added, ...controls(active)});

  // The oracle keeps independent row objects so a partial mutation is detectable.
  toggleGroup(tabs[1].id);
  append(bg);
  check(hiddenMember(tabs[3].id) && !tabNodes.has(tabs[3].id), "Background append expanded group");
  reject(bg);
  toggleGroup(tabs[1].id);
  addr.focus();
  addr.value = "unfinished address";
  addr.dispatchEvent(new Event("input", {bubbles:true}));
  addr.setSelectionRange(2,8);
  append(packet(128-tabs.length, true));
  append(packet(1, true));
  const large = packet(5000, true);
  reject({...large, added:[{...large.added[0], id:tabs.at(-1).id}, ...large.added.slice(1)]});
  reject({...large, added:[...large.added.slice(0,-1), large.added[0]]});
  append(large);
  await idle();
  verify();
  check(document.activeElement === addr && addr.value === "unfinished address" &&
        addr.selectionStart === 2 && addr.selectionEnd === 8, "Background append lost address draft");
  emit({kind:"dismiss"});
  const last = tabs.length-1;
  update(last, {title:"Updated last page", sleeping:false});
  active = tabs[last];
  emit({kind:"selection", revision, ...controls(active)});
  verify();
  check(addr.value === active.url && tabNodes.get(active.id).title === active.title, "Last row unreachable");
  const front = packet(11,false);
  append(front);
  check(addr.value === active.url && active.id === front.added[0].id, "Wrong foreground address");
  update(front.index, {busy:false, title:"Loaded"});
  reject({...front, revision:revision+1, index:tabs.length, count:tabs.length+front.added.length});
  revision += 2;
  full();
  verify();
  append(packet(1,false));
}"""


def check_folder_groups(page, tabs, confirm, folder, stars):
    """A group attaches once, and only to the exact new rows, even for duplicate URLs."""
    button = page.locator("#confirmFolder")
    active, revision = page.evaluate("[state.active, state.revision]")
    max_revision = 2**53 - 1
    name = folder["folders"][-1]
    size = len(stars)

    def state_packet():
        return dict(kind="state", revision=revision, tabs=tabs, active=active, home=False,
                    back=True, forward=False, max=False, full=False, recovery=0, zoom=100, reopen=False)

    def append(background=True):
        nonlocal active, revision
        first = 61100 + len(tabs)
        added = [dict(id=first + i, title=star["title"], url=star["url"], mute=False, pinned=False,
                      busy=not background and i == 0, sleeping=background or i > 0, icon="")
                 for i, star in enumerate(stars)]
        revision = 1 if revision == max_revision else revision + 1
        if not background:
            active = first
        tabs.extend(added)
        packet = state_packet()
        if revision != 1:
            del packet["tabs"]
            packet.update(kind="tabsAppended", index=len(tabs) - size, added=added, count=len(tabs))
        deliver(page, packet)
        assert page.evaluate("state.tabs") == tabs
        return dict(kind="folderGroup", first=first, count=size, name=name)

    def groups():
        assert page.evaluate("state.active") == active and not commands(page)
        return page.evaluate("[...tabGroups.values()].map(g => [g.name, [...g.members]])")

    expected = []
    for background in (False, True):
        confirm(manager=True, background=background, grouped=True)
        button.press("Enter")
        request = dict(cmd="openFolder", revision=13, folder=folder, count=size, groupTabs=True)
        if background:
            request.update(cmd="openFolderBackground", id=active)
        assert commands(page) == [request]
        message = append(background)
        assert groups() == expected
        deliver(page, message)
        title = name + (" (2)" if background else "")
        expected.append([title, [t["id"] for t in tabs[-size:]]])
        assert groups() == expected
        row = page.locator(f'#tabs [data-tab="{message["first"]}"]')
        assert title in row.get_attribute("aria-label")
        deliver(page, message, dict(message, name="Replay"))
        assert groups() == expected
        if not background:
            toggle = row.locator("[data-group-toggle]")
            toggle.press("Space")
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(page.locator(f'#tabs [data-tab="{expected[0][1][1]}"]')).to_have_count(0)

    # A matching tail is insufficient. An invalid reply also consumes the attachment.
    for change in (dict(count=0), dict(name="\n"), dict(name="x" * 41), dict(name=None), dict(first=0)):
        message = append()
        deliver(page, dict(message, **change), message)
        assert groups() == expected, change
    message = append()
    deliver(page, dict(message, first=message["first"] + 1, count=size - 1), message)
    assert groups() == expected, "Grouped only a suffix of the folder"
    stale, latest = append(), append()
    deliver(page, stale, latest)
    assert groups() == expected, "Accepted a delayed group reply"
    message = append()
    revision = max_revision
    deliver(page, state_packet(), message)
    assert groups() == expected, "An unrelated state update authorized grouping"

    # Revision wrap sends a full state with the old prefix. Count code points, not UTF-16 units.
    long_name = "\U0001f5fa" * 40
    for title in (long_name, long_name[:36] + " (2)"):
        message = append()
        deliver(page, dict(message, name=long_name))
        expected.append([title, [t["id"] for t in tabs[-size:]]])
        assert groups() == expected

    # A menu opened between append and grouping must not target the remaining subset.
    message = append()
    page.locator(f'#tabs [data-tab="{tabs[1]["id"]}"]').press("Shift+F10")
    stale = page.locator("#tabContext [data-action=groupUngroupedTabs]").element_handle()
    deliver(page, dict(message, name="Reading"))
    stale.evaluate("button => button.click()")
    expect(page.locator("#panel")).to_be_hidden()
    assert groups() == expected + [["Reading", [t["id"] for t in tabs[-size:]]]]


def exercise(page):
    tabs = fixture(5)
    tabs[0]["pinned"] = True
    root, nested = 'Notes & "plans"', "Maps / Places"
    shared = "https://guide.invalid/path?a=1&b=2"
    stars = [dict(title=title, url=shared, folders=path) for title, path in (
        ("A", [root]), ("B", [root, nested]), ("C", [root, nested, "More"]))]
    folder = dict(group="bookmark_bar", folders=[root])
    button, box = page.locator("#confirmFolder"), page.locator("#folderBackground")
    group = page.locator("#folderGroup")

    def publish(revision):
        snapshot = library(revision)
        snapshot["data"].update(show_bar=True, stars=stars)
        deliver(page, snapshot)

    def select(index, revision, full=True):
        packet = dict(kind="selection", revision=revision, active=tabs[index]["id"], home=False,
                      max=False, full=False, back=True, forward=False, recovery=0, zoom=100, reopen=False)
        if full:
            packet.update(kind="state", tabs=tabs)
        deliver(page, packet)

    def confirm(manager=False, background=True, grouped=False):
        if manager:
            page.locator("#allstars").click()
            page.locator("#chooseFolder").click()
            page.locator("#folderChoice").select_option(label=f"Bookmarks bar / {root} / {nested}")
        else:
            page.locator("#barlinks [data-folder]").click()
        page.locator("#openFolder").click()
        expect(page.locator("#folderCount")).to_have_text("2" if manager else "3")
        expect(page.locator('#panel .actions [data-action="hide"]')).to_be_focused()
        expect(box).to_have_accessible_name("Open in background")
        expect(box).not_to_be_checked()
        expect(group).to_have_accessible_name("Open as a new group")
        expect(group).not_to_be_checked()
        expect(page.locator("#folderLoading")).to_contain_text("The first tab loads now.")
        if background:
            box.press("Space")
            expect(box).to_be_checked()
            expect(page.locator("#folderLoading")).to_have_text("Stay on this tab. Pages load when selected.")
        if grouped:
            group.press("Space")
            expect(group).to_be_checked()
            assert box.is_checked() == background
        assert not commands(page)

    publish(11)
    select(2, 1)
    confirm(grouped=True)
    page.keyboard.press("Escape")
    expect(page.locator("#panel")).to_be_hidden()
    assert not commands(page)
    confirm(background=False)
    button.click()
    assert commands(page) == [dict(cmd="openFolder", revision=11, count=3, folder=folder)]
    confirm(manager=True)
    button.press("Enter")
    assert commands(page) == [dict(cmd="openFolderBackground", revision=11, id=tabs[2]["id"], count=2,
                                   folder=dict(group="bookmark_bar", folders=[root, nested]))]

    # Neither a new selection at the same revision nor a new strip may redirect the request.
    for change in (lambda: select(1, 1, False), lambda: select(1, 2)):
        confirm()
        change()
        button.click()
        expect(page.locator("#toast")).to_have_text("Tabs changed. Choose the folder again.")
        assert not commands(page)
    confirm()
    stars[0]["url"] = "https://replacement.invalid/"
    publish(12)
    button.click()
    expect(page.locator("#toast")).to_have_text("Bookmarks changed. Choose the folder again.")
    assert not commands(page)
    confirm(background=False)
    publish(13)
    button.click()
    assert commands(page) == [dict(cmd="openFolder", revision=12, count=3, folder=folder)]
    check_folder_groups(page, tabs.copy(), confirm, dict(folder, folders=[root, nested]), stars[1:])
    page.evaluate(CHECK_PACKETS, tabs)
    page.set_viewport_size({"width": 480, "height": 360})
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    confirm(grouped=True)
    for control in (box, group, button):
        control.scroll_into_view_if_needed()
        assert control.evaluate("""el => {
            const panel = document.querySelector("#panel"), r = el.getBoundingClientRect();
            const hit = document.elementFromPoint(r.left + r.width/2, r.top + r.height/2);
            return panel.scrollWidth <= panel.clientWidth + 1 && el.contains(hit);
        }"""), "Unreachable compact folder control"
    button.click()
    assert commands(page) == [dict(cmd="openFolderBackground", revision=13, folder=folder,
                                   count=3, id=page.evaluate("state.active"), groupTabs=True)]


def main():
    if os.name == "nt":
        psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    html = shell(None)
    flags = ["--disable-background-networking", "--disable-component-update", "--disable-sync",
             "--no-proxy-server", "--host-resolver-rules=MAP * ~NOTFOUND"]
    with sync_playwright() as p:
        for engine, hosts in ((p.chromium, ("windows",)), (p.webkit, ("linux", "macos"))):
            browser = engine.launch(headless=True, args=flags if engine == p.chromium else [])
            try:
                for host in hosts:
                    with offline(browser, document(html, host), host) as page:
                        exercise(page)
                    print(engine.name, host, "folder append passed", flush=True)
            finally:
                browser.close()


if __name__ == "__main__":
    main()
