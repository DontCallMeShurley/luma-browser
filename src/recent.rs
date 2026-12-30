//! Session-only closed addresses, in the same order as the local shell list.
use crate::library::safe_url;
use serde_json::Value;
use std::collections::VecDeque;

pub(crate) struct RecentTabs {
    revision: u64,
    urls: VecDeque<String>,
}

#[derive(serde::Serialize)]
#[serde(tag = "kind", rename = "recentTabs")]
pub(crate) struct RecentList<'a> {
    #[serde(rename = "requestId", skip_serializing_if = "Option::is_none")]
    request_id: Option<u64>,
    revision: u64,
    urls: &'a VecDeque<String>,
}

impl Default for RecentTabs {
    fn default() -> Self {
        Self {
            revision: 1,
            urls: VecDeque::new(),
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
            urls: &self.urls,
        }
    }

    pub(crate) fn is_empty(&self) -> bool {
        self.urls.is_empty()
    }

    pub(crate) fn push(&mut self, address: &str) {
        if address.is_empty() || address.chars().any(char::is_control) {
            return;
        }
        let Some(url) = safe_url(address) else {
            return;
        };
        self.urls.push_front(url);
        self.urls.truncate(30);
        // A full stack or duplicate address can change without changing length.
        self.revision += 1;
    }

    pub(crate) fn reopen(&mut self, message: &Value) -> Option<String> {
        let index = match message["cmd"].as_str()? {
            "reopen" => 0,
            "reopenRecent" if message["revision"].as_u64()? == self.revision => {
                usize::try_from(message["index"].as_u64()?).ok()?
            }
            _ => return None,
        };
        let url = self.urls.remove(index)?;
        self.revision += 1;
        Some(url)
    }

    pub(crate) fn retain(&mut self, keep: impl FnMut(&String) -> bool) {
        self.urls.retain(keep);
        // Invalidate outstanding choices on every accepted history removal.
        self.revision += 1;
    }

    pub(crate) fn clear(&mut self) {
        self.urls.clear();
        self.revision += 1;
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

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
            tabs.push(url);
        }
        assert_eq!(
            json!(tabs.list(&Value::Null)),
            json!({"kind":"recentTabs","revision":1,"urls":[]})
        );
        tabs.push("https://EXAMPLE.ORG");
        assert_eq!(
            json!(tabs.list(&Value::Null))["urls"],
            json!(["https://example.org/"])
        );
    }

    #[test]
    fn full_stack_and_history_changes_invalidate_old_indices() {
        let mut tabs = RecentTabs::default();
        for i in 0..30 {
            tabs.push(&format!("https://example.org/{i}"));
        }
        let choice = json!({"cmd":"reopenRecent","revision":tabs.revision,"index":0});
        tabs.push("https://example.org/30");
        assert!(tabs.reopen(&choice).is_none());
        assert_eq!(tabs.urls.len(), 30);
        assert_eq!(tabs.urls[0], "https://example.org/30");
        assert_eq!(tabs.urls[29], "https://example.org/1");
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
        tabs.push("http://example.org/");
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
            assert!(tabs.reopen(&choice).is_none());
        }
        for revision in [json!(null), json!(0), json!("2"), json!(2.0), json!(3)] {
            let choice = json!({"cmd":"reopenRecent","revision":revision,"index":0});
            assert!(tabs.reopen(&choice).is_none());
        }
        assert_eq!(json!(tabs.list(&Value::Null)), initial);
    }
}
