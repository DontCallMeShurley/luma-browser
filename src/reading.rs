//! Reading entries are independent of bookmarks, visits and open tabs.
use crate::library::{safe_url, Link};
use serde::{Deserialize, Serialize};
use serde_json::Value;

const LIMIT: usize = 500;
const MAX_URL: usize = 4096;
const STALE: &str = "Reading list changed. Try again.";
const WRONG_TAB: &str = "Open tabs changed. Try again.";
const BAD_URL: &str = "This address cannot be saved to the reading list.";
const DUPLICATE: &str = "This page is already on the reading list.";
const FULL: &str = "The reading list is full. Remove a page to add another.";

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
pub struct Entry {
    pub url: String,
    pub title: String,
    pub time: u64,
    pub read: bool,
}

/// Match the exact canonical URL shown by the native tab or list, including
/// its query and fragment. No command can supply a replacement title or time.
pub fn apply(
    list: &mut Vec<Entry>,
    revision: u64,
    message: &Value,
    active: Option<Link>,
) -> Result<(), &'static str> {
    if !(1..=9_007_199_254_740_991).contains(&revision)
        || message["revision"].as_u64() != Some(revision)
    {
        return Err(STALE);
    }
    let url = message["url"].as_str().ok_or(STALE)?;
    if url.len() > MAX_URL || url.contains(char::is_control) {
        return Err(BAD_URL);
    }
    // Reject even an empty userinfo marker without banning @ in the page path.
    let (_, rest) = url.split_once("://").ok_or(BAD_URL)?;
    let authority = rest.split(['/', '?', '#', '\\']).next().unwrap_or_default();
    if authority.is_empty() || authority.contains('@') || safe_url(url).as_deref() != Some(url) {
        return Err(BAD_URL);
    }
    let fields = message.as_object().ok_or(STALE)?.len();
    let cmd = message["cmd"].as_str().ok_or(STALE)?;
    let mut matches = list
        .iter()
        .enumerate()
        .filter(|(_, entry)| entry.url == url);
    let index = matches.next().map(|(i, _)| i);
    // A malformed profile must not make an update choose an arbitrary copy.
    if matches.next().is_some() {
        return Err(STALE);
    }
    match (cmd, fields) {
        ("readingAdd", 3) => {
            let page = active.filter(|page| page.url == url).ok_or(WRONG_TAB)?;
            if index.is_some() {
                return Err(DUPLICATE);
            }
            if list.len() >= LIMIT {
                return Err(FULL);
            }
            list.insert(
                0,
                Entry {
                    url: page.url,
                    title: page.title,
                    time: page.time,
                    read: false,
                },
            );
        }
        ("readingMark", 4) => {
            let read = message["read"].as_bool().ok_or(STALE)?;
            list[index.ok_or(STALE)?].read = read;
        }
        ("readingRemove", 3) => {
            list.remove(index.ok_or(STALE)?);
        }
        _ => return Err(STALE),
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    const URL: &str = "https://example.org/a?q=1#part";

    fn page(url: &str) -> Link {
        Link {
            title: "Native title".into(),
            url: url.into(),
            time: 42,
            ..Default::default()
        }
    }

    fn add(list: &mut Vec<Entry>, url: &str) -> Result<(), &'static str> {
        let msg = json!({"cmd":"readingAdd","revision":7,"url":url});
        apply(list, 7, &msg, Some(page(url)))
    }

    #[test]
    fn exact_pages_are_newest_first_and_marking_preserves_order_and_metadata() {
        let mut list = vec![];
        for url in [
            "http://example.org/@reader",
            "https://example.org/a?q=1",
            URL,
        ] {
            add(&mut list, url).unwrap();
        }
        assert_eq!(
            list[0],
            Entry {
                url: URL.into(),
                title: "Native title".into(),
                time: 42,
                read: false
            }
        );
        assert_eq!(list[1].url, "https://example.org/a?q=1");
        let original = list.clone();
        assert_eq!(add(&mut list, URL), Err(DUPLICATE));
        assert_eq!(list, original);
        for read in [true, false] {
            let msg = json!({"cmd":"readingMark","revision":8,"url":URL,"read":read});
            apply(&mut list, 8, &msg, None).unwrap();
            assert_eq!(list[0].read, read);
            assert_eq!(list[1..], original[1..]);
        }
        assert_eq!(list, original);
        let msg = json!({"cmd":"readingRemove","revision":9,"url":URL});
        apply(&mut list, 9, &msg, None).unwrap();
        assert_eq!(apply(&mut list, 9, &msg, None), Err(STALE));
        assert_eq!(list, original[1..]);
    }

    #[test]
    fn rejected_requests_never_change_the_list() {
        let mut list = vec![];
        add(&mut list, URL).unwrap();
        let original = list.clone();
        let fresh = "https://example.org/a?q=2#part";
        let msg = json!({"cmd":"readingAdd","revision":7,"url":fresh});
        for active in [
            None,
            Some(page(URL)),
            Some(page("https://example.org/a?q=2#other")),
        ] {
            assert_eq!(apply(&mut list, 7, &msg, active), Err(WRONG_TAB));
        }
        for bad in [
            json!({"cmd":"readingAdd","revision":7,"url":fresh,"title":"Injected"}),
            json!({"cmd":"readingRemove","revision":7,"url":URL,"read":false}),
            json!({"cmd":"readingRemove","revision":7,"url":fresh}),
            json!({"cmd":"readingRemove","revision":6,"url":URL}),
            json!({"cmd":"readingRemove","revision":"7","url":URL}),
            json!({"cmd":"readingRemove","revision":7,"url":true}),
            json!({"cmd":"readingMark","revision":7,"url":URL,"read":1}),
            json!({"cmd":"readingMark","revision":7,"url":URL}),
            json!({"cmd":"readingMark","revision":7,"url":fresh,"read":true}),
            json!({"cmd":"remove","revision":7,"url":URL}),
        ] {
            assert_eq!(apply(&mut list, 7, &bad, Some(page(fresh))), Err(STALE));
            assert_eq!(list, original);
        }
        for revision in [0, 1u64 << 53] {
            let bad = json!({"cmd":"readingRemove","revision":revision,"url":URL});
            assert_eq!(apply(&mut list, revision, &bad, None), Err(STALE));
        }
        assert_eq!(list, original);
        list.push(original[0].clone());
        let ambiguous = json!({"cmd":"readingRemove","revision":7,"url":URL});
        assert_eq!(apply(&mut list, 7, &ambiguous, None), Err(STALE));
        assert_eq!(list.len(), 2);
    }

    #[test]
    fn unsupported_or_ambiguous_addresses_are_never_normalized_into_matches() {
        let mut list = vec![];
        for url in [
            "",
            "about:blank",
            "file:///local",
            "data:text/plain,abc",
            "javascript:void(0)",
            "https://name:pw@example.org/",
            "https://name@example.org/",
            "https://@example.org/",
            "https://example.org/a/../b",
            "https://example.org/a\nb",
            "https://example.org/ ",
        ] {
            assert_eq!(add(&mut list, url), Err(BAD_URL));
        }
        assert!(list.is_empty());
        let exact = format!("{URL}{}", "x".repeat(MAX_URL - URL.len()));
        add(&mut list, &exact).unwrap();
        assert_eq!(add(&mut list, &format!("{exact}x")), Err(BAD_URL));
        assert_eq!(list.len(), 1);
        assert_eq!(list[0].url, exact);
    }

    #[test]
    fn capacity_never_evicts_an_existing_entry() {
        let mut list = vec![];
        for i in 0..LIMIT {
            add(&mut list, &format!("https://example.org/{i}")).unwrap();
        }
        let original = list.clone();
        assert_eq!(add(&mut list, URL), Err(FULL));
        assert_eq!(list, original);
    }
}
