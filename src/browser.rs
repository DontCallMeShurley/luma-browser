use super::*;

use crate::shell::interface_html;
use crate::tab_state::{SyncMode, TabRevision};

fn public_page(input: &str) -> Option<String> {
    let mut u = url::Url::parse(&safe_url(input)?).ok()?;
    // Avoid forwarding sign-in handoffs to a second browser.
    let handoff = u.query_pairs().any(|(k, _)| {
        matches!(
            k.to_ascii_lowercase().as_str(),
            "auth"
                | "access_token"
                | "id_token"
                | "code"
                | "session"
                | "token"
                | "ticket"
                | "password"
                | "samlresponse"
                | "state"
                | "key"
                | "secret"
                | "sig"
        )
    });
    if handoff {
        return Some(u.origin().ascii_serialization());
    }
    u.set_fragment(None);
    Some(u.into())
}

#[cfg(test)]
mod link_tests {
    #[test]
    fn chrome_handoff() {
        assert_eq!(
            super::public_page("https://example.org/articles?q=abc#fragment").unwrap(),
            "https://example.org/articles?q=abc"
        );
        assert_eq!(
            super::public_page("https://example.org/login?code=demo").unwrap(),
            "https://example.org"
        );
        assert!(super::public_page("file:///C:/windows").is_none());
        assert!(super::public_page("--user-data-dir").is_none());
    }
}
struct Tab {
    id: u64,
    url: String,
    title: String,
    icon: String,
    home: bool,
    busy: bool,
    back: bool,
    forward: bool,
    view: Option<View>,
    pending_controller: Option<std::rc::Rc<BlankRequest>>,
    muted: bool,
    pinned: bool,
    resumable: bool,
    zoom: f64,
    resume_zoom: Option<f64>,
}

#[derive(Debug, PartialEq, Eq)]
enum PageAction {
    Ignore,
    Unchanged,
    Refresh,
    Defer,
    Visit,
}

// Read all five properties together, then check the navigation token before
// installing them. An ignored callback must never swallow the next real change.
struct PageRead {
    url: String,
    title: String,
    back: bool,
    forward: bool,
    zoom: f64,
}

#[cfg(test)]
mod tab_tests {
    use super::*;
    use std::rc::Rc;

    fn page() -> PageRead {
        PageRead {
            url: "https://example.org/one".into(),
            title: "Chapter".into(),
            back: false,
            forward: false,
            zoom: 1.,
        }
    }

    #[test]
    fn only_identical_page_reads_can_skip_shell_work() {
        let mut tab = Tab::opening(1, Some(page().url)).unwrap();
        let mut update = |read| tab.refresh_page(&Event::Update(1), Some(read), true);
        assert_eq!(update(page()), PageAction::Refresh);
        for _ in 0..4 {
            assert_eq!(update(page()), PageAction::Unchanged);
        }
        for change in [
            PageRead {
                title: "Changed".into(),
                ..page()
            },
            PageRead {
                url: "https://example.org/one#part".into(),
                ..page()
            },
            PageRead {
                back: true,
                ..page()
            },
            PageRead {
                forward: true,
                ..page()
            },
            PageRead {
                zoom: 1.25,
                ..page()
            },
        ] {
            assert_eq!(update(change), PageAction::Refresh);
            assert_eq!(update(page()), PageAction::Refresh);
            assert_eq!(update(page()), PageAction::Unchanged);
        }
    }

    #[test]
    fn identical_reads_still_show_loading_failure_and_success() {
        let mut tab = Tab::opening(1, Some(page().url)).unwrap();
        tab.install_page(page());
        let view = Rc::new(Cell::new(Navigation::Pending(7)));
        let token = NavigationToken::new(&Rc::downgrade(&view), 7);
        let start = Event::Loading(1, true, token.clone());
        assert_eq!(
            tab.refresh_page(&start, Some(page()), true),
            PageAction::Refresh
        );
        assert!(tab.busy);
        assert_eq!(
            tab.refresh_page(&start, Some(page()), true),
            PageAction::Unchanged
        );
        view.set(Navigation::Failed(7));
        let failed = Event::Loading(1, false, token);
        assert_eq!(tab.refresh_page(&failed, None, true), PageAction::Refresh);
        assert!(!tab.busy);
        view.set(Navigation::Succeeded(8));
        let visit = Event::Visit(1, NavigationToken::new(&Rc::downgrade(&view), 8));
        assert_eq!(
            tab.refresh_page(&visit, Some(page()), false),
            PageAction::Defer
        );
        assert_eq!(
            tab.refresh_page(&visit, Some(page()), true),
            PageAction::Visit
        );
    }

    #[test]
    fn superseded_reads_never_hide_an_update_for_the_new_document() {
        let mut tab = Tab::opening(1, Some("https://example.org/old".into())).unwrap();
        let view = Rc::new(Cell::new(Navigation::Pending(9)));
        let stale = Event::Visit(1, NavigationToken::new(&Rc::downgrade(&view), 8));
        assert_eq!(
            tab.refresh_page(&stale, Some(page()), true),
            PageAction::Ignore
        );
        assert_eq!(tab.url, "https://example.org/old");
        assert_eq!(
            tab.refresh_page(&Event::Update(1), Some(page()), true),
            PageAction::Refresh
        );
        assert_eq!(tab.url, page().url);
    }

    #[test]
    fn a_failure_always_reaches_the_toolbar_even_if_start_was_superseded() {
        let mut tab = Tab::opening(1, Some(page().url)).unwrap();
        tab.install_page(page());
        tab.busy = false;
        let view = Rc::new(Cell::new(Navigation::Failed(9)));
        let failed = Event::Loading(1, false, NavigationToken::new(&Rc::downgrade(&view), 9));
        assert_eq!(
            tab.refresh_page(&failed, Some(page()), true),
            PageAction::Refresh
        );
    }

    #[test]
    fn page_updates_keep_busy_until_failure_or_success_even_for_invalid_sources() {
        let mut tab = Tab::new(1);
        let view = Rc::new(Cell::new(Navigation::Pending(7)));
        let token = NavigationToken::new(&Rc::downgrade(&view), 7);
        let start = Event::Loading(1, true, token.clone());
        assert_eq!(
            tab.apply_page_event(&start, true, true),
            PageAction::Refresh
        );
        assert!(tab.busy);
        assert_eq!(
            tab.apply_page_event(&Event::Update(1), true, true),
            PageAction::Refresh
        );
        assert!(tab.busy);
        view.set(Navigation::Failed(7));
        let failed = Event::Loading(1, false, token);
        assert_eq!(
            tab.apply_page_event(&failed, true, true),
            PageAction::Refresh
        );
        assert!(!tab.busy);

        for valid in [false, true] {
            tab.busy = true;
            view.set(Navigation::Succeeded(8));
            let visit = Event::Visit(1, NavigationToken::new(&Rc::downgrade(&view), 8));
            let action = tab.apply_page_event(&visit, valid, true);
            assert_eq!(
                action,
                if valid {
                    PageAction::Visit
                } else {
                    PageAction::Refresh
                }
            );
            assert!(!tab.busy);
        }
    }

    #[test]
    fn early_success_finishes_loading_but_only_a_current_replay_records_the_visit() {
        let mut tab = Tab::new(1);
        tab.busy = true;
        let view = Rc::new(Cell::new(Navigation::Succeeded(4)));
        let visit = Event::Visit(1, NavigationToken::new(&Rc::downgrade(&view), 4));
        assert_eq!(tab.apply_page_event(&visit, true, false), PageAction::Defer);
        assert!(!tab.busy);
        assert_eq!(tab.apply_page_event(&visit, true, true), PageAction::Visit);

        tab.busy = true;
        view.set(Navigation::Pending(5));
        assert_eq!(tab.apply_page_event(&visit, true, true), PageAction::Ignore);
        assert!(tab.busy);
        drop(view);
        assert_eq!(tab.apply_page_event(&visit, true, true), PageAction::Ignore);
        assert!(tab.busy);
    }

    #[test]
    fn opening_an_address_uses_the_cold_selection_path_without_an_intermediate_home() {
        use crate::tab_state::Describe;
        let home = Tab::opening(3, None).unwrap();
        assert!(home.home && !home.suspended());
        let mut page = Tab::opening(4, Some("https://EXAMPLE.org".into())).unwrap();
        assert!(page.suspended());
        assert_eq!(page.describe().url, "https://example.org/");
        assert_eq!(page.describe().title, "https://example.org/");
        page.busy = true;
        assert!(!page.suspended() && page.describe().busy);
        for url in [
            "file:///local",
            "about:blank",
            "https://name:pw@example.org/",
        ] {
            assert!(Tab::opening(5, Some(url.into())).is_none());
        }
    }

    #[test]
    fn submission_before_controller_creation_keeps_the_active_row_awake() {
        let mut tabs = [Tab::new(2), Tab::new(7)];
        let revision = TabRevision::default();
        let update = |rows: &[Tab]| {
            let tab = &rows[1];
            let mode = SyncMode::Update(1).for_target(tab.home, tab.view.is_some(), tab.busy, None);
            serde_json::to_value(revision.payload(mode, rows)).unwrap()
        };
        assert_eq!(update(&tabs)["kind"], "state");
        let address = "https://example.org/article";
        assert!(tabs[1].begin_navigation(address.into(), |view, _| view.is_none()));
        let submitted = update(&tabs);
        assert_eq!(submitted["kind"], "tabUpdated");
        assert_eq!(submitted["index"], 1);
        assert_eq!(submitted["tab"]["id"], 7);
        assert_eq!(submitted["tab"]["url"], address);
        assert_eq!(submitted["tab"]["busy"], true);
        assert_eq!(submitted["tab"]["sleeping"], false);

        tabs[1].home = true;
        let home = update(&tabs);
        assert_eq!(home["tab"]["url"], "");
        assert_eq!(home["tab"]["busy"], false);
        assert_eq!(tabs[1].url, address);
        tabs[1].home = false;
        assert_eq!(update(&tabs)["tab"], submitted["tab"]);
    }

    #[test]
    fn waking_a_windows_tab_preserves_metadata_until_the_controller_reports_changes() {
        let mut sleeper = Tab::opening(7, Some("https://example.org/saved".into())).unwrap();
        sleeper.title = "Saved page".into();
        sleeper.icon = "stored icon".into();
        sleeper.muted = true;
        sleeper.pinned = true;
        let mut tabs = [sleeper, Tab::new(9)];
        let revision = TabRevision::default();
        let base = serde_json::to_value(revision.payload(SyncMode::Full, &tabs)).unwrap();
        let row = &mut tabs[0];
        assert!(row.suspended());
        let mode = SyncMode::Selection.for_target(
            row.home,
            row.view.is_some(),
            row.busy,
            Some((0, row.id)),
        );
        row.busy = true;
        let mut expected = base["tabs"][0].clone();
        expected["busy"] = json!(true);
        expected["sleeping"] = json!(false);
        assert_eq!(
            serde_json::to_value(revision.payload(mode, &tabs)).unwrap(),
            json!({"kind":"tabActivated","revision":2,"index":0,"tab":expected})
        );
        assert!(tabs[0].restore_mute(|| false));
        let corrected = serde_json::to_value(revision.payload(SyncMode::Update(0), &tabs)).unwrap();
        assert_eq!(corrected["kind"], "tabUpdated");
        assert_eq!(corrected["revision"], 3);
        assert_eq!(corrected["tab"]["mute"], false);
    }

    #[test]
    fn rejected_navigation_preserves_the_displayed_document_and_history_controls() {
        let mut tab = Tab::opening(1, Some("https://example.org/one".into())).unwrap();
        tab.title = "Previous page".into();
        tab.icon = "old icon".into();
        tab.back = true;
        tab.resumable = true;
        tab.resume_zoom = Some(1.25);
        let next = "https://example.org/two";
        assert!(!tab.begin_navigation(next.to_owned(), |_, url| {
            assert_eq!(url, next);
            false
        }));
        assert_eq!(tab.url, "https://example.org/one");
        assert_eq!(tab.title, "Previous page");
        assert_eq!(tab.icon, "old icon");
        assert!(tab.back && tab.resumable && !tab.busy && !tab.home);
        assert_eq!(tab.resume_zoom, Some(1.25));
        assert!(tab.begin_navigation(next.to_owned(), |_, _| true));
        assert_eq!(tab.url, next);
        assert!(tab.title.is_empty() && tab.icon.is_empty());
        assert!(!tab.resumable && tab.busy && !tab.home && tab.resume_zoom.is_none());
    }

    #[test]
    fn only_settled_background_rows_are_candidates_for_native_idle_checks() {
        let mut tab = Tab::opening(3, Some("https://example.org/".into())).unwrap();
        assert!(tab.idle_candidate(1));
        assert!(!tab.idle_candidate(3));
        tab.busy = true;
        assert!(!tab.idle_candidate(1));
        tab.busy = false;
        tab.pinned = true;
        assert!(!tab.idle_candidate(1));
        tab.pinned = false;
        tab.home = true;
        assert!(!tab.idle_candidate(1));
        tab.home = false;
        tab.url.clear();
        assert!(!tab.idle_candidate(1));
    }

