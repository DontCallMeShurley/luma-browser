//! Shared tab model for Cocoa/WKWebView and GTK/WebKitGTK.
//! Only the local shell owns the command bridge. Website views send typed state.
use crate::{
    i18n::{self, tr},
    library::*,
    page_history::{Entry, Query, Response},
    session::{self, Snapshot, Startup},
    smoke,
    tab_state::{SyncMode, TabLookup, TabRevision},
};
#[cfg(not(test))]
use crate::{profile, shell};
use serde_json::{json, Value};
#[cfg(not(test))]
use std::fs;
use std::{
    cell::{Cell, RefCell},
    collections::VecDeque,
    ffi::{c_char, c_void, CStr, CString},
    path::PathBuf,
};

type HistoryPush = unsafe extern "C" fn(*mut c_void, *const c_char, *const c_char);

#[cfg(not(test))]
extern "C" {
    fn luma_run(html: *const c_char, locale: *const c_char, test: i32) -> i32;
    fn luma_native(action: *const c_char, id: u64, value: *const c_char);
    fn luma_unload(id: u64, expected_url: *const c_char) -> i32;
    fn luma_retry(id: u64, ticket: u64) -> i32;
    fn luma_history_item(id: u64, offset: i32, ctx: *mut c_void, push: HistoryPush) -> i32;
    fn luma_history_go(id: u64, offset: i32, current: *const c_char, target: *const c_char) -> i32;
}

#[cfg(test)]
unsafe fn luma_history_item(_: u64, _: i32, _: *mut c_void, _: HistoryPush) -> i32 {
    0
}
#[cfg(test)]
unsafe fn luma_history_go(_: u64, _: i32, _: *const c_char, _: *const c_char) -> i32 {
    0
}

// The adapters call this synchronously with a stack slot and borrowed strings.
// Reject invalid UTF-8 rather than changing an address used for the jump check.
unsafe extern "C" fn push_history(ctx: *mut c_void, url: *const c_char, title: *const c_char) {
    if ctx.is_null() || url.is_null() || title.is_null() {
        return;
    }
    let (Ok(url), Ok(title)) = (CStr::from_ptr(url).to_str(), CStr::from_ptr(title).to_str())
    else {
        return;
    };
    *ctx.cast::<Option<Entry>>() = Some(Entry {
        url: url.to_owned(),
        title: title.to_owned(),
        key: None,
    });
}

fn history_entries(query: Query) -> Vec<Entry> {
    let mut entries = Vec::new();
    for n in 0..=crate::page_history::LIMIT {
        let mut item: Option<Entry> = None;
        let ctx = std::ptr::from_mut(&mut item).cast();
        if unsafe { luma_history_item(query.id, n * query.step, ctx, push_history) } != 1 {
            break;
        }
        let Some(entry) = item else { return Vec::new() };
        entries.push(entry);
    }
    entries
}

fn history_go(id: u64, offset: i32, current: String, target: String) -> bool {
    let (Ok(current), Ok(target)) = (CString::new(current), CString::new(target)) else {
        return false;
    };
    unsafe { luma_history_go(id, offset, current.as_ptr(), target.as_ptr()) == 1 }
}

#[cfg(not(test))]
fn retry_page(id: u64, ticket: u64) -> bool {
    unsafe { luma_retry(id, ticket) != 0 }
}
#[cfg(test)]
fn retry_page(id: u64, ticket: u64) -> bool {
    if !TEST_RETRY_ACCEPTED.get() {
        return false;
    }
    native("retry", id, &ticket.to_string());
    true
}

#[cfg(not(test))]
fn release_page(id: u64, url: &str) -> bool {
    CString::new(url).is_ok_and(|url| unsafe { luma_unload(id, url.as_ptr()) != 0 })
}
#[cfg(test)]
fn release_page(_: u64, _: &str) -> bool {
    true
}

#[cfg(not(test))]
fn native(action: &str, id: u64, value: &str) {
    if let (Ok(a), Ok(v)) = (CString::new(action), CString::new(value)) {
        unsafe { luma_native(a.as_ptr(), id, v.as_ptr()) }
    }
}
#[cfg(test)]
thread_local! {
    static TEST_MESSAGES: RefCell<Option<Vec<Value>>> = const { RefCell::new(None) };
    static TEST_RETRY_ACCEPTED: Cell<bool> = const { Cell::new(true) };
    static TEST_VIEWS: RefCell<Option<Vec<Value>>> = const { RefCell::new(None) };
    static TEST_GEOMETRY: RefCell<Option<Vec<Value>>> = const { RefCell::new(None) };
}
#[cfg(test)]
fn native(action: &str, id: u64, value: &str) {
    if action == "eval" {
        TEST_MESSAGES.with(|cell| {
            if let Some(messages) = cell.borrow_mut().as_mut() {
                let json = value
                    .strip_prefix("receive(")
                    .unwrap()
                    .strip_suffix(')')
                    .unwrap();
                messages.push(serde_json::from_str(json).unwrap());
            }
        });
    } else {
        let trace = match action {
            "load" | "select" | "focus" | "close" | "retry" => &TEST_VIEWS,
            "height" | "panel" => &TEST_GEOMETRY,
            _ => return,
        };
        trace.with(|cell| {
            if let Some(calls) = cell.borrow_mut().as_mut() {
                calls.push(json!([action, id, value]));
            }
        });
    }
}

fn tell(msg: impl serde::Serialize) {
    let mut script = b"receive(".to_vec();
    if serde_json::to_writer(&mut script, &msg).is_ok() {
        script.push(b')');
        if let Ok(js) = std::str::from_utf8(&script) {
            native("eval", 0, js);
        }
    }
}
fn notice(msg: &str) {
    tell(json!({"kind":"notice","text":tr(msg)}));
}

// The local shell never needs a destination path or a download URL.
fn download_id(m: &Value) -> Option<u64> {
    m["id"]
        .as_u64()
        .filter(|v| (1..=9_007_199_254_740_991).contains(v))
}

fn download_event(m: &Value) -> Option<Value> {
    let id = download_id(m)?;
    let name = m["name"].as_str()?;
    let state = m["state"].as_str()?;
    if !matches!(state, "active" | "done" | "cancelled" | "error")
        || name.is_empty()
        || name.len() > 4096
        || name.contains(['/', '\0'])
    {
        return None;
    }
    let received = m["received"].as_u64()?;
    let total = m["total"].as_u64()?;
    Some(
        json!({"kind":"downloadEvent","id":id,"state":state,"name":name,
                "received":received, "total":total}),
    )
}

#[derive(Default)]
struct Tab {
    id: u64,
    url: String,
    title: String,
    loaded: bool,
    busy: bool,
    retry: Option<u64>,
    back: bool,
    forward: bool,
    zoom: f64,
    resume_zoom: Option<f64>,
    muted: bool,
    pinned: bool,
    home: bool,
    resumable: bool,
}
impl crate::tab_state::Describe for Tab {
    fn describe(&self) -> crate::tab_state::Summary<'_> {
        crate::tab_state::Summary {
            id: self.id,
            title: self.label(),
            url: if self.home { "" } else { &self.url },
            busy: self.busy && !self.home,
            sleeping: !self.home && !self.loaded,
            pinned: self.pinned,
            mute: self.muted,
            icon: "",
        }
    }
}
impl Tab {
    fn new(id: u64) -> Self {
        Self {
            id,
            home: true,
            zoom: 1.0,
            ..Default::default()
        }
    }
    fn label(&self) -> &str {
        if self.home {
            tr("New tab")
        } else if self.title.is_empty() {
            &self.url
        } else {
            &self.title
        }
    }
    fn retry_token(&self) -> Option<u64> {
        self.retry
            .filter(|_| self.loaded && !self.busy && !self.home)
    }
    fn link(&self) -> Link {
        Link::new(self.label(), &self.url)
    }
}
#[derive(Clone, Copy, PartialEq, Eq)]
enum SessionFile {
    Current,
    Unreadable,
    NeedsWrite,
    WriteFailed,
}

#[derive(Clone, Copy)]
struct ShellGeometry {
    base: i32,
    height: i32,
    panel: Option<[i32; 4]>,
}

