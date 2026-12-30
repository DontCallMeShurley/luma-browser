//! The native hosts expose the same small set of fields to the local shell.
//! Borrow titles, addresses and icons until the JSON message has been written.
use serde::{Serialize, Serializer};
use std::cell::{Cell, RefCell};

/// IDs are unique in a window. Only store positions, never tab data. A
/// reorder, restore or close can invalidate any position, so check the
/// actual ID before using either shortcut and retain a full scan on misses.
#[derive(Default)]
pub struct TabLookup(RefCell<Vec<usize>>);

impl TabLookup {
    #[inline]
    pub fn index<T>(&self, tabs: &[T], id: u64, key: impl Fn(&T) -> u64) -> Option<usize> {
        // Most newly opened tabs are still in allocation order.
        let initial = id.wrapping_sub(1) as usize;
        if tabs.get(initial).is_some_and(|t| key(t) == id) {
            return Some(initial);
        }
        if tabs.is_empty() {
            return None;
        }
        // Build the hints only when the allocation order stops working.
        // Bound space by the live tab count, never by a supplied ID. At
        // most 128 KiB per window on 64-bit, even after years of closes.
        let mut hints = self.0.borrow_mut();
        if tabs.len() > hints.len() && hints.len() < 16384 {
            let size = tabs.len().min(16384).next_power_of_two();
            hints.resize(size, usize::MAX);
            for (i, tab) in tabs.iter().enumerate() {
                hints[key(tab) as usize & (size - 1)] = i;
            }
        }
        let slot = id as usize & (hints.len() - 1);
        let position = hints[slot];
        if tabs.get(position).is_some_and(|t| key(t) == id) {
            return Some(position);
        }
        let found = tabs.iter().position(|t| key(t) == id)?;
        hints[slot] = found;
        Some(found)
    }
}

#[derive(Serialize)]
pub struct Summary<'a> {
    pub id: u64,
    pub title: &'a str,
    pub url: &'a str,
    pub busy: bool,
    pub sleeping: bool,
    pub pinned: bool,
    pub mute: bool,
    pub icon: &'a str,
}

pub trait Describe {
    fn describe(&self) -> Summary<'_>;
}

fn rows<S: Serializer, T: Describe>(tabs: &[T], out: S) -> Result<S::Ok, S::Error> {
    out.collect_seq(tabs.iter().map(Describe::describe))
}

#[derive(Clone, Copy)]
pub enum SyncMode {
    Full,
    Selection,
    /// An existing sleeper became the active loading row without a reorder.
    Activate {
        index: usize,
        id: u64,
    },
    /// One existing row changed. The active ID and tab order must be unchanged.
    Update(usize),
    /// One new unpinned tab in the final order.
    Insert(usize),
    /// Folder pages appended after all existing tabs, in library order.
    Append {
        index: usize,
        background: bool,
    },
    /// A single close identified in the previous order.
    Remove {
        index: usize,
        id: u64,
    },
    /// Source and destination indices in the pre-move order.
    Move {
        from: usize,
        to: usize,
    },
}

impl SyncMode {
    /// Decide before a cold selection creates a view or changes the busy flag.
    /// A started page already has an awake row, even while it is loading.
    /// Only a different tab can supply a wake index and ID.
    pub fn for_target(
        self,
        home: bool,
        started: bool,
        busy: bool,
        wake: Option<(usize, u64)>,
    ) -> Self {
        match self {
            // Insertion and navigation in the active tab send the resulting
            // row, including any change to Home, loading or sleeping state.
            Self::Insert(_) | Self::Update(_) => self,
            // Only a foreground folder selects a new, still-unloaded page.
            Self::Append {
                background: false, ..
            } if !home && !started && !busy => self,
            // Selecting a page that is already loading does not change its
            // row. The next page event will publish any changes separately.
            Self::Selection | Self::Remove { .. } if home || started => self,
            Self::Selection if !home && !started && !busy => match wake {
                Some((index, id)) => Self::Activate { index, id },
                None => Self::Full,
            },
            _ => Self::Full,
        }
    }
}