    #[test]
    fn only_a_failed_mute_restore_changes_the_row() {
        let mut tab = super::Tab::new(1);
        assert!(!tab.restore_mute(|| panic!("Unexpected native mute request")));
        tab.muted = true;
        assert!(!tab.restore_mute(|| true));
        assert!(tab.muted);
        assert!(tab.restore_mute(|| false));
        assert!(!tab.muted);
    }
}
impl crate::tab_state::Describe for Tab {
    fn describe(&self) -> crate::tab_state::Summary<'_> {
        crate::tab_state::Summary {
            id: self.id,
            title: self.name(),
            url: if self.home { "" } else { &self.url },
            busy: self.busy && !self.home,
            sleeping: self.suspended(),
            pinned: self.pinned,
            mute: self.muted,
            icon: if self.home { "" } else { &self.icon },
        }
    }
}
impl Tab {
    fn new(id: u64) -> Self {
        Self {
            id,
            url: String::new(),
            title: String::new(),
            icon: String::new(),
            home: true,
            busy: false,
            back: false,
            forward: false,
            view: None,
            pending_controller: None,
            muted: false,
            pinned: false,
            resumable: false,
            zoom: 1.,
            resume_zoom: None,
        }
    }
    fn opening(id: u64, address: Option<String>) -> Option<Self> {
        let mut tab = Self::new(id);
        if let Some(url) = address {
            tab.url = safe_url(&url)?;
            tab.home = false;
        }
        Some(tab)
    }
    fn begin_navigation(
        &mut self,
        address: String,
        submit: impl FnOnce(Option<&View>, &str) -> bool,
    ) -> bool {
        // A synchronous rejection leaves the previous document in the controller.
        // Its address, title, zoom and recovery state still describe that document.
        if !submit(self.view.as_ref(), &address) {
            return false;
        }
        self.home = false;
        if self.url != address {
            self.resumable = false;
        }
        self.url = address;
        self.resume_zoom = None;
        self.busy = true;
        self.title.clear();
        self.icon.clear();
        true
    }
    fn suspended(&self) -> bool {
        !self.home && self.view.is_none() && !self.busy
    }
    fn retry_token(&self) -> Option<u64> {
        if self.home || self.busy {
            return None;
        }
        self.view.as_ref()?.retry_token(&self.url)
    }
    fn idle_candidate(&self, active: u64) -> bool {
        self.id != active && !self.pinned && !self.home && !self.busy && !self.url.is_empty()
    }
    /// Returns whether the row sent when the tab woke needs a correction.
    fn restore_mute(&mut self, apply: impl FnOnce() -> bool) -> bool {
        let was_muted = self.muted;
        self.muted = was_muted && apply();
        was_muted != self.muted
    }
    // Called after reading the controller. A successful completion also ends
    // loading when the current Source cannot be recorded (e.g. about:blank).
    fn apply_page_event(&mut self, event: &Event, valid_page: bool, ready: bool) -> PageAction {
        match event {
            // The event was current when dequeued. Recheck after the COM reads.
            Event::Loading(_, _, token) | Event::Visit(_, token) if !token.current() => {
                return PageAction::Ignore;
            }
            Event::Loading(_, busy, _) => self.busy = *busy,
            Event::Visit(..) => {
                self.busy = false;
                if !ready {
                    return PageAction::Defer;
                }
                if valid_page {
                    return PageAction::Visit;
                }
            }
            _ => {}
        }
        PageAction::Refresh
    }
    unsafe fn read_page(&mut self) -> Option<PageRead> {
        let v = self.view.as_ref()?;
        let src = read_str(|s| v.web.Source(s));
        let url = if src != self.url {
            // Invalidate recovery even if a later read fails or is superseded.
            self.resumable = false;
            let url = safe_url(&src)?;
            if self.url != url {
                self.resume_zoom = None;
            }
            url
        } else {
            src
        };
        let mut title = read_str(|s| v.web.DocumentTitle(s));
        if title.len() > 200 {
            title = title.chars().take(200).collect();
        }
        let back = read_bit(|b| v.web.CanGoBack(b));
        let forward = read_bit(|b| v.web.CanGoForward(b));
        let mut zoom = self.zoom;
        let _ = v.ctl.ZoomFactor(&mut zoom);
        Some(PageRead {
            url,
            title,
            back,
            forward,
            zoom,
        })
    }
    fn install_page(&mut self, page: PageRead) -> bool {
        if self.url == page.url
            && self.title == page.title
            && self.back == page.back
            && self.forward == page.forward
            && self.zoom == page.zoom
        {
            return false;
        }
        self.url = page.url;
        self.title = page.title;
        self.back = page.back;
        self.forward = page.forward;
        self.zoom = page.zoom;
        true
    }
    fn refresh_page(&mut self, event: &Event, page: Option<PageRead>, ready: bool) -> PageAction {
        let busy = self.busy;
        let valid = page.as_ref().is_some_and(|p| !p.url.is_empty());
        let action = self.apply_page_event(event, valid, ready);
        if action == PageAction::Ignore {
            return action;
        }
        let changed = page.is_some_and(|p| self.install_page(p));
        // Source, history, zoom and title callbacks often report the same row.
        // Only trim a redundant shell refresh. Visits, idle tracking, recovery
        // checks and the first startup snapshot still follow their usual path.
        // Failure can introduce a Retry action without a change to the row.
        if action == PageAction::Refresh
            && !matches!(event, Event::Loading(_, false, _))
            && !changed
            && busy == self.busy
        {
            PageAction::Unchanged
        } else {
            action
        }
    }
    fn name(&self) -> &str {
        if self.home {
            tr("New tab")
        } else if self.title.is_empty() {
            &self.url
        } else {
            &self.title
        }
    }
    fn link(&self) -> Link {
        Link::new(self.name(), &self.url)
    }
}

// Every tab snapshot or delta carries these flags. A size-only notification
// needs no tab revision and cannot establish the shell's initial state.
#[derive(Default)]
struct SentMode(Cell<Option<(bool, bool)>>);

impl SentMode {
    fn synced(&self, max: bool, full: bool) {
        self.0.set(Some((max, full)));
    }

    fn change(&self, max: bool, full: bool) -> Option<Value> {
        if self.0.get()? == (max, full) {
            return None;
        }
        self.synced(max, full);
        Some(json!({"kind":"windowMode","max":max,"full":full}))
    }
}

#[test]
fn window_mode_deltas_require_a_snapshot_and_follow_every_regular_sync() {
    let sent = SentMode::default();
    assert!(sent.change(false, false).is_none());
    assert!(sent.change(true, false).is_none());
    sent.synced(false, false);
    assert!(sent.change(false, false).is_none());
    for (max, full) in [(true, false), (true, true), (false, true), (false, false)] {
        assert_eq!(
            sent.change(max, full),
            Some(json!({"kind":"windowMode","max":max,"full":full}))
        );
        assert!(sent.change(max, full).is_none());
    }
    // A tab sync can publish the new flags ahead of a queued resize.
    sent.synced(true, false);
    assert!(sent.change(true, false).is_none());
    sent.synced(false, true);
    assert!(sent.change(false, true).is_none());
    assert_eq!(
        sent.change(false, false),
        Some(json!({"kind":"windowMode","max":false,"full":false}))
    );
}

// A single slot shared by two independent preferences. Keep its original
// owner when a new empty tab inherits an already prepared controller.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Reservation {
    Typing(u64),
    Next(u64),
    // Queuing background links consumed the reserved ID without consuming
    // the controller. Retain its original callback, owner and expiry.
    Queued(u64),
}

impl Reservation {
    fn id(self) -> u64 {
        match self {
            Self::Typing(id) | Self::Next(id) | Self::Queued(id) => id,
        }
    }

    fn enabled(self, db: &Library) -> bool {
        match self {
            Self::Typing(_) => db.prepare_new_tabs,
            Self::Next(_) | Self::Queued(_) => db.prepare_next_view,
        }
    }

    fn consumed(self, active: u64, seq: u64) -> bool {
        !matches!(self, Self::Queued(_)) && self.id() != active && self.id() <= seq
    }

    fn queued(self, first: u64) -> Self {
        if self == Self::Next(first) {
            Self::Queued(first)
        } else {
            self
        }
    }

    // A suspended page may also be a restore or a selection of an old tab.
    // Only a fresh foreground insertion can claim a spare for its own ID.
    fn opening(tab: &Tab, index: usize, mode: SyncMode) -> bool {
        matches!(mode, SyncMode::Insert(at) | SyncMode::Append { index: at, background: false } if at == index)
            && tab.suspended()
            && tab.pending_controller.is_none()
            && !tab.url.is_empty()
    }

    // Only explicit selection becomes Activate. A Home tab has already
    // consumed its own ID, so its reservation can never be the next spare.
    fn for_wake(self, db: &Library, mode: SyncMode, tab: &Tab, seq: u64) -> bool {
        db.prepare_next_view
            && matches!(mode, SyncMode::Activate { id, .. } if id == tab.id)
            && match self {
                Self::Next(id) => seq.checked_add(1) == Some(id),
                Self::Queued(id) => id <= seq,
                Self::Typing(_) => false,
            }
            && tab.id <= seq
            && tab.suspended()
            && tab.pending_controller.is_none()
            && !tab.url.is_empty()
    }

    // A new Home tab inherits only its own blank until Enter. A fresh
    // navigation in the same active web view may keep the next spare.
    fn keep(self, tab: &Tab, inserted: bool, active: u64, seq: u64) -> bool {
        let Self::Next(reserved) = self else {
            return false;
        };
        if tab.home {
            reserved == tab.id
                && (inserted || active == tab.id)
                && tab.url.is_empty()
                && tab.view.is_none()
                && !tab.busy
                && tab.pending_controller.is_none()
        } else {
            active == tab.id && seq.checked_add(1) == Some(reserved)
        }
    }
}

#[derive(Default)]
struct NextViewTrial {
    outcomes: Vec<&'static str>,
}

impl NextViewTrial {
    fn record(&mut self, claim: &Option<BlankClaim>) {
        self.outcomes.push(match claim {
            Some(BlankClaim::Ready(_)) => "ready",
            Some(BlankClaim::Pending(_)) => "pending",
            None => "miss",
        });
    }

    fn count(&self, outcome: &str) -> usize {
        self.outcomes.iter().filter(|s| **s == outcome).count()
    }
}

#[test]
fn next_view_reservations_distinguish_new_tabs_from_selection_and_restore() {
    let mut tab = Tab::new(7);
    let insert = SyncMode::Insert(2);
    let slot = Reservation::Next(7);
    assert!(!Reservation::opening(&tab, 2, insert));
    assert!(slot.keep(&tab, true, 4, 7));
    assert!(slot.keep(&tab, false, 7, 7));
    assert!(!Reservation::Next(6).keep(&tab, true, 4, 7));
    assert!(!Reservation::Typing(7).keep(&tab, true, 4, 7));
    assert!(!slot.keep(&tab, false, 4, 7));
    tab.url = "https://example.org/".into();
    assert!(!slot.keep(&tab, true, 4, 7));
    tab.home = false;
    assert!(Reservation::opening(&tab, 2, insert));
    assert!(Reservation::opening(
        &tab,
        2,
        SyncMode::Append {
            index: 2,
            background: false
        }
    ));
    assert!(!Reservation::opening(
        &tab,
        2,
        SyncMode::Append {
            index: 2,
            background: true
        }
    ));
    assert!(!Reservation::opening(&tab, 3, insert));
    assert!(!Reservation::opening(&tab, 2, SyncMode::Selection));
    assert!(!Reservation::opening(&tab, 2, SyncMode::Full));
    assert!(Reservation::Next(8).keep(&tab, false, 7, 7));
    assert!(!Reservation::Next(8).keep(&tab, false, 4, 7));
    assert!(!slot.keep(&tab, false, 7, 7));
    tab.busy = true;
    assert!(!Reservation::opening(&tab, 2, insert));
}