struct App {
    dir: PathBuf,
    db: crate::profile::LiveLibrary,
    revision: Cell<u64>,
    bookmark_transfer: crate::bookmark_transfer::Transfer,
    history_revision: crate::shell::HistoryRevision,
    page_history: crate::page_history::Menu,
    tab_revision: TabRevision,
    tab_lookup: TabLookup,
    tabs: Vec<Tab>,
    active: u64,
    seq: u64,
    closed: crate::recent::RecentTabs,
    test: bool,
    test_origin: Option<String>,
    panel: Option<[i32; 4]>,
    last_geometry: Option<ShellGeometry>,
    previous: Option<Snapshot>,
    cached: Option<Snapshot>,
    session_file: SessionFile,
    ready: bool,
}
impl App {
    fn new(dir: PathBuf, db: Library, test: bool) -> Self {
        Self {
            dir,
            db: db.into(),
            revision: Cell::new(0),
            bookmark_transfer: Default::default(),
            history_revision: Default::default(),
            page_history: Default::default(),
            tab_revision: TabRevision::default(),
            tab_lookup: TabLookup::default(),
            tabs: vec![Tab::new(1)],
            active: 1,
            seq: 1,
            closed: Default::default(),
            test,
            test_origin: None,
            panel: None,
            last_geometry: None,
            previous: None,
            cached: None,
            session_file: SessionFile::Current,
            ready: false,
        }
    }
    fn index(&self, id: u64) -> Option<usize> {
        self.tab_lookup.index(&self.tabs, id, |t| t.id)
    }
    fn current(&self) -> &Tab {
        &self.tabs[self.index(self.active).unwrap()]
    }
    fn size(&mut self) {
        let base = if self.db.show_bar { 120 } else { 88 };
        let height = if self.current().home {
            0
        } else {
            self.panel.map_or(base, |r| r[3].max(base))
        };
        // GTK and Cocoa retain these inputs and reapply them on native resize.
        // A popup can move horizontally without changing the clipped height.
        let previous = self.last_geometry.replace(ShellGeometry {
            base,
            height,
            panel: self.panel,
        });
        if previous.is_none_or(|g| g.base != base || g.height != height) {
            native("height", base as u64, &height.to_string());
        }
        if previous.is_none_or(|g| g.panel != self.panel) {
            let rect = self
                .panel
                .map(|r| format!("{},{},{},{}", r[0], r[1], r[2], r[3]))
                .unwrap_or_default();
            native("panel", 0, &rect);
        }
    }
    fn library(&self) {
        let revision = self.revision.get() + 1;
        self.revision.set(revision);
        tell(crate::shell::LibraryUpdate::Library {
            revision,
            history_revision: self.history_revision.next(),
            data: &self.db,
        });
    }
    fn language(&self) {
        i18n::select(self.db.locale);
        tell(json!({"kind":"locale","locale":self.db.locale,"labels":self.db.locale.labels()}));
    }
    fn persist(&self) {
        if self.db.save(&self.dir).is_err() {
            notice("Could not save the profile or update its backup")
        }
    }
    fn save(&self) {
        self.persist();
        self.library();
    }
    fn save_visit(&mut self) {
        if self.db.save_visit(&self.dir).is_err() {
            notice("Could not save the profile or update its backup")
        }
        tell(self.history_revision.push(&self.db.history[0]));
    }
    fn sync(&self) {
        self.sync_with(SyncMode::Full);
    }
    fn sync_with(&self, mode: SyncMode) {
        // Platform accelerators can precede the first ready message.
        let mode = if self.ready { mode } else { SyncMode::Full };
        let t = self.current();
        let update_title = match mode {
            SyncMode::Move { .. }
            | SyncMode::Append {
                background: true, ..
            } => false,
            SyncMode::Insert(index) => self.tabs.get(index).is_none_or(|tab| tab.id == self.active),
            _ => true,
        };
        if update_title {
            native("title", 0, &format!("{} — Luma", t.label()));
        }
        tell(crate::tab_state::State {
            payload: self.tab_revision.payload(mode, &self.tabs),
            retry: t.retry_token(),
            active: self.active,
            home: t.home,
            back: !t.home,
            forward: if t.home { !t.url.is_empty() } else { t.forward },
            max: false,
            full: false,
            recovery: self.previous.as_ref().map_or(0, |s| s.urls.len()),
            zoom: (100.0 * t.zoom).round() as i32,
            reopen: !self.closed.is_empty(),
        });
    }
    fn checkpoint(&mut self, clean: bool) {
        if !self.ready {
            return;
        }
        let pages = self
            .tabs
            .iter()
            .filter(|t| !t.home && t.resumable)
            .map(|t| (t.id == self.active, t.pinned, t.url.as_str()));
        let retry = matches!(
            self.session_file,
            SessionFile::NeedsWrite | SessionFile::WriteFailed
        );
        if let session::Checkpoint::Write(next) = session::checkpoint(
            self.db.startup,
            clean,
            pages,
            self.previous.as_ref(),
            self.cached.as_ref(),
            retry,
        ) {
            if session::store(&self.dir, next.as_ref()).is_ok() {
                self.cached = next;
                self.session_file = SessionFile::Current;
            } else {
                if self.session_file != SessionFile::WriteFailed {
                    notice("Could not update the tab file");
                }
                self.session_file = SessionFile::WriteFailed;
            }
        }
    }
    fn start(&mut self) {
        self.ready = true;
        self.language();
        self.library();
        let mut restored = false;
        match self.db.startup_snapshot(&self.dir, None) {
            Ok(Some(s)) => {
                // Configured pages are a launch list, never a tabs.json checkpoint.
                if self.db.startup != Startup::Pages {
                    self.cached = Some(s.clone());
                }
                if s.clean {
                    self.restore(s);
                    restored = true;
                } else {
                    self.previous = Some(s)
                }
            }
            Ok(None) => {}
            Err(e) => {
                self.session_file = if matches!(self.db.startup, Startup::New | Startup::Pages) {
                    SessionFile::NeedsWrite
                } else {
                    SessionFile::Unreadable
                };
                if self.db.startup == Startup::Pages && e.kind() == std::io::ErrorKind::InvalidData
                {
                    notice("The tab list is damaged. Opened a new tab.");
                } else {
                    notice("Could not open the tab file");
                }
            }
        }
        // Restoring a clean session already selected, laid out and focused the active tab.
        if !restored {
            self.size();
            self.sync();
            if self.previous.is_some() {
                self.action("recovery")
            } else if self.current().home {
                self.action("address")
            }
        }
        if self.test {
            match smoke::server() {
                Ok(url) => {
                    self.test_origin = Some(url);
                    tell(json!({"kind":"desktopTest","url":self.test_origin}));
                }
                Err(_) => native("finish", 0, "failed"),
            }
        }
    }
    fn restore(&mut self, s: Snapshot) {
        let mut target = self.active;
        if s.active.is_some()
            && self.tabs.len() == 1
            && self.current().home
            && !self.current().pinned
            && self.current().url.is_empty()
        {
            self.tabs.clear();
        }
        let existing = self.tabs.len();
        let pinned = s.pinned.min(s.urls.len());
        for (index, url) in s.urls.into_iter().enumerate() {
            self.seq += 1;
            let mut t = Tab::new(self.seq);
            t.home = false;
            t.pinned = index < pinned;
            t.resumable = true;
            t.title = host_name(&url).unwrap_or_default();
            t.url = url;
            if s.active == Some(index) {
                target = t.id;
            }
            self.tabs.push(t);
        }
        // Merge the two pinned groups in one move, preserving order within each.
        if existing > 0 && pinned > 0 {
            let regular = self.tabs[..existing].partition_point(|t| t.pinned);
            self.tabs[regular..existing + pinned].rotate_right(pinned);
        }
        self.select(target);
    }
    fn action(&self, cmd: &str) {
        native("focus", 0, "");
        tell(json!({"kind":"action","cmd":cmd}));
    }
    fn select(&mut self, id: u64) {
        self.select_with(id, SyncMode::Full);
    }
    fn select_with(&mut self, id: u64, mode: SyncMode) {
        let Some(i) = self.index(id) else { return };
        let wake = (self.active != id).then_some((i, id));
        // Selection also dismisses menus after a restore, explicit load or Home.
        self.page_history.clear();
        self.active = id;
        self.panel = None;
        tell(json!({"kind":"dismiss"}));
        let tab = &mut self.tabs[i];
        let mode = mode.for_target(tab.home, tab.loaded, tab.busy, wake);
        if !tab.home && !tab.loaded {
            tab.busy = true;
            tab.loaded = true;
            native("load", id, &tab.url);
            if let Some(zoom) = tab.resume_zoom {
                native("zoom", id, &zoom.to_string());
            }
            if tab.muted {
                native("mute", id, "1");
            }
        }
        let display = if tab.home { 0 } else { id };
        native("select", display, "");
        self.size();
        self.sync_with(mode);
        if display == 0 {
            self.action("address")
        } else {
            native("focus", display, "")
        }
    }
    fn open(&mut self, url: Option<String>) {
        self.open_at(self.tabs.len(), url, false)
    }
    fn open_at(&mut self, index: usize, url: Option<String>, pinned: bool) {
        let mut tab = Tab::new(self.seq + 1);
        tab.pinned = pinned;
        if let Some(address) = url {
            let Some(url) = safe_url(&address) else {
                return;
            };
            tab.url = url;
            tab.home = false;
        }
        self.seq = tab.id;
        self.tabs.insert(index, tab);
        // Start the view before publishing the new row, including its busy flag.
        self.select_with(self.seq, SyncMode::Insert(index));
    }
    fn navigate(&mut self, address: &str) {
        let Some(url) = safe_url(address) else { return };
        let i = self.index(self.active).unwrap();
        let tab = &mut self.tabs[i];
        tab.home = false;
        tab.busy = true;
        tab.retry = None;
        tab.title.clear();
        tab.resumable = false;
        tab.resume_zoom = None;
        tab.url = url;
        if tab.loaded {
            native("load", tab.id, &tab.url)
        }
        self.select_with(self.active, SyncMode::Update(i));
    }
    fn unload(&mut self, id: u64, url: &str) -> bool {
        let Some(i) = self.index(id) else {
            return false;
        };
        let tab = &mut self.tabs[i];
        crate::unload::eligible(tab, self.active, url) && Self::release_view(tab, url)
    }
    fn release_view(tab: &mut Tab, url: &str) -> bool {
        let id = tab.id;
        if !tab.loaded || !release_page(id, url) {
            return false;
        }
        tab.loaded = false;
        tab.retry = None;
        tab.back = false;
        tab.forward = false;
        tab.resume_zoom = Some(tab.zoom);
        // Native observers are disconnected. Discard already queued reports
        // before a pending selection can create a new view for the same ID.
        QUEUE.with(|q| {
            q.borrow_mut().retain(|event| match event {
                Event::Page(page, ..) => *page != id,
                Event::Command(m) => m["cmd"] != "findResult" || m["id"].as_u64() != Some(id),
            })
        });
        true
    }
    fn close(&mut self, id: u64) {
        let Some(i) = self.index(id) else { return };
        if self.tabs.len() == 1 {
            self.tabs[0].resumable = false;
            self.checkpoint(true);
            native("quit", 0, "");
            return;
        }
        self.closed.record(&self.tabs, i);
        self.tabs.remove(i);
        native("close", id, "");
        let mode = SyncMode::Remove { index: i, id };
        if id == self.active {
            self.select_with(self.tabs[i.min(self.tabs.len() - 1)].id, mode);
        } else {
            self.sync_with(mode);
        }
    }
    fn page(
        &mut self,
        id: u64,
        url: String,
        title: String,
        busy: bool,
        back: bool,
        forward: bool,
        visited: bool,
        retry: u64,
    ) {
        let Some(i) = self.index(id) else { return };
        let tab = &mut self.tabs[i];
        if !tab.loaded {
            return;
        }
        let canonical = safe_url(&url);
        if id == self.active
            && (busy
                || visited
                || canonical.as_deref() != Some(tab.url.as_str())
                || back != tab.back
                || forward != tab.forward)
        {
            self.page_history.clear();
        }
        tab.busy = busy;
        tab.retry = None;
        tab.back = back;
        tab.forward = forward;
        if let Some(canonical) = canonical {
            if !visited
                && !busy
                && (1..(1u64 << 53)).contains(&retry)
                && tab.url == canonical
                && canonical == url
                && url.len() <= 8192
            {
                tab.retry = Some(retry);
                tab.resumable = false;
            }
            if tab.url != canonical {
                tab.resumable = false;
                tab.resume_zoom = None;
            }
            tab.url = canonical;
            tab.title = title.chars().take(200).collect();
            if visited {
                tab.resumable = session::eligible(&tab.url, None);
                tab.zoom = tab
                    .resume_zoom
                    .take()
                    .unwrap_or_else(|| self.db.zoom(&tab.url));
                native("zoom", id, &tab.zoom.to_string());
                if self.db.visit(tab.link()) {
                    self.save_visit();
                }
            }
        }
        // The queue resolves the ID at dispatch time. This callback updates
        // only that existing slot and cannot select, add or reorder a tab.
        self.sync_with(SyncMode::Update(i));
    }
    fn history_command(&mut self, m: &Value, index: usize) {
        let Some(query) = self.page_history.begin(m, self.active) else {
            return;
        };
        let tab = &self.tabs[index];
        let current = &tab.url;
        let entries = if query.id == tab.id
            && tab.loaded
            && !tab.home
            && !tab.busy
            && safe_url(current).is_some()
        {
            history_entries(query)
        } else {
            Vec::new()
        };
        match self.page_history.finish(query, current, entries) {
            Response::Reply(message) => tell(message),
            Response::Jump {
                offset,
                current,
                target,
                key,
            } => {
                if key.is_some() || !history_go(query.id, offset, current, target) {
                    notice("Page history changed. Try again.");
                }
            }
            Response::Stale => notice("Page history changed. Try again."),
            Response::Ignored => {}
        }
    }
    fn command(&mut self, m: Value) {
        let cmd = m["cmd"].as_str().unwrap_or("");
        let id = m["id"].as_u64().unwrap_or(self.active);
        let url = m["url"].as_str().unwrap_or("");
        let val = m["value"].as_str().unwrap_or("");
        let i = self.index(self.active).unwrap();
        let n = self.tabs.len();
        // An unreadable file is not an empty session. Before a partial removal,
        // recover the snapshot without navigating to any of its addresses.
        if self.session_file == SessionFile::Unreadable
            && matches!(cmd, "forget" | "removeHistoryMatches")
        {
            match Snapshot::load(&self.dir, self.db.startup, None) {
                Ok(snapshot) => {
                    self.session_file = SessionFile::Current;
                    self.cached = snapshot.clone();
                    self.previous = snapshot;
                }
                Err(_) => {
                    self.library();
                    notice("Could not open the tab file");
                    return;
                }
            }
        }
        match cmd {
            "ready" if !self.ready => return self.start(),
            "pageQr" if self.ready => {
                let tab = &self.tabs[i];
                let page = (!tab.home && !tab.busy && tab.loaded).then_some(tab.url.as_str());
                if let Some(response) = crate::page_qr::reply(&m, self.active, page) {
                    tell(response);
                }
                return;
            }
            "syncTabs" => return self.sync(),
            "syncHistory" if self.ready => {
                return tell(self.history_revision.snapshot(&self.db.history))
            }
            "interfaceError" if self.test => {
                eprintln!("Shell test error: {} at {}", m["message"], m["line"]);
                native("finish", 0, "failed");
            }
            "finishCheck" if self.test => {
                if m["ok"] == true {
                    println!("Desktop smoke tests passed");
                    native("finish", 0, "ok")
                } else {
                    eprintln!("Desktop smoke test failed: {}", m["error"]);
                    native("finish", 0, "failed")
                }
            }
            "panel" => {
                self.panel = serde_json::from_value::<[i32; 4]>(m["rect"].clone())
                    .ok()
                    .filter(|r| r.iter().all(|v| (-100..=32000).contains(v)));
                self.size();
                return;
            }
            "dismiss" => {
                self.page_history.clear();
                self.panel = None;
                tell(json!({"kind":"dismiss"}));
                self.size();
                return;
            }
            "new" => return self.open(None),
            "newRight" => {
                if let Some(at) = m["id"].as_u64().and_then(|anchor| {
                    crate::tab_order::right_of(&self.tabs, anchor, |t| (t.id, t.pinned))
                }) {
                    self.open_at(at, None, false);
                }
                return;
            }
            "select" => return self.select_with(id, SyncMode::Selection),
            "close" => return self.close(id),
            "closeWindow" => native("quit", 0, ""),
            "next" | "prev" | "number" => {
                let target = match cmd {
                    "next" => (i + 1) % n,
                    "prev" => (i + n - 1) % n,
                    _ if id == 8 => n - 1,
                    _ => id as usize,
                };
                if target < n {
                    self.select_with(self.tabs[target].id, SyncMode::Selection);
                }
                return;
            }
            "duplicate" => {
                if let Some(t) = self.index(id).map(|j| &self.tabs[j]) {
                    self.open((!t.home).then(|| t.url.clone()));
                }
                return;
            }
            "pageHistory" | "jumpHistory" | "dismissPageHistory" => {
                return self.history_command(&m, i)
            }
            "recentTabs" => return tell(self.closed.list(&m)),
            "reopen" | "reopenRecent" => {
                if let Some(entry) = self.closed.reopen(&m, &self.tabs, self.seq + 1) {
                    self.open_at(entry.index, Some(entry.url), entry.pinned);
                }
                return;
            }
            "closeOthers" | "closeRight" | "closeMarked" => {
                let Some((fallback, removed)) =
                    crate::tab_order::take_batch(&mut self.tabs, self.active, &m, &mut self.closed)
                else {
                    return;
                };
                for t in removed.into_iter().rev() {
                    native("close", t.id, "");
                }
                if self.index(self.active).is_none() {
                    return self.select(fallback);
                }
            }
            "pinMarked" => {
                if !crate::tab_order::pin_marked(&mut self.tabs, &m, |t| &mut t.pinned) {
                    return;
                }
            }
            "togglePinned" => {
                if let Some(index) = self.index(id) {
                    crate::tab_order::toggle(&mut self.tabs, index, |t| &mut t.pinned);
                }
            }
            "move" | "moveLeft" | "moveRight" => {
                let Some((from, to)) =
                    crate::tab_order::move_single(&mut self.tabs, self.active, &m)
                else {
                    return;
                };
                return self.sync_with(SyncMode::Move { from, to });
            }
            "moveMarked" => {
                if !crate::tab_order::move_marked(&mut self.tabs, &m) {
                    return;
                }
            }
            "unloadTab" => {
                if !m["id"].as_u64().is_some_and(|id| self.unload(id, url)) {
                    return;
                }
            }
            "unloadBackground" => {
                if let Err(msg) =
                    crate::unload::background(&mut self.tabs, self.active, &m, Self::release_view)
                {
                    notice(msg);
                }
            }
            "mute" => {
                if let Some(j) = self.index(id) {
                    let t = &mut self.tabs[j];
                    t.muted = !t.muted;
                    native("mute", id, if t.muted { "1" } else { "0" });
                }
            }
            "saveSiteSearch" if self.ready => {
                let saved = crate::profile::save_site_search(&self.dir, &mut self.db, &m);
                if saved.is_ok() {
                    self.library();
                }
                tell(json!({"kind":"siteSearchResult","ok":saved.is_ok(),"error":saved.err()}));
                if saved == Ok(false) {
                    notice("Could not update the settings backup");
                }
                return;
            }
            "siteSearch" if self.ready => {
                match (
                    m["other"].as_bool(),
                    crate::site_search::resolve(&self.db.site_search, &m),
                ) {
                    (Some(true), Some(url)) => return self.open(Some(url)),
                    (Some(false), Some(url)) => return self.navigate(&url),
                    _ => notice("Check the search shortcut and try again."),
                }
            }
            "openBackground" if self.ready => {
                let Some(url) = background_url(&m, self.active) else {
                    return;
                };
                self.seq += 1;
                self.tabs.push(Tab {
                    home: false,
                    title: host_name(&url).unwrap_or_default(),
                    resumable: session::eligible(&url, None),
                    url,
                    ..Tab::new(self.seq)
                });
                // Keep the shell's current draft, panel and focused view intact.
                return self.sync_with(SyncMode::Insert(n));
            }
            "go" | "open" => {
                if let Some(s) = self.db.resolve_input(url) {
                    if cmd == "open" {
                        return self.open(Some(s));
                    }
                    return self.navigate(&s);
                } else {
                    notice("Enter an HTTP or HTTPS address or a search query")
                }
            }
            "goHome" if self.ready => {
                return match home_address(&self.db.home_url, self.test_origin.as_deref()) {
                    Ok(address) if address.is_empty() => {
                        self.tabs[i].home = true;
                        self.select_with(self.active, SyncMode::Update(i));
                    }
                    Ok(address) => self.navigate(&address),
                    Err(error) => notice(error),
                };
            }
            "back" if !self.current().home && !self.current().back => {
                self.tabs[i].home = true;
                return self.select_with(self.active, SyncMode::Update(i));
            }
            "forward" if self.current().home && !self.current().url.is_empty() => {
                self.tabs[i].home = false;
                return self.select_with(self.active, SyncMode::Update(i));
            }
            "retry" if self.ready => {
                let Some(ticket) = self.current().retry_token() else {
                    return;
                };
                if !crate::tab_state::retry_requested(&m, self.active, Some(ticket))
                    || !retry_page(id, ticket)
                {
                    return;
                }
                // Native page events are queued until this command returns.
                // Show Stop immediately, without an intermediate Reload.
                self.page_history.clear();
                self.tabs[i].retry = None;
                self.tabs[i].busy = true;
                return self.sync_with(SyncMode::Update(i));
            }
            "back" | "forward" | "reload" | "reloadBypass" | "stop"
                if !self.current().home && self.current().loaded =>
            {
                self.page_history.clear();
                native(cmd, self.active, "")
            }
            "find" if !self.current().home => self.action("find"),
            "print" if !self.test && !self.current().home => native("print", self.active, ""),
            "focusToolbar" | "focusMenu" | "focusContent" => return self.action(cmd),
            "focusPage" if !self.test && id == self.active && !self.current().home => {
                native("focus", id, "");
                return;
            }
            "findNext" | "findPrevious" if id == self.active && !self.current().home => {
                let query = m["query"].as_str().unwrap_or("");
                if !query.is_empty() && query.len() <= 2048 && !query.contains('\0') {
                    native(cmd, id, query);
                } else {
                    native("endFind", id, "");
                }
                return;
            }
            "endFind" => {
                native("endFind", id, "");
                return;
            }
            "findResult" if id == self.active && !self.current().home => {
                if let (Some(query), Some(found)) = (m["query"].as_str(), m["found"].as_bool()) {
                    tell(json!({"kind":"findResult","id":id,"query":query,"found":found}));
                }
                return;
            }
            "fullscreen" => native(cmd, self.active, ""),
            "zoom" if !self.current().home => {
                let z = m["value"].as_f64().unwrap_or(1.0).clamp(0.25, 5.0);
                self.tabs[i].zoom = z;
                self.tabs[i].resume_zoom = None;
                native("zoom", self.active, &z.to_string());
                if let Some(h) = host_name(&self.current().url) {
                    self.db.site_zoom.insert(h, z);
                    self.save();
                }
            }
            "downloadEvent" => {
                if let Some(event) = download_event(&m) {
                    tell(event);
                }
                return;
            }
            "cancelDownload" | "revealDownload" | "forgetDownload" => {
                if let Some(number) = download_id(&m) {
                    native(cmd, number, "");
                }
                return;
            }
            "address" | "settings" | "history" | "stars" | "tabs" | "about" | "menu"
            | "downloads" | "bookmarkAll" => self.action(cmd),
            "openFolder" | "openFolderBackground" => {
                let background = cmd == "openFolderBackground";
                if background && (!self.ready || m["id"].as_u64() != Some(self.active)) {
                    return;
                }
                let pages =
                    match crate::bookmarks::open_folder(&self.db.stars, self.revision.get(), &m) {
                        Ok(pages) => pages,
                        Err(error) => return notice(error),
                    };
                let first = self.seq + 1;
                self.tabs.reserve(pages.len());
                for page in pages {
                    self.seq += 1;
                    let mut tab = Tab::new(self.seq);
                    tab.home = false;
                    tab.title = page.title;
                    tab.url = page.url;
                    // Only the foreground page waits for a successful visit.
                    tab.resumable =
                        (background || tab.id != first) && session::eligible(&tab.url, None);
                    self.tabs.push(tab);
                }
                let mode = SyncMode::Append {
                    index: n,
                    background,
                };
                if background {
                    self.sync_with(mode)
                } else {
                    self.select_with(first, mode)
                }
                if let Some(group) = crate::bookmarks::opened_group(&m, first, self.seq) {
                    tell(group);
                }
                return;
            }
            "chooseBookmarkFile"
            | "confirmBookmarkImport"
            | "cancelBookmarkImport"
            | "exportBookmarkFile"
                if self.ready =>
            {
                if let Some(reply) = self.bookmark_transfer.handle(
                    &m,
                    self.revision.get(),
                    &self.dir,
                    &mut self.db,
                    |saving| {
                        if self.test {
                            // The self-test exports and reimports its own synthetic library.
                            Ok(Some(self.dir.join("smoke-bookmarks.html")))
                        } else {
                            crate::bookmark_transfer::choose_desktop(saving)
                        }
                    },
                ) {
                    if reply.refresh {
                        self.library();
                    }
                    tell(reply.message);
                }
                return;
            }
            "readingAdd" | "readingMark" | "readingRemove" if self.ready => {
                let tab = self.current();
                let link = (m["cmd"] == "readingAdd" && !tab.home && !tab.busy).then(|| tab.link());
                match crate::profile::change_reading(
                    &self.dir,
                    &mut self.db,
                    self.revision.get(),
                    &m,
                    link,
                ) {
                    Ok(backup) => tell(crate::shell::reading_saved(
                        &self.revision,
                        &self.db.reading,
                        backup,
                    )),
                    Err(error) => {
                        tell(json!({"kind":"readingResult","ok":false,"error":tr(error)}))
                    }
                }
                return;
            }
            "saveBookmark"
            | "saveAllBookmarks"
            | "saveMarkedBookmarks"
            | "renameFolder"
            | "moveFolder" => {
                let tabs = self.tabs.iter().map(crate::tab_state::Describe::describe);
                match crate::profile::change_bookmarks(
                    &self.dir,
                    &mut self.db,
                    self.revision.get(),
                    &m,
                    tabs,
                ) {
                    Ok((count, backup)) => {
                        self.library();
                        tell(
                            json!({"kind":"bookmarkResult","ok":true,"count":count,"backup":backup}),
                        );
                    }
                    Err(error) => {
                        tell(json!({"kind":"bookmarkResult","ok":false,"error":tr(error)}))
                    }
                }
                // The library update already refreshes bookmark indicators.
                // Editing folders or links never changes the tab strip.
                return;
            }
            "star" if !self.current().home => {
                let link = self.current().link();
                if let Some(j) = self.db.stars.iter().position(|t| t.url == link.url) {
                    self.db.stars.remove(j);
                    notice("Bookmark removed");
                } else {
                    self.db.stars.insert(0, link);
                    notice("Bookmark added");
                }
                self.save();
            }
            "unstar" => {
                let j = m["index"]
                    .as_u64()
                    .map(|x| x as usize)
                    .filter(|&j| self.db.stars.get(j).is_some_and(|l| l.url == url))
                    .or_else(|| self.db.stars.iter().position(|l| l.url == url));
                if let Some(j) = j {
                    self.db.stars.remove(j);
                    self.save();
                }
            }
            "removeHistoryMatches" => {
                match crate::profile::remove_matches(
                    &self.dir,
                    &mut self.db,
                    self.history_revision.current(),
                    &m,
                ) {
                    Ok(change) => {
                        self.page_history.clear();
                        self.closed.retain(|url| !change.forgotten.contains(url));
                        for t in &mut self.tabs {
                            if change.forgotten.contains(&t.url) {
                                t.resumable = false;
                            }
                        }
                        self.previous = self
                            .previous
                            .take()
                            .and_then(|s| s.without_matches(&change.forgotten));
                        self.library();
                        if !change.backup_ok {
                            notice("Could not save the profile or update its backup");
                        }
                    }
                    Err(error) => {
                        self.library();
                        notice(error);
                    }
                }
            }
            "forget" | "clearHistory" => {
                self.page_history.clear();
                let clear = cmd == "clearHistory";
                if clear && self.session_file == SessionFile::Unreadable {
                    self.session_file = SessionFile::NeedsWrite;
                }
                self.db.history.retain(|t| !clear && t.url != url);
                if clear {
                    self.closed.clear();
                } else {
                    self.closed.retain(|u| u != url);
                }
                for t in &mut self.tabs {
                    if clear || t.url == url {
                        t.resumable = false;
                    }
                }
                self.previous = if clear {
                    None
                } else {
                    self.previous.take().and_then(|p| p.without(url))
                };
                self.save();
            }
            "pin" => {
                if let Some(s) = self.db.resolve_input(url) {
                    let entry = Link::new(m["title"].as_str().unwrap_or(""), &s);
                    let old = m["old"].as_str().unwrap_or("");
                    if let Some(j) = self.db.pins.iter().position(|p| p.url == old || p.url == s) {
                        self.db.pins[j] = entry;
                    } else if self.db.pins.len() < 10 {
                        self.db.pins.push(entry);
                    }
                    self.save()
                } else {
                    notice("Check the shortcut address")
                }
            }
            "unpin" => {
                self.db.pins.retain(|t| t.url != url);
                self.save();
            }
            "toggleBar" => {
                self.db.show_bar = !self.db.show_bar;
                self.save();
                self.size();
            }
            "togglePins" => {
                self.db.show_pins = !self.db.show_pins;
                self.save();
            }
            "theme"
                if matches!(
                    val,
                    "light" | "dark" | "blue" | "green" | "violet" | "system"
                ) =>
            {
                self.db.theme = val.into();
                self.save()
            }
            "engine" if self.ready => {
                let result = crate::profile::save_engine(&self.dir, &mut self.db, &m);
                self.library();
                match result {
                    Ok(true) => (),
                    Ok(false) => notice("Could not update the settings backup"),
                    Err(message) => notice(message),
                }
            }
            "language" if matches!(val, "en" | "ru" | "es") => {
                self.db.locale = serde_json::from_value(m["value"].clone()).unwrap_or_default();
                self.language();
                self.save()
            }
            "setHome" if self.ready => {
                let saved = crate::profile::save_home(
                    &self.dir,
                    &mut self.db,
                    &m,
                    self.test_origin.as_deref(),
                );
                return match saved {
                    Ok(backup) => {
                        self.library();
                        tell(json!({"kind":"homeSaved","ok":true,"backup":backup}));
                    }
                    Err(error) => tell(json!({"kind":"homeSaved","ok":false,"error":error})),
                };
            }
            "startup" => {
                let backup = match crate::profile::save_startup(&self.dir, &mut self.db, &m, None) {
                    Ok(backup) => backup,
                    Err(error) if val == "pages" => {
                        return tell(json!({"kind":"startupResult","ok":false,"error":error}))
                    }
                    Err(_) => {
                        self.library();
                        return notice("Could not save the profile or update its backup");
                    }
                };
                if matches!(self.db.startup, Startup::New | Startup::Pages) {
                    self.previous = None;
                    if self.session_file == SessionFile::Unreadable {
                        self.session_file = SessionFile::NeedsWrite;
                    }
                }
                self.library();
                if val == "pages" {
                    tell(json!({"kind":"startupResult","ok":true}));
                }
                if !backup {
                    notice("Could not update the settings backup");
                }
            }
            "restoreTabs" | "discardTabs" => {
                if let Some(s) = self.previous.take() {
                    if cmd == "restoreTabs" {
                        return self.restore(s);
                    }
                }
            }
            _ => return,
        }
        self.sync()
    }
}