#[derive(Serialize)]
#[serde(
    tag = "kind",
    rename_all = "camelCase",
    bound(serialize = "T: Describe")
)]
pub enum Payload<'a, T> {
    State {
        revision: u64,
        #[serde(serialize_with = "rows")]
        tabs: &'a [T],
    },
    Selection {
        revision: u64,
    },
    TabActivated {
        revision: u64,
        index: usize,
        tab: Summary<'a>,
    },
    TabInserted {
        revision: u64,
        count: usize,
        index: usize,
        tab: Summary<'a>,
    },
    TabsAppended {
        revision: u64,
        index: usize,
        count: usize,
        #[serde(serialize_with = "rows")]
        added: &'a [T],
    },
    TabRemoved {
        revision: u64,
        count: usize,
        index: usize,
        id: u64,
    },
    TabMoved {
        revision: u64,
        from: usize,
        to: usize,
        id: u64,
        target: u64,
    },
    TabUpdated {
        revision: u64,
        index: usize,
        tab: Summary<'a>,
    },
}

/// Independent of the bookmark revision. Only a full snapshot establishes a
/// new set of rows, including a response to a syncTabs recovery request.
#[derive(Default)]
pub struct TabRevision(Cell<u64>);

impl TabRevision {
    pub fn payload<'a, T: Describe>(&self, mode: SyncMode, tabs: &'a [T]) -> Payload<'a, T> {
        let revision = self.0.get();
        if matches!(mode, SyncMode::Selection) && revision != 0 {
            return Payload::Selection { revision };
        }
        // Keep the wire value positive and exactly representable in JavaScript.
        let next = if revision == (1 << 53) - 1 {
            1
        } else {
            revision + 1
        };
        self.0.set(next);
        // The initial state and rollover must always establish a full base.
        match mode {
            SyncMode::Activate { index, id }
                if next != 1 && tabs.len() > 1 && index < tabs.len() =>
            {
                let tab = tabs[index].describe();
                if (1..(1u64 << 53)).contains(&id)
                    && tab.id == id
                    && tab.busy
                    && !tab.sleeping
                    && !tab.url.is_empty()
                {
                    Payload::TabActivated {
                        revision: next,
                        index,
                        tab,
                    }
                } else {
                    Payload::State {
                        revision: next,
                        tabs,
                    }
                }
            }
            SyncMode::Update(index) if next != 1 && index < tabs.len() => Payload::TabUpdated {
                revision: next,
                index,
                tab: tabs[index].describe(),
            },
            SyncMode::Insert(index) if next != 1 && tabs.len() > 1 && index < tabs.len() => {
                let tab = tabs[index].describe();
                let background = index + 1 == tabs.len() && !tab.busy && !tab.url.is_empty();
                if !tab.pinned && (!tab.sleeping || background) && tab.id != 0 {
                    Payload::TabInserted {
                        revision: next,
                        count: tabs.len(),
                        index,
                        tab,
                    }
                } else {
                    Payload::State {
                        revision: next,
                        tabs,
                    }
                }
            }
            SyncMode::Append { index, background }
                if next != 1 && index > 0 && index < tabs.len() =>
            {
                let added = &tabs[index..];
                let mut previous = 0;
                let valid = added.iter().enumerate().all(|(offset, row)| {
                    let tab = row.describe();
                    let loading = !background && offset == 0;
                    let fresh = tab.id > previous;
                    previous = tab.id;
                    fresh
                        && !tab.pinned
                        && !tab.url.is_empty()
                        && tab.busy == loading
                        && tab.sleeping != loading
                });
                if valid {
                    Payload::TabsAppended {
                        revision: next,
                        index,
                        count: tabs.len(),
                        added,
                    }
                } else {
                    Payload::State {
                        revision: next,
                        tabs,
                    }
                }
            }
            SyncMode::Remove { index, id }
                if next != 1 && !tabs.is_empty() && index <= tabs.len() && id != 0 =>
            {
                Payload::TabRemoved {
                    revision: next,
                    count: tabs.len(),
                    index,
                    id,
                }
            }
            SyncMode::Move { from, to }
                if next != 1 && from != to && from < tabs.len() && to < tabs.len() =>
            {
                // The moved tab now occupies 'to'. The former destination
                // shifted one position toward the old source, in both directions.
                let moved = tabs[to].describe();
                let target = tabs[if from < to { to - 1 } else { to + 1 }].describe();
                if moved.pinned == target.pinned && moved.id != target.id {
                    Payload::TabMoved {
                        revision: next,
                        from,
                        to,
                        id: moved.id,
                        target: target.id,
                    }
                } else {
                    Payload::State {
                        revision: next,
                        tabs,
                    }
                }
            }
            _ => Payload::State {
                revision: next,
                tabs,
            },
        }
    }
}