#[test]
fn selecting_a_sleeper_can_use_only_the_unused_next_reservation() {
    let mut db = Library::default();
    let mut tab = Tab::opening(4, Some("https://example.org/".into())).unwrap();
    let slot = Reservation::Next(8);
    let wake = Some((2, tab.id));
    let select = SyncMode::Selection.for_target(tab.home, false, tab.busy, wake);
    assert!(!slot.for_wake(&db, select, &tab, 7));
    db.prepare_next_view = true;
    db.prepare_new_tabs = true;
    assert!(slot.for_wake(&db, select, &tab, 7));
    assert!(!Reservation::Typing(8).for_wake(&db, select, &tab, 7));
    assert!(!Reservation::Next(7).for_wake(&db, select, &tab, 7));
    assert!(!slot.for_wake(&db, select, &tab, 8));
    assert!(!slot.for_wake(&db, select, &tab, 6));
    assert!(!slot.for_wake(&db, select, &tab, u64::MAX));
    let queued = slot.queued(8);
    assert!(queued == Reservation::Queued(8));
    assert!(queued.queued(9) == queued);
    assert!(slot.queued(9) == slot);
    assert!(Reservation::Typing(8).queued(8) == Reservation::Typing(8));
    assert!(!queued.consumed(4, 12));
    assert!(queued.for_wake(&db, select, &tab, 12));
    assert!(!queued.for_wake(&db, select, &tab, 7));
    assert!(!queued.keep(&Tab::new(8), true, 4, 8));
    db.prepare_next_view = false;
    assert!(!queued.enabled(&db));
    assert!(!queued.for_wake(&db, select, &tab, 12));
    db.prepare_next_view = true;
    for mode in [
        SyncMode::Full,
        SyncMode::Remove { index: 2, id: 5 },
        SyncMode::Append {
            index: 2,
            background: true,
        },
        SyncMode::Insert(2),
    ] {
        assert!(!slot.for_wake(&db, mode.for_target(false, false, false, wake), &tab, 7));
    }
    let same = SyncMode::Selection.for_target(false, false, false, None);
    assert!(!slot.for_wake(&db, same, &tab, 7));
    tab.busy = true;
    assert!(!slot.for_wake(&db, select, &tab, 7));
    tab.busy = false;
    tab.home = true;
    assert!(!slot.for_wake(&db, select, &tab, 7));
}

#[test]
fn only_the_owning_setting_or_consumed_identity_releases_a_reservation() {
    let mut db = Library::default();
    let draft = Reservation::Typing(4);
    let spare = Reservation::Next(5);
    for typing in [false, true] {
        for next in [false, true] {
            db.prepare_new_tabs = typing;
            db.prepare_next_view = next;
            assert_eq!(draft.enabled(&db), typing);
            assert_eq!(spare.enabled(&db), next);
        }
    }
    assert!(!spare.consumed(4, 4));
    assert!(spare.consumed(4, 5));
    assert!(spare.consumed(4, 25));
    assert!(!spare.consumed(5, 25));
    assert!(!draft.consumed(4, 25));
}

