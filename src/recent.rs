//! Session-only closed addresses, in the same order as the local shell list.
use crate::{library::safe_url, tab_state::Describe};
use serde_json::Value;
use std::collections::VecDeque;

const LIMIT: usize = 30;

// Position is private to this process. Never retain a controller, page title,
// navigation history or the URL behind a Home tab.
struct Closed {
    id: u64,
    url: String,
    pinned: bool,
    ordinal: usize,
    left: Option<u64>,
    right: Option<u64>,
}

pub(crate) struct Reopen {
    pub index: usize,
    pub pinned: bool,
    pub url: String,
}

pub(crate) struct RecentTabs {
    revision: u64,
    entries: VecDeque<Closed>,
}

#[derive(serde::Serialize)]
#[serde(tag = "kind", rename = "recentTabs")]
pub(crate) struct RecentList<'a> {
    #[serde(rename = "requestId", skip_serializing_if = "Option::is_none")]
    request_id: Option<u64>,
    revision: u64,
    urls: Vec<&'a str>,
}

impl Default for RecentTabs {
    fn default() -> Self {
        Self {
            revision: 1,
            entries: VecDeque::new(),
        }
    }
}

impl RecentTabs {
    pub(crate) fn list(&self, message: &Value) -> RecentList<'_> {
        RecentList {
            request_id: message["requestId"]
                .as_u64()
                .filter(|id| (1..=9_007_199_254_740_991).contains(id)),
            revision: self.revision,
            urls: self.entries.iter().map(|e| e.url.as_str()).collect(),
        }
    }

    pub(crate) fn is_empty(&self) -> bool {
        self.entries.is_empty()
    }

    pub(crate) fn record<T: Describe>(&mut self, tabs: &[T], index: usize) {
        self.record_many(tabs, [index]);
    }

    /// Capture in display order before draining the strip. The leftmost
    /// closed page is the first one reopened, even for a batch over LIMIT.
    pub(crate) fn record_many<T: Describe>(
        &mut self,
        tabs: &[T],
        indices: impl IntoIterator<Item = usize>,
    ) {
        let boundary = tabs.partition_point(|t| t.describe().pinned);
        // Resolve every gap against the same pre-batch stack. Inserting a
        // left neighbor early would make anchor() skip it for later rows.
        let mut pending = Vec::new();
        for index in indices {
            let Some(row) = tabs.get(index).map(Describe::describe) else {
                continue;
            };
            if row.id == 0 || row.url.is_empty() || row.url.chars().any(char::is_control) {
                continue;
            }
            let Some(url) = safe_url(row.url) else {
                continue;
            };
            let neighbor = |i| {
                tabs.get(i)
                    .map(Describe::describe)
                    .filter(|t| t.pinned == row.pinned)
                    .map(|t| t.id)
            };
            let mut left = index.checked_sub(1).and_then(neighbor);
            let mut right = neighbor(index + 1);
            // A previous single close may have left a gap next to this tab.
            // Link the two entries if their surviving neighbors still agree.
            for prev in self.entries.iter().filter(|e| e.pinned == row.pinned) {
                if prev.left == Some(row.id) && self.anchor(prev, true) == right {
                    right = Some(prev.id);
                }
                if prev.right == Some(row.id) && self.anchor(prev, false) == left {
                    left = Some(prev.id);
                }
            }
            pending.push(Closed {
                id: row.id,
                url,
                pinned: row.pinned,
                left,
                right,
                ordinal: if row.pinned { index } else { index - boundary },
            });
            if pending.len() == LIMIT {
                break;
            }
        }
        self.entries.truncate(LIMIT - pending.len());
        for entry in pending.into_iter().rev() {
            self.entries.push_front(entry);
            self.revision += 1;
        }
    }

    /// Follow a run of closed siblings to its outer edge, with a hard bound
    /// even if later tab moves have made old positions inconsistent.
    fn anchor(&self, entry: &Closed, right: bool) -> Option<u64> {
        let side = |e: &Closed| if right { e.right } else { e.left };
        let mut id = side(entry)?;
        for _ in 0..LIMIT {
            let Some(next) = self
                .entries
                .iter()
                .find(|e| e.id == id && e.pinned == entry.pinned)
            else {
                return Some(id);
            };
            id = side(next)?;
        }
        None
    }

    pub(crate) fn reopen<T: Describe>(
        &mut self,
        message: &Value,
        tabs: &[T],
        new_id: u64,
    ) -> Option<Reopen> {
        let choice = match message["cmd"].as_str()? {
            "reopen" => 0,
            "reopenRecent" if message["revision"].as_u64()? == self.revision => {
                usize::try_from(message["index"].as_u64()?).ok()?
            }
            _ => return None,
        };
        let item = self.entries.get(choice)?;
        if new_id == 0
            || self.entries.iter().any(|e| e.id == new_id)
            || tabs.iter().any(|t| t.describe().id == new_id)
        {
            return None;
        }
        let boundary = tabs.partition_point(|t| t.describe().pinned);
        let (start, group) = if item.pinned {
            (0, &tabs[..boundary])
        } else {
            (boundary, &tabs[boundary..])
        };
        let locate = |id| group.iter().position(|t| t.describe().id == id);
        let at = self
            .anchor(item, true)
            .and_then(locate)
            .or_else(|| self.anchor(item, false).and_then(locate).map(|i| i + 1))
            .unwrap_or_else(|| item.ordinal.min(group.len()));

        // New tab IDs prevent late native events targeting the replacement.
        let item = self.entries.remove(choice)?;
        for other in &mut self.entries {
            for neighbor in [&mut other.left, &mut other.right] {
                if *neighbor == Some(item.id) {
                    *neighbor = Some(new_id);
                }
            }
        }
        self.revision += 1;
        Some(Reopen {
            index: start + at,
            pinned: item.pinned,
            url: item.url,
        })
    }

    pub(crate) fn retain(&mut self, mut keep: impl FnMut(&String) -> bool) {
        self.entries.retain(|e| keep(&e.url));
        // Invalidate outstanding choices on every accepted history removal.
        self.revision += 1;
    }

    pub(crate) fn clear(&mut self) {
        self.entries.clear();
        self.revision += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    struct Page {
        id: u64,
        pinned: bool,
        url: String,
    }

    fn page(id: u64) -> Page {
        Page {
            id,
            pinned: false,
            url: format!("https://example.org/{id}"),
        }
    }

    impl Describe for Page {
        fn describe(&self) -> crate::tab_state::Summary<'_> {
            crate::tab_state::Summary {
                id: self.id,
                pinned: self.pinned,
                url: &self.url,
                title: "Private title",
                icon: "",
                sleeping: true,
                busy: false,
                mute: false,
            }
        }
    }

    fn restore(closed: &mut RecentTabs, rows: &mut Vec<Page>, choice: usize, id: u64) -> usize {
        let msg = json!({"cmd":"reopenRecent", "revision":closed.revision, "index":choice,
            "url":"https://ignored.invalid/", "pinned":true, "position":0});
        let item = closed.reopen(&msg, rows, id).unwrap();
        let at = item.index;
        rows.insert(
            at,
            Page {
                id,
                url: item.url,
                pinned: item.pinned,
            },
        );
        assert!(closed.reopen(&msg, rows, id + 1).is_none());
        at
    }

    #[test]
    fn only_safe_addresses_are_exposed() {
        let mut tabs = RecentTabs::default();
        for url in [
            "",
            "about:blank",
            "javascript:void(0)",
            "file:///tmp/secret",
            "https://user:password@example.org/",
            "https://example.org/\n",
        ] {
            tabs.record(
                &[Page {
                    url: url.into(),
                    ..page(1)
                }],
                0,
            );
        }
        assert_eq!(
            json!(tabs.list(&Value::Null)),
            json!({"kind":"recentTabs","revision":1,"urls":[]})
        );
        tabs.record(
            &[Page {
                url: "https://EXAMPLE.ORG".into(),
                pinned: true,
                ..page(1)
            }],
            0,
        );
        assert_eq!(
            json!(tabs.list(&json!({"requestId":4}))),
            json!({"kind":"recentTabs","requestId":4,"revision":2,"urls":["https://example.org/"]})
        );
    }

    #[test]
    fn full_stack_and_history_changes_invalidate_old_indices() {
        let mut tabs = RecentTabs::default();
        for i in 1..=30 {
            tabs.record(&[page(i)], 0);
        }
        let choice = json!({"cmd":"reopenRecent","revision":tabs.revision,"index":0});
        tabs.record(&[page(31)], 0);
        assert!(tabs.reopen(&choice, &[page(32)], 33).is_none());
        let list = tabs.list(&Value::Null);
        assert_eq!(list.urls.len(), 30);
        assert_eq!(list.urls[0], "https://example.org/31");
        assert_eq!(list.urls[29], "https://example.org/2");
        let revision = tabs.revision;
        tabs.retain(|_| true);
        assert!(tabs.revision > revision);
        tabs.clear();
        let empty = tabs.revision;
        tabs.clear();
        assert!(tabs.revision > empty);
    }

    #[test]
    fn invalid_choices_leave_the_list_and_revision_intact() {
        let mut tabs = RecentTabs::default();
        tabs.record(&[page(1)], 0);
        let initial = json!(tabs.list(&Value::Null));
        for value in [
            json!(null),
            json!(-1),
            json!(0.5),
            json!(1),
            json!(u64::MAX),
            json!("0"),
        ] {
            let choice = json!({"cmd":"reopenRecent","revision":tabs.revision,"index":value});
            assert!(tabs.reopen(&choice, &[page(2)], 3).is_none());
        }
        for revision in [json!(null), json!(0), json!("2"), json!(2.0), json!(3)] {
            let choice = json!({"cmd":"reopenRecent","revision":revision,"index":0});
            assert!(tabs.reopen(&choice, &[page(2)], 3).is_none());
        }
        for id in [0, 1, 2] {
            assert!(tabs
                .reopen(&json!({"cmd":"reopen"}), &[page(2)], id)
                .is_none());
        }
        assert_eq!(json!(tabs.list(&Value::Null)), initial);
    }

    #[test]
    fn moved_neighbors_and_partition_boundaries_override_absolute_indices() {
        for (pins, expected, pinned) in [
            (1, 1, false),
            (2, 3, false),
            (3, 4, false),
            (1, 1, true),
            (4, 3, true),
        ] {
            let mut rows: Vec<_> = (1..=5).map(page).collect();
            rows[0].pinned = true;
            rows[2].pinned = pinned;
            rows[1].pinned = pinned;
            let mut closed = RecentTabs::default();
            closed.record(&rows, 2);
            rows.remove(2);
            rows.swap(1, 2); // Right neighbor 4 now precedes left neighbor 2.
            for (i, tab) in rows.iter_mut().enumerate() {
                tab.pinned = i < pins;
            }
            let item = closed.reopen(&json!({"cmd":"reopen"}), &rows, 6).unwrap();
            assert_eq!(
                (item.index, item.pinned, item.url),
                (expected, pinned, page(3).url)
            );
        }
    }

    #[test]
    fn adjacent_closes_recover_their_order_even_if_reopened_out_of_order() {
        let orders = [
            [2, 3, 4],
            [2, 4, 3],
            [3, 2, 4],
            [3, 4, 2],
            [4, 2, 3],
            [4, 3, 2],
        ];
        for close in orders {
            for open in orders {
                let mut rows: Vec<_> = (1..=5).map(page).collect();
                let mut closed = RecentTabs::default();
                for id in close {
                    let at = rows.iter().position(|t| t.id == id).unwrap();
                    closed.record(&rows, at);
                    rows.remove(at);
                }
                for id in open {
                    let which = closed.entries.iter().position(|e| e.id == id).unwrap();
                    restore(&mut closed, &mut rows, which, id + 10);
                }
                assert!(
                    rows.into_iter()
                        .map(|t| t.url)
                        .eq((1..=5).map(|id| page(id).url)),
                    "closed {close:?}, reopened {open:?}"
                );
            }
        }
    }

    #[test]
    fn batch_around_a_closed_page_preserves_the_last_tabs_left_anchor() {
        let mut rows: Vec<_> = (1..=4).map(page).collect();
        let mut closed = RecentTabs::default();
        closed.record(&rows, 2); // Close 3, then 2 and 4 together.
        rows.remove(2);
        closed.record_many(&rows, [1, 2]);
        rows.truncate(1);

        assert_eq!(restore(&mut closed, &mut rows, 2, 5), 1); // 3
        assert_eq!(restore(&mut closed, &mut rows, 1, 6), 2); // 4
        assert_eq!(restore(&mut closed, &mut rows, 0, 7), 1); // 2
        assert!(rows
            .into_iter()
            .map(|t| t.url)
            .eq((1..=4).map(|id| page(id).url)));
    }

    #[test]
    fn closing_a_reopened_neighbor_preserves_interleaved_batch_order() {
        let mut rows: Vec<_> = (1..=7).map(page).collect();
        let mut closed = RecentTabs::default();
        closed.record_many(&rows, [2, 4]); // 3, 5
        rows.retain(|t| !matches!(t.id, 3 | 5));
        closed.record_many(&rows, [1, 2, 3]); // 2, 4, 6
        rows.retain(|t| matches!(t.id, 1 | 7));

        // Reopen and close 2 while its original right neighbor 3 is still closed.
        let at = restore(&mut closed, &mut rows, 0, 8);
        closed.record(&rows, at);
        rows.remove(at);
        for (i, id) in [3, 2, 4, 5, 6].into_iter().enumerate() {
            let url = page(id).url;
            let which = closed.entries.iter().position(|e| e.url == url).unwrap();
            restore(&mut closed, &mut rows, which, 9 + i as u64);
        }
        assert!(rows
            .into_iter()
            .map(|t| t.url)
            .eq((1..=7).map(|id| page(id).url)));
    }

    #[test]
    fn batch_keeps_display_order_and_can_restore_the_middle_first() {
        let mut rows: Vec<_> = (1..=6).map(page).collect();
        let mut closed = RecentTabs::default();
        let targets: Vec<_> = rows[1..4]
            .iter()
            .map(|t| json!({"id":t.id,"pinned":false,"url":t.url}))
            .collect();
        let mut cmd = json!({"cmd":"closeMarked","id":1,"targets":targets});
        cmd["targets"][2]["url"] = json!("https://changed.invalid/");
        assert!(crate::tab_order::take_batch(&mut rows, 1, &cmd, &mut closed).is_none());
        assert!(closed.is_empty() && rows.len() == 6);
        cmd["targets"] = json!(targets);
        crate::tab_order::take_batch(&mut rows, 1, &cmd, &mut closed).unwrap();
        assert_eq!(
            closed.list(&Value::Null).urls,
            [page(2).url, page(3).url, page(4).url]
        );
        assert_eq!(restore(&mut closed, &mut rows, 1, 7), 1);
        assert_eq!(restore(&mut closed, &mut rows, 0, 8), 1);
        assert_eq!(restore(&mut closed, &mut rows, 0, 9), 3);
        assert!(rows
            .into_iter()
            .map(|t| t.url)
            .eq((1..=6).map(|id| page(id).url)));
    }

    #[test]
    fn large_batch_omits_home_and_caps_addresses_without_deduplicating() {
        let mut rows: Vec<_> = (1..=100).map(page).collect();
        rows[1].url.clear();
        rows[3].url = page(3).url;
        let mut closed = RecentTabs::default();
        let ids: Vec<_> = (2..=100).collect();
        let mut cmd = json!({"cmd":"closeRight", "id":null, "targets":ids});
        assert!(crate::tab_order::take_batch(&mut rows, 1, &cmd, &mut closed).is_none());
        assert!(closed.is_empty() && rows.len() == 100);
        cmd["id"] = json!(1);
        crate::tab_order::take_batch(&mut rows, 1, &cmd, &mut closed).unwrap();
        let list = closed.list(&Value::Null);
        assert_eq!(list.urls.len(), 30);
        assert_eq!(list.urls[0], list.urls[1]);
        assert_eq!(list.urls[29], page(32).url);
        closed.retain(|url| url != &page(3).url);
        assert_eq!(closed.list(&Value::Null).urls.len(), 28);
    }
}