enum Event {
    Command(Value),
    Page(u64, String, String, bool, bool, bool, bool, u64),
}

thread_local! {
    static APP:RefCell<Option<App>>=const {RefCell::new(None)};
    static QUEUE:RefCell<VecDeque<Event>>=const {RefCell::new(VecDeque::new())};
    static BUSY:Cell<bool>=const {Cell::new(false)};
}

fn dispatch(event: Event) {
    QUEUE.with(|q| q.borrow_mut().push_back(event));
    if BUSY.replace(true) {
        return;
    }
    while let Some(e) = QUEUE.with(|q| q.borrow_mut().pop_front()) {
        APP.with(|cell| {
            if let Some(app) = cell.borrow_mut().as_mut() {
                match e {
                    Event::Command(v) => app.command(v),
                    Event::Page(id, u, t, b, p, f, v, r) => app.page(id, u, t, b, p, f, v, r),
                }
                app.checkpoint(false);
            }
        });
    }
    BUSY.set(false);
}
unsafe fn string(s: *const c_char) -> String {
    if s.is_null() {
        String::new()
    } else {
        CStr::from_ptr(s).to_string_lossy().into_owned()
    }
}

#[no_mangle]
unsafe extern "C" fn luma_command(s: *const c_char) {
    let s = string(s);
    if s.len() < 32768 {
        if let Ok(msg) = serde_json::from_str(&s) {
            dispatch(Event::Command(msg));
        }
    }
}

#[no_mangle]
unsafe extern "C" fn luma_page(
    id: u64,
    url: *const c_char,
    title: *const c_char,
    loading: i32,
    back: i32,
    forward: i32,
    visited: i32,
    retry: u64,
) {
    dispatch(Event::Page(
        id,
        string(url),
        string(title),
        loading != 0,
        back != 0,
        forward != 0,
        visited != 0,
        retry,
    ));
}