pub struct Browser {
    frame: Frame,
    find: find::PageFind,
    ui: Option<View>,
    tabs: Vec<Tab>,
    env: ICoreWebView2Environment,
    active: u64,
    seq: u64,
    closed: crate::recent::RecentTabs,
    page_history: crate::page_history::Menu,
    db: profile::LiveLibrary,
    revision: Cell<u64>,
    bookmark_transfer: crate::bookmark_transfer::Transfer,
    history_revision: crate::shell::HistoryRevision,
    tab_revision: TabRevision,
    positions: crate::tab_order::RecentPositions,
    sent_mode: SentMode,
    dir: PathBuf,
    rect: Option<[i32; 4]>,
    ready: bool,
    testing: bool,
    video: bool,
    profile_notice: Option<&'static str>,
    pending: Option<session::Snapshot>,
    last_session: Option<session::Snapshot>,
    session_write_failed: bool,
    test_origin: Option<String>,
    benchmark_url: Option<String>,
    memory_test: bool,
    wake_test: bool,
    idle_checks_left: u8,
    idle_timer: bool,
    typing: Option<bool>,
    paste: bool,
    home_paste: bool,
    prepared: Vec<bool>,
    pending_claims: Vec<bool>,
    blank: Option<(Reservation, BlankController)>,
    next_view_trial: Option<NextViewTrial>,
    visits: Option<crate::visit_check::Visits>,
    startup_notice: Option<&'static str>,
    // Only one restored page can load before the first native UI snapshot.
    startup_event: Option<Event>,
    shell_html: Option<engine::ShellDocument>,
}
impl Browser {
    pub unsafe fn new(
        frame: Frame,
        env: ICoreWebView2Environment,
        dir: &Path,
        testing: bool,
        loaded: profile::Opened,
    ) -> Outcome<Self> {
        let typing = testing.then(crate::visit_check::typing_mode).flatten();
        let home_paste = typing.is_some()
            && std::env::args_os()
                .any(|a| a == "--benchmark-home-paste" || a == "--benchmark-home-paste-warm");
        let mut app = Self {
            startup_notice: None,
            startup_event: None,
            shell_html: None,
            frame,
            find: find::PageFind::default(),
            env,
            ui: None,
            tabs: vec![Tab::new(1)],
            active: 1,
            seq: 1,
            closed: Default::default(),
            page_history: Default::default(),
            profile_notice: if loaded.recovered {
                Some("Bookmarks and settings restored. The backup excludes history.")
            } else if !loaded.recovery_ready {
                Some("Could not update the settings backup")
            } else {
                None
            },
            pending: None,
            last_session: None,
            session_write_failed: false,
            test_origin: None,
            visits: if testing && std::env::args_os().any(|a| a == "--benchmark-traversal") {
                Some(crate::visit_check::Visits::traversal())
            } else {
                (testing && std::env::args_os().any(|a| a == "--benchmark-visits"))
                    .then(crate::visit_check::Visits::default)
            },
            memory_test: testing && std::env::args_os().any(|a| a == "--benchmark-memory"),
            wake_test: testing
                && std::env::args_os()
                    .any(|a| a == "--benchmark-wake" || a == "--benchmark-wake-warm"),
            idle_checks_left: 0,
            idle_timer: false,
            typing,
            home_paste,
            paste: home_paste
                || (typing.is_some()
                    && std::env::args_os()
                        .any(|a| a == "--benchmark-paste" || a == "--benchmark-paste-warm")),
            prepared: Vec::new(),
            pending_claims: Vec::new(),
            blank: None,
            next_view_trial: None,
            benchmark_url: if testing {
                startup::port().map(|port| format!("http://127.0.0.1:{port}/"))
            } else {
                None
            },
            db: loaded.library.into(),
            revision: Cell::new(0),
            bookmark_transfer: Default::default(),
            history_revision: Default::default(),
            tab_revision: TabRevision::default(),
            positions: Default::default(),
            sent_mode: SentMode::default(),
            dir: dir.to_path_buf(),
            rect: None,
            ready: false,
            testing,
            video: false,
        };
        if app.visits.is_some() && app.benchmark_url.is_none() {
            return Err("The navigation test requires a loopback benchmark port".into());
        }
        if app.memory_test && (app.benchmark_url.is_none() || app.visits.is_some()) {
            return Err("Memory checks need a dedicated loopback benchmark".into());
        }
        if app.memory_test && std::env::args_os().any(|a| a == "--benchmark-memory-low") {
            app.db.reduce_background_memory = true;
        }
        if app.memory_test && std::env::args_os().any(|a| a == "--benchmark-memory-idle") {
            app.db.pause_idle_tabs = true;
            app.idle_checks_left = 7;
        }
        if let Some(enabled) = app.typing {
            app.db.prepare_new_tabs = enabled && !home_paste;
        }
        if app.benchmark_url.is_some() {
            // The ordinary launch and memory comparisons never opt in.
            app.db.prepare_next_view = app.memory_test
                && app.typing.is_none()
                && std::env::args_os().any(|a| {
                    a == "--benchmark-next-view"
                        || a == "--benchmark-next-renderer"
                        || a == "--benchmark-wake-warm"
                });
            app.next_view_trial = app.db.prepare_next_view.then(NextViewTrial::default);
            if std::env::args_os().any(|a| a == "--benchmark-prepared-launch") {
                app.db.prepare_next_view = true;
            }
            if home_paste {
                app.db.prepare_next_view = typing == Some(true);
            }
        }
        app.prepare_startup();
        // Benchmark launches skip the interactive smoke checks.
        let prepare = engine::ShellDocument::new;
        app.shell_html = Some(if app.memory_test {
            let script = include_str!("../bench/memory-shell.js");
            let shell =
                interface_html().replacen("</script>", &format!("\n{script}\n</script>"), 1);
            prepare(&shell)
        } else if app.testing && app.benchmark_url.is_none() {
            prepare(&crate::shell::smoke_html())
        } else {
            prepare(interface_html())
        });
        Ok(app)
    }
    // Defer controller creation for restored background tabs until selection.
    unsafe fn restore_pages(&mut self, pages: session::Snapshot) {
        self.page_history.clear();
        let initial = self.tabs.len() == 1
            && self.active().home
            && !self.active().pinned
            && self.active().url.is_empty();
        let mut target = self.active;
        if initial && pages.active.is_some() {
            self.tabs.clear();
        }
        for (i, url) in pages.urls.into_iter().enumerate() {
            self.seq += 1;
            let mut t = Tab::new(self.seq);
            t.title = host_name(&url).unwrap_or_default();
            t.url = url;
            t.home = false;
            t.resumable = true;
            t.pinned = i < pages.pinned;
            if pages.active == Some(i) {
                target = t.id;
            }
            self.tabs.push(t);
        }
        if pages.pinned > 0 {
            self.tabs.sort_by_key(|tab| !tab.pinned);
        }
        self.choose(target, true);
    }
    unsafe fn prepare_startup(&mut self) {
        self.last_session = None;
        self.pending = None;
        let initial = if let Some(url) = &self.benchmark_url {
            Ok(Some(session::Snapshot {
                clean: true,
                active: Some(0),
                pinned: 0,
                urls: vec![url.clone()],
            }))
        } else {
            self.db
                .startup_snapshot(&self.dir, self.test_origin.as_deref())
        };
        match initial {
            Ok(Some(s)) => {
                if self.db.startup != session::Startup::Pages {
                    self.last_session = Some(s.clone());
                }
                if s.clean {
                    self.restore_pages(s);
                } else {
                    self.pending = Some(s);
                }
            }
            Ok(None) => {}
            Err(e) if e.kind() == std::io::ErrorKind::InvalidData => {
                self.startup_notice = Some("The tab list is damaged. Opened a new tab.");
                self.session_write_failed = session::store(&self.dir, None).is_err();
            }
            Err(_) => {
                self.startup_notice = Some("Could not open the tab file");
                self.session_write_failed = true;
            }
        }
    }
    unsafe fn startup(&mut self) {
        if let Some(notice) = self.startup_notice.take() {
            self.notify(notice);
        }
        self.resize();
        self.sync();
        // A fast local page can finish before the shell has its library and tab state.
        if let Some(event) = self.startup_event.take() {
            post(event);
        }
        if self.pending.is_some() {
            self.ui_cmd("recovery");
        } else if self.active().home {
            self.ui_cmd("address");
        } else if !self.testing {
            if let Some(view) = &self.active().view {
                view.focus();
            }
        }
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
        let session::Checkpoint::Write(next) = session::checkpoint(
            self.db.startup,
            clean,
            pages,
            self.pending.as_ref(),
            self.last_session.as_ref(),
            self.session_write_failed,
        ) else {
            return;
        };
        match session::store(&self.dir, next.as_ref()) {
            Ok(()) => {
                self.last_session = next;
                self.session_write_failed = false;
            }
            Err(_) => {
                if !self.session_write_failed {
                    self.notify("Could not update the tab file");
                }
                self.session_write_failed = true;
            }
        }
    }
    fn index(&self, id: u64) -> Option<usize> {
        self.positions.find(&self.tabs, id, |t| t.id)
    }
    fn active(&self) -> &Tab {
        &self.tabs[self.index(self.active).unwrap()]
    }
    fn tell(&self, msg: impl serde::Serialize) {
        if let Some(ui) = &self.ui {
            unsafe { ui.tell(msg) }
        }
    }
    fn notify(&self, text: &str) {
        self.tell(json!({"kind":"notice","text":tr(text)}))
    }
    fn send_locale(&self) {
        let locale = self.db.locale;
        self.tell(json!({"kind":"locale","locale":locale,"labels":locale.labels()}));
    }
    fn library(&self) {
        let revision = self.revision.get() + 1;
        self.revision.set(revision);
        let snapshot = crate::shell::LibraryUpdate::Library {
            revision,
            history_revision: self.history_revision.next(),
            data: &self.db,
        };
        if let Some(ui) = &self.ui {
            unsafe { ui.tell_library(snapshot) }
        }
    }
    fn persist(&self) -> bool {
        let saved = self.db.save(&self.dir).is_ok();
        if !saved {
            self.notify("Could not save the profile or update its backup");
        }
        saved
    }
    fn save(&self) {
        self.persist();
        self.library();
    }
    fn save_visit(&mut self) -> bool {
        let saved = self.db.save_visit(&self.dir).is_ok();
        if !saved {
            self.notify("Could not save the profile or update its backup");
        }
        self.tell(self.history_revision.push(&self.db.history[0]));
        saved
    }
    unsafe fn sync(&self) {
        self.sync_with(SyncMode::Full);
    }
    unsafe fn sync_with(&self, mode: SyncMode) {
        if !self.ready {
            return;
        }
        let t = self.active();
        if !matches!(
            mode,
            SyncMode::Move { .. }
                | SyncMode::Append {
                    background: true,
                    ..
                }
        ) && !matches!(mode, SyncMode::Update(i) | SyncMode::Insert(i) if self.tabs.get(i).is_some_and(|tab| tab.id != self.active))
        {
            self.frame.set_caption(t.name());
        }
        let max = IsZoomed(self.frame.hwnd).as_bool();
        let full = self.frame.full();
        self.tell(crate::tab_state::State {
            payload: self.tab_revision.payload(mode, &self.tabs),
            retry: t.retry_token(),
            active: self.active,
            home: t.home,
            back: !t.home,
            forward: if t.home { !t.url.is_empty() } else { t.forward },
            max,
            full,
            recovery: self.pending.as_ref().map_or(0, |s| s.urls.len()),
            zoom: (100.0 * t.zoom).round() as i32,
            reopen: !self.closed.is_empty(),
        });
        self.sent_mode.synced(max, full);
    }
    unsafe fn sync_window_mode(&self) {
        if !self.ready {
            return;
        }
        if let Some(message) = self
            .sent_mode
            .change(IsZoomed(self.frame.hwnd).as_bool(), self.frame.full())
        {
            self.tell(message);
        }
    }
    unsafe fn set_idle_timer(&mut self, enabled: bool) -> bool {
        if self.idle_timer == enabled {
            return true;
        }
        if enabled {
            if !self.ui.as_ref().is_some_and(View::supports_idle_control)
                || SetTimer(Some(self.frame.hwnd), idle::TIMER, idle::INTERVAL_MS, None) == 0
            {
                return false;
            }
        } else {
            let _ = KillTimer(Some(self.frame.hwnd), idle::TIMER);
        }
        self.idle_timer = enabled;
        self.refresh_idle();
        true
    }
    unsafe fn refresh_idle(&self) {
        for tab in &self.tabs {
            if let Some(view) = &tab.view {
                view.track_idle(self.idle_timer && tab.idle_candidate(self.active));
            }
        }
    }
    unsafe fn sweep_idle(&self, immediate: bool) -> usize {
        // A timer message can already be queued when the setting is disabled.
        if !self.idle_timer || !self.ready || !self.db.pause_idle_tabs {
            return 0;
        }
        let mut started = 0;
        for tab in &self.tabs {
            if tab.idle_candidate(self.active) {
                if let Some(view) = &tab.view {
                    started += usize::from(view.try_pause(tab.id, &tab.url, immediate));
                }
            }
        }
        started
    }
    // The native frame still owns DPI, regions and panel hit testing. Hidden
    // pages receive their current bounds when they become visible again.
    unsafe fn resize_bounds(&self) {
        let active = self.active();
        let (bar, web) = self.frame.layout(
            active.home,
            self.rect,
            if self.db.show_bar { 120 } else { 88 },
        );
        if let Some(v) = &self.ui {
            v.set_bounds(bar);
        }
        if !active.home {
            if let Some(v) = &active.view {
                v.set_bounds(web);
            }
        }
    }
    unsafe fn resize(&self) {
        self.resize_bounds();
        if let Some(v) = &self.ui {
            v.set_visible(!self.frame.full());
        }
        for tab in &self.tabs {
            if let Some(v) = &tab.view {
                let visible = tab.id == self.active && !tab.home;
                // Keep the live page, form state, scripts and network connections.
                v.set_memory_target(self.db.reduce_background_memory && !visible);
                v.set_visible(visible);
                if self.idle_timer {
                    v.track_idle(tab.idle_candidate(self.active));
                }
            }
        }
    }
    unsafe fn choose(&mut self, id: u64, focus: bool) {
        self.choose_with(id, focus, SyncMode::Full);
    }
    fn release_unused_blank(&mut self) {
        if self.blank.as_ref().is_some_and(|(slot, blank)| {
            !slot.enabled(&self.db) || slot.consumed(self.active, self.seq) || blank.expired()
        }) {
            self.blank = None;
        }
    }
    fn queued_background(&mut self, first: u64) {
        if let Some((slot, _)) = &mut self.blank {
            *slot = slot.queued(first);
        }
        self.release_unused_blank();
    }
    unsafe fn reserve_blank(&mut self, slot: Reservation) {
        if self
            .blank
            .as_ref()
            .is_some_and(|(reserved, blank)| reserved.id() == slot.id() && !blank.expired())
        {
            return;
        }
        // The same timer belongs to either the draft or the spare. Drop the
        // old owner before arming another one, without passing any address.
        self.blank = None;
        self.blank =
            BlankController::request(&self.env, self.frame.content, self.frame.hwnd, slot.id())
                .map(|blank| (slot, blank));
    }
    unsafe fn prepare_next_view(&mut self, id: u64) {
        if !self.db.prepare_next_view || self.active != id {
            return;
        }
        let tab = self.active();
        if tab.home || tab.view.is_none() || safe_url(&tab.url).is_none() {
            return;
        }
        if let Some(next) = self.seq.checked_add(1) {
            self.reserve_blank(Reservation::Next(next));
        }
    }
    // Start the request before any synchronous window placement. The caller
    // publishes the resulting tab (including a failed mute restore) and lays
    // it out before the next Windows message can be dispatched.
    unsafe fn attach_page(&mut self, i: usize, c: ICoreWebView2Controller) -> Outcome<bool> {
        let id = self.tabs[i].id;
        self.tabs[i].pending_controller = None;
        if self.memory_test && self.typing.is_none() && i > 0 {
            startup::mark_tab(id, "controller");
        }
        let v = View::attach(c, id, self.db.save_passwords)?;
        let url = self.tabs[i].url.clone();
        if let Some(zoom) = self.tabs[i].resume_zoom {
            let _ = v.ctl.SetZoomFactor(zoom);
        }
        let mute_changed = self.tabs[i].restore_mute(|| {
            v.web
                .cast::<ICoreWebView2_8>()
                .and_then(|w| w.SetIsMuted(true))
                .is_ok()
        });
        self.tabs[i].view = Some(v);
        let v = self.tabs[i].view.as_ref().unwrap();
        startup::mark("page_nav");
        if self.memory_test && self.typing.is_none() && i > 0 {
            startup::mark_tab(id, "navigate");
        }
        let submitted = v.navigate(&url);
        if !submitted {
            v.navigation_error(id)
        }
        Ok(mute_changed)
    }
    // Both callers publish the selected tab and lay it out immediately after
    // this call. Attach a ready blank now, including on Enter from Home, so
    // that the first layout includes the page. A pending claim still owns
    // its original callback. Retry a failed attachment once as a normal open.
    unsafe fn start_controller(&mut self, index: usize, claim: Option<BlankClaim>) {
        match claim {
            Some(BlankClaim::Ready(c)) => {
                if self.attach_page(index, c.clone()).is_ok() {
                    return;
                }
                let _ = c.Close();
            }
            Some(BlankClaim::Pending(request)) => {
                self.tabs[index].pending_controller = Some(request);
                return;
            }
            None => {}
        }
        let id = self.tabs[index].id;
        if let Err(e) = create(&self.env, self.frame.content, id) {
            post(Event::Error(id, e.to_string()));
        }
    }
    unsafe fn choose_with(&mut self, id: u64, focus: bool, mode: SyncMode) {
        let Some(i) = self.index(id) else { return };
        self.page_history.clear();
        let target = &self.tabs[i];
        let inserted = matches!(mode, SyncMode::Insert(at) if at == i);
        let opening = self.db.prepare_next_view && Reservation::opening(target, i, mode);
        let wake = (self.active != id && target.pending_controller.is_none()).then_some((i, id));
        let mode = mode.for_target(target.home, target.view.is_some(), target.busy, wake);
        let waking = self
            .blank
            .as_ref()
            .is_some_and(|(slot, _)| slot.for_wake(&self.db, mode, target, self.seq));
        let keep = self.db.prepare_next_view
            && self.blank.as_ref().is_some_and(|(slot, blank)| {
                slot.keep(target, inserted, self.active, self.seq) && !blank.expired()
            });
        if !opening && !waking && !keep {
            self.blank = None;
        }
        self.find.end(self.active);
        if self.tabs[i].suspended() {
            self.tabs[i].busy = true;
            if self.memory_test && self.typing.is_none() && i > 0 {
                startup::mark_tab(id, "request");
            }
            let claim = if opening {
                self.blank.take().and_then(|(_, blank)| blank.claim(id))
            } else if waking {
                let ready = self
                    .blank
                    .take()
                    .and_then(|(slot, blank)| blank.take_ready(slot.id()));
                if ready.is_some() && self.testing && self.benchmark_url.is_none() {
                    self.tell(json!({"kind":"wakeSpare","id":id}));
                }
                ready.map(BlankClaim::Ready)
            } else {
                None
            };
            if let Some(trial) = &mut self.next_view_trial {
                if opening || (self.wake_test && i > 0 && matches!(mode, SyncMode::Activate { .. }))
                {
                    trial.record(&claim);
                }
            }
            self.start_controller(i, claim);
        }
        if self.active != id || self.tabs[i].home {
            self.frame.fullscreen(false);
            self.video = false;
        }
        self.active = id;
        self.rect = None;
        self.tell(json!({"kind":"dismiss"}));
        self.resize();
        self.sync_with(mode);
        if focus {
            if self.active().home {
                self.ui_cmd("address");
                // The spare may have expired while the reader was on the
                // previous page. Start a blank only on a fresh foreground
                // insertion, without renewing an inherited spare's timer.
                let slot = Reservation::Next(id);
                if inserted
                    && slot.enabled(&self.db)
                    && slot.keep(self.active(), true, id, self.seq)
                {
                    if !keep {
                        self.reserve_blank(slot);
                    }
                    if self.blank.is_some() {
                        self.tell(json!({"kind":"preparedHome","id":id}));
                    }
                }
            } else if !self.testing {
                if let Some(v) = &self.active().view {
                    v.focus()
                }
            }
        }
    }
    unsafe fn ui_cmd(&mut self, name: &str) {
        if self.frame.full() {
            self.frame.fullscreen(false);
            self.resize();
            self.sync_window_mode();
        }
        if !self.testing {
            if let Some(v) = &self.ui {
                v.focus()
            }
        }
        self.tell(json!({"kind":"action","cmd":name}));
    }
    unsafe fn open(&mut self, url: Option<String>) -> Outcome<()> {
        self.open_at(self.tabs.len(), url, false)
    }
    unsafe fn open_at(&mut self, index: usize, url: Option<String>, pinned: bool) -> Outcome<()> {
        let id = self.seq + 1;
        let Some(mut tab) = Tab::opening(id, url) else {
            return Ok(());
        };
        tab.pinned = pinned;
        self.seq = id;
        self.tabs.insert(index, tab);
        // choose starts a controller for the new address. Publish the tab
        // once with its real URL so the shell never renders a temporary Home.
        self.choose_with(id, true, SyncMode::Insert(index));
        Ok(())
    }
    unsafe fn navigate(&mut self, url: String) -> Outcome<()> {
        let Some(s) = safe_url(&url) else {
            return Ok(());
        };
        let id = self.active;
        let idx = self.index(id).unwrap();
        let tab = &mut self.tabs[idx];
        let attached = tab.view.is_some();
        let init = !attached && !tab.busy;
        if !tab.begin_navigation(s, |view, address| view.is_none_or(|v| v.navigate(address))) {
            self.sync();
            self.notify("Address unavailable");
            return Ok(());
        }
        if init {
            let claim = self.blank.take().and_then(|(_, blank)| blank.claim(id));
            let ready = matches!(claim, Some(BlankClaim::Ready(_)));
            if self.typing.is_some() {
                self.prepared.push(ready);
                self.pending_claims
                    .push(matches!(claim, Some(BlankClaim::Pending(_))));
            }
            self.start_controller(idx, claim);
            if ready
                && self.testing
                && self.benchmark_url.is_none()
                && self.tabs[idx].view.is_some()
            {
                self.tell(json!({"kind":"homeAttached","id":id}));
            }
        }
        self.choose_with(id, true, SyncMode::Update(idx));
        Ok(())
    }
    unsafe fn unload(&mut self, id: u64, url: &str) {
        let Some(i) = self.index(id) else { return };
        let tab = &mut self.tabs[i];
        if crate::unload::eligible(tab, self.active, url)
            && Self::release_view(tab, &mut self.find, url)
        {
            self.sync();
        }
    }
    unsafe fn release_view(tab: &mut Tab, find: &mut find::PageFind, url: &str) -> bool {
        if !tab.view.as_ref().is_some_and(|v| v.has_committed_url(url)) {
            return false;
        }
        find.end(tab.id);
        tab.view = None;
        tab.back = false;
        tab.forward = false;
        tab.resume_zoom = Some(tab.zoom);
        true
    }
    unsafe fn close(&mut self, id: u64) {
        let Some(i) = self.index(id) else { return };
        if self.tabs.len() == 1 {
            self.tabs[i].resumable = false;
            post(Event::Quit);
            return;
        }
        self.closed.record(&self.tabs, i);
        let _removed = self.tabs.remove(i);
        let mode = SyncMode::Remove { index: i, id };
        if id == self.active {
            self.choose_with(self.tabs[i.min(self.tabs.len() - 1)].id, true, mode)
        } else {
            self.sync_with(mode)
        }
    }
    fn password_panel(&self) {
        let site = if self.active().home {
            ""
        } else {
            &self.active().url
        };
        match vault::panel(&self.dir, site) {
            Ok(info) => self.tell(info),
            Err(msg) => self.notify(msg),
        }
    }
    // Chrome owns its session. Let that browser open the requested page itself.
    fn chrome(&self, settings: bool, chosen: Option<&str>) {
        let mut command =
            std::process::Command::new(r"C:\Program Files\Google\Chrome\Application\chrome.exe");
        command.arg("--profile-directory=Default");
        if settings {
            command.arg("chrome://password-manager/settings");
        } else if chosen.is_some() || !self.active().home {
            let Some(address) = public_page(chosen.unwrap_or(&self.active().url)) else {
                self.notify("No page address available");
                return;
            };
            command.arg(address);
        }
        if command.spawn().is_err() {
            self.notify("Could not open Google Chrome")
        }
    }
    // The harness needs native view counts as well as document layout checks.
    fn memory_checkpoint(&self, stage: &str) -> Outcome<bool> {
        let origin = self
            .benchmark_url
            .as_deref()
            .ok_or("Missing benchmark origin")?;
        let (total, selected) = match stage {
            "one" => (1, 0),
            "queued" if self.wake_test => (8, 0),
            "eight" | "released" => (8, 7),
            "restored" => (8, 0),
            _ => return Err("Unexpected memory checkpoint".into()),
        };
        if self.tabs.len() != total || self.tabs[selected].id != self.active {
            return Err("Memory test selected the wrong tab".into());
        }
        for (i, tab) in self.tabs.iter().enumerate() {
            let expected = if i == 0 {
                origin.to_owned()
            } else {
                format!("{origin}page/{i}")
            };
            let asleep = (stage == "queued" && i > 0)
                || (i < 7 && (stage == "released" || (stage == "restored" && i > 0)));
            if tab.url != expected
                || tab.home
                || tab.busy
                || tab.pinned
                || tab.pending_controller.is_some()
                || tab.suspended() != asleep
                || tab.view.is_some() == asleep
            {
                return Err("Incorrect memory test tab state".into());
            }
            if let Some(view) = &tab.view {
                // WebView2 automatically lowers the target while suspended.
                let low = (self.db.reduce_background_memory
                    || (self.db.pause_idle_tabs && stage == "eight"))
                    && i != selected;
                if unsafe { view.memory_target() } != Some(low) {
                    return Err("Unexpected memory target for the test tab".into());
                }
                if self.db.pause_idle_tabs
                    && unsafe { view.is_paused() } != Some(stage == "eight" && i != selected)
                {
                    return Err("Unexpected idle state for the test tab".into());
                }
            }
        }
        let ids: Vec<_> = self.tabs.iter().map(|t| t.id).collect();
        if stage == "restored" {
            if let Some(trial) = &self.next_view_trial {
                let mut receipt = json!({"enabled":true,"ready":trial.count("ready"),
                    "pending":trial.count("pending"),"miss":trial.count("miss")});
                if self.wake_test {
                    receipt["outcomes"] = json!(trial.outcomes);
                }
                serde_json::to_writer(
                    fs::File::create_new(self.dir.join("benchmark-next-view.json"))?,
                    &receipt,
                )?;
            }
        }
        let path = self.dir.join(format!("benchmark-memory-{stage}"));
        let temp = path.with_extension("tmp");
        fs::write(&temp, serde_json::to_vec(&ids)?)?;
        fs::rename(temp, path)?;
        Ok(stage != "restored")
    }
    unsafe fn history_ready(
        &mut self,
        query: crate::page_history::Query,
        mut entries: Vec<crate::page_history::Entry>,
    ) {
        use crate::page_history::Response;
        let index = self.index(self.active).unwrap();
        let tab = &self.tabs[index];
        if query.id != self.active
            || tab.home
            || tab.busy
            || !tab
                .view
                .as_ref()
                .is_some_and(|v| v.has_committed_url(&tab.url))
        {
            entries.clear();
        }
        match self.page_history.finish(query, &tab.url, entries) {
            Response::Reply(message) => self.tell(message),
            Response::Jump { key: Some(key), .. } => {
                if !tab
                    .view
                    .as_ref()
                    .is_some_and(|v| v.history_jump(query.id, key).is_ok())
                {
                    self.notify("Page history changed. Try again.");
                }
            }
            Response::Jump { key: None, .. } | Response::Stale => {
                self.notify("Page history changed. Try again.");
            }
            Response::Ignored => {}
        }
    }
    unsafe fn command(&mut self, m: Value) -> Outcome<bool> {
        let name = m["cmd"].as_str().unwrap_or("");
        let id = m["id"].as_u64().unwrap_or(self.active);
        let url = m["url"].as_str().unwrap_or("");
        let i = self.index(self.active).unwrap();
        match name {
            "ready" if self.ready && self.testing => return Err("Duplicate shell ready".into()),
            "ready" if !self.ready => {
                startup::mark("shell_ready");
                if !self.testing {
                    let _ = KillTimer(Some(self.frame.hwnd), 44);
                }
                self.ready = true;
                // Send capabilities with the initial locale, before the first
                // library and tab state. Later language changes keep the same host.
                let locale = self.db.locale;
                let memory = self.ui.as_ref().is_some_and(View::supports_memory_control);
                let idle = self.ui.as_ref().is_some_and(View::supports_idle_control);
                self.tell(
                    json!({"kind":"locale","locale":locale,"labels":locale.labels(),
                    "controls":{"memory":memory,"idle":idle}}),
                );
                if idle && self.db.pause_idle_tabs && !self.set_idle_timer(true) {
                    self.db.pause_idle_tabs = false;
                    self.notify("WebView2 does not support this setting");
                }
                self.resize();
                if let Some(message) = self.profile_notice.take() {
                    self.notify(message)
                }
                self.library();
                if self.testing && self.benchmark_url.is_none() {
                    self.test_origin = Some(smoke::server()?);
                } else if !self.testing
                    || (self.benchmark_url.is_some() && startup::on_test_desktop())
                {
                    let _ = ShowWindow(self.frame.hwnd, SW_SHOW);
                }
                self.startup();
                if let Some(url) = &self.benchmark_url {
                    // The state message must reach the shell before it can acknowledge layout.
                    let mut message = json!({"kind":"benchmarkShell","id":self.active,"url":url,
                        "typing":self.typing.is_some()});
                    if self.paste {
                        message["paste"] = json!(true);
                    }
                    if self.home_paste {
                        message["homePaste"] = json!(true);
                    }
                    if self.wake_test {
                        message["wake"] = json!(true);
                    }
                    self.tell(message);
                } else if self.testing {
                    self.tell(json!({"kind":"check","url":self.test_origin,"online":std::env::args_os().any(|s|s=="--online-test")}));
                }
            }
            "syncHistory" if self.ready => {
                self.tell(self.history_revision.snapshot(&self.db.history));
            }
            "interfaceError" if self.testing => {
                let line = m["line"].as_u64().unwrap_or_default();
                return Err(format!("Interface error at script line {line}").into());
            }
            "benchmarkExpireSpare" if self.home_paste && self.memory_test && self.ready => {
                // Simulate an expired spare before starting the next clock.
                // Keep normal replenishment during navigation and RAM sampling.
                if m["id"].as_u64() != Some(self.active)
                    || self.active().home
                    || self.active().busy
                    || self.active().view.is_none()
                    || i != self.prepared.len()
                    || i + 1 != self.tabs.len()
                    || i >= 7
                    || self.blank.as_ref().is_some_and(|(owner, _)| {
                        *owner != Reservation::Next(self.seq + 1) || !owner.enabled(&self.db)
                    })
                {
                    return Err("Unexpected state before Home paste".into());
                }
                self.blank = None;
                self.tell(json!({"kind":"benchmarkNoSpare","id":self.active}));
            }
            "benchmarkDraft" if self.typing.is_some() && self.memory_test && self.ready => {
                if i == 1 && m["id"].as_u64() == Some(self.active) && self.active().home {
                    fs::File::create_new(self.dir.join("benchmark-first-draft"))?;
                }
            }
            "prepareNewTabs" if self.ready => {
                if let Some(enabled) = m["enabled"].as_bool() {
                    self.db.prepare_new_tabs = enabled;
                    self.release_unused_blank();
                    self.save();
                }
            }
            "spareRenderer" if self.ready && self.benchmark_url.is_none() => {
                if let Some(enabled) = m["enabled"].as_bool() {
                    if enabled != self.db.spare_renderer {
                        self.db.spare_renderer = enabled;
                        self.save();
                    }
                }
            }
            "prepareNextView" if self.ready && self.benchmark_url.is_none() => {
                if let Some(enabled) = m["enabled"].as_bool() {
                    if enabled != self.db.prepare_next_view {
                        self.db.prepare_next_view = enabled;
                        self.release_unused_blank();
                        let tab = self.active();
                        if enabled
                            && !tab.home
                            && !tab.busy
                            && tab
                                .view
                                .as_ref()
                                .is_some_and(|v| v.has_committed_url(&tab.url))
                        {
                            self.prepare_next_view(self.active);
                        }
                        self.save();
                    }
                }
            }
            "cancelPrepare"
                if m["id"].as_u64() == Some(self.active)
                    && self.tabs[i].home
                    && self
                        .blank
                        .as_ref()
                        .is_some_and(|(slot, _)| slot.id() == self.active) =>
            {
                self.blank = None;
            }
            "preparePage" if self.ready && self.db.prepare_new_tabs => {
                let tab = &self.tabs[i];
                if m["id"].as_u64() == Some(self.active)
                    && tab.home
                    && tab.url.is_empty()
                    && tab.view.is_none()
                    && !tab.busy
                    && tab.pending_controller.is_none()
                {
                    self.reserve_blank(Reservation::Typing(self.active));
                }
            }
            "benchmarkTyped" if self.typing.is_some() && self.memory_test && self.ready => {
                let times: [f64; 7] = serde_json::from_value(m["times"].clone())?;
                let delays: [f64; 7] = serde_json::from_value(m["delays"].clone())?;
                let ids: [u64; 7] = serde_json::from_value(m["ids"].clone())?;
                let min_delay = if self.paste { 0.0 } else { 250.0 };
                if !times.iter().all(|t| *t > 0.0 && *t < 39000.0)
                    || !delays.iter().all(|d| (min_delay..5000.0).contains(d))
                    || self.prepared.len() != 7
                    || self.pending_claims.len() != 7
                    || self.tabs.len() != 8
                    || self.active != ids[6]
                    || self.tabs.iter().skip(1).map(|t| t.id).ne(ids)
                    || self
                        .tabs
                        .iter()
                        .any(|t| t.view.is_none() || t.busy || t.home)
                {
                    return Err("Invalid typed navigation sequence".into());
                }
                let mut trace = json!({"times":times, "delays":delays,
                    "ids":ids,"prepared":self.prepared,"pending":self.pending_claims,"paste":self.paste});
                if self.home_paste {
                    let lead: [f64; 7] = serde_json::from_value(m["lead"].clone())?;
                    let opening: [f64; 7] = serde_json::from_value(m["opening"].clone())?;
                    if !(0..7).all(|i| {
                        (110.0..2000.0).contains(&lead[i])
                            && opening[i] < 39000.0
                            && opening[i] + 0.001 >= lead[i] + delays[i] + times[i]
                    }) {
                        return Err("Invalid Home paste timings".into());
                    }
                    trace["lead"] = json!(lead);
                    trace["opening"] = json!(opening);
                }
                let file = fs::File::create_new(self.dir.join("benchmark-typing.json"))?;
                serde_json::to_writer(file, &trace)?;
            }
            "benchmarkSwitches" if self.memory_test && self.ready => {
                let times: [f64; 14] = serde_json::from_value(m["times"].clone())?;
                if !times.iter().all(|t| *t > 0.0 && *t < 39000.0)
                    || self.tabs.len() != 8
                    || self.active != self.tabs[7].id
                    || self
                        .tabs
                        .iter()
                        .any(|t| t.view.is_none() || t.busy || t.home)
                {
                    return Err("Invalid memory test switch sequence".into());
                }
                if self.db.pause_idle_tabs
                    && self
                        .tabs
                        .iter()
                        .any(|t| t.view.as_ref().and_then(|v| v.is_paused()) != Some(false))
                {
                    return Err("A selected tab was still paused".into());
                }
                fs::write(
                    self.dir.join("benchmark-switches.json"),
                    serde_json::to_vec(&times)?,
                )?;
            }
            "benchmarkMemory" if self.memory_test && self.ready => {
                let stage = m["stage"].as_str().unwrap_or("");
                if stage == "eight" && self.idle_checks_left > 0 {
                    // All pages have reported their visibility and layout. Skip only
                    // the five-minute delay and wait for every engine callback.
                    if !self.idle_timer || self.tabs.len() != 8 || self.active != self.tabs[7].id {
                        return Err("Idle measurement is unavailable".into());
                    }
                    if self.sweep_idle(true) != 7 {
                        return Err("Could not start all seven idle checks".into());
                    }
                } else {
                    return self.memory_checkpoint(stage);
                }
            }
            "visitReady" if self.testing && self.ready => {
                if let (Some(visits), Some(base)) = (&mut self.visits, &self.benchmark_url) {
                    if m["ok"] != true
                        || m["id"].as_u64() != Some(self.active)
                        || self.tabs.len() != 1
                    {
                        return Err("Navigation shell did not show the selected page".into());
                    }
                    let step = usize::try_from(m["step"].as_u64().ok_or("Missing visit step")?)?;
                    visits.confirm(base, step, &self.db.history)?;
                    fs::File::create_new(self.dir.join(format!("benchmark-visit-{step}")))?;
                }
            }
            "benchmarkShellReady" if self.testing && self.ready && self.benchmark_url.is_some() => {
                if m["ok"] != true || m["id"].as_u64() != Some(self.active) {
                    return Err("Benchmark shell did not lay out the active tab".into());
                }
                startup::mark("shell_layout");
                fs::write(self.dir.join("benchmark-shell-ready"), b"")?;
            }
            "testRestart" if self.testing => {
                self.blank = None;
                if m["clean"] == true {
                    self.checkpoint(true);
                }
                self.seq += 1;
                self.tabs = vec![Tab::new(self.seq)];
                self.active = self.seq;
                self.closed.clear();
                self.db = profile::open(&self.dir)?.library.into();
                self.set_idle_timer(self.db.pause_idle_tabs);
                self.library();
                self.prepare_startup();
                self.startup();
            }
            "testPreparation" if self.testing => {
                let slot = self.blank.as_ref().map(|(slot, _)| *slot);
                self.tell(json!({"kind":"preparation","pending":self.blank.is_some(),
                    "ready":self.blank.as_ref().is_some_and(|(_, blank)| blank.ready()),
                    "reserved":slot.map(Reservation::id),
                    "source":slot.map(|owner| match owner {
                        Reservation::Next(_) => "next",
                        Reservation::Typing(_) => "typing",
                        Reservation::Queued(_) => "queued",
                    }),
                    "nextEnabled":self.db.prepare_next_view,
                    "view":self.active().view.is_some(),"busy":self.active().busy}));
            }
            "testIdleSweep" if self.testing && self.ready && self.benchmark_url.is_none() => {
                self.sweep_idle(true);
            }
            "testIdleState" if self.testing && self.ready && self.benchmark_url.is_none() => {
                let mut tabs = Vec::new();
                for tab in &self.tabs {
                    if let Some(view) = &tab.view {
                        let paused = view.is_paused().ok_or("Could not query idle state")?;
                        tabs.push(json!({"id":tab.id,"paused":paused}));
                    }
                }
                self.tell(json!({"kind":"idleState","tabs":tabs}));
            }
            "testMemoryTargets" if self.testing => {
                let targets: Vec<_> = self
                    .tabs
                    .iter()
                    .filter_map(|t| {
                        t.view
                            .as_ref()
                            .map(|view| json!({"id":t.id,"low":view.memory_target()}))
                    })
                    .collect();
                self.tell(json!({"kind":"memoryTargets","targets":targets}));
            }
            "testSession" if self.testing => {
                self.tell(json!({"kind":"sessionStatus","views":self.tabs.iter().filter(|t| t.view.is_some()).count(),
                    "stored":self.dir.join("tabs.json").exists()}));
            }
            "capture" if self.testing => {
                use windows::Win32::UI::Shell::SHCreateStreamOnFileEx;
                let site = m["page"].as_bool().unwrap_or(false);
                let file = self.dir.join(if site {
                    "page.png"
                } else if m["recovery"] == true {
                    "recovery.png"
                } else {
                    "Luma.png"
                });
                let stream = SHCreateStreamOnFileEx(
                    &HSTRING::from(file.as_os_str()),
                    STGM_CREATE.0 | STGM_WRITE.0 | STGM_SHARE_EXCLUSIVE.0,
                    0,
                    true,
                    None,
                )?;
                if let Some(v) = if site {
                    self.active().view.as_ref()
                } else {
                    self.ui.as_ref()
                } {
                    let _ = v.web.CapturePreview(
                        COREWEBVIEW2_CAPTURE_PREVIEW_IMAGE_FORMAT_PNG,
                        &stream,
                        &CapturePreviewCompletedHandler::create(Box::new(move |r| {
                            trace(&format!("Screenshot {r:?}"));
                            post(Event::Captured(r.is_ok()));
                            Ok(())
                        })),
                    );
                }
            }
            "testSave" if self.testing => {
                let ok = self
                    .active()
                    .view
                    .as_ref()
                    .and_then(|v| v.web.Settings().ok())
                    .and_then(|s| s.cast::<ICoreWebView2Settings4>().ok())
                    .is_some_and(|s| read_bit(|b| s.IsPasswordAutosaveEnabled(b)));
                self.tell(json!({"kind":"saveStatus","value":ok}));
            }
            "testFrame" if self.testing => {
                self.tell(json!({"kind":"testFrame","ok":self.frame.single_titlebar()}))
            }
            "testResize"
                if self.testing
                    && self.ready
                    && self.benchmark_url.is_none()
                    && !IsWindowVisible(self.frame.hwnd).as_bool()
                    && !self.frame.full() =>
            {
                if let Some(wider) = m["wider"].as_bool() {
                    let mut rect = RECT::default();
                    GetWindowRect(self.frame.hwnd, &mut rect)?;
                    SetWindowPos(
                        self.frame.hwnd,
                        None,
                        0,
                        0,
                        rect.right - rect.left + if wider { 96 } else { -96 },
                        rect.bottom - rect.top,
                        SWP_NOACTIVATE | SWP_NOMOVE | SWP_NOZORDER,
                    )?;
                }
            }
            "testRegion" if self.testing => {
                use windows::Win32::Graphics::Gdi::*;
                let region = CreateRectRgn(0, 0, 0, 0);
                GetWindowRgn(self.frame.bar, region);
                let [x, y] =
                    serde_json::from_value::<[i32; 2]>(m["point"].clone()).unwrap_or([40, 250]);
                let covered = m["covered"] == true;
                let ok = PtInRegion(region, 40, 24).as_bool()
                    && PtInRegion(region, x, y).as_bool() == covered;
                let _ = DeleteObject(region.into());
                self.tell(json!({"kind":"region","ok":ok}));
            }
            "finishCheck" if self.testing => {
                fs::write(self.dir.join("result.json"), serde_json::to_vec_pretty(&m)?)?;
                if m["ok"] != true {
                    return Err("Self-test failed".into());
                }
                return Ok(false);
            }
            "licenses" => {
                const NOTICES: &str = concat!(
                    include_str!("../LICENSE"),
                    "\n",
                    include_str!("../THIRD_PARTY.md"),
                    "\n",
                    include_str!(concat!(env!("OUT_DIR"), "/notices.txt"))
                );
                self.tell(json!({"kind":"licenses","text":NOTICES}));
            }
            "vault" => self.password_panel(),
            "importCSV" if !self.testing => match vault::picker(self.frame.hwnd, &self.dir) {
                Ok(Some(result)) => {
                    self.password_panel();
                    self.tell(result)
                }
                Ok(None) => self.password_panel(),
                Err(msg) => self.tell(json!({"kind":"vaultError","message":tr(msg)})),
            },
            "copyLogin" | "copySecret" if !self.testing && !self.active().home => {
                let tab = self.active();
                if !tab.busy && self.active == id {
                    if let (Some(v), Some(n)) = (&tab.view, m["index"].as_u64()) {
                        let result = vault::copy_one(
                            self.frame.hwnd,
                            &self.dir,
                            v,
                            n as usize,
                            name == "copySecret",
                        );
                        self.notify(result.err().unwrap_or("Copied for 30 seconds"));
                        v.focus();
                    }
                } else {
                    self.notify("Wait for the site to load, then choose the entry again")
                }
            }
            "deleteImported" if !self.testing => match vault::forget(self.frame.hwnd, &self.dir) {
                Ok(()) => self.password_panel(),
                Err(msg) => self.notify(msg),
            },
            "openChrome" | "chromePasswords" if !self.testing => {
                self.chrome(name == "chromePasswords", None)
            }
            "chromeBookmark" if !self.testing => {
                if let Some(link) = self
                    .db
                    .stars
                    .iter()
                    .chain(&self.db.pins)
                    .find(|l| l.url == url)
                {
                    self.chrome(false, Some(&link.url));
                }
            }
            "closeWindow" => return Ok(false),
            "minimize" if !self.testing => {
                let _ = ShowWindow(self.frame.hwnd, SW_MINIMIZE);
            }
            "maximize" if !self.testing => self.frame.maximize(),
            "drag" | "topResize" if !self.testing => self.frame.drag(name == "topResize"),
            "fullscreen" if !self.active().home && !self.testing => {
                self.frame.fullscreen(!self.frame.full());
                self.resize();
                self.sync_window_mode()
            }
            "panel" => {
                let rect = serde_json::from_value::<[i32; 4]>(m["rect"].clone())
                    .ok()
                    .filter(|r| r.iter().all(|v| (-100..=32000).contains(v)));
                if rect != self.rect {
                    self.rect = rect;
                    self.resize_bounds();
                }
            }
            "language" => {
                if matches!(m["value"].as_str(), Some("en" | "es" | "ru")) {
                    self.db.locale = serde_json::from_value(m["value"].clone())?;
                    i18n::select(self.db.locale);
                    self.send_locale();
                    self.save();
                    self.sync();
                }
            }
            "setHome" if self.ready => {
                match profile::save_home(&self.dir, &mut self.db, &m, self.test_origin.as_deref()) {
                    Ok(backup) => {
                        self.library();
                        self.tell(json!({"kind":"homeSaved","ok":true,"backup":backup}));
                    }
                    Err(error) => self.tell(json!({"kind":"homeSaved","ok":false,"error":error})),
                }
            }
            "startup" => {
                let pages = m["value"] == "pages";
                let saved =
                    profile::save_startup(&self.dir, &mut self.db, &m, self.test_origin.as_deref());
                if let Ok(backup) = saved {
                    if matches!(
                        self.db.startup,
                        session::Startup::New | session::Startup::Pages
                    ) {
                        self.pending = None;
                    }
                    if !backup {
                        self.notify("Could not update the settings backup");
                    }
                    self.sync();
                } else if !pages {
                    self.notify("Could not save the profile or update its backup");
                }
                if saved.is_ok() || !pages {
                    self.library();
                }
                if pages {
                    self.tell(
                        json!({"kind":"startupResult","ok":saved.is_ok(),"error":saved.err()}),
                    );
                }
            }
            "restoreTabs" | "discardTabs" => {
                if let Some(s) = self.pending.take() {
                    if name == "restoreTabs" {
                        self.restore_pages(s);
                    } else {
                        self.sync();
                        if self.active().home {
                            self.ui_cmd("address");
                        }
                    }
                }
            }
            "new" => self.open(None)?,
            "newRight" => {
                if let Some(at) = m["id"].as_u64().and_then(|anchor| {
                    tab_order::right_of(&self.tabs, anchor, |t| (t.id, t.pinned))
                }) {
                    self.open_at(at, None, false)?;
                }
            }
            "pageHistory" | "jumpHistory" | "dismissPageHistory" if self.ready => {
                if let Some(q) = self.page_history.begin(&m, self.active) {
                    let tab = self.active();
                    if tab.home
                        || tab.busy
                        || !tab.view.as_ref().is_some_and(|v| {
                            v.has_committed_url(&tab.url) && v.history_list(q).is_ok()
                        })
                    {
                        self.history_ready(q, vec![]);
                    }
                }
            }
            "recentTabs" => self.tell(self.closed.list(&m)),
            "reopen" | "reopenRecent" => {
                if let Some(entry) = self.closed.reopen(&m, &self.tabs, self.seq + 1) {
                    self.open_at(entry.index, Some(entry.url), entry.pinned)?
                }
            }
            "pageQr" if self.ready => {
                let tab = &self.tabs[i];
                let page = (!tab.home
                    && !tab.busy
                    && tab
                        .view
                        .as_ref()
                        .is_some_and(|view| view.has_committed_url(&tab.url)))
                .then_some(tab.url.as_str());
                if let Some(response) = crate::page_qr::reply(&m, self.active, page) {
                    self.tell(response);
                }
            }
            "syncTabs" => self.sync(),
            "select" => self.choose_with(id, true, SyncMode::Selection),
            "next" | "prev" | "number" => {
                let len = self.tabs.len();
                let j = match name {
                    "next" => (i + 1) % len,
                    "prev" => (i + len - 1) % len,
                    _ => {
                        if id == 8 {
                            len - 1
                        } else {
                            id as usize
                        }
                    }
                };
                if j < len {
                    self.choose_with(self.tabs[j].id, true, SyncMode::Selection);
                }
            }
            "closeOthers" | "closeRight" | "closeMarked" => {
                if let Some((fallback, removed)) =
                    tab_order::take_batch(&mut self.tabs, self.active, &m, &mut self.closed)
                {
                    for t in removed.into_iter().rev() {
                        self.find.end(t.id);
                    }
                    if self.index(self.active).is_none() {
                        self.choose(fallback, true);
                    } else {
                        self.sync();
                    }
                }
            }
            "pinMarked" => {
                if tab_order::pin_marked(&mut self.tabs, &m, |t| &mut t.pinned) {
                    if self.idle_timer {
                        self.refresh_idle();
                    }
                    self.sync();
                }
            }
            "togglePinned" => {
                if let Some(j) = self.index(id) {
                    tab_order::toggle(&mut self.tabs, j, |t| &mut t.pinned);
                    if self.idle_timer {
                        self.refresh_idle();
                    }
                    self.sync();
                }
            }
            "move" | "moveLeft" | "moveRight" => {
                if let Some((from, to)) = tab_order::move_single(&mut self.tabs, self.active, &m) {
                    self.sync_with(SyncMode::Move { from, to });
                }
            }
            "moveMarked" => {
                if tab_order::move_marked(&mut self.tabs, &m) {
                    self.sync();
                }
            }
            "close" => self.close(id),
            "unloadTab" => {
                if let Some(id) = m["id"].as_u64() {
                    self.unload(id, url);
                }
            }
            "unloadBackground" => {
                let find = &mut self.find;
                if let Err(msg) =
                    crate::unload::background(&mut self.tabs, self.active, &m, |t, url| {
                        Self::release_view(t, find, url)
                    })
                {
                    self.notify(msg);
                }
                self.sync();
            }
            "duplicate" => {
                if let Some(t) = self.index(id).map(|j| &self.tabs[j]) {
                    self.open(if t.home { None } else { Some(t.url.clone()) })?
                }
            }
            "mute" => {
                if let Some(j) = self.index(id) {
                    let tab = &mut self.tabs[j];
                    if tab.suspended() {
                        tab.muted = !tab.muted;
                    } else if let Some(v) = &tab.view {
                        if let Ok(w) = v.web.cast::<ICoreWebView2_8>() {
                            if w.SetIsMuted(!tab.muted).is_ok() {
                                tab.muted = !tab.muted
                            }
                        }
                    }
                    self.sync();
                }
            }
            "saveSiteSearch" if self.ready => {
                let saved = crate::profile::save_site_search(&self.dir, &mut self.db, &m);
                if saved.is_ok() {
                    self.library();
                }
                self.tell(
                    json!({"kind":"siteSearchResult","ok":saved.is_ok(),"error":saved.err()}),
                );
                if saved == Ok(false) {
                    self.notify("Could not update the settings backup");
                }
            }
            "siteSearch" if self.ready => {
                match (
                    m["other"].as_bool(),
                    crate::site_search::resolve(&self.db.site_search, &m),
                ) {
                    (Some(true), Some(url)) => self.open(Some(url))?,
                    (Some(false), Some(url)) => self.navigate(url)?,
                    _ => self.notify("Check the search shortcut and try again."),
                }
            }
            "open" | "go" => {
                if let Some(s) = self.db.resolve_input(url) {
                    if name == "open" {
                        self.open(Some(s))?
                    } else {
                        self.navigate(s)?
                    }
                } else {
                    self.notify("Enter an HTTP or HTTPS address or a search query")
                }
            }
            "goHome" if self.ready => {
                match home_address(&self.db.home_url, self.test_origin.as_deref()) {
                    Ok(address) if address.is_empty() => {
                        self.tabs[i].home = true;
                        self.choose_with(self.active, true, SyncMode::Update(i));
                    }
                    Ok(address) => self.navigate(address)?,
                    Err(error) => self.notify(error),
                }
            }
            "back" if !self.active().home && !self.active().back => {
                self.tabs[i].home = true;
                self.choose_with(self.active, true, SyncMode::Update(i));
            }
            "forward" if self.active().home && !self.active().url.is_empty() => {
                self.tabs[i].home = false;
                self.choose_with(self.active, true, SyncMode::Update(i));
            }
            "retry" if self.ready => {
                let tab = &self.tabs[i];
                if crate::tab_state::retry_requested(&m, tab.id, tab.retry_token()) {
                    let view = tab.view.as_ref().unwrap();
                    if read_str(|s| view.web.Source(s)) == tab.url
                        && tab.retry_token() == m["token"].as_u64()
                    {
                        self.navigate(tab.url.clone())?;
                    }
                }
            }
            "back" | "forward" | "reload" | "reloadBypass" | "stop" | "zoom" | "devtools"
                if !self.active().home =>
            {
                if let Some(v) = &self.tabs[i].view {
                    let _ = match name {
                        "back" => v.web.GoBack(),
                        "forward" => v.web.GoForward(),
                        "reloadBypass" => v.reload_bypass(),
                        "stop" => v.web.Stop(),
                        "devtools" => v.web.OpenDevToolsWindow(),
                        "zoom" => v
                            .ctl
                            .SetZoomFactor(m["value"].as_f64().unwrap_or(1.).clamp(0.25, 5.0)),
                        _ => v.web.Reload(),
                    };
                    if name == "zoom" {
                        self.tabs[i].resume_zoom = None;
                        if let Some(page) = self.tabs[i].read_page() {
                            self.tabs[i].install_page(page);
                        }
                        if let Some(host) = host_name(&self.tabs[i].url) {
                            let zoom = self.tabs[i].zoom;
                            if (zoom - 1.).abs() < 0.001 {
                                self.db.site_zoom.remove(&host);
                            } else {
                                self.db.site_zoom.insert(host, zoom);
                            }
                            let _ = self.db.save(&self.dir);
                        }
                        self.sync();
                    }
                }
            }
            "find" if !self.active().home => self.ui_cmd("find"),
            "findNext" | "findPrevious" if id == self.active && !self.tabs[i].home => {
                let query = m["query"].as_str().unwrap_or("");
                if query.is_empty() || query.len() > 2048 || query.contains('\0') {
                    self.find.end(id);
                } else if let Some(v) = &self.tabs[i].view {
                    if self
                        .find
                        .search(id, &v.web, &self.env, query, name == "findPrevious")
                        .is_err()
                    {
                        self.find.end(id);
                        self.tell(json!({"kind":"findResult","id":id,"query":query,"failed":true}));
                    }
                }
            }
            "endFind" => self.find.end(id),
            "focusPage" if id == self.active && !self.testing && !self.active().home => {
                if let Some(v) = &self.active().view {
                    v.focus();
                }
            }
            "print" if !self.testing && !self.active().home => {
                if let Some(v) = &self.tabs[i].view {
                    if v.web
                        .cast::<ICoreWebView2_16>()
                        .and_then(|web| web.ShowPrintUI(COREWEBVIEW2_PRINT_DIALOG_KIND_BROWSER))
                        .is_err()
                    {
                        self.notify("Printing is unavailable");
                    }
                }
            }
            "address" | "history" | "stars" | "tabs" | "settings" | "bookmarkAll"
            | "focusToolbar" | "focusMenu" | "focusContent" => self.ui_cmd(name),
            "downloads" => {
                let view = if self.active().home {
                    self.ui.as_ref()
                } else {
                    self.active().view.as_ref()
                };
                if let Some(v) = view {
                    if v.web
                        .cast::<ICoreWebView2_9>()
                        .and_then(|w| w.OpenDefaultDownloadDialog())
                        .is_err()
                    {
                        self.notify("Downloads are unavailable right now")
                    }
                }
            }
            "openBackground" if self.ready => {
                if let Some(url) = background_url(&m, self.active) {
                    let index = self.tabs.len();
                    self.seq += 1;
                    let mut tab = Tab::new(self.seq);
                    tab.home = false;
                    tab.title = host_name(&url).unwrap_or_default();
                    tab.resumable = session::eligible(&url, self.test_origin.as_deref());
                    tab.url = url;
                    self.tabs.push(tab);
                    self.queued_background(self.seq);
                    self.sync_with(SyncMode::Insert(index));
                }
            }
            "openFolder" | "openFolderBackground" => {
                let background = name == "openFolderBackground";
                if background && (!self.ready || m["id"].as_u64() != Some(self.active)) {
                    return Ok(true);
                }
                let pages =
                    match crate::bookmarks::open_folder(&self.db.stars, self.revision.get(), &m) {
                        Ok(pages) => pages,
                        Err(error) => {
                            self.notify(error);
                            return Ok(true);
                        }
                    };
                let index = self.tabs.len();
                let first = self.seq + 1;
                self.tabs.reserve(pages.len());
                for page in pages {
                    self.seq += 1;
                    let mut tab = Tab::new(self.seq);
                    tab.home = false;
                    tab.title = page.title;
                    tab.url = page.url;
                    // Only the foreground page waits for a successful visit.
                    tab.resumable = (background || tab.id != first)
                        && session::eligible(&tab.url, self.test_origin.as_deref());
                    self.tabs.push(tab);
                }
                let mode = SyncMode::Append { index, background };
                if background {
                    self.queued_background(first);
                    self.sync_with(mode);
                } else {
                    self.choose_with(first, true, mode);
                }
                if let Some(group) = crate::bookmarks::opened_group(&m, first, self.seq) {
                    self.tell(group);
                }
            }
            "chooseBookmarkFile"
            | "confirmBookmarkImport"
            | "cancelBookmarkImport"
            | "exportBookmarkFile"
                if self.ready && self.benchmark_url.is_none() =>
            {
                if let Some(reply) = self.bookmark_transfer.handle(
                    &m,
                    self.revision.get(),
                    &self.dir,
                    &mut self.db,
                    |saving| {
                        if self.testing {
                            // The self-test exports and reimports its own synthetic library.
                            Ok(Some(self.dir.join("smoke-bookmarks.html")))
                        } else {
                            crate::bookmark_transfer::choose_windows(self.frame.hwnd, saving)
                        }
                    },
                ) {
                    if reply.refresh {
                        self.library();
                    }
                    self.tell(reply.message);
                }
            }
            "readingAdd" | "readingMark" | "readingRemove" if self.ready => {
                let tab = self.active();
                let link = (m["cmd"] == "readingAdd" && !tab.home && !tab.busy).then(|| tab.link());
                match crate::profile::change_reading(
                    &self.dir,
                    &mut self.db,
                    self.revision.get(),
                    &m,
                    link,
                ) {
                    Ok(backup) => self.tell(crate::shell::reading_saved(
                        &self.revision,
                        &self.db.reading,
                        backup,
                    )),
                    Err(error) => {
                        self.tell(json!({"kind":"readingResult","ok":false,"error":tr(error)}))
                    }
                }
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
                        self.tell(json!({"kind":"bookmarkResult","ok":true,"count":count,"backup":backup}));
                    }
                    Err(error) => {
                        self.tell(json!({"kind":"bookmarkResult","ok":false,"error":tr(error)}))
                    }
                }
            }
            "star" if !self.active().home => {
                let link = self.active().link();
                if let Some(j) = self.db.stars.iter().position(|l| l.url == link.url) {
                    self.db.stars.remove(j);
                    self.notify("Bookmark removed");
                } else {
                    self.db.stars.insert(0, link);
                    self.notify("Bookmark added");
                }
                self.save()
            }
            "unstar" => {
                let index = m["index"]
                    .as_u64()
                    .map(|i| i as usize)
                    .filter(|&i| self.db.stars.get(i).is_some_and(|l| l.url == url))
                    .or_else(|| self.db.stars.iter().position(|t| t.url == url));
                if let Some(j) = index {
                    self.db.stars.remove(j);
                }
                self.save()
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
                        self.pending = self
                            .pending
                            .take()
                            .and_then(|s| s.without_matches(&change.forgotten));
                        self.library();
                        if !change.backup_ok {
                            self.notify("Could not save the profile or update its backup");
                        }
                        self.sync();
                    }
                    Err(error) => {
                        self.library();
                        self.notify(error);
                    }
                }
            }
            "forget" => {
                self.db.history.retain(|t| t.url != url);
                self.page_history.clear();
                self.closed.retain(|u| u != url);
                for t in &mut self.tabs {
                    if t.url == url {
                        t.resumable = false
                    }
                }
                self.pending = self.pending.take().and_then(|p| p.without(url));
                self.save();
                self.sync()
            }
            "clearHistory" => {
                self.db.history.clear();
                self.page_history.clear();
                self.closed.clear();
                self.pending = None;
                for t in &mut self.tabs {
                    t.resumable = false;
                }
                self.save();
                self.sync()
            }
            "pin" => {
                if let Some(s) = self.db.resolve_input(url) {
                    let title = m["title"].as_str().unwrap_or("");
                    let key = m["old"].as_str().unwrap_or("");
                    let j = self.db.pins.iter().position(|t| t.url == key || t.url == s);
                    let link = Link::new(title, &s);
                    if let Some(i) = j {
                        self.db.pins[i] = link
                    } else if self.db.pins.len() < 10 {
                        self.db.pins.push(link)
                    }
                    self.save()
                } else {
                    self.notify("Check the shortcut address")
                }
            }
            "unpin" => {
                self.db.pins.retain(|t| t.url != url);
                self.save()
            }
            "toggleMemory" if self.ui.as_ref().is_some_and(View::supports_memory_control) => {
                if self.db.pause_idle_tabs {
                    self.set_idle_timer(false);
                    self.db.pause_idle_tabs = false;
                }
                self.db.reduce_background_memory = !self.db.reduce_background_memory;
                self.resize();
                self.save();
            }
            "pauseIdleTabs" if self.ready => {
                if let Some(enabled) = m["enabled"].as_bool() {
                    if !self.set_idle_timer(enabled) {
                        self.notify("WebView2 does not support this setting");
                        self.library();
                    } else if self.db.pause_idle_tabs != enabled {
                        self.db.pause_idle_tabs = enabled;
                        if enabled && self.db.reduce_background_memory {
                            self.db.reduce_background_memory = false;
                            self.resize();
                        }
                        self.save();
                    }
                }
            }
            "toggleBar" | "togglePins" | "toggleSave" => {
                if name == "toggleBar" {
                    self.db.show_bar = !self.db.show_bar;
                }
                if name == "togglePins" {
                    self.db.show_pins = !self.db.show_pins;
                }
                if name == "toggleSave" {
                    let enable = !self.db.save_passwords;
                    if let Some(ui) = self.ui.as_ref() {
                        let change = ui
                            .web
                            .Settings()
                            .and_then(|s| s.cast::<ICoreWebView2Settings4>())
                            .and_then(|s| s.SetIsPasswordAutosaveEnabled(enable));
                        if change.is_err() {
                            self.notify("WebView2 does not support this setting");
                            self.library();
                            return Ok(true);
                        }
                    }
                    self.db.save_passwords = enable;
                }
                self.save();
                self.resize();
            }
            "theme" => {
                let val = m["value"].as_str().unwrap_or("");
                if matches!(
                    val,
                    "system" | "light" | "dark" | "blue" | "green" | "violet"
                ) {
                    self.db.theme = val.into();
                    self.save();
                }
            }
            "engine" if self.ready => {
                let result = crate::profile::save_engine(&self.dir, &mut self.db, &m);
                self.library();
                match result {
                    Ok(true) => (),
                    Ok(false) => self.notify("Could not update the settings backup"),
                    Err(message) => self.notify(message),
                }
            }
            _ => (),
        }
        Ok(true)
    }
    pub unsafe fn on(&mut self, e: Event) -> Outcome<bool> {
        if self.benchmark_url.is_some() {
            match &e {
                Event::Created(0, _) => startup::mark("shell_controller"),
                Event::Created(_, _) => startup::mark("page_controller"),
                Event::Visit(..) => startup::mark("page_complete"),
                _ => (),
            }
        }
        let changed = matches!(
            &e,
            Event::Command(_) | Event::Visit(..) | Event::Update(_) | Event::Error(_, _)
        );
        let running = self.handle(e)?;
        if !running || changed {
            self.checkpoint(!running);
        }
        Ok(running)
    }
    unsafe fn handle(&mut self, e: Event) -> Outcome<bool> {
        match e {
            Event::Captured(ok) => self.tell(json!({"kind":"captured","ok":ok})),
            Event::Quit => return Ok(false),
            Event::ExpireBlank => {
                if self
                    .blank
                    .as_ref()
                    .is_some_and(|(_, blank)| blank.on_timer())
                {
                    self.blank = None;
                }
            }
            Event::IdleSweep => {
                self.sweep_idle(false);
            }
            Event::IdleWakeFailed => {
                self.notify("Could not resume a paused tab. Select it to try again.")
            }
            Event::IdleResult(id, nav, success) => {
                if let Some(tab) = self.tabs.iter().find(|t| t.id == id) {
                    if let Some(view) = &tab.view {
                        let eligible = self.idle_timer && tab.idle_candidate(self.active);
                        view.pause_result(nav, success, eligible, &tab.url);
                        if success && self.db.reduce_background_memory {
                            // Resume resets the memory target even if the user just
                            // switched from pausing to the live-page policy.
                            view.set_memory_target(tab.id != self.active);
                        }
                        if self.idle_checks_left > 0 {
                            if !success || !eligible || view.is_paused() != Some(true) {
                                return Err("Could not pause a test tab".into());
                            }
                            self.idle_checks_left -= 1;
                            if self.idle_checks_left == 0 {
                                return self.memory_checkpoint("eight");
                            }
                        }
                    }
                }
            }
            Event::PageHistory(query, entries) => self.history_ready(query, entries),
            Event::HistoryUnavailable(id) => {
                if self.active == id {
                    self.notify("Page history changed. Try again.");
                }
            }
            Event::Timeout if self.testing => return Err("The interface test timed out".into()),
            Event::Timeout if !self.ready => {
                return Err("The interface did not start in time".into())
            }
            Event::Timeout => (), // A timer message can already be queued when ready arrives.
            Event::Resize => {
                self.resize_bounds();
                self.sync_window_mode();
            }
            Event::Moved => {
                for v in self
                    .ui
                    .iter()
                    .chain(self.tabs.iter().filter_map(|t| t.view.as_ref()))
                {
                    let _ = v.ctl.NotifyParentWindowPositionChanged();
                }
            }
            Event::FindReady(generation, ok, previous) => {
                if let Some(msg) = self.find.result(generation, ok, previous) {
                    self.tell(msg);
                }
            }
            Event::Command(m) => return self.command(m),
            Event::Created(0, c) => {
                let v = View::attach(c, 0, self.db.save_passwords)?;
                let shell = self.shell_html.take().ok_or("Unexpected second shell")?;
                self.ui = Some(v);
                let fallback = self.testing
                    && self.benchmark_url.is_none()
                    && std::env::args_os().any(|s| s == "--test-shell-fallback");
                self.ui.as_ref().unwrap().load_interface(shell, fallback)?;
                // Let WebView2 start parsing the embedded UI while the
                // host applies its first window bounds.
                self.resize();
                // Overlap the selected page's navigation with parsing the local UI.
                // A crash prompt never creates a page until the user chooses Restore.
                if matches!(self.startup_event, Some(Event::Created(..))) {
                    if let Some(event) = self.startup_event.take() {
                        post(event);
                    }
                }
            }
            Event::Created(1.., _) if self.ui.is_none() => {
                self.startup_event = Some(e);
            }
            Event::Error(1.., _) if !self.ready => {
                self.startup_event = Some(e);
            }
            Event::Created(id, c) => {
                let Some(i) = self.index(id) else {
                    let _ = c.Close();
                    return Ok(true);
                };
                if self.attach_page(i, c)? {
                    self.sync_with(SyncMode::Update(i));
                }
                self.resize();
                let v = self.tabs[i].view.as_ref().unwrap();
                if self.ready && self.active == id && !self.testing && !self.active().home {
                    v.focus()
                }
            }
            Event::Error(0, msg) => return Err(msg.into()),
            Event::Error(id, msg) => {
                if let Some(i) = self.index(id) {
                    // A failed speculative request gets the usual foreground
                    // attempt once. A later failure follows the normal UI path.
                    if self.tabs[i].pending_controller.take().is_some() {
                        if let Err(e) = create(&self.env, self.frame.content, id) {
                            post(Event::Error(id, e.to_string()));
                        }
                        return Ok(true);
                    }
                    self.tabs[i].busy = false;
                    self.tabs[i].home = true;
                    self.resize();
                    self.sync();
                    self.notify(&msg)
                }
            }
            Event::Update(id) | Event::Loading(id, ..) | Event::Visit(id, ..) => {
                if let Event::Loading(_, true, token) = &e {
                    // Refill only after WebView2 has accepted a foreground
                    // navigation. A redirect cannot extend an existing deadline.
                    // During startup the shell and selected page take priority.
                    if self.ready && self.blank.is_none() && token.pending() {
                        self.prepare_next_view(id);
                    }
                    if self.active == id {
                        self.page_history.clear();
                    }
                    self.find.end(id);
                }
                if let Some(i) = self.index(id) {
                    let t = &mut self.tabs[i];
                    let page = t.read_page();
                    let action = t.refresh_page(&e, page, self.ready);
                    if action == PageAction::Ignore {
                        return Ok(true);
                    }
                    if self.idle_timer {
                        if let Some(view) = &t.view {
                            view.track_idle(t.idle_candidate(self.active));
                        }
                    }
                    if action == PageAction::Defer {
                        // The first shell state needs the current title and busy flag.
                        // Revalidate the queued visit and live Source after startup.
                        self.startup_event = Some(e);
                        return Ok(true);
                    }
                    if action == PageAction::Visit {
                        if self.memory_test && self.typing.is_none() && i > 0 {
                            startup::mark_tab(id, "complete");
                        }
                        let visit = if let Some(origin) = &self.benchmark_url {
                            if let Some(visits) = &mut self.visits {
                                if self.active != id {
                                    return Err("Unexpected background benchmark navigation".into());
                                }
                                match visits.begin(origin, &t.url)? {
                                    None => {
                                        self.sync_with(SyncMode::Update(i));
                                        return Ok(false);
                                    }
                                    Some(step) => {
                                        Some((step, t.url.clone(), visits.history_urls(origin)))
                                    }
                                }
                            } else if self.memory_test {
                                // Keep the ordinary history update for the multi-tab workload.
                                None
                            } else {
                                let running = t.url != format!("{origin}finish");
                                self.sync_with(SyncMode::Update(i));
                                if running && self.db.prepare_next_view {
                                    if self.blank.is_none() {
                                        self.prepare_next_view(id);
                                    }
                                    if self.blank.is_some() {
                                        startup::mark("prepared_launch");
                                    }
                                }
                                return Ok(running);
                            }
                        } else {
                            None
                        };
                        t.resumable = session::eligible(&t.url, self.test_origin.as_deref());
                        let target = t.resume_zoom.take().unwrap_or_else(|| self.db.zoom(&t.url));
                        if let Some(v) = &t.view {
                            if (t.zoom - target).abs() > 0.001
                                && v.ctl.SetZoomFactor(target).is_ok()
                            {
                                t.zoom = target;
                            }
                        }
                        let recorded = self.db.visit(t.link());
                        // Publish the completed row and restored zoom together,
                        // before synchronous profile I/O can delay the toolbar.
                        self.sync_with(SyncMode::Update(i));
                        // Fall back here when navigation started before the
                        // shell was ready. Keep any inherited or queued slot.
                        if self.blank.is_none() {
                            self.prepare_next_view(id);
                        }
                        let saved = recorded && self.save_visit();
                        if let Some((step, url, history_urls)) = visit {
                            if !saved {
                                return Err(
                                    "Navigation benchmark could not save the test profile".into()
                                );
                            }
                            let mut check =
                                json!({"kind":"visitCheck","step":step,"id":id,"url":url});
                            if let Some(expected) = history_urls {
                                check["historyUrls"] = json!(expected);
                            }
                            self.tell(check);
                        }
                        return Ok(true);
                    }
                    if action == PageAction::Refresh {
                        self.sync_with(SyncMode::Update(i));
                    }
                }
            }
            Event::FocusPage(id) if id == self.active && !self.find.on_tab(id) => {
                self.tell(json!({"kind":"dismiss"}));
                if self.rect.take().is_some() {
                    self.resize_bounds();
                }
            }
            Event::Video(id, on) if id == self.active && !self.testing => {
                if on && !self.frame.full() {
                    self.video = true;
                    self.frame.fullscreen(true)
                } else if !on && self.video {
                    self.video = false;
                    self.frame.fullscreen(false)
                }
                self.resize();
                self.sync_window_mode();
            }
            Event::Icon(id) => {
                if let Some(v) = self.index(id).and_then(|i| self.tabs[i].view.as_ref()) {
                    v.icon(id)
                }
            }
            Event::IconData(id, data) => {
                if let Some(i) = self.index(id) {
                    if self.tabs[i].icon != data {
                        self.tabs[i].icon = data;
                        self.sync_with(SyncMode::Update(i))
                    }
                }
            }
            _ => (),
        }
        Ok(true)
    }
}