#[derive(Serialize)]
#[serde(bound(serialize = "T: Describe"))]
pub struct State<'a, T> {
    #[serde(flatten)]
    pub payload: Payload<'a, T>,
    pub active: u64,
    pub home: bool,
    pub back: bool,
    pub forward: bool,
    pub max: bool,
    pub full: bool,
    pub recovery: usize,
    pub zoom: i32,
    pub reopen: bool,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub retry: Option<u64>,
}

/// A retry has no destination in the command. The controller holds the GET.
pub fn retry_requested(message: &serde_json::Value, active: u64, token: Option<u64>) -> bool {
    token.is_some_and(|value| {
        (1..(1u64 << 53)).contains(&value)
            && message.as_object().is_some_and(|obj| obj.len() == 3)
            && message["cmd"] == "retry"
            && message["id"].as_u64() == Some(active)
            && message["token"].as_u64() == Some(value)
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{json, Value};

    struct Example {
        id: u64,
        title: String,
        url: String,
    }

    impl Describe for Example {
        fn describe(&self) -> Summary<'_> {
            Summary {
                id: self.id,
                title: &self.title,
                url: &self.url,
                busy: self.id == 2,
                sleeping: self.id > 2,
                pinned: self.id == 1,
                mute: self.id == 1,
                icon: if self.id == 1 {
                    "https://example.test/icon"
                } else {
                    ""
                },
            }
        }
    }

    fn fixture(count: usize) -> Vec<Example> {
        (1..=count)
            .map(|n| Example {
                id: n as u64,
                title: format!("Chapter {n} \"Notes\" — <test>"),
                url: format!("https://example.test/chapter/{n}?format=html&mode=read"),
            })
            .collect()
    }

    #[test]
    fn lookup_revalidates_positions_after_every_change() {
        let lookup = TabLookup::default();
        let mut ids = (1..=129u64).collect::<Vec<_>>();
        let verify = |ids: &[u64]| {
            for id in (0..=131).chain([u64::MAX, 18, 2, 66, 18]) {
                assert_eq!(
                    lookup.index(ids, id, |n| *n),
                    ids.iter().position(|&n| n == id),
                    "id {id}, length {}",
                    ids.len()
                );
            }
        };
        verify(&ids);
        ids.rotate_right(7);
        verify(&ids);
        ids.reverse();
        verify(&ids);
        ids.insert(0, u64::MAX);
        ids.insert(2, 130);
        verify(&ids);
        while !ids.is_empty() {
            ids.remove(ids.len() / 2);
            verify(&ids);
        }
        verify(&[88, 129, 4, 5, 1]);
    }

    #[test]
    fn repeated_lookups_of_a_moved_tab_read_at_most_two_ids() {
        let lookup = TabLookup::default();
        let mut tabs = fixture(5000);
        let seen = Cell::new(0);
        let read = |t: &Example| {
            seen.set(seen.get() + 1);
            t.id
        };
        assert_eq!(lookup.index(&tabs, 5000, read), Some(4999));
        assert_eq!(seen.get(), 1);
        tabs.swap(4999, 4000);
        assert_eq!(lookup.index(&tabs, 5000, read), Some(4000));
        seen.set(0);
        assert_eq!(lookup.index(&tabs, 5000, read), Some(4000));
        assert_eq!(seen.get(), 2);
        tabs.remove(4000);
        assert_eq!(lookup.index(&tabs, 5000, read), None);
    }

    #[test]
    fn hints_are_bounded_and_collisions_never_return_a_different_tab() {
        let lookup = TabLookup::default();
        let mut ids = (1..=32768u64).collect::<Vec<_>>();
        assert_eq!(lookup.index(&ids, 32768, |n| *n), Some(32767));
        assert!(lookup.0.borrow().is_empty());
        ids.reverse();
        for id in [3, 16387, 3, 16387, 32771, u64::MAX] {
            assert_eq!(
                lookup.index(&ids, id, |n| *n),
                ids.iter().position(|&n| n == id)
            );
        }
        assert_eq!(lookup.0.borrow().len(), 16384);
        assert_eq!(lookup.index(&[] as &[u64], 1, |n| *n), None);
    }

    // Match the previous hosts' per-tab json! values, nested array and final
    // string encoding. The two outputs must decode to the same message.
    fn previous(tabs: &[Example]) -> String {
        let list = tabs
            .iter()
            .map(|row| {
                let v = row.describe();
                json!({"id":v.id, "title":v.title, "url":v.url, "busy":v.busy,
                   "sleeping":v.sleeping, "pinned":v.pinned, "mute":v.mute, "icon":v.icon})
            })
            .collect::<Vec<_>>();
        let msg = json!({"kind":"state", "tabs":list, "active":1, "home":false, "back":true,
                         "forward":false, "max":true, "full":false, "recovery":3,
                         "zoom":125, "reopen":true});
        serde_json::to_string(&msg).unwrap()
    }

    // Preserve both historical encoders and the exact byte counts used by
    // measure_tab_state. Production messages now also include a revision.
    #[derive(Serialize)]
    #[serde(tag = "kind", rename = "state", bound(serialize = "T: Describe"))]
    struct HistoricalState<'a, T> {
        #[serde(serialize_with = "rows")]
        tabs: &'a [T],
        active: u64,
        home: bool,
        back: bool,
        forward: bool,
        max: bool,
        full: bool,
        recovery: usize,
        zoom: i32,
        reopen: bool,
    }

    fn current(tabs: &[Example]) -> String {
        serde_json::to_string(&HistoricalState {
            tabs,
            active: 1,
            home: false,
            back: true,
            forward: false,
            max: true,
            full: false,
            recovery: 3,
            zoom: 125,
            reopen: true,
        })
        .unwrap()
    }

    fn equivalent(tabs: &[Example]) -> usize {
        let old = previous(tabs);
        let new = current(tabs);
        let decode = |s: &str| serde_json::from_str::<Value>(s).unwrap();
        assert_eq!(decode(&new), decode(&old));
        assert_eq!(new.len(), old.len());
        new.len()
    }

    #[test]
    fn state_matches_the_old_wire_format() {
        for count in [0, 1, 2, 64, 5000] {
            equivalent(&fixture(count));
        }
    }

    fn encode<T: Describe>(payload: Payload<'_, T>) -> String {
        serde_json::to_string(&State {
            payload,
            retry: None,
            active: 1,
            home: false,
            back: true,
            forward: false,
            max: true,
            full: false,
            recovery: 3,
            zoom: 125,
            reopen: true,
        })
        .unwrap()
    }

    #[test]
    fn retry_requires_the_original_tab_and_fresh_failure_without_a_url() {
        let request = json!({"cmd":"retry","id":2,"token":9});
        assert!(retry_requested(&request, 2, Some(9)));
        assert!(!retry_requested(&request, 3, Some(9)));
        assert!(!retry_requested(&request, 2, Some(10)));
        assert!(!retry_requested(&request, 2, None));
        for malformed in [
            json!({"cmd":"retry","token":9}),
            json!({"cmd":"retry","id":2,"token":"9"}),
            json!({"cmd":"retry","id":2,"token":9,"url":"https://other.invalid/"}),
        ] {
            assert!(!retry_requested(&malformed, 2, Some(9)));
        }
    }

    #[test]
    fn full_state_adds_only_a_revision_and_selection_reuses_it() {
        let revision = TabRevision::default();
        for (n, count) in [1, 64, 5000].into_iter().enumerate() {
            let tabs = fixture(count);
            // Even an initial selection must establish a full snapshot.
            let mode = if n == 0 {
                SyncMode::Selection
            } else {
                SyncMode::Full
            };
            let full = encode(revision.payload(mode, &tabs));
            let expected = current(&tabs).replacen(
                r#""kind":"state""#,
                &format!(r#""kind":"state","revision":{}"#, n + 1),
                1,
            );
            assert!(full == expected, "Unexpected full state for {count} rows");
            let mut header: Value = serde_json::from_str(&full).unwrap();
            header["kind"] = json!("selection");
            header.as_object_mut().unwrap().remove("tabs");
            for _ in 0..2 {
                let selection = encode(revision.payload(SyncMode::Selection, &tabs));
                assert_eq!(serde_json::from_str::<Value>(&selection).unwrap(), header);
            }
        }
    }

    #[test]
    fn one_update_reads_one_row_and_preserves_the_full_state_header() {
        struct Counted(Example, Cell<usize>);
        impl Describe for Counted {
            fn describe(&self) -> Summary<'_> {
                self.1.set(self.1.get() + 1);
                self.0.describe()
            }
        }
        let mut tabs: Vec<_> = fixture(5000)
            .into_iter()
            .map(|t| Counted(t, Cell::new(0)))
            .collect();
        let revision = TabRevision::default();
        let full = encode(revision.payload(SyncMode::Full, &tabs));
        let mut expected: Value = serde_json::from_str(&full).unwrap();
        let mut rows = expected.as_object_mut().unwrap().remove("tabs").unwrap();
        let index = 1;
        let title = "Page \"two\" — updated";
        tabs[index].0.title = title.into();
        for t in &tabs {
            t.1.set(0);
        }
        expected["kind"] = json!("tabUpdated");
        expected["revision"] = json!(2);
        expected["index"] = json!(index);
        expected["tab"] = rows[index].take();
        expected["tab"]["title"] = json!(title);
        let update = encode(revision.payload(SyncMode::Update(index), &tabs));
        assert_eq!(serde_json::from_str::<Value>(&update).unwrap(), expected);
        assert!(update.len() < 1024 && update.len() * 100 < full.len());
        assert_eq!(tabs.iter().map(|t| t.1.get()).sum::<usize>(), 1);
        assert_eq!(tabs[index].1.get(), 1);
    }

    #[test]
    fn active_navigation_can_send_a_busy_row_without_a_wake_target() {
        for (loaded, busy) in [(false, false), (false, true), (true, true)] {
            assert!(matches!(
                SyncMode::Update(3).for_target(false, loaded, busy, None),
                SyncMode::Update(3)
            ));
            let selected = SyncMode::Selection.for_target(false, loaded, busy, None);
            assert!(matches!(
                (loaded, selected),
                (true, SyncMode::Selection) | (false, SyncMode::Full)
            ));
        }
    }

    #[test]
    fn waking_the_last_of_five_thousand_tabs_reads_exactly_one_row() {
        struct Row {
            item: Example,
            waking: bool,
            reads: Cell<usize>,
        }
        impl Describe for Row {
            fn describe(&self) -> Summary<'_> {
                self.reads.set(self.reads.get() + 1);
                let mut row = self.item.describe();
                if self.waking {
                    row.sleeping = false;
                    row.busy = true;
                }
                row
            }
        }
        let mut tabs: Vec<_> = fixture(5000)
            .into_iter()
            .map(|item| Row {
                item,
                waking: false,
                reads: Cell::new(0),
            })
            .collect();
        let revision = TabRevision::default();
        let full = serde_json::to_string(&revision.payload(SyncMode::Full, &tabs)).unwrap();
        let index = tabs.len() - 1;
        let mut tab = serde_json::to_value(tabs[index].describe()).unwrap();
        assert_eq!(tab["sleeping"], true);
        assert_eq!(tab["busy"], false);
        let mode = SyncMode::Selection.for_target(false, false, false, Some((index, 5000)));
        tabs[index].waking = true;
        for row in &tabs {
            row.reads.set(0);
        }
        let wire = serde_json::to_string(&revision.payload(mode, &tabs)).unwrap();
        tab["sleeping"] = json!(false);
        tab["busy"] = json!(true);
        assert_eq!(
            serde_json::from_str::<Value>(&wire).unwrap(),
            json!({"kind":"tabActivated","revision":2,"index":index,"tab":tab})
        );
        assert!(wire.len() < 1024 && wire.len() * 100 < full.len());
        assert_eq!(tabs[index].reads.get(), 1);
        assert_eq!(tabs.iter().map(|row| row.reads.get()).sum::<usize>(), 1);
        let reselect = SyncMode::Selection.for_target(false, true, true, Some((index, 5000)));
        assert_eq!(
            serde_json::to_value(revision.payload(reselect, &tabs)).unwrap(),
            json!({"kind":"selection","revision":2})
        );
        assert_eq!(tabs.iter().map(|row| row.reads.get()).sum::<usize>(), 1);
    }

    #[test]
    fn activation_needs_an_unchanged_slot_a_sleeping_target_and_a_valid_base() {
        let mut tabs = fixture(3);
        let revision = TabRevision::default();
        let activate =
            |index, id| SyncMode::Selection.for_target(false, false, false, Some((index, id)));
        let send =
            |mode, tabs: &[Example]| serde_json::to_value(revision.payload(mode, tabs)).unwrap();
        let wake = activate(1, 2);
        assert_eq!(send(wake, &tabs)["kind"], "state");
        for mode in [
            activate(1, 3),
            activate(1, 0),
            activate(0, 1),
            activate(2, 3),
            activate(usize::MAX, 2),
            SyncMode::Selection.for_target(false, false, true, Some((1, 2))),
            SyncMode::Full.for_target(false, false, false, Some((1, 2))),
        ] {
            assert_eq!(send(mode, &tabs)["kind"], "state");
        }
        assert_eq!(send(activate(0, 2), &tabs[1..2])["kind"], "state");
        revision.0.set((1 << 53) - 1);
        let reset = send(wake, &tabs);
        assert_eq!(reset["kind"], "state");
        assert_eq!(reset["revision"], 1);
        tabs[1].url.clear();
        assert_eq!(send(wake, &tabs)["kind"], "state");
    }

    #[test]
    fn insert_and_remove_are_single_step_deltas_even_at_the_end_of_the_strip() {
        let mut tabs = fixture(5000);
        let revision = TabRevision::default();
        let update =
            |mode, tabs: &[Example]| serde_json::to_value(revision.payload(mode, tabs)).unwrap();
        let insert = SyncMode::Insert(1);
        assert_eq!(update(insert, &tabs)["kind"], "state");
        let mut row = tabs.remove(1);
        for index in [1, 127, 128, 4999] {
            tabs.insert(index, row);
            let inserted = SyncMode::Insert(index).for_target(false, false, false, None);
            let added = update(inserted, &tabs);
            assert_eq!(added["kind"], "tabInserted");
            assert_eq!(added["index"], index);
            assert_eq!(added["count"], 5000);
            assert_eq!(added["tab"]["id"], 2);
            assert!(added["tab"]["busy"].as_bool().unwrap() && added.get("tabs").is_none());
            row = tabs.remove(index);
            let msg = update(SyncMode::Remove { index, id: row.id }, &tabs);
            assert_eq!(
                msg,
                json!({"kind":"tabRemoved","revision":added["revision"].as_u64().unwrap()+1,
                "count":4999,"index":index,"id":2})
            );
        }
        tabs.insert(1, row);
        let appended = update(SyncMode::Insert(tabs.len() - 1), &tabs);
        assert_eq!(appended["kind"], "tabInserted");
        assert_eq!(appended["tab"]["sleeping"], true);
        assert_eq!(appended["tab"]["id"], 5000);
        assert!(appended.get("tabs").is_none());
        for mode in [
            SyncMode::Insert(0),
            SyncMode::Insert(10),
            SyncMode::Insert(5000),
            SyncMode::Remove { index: 5001, id: 7 },
            SyncMode::Remove { index: 0, id: 0 },
        ] {
            assert_eq!(update(mode, &tabs)["kind"], "state");
        }
        let remove = SyncMode::Remove { index: 0, id: 1 };
        for (home, loaded, busy, kind) in [
            (false, false, false, "state"),
            (false, false, true, "state"),
            (false, true, true, "tabRemoved"),
            (true, false, false, "tabRemoved"),
            (false, true, false, "tabRemoved"),
        ] {
            assert_eq!(
                update(
                    remove.for_target(home, loaded, busy, Some((0, 2))),
                    &tabs[1..]
                )["kind"],
                kind
            );
        }
        revision.0.set((1 << 53) - 1);
        assert_eq!(update(remove, &tabs[1..])["kind"], "state");
    }

    #[test]
    fn folder_append_sends_only_the_new_suffix_and_advances_once() {
        let tabs = fixture(5002);
        let revision = TabRevision::default();
        let mode = SyncMode::Append {
            index: 5000,
            background: true,
        };
        let _ = revision.payload(SyncMode::Full, &tabs[..5000]);
        let wire = encode(revision.payload(mode, &tabs));
        assert!(wire.len() < 1024);
        let appended: Value = serde_json::from_str(&wire).unwrap();
        assert_eq!(
            appended,
            json!({
                "kind":"tabsAppended","revision":2,"index":5000,"count":5002,
                "added":[tabs[5000].describe(),tabs[5001].describe()],
                "active":1,"home":false,"back":true,"forward":false,"max":true,
                "full":false,"recovery":3,"zoom":125,"reopen":true
            })
        );
        let selection = serde_json::to_value(revision.payload(SyncMode::Selection, &tabs)).unwrap();
        assert_eq!(selection, json!({"kind":"selection","revision":2}));
    }

    #[test]
    fn folder_append_needs_a_base_and_the_expected_page_states() {
        let mut tabs = fixture(4);
        let revision = TabRevision::default();
        let send = |index, background, rows: &[Example]| {
            let mode = SyncMode::Append { index, background };
            serde_json::to_value(revision.payload(mode, rows)).unwrap()
        };
        assert_eq!(send(1, false, &tabs)["kind"], "state");
        let _ = revision.payload(SyncMode::Full, &tabs[..1]);
        assert_eq!(send(1, false, &tabs[..2])["kind"], "tabsAppended");
        assert_eq!(send(2, true, &tabs[..3])["kind"], "tabsAppended");
        for (index, background) in [
            (0, true),
            (4, true),
            (usize::MAX, false),
            (1, true),
            (2, false),
        ] {
            assert_eq!(send(index, background, &tabs)["kind"], "state");
        }
        assert_eq!(send(0, true, &[])["kind"], "state");
        revision.0.set((1 << 53) - 1);
        let reset = send(2, true, &tabs);
        assert_eq!(reset["kind"], "state");
        assert_eq!(reset["revision"], 1);
        for id in [0, 1, 2, 3] {
            tabs[3].id = id;
            assert_eq!(send(2, true, &tabs)["kind"], "state");
        }
        tabs[3].id = 4;
        tabs[3].url.clear();
        assert_eq!(send(2, true, &tabs)["kind"], "state");
    }

    #[test]
    fn compact_moves_identify_both_original_rows_in_either_direction() {
        let mut tabs = fixture(5000);
        let revision = TabRevision::default();
        let state = |mode, tabs: &[Example]| {
            serde_json::from_str::<Value>(&encode(revision.payload(mode, tabs))).unwrap()
        };
        let initial = state(SyncMode::Move { from: 3, to: 1 }, &tabs);
        assert_eq!(initial["kind"], "state");
        for (n, (from, to)) in [(1, 2), (2, 1), (3, 4999), (4999, 3), (4900, 4899)]
            .into_iter()
            .enumerate()
        {
            let (id, target) = (tabs[from].id, tabs[to].id);
            let moved = tabs.remove(from);
            tabs.insert(to, moved);
            let message = state(SyncMode::Move { from, to }, &tabs);
            assert_eq!(message["kind"], "tabMoved");
            assert_eq!(message["id"], id);
            assert_eq!(message["target"], target);
            assert_eq!(message["from"], from);
            assert_eq!(message["to"], to);
            assert_eq!(message["revision"], n + 2);
            assert!(message.get("tabs").is_none() && message.get("tab").is_none());
            assert!(message.to_string().len() < 256);
            let selection = state(SyncMode::Selection, &tabs);
            assert_eq!(selection["revision"], message["revision"]);
            assert_eq!(selection["active"], message["active"]);
        }
        for (from, to) in [(1, 1), (usize::MAX, 1), (1, usize::MAX), (0, 1)] {
            assert_eq!(
                state(SyncMode::Move { from, to }, &tabs[..4])["kind"],
                "state"
            );
        }
        revision.0.set((1 << 53) - 1);
        let reset = state(SyncMode::Move { from: 1, to: 2 }, &tabs[..4]);
        assert_eq!(reset["kind"], "state");
        assert_eq!(reset["revision"], 1);
    }

    #[test]
    fn updates_need_a_valid_base_and_index_and_never_wrap_incrementally() {
        let tabs = fixture(2);
        let revision = TabRevision::default();
        let send = |mode| {
            let message = encode(revision.payload(mode, &tabs));
            serde_json::from_str::<Value>(&message).unwrap()
        };
        for (mode, kind, number) in [
            (SyncMode::Update(0), "state", 1),
            (SyncMode::Update(1), "tabUpdated", 2),
            (SyncMode::Selection, "selection", 2),
            (SyncMode::Update(0), "tabUpdated", 3),
            (SyncMode::Update(tabs.len()), "state", 4),
            (SyncMode::Update(usize::MAX), "state", 5),
        ] {
            let message = send(mode);
            assert_eq!(message["kind"], kind);
            assert_eq!(message["revision"], number);
            assert_eq!(message.get("tabs").is_some(), kind == "state");
            assert_eq!(message.get("tab").is_some(), kind == "tabUpdated");
        }
        let max = (1u64 << 53) - 1;
        revision.0.set(max - 1);
        assert_eq!(send(SyncMode::Update(1))["revision"], max);
        assert_eq!(send(SyncMode::Selection)["revision"], max);
        let reset = send(SyncMode::Update(0));
        assert_eq!(reset["kind"], "state");
        assert_eq!(reset["revision"], 1);
        assert_eq!(reset["tabs"].as_array().unwrap().len(), 2);
    }

    #[test]
    fn selections_never_read_tab_rows_and_revisions_stay_js_safe() {
        struct Unreadable;
        impl Describe for Unreadable {
            fn describe(&self) -> Summary<'_> {
                panic!("A compact selection serialized a row");
            }
        }
        let revision = TabRevision(Cell::new((1 << 53) - 1));
        let full = encode(revision.payload(SyncMode::Full, &fixture(1)));
        assert_eq!(serde_json::from_str::<Value>(&full).unwrap()["revision"], 1);
        let selection = encode(revision.payload(SyncMode::Selection, &[Unreadable]));
        assert_eq!(
            serde_json::from_str::<Value>(&selection).unwrap()["revision"],
            1
        );
    }

    #[test]
    #[ignore = "manual release-mode tab lookup measurement"]
    fn measure_tab_lookup() {
        use std::{hint::black_box, time::Instant};
        fn batch(tabs: &[Example], ids: &[u64], indexed: bool) -> usize {
            let hints = TabLookup::default();
            let mut sum = 0;
            for &id in ids {
                let found = if indexed {
                    hints.index(black_box(tabs), black_box(id), |row| row.id)
                } else {
                    let id = black_box(id);
                    black_box(tabs).iter().position(|row| row.id == id)
                };
                sum += black_box(found).expect("Live tab");
            }
            sum
        }
        let mut results = Vec::new();
        for count in [8, 64, 5000] {
            let mut tabs = fixture(count);
            for order in ["original", "moved", "changing"] {
                if order == "moved" {
                    tabs.rotate_right(count / 3);
                }
                // Traverse a range of positions. In the last case every
                // lookup changes ID to exercise misses after reordering.
                let repeat = if order == "changing" { 1 } else { 4 };
                let steps = 4096;
                let positions = (0..steps).map(|step| (step / repeat * 137 + 5) % count);
                let expected: usize = positions.clone().sum();
                let ids = positions.map(|pos| tabs[pos].id).collect::<Vec<_>>();
                let mut samples = [Vec::new(), Vec::new()];
                for pair in 0..22 {
                    for mode in [pair % 2, 1 - pair % 2] {
                        let start = Instant::now();
                        let sum = batch(&tabs, &ids, mode == 1);
                        let elapsed = start.elapsed().as_nanos();
                        assert_eq!(sum, expected);
                        if pair >= 2 {
                            samples[mode].push(elapsed);
                        }
                    }
                }
                results.push(json!({"tabs": count, "order": order, "repeat":repeat, "lookups":steps,
                                    "position_sum":expected, "linear_ns":samples[0], "indexed_ns":samples[1]}));
            }
        }
        println!(
            "\nTAB_LOOKUP_MEASUREMENT {}",
            json!({"pairs":20,"warmup_pairs":2,
                  "unit":"ns per batch", "cases":results})
        );
    }

    #[test]
    #[ignore = "manual release-mode tab serialization measurement"]
    fn measure_tab_state() {
        use std::{hint::black_box, time::Instant};
        let mut results = Vec::new();
        for count in [1, 64, 5000] {
            let tabs = fixture(count);
            let bytes = equivalent(&tabs);
            let iterations = match count {
                1 => 1000,
                64 => 20,
                _ => 1,
            };
            let mut samples = [Vec::new(), Vec::new()];
            for pair in 0..22 {
                for mode in [pair % 2, 1 - pair % 2] {
                    let encode = if mode == 0 { previous } else { current };
                    let start = Instant::now();
                    for _ in 0..iterations {
                        drop(black_box(encode(black_box(&tabs))));
                    }
                    let ns = start.elapsed().as_nanos();
                    if pair >= 2 {
                        samples[mode].push(ns);
                    }
                }
            }
            results.push(
                json!({"tabs":count,"bytes":bytes,"messages_per_batch":iterations,
                               "previous":samples[0],"current":samples[1]}),
            );
        }
        println!(
            "\nTAB_STATE_MEASUREMENT {}",
            json!({"unit":"ns_per_batch","warmup_pairs":2,"cases":results})
        );
    }
}