#[cfg(not(test))]
pub fn run() -> i32 {
    match start() {
        Ok(n) => n,
        Err(e) => {
            eprintln!("Luma could not start. {e}");
            1
        }
    }
}
#[cfg(not(test))]
fn start() -> Result<i32, Box<dyn std::error::Error>> {
    let test = std::env::args_os().any(|a| a == "--self-test");
    let dir = if test {
        let dir = std::env::temp_dir().join(format!(
            "luma-test-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)?
                .as_nanos()
        ));
        fs::create_dir(&dir)?;
        dir
    } else {
        let home = PathBuf::from(std::env::var_os("HOME").ok_or("Missing home directory")?);
        if cfg!(target_os = "macos") {
            home.join("Library/Application Support/LumaBrowser")
        } else {
            std::env::var_os("XDG_DATA_HOME")
                .map(PathBuf::from)
                .filter(|p| p.is_absolute())
                .unwrap_or_else(|| home.join(".local/share"))
                .join("luma-browser")
        }
    };
    fs::create_dir_all(&dir)?;
    let _lock = profile::acquire(&dir)?.ok_or("Luma is already running")?;
    let db = profile::open(&dir)?.library;
    let lang = CString::new(db.locale.web())?;
    let html = if test {
        CString::new(shell::smoke_html())?
    } else {
        CString::new(shell::interface_html())?
    };
    APP.with(|a| a.replace(Some(App::new(dir, db, test))));
    let status = unsafe { luma_run(html.as_ptr(), lang.as_ptr(), i32::from(test)) };
    APP.with(|a| {
        if let Some(mut app) = a.take() {
            if status == 0 {
                app.checkpoint(true)
            }
        }
    });
    Ok(status)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn downloads_expose_only_status_and_a_basename() {
        let mut msg = json!({"id":1,"state":"active","received":4,"total":0,
                             "name":"a \"b\".txt","path":"/temp/a","url":"http://example.test/"});
        let event = download_event(&msg).unwrap();
        assert!(event.get("url").is_none() && event.get("path").is_none());
        assert_eq!(event["name"], msg["name"]);
        for id in [
            Value::Null,
            json!(0),
            json!(-1),
            json!("1"),
            json!(1u64 << 53),
        ] {
            msg["id"] = id;
            assert!(download_event(&msg).is_none());
        }
        msg["id"] = json!(2);
        msg["state"] = json!("unknown");
        assert!(download_event(&msg).is_none());
        msg["state"] = json!("done");
        msg["name"] = json!("/temp/a");
        assert!(download_event(&msg).is_none());
    }

    fn order(app: &App) -> Vec<(u64, bool)> {
        app.tabs.iter().map(|t| (t.id, t.pinned)).collect()
    }

    fn background_tabs() -> App {
        let mut app = App::new(PathBuf::new(), Library::default(), true);
        app.tabs = (1..=5)
            .map(|id| Tab {
                loaded: true,
                home: false,
                pinned: id == 1,
                title: format!("Page {id}"),
                url: format!("https://example.org/{}", id % 2),
                muted: id == 2,
                resumable: true,
                back: true,
                forward: true,
                zoom: 1.25,
                ..Tab::new(id)
            })
            .collect();
        app.active = 3;
        app.seq = 5;
        app
    }

    fn messages(run: impl FnOnce()) -> Vec<Value> {
        assert!(TEST_MESSAGES
            .with(|cell| cell.replace(Some(Vec::new())))
            .is_none());
        run();
        TEST_MESSAGES.with(|cell| cell.take().unwrap())
    }

    #[test]
    fn retry_is_one_shot_and_scoped_to_the_active_failed_view() {
        let mut app = background_tabs();
        app.ready = true;
        let url = app.current().url.clone();
        let retry = json!({"cmd":"retry","id":3,"token":23});
        let failure = |app: &mut App, id, token| {
            let url = app.tabs[app.index(id).unwrap()].url.clone();
            messages(|| app.page(id, url, "".into(), false, true, true, false, token))
        };
        assert!(failure(&mut app, 2, 22)[0].get("retry").is_none());
        assert_eq!(failure(&mut app, 3, 23)[0]["retry"], 23);
        assert!(!app.current().resumable && app.db.history.is_empty());
        TEST_VIEWS.with(|cell| cell.replace(Some(Vec::new())));
        app.command(json!({"cmd":"retry","id":2,"token":22}));
        app.command(json!({"cmd":"retry","id":3,"token":22}));
        app.tabs[2].home = true;
        app.command(retry.clone());
        app.tabs[2].home = false;
        assert!(TEST_VIEWS.with(|cell| cell.borrow().as_ref().unwrap().is_empty()));
        TEST_RETRY_ACCEPTED.set(false);
        let rejected = messages(|| app.command(retry.clone()));
        TEST_RETRY_ACCEPTED.set(true);
        assert!(rejected.is_empty() && !app.current().busy);
        assert_eq!(app.current().retry_token(), Some(23));
        let accepted = messages(|| app.command(retry.clone()));
        assert_eq!(accepted[0]["kind"], "tabUpdated");
        assert_eq!(accepted[0]["tab"]["busy"], true);
        assert!(accepted[0].get("retry").is_none() && app.current().busy);
        app.command(retry);
        assert_eq!(
            TEST_VIEWS.with(|cell| cell.take().unwrap()),
            vec![json!(["retry", 3, "23"])]
        );
        assert_eq!(app.current().url, url);
        assert!(app.current().retry_token().is_none());
        assert_eq!(failure(&mut app, 3, 24)[0]["retry"], 24);
        app.page(3, url, "".into(), true, true, true, false, 24);
        assert!(app.current().retry_token().is_none());
        failure(&mut app, 3, 25);
        app.navigate("https://other.invalid/");
        assert_eq!(app.current().retry, None);
    }

    #[test]
    fn focus_actions_route_through_the_shell_without_resending_tabs() {
        let mut app = background_tabs();
        app.ready = true;
        app.test = false;
        assert!(TEST_VIEWS
            .with(|cell| cell.replace(Some(Vec::new())))
            .is_none());
        for cmd in ["focusToolbar", "focusMenu", "focusContent"] {
            let sent = messages(|| app.command(json!({"cmd":cmd})));
            assert_eq!(sent, [json!({"kind":"action","cmd":cmd})]);
        }
        app.command(json!({"cmd":"focusPage","id":2}));
        app.command(json!({"cmd":"focusPage","id":3}));
        app.tabs[2].home = true;
        app.command(json!({"cmd":"focusPage","id":3}));
        assert_eq!(
            TEST_VIEWS.with(|cell| cell.take().unwrap()),
            [
                json!(["focus", 0, ""]),
                json!(["focus", 0, ""]),
                json!(["focus", 0, ""]),
                json!(["focus", 3, ""]),
            ]
        );
    }

    #[test]
    fn page_qr_requires_a_loaded_current_page_and_leaves_history_untouched() {
        let mut app = background_tabs();
        let req = json!({"cmd":"pageQr","id":3,"request":1,"url":app.current().url});
        assert!(messages(|| app.command(req.clone())).is_empty());
        app.ready = true;
        let result = messages(|| app.command(req.clone()));
        assert_eq!(result.len(), 1);
        assert_eq!(result[0]["kind"], "pageQr");
        assert_eq!(result[0]["address"], "https://example.org/1");
        for (home, busy, loaded) in [
            (true, false, true),
            (false, true, true),
            (false, false, false),
        ] {
            let tab = &mut app.tabs[2];
            (tab.home, tab.busy, tab.loaded) = (home, busy, loaded);
            let unavailable = messages(|| app.command(req.clone()));
            assert_eq!(
                unavailable,
                [json!({"kind":"pageQr","id":3,"request":1,"error":"unavailable"})]
            );
        }
        assert!(app.db.history.is_empty());
    }

    #[test]
    fn history_callback_copies_exact_addresses_and_rejects_invalid_utf8() {
        fn collect(url: &[u8], title: &[u8]) -> Option<Entry> {
            let mut item = None;
            let url = CString::new(url).unwrap();
            let title = CString::new(title).unwrap();
            unsafe {
                push_history(
                    std::ptr::from_mut(&mut item).cast(),
                    url.as_ptr(),
                    title.as_ptr(),
                );
            }
            item
        }
        let raw = "https://Example.org:443/page?q=%2f#part";
        let entry = collect(raw.as_bytes(), "Résumé".as_bytes()).unwrap();
        assert_eq!(entry.url, raw);
        assert_eq!(entry.title, "Résumé");
        assert!(entry.key.is_none());
        assert!(collect(raw.as_bytes(), b"").unwrap().title.is_empty());
        assert!(collect(b"\xff", b"title").is_none());
        assert!(collect(raw.as_bytes(), b"\xff").is_none());
    }

    #[test]
    fn unavailable_page_history_returns_only_an_empty_reply() {
        let mut app = background_tabs();
        let original = app.current().url.clone();
        for (request, direction, loaded, home, busy) in [
            (1, "back", true, false, false), // No native history in a unit test.
            (2, "forward", true, false, true),
            (3, "back", false, false, false),
            (4, "forward", true, true, false),
        ] {
            let index = app.index(app.active).unwrap();
            let tab = &mut app.tabs[index];
            tab.loaded = loaded;
            tab.home = home;
            tab.busy = busy;
            let sent = messages(|| {
                app.command(
                    json!({"cmd":"pageHistory","requestId":request,"id":3,"direction":direction}),
                );
            });
            assert_eq!(
                sent,
                vec![json!({"kind":"pageHistory","requestId":request,"id":3,
                "direction":direction,"ok":false,"items":[]})]
            );
            assert!(messages(|| app.command(json!({"cmd":"dismissPageHistory",
                "requestId":request,"id":3,"direction":direction})))
            .is_empty());
            assert_eq!(app.current().id, 3);
            assert_eq!(app.current().url, original);
        }
    }

    #[test]
    fn page_history_is_revoked_on_switch_or_load_but_not_on_title_changes() {
        fn seed(app: &mut App, request: u64) -> Value {
            let current = app.current().url.clone();
            let mut message =
                json!({"cmd":"pageHistory","id":3,"requestId":request,"direction":"back"});
            let query = app.page_history.begin(&message, app.active).unwrap();
            let entries = [current.clone(), "https://example.org/previous".to_owned()]
                .into_iter()
                .map(|url| Entry {
                    url,
                    title: String::new(),
                    key: None,
                })
                .collect();
            assert!(matches!(
                app.page_history.finish(query, &current, entries),
                Response::Reply(_)
            ));
            message["cmd"] = json!("jumpHistory");
            message["offset"] = json!(-1);
            message
        }
        let mut app = background_tabs();
        let current = app.current().url.clone();
        let jump = seed(&mut app, 1);
        app.select(4);
        app.select(3);
        assert!(messages(|| app.command(jump)).is_empty());

        let jump = seed(&mut app, 2);
        app.page(
            3,
            current.clone(),
            "Updated".into(),
            false,
            true,
            true,
            false,
            0,
        );
        // The menu survives a title change. Rechecking its path against the
        // empty native test stub must yield a stale notice, never a URL load.
        let sent = messages(|| app.command(jump));
        assert_eq!(sent.len(), 1);
        assert_eq!(sent[0]["kind"], "notice");

        let jump = seed(&mut app, 3);
        app.page(
            3,
            current.clone(),
            String::new(),
            true,
            true,
            true,
            false,
            0,
        );
        assert!(messages(|| app.command(jump)).is_empty());
        assert_eq!(app.current().url, current);
        assert!(app.current().busy);
    }

    fn recent_list(app: &mut App) -> Value {
        let sent = messages(|| app.command(json!({"cmd":"recentTabs"})));
        assert_eq!(sent.len(), 1);
        assert_eq!(sent[0]["kind"], "recentTabs");
        sent.into_iter().next().unwrap()
    }

    #[test]
    fn recent_tabs_echo_only_safe_request_ids_without_changing_the_list() {
        let mut app = background_tabs();
        let list = recent_list(&mut app);
        for id in [1, (1u64 << 53) - 1] {
            let mut reply = list.clone();
            reply["requestId"] = json!(id);
            let sent = messages(|| app.command(json!({"cmd":"recentTabs","requestId":id})));
            assert_eq!(sent, vec![reply]);
        }
        for id in [json!(0), json!(1u64 << 53), json!("1")] {
            let sent = messages(|| app.command(json!({"cmd":"recentTabs","requestId":id})));
            assert_eq!(sent, vec![list.clone()]);
        }
    }

    #[test]
    fn recent_tabs_reopen_only_the_chosen_entry_and_keep_shortcut_order() {
        let mut app = background_tabs();
        let even = "https://example.org/0";
        let odd = "https://example.org/1";
        app.command(json!({"cmd":"close","id":2}));
        app.command(json!({"cmd":"closeRight","id":3,"targets":[4,5]}));
        let list = recent_list(&mut app);
        assert_eq!(list["urls"], json!([even, odd, even]));
        assert_eq!(list, recent_list(&mut app));
        let choice = json!({"cmd":"reopenRecent","revision":list["revision"],"index":1,
                            "url":"https://ignored.invalid/"});
        app.command(choice.clone());
        assert_eq!(app.active, 6);
        assert_eq!(app.current().url, odd);
        assert!(app.current().loaded);
        assert!(messages(|| app.command(choice)).is_empty());
        assert_eq!(app.tabs.len(), 3);
        assert_eq!(recent_list(&mut app)["urls"], json!([even, even]));
        app.command(json!({"cmd":"reopen"}));
        assert_eq!(app.active, 7);
        assert_eq!(app.current().url, even);
        assert_eq!(recent_list(&mut app)["urls"], json!([even]));
    }

    #[test]
    fn pinned_reopen_publishes_the_restored_position_in_the_first_snapshot() {
        let mut app = background_tabs();
        app.tabs[1].pinned = true;
        app.ready = true;
        app.sync();
        app.command(json!({"cmd":"close","id":1}));
        let list = recent_list(&mut app);
        let choice = json!({"cmd":"reopenRecent","revision":list["revision"],"index":0,
                            "pinned":false,"url":"https://ignored.invalid/"});
        let state = one_tab_update(&mut app, choice.clone());
        assert_eq!(state["kind"], "state");
        assert_eq!(state["active"], 6);
        assert_eq!(state["tabs"][0]["id"], 6);
        assert_eq!(state["tabs"][0]["pinned"], true);
        assert_eq!(state["tabs"][0]["url"], "https://example.org/1");
        assert_eq!(state["tabs"][0]["busy"], true);
        assert_eq!(state["reopen"], false);
        assert_eq!(
            order(&app),
            [(6, true), (2, true), (3, false), (4, false), (5, false)]
        );

        app.close(6);
        let newer = recent_list(&mut app);
        assert_eq!(list["urls"], newer["urls"]);
        assert_ne!(list["revision"], newer["revision"]);
        assert!(messages(|| app.command(choice)).is_empty());
        assert_eq!(recent_list(&mut app), newer);
        assert_eq!(app.seq, 6);
        app.command(json!({"cmd":"reopen"}));
        assert_eq!(app.active, 7);
        assert!(app.current().pinned);
        assert_eq!(app.index(7), Some(0));
    }

    #[test]
    fn reverse_batch_reopen_uses_fresh_ids_and_keeps_the_original_strip_order() {
        let mut app = background_tabs();
        for tab in &mut app.tabs {
            tab.url = format!("https://example.org/{}", tab.id);
        }
        let targets = marked_targets(&app, &[2, 3, 5]);
        app.ready = true;
        app.sync();
        app.command(json!({"cmd":"closeMarked","id":3,"targets":targets}));
        assert_eq!(order(&app), [(1, true), (4, false)]);
        for (index, old_id, fresh, position) in [(2, 5, 6, 2), (1, 3, 7, 1), (0, 2, 8, 1)] {
            let list = recent_list(&mut app);
            let update = one_tab_update(
                &mut app,
                json!({"cmd":"reopenRecent","revision":list["revision"],"index":index}),
            );
            assert_eq!(update["kind"], "tabInserted");
            assert_eq!(update["index"], position);
            assert_eq!(update["active"], fresh);
            assert_eq!(app.current().url, format!("https://example.org/{old_id}"));
        }
        assert_eq!(
            order(&app),
            [(1, true), (8, false), (7, false), (4, false), (6, false)]
        );
        assert!(app.closed.is_empty());
    }

    #[test]
    fn closing_home_with_forward_history_or_quitting_never_records_an_address() {
        let mut app = background_tabs();
        app.tabs[2].back = false;
        app.command(json!({"cmd":"back"}));
        assert!(app.current().home && !app.current().url.is_empty());
        app.close(3);
        assert!(app.closed.is_empty());
        app.tabs.truncate(1);
        app.active = 1;
        app.close(1);
        assert!(app.closed.is_empty());
    }

    #[test]
    fn history_commands_discard_all_closed_copies_and_invalidate_choices() {
        let dir = crate::profile::tests::Temp::new();
        let mut app = background_tabs();
        app.dir = dir.0.clone();
        let remove = "https://example.org/1";
        let keep = "https://example.org/0";
        for url in [remove, keep, remove] {
            app.open(Some(url.to_owned()));
            if url == remove {
                app.command(json!({"cmd":"togglePinned"}));
            }
            app.close(app.active);
        }
        let old = recent_list(&mut app);
        app.command(json!({"cmd":"forget","url":remove}));
        let updated = recent_list(&mut app);
        assert_eq!(updated["urls"], json!([keep]));
        app.command(json!({"cmd":"reopenRecent","revision":old["revision"],"index":0}));
        assert_eq!(recent_list(&mut app), updated);
        app.command(json!({"cmd":"clearHistory"}));
        let cleared = recent_list(&mut app);
        assert_eq!(cleared["urls"], json!([]));
        assert_ne!(cleared["revision"], updated["revision"]);
        assert!(messages(|| app.command(json!({"cmd":"reopen"}))).is_empty());
        assert_eq!(app.tabs.len(), 5);
    }

    #[test]
    fn partial_removal_retries_an_unreadable_session_without_opening_it() {
        let d = crate::profile::tests::Temp::new();
        let path = d.0.join("tabs.json");
        fs::create_dir(&path).unwrap();
        let mut app = App::new(d.0.clone(), Library::default(), true);
        app.db.startup = Startup::Continue;
        let urls = vec![
            "https://example.org/a".to_owned(),
            "https://example.org/b".to_owned(),
        ];
        app.db.history = urls.iter().map(|url| Link::new("Visit", url)).collect();
        app.start();
        let remove = |app: &mut App| {
            let revision = app.history_revision.current();
            app.command(
                json!({"cmd":"removeHistoryMatches", "historyRevision":revision, "indices":[0]}),
            );
            app.checkpoint(false);
        };
        remove(&mut app);
        assert_eq!(app.db.history.len(), 2);
        assert!(path.is_dir());
        fs::remove_dir(&path).unwrap();
        let saved = Snapshot {
            clean: true,
            active: Some(0),
            pinned: 1,
            urls,
        };
        session::store(&d.0, Some(&saved)).unwrap();
        remove(&mut app);
        assert_eq!(app.db.history.len(), 1);
        assert!(app.current().home);
        assert_eq!(app.tabs.len(), 1);
        let remaining = Snapshot::load(&d.0, Startup::Continue, None)
            .unwrap()
            .unwrap();
        assert_eq!(remaining.urls, ["https://example.org/b"]);
        assert_eq!(remaining.pinned, 0);
        app.checkpoint(true);
        assert!(!path.exists());
    }

    #[test]
    fn clear_history_retries_an_empty_checkpoint_after_read_failure() {
        let d = crate::profile::tests::Temp::new();
        let path = d.0.join("tabs.json");
        fs::create_dir(&path).unwrap();
        let mut app = App::new(d.0.clone(), Library::default(), true);
        app.db.startup = Startup::Continue;
        app.start();
        app.command(json!({"cmd":"clearHistory"}));
        app.checkpoint(false);
        assert!(app.session_file == SessionFile::WriteFailed);
        assert!(messages(|| app.checkpoint(false)).is_empty());
        fs::remove_dir(&path).unwrap();
        fs::write(&path, b"unreadable session").unwrap();
        app.checkpoint(true);
        assert!(app.session_file == SessionFile::Current);
        assert!(!path.exists());
    }

    #[test]
    fn filtered_history_skips_new_visits_and_keeps_unrelated_recovery() {
        let dir = crate::profile::tests::Temp::new();
        let mut app = background_tabs();
        app.dir = dir.0.clone();
        let address = |n: u64| format!("https://example.org/{n}");
        app.db.history = (0..=2).map(|n| Link::new("Test", &address(n))).collect();
        for i in 0..=2 {
            app.open(Some(address(i)));
            app.close(app.active);
        }
        let closed = recent_list(&mut app);
        app.previous = Some(Snapshot {
            clean: false,
            active: Some(1),
            pinned: 2,
            urls: vec![address(0), address(1), address(2)],
        });
        let snapshot = messages(|| app.library());
        assert_eq!(snapshot[0]["historyRevision"], 1);
        app.db.visit(Link::new("New visit", &address(3)));
        let visit = messages(|| app.save_visit());
        assert_eq!(visit[0]["historyRevision"], 2);
        assert_eq!(visit[0]["kind"], "historyPush");
        assert_eq!(visit[0]["visit"]["url"], address(3));
        assert!(visit[0].get("history").is_none());
        app.ready = true;
        let full = messages(|| app.command(json!({"cmd":"syncHistory"})));
        assert_eq!(full.len(), 1);
        assert_eq!(
            full[0],
            json!({"kind":"historyUpdated","historyRevision":2,"history":app.db.history})
        );
        let remove = |revision| json!({"cmd":"removeHistoryMatches", "historyRevision":revision, "indices":[1,3]});
        app.command(remove(1));
        assert_eq!(app.db.history.len(), 4);
        assert_eq!(recent_list(&mut app), closed);
        assert_eq!(app.previous.as_ref().unwrap().urls.len(), 3);
        assert!(app.tabs.iter().all(|t| t.resumable));
        let revision = app.history_revision.current();
        app.command(remove(revision));
        let stored = crate::profile::open(&dir.0).unwrap().library;
        assert_eq!(
            stored
                .history
                .iter()
                .map(|l| l.url.clone())
                .collect::<Vec<_>>(),
            vec![address(3), address(1)]
        );
        assert_eq!(app.tabs.len(), 5);
        assert!(app
            .tabs
            .iter()
            .all(|t| t.loaded && (t.resumable == (t.url == address(1)))));
        let remaining = recent_list(&mut app);
        assert_eq!(remaining["urls"], json!([address(1)]));
        assert_ne!(remaining["revision"], closed["revision"]);
        let recovery = app.previous.as_ref().unwrap();
        assert_eq!(recovery.urls, vec![address(1)]);
        assert_eq!(recovery.pinned, 1);
        assert_eq!(recovery.active, Some(0));
        assert!(!recovery.clean);
        app.command(remove(revision));
        assert_eq!(app.db.history.len(), 2);
    }

    fn one_tab_update(app: &mut App, cmd: Value) -> Value {
        let mut updates = messages(|| app.command(cmd))
            .into_iter()
            .filter(|m| m.get("revision").is_some());
        let update = updates.next().unwrap();
        assert!(updates.next().is_none());
        update
    }

    #[test]
    fn accelerators_before_ready_and_complex_changes_use_full_rows() {
        let mut app = background_tabs();
        app.sync();
        let early = messages(|| app.command(json!({"cmd":"next"})));
        assert_eq!(early[1]["kind"], "state");
        assert_eq!(early[1]["revision"], 2);
        let moved = messages(|| app.command(json!({"cmd":"moveLeft","id":5})));
        assert_eq!(moved[0]["kind"], "state");
        assert_eq!(moved[0]["tabs"][3]["id"], 5);
        for cmd in [
            json!({"cmd":"new"}),
            json!({"cmd":"close","id":6}),
            json!({"cmd":"go","url":"https://example.org/new"}),
        ] {
            assert_eq!(one_tab_update(&mut app, cmd)["kind"], "state");
        }
        app.ready = true;
        for cmd in [
            json!({"cmd":"togglePinned","id":3}),
            json!({"cmd":"closeRight","id":2,"targets":[5,4]}),
        ] {
            assert_eq!(one_tab_update(&mut app, cmd)["kind"], "state");
        }
    }

    #[test]
    fn submitting_an_address_and_crossing_home_only_replace_the_active_row() {
        let mut app = background_tabs();
        app.ready = true;
        app.sync();
        app.command(json!({"cmd":"newRight","id":2}));
        let before = order(&app);
        let url = "https://example.org/article?q=1#end";
        assert!(TEST_VIEWS
            .with(|cell| cell.replace(Some(Vec::new())))
            .is_none());
        let go = one_tab_update(&mut app, json!({"cmd":"go","url":url}));
        let home = one_tab_update(&mut app, json!({"cmd":"back"}));
        let forward = one_tab_update(&mut app, json!({"cmd":"forward"}));
        // The page is still loading behind Home. Going forward must not reload it.
        assert_eq!(
            TEST_VIEWS.with(|cell| cell.take().unwrap()),
            [
                json!(["load", 6, url]),
                json!(["select", 6, ""]),
                json!(["focus", 6, ""]),
                json!(["select", 0, ""]),
                json!(["focus", 0, ""]),
                json!(["select", 6, ""]),
                json!(["focus", 6, ""]),
            ]
        );
        for (message, revision, local) in [(&go, 3, false), (&home, 4, true), (&forward, 5, false)]
        {
            assert_eq!(message["kind"], "tabUpdated");
            assert_eq!(message["revision"], revision);
            assert_eq!(message["active"], 6);
            assert_eq!(message["index"], 2);
            assert_eq!(message["tab"]["id"], 6);
            assert_eq!(message["tab"]["url"], if local { "" } else { url });
            assert_eq!(message["tab"]["busy"], !local);
            assert_eq!(message["tab"]["sleeping"], false);
            assert_eq!(message["home"], local);
            assert_eq!(message["back"], !local);
            assert_eq!(message["forward"], local);
            assert!(message.get("tabs").is_none());
        }
        let full = one_tab_update(&mut app, json!({"cmd":"syncTabs"}));
        assert_eq!(full["kind"], "state");
        assert_eq!(full["revision"], 6);
        assert_eq!(full["tabs"][2], forward["tab"]);
        assert_eq!(order(&app), before);
        assert!(app.db.history.is_empty());
    }

    #[test]
    fn single_tab_changes_publish_one_row_or_removal_with_the_final_selection() {
        let mut app = background_tabs();
        // The compact insertion protocol is only used for unpinned tabs.
        app.tabs[0].pinned = false;
        app.ready = true;
        app.sync();
        let right = messages(|| app.command(json!({"cmd":"newRight","id":1})));
        assert_eq!(right.len(), 3);
        assert_eq!(right[0]["kind"], "dismiss");
        assert_eq!(right[1]["kind"], "tabInserted");
        assert_eq!(right[1]["revision"], 2);
        assert_eq!(right[1]["count"], 6);
        assert_eq!(right[1]["index"], 1);
        assert_eq!(right[1]["active"], 6);
        assert_eq!(right[1]["home"], true);
        assert_eq!(right[1]["tab"]["url"], "");
        assert_eq!(right[1]["tab"]["pinned"], false);
        assert_eq!(right[2]["cmd"], "address");

        let duplicate = one_tab_update(&mut app, json!({"cmd":"duplicate","id":1}));
        assert_eq!(duplicate["kind"], "tabInserted");
        assert_eq!(duplicate["revision"], 3);
        assert_eq!(duplicate["index"], 6);
        assert_eq!(duplicate["tab"]["id"], 7);
        assert_eq!(duplicate["tab"]["url"], "https://example.org/1");
        assert_eq!(duplicate["tab"]["busy"], true);
        assert_eq!(duplicate["tab"]["sleeping"], false);
        assert_eq!(duplicate["tab"]["pinned"], false);
        assert!(duplicate.get("tabs").is_none());

        // Closing in the background leaves the busy active tab untouched.
        let closed = messages(|| app.command(json!({"cmd":"close","id":1})));
        assert_eq!(
            closed,
            [
                json!({"kind":"tabRemoved","revision":4,"index":0,"count":6,"id":1,
                "active":7,"home":false,"back":true,"forward":false,"max":false,
                "full":false,"recovery":0,"zoom":100,"reopen":true})
            ]
        );
        let warm = one_tab_update(&mut app, json!({"cmd":"close"}));
        assert_eq!(warm["kind"], "tabRemoved");
        assert_eq!(warm["revision"], 5);
        assert_eq!(warm["index"], 5);
        assert_eq!(warm["id"], 7);
        assert_eq!(warm["count"], 5);
        assert_eq!(warm["active"], 5);
        assert_eq!(warm["zoom"], 125);
        assert!(messages(|| app.page(
            7,
            String::new(),
            String::new(),
            false,
            false,
            false,
            true,
            0
        ))
        .is_empty());

        let reopened = one_tab_update(&mut app, json!({"cmd":"reopen"}));
        assert_eq!(reopened["kind"], "tabInserted");
        assert_eq!(reopened["revision"], 6);
        assert_eq!(reopened["reopen"], true);
        let recent = recent_list(&mut app);
        let chosen = one_tab_update(
            &mut app,
            json!({"cmd":"reopenRecent","revision":recent["revision"],"index":0}),
        );
        assert_eq!(chosen["kind"], "tabInserted");
        assert_eq!(chosen["active"], 9);
        assert_eq!(chosen["reopen"], false);
        let new = one_tab_update(&mut app, json!({"cmd":"new"}));
        assert_eq!(new["kind"], "tabInserted");
        assert_eq!(new["index"], 7);
        let open = one_tab_update(&mut app, json!({"cmd":"open","url":"example.org/test"}));
        assert_eq!(open["kind"], "tabInserted");
        assert_eq!(open["tab"]["url"], "https://example.org/test");
        let home = one_tab_update(&mut app, json!({"cmd":"close"}));
        assert_eq!(home["kind"], "tabRemoved");
        assert_eq!(home["active"], new["active"]);
        assert_eq!(home["home"], true);
    }

    #[test]
    fn closing_into_a_cold_neighbor_publishes_the_wake_in_a_full_snapshot() {
        let mut app = background_tabs();
        app.tabs[3].loaded = false;
        app.ready = true;
        app.sync();
        let next = one_tab_update(&mut app, json!({"cmd":"close","id":3}));
        assert_eq!(next["kind"], "state");
        assert_eq!(next["revision"], 2);
        assert_eq!(next["active"], 4);
        assert_eq!(next["tabs"][2]["id"], 4);
        assert_eq!(next["tabs"][2]["sleeping"], false);
        assert_eq!(next["tabs"][2]["busy"], true);
        assert_eq!(next["tabs"].as_array().unwrap().len(), 4);
    }

    #[test]
    fn closing_onto_a_loading_neighbor_only_removes_the_closed_row() {
        // The selected neighbor is to the right, or to the left at the end.
        for active in [3, 5] {
            let mut app = background_tabs();
            app.active = active;
            app.tabs[3].busy = true;
            app.ready = true;
            let mut base = one_tab_update(&mut app, json!({"cmd":"syncTabs"}));
            assert!(TEST_VIEWS
                .with(|cell| cell.replace(Some(Vec::new())))
                .is_none());
            let next = one_tab_update(&mut app, json!({"cmd":"close","id":active}));
            assert_eq!(
                TEST_VIEWS.with(|cell| cell.take().unwrap()),
                [
                    json!(["close", active, ""]),
                    json!(["select", 4, ""]),
                    json!(["focus", 4, ""])
                ]
            );
            assert_eq!(next["kind"], "tabRemoved");
            assert_eq!(next["revision"], 2);
            assert_eq!(next["active"], 4);
            assert_eq!(next["count"], 4);
            assert_eq!(next["id"], active);
            assert!(next.get("tabs").is_none() && app.current().busy);
            let index = next["index"].as_u64().unwrap() as usize;
            assert_eq!(
                base["tabs"].as_array_mut().unwrap().remove(index)["id"],
                active
            );
            let full = one_tab_update(&mut app, json!({"cmd":"syncTabs"}));
            assert_eq!(full["tabs"], base["tabs"]);
            for key in [
                "active", "home", "back", "forward", "zoom", "reopen", "retry",
            ] {
                assert_eq!(full[key], next[key]);
            }
        }
    }

    fn geometry(run: impl FnOnce()) -> Vec<Value> {
        assert!(TEST_GEOMETRY
            .with(|cell| cell.replace(Some(Vec::new())))
            .is_none());
        run();
        TEST_GEOMETRY.with(|cell| cell.take().unwrap())
    }

    #[test]
    fn shell_geometry_initializes_once_and_skips_unchanged_switches() {
        let mut home = App::new(PathBuf::new(), Library::default(), true);
        assert_eq!(
            geometry(|| home.size()),
            [json!(["height", 88, "0"]), json!(["panel", 0, ""])]
        );
        assert!(geometry(|| home.size()).is_empty());

        let mut app = background_tabs();
        app.ready = true;
        assert_eq!(
            geometry(|| app.size()),
            [json!(["height", 88, "88"]), json!(["panel", 0, ""])]
        );
        let calls = geometry(|| {
            app.command(json!({"cmd":"next"}));
            app.command(json!({"cmd":"select","id":4}));
            app.command(json!({"cmd":"dismiss"}));
            app.command(json!({"cmd":"panel","rect":null}));
        });
        assert_eq!(app.active, 4);
        assert!(calls.is_empty());

        app.tabs[1].home = true;
        assert_eq!(geometry(|| app.select(2)), [json!(["height", 88, "0"])]);
        app.db.show_bar = true;
        assert_eq!(geometry(|| app.size()), [json!(["height", 120, "0"])]);
        assert_eq!(geometry(|| app.select(3)), [json!(["height", 120, "120"])]);
    }

    #[test]
    fn shell_geometry_tracks_resized_and_shifted_panels_independently() {
        let mut app = background_tabs();
        app.size();
        let panel = |rect: [i32; 4]| json!({"cmd":"panel","rect":rect});
        let calls = geometry(|| {
            app.command(panel([10, 80, 200, 300]));
            app.command(panel([10, 80, 200, 300]));
            app.command(panel([30, 80, 220, 300]));
            app.command(panel([30, 80, 220, 250]));
            app.command(json!({"cmd":"dismiss"}));
            app.command(json!({"cmd":"dismiss"}));
        });
        assert_eq!(
            calls,
            [
                json!(["height", 88, "300"]),
                json!(["panel", 0, "10,80,200,300"]),
                json!(["panel", 0, "30,80,220,300"]),
                json!(["height", 88, "250"]),
                json!(["panel", 0, "30,80,220,250"]),
                json!(["height", 88, "88"]),
                json!(["panel", 0, ""]),
            ]
        );
    }

    #[test]
    fn explicit_warm_switches_dismiss_and_send_one_selection() {
        let mut app = background_tabs();
        app.ready = true;
        let first = messages(|| app.command(json!({"cmd":"syncTabs"})));
        assert_eq!(first.len(), 1);
        assert_eq!(first[0]["kind"], "state");
        assert_eq!(first[0]["revision"], 1);
        assert_eq!(first[0]["tabs"].as_array().unwrap().len(), 5);
        for (cmd, active) in [
            (json!({"cmd":"select","id":4}), 4),
            (json!({"cmd":"next"}), 5),
            (json!({"cmd":"next"}), 1),
            (json!({"cmd":"prev"}), 5),
            (json!({"cmd":"number","id":1}), 2),
            (json!({"cmd":"number","id":8}), 5),
        ] {
            let sent = messages(|| app.command(cmd));
            assert_eq!(
                sent,
                [
                    json!({"kind":"dismiss"}),
                    json!({"kind":"selection","revision":1,"active":active,"home":false,
                        "back":true,"forward":true,"max":false,"full":false,"recovery":0,
                        "zoom":125,"reopen":false})
                ]
            );
        }
        let refreshed = messages(|| app.command(json!({"cmd":"syncTabs"})));
        assert_eq!(refreshed.len(), 1);
        assert_eq!(refreshed[0]["revision"], 2);
        assert_eq!(refreshed[0]["active"], 5);
        assert_eq!(refreshed[0]["tabs"], first[0]["tabs"]);
        assert_eq!(app.revision.get(), 0);
    }

    fn assert_activation(update: &Value, previous: &Value, revision: u64, index: usize) {
        assert_eq!(previous["sleeping"], true);
        assert_eq!(previous["busy"], false);
        let mut expected = previous.clone();
        expected["sleeping"] = json!(false);
        expected["busy"] = json!(true);
        assert_eq!(update["kind"], "tabActivated");
        assert_eq!(update["revision"], revision);
        assert_eq!(update["index"], index);
        assert_eq!(update["active"], previous["id"]);
        assert_eq!(update["home"], false);
        assert_eq!(update["back"], true);
        assert_eq!(update["tab"], expected);
        assert!(update.get("tabs").is_none());
    }

    #[test]
    fn startup_restores_full_rows_then_cold_selection_only_sends_the_activated_row() {
        let dir = crate::profile::tests::Temp::new();
        let mut app = App::new(dir.0.clone(), Library::default(), false);
        let ready = messages(|| app.command(json!({"cmd":"ready"})));
        assert_eq!(ready.iter().filter(|m| m["kind"] == "state").count(), 1);
        assert!(!ready.iter().any(|m| m["kind"] == "selection"));
        let restored = messages(|| {
            app.restore(Snapshot {
                clean: true,
                active: None,
                pinned: 0,
                urls: vec![
                    "https://example.org/one".into(),
                    "https://example.org/two".into(),
                ],
            })
        });
        assert_eq!(restored[1]["kind"], "state");
        assert_eq!(restored[1]["revision"], 2);
        assert_eq!(restored[1]["tabs"][1]["sleeping"], true);
        let wake = messages(|| app.command(json!({"cmd":"next"})));
        assert_eq!(wake.len(), 2);
        assert_eq!(wake[0]["kind"], "dismiss");
        assert_activation(&wake[1], &restored[1]["tabs"][1], 3, 1);
        let home = messages(|| app.command(json!({"cmd":"prev"})));
        assert_eq!(home[1]["kind"], "selection");
        assert_eq!(home[1]["revision"], 3);
        assert_eq!(home[1]["home"], true);
        assert_eq!(home[2]["cmd"], "address");
        assert!(TEST_VIEWS
            .with(|cell| cell.replace(Some(Vec::new())))
            .is_none());
        let pending = messages(|| app.command(json!({"cmd":"number","id":1})));
        let id = app.active;
        assert_eq!(
            TEST_VIEWS.with(|cell| cell.take().unwrap()),
            [json!(["select", id, ""]), json!(["focus", id, ""])]
        );
        assert_eq!(pending[0]["kind"], "dismiss");
        assert_eq!(pending[1]["kind"], "selection");
        assert_eq!(pending[1]["revision"], 3);
        assert_eq!(pending[1]["active"], wake[1]["active"]);
        assert!(app.current().busy && pending[1].get("tabs").is_none());
        let url = app.current().url.clone();
        let failed = messages(|| app.page(id, url, "".into(), false, false, false, false, 23));
        assert_eq!(failed[0]["kind"], "tabUpdated");
        assert_eq!(failed[0]["revision"], 4);
        assert_eq!(failed[0]["retry"], 23);
        assert_eq!(failed[0]["tab"]["busy"], false);
        let full = one_tab_update(&mut app, json!({"cmd":"syncTabs"}));
        assert_eq!(full["tabs"][1], failed[0]["tab"]);
        assert_eq!(full["retry"], failed[0]["retry"]);
    }

    #[test]
    fn waking_a_muted_pinned_tab_keeps_its_row_and_the_next_sync_is_authoritative() {
        let mut app = background_tabs();
        app.ready = true;
        app.tabs[0].loaded = false;
        app.tabs[0].muted = true;
        app.tabs[0].forward = false;
        app.tabs[0].resume_zoom = Some(1.25);
        let base = one_tab_update(&mut app, json!({"cmd":"syncTabs"}));
        let activated = one_tab_update(&mut app, json!({"cmd":"number","id":0}));
        assert_activation(&activated, &base["tabs"][0], 2, 0);
        assert_eq!(activated["tab"]["mute"], true);
        assert_eq!(activated["tab"]["pinned"], true);
        assert_eq!(activated["forward"], false);
        assert_eq!(activated["zoom"], 125);
        let recovery = one_tab_update(&mut app, json!({"cmd":"syncTabs"}));
        assert_eq!(recovery["kind"], "state");
        assert_eq!(recovery["revision"], 3);
        assert_eq!(recovery["active"], 1);
        assert_eq!(recovery["tabs"][0], activated["tab"]);
        assert_eq!(recovery["tabs"][1], base["tabs"][1]);
    }

    #[test]
    fn background_page_updates_use_the_current_slot_only_after_startup() {
        let mut app = background_tabs();
        let update = |app: &mut App, id| {
            messages(|| {
                app.page(
                    id,
                    "https://example.org/new".into(),
                    "Loading".into(),
                    true,
                    false,
                    false,
                    false,
                    0,
                )
            })
        };
        app.sync();
        let early = update(&mut app, 5);
        assert_eq!(early[0]["kind"], "state");
        assert_eq!(early[0]["revision"], 2);
        app.ready = true;
        let moved = messages(|| app.command(json!({"cmd":"moveRight","id":2})));
        assert_eq!(
            moved,
            [json!({"kind":"tabMoved","revision":3,"from":1,"to":2,
            "id":2,"target":3,"active":3,"home":false,"back":true,"forward":true,
            "max":false,"full":false,"recovery":0,"zoom":125,"reopen":false})]
        );
        let change = update(&mut app, 2);
        assert_eq!(change.len(), 1);
        assert_eq!(change[0]["kind"], "tabUpdated");
        assert_eq!(change[0]["revision"], 4);
        assert_eq!(change[0]["index"], 2);
        assert_eq!(change[0]["active"], 3);
        assert_eq!(change[0]["forward"], true);
        assert_eq!(change[0]["tab"]["id"], 2);
        assert_eq!(change[0]["tab"]["busy"], true);
        let snapshot = messages(|| app.command(json!({"cmd":"syncTabs"})));
        assert_eq!(snapshot[0]["revision"], 5);
        assert_eq!(snapshot[0]["tabs"][2], change[0]["tab"]);

        app.command(json!({"cmd":"close","id":2}));
        app.command(json!({"cmd":"unloadTab","id":4,"url":"https://example.org/0"}));
        assert!(!app.tabs[app.index(4).unwrap()].loaded);
        assert!(update(&mut app, 2).is_empty());
        assert!(update(&mut app, 4).is_empty());
    }

    #[test]
    fn queued_page_updates_and_mutations_replace_the_selection_base() {
        let dir = crate::profile::tests::Temp::new();
        let mut app = background_tabs();
        app.dir = dir.0.clone();
        app.db.startup = Startup::Continue;
        app.ready = true;
        app.sync();
        assert!(APP.with(|a| a.replace(Some(app))).is_none());
        // Simulate callbacks deferred by the native reentrancy guard.
        QUEUE.with(|q| {
            q.borrow_mut().extend([
                Event::Command(json!({"cmd":"select","id":2})),
                Event::Page(
                    2,
                    "https://example.org/0".into(),
                    "Updated".into(),
                    false,
                    true,
                    false,
                    false,
                    0,
                ),
                Event::Command(json!({"cmd":"next"})),
                Event::Command(json!({"cmd":"mute","id":2})),
            ]);
        });
        let sent = messages(|| dispatch(Event::Command(json!({"cmd":"prev"}))));
        drop(APP.with(|a| a.take()));
        let updates: Vec<_> = sent.iter().filter(|m| m["kind"] != "dismiss").collect();
        assert_eq!(updates.len(), 5);
        for (message, (kind, revision)) in updates.iter().zip([
            ("selection", 1),
            ("tabUpdated", 2),
            ("selection", 2),
            ("state", 3),
            ("selection", 3),
        ]) {
            assert_eq!(message["kind"], kind);
            assert_eq!(message["revision"], revision);
        }
        assert_eq!(updates[1]["index"], 1);
        assert_eq!(updates[1]["tab"]["id"], 2);
        assert_eq!(updates[1]["tab"]["title"], "Updated");
        assert_eq!(updates[1]["forward"], false);
        assert!(updates[1].get("tabs").is_none());
        assert_eq!(updates[3]["tabs"][1]["mute"], false);
        assert_eq!(updates[4]["forward"], false);
        let saved = Snapshot::load(&dir.0, Startup::Continue, None)
            .unwrap()
            .unwrap();
        assert_eq!(saved.active, Some(1));
        assert_eq!(saved.urls.len(), 5);
    }

    fn unload_request(app: &App, ids: &[u64]) -> Value {
        let targets: Vec<_> = ids
            .iter()
            .map(|id| json!({"id":id,"url":app.tabs[app.index(*id).unwrap()].url}))
            .collect();
        json!({"cmd":"unloadBackground","id":app.active,"targets":targets})
    }

    #[test]
    fn unload_background_rejects_the_whole_stale_plan_before_release() {
        let mut app = background_tabs();
        let request = unload_request(&app, &[2, 4]);
        let mut invalid = vec![
            unload_request(&app, &[]),
            unload_request(&app, &[2, 1]), // pinned
            unload_request(&app, &[2, 3]), // active
            unload_request(&app, &[2, 2]), // duplicate
        ];
        for bad in [json!(null), json!("3"), json!(5), json!(-1)] {
            let mut changed = request.clone();
            changed["id"] = bad;
            invalid.push(changed);
        }
        for bad in [
            json!({"id":99,"url":"https://example.org/0"}),
            json!({"id":4}),
            json!({"id":4,"url":"https://example.org/changed"}),
            json!({"id":"4","url":"https://example.org/0"}),
        ] {
            let mut changed = request.clone();
            changed["targets"][1] = bad;
            invalid.push(changed);
        }
        for msg in invalid {
            let result = crate::unload::background(&mut app.tabs, app.active, &msg, |_, _| {
                panic!("Native release before validating the complete request")
            });
            assert!(result.is_err());
        }
        app.tabs[3].busy = true;
        app.command(request.clone());
        app.tabs[3].busy = false;
        app.tabs[3].home = true;
        app.command(request.clone());
        app.tabs[3].home = false;
        app.tabs[3].loaded = false;
        app.command(request);
        app.tabs[3].loaded = true;
        for url in [
            "file:///private",
            "https://user@example.org/",
            "https://ex\nample.org/",
        ] {
            app.tabs[3].url = url.into();
            app.command(unload_request(&app, &[2, 4]));
        }
        assert!(app.tabs.iter().all(|t| t.loaded));
        assert_eq!(app.active, 3);
    }

    #[test]
    fn unload_background_stops_in_confirmed_order_on_native_refusal() {
        let mut app = background_tabs();
        let request = unload_request(&app, &[4, 2, 5]);
        let mut calls = Vec::new();
        let result = crate::unload::background(&mut app.tabs, app.active, &request, |tab, url| {
            calls.push(tab.id);
            tab.id != 2 && App::release_view(tab, url)
        });
        assert_eq!(calls, [4, 2]);
        assert_eq!(result, Err("Some tabs could not be unloaded."));
        assert!(app.tabs.iter().all(|t| t.loaded == (t.id != 4)));
        assert_eq!(app.active, 3);
    }

    #[test]
    fn unload_background_preserves_tabs_and_purges_only_released_views() {
        let mut app = background_tabs();
        let initial = order(&app);
        let request = unload_request(&app, &[4, 2]); // Distinct tabs at the same address.
        QUEUE.with(|q| {
            let mut q = q.borrow_mut();
            q.push_back(Event::Command(json!({"cmd":"select","id":4})));
            for id in [4, 2, 5] {
                q.push_back(Event::Page(
                    id,
                    String::new(),
                    "Old".into(),
                    true,
                    true,
                    true,
                    false,
                    0,
                ));
                q.push_back(Event::Command(json!({"cmd":"findResult","id":id})));
            }
        });
        app.command(request);
        assert_eq!(order(&app), initial);
        assert_eq!(app.active, 3);
        assert!(app.closed.is_empty());
        for id in [2, 4] {
            app.page(
                id,
                "https://late.invalid/".into(),
                "Late".into(),
                true,
                true,
                true,
                false,
                0,
            );
            let tab = &app.tabs[app.index(id).unwrap()];
            assert!(!tab.loaded && !tab.busy && !tab.back && !tab.forward);
            assert!(tab.resumable && !tab.home);
            assert_eq!(tab.muted, id == 2);
            assert_eq!(tab.url, "https://example.org/0");
            assert_eq!(tab.title, format!("Page {id}"));
            assert_eq!(tab.resume_zoom, Some(1.25));
        }
        for id in [1, 3, 5] {
            let tab = &app.tabs[app.index(id).unwrap()];
            assert!(tab.loaded && tab.back && tab.forward && tab.resume_zoom.is_none());
        }
        let mut queued = QUEUE.with(|q| q.take());
        let Some(Event::Command(select)) = queued.pop_front() else {
            panic!("Pending selection was lost")
        };
        assert!(matches!(queued.pop_front(), Some(Event::Page(5, ..))));
        assert!(matches!(queued.pop_front(), Some(Event::Command(m)) if m["id"] == 5));
        assert!(queued.is_empty());
        app.command(select);
        assert_eq!(app.active, 4);
        assert!(app.current().loaded && app.current().busy);
        assert!(!app.tabs[1].loaded);
    }

    #[test]
    fn unload_rejects_stale_or_ineligible_tabs() {
        let mut app = App::new(PathBuf::new(), Library::default(), false);
        let url = "https://example.org/docs";
        let request = json!({"cmd":"unloadTab","id":2,"url":url});
        app.command(json!({"cmd":"open","url":url}));
        app.command(json!({"cmd":"select","id":1}));
        app.command(request.clone()); // Still loading.
        assert!(app.tabs[1].loaded);
        app.page(2, url.into(), "Title".into(), false, false, false, false, 0);
        app.command(json!({"cmd":"select","id":2}));
        app.command(request.clone()); // Active.
        assert!(app.tabs[1].loaded);
        app.command(json!({"cmd":"select","id":1}));
        for id in [json!(null), json!(99), json!("2"), json!(-1), json!(1)] {
            app.command(json!({"cmd":"unloadTab","id":id,"url":url}));
        }
        app.command(json!({"cmd":"unloadTab","id":2}));
        app.command(json!({"cmd":"unloadTab","id":2,"url":"https://example.org/old"}));
        app.tabs[1].pinned = true;
        app.command(request.clone());
        app.tabs[1].pinned = false;
        app.tabs[1].home = true;
        app.command(request);
        app.tabs[1].home = false;
        for unsafe_url in ["file:///docs", "https://user@example.org/"] {
            app.tabs[1].url = unsafe_url.into();
            assert!(!app.unload(2, unsafe_url));
        }
        assert!(app.tabs[1].loaded);
        assert_eq!(app.active, 1);
        assert_eq!(app.tabs[1].title, "Title");
    }

    #[test]
    fn unload_keeps_metadata_and_ignores_old_view_reports_until_reselected() {
        let mut app = App::new(PathBuf::new(), Library::default(), false);
        let url = "https://example.org/docs";
        app.command(json!({"cmd":"open","url":url}));
        app.page(2, url.into(), "Docs".into(), false, true, true, false, 0);
        app.tabs[1].zoom = 1.25;
        app.tabs[1].muted = true;
        app.tabs[1].resumable = true;
        app.command(json!({"cmd":"new"}));
        let initial = order(&app);
        QUEUE.with(|q| {
            let mut q = q.borrow_mut();
            q.push_back(Event::Command(json!({"cmd":"select","id":2})));
            q.push_back(Event::Page(
                2,
                url.into(),
                "Old".into(),
                true,
                true,
                true,
                false,
                0,
            ));
            q.push_back(Event::Command(json!({"cmd":"findResult","id":2})));
            q.push_back(Event::Command(json!({"cmd":"downloadEvent","id":2})));
        });
        app.command(json!({"cmd":"unloadTab","id":2,"url":url}));
        assert!(!app.unload(2, url));
        app.page(2, url.into(), "Late".into(), true, true, true, false, 0);
        let tab = &app.tabs[1];
        assert!(!tab.loaded && !tab.busy && !tab.back && !tab.forward);
        assert!(tab.muted && tab.resumable && !tab.home);
        assert_eq!((tab.title.as_str(), tab.url.as_str()), ("Docs", url));
        assert_eq!(tab.zoom, 1.25);
        assert_eq!(order(&app), initial);
        assert_eq!(app.active, 3);
        assert!(app.closed.is_empty());
        let mut queued = QUEUE.with(|q| q.take());
        let Some(Event::Command(select)) = queued.pop_front() else {
            panic!("Expected pending selection")
        };
        app.command(select);
        assert_eq!(app.active, 2);
        assert!(app.current().loaded && app.current().busy && app.current().muted);
        assert_eq!(app.current().resume_zoom, Some(1.25));
        assert!(
            matches!(queued.pop_front(), Some(Event::Command(m)) if m["cmd"] == "downloadEvent")
        );
        assert!(queued.is_empty());
    }

    #[test]
    fn explicit_bad_tab_ids_never_fall_back_to_the_active_tab() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.command(json!({"cmd":"new"}));
        app.command(json!({"cmd":"new"}));
        app.command(json!({"cmd":"select","id":2}));
        let initial = order(&app);
        app.command(json!({"cmd":"newRight"}));
        for id in [json!(null), json!("2"), json!(-1), json!(1.5), json!(99)] {
            for cmd in ["moveLeft", "moveRight", "newRight"] {
                app.command(json!({"cmd":cmd,"id":id}));
                assert_eq!(order(&app), initial);
                assert_eq!(app.active, 2);
                assert_eq!(app.seq, 3);
            }
        }
    }

    #[test]
    fn single_moves_keep_selection_and_send_one_compact_message() {
        let mut app = background_tabs();
        app.tabs[1].loaded = false;
        app.ready = true;
        app.sync();
        for (cmd, revision, from, to, id, target) in [
            (json!({"cmd":"move","id":2,"to":5}), 2, 1, 4, 2, 5),
            (json!({"cmd":"move","id":2,"to":3}), 3, 4, 1, 2, 3),
            (json!({"cmd":"moveLeft"}), 4, 2, 1, 3, 2),
            (json!({"cmd":"moveRight"}), 5, 1, 2, 3, 2),
        ] {
            let sent = messages(|| app.command(cmd));
            assert_eq!(
                sent,
                [
                    json!({"kind":"tabMoved","revision":revision,"from":from,"to":to,
                "id":id,"target":target,"active":3,"home":false,"back":true,"forward":true,
                "max":false,"full":false,"recovery":0,"zoom":125,"reopen":false})
                ]
            );
            assert_eq!(app.index(id), Some(to));
            assert!(!app.tabs[app.index(2).unwrap()].loaded);
        }
        for cmd in [
            json!({"cmd":"move","id":2,"to":2}),
            json!({"cmd":"move","id":1,"to":2}),
            json!({"cmd":"move","id":"3","to":2}),
            json!({"cmd":"move","to":2}),
            json!({"cmd":"move","id":2,"to":null}),
            json!({"cmd":"moveLeft","id":2}),
            json!({"cmd":"moveRight","id":5}),
        ] {
            assert!(messages(|| app.command(cmd)).is_empty());
        }
        let selected = messages(|| app.command(json!({"cmd":"select","id":4})));
        assert_eq!(selected[1]["kind"], "selection");
        assert_eq!(selected[1]["revision"], 5);
    }

    #[test]
    fn background_open_publishes_one_sleeper_and_only_loads_it_on_selection() {
        for home in [false, true] {
            let mut app = background_tabs();
            app.ready = true;
            app.tabs[2].home = home;
            app.panel = Some([10, 20, 300, 400]);
            app.sync();
            assert!(TEST_VIEWS
                .with(|cell| cell.replace(Some(Vec::new())))
                .is_none());
            let sent = messages(|| {
                app.command(json!({"cmd":"openBackground","id":3,
                    "url":"https://EXAMPLE.org:443/reading"}))
            });
            let url = "https://example.org/reading";
            assert_eq!(sent.len(), 1);
            assert_eq!(sent[0]["kind"], "tabInserted");
            assert_eq!(sent[0]["revision"], 2);
            assert_eq!(sent[0]["active"], 3);
            assert_eq!(sent[0]["home"], home);
            assert_eq!(sent[0]["index"], 5);
            assert_eq!(sent[0]["count"], 6);
            assert_eq!(
                sent[0]["tab"],
                json!({"id":6,"url":url,"title":"example.org","busy":false,
                    "sleeping":true,"pinned":false,"mute":false,"icon":""})
            );
            assert!(sent[0].get("tabs").is_none());
            assert_eq!(app.active, 3);
            assert_eq!(app.panel, Some([10, 20, 300, 400]));
            assert!(app.current().loaded && app.current().forward);
            assert_eq!(app.current().url, "https://example.org/1");
            assert!(app.tabs[5].resumable && !app.tabs[5].loaded);
            assert!(TEST_VIEWS.with(|cell| cell.borrow().as_ref().unwrap().is_empty()));

            let wake = messages(|| app.command(json!({"cmd":"select","id":6})));
            assert_eq!(
                TEST_VIEWS.with(|cell| cell.take().unwrap()),
                [
                    json!(["load", 6, url]),
                    json!(["select", 6, ""]),
                    json!(["focus", 6, ""])
                ]
            );
            assert_activation(&wake[1], &sent[0]["tab"], 3, 5);
            assert!(app.current().loaded && app.current().busy);
            assert!(app.db.history.is_empty());
        }
    }

    #[test]
    fn background_open_rejects_missing_stale_or_unsafe_targets() {
        let mut app = background_tabs();
        let url = "https://example.org/page";
        let request = json!({"cmd":"openBackground","id":3,"url":url});
        assert!(messages(|| app.command(request.clone())).is_empty());
        app.ready = true;
        for invalid in [
            json!({"cmd":"openBackground","url":url}),
            json!({"cmd":"openBackground","id":3}),
            json!({"cmd":"openBackground","id":"3","url":url}),
            json!({"cmd":"openBackground","id":2,"url":url}),
            json!({"cmd":"openBackground","id":99,"url":url}),
            json!({"cmd":"openBackground","id":3,"url":17}),
        ] {
            assert!(messages(|| app.command(invalid)).is_empty());
        }
        for bad in [
            "",
            "search terms",
            "example.org",
            "javascript:alert(1)",
            "file:///tmp/doc",
            "https://user@example.org/",
            "https://example.org/a\nb",
        ] {
            let mut invalid = request.clone();
            invalid["url"] = json!(bad);
            assert!(messages(|| app.command(invalid)).is_empty());
        }
        assert_eq!((app.active, app.seq, app.tabs.len()), (3, 5, 5));
        assert!(app.db.history.is_empty());
    }

    #[test]
    fn background_open_preserves_full_addresses_but_checkpoints_only_eligible_pages() {
        let dir = crate::profile::tests::Temp::new();
        let mut app = App::new(dir.0.clone(), Library::default(), false);
        app.db.startup = Startup::Continue;
        app.start();
        let urls = [
            "https://example.org/article",
            "https://example.org/search?q=x#part",
            "http://example.org/article",
        ];
        for url in urls {
            app.command(json!({"cmd":"openBackground","id":1,"url":url}));
        }
        assert_eq!(app.active, 1);
        assert!(app.current().home && !app.current().loaded);
        assert!(app.tabs[1..].iter().map(|t| t.url.as_str()).eq(urls));
        assert!(app.tabs[1..]
            .iter()
            .all(|t| !t.loaded && !t.busy && !t.home));
        app.checkpoint(false);
        assert_eq!(app.cached.as_ref().unwrap().urls, [urls[0]]);
    }

    #[test]
    fn adjacent_commands_preserve_sleeping_tabs_and_select_only_new_tabs() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.restore(Snapshot {
            clean: true,
            active: Some(3),
            pinned: 2,
            urls: (1..=4)
                .map(|i| format!("https://example.org/{i}"))
                .collect(),
        });
        app.command(json!({"cmd":"moveRight","id":2}));
        app.command(json!({"cmd":"moveLeft"}));
        assert_eq!(order(&app), [(3, true), (2, true), (5, false), (4, false)]);
        assert_eq!(app.active, 5);
        app.command(json!({"cmd":"moveRight"}));
        assert_eq!(order(&app), [(3, true), (2, true), (4, false), (5, false)]);
        assert_eq!(app.active, 5);

        app.command(json!({"cmd":"newRight","id":3}));
        assert_eq!(app.active, 6);
        assert_eq!(app.index(6), Some(2));
        assert!(app.current().home && !app.current().pinned);
        app.command(json!({"cmd":"newRight","id":4}));
        assert_eq!(app.active, 7);
        assert_eq!(app.index(7), Some(4));
        assert!(app.current().home && !app.current().pinned);
        app.command(json!({"cmd":"new"}));
        assert_eq!(app.tabs.last().unwrap().id, app.active);
        assert!(app.tabs.iter().all(|t| t.loaded == (t.id == 5)));
    }

    fn marked_targets(app: &App, ids: &[u64]) -> Vec<Value> {
        use crate::tab_state::Describe;
        ids.iter()
            .map(|&id| {
                let row = app.tabs[app.index(id).unwrap()].describe();
                json!({"id":id,"pinned":row.pinned,"url":row.url})
            })
            .collect()
    }

    #[test]
    fn marked_moves_send_full_rows_without_selecting_or_waking_pages() {
        let mut app = background_tabs();
        app.tabs[1].pinned = true;
        app.tabs[3].loaded = false;
        app.tabs[4].home = true;
        app.ready = true;
        app.sync();
        let targets = marked_targets(&app, &[2, 4, 5]);
        let left = json!({"cmd":"moveMarked","direction":"left","targets":targets});
        let step = messages(|| app.command(left.clone()));
        assert_eq!(step.len(), 1);
        assert_eq!(step[0]["kind"], "state");
        assert_eq!(step[0]["revision"], 2);
        assert_eq!(
            order(&app),
            [(2, true), (1, true), (4, false), (5, false), (3, false)]
        );
        assert!(messages(|| app.command(left)).is_empty());

        let targets = marked_targets(&app, &[4, 5]);
        let drag =
            messages(|| app.command(json!({"cmd":"moveMarked","id":5,"to":3,"targets":targets})));
        assert_eq!(drag.len(), 1);
        assert_eq!(drag[0]["kind"], "state");
        assert_eq!(drag[0]["revision"], 3);
        assert_eq!(
            order(&app),
            [(2, true), (1, true), (3, false), (4, false), (5, false)]
        );
        assert_eq!(app.active, 3);
        assert!(app.tabs[0].muted && !app.tabs[3].loaded && app.tabs[4].home);
    }

    #[test]
    fn marked_pins_keep_both_partitions_stable_without_waking_pages() {
        let mut app = background_tabs();
        app.tabs[3].home = true;
        app.tabs[4].loaded = false;
        let targets = marked_targets(&app, &[1, 3, 4, 5]);
        assert_eq!(targets[2]["url"], "");
        let pin = json!({"cmd":"pinMarked","pinned":true,"targets":targets});
        let sent = messages(|| app.command(pin.clone()));
        assert_eq!(sent.len(), 1);
        assert_eq!(sent[0]["kind"], "state");
        assert_eq!(
            order(&app),
            [(1, true), (3, true), (4, true), (5, true), (2, false)]
        );
        assert!(messages(|| app.command(pin)).is_empty());
        let targets = marked_targets(&app, &[1, 4, 2]);
        app.command(json!({"cmd":"pinMarked","pinned":false,"targets":targets}));
        assert_eq!(
            order(&app),
            [(3, true), (5, true), (1, false), (4, false), (2, false)]
        );
        assert_eq!(app.active, 3);
        assert!(!app.tabs[1].loaded);
        assert!(app.tabs[3].home && !app.tabs[3].url.is_empty());
        assert!(app.tabs[4].muted && app.closed.is_empty());
    }

    #[test]
    fn marked_close_preserves_the_active_tab_or_wakes_only_the_nearest_survivor() {
        for (ids, next) in [
            (vec![2, 4], 3),
            (vec![3], 4),
            (vec![3, 4], 2),
            (vec![2, 3, 4, 5], 1),
        ] {
            let mut app = background_tabs();
            for t in &mut app.tabs {
                t.url = format!("https://example.org/{}", t.id);
                t.loaded = t.id == app.active;
            }
            let targets = marked_targets(&app, &ids);
            let close = json!({"cmd":"closeMarked","id":app.active,"targets":targets});
            let sent = messages(|| app.command(close.clone()));
            assert_eq!(sent.iter().filter(|m| m["kind"] == "state").count(), 1);
            assert_eq!(app.active, next);
            assert!(app.tabs.iter().all(|t| t.loaded == (t.id == next)));
            let kept: Vec<_> = (1..=5)
                .filter(|i| !ids.contains(i))
                .map(|id| (id, id == 1))
                .collect();
            assert_eq!(order(&app), kept);
            let urls: Vec<_> = targets.iter().map(|t| &t["url"]).collect();
            assert_eq!(recent_list(&mut app)["urls"], json!(urls));
            assert!(messages(|| app.command(close)).is_empty());
        }
    }

    #[test]
    fn malformed_or_stale_marks_never_apply_a_partial_operation() {
        let mut app = background_tabs();
        let original = order(&app);
        let valid = marked_targets(&app, &[2, 4]);
        let mut invalid = vec![
            json!([]),
            json!(marked_targets(&app, &[2, 2])),
            json!(marked_targets(&app, &[4, 2])),
        ];
        for (key, value) in [
            ("id", json!(9)),
            ("id", json!("4")),
            ("url", json!("https://changed.invalid/")),
            ("url", Value::Null),
            ("pinned", json!(true)),
            ("pinned", json!(0)),
        ] {
            let mut stale = json!(valid);
            stale[1][key] = value;
            invalid.push(stale);
        }
        for targets in invalid {
            assert!(messages(|| {
                app.command(json!({"cmd":"pinMarked","pinned":true,"targets":targets}));
                app.command(json!({"cmd":"closeMarked","id":3,"targets":targets}));
                app.command(json!({"cmd":"moveMarked","direction":"right","targets":targets}));
                app.command(json!({"cmd":"moveMarked","id":2,"to":5,"targets":targets}));
            })
            .is_empty());
        }
        let pinned = marked_targets(&app, &[1, 2]);
        assert!(messages(|| {
            app.command(json!({"cmd":"pinMarked","pinned":"true","targets":valid}));
            app.command(json!({"cmd":"closeMarked","id":3,"targets":pinned}));
            app.command(json!({"cmd":"closeMarked","id":5,"targets":valid}));
            app.command(json!({"cmd":"closeMarked","targets":valid}));
            app.command(json!({"cmd":"moveMarked","direction":"up","targets":valid}));
            app.command(
                json!({"cmd":"moveMarked","direction":"right","id":2,"to":3,"targets":valid}),
            );
            app.command(json!({"cmd":"moveMarked","direction":null,"id":2,"to":3,"targets":valid}));
            app.command(json!({"cmd":"moveMarked","id":2,"to":99,"targets":valid}));
            app.command(json!({"cmd":"moveMarked","id":2,"to":"3","targets":valid}));
            app.command(json!({"cmd":"moveMarked","id":2,"targets":valid}));
        })
        .is_empty());
        assert_eq!(order(&app), original);
        app.tabs[0].pinned = false;
        let all = marked_targets(&app, &[1, 2, 3, 4, 5]);
        assert!(
            messages(|| app.command(json!({"cmd":"closeMarked","id":3,"targets":all}))).is_empty()
        );
        assert_eq!(app.tabs.len(), 5);
        assert_eq!(app.active, 3);
        assert!(app.closed.is_empty());
    }

    #[test]
    fn pinning_and_dragging_preserve_selection_and_sleeping_tabs() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.restore(Snapshot {
            clean: true,
            active: Some(3),
            pinned: 2,
            urls: (1..=4)
                .map(|i| format!("https://example.org/{i}"))
                .collect(),
        });
        app.command(json!({"cmd":"move","id":3,"to":2}));
        app.command(json!({"cmd":"move","id":5,"to":4}));
        app.command(json!({"cmd":"move","id":3,"to":4}));
        app.command(json!({"cmd":"move","id":4,"to":3}));
        assert_eq!(order(&app), [(3, true), (2, true), (5, false), (4, false)]);

        app.command(json!({"cmd":"togglePinned","id":4}));
        app.command(json!({"cmd":"togglePinned","id":3}));
        assert_eq!(order(&app), [(2, true), (4, true), (3, false), (5, false)]);
        assert_eq!(app.active, 5);
        assert!(app.tabs.iter().all(|t| t.loaded == (t.id == 5)));

        app.command(json!({"cmd":"duplicate","id":2}));
        assert_eq!(app.current().url, "https://example.org/1");
        assert!(!app.current().pinned);
        app.command(json!({"cmd":"new"}));
        assert!(!app.current().pinned);
    }

    #[test]
    fn recovery_merges_pinned_tabs_and_saves_only_eligible_pages() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.db.startup = Startup::Continue;
        app.start();
        app.command(json!({"cmd":"togglePinned","id":1}));
        app.command(json!({"cmd":"new"}));
        let urls = vec![
            "https://example.org/a".into(),
            "https://example.org/b".into(),
        ];
        app.previous = Some(Snapshot {
            clean: false,
            active: None,
            pinned: 1,
            urls: urls.clone(),
        });
        app.command(json!({"cmd":"restoreTabs"}));
        assert_eq!(order(&app), [(1, true), (3, true), (2, false), (4, false)]);
        assert_eq!(app.active, 2);
        assert!(app.tabs.iter().all(|t| !t.loaded));

        let query = "https://example.org/search?q=private";
        app.command(json!({"cmd":"open","url":query}));
        app.page(5, query.into(), String::new(), false, false, false, true, 0);
        app.command(json!({"cmd":"togglePinned","id":5}));
        app.command(json!({"cmd":"select","id":4}));
        app.checkpoint(true);
        let saved = Snapshot::load(&d.0, Startup::Continue, None)
            .unwrap()
            .unwrap();
        assert_eq!(saved.urls, urls);
        assert_eq!(saved.active, Some(1));
        assert_eq!(saved.pinned, 1);

        let mut restored = App::new(d.0.clone(), Library::default(), false);
        restored.db.startup = Startup::Continue;
        restored.start();
        assert_eq!(order(&restored), [(2, true), (3, false)]);
        assert_eq!(restored.current().url, urls[1]);
        assert!(!restored.tabs[0].loaded);
        assert!(restored.current().loaded);
    }

    #[test]
    fn rename_folder_publishes_one_snapshot_before_success_and_rejects_stale_edits() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        let mut link = Link::new("Original", "https://example.org/");
        link.group = "other".into();
        link.folders = vec!["Work".into(), "Notes".into()];
        app.db.stars = vec![link.clone(), link];
        app.start();
        let mut m = json!({"cmd":"renameFolder","revision":app.revision.get(),"count":2,
            "folder":{"group":"other","folders":["Work","Notes"]},"name":"Drafts"});
        let saved = messages(|| app.command(m.clone()));
        assert_eq!(saved[0]["kind"], "library");
        assert_eq!(saved[0]["revision"], 2);
        assert_eq!(
            saved[0]["data"]["stars"][1]["folders"],
            json!(["Work", "Drafts"])
        );
        assert_eq!(
            saved[1],
            json!({"kind":"bookmarkResult","ok":true,"count":2,"backup":true})
        );

        // Same count and still-existing path, but confirmed before the rename.
        m["folder"]["folders"] = json!(["Work"]);
        m["name"] = json!("Outdated");
        let stale = messages(|| app.command(m));
        assert_eq!(
            stale[0],
            json!({"kind":"bookmarkResult","ok":false,
            "error":tr("This folder no longer exists")})
        );
        assert_eq!(app.revision.get(), 2);
        assert_eq!(app.db.stars[0].folders, ["Work", "Drafts"]);
        assert_eq!(order(&app), [(1, false)]);
    }

    #[test]
    fn site_shortcuts_use_the_confirmed_template_and_never_fall_back_to_web_search() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.start();
        let template = "https://library.invalid/search?q=%s&lang=en";
        let sites = json!([{"keyword":"books","template":template}]);
        let save = json!({"cmd":"saveSiteSearch","previous":[],"sites":sites});
        let sent = messages(|| app.command(save.clone()));
        assert_eq!(sent.len(), 2);
        assert_eq!(sent[0]["kind"], "library");
        assert_eq!(sent[0]["data"]["site_search"], sites);
        assert_eq!(sent[1]["kind"], "siteSearchResult");
        assert_eq!(sent[1]["ok"], true);
        let stale = messages(|| app.command(save));
        assert_eq!(stale.len(), 1);
        assert_eq!(stale[0]["ok"], false);

        let mut search = json!({"cmd":"siteSearch","keyword":"books","template":template,
            "query":"C++ & Rust #1","other":false,"url":"https://ignored.invalid/"});
        for (key, value) in [
            ("template", json!("https://other.invalid/?q=%s")),
            ("keyword", json!("missing")),
            ("other", json!(1)),
            ("query", json!(" ")),
        ] {
            let mut invalid = search.clone();
            invalid[key] = value;
            let sent = messages(|| app.command(invalid));
            assert_eq!(sent[0]["kind"], "notice");
            assert!(app.current().home);
            assert_eq!(app.tabs.len(), 1);
        }
        app.command(search.clone());
        assert_eq!(app.tabs.len(), 1);
        let actual = url::Url::parse(&app.current().url).unwrap();
        assert_eq!(actual.host_str(), Some("library.invalid"));
        let params: std::collections::HashMap<_, _> = actual.query_pairs().collect();
        assert_eq!(params["q"], "C++ & Rust #1");
        assert_eq!(params["lang"], "en");

        search["other"] = json!(true);
        app.command(search.clone());
        assert_eq!(app.tabs.len(), 2);
        assert_eq!(app.current().url, actual.as_str());
        app.command(json!({"cmd":"saveSiteSearch","previous":sites,"sites":[]}));
        let rejected = messages(|| app.command(search));
        assert_eq!(rejected[0]["kind"], "notice");
        assert_eq!(app.tabs.len(), 2);
        assert!(app.db.site_search.is_empty());
    }

    #[test]
    fn reading_edits_send_only_the_confirmed_list_and_reject_replays() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.db.stars = vec![Link::new("Other", "https://example.org/"); 5000];
        app.start();
        let url = "https://read.invalid/one";
        app.tabs[0].url = url.into();
        app.tabs[0].title = "Trusted".into();
        let add = json!({"cmd":"readingAdd","revision":app.revision.get(),"url":url});
        assert_eq!(messages(|| app.command(add.clone()))[0]["ok"], false);
        app.tabs[0].home = false;
        app.tabs[0].loaded = true;
        app.tabs[0].busy = true;
        assert_eq!(messages(|| app.command(add.clone()))[0]["ok"], false);
        app.tabs[0].busy = false;
        let saved = messages(|| app.command(add));
        assert_eq!(saved.len(), 1);
        assert_eq!(
            saved[0],
            json!({"kind":"readingResult","revision":2,"ok":true,
            "entries":app.db.reading,"backup":true})
        );
        assert_eq!(saved[0]["entries"][0]["title"], "Trusted");
        assert!(saved[0].to_string().len() < 512);
        let mut mark = json!({"cmd":"readingMark","revision":1,"url":url,"read":true});
        let stale = messages(|| app.command(mark.clone()));
        assert_eq!(stale.len(), 1);
        assert_eq!(stale[0]["ok"], false);
        assert!(!app.db.reading[0].read);
        assert_eq!(app.revision.get(), 2);
        mark["revision"] = json!(2);
        assert_eq!(
            messages(|| app.command(mark))[0]["entries"][0]["read"],
            true
        );
        let remove = json!({"cmd":"readingRemove","revision":3,"url":url});
        let sent = messages(|| app.command(remove));
        assert_eq!(sent.len(), 1);
        assert_eq!(sent[0]["entries"], json!([]));
        assert_eq!(app.revision.get(), 4);
        assert_eq!(app.db.stars.len(), 5000);
        assert_eq!(order(&app), [(1, false)]);
    }

    #[test]
    fn moving_a_folder_publishes_the_order_first_and_rejects_stale_reversals() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        for name in ["Read", "Work"] {
            let mut link = Link::new(name, "https://example.org/");
            link.folders.push(name.into());
            app.db.stars.push(link);
        }
        app.start();
        let mut m = json!({"cmd":"moveFolder","revision":app.revision.get(),"count":1,
            "folder":{"group":"bookmark_bar","folders":["Read"]},
            "direction":"down","neighbor":"Work"});
        let saved = messages(|| app.command(m.clone()));
        assert_eq!(saved.len(), 2);
        assert_eq!(saved[0]["kind"], "library");
        assert_eq!(saved[0]["revision"], 2);
        assert_eq!(saved[0]["data"]["stars"][0]["title"], "Work");
        assert_eq!(
            saved[1],
            json!({"kind":"bookmarkResult","ok":true,"count":1,"backup":true})
        );

        m["direction"] = json!("up");
        let stale = messages(|| app.command(m));
        assert_eq!(stale.len(), 1);
        assert_eq!(
            stale[0],
            json!({"kind":"bookmarkResult","ok":false,
            "error":tr("This folder no longer exists")})
        );
        assert_eq!(app.revision.get(), 2);
        assert_eq!(app.db.stars[0].title, "Work");
        assert_eq!(order(&app), [(1, false)]);
    }

    #[test]
    fn open_folder_rejects_bad_urls_and_stale_same_size_edits_before_creating_tabs() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        for url in ["https://example.org/a", "file:///local"] {
            let mut link = Link::new("Original", url);
            link.folders.push("Work".into());
            app.db.stars.push(link);
        }
        app.start();
        let m = json!({"cmd":"openFolder","revision":app.revision.get(),"count":2,
            "folder":{"group":"bookmark_bar","folders":["Work"]}});
        let mut background = m.clone();
        background["cmd"] = json!("openFolderBackground");
        background["id"] = json!(1);
        app.command(m.clone());
        app.command(background.clone());
        assert_eq!(order(&app), [(1, false)]);
        assert_eq!(app.seq, 1);

        app.command(
            json!({"cmd":"saveBookmark","index":1,"original":app.db.stars[1],
            "title":"Edited","url":"https://example.org/b"}),
        );
        assert_eq!(app.revision.get(), 2);
        assert_eq!(app.db.stars.len(), 2);
        app.command(m);
        app.command(background);
        assert_eq!(app.active, 1);
        assert_eq!(order(&app), [(1, false)]);
        assert_eq!(app.seq, 1);
    }

    #[test]
    fn background_folder_requires_a_ready_shell_exact_active_id_and_count() {
        let mut app = background_tabs();
        let mut link = Link::new("Original", "https://example.org/a");
        link.folders.push("Work".into());
        app.db.stars = vec![link];
        app.library();
        let mut m = json!({"cmd":"openFolderBackground","revision":app.revision.get(),
            "folder":{"group":"bookmark_bar","folders":["Work"]},"count":1,"id":3});
        assert!(messages(|| app.command(m.clone())).is_empty());
        app.ready = true;
        for id in [json!(0), json!(2), json!(99), json!("3"), Value::Null] {
            m["id"] = id;
            assert!(messages(|| app.command(m.clone())).is_empty());
        }
        m.as_object_mut().unwrap().remove("id");
        assert!(messages(|| app.command(m.clone())).is_empty());
        m["id"] = json!(3);
        m["count"] = json!(2);
        let stale = messages(|| app.command(m));
        assert_eq!(stale[0]["kind"], "notice");
        assert_eq!((app.active, app.seq, app.tabs.len()), (3, 5, 5));
    }

    #[test]
    fn background_folder_preserves_the_active_view_and_defers_every_load() {
        for home in [false, true] {
            let mut app = background_tabs();
            app.ready = true;
            app.panel = Some([10, 20, 300, 400]);
            app.tabs[2].home = home;
            let first = "https://example.org/a";
            let second = "https://example.org/b?private";
            let mut link = Link::new("One", first);
            link.folders.push("Work".into());
            let mut nested = Link::new("Two", second);
            nested.folders = vec!["Work".into(), "Nested".into()];
            app.db.stars = vec![link.clone(), nested, link];
            app.library();
            app.sync();
            assert!(TEST_VIEWS
                .with(|cell| cell.replace(Some(Vec::new())))
                .is_none());
            let sent = messages(|| {
                app.command(json!({"cmd":"openFolderBackground","id":3,
                "revision":app.revision.get(),"folder":{"group":"","folders":["Work"]},"count":3}))
            });
            assert_eq!(sent.len(), 1);
            let delta = &sent[0];
            assert_eq!(delta["kind"], "tabsAppended");
            assert_eq!(delta["revision"], 2);
            assert_eq!(delta["index"], 5);
            assert_eq!(delta["count"], 8);
            assert_eq!(delta["active"], 3);
            assert_eq!(delta["home"], home);
            assert!(delta.get("tabs").is_none());
            assert_eq!(delta["added"].as_array().unwrap().len(), 3);
            assert_eq!(app.panel, Some([10, 20, 300, 400]));
            assert_eq!(app.active, 3);
            assert!(app.current().loaded && app.current().forward);
            for (i, url) in [first, second, first].into_iter().enumerate() {
                let tab = &app.tabs[5 + i];
                assert_eq!(tab.url, url);
                assert!(!tab.home && !tab.pinned && !tab.loaded && !tab.busy);
                assert_eq!(tab.resumable, i != 1);
                assert_eq!(delta["added"][i]["id"], i + 6);
                assert_eq!(delta["added"][i]["url"], url);
                assert_eq!(delta["added"][i]["sleeping"], true);
            }
            assert!(TEST_VIEWS.with(|cell| cell.borrow().as_ref().unwrap().is_empty()));
            let wake = messages(|| app.command(json!({"cmd":"select","id":7})));
            assert_eq!(
                TEST_VIEWS.with(|cell| cell.take().unwrap()),
                [
                    json!(["load", 7, second]),
                    json!(["select", 7, ""]),
                    json!(["focus", 7, ""])
                ]
            );
            assert_activation(&wake[1], &delta["added"][1], 3, 6);
            assert!(!app.tabs[5].loaded && app.tabs[6].loaded && !app.tabs[7].loaded);
            assert!(app.db.history.is_empty());
        }
    }

    #[test]
    fn opening_a_large_folder_keeps_originals_and_wakes_only_the_first_page() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.db.startup = Startup::Continue;
        app.db.stars = (0..1500)
            .map(|i| {
                let mut link = Link::new(&format!("Page {i}"), &format!("https://example.org/{i}"));
                link.folders = vec!["Work".into(), "Nested".into()];
                link
            })
            .collect();
        app.db.stars[1].url = "https://example.org/0".into();
        app.db.stars[2].url = "https://example.org/private?query".into();
        app.start();
        app.command(json!({"cmd":"togglePinned","id":1}));
        app.command(json!({"cmd":"new"}));
        let m = json!({"cmd":"openFolder","revision":app.revision.get(),"count":1500,
            "folder":{"group":"","folders":["Work"]}});
        assert!(m.to_string().len() < 32768);
        let before = messages(|| app.sync());
        let sent = messages(|| app.command(m));
        assert_eq!(sent.len(), 2);
        assert_eq!(sent[0]["kind"], "dismiss");
        let delta = &sent[1];
        assert_eq!(delta["kind"], "tabsAppended");
        assert_eq!(
            delta["revision"],
            before[0]["revision"].as_u64().unwrap() + 1
        );
        assert_eq!(delta["active"], 3);
        assert_eq!(delta["index"], 2);
        assert_eq!(delta["count"], 1502);
        assert_eq!(delta["added"].as_array().unwrap().len(), 1500);
        assert_eq!(delta["added"][0]["busy"], true);
        assert_eq!(delta["added"][0]["sleeping"], false);
        assert_eq!(delta["added"][1499]["sleeping"], true);
        assert!(delta.get("tabs").is_none());

        assert_eq!(app.tabs.len(), 1502);
        assert_eq!(order(&app)[..2], [(1, true), (2, false)]);
        assert_eq!(app.active, 3);
        assert!(app.current().loaded && app.current().busy);
        for (tab, link) in app.tabs[2..].iter().zip(&app.db.stars) {
            assert!(!tab.pinned && !tab.home);
            assert_eq!(tab.title, link.title);
            assert_eq!(tab.url, link.url);
            assert_eq!(tab.loaded, tab.id == 3);
            assert_eq!(tab.busy, tab.id == 3);
        }
        assert_eq!(app.revision.get(), 1);
        assert!(app.db.history.is_empty());
        assert!(!d.0.join("library.json").exists());

        app.checkpoint(false);
        let saved = app.cached.as_ref().unwrap();
        assert_eq!(saved.urls.len(), 64);
        assert_eq!(saved.urls[0], "https://example.org/0");
        assert_eq!(saved.urls[1], "https://example.org/3");
        assert!(saved.active.is_none());
        assert!(saved.urls.iter().all(|u| session::eligible(u, None)));
        app.command(json!({"cmd":"select","id":5}));
        assert!(app.current().loaded);
        assert_eq!(app.tabs.iter().filter(|t| t.loaded).count(), 2);
    }

    #[test]
    fn bookmark_marked_keeps_pins_and_sleepers_and_rejects_stale_or_hidden_pages() {
        let d = crate::profile::tests::Temp::new();
        let mut app = background_tabs();
        app.dir = d.0.clone();
        app.tabs[3].home = true; // The previous URL is still stored behind Home.
        app.tabs[4].loaded = false;
        let before = order(&app);
        let m = json!({"cmd":"saveMarkedBookmarks","folder":"Reading","targets":[
            {"id":1,"url":app.tabs[0].url}, {"id":5,"url":app.tabs[4].url}
        ]});
        let mut stale = m.clone();
        stale["targets"][1] = json!({"id":4,"url":app.tabs[3].url});
        let rejected = messages(|| app.command(stale));
        assert_eq!(
            rejected[0],
            json!({"kind":"bookmarkResult","ok":false,
            "error":tr("Open tabs changed. Try again.")})
        );
        assert!(!d.0.join("library.json").exists());

        app.dir = d.0.join("missing");
        let failed = messages(|| app.command(m.clone()));
        assert_eq!(
            failed[0],
            json!({"kind":"bookmarkResult","ok":false,
            "error":tr("Could not save bookmarks. Check the profile folder.")})
        );
        assert!(app.db.stars.is_empty());
        assert_eq!(app.revision.get(), 0);

        app.dir = d.0.clone();
        let saved = messages(|| app.command(m));
        assert_eq!(saved[0]["kind"], "library");
        assert_eq!(
            saved[1],
            json!({"kind":"bookmarkResult","ok":true,"count":2,"backup":true})
        );
        let db = crate::profile::open(&d.0).unwrap().library;
        assert_eq!(db.stars.len(), 2);
        assert_eq!(db.stars[0].title, "Page 1");
        assert_eq!(db.stars[1].title, "Page 5");
        assert_eq!(db.stars[0].url, db.stars[1].url);
        assert!(db.stars.iter().all(|link| link.folders == ["Reading"]));
        assert!(db.history.is_empty());
        assert_eq!(order(&app), before);
        assert_eq!(app.active, 3);
        assert!(!app.tabs[4].loaded);
    }

    #[test]
    fn bookmark_all_keeps_sleeping_tabs_asleep_and_rejects_a_stale_list() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        let urls = vec![
            "https://example.org/".to_owned(),
            "https://example.com/".to_owned(),
        ];
        app.restore(Snapshot {
            clean: true,
            active: Some(0),
            pinned: 1,
            urls: urls.clone(),
        });
        let active = app.active;
        app.command(json!({"cmd":"saveAllBookmarks","folder":"Work","urls":[urls[0]]}));
        assert!(app.db.stars.is_empty());
        app.command(json!({"cmd":"saveAllBookmarks","folder":"Work","urls":urls}));
        assert_eq!(app.db.stars.len(), 2);
        assert_eq!(app.db.stars[1].url, urls[1]);
        assert_eq!(app.db.stars[1].folders, ["Work"]);
        assert!(!app.tabs[1].loaded);
        assert_eq!(app.active, active);
    }

    #[test]
    fn local_home_preserves_the_current_page_and_its_forward_path() {
        let mut app = background_tabs();
        app.ready = true;
        app.tabs[2].forward = false;
        let before = order(&app);
        let url = app.current().url.clone();
        assert!(app.current().back && !app.db.show_home);
        app.sync();
        for revision in [2, 3] {
            let sent = messages(|| app.command(json!({"cmd":"goHome"})));
            assert_eq!(sent.len(), 3);
            assert_eq!(sent[0]["kind"], "dismiss");
            assert_eq!(sent[1]["kind"], "tabUpdated");
            assert_eq!(sent[1]["revision"], revision);
            assert_eq!(sent[1]["index"], 2);
            assert_eq!(sent[1]["active"], 3);
            assert_eq!(sent[1]["home"], true);
            assert_eq!(sent[1]["back"], false);
            assert_eq!(sent[1]["forward"], true);
            assert_eq!(sent[1]["tab"]["url"], "");
            assert!(sent[1].get("tabs").is_none());
            assert_eq!(sent[2]["cmd"], "address");
            assert!(app.current().home && app.current().loaded && app.current().resumable);
            assert_eq!(app.current().url, url);
        }
        let shown = one_tab_update(&mut app, json!({"cmd":"forward"}));
        assert_eq!(shown["kind"], "tabUpdated");
        assert_eq!(shown["revision"], 4);
        assert_eq!(shown["tab"]["url"], url);
        assert_eq!(shown["tab"]["busy"], false);
        assert_eq!(shown["forward"], false);
        assert_eq!(order(&app), before);
        assert_eq!(app.active, 3);
        assert!(!app.current().home && !app.current().busy && app.current().back);
        assert_eq!(app.current().url, url);
        assert_eq!(app.current().title, "Page 3");
        assert!(app.db.history.is_empty());
    }

    #[test]
    fn home_save_replies_after_library_and_shortcut_uses_only_the_stored_address() {
        let d = crate::profile::tests::Temp::new();
        let mut app = background_tabs();
        app.ready = true;
        app.dir = d.0.clone();
        let before = order(&app);
        let save = json!({"cmd":"setHome","enabled":false,"url":"https://WORK.example"});
        let saved = messages(|| app.command(save));
        assert_eq!(saved.len(), 2);
        assert_eq!(saved[0]["kind"], "library");
        assert_eq!(saved[0]["data"]["home_url"], "https://work.example/");
        assert_eq!(
            saved[1],
            json!({"kind":"homeSaved","ok":true,"backup":true})
        );
        assert_eq!(app.current().title, "Page 3");
        let rejected = messages(|| {
            app.command(json!({"cmd":"setHome","enabled":true,"url":"https://example.org/?q=1"}))
        });
        assert_eq!(
            rejected,
            [json!({"kind":"homeSaved","ok":false,"error":session::PAGE_URL_ERROR})]
        );
        app.dir = d.0.join("missing");
        let failed = messages(|| app.command(json!({"cmd":"setHome","enabled":true,"url":""})));
        assert_eq!(
            failed,
            [json!({"kind":"homeSaved","ok":false,"error":"Could not save Home settings."})]
        );
        assert!(!app.db.show_home);
        app.sync();
        let custom = one_tab_update(
            &mut app,
            json!({"cmd":"goHome","url":"https://ignored.example/","id":5}),
        );
        assert_eq!(custom["kind"], "tabUpdated");
        assert_eq!(custom["home"], false);
        assert_eq!(custom["tab"]["id"], 3);
        assert_eq!(custom["tab"]["busy"], true);
        assert_eq!(custom["tab"]["url"], "https://work.example/");
        assert_eq!(app.active, 3);
        assert_eq!(order(&app), before);
        assert!(app.current().busy && !app.current().home && !app.current().resumable);
        assert_eq!(app.current().url, "https://work.example/");
        app.db.home_url = "https://example.org/login".into();
        let invalid = messages(|| app.command(json!({"cmd":"goHome"})));
        assert_eq!(invalid.len(), 1);
        assert_eq!(invalid[0]["kind"], "notice");
        assert_eq!(app.current().url, "https://work.example/");
    }

    #[test]
    fn startup_pages_replace_recovery_only_after_save_and_load_lazily_on_launch() {
        let d = crate::profile::tests::Temp::new();
        let recovery = Snapshot {
            clean: false,
            active: Some(0),
            pinned: 1,
            urls: vec!["https://example.org/old".into()],
        };
        session::store(&d.0, Some(&recovery)).unwrap();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.db.startup = Startup::Continue;
        app.start();
        let pages = ["https://example.org/first", "https://example.org/second"];
        let request = json!({"cmd":"startup","value":"pages","pages":pages});
        let mut invalid = request.clone();
        invalid["pages"][1] = json!("https://example.org/login");
        let rejected = messages(|| app.command(invalid));
        assert_eq!(
            rejected,
            [json!({"kind":"startupResult","ok":false,"error":session::PAGE_URL_ERROR})]
        );
        app.dir = d.0.join("missing");
        let failed = messages(|| app.command(request.clone()));
        assert_eq!(
            failed,
            [json!({"kind":"startupResult","ok":false,"error":"Could not save startup pages."})]
        );
        app.dir = d.0.clone();
        app.checkpoint(false);
        assert_eq!(app.db.startup, Startup::Continue);
        assert!(app.db.startup_pages.is_empty());
        assert_eq!(app.previous.as_ref(), Some(&recovery));
        assert_eq!(app.cached.as_ref(), Some(&recovery));
        assert_eq!(
            Snapshot::load(&d.0, Startup::Continue, None).unwrap(),
            Some(recovery.clone())
        );

        let saved = messages(|| app.command(request));
        assert_eq!(saved[0]["kind"], "library");
        assert_eq!(saved[0]["data"]["startup_pages"], json!(pages));
        assert_eq!(saved[1], json!({"kind":"startupResult","ok":true}));
        assert_eq!(saved[2]["recovery"], 0);
        assert!(app.previous.is_none());
        assert!(app.current().home);
        app.checkpoint(false);
        let file = d.0.join("tabs.json");
        assert!(!file.exists());

        // A leftover recovery file must never override the configured list.
        session::store(&d.0, Some(&recovery)).unwrap();
        let db = crate::profile::open(&d.0).unwrap().library;
        let mut next = App::new(d.0.clone(), db, false);
        next.start();
        assert_eq!(order(&next), [(2, false), (3, false)]);
        assert_eq!(next.current().url, pages[0]);
        assert!(next.current().loaded);
        assert_eq!(next.tabs[1].url, pages[1]);
        assert!(!next.tabs[1].loaded);
        assert!(next.previous.is_none() && next.cached.is_none());
        assert!(!file.exists());
        next.select(3);
        assert!(next.current().loaded);
        next.checkpoint(false);
        next.checkpoint(true);
        assert!(!file.exists());

        next.dir = d.0.join("missing");
        let failed = messages(|| next.command(json!({"cmd":"startup","value":"new"})));
        assert!(!failed.iter().any(|m| m["kind"] == "startupResult"));
        assert_eq!(next.db.startup, Startup::Pages);
        assert_eq!(next.db.startup_pages, pages);
    }

    #[test]
    fn startup_pages_keep_primary_after_backup_error_and_retry_old_checkpoint_removal() {
        let d = crate::profile::tests::Temp::new();
        let file = d.0.join("tabs.json");
        fs::create_dir(&file).unwrap();
        fs::create_dir(d.0.join("library.recovery.json")).unwrap();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.db.startup = Startup::Recover;
        app.start();
        assert!(app.session_file == SessionFile::Unreadable);
        let sent = messages(|| {
            app.command(json!({"cmd":"startup","value":"pages","pages":["https://example.org/"]}))
        });
        assert_eq!(sent[0]["data"]["startup"], "pages");
        assert_eq!(sent[1], json!({"kind":"startupResult","ok":true}));
        assert_eq!(sent[2]["kind"], "notice");
        assert!(app.session_file == SessionFile::NeedsWrite);
        let db = crate::profile::open(&d.0).unwrap().library;
        assert_eq!(db.startup, Startup::Pages);
        assert_eq!(db.startup_pages, ["https://example.org/"]);
        fs::remove_dir(&file).unwrap();
        fs::write(&file, b"stale").unwrap();
        app.checkpoint(false);
        assert!(!file.exists());
        assert!(app.session_file == SessionFile::Current);
    }

    #[test]
    fn desktop_tabs_and_local_settings() {
        let d = crate::profile::tests::Temp::new();
        let mut app = App::new(d.0.clone(), Library::default(), false);
        app.start();
        app.command(json!({"cmd":"open","url":"https://example.org/"}));
        app.page(
            2,
            "https://example.org/".into(),
            "Example".into(),
            false,
            false,
            false,
            true,
            0,
        );
        app.command(json!({"cmd":"star"}));
        app.command(json!({"cmd":"startup","value":"continue"}));
        app.checkpoint(true);
        assert_eq!(app.db.stars.len(), 1);
        assert_eq!(
            Snapshot::load(&d.0, Startup::Continue, None)
                .unwrap()
                .unwrap()
                .urls
                .len(),
            1
        );
        app.command(json!({"cmd":"close","id":2}));
        app.command(json!({"cmd":"reopen"}));
        assert_eq!(app.current().url, "https://example.org/");
        app.command(json!({"cmd":"clearHistory"}));
        app.checkpoint(false);
        assert!(Snapshot::load(&d.0, Startup::Continue, None)
            .unwrap()
            .is_none());
    }
}
