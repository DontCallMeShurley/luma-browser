//! Display only the active tab's native back/forward entries. The shell gets
//! a signed offset, a title and a host, never a navigation URL or engine key.
use crate::library::safe_url;
use serde_json::{json, Value};

pub(crate) const LIMIT: i32 = 12;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Query {
    pub id: u64,
    pub step: i32,
    request: u64,
    offset: Option<i32>,
}

#[derive(Debug)]
pub struct Entry {
    pub url: String,
    pub title: String,
    pub key: Option<i32>,
}

impl Entry {
    fn host(&self) -> Option<String> {
        if self.url.len() > 8192 || self.url.contains(char::is_control) {
            return None;
        }
        let address = url::Url::parse(&safe_url(&self.url)?).ok()?;
        Some(address[url::Position::BeforeHost..url::Position::AfterPort].to_owned())
    }

    fn matches(&self, other: &Self) -> bool {
        self.url == other.url && self.key == other.key
    }
}

pub enum Response {
    Reply(Value),
    Jump {
        // Only WebKit needs to match the offset and URLs again at submission.
        #[cfg(any(not(windows), test))]
        offset: i32,
        #[cfg(any(not(windows), test))]
        current: String,
        #[cfg(any(not(windows), test))]
        target: String,
        key: Option<i32>,
    },
    Stale,
    Ignored,
}

#[derive(Default)]
pub struct Menu {
    pending: Option<Query>,
    entries: Vec<Entry>,
    last_request: u64,
}

impl Menu {
    pub fn clear(&mut self) {
        self.pending = None;
        self.entries.clear();
    }

    pub fn begin(&mut self, m: &Value, active: u64) -> Option<Query> {
        let id = m["id"].as_u64()?;
        let request = m["requestId"].as_u64()?;
        if id != active || id == 0 || !(1..=9_007_199_254_740_991).contains(&request) {
            return None;
        }
        let step = match m["direction"].as_str()? {
            "back" => -1,
            "forward" => 1,
            _ => return None,
        };
        let mut q = Query {
            id,
            step,
            request,
            offset: None,
        };
        match m["cmd"].as_str()? {
            "pageHistory" if request > self.last_request => {
                self.clear();
                self.last_request = request;
            }
            "dismissPageHistory" if self.pending == Some(q) => {
                self.clear();
                return None;
            }
            "jumpHistory" if self.pending == Some(q) => {
                let offset = i32::try_from(m["offset"].as_i64()?).ok()?;
                if offset.signum() != step || offset.unsigned_abs() > LIMIT as u32 {
                    return None;
                }
                self.entries.get(offset.unsigned_abs() as usize)?.host()?;
                q.offset = Some(offset);
            }
            _ => return None,
        }
        self.pending = Some(q);
        Some(q)
    }

    pub fn finish(&mut self, q: Query, url: &str, mut entries: Vec<Entry>) -> Response {
        if self.pending != Some(q) {
            return Response::Ignored;
        }
        entries.truncate(LIMIT as usize + 1);
        let ok = entries
            .first()
            .is_some_and(|e| e.host().is_some() && safe_url(&e.url).is_some_and(|s| s == url));
        if let Some(offset) = q.offset {
            let index = offset.unsigned_abs() as usize;
            let old = std::mem::take(&mut self.entries);
            self.clear();
            // A new same-document visit can change offsets without changing
            // the visible address. Compare the entire path to the target.
            if !ok
                || entries.len() <= index
                || old.len() <= index
                || !old[..=index]
                    .iter()
                    .zip(&entries)
                    .all(|(a, b)| a.matches(b))
            {
                return Response::Stale;
            }
            return Response::Jump {
                #[cfg(any(not(windows), test))]
                offset,
                #[cfg(any(not(windows), test))]
                current: entries[0].url.clone(),
                #[cfg(any(not(windows), test))]
                target: entries[index].url.clone(),
                key: entries[index].key,
            };
        }
        let mut items = Vec::new();
        if ok {
            for (i, e) in entries.iter_mut().enumerate() {
                let Some(host) = e.host() else {
                    // Do not keep or offer a jump beyond an untrusted item.
                    break;
                };
                if i > 0 {
                    let title: String = e
                        .title
                        .chars()
                        .take(180)
                        .filter(|c| {
                            !c.is_control()
                                && !matches!(c, '\u{202a}'..='\u{202e}' | '\u{2066}'..='\u{2069}')
                        })
                        .collect();
                    items.push(json!({"host":host,"title":title,"offset":q.step * i as i32}));
                }
                e.title = String::new();
            }
            entries.truncate(items.len() + 1);
            self.entries = entries;
        } else {
            self.clear();
        }
        Response::Reply(
            json!({"kind":"pageHistory", "id":q.id, "requestId":q.request,
            "direction":if q.step < 0 {"back"} else {"forward"}, "ok":ok, "items":items}),
        )
    }
}

#[cfg(any(windows, test))]
pub fn from_protocol(q: Query, raw: &str) -> Vec<Entry> {
    #[derive(serde::Deserialize)]
    struct Item {
        id: i32,
        url: String,
        #[serde(default)]
        title: String,
    }
    #[derive(serde::Deserialize)]
    struct List {
        #[serde(rename = "currentIndex")]
        current: usize,
        entries: Vec<Item>,
    }
    if raw.len() > 2 * 1024 * 1024 {
        return vec![];
    }
    let Ok(list) = serde_json::from_str::<List>(raw) else {
        return vec![];
    };
    if list.current >= list.entries.len() {
        return vec![];
    }
    let mut rows = Vec::new();
    for i in 0..=LIMIT {
        let Some(index) = list.current.checked_add_signed((q.step * i) as isize) else {
            break;
        };
        let Some(entry) = list.entries.get(index) else {
            break;
        };
        rows.push(Entry {
            key: Some(entry.id),
            url: entry.url.clone(),
            title: entry.title.clone(),
        });
    }
    rows
}

#[cfg(test)]
mod tests {
    use super::*;

    const HERE: &str = "https://docs.invalid/current";
    fn request(id: u64, direction: &str) -> Value {
        json!({"cmd":"pageHistory","id":3,"direction":direction,"requestId":id})
    }
    fn pick(mut msg: Value, offset: i32) -> Value {
        msg["cmd"] = json!("jumpHistory");
        msg["offset"] = json!(offset);
        msg
    }
    fn history() -> String {
        json!({"currentIndex":2,"entries":[
            {"id":11,"url":"https://docs.invalid/prev?q=private","title":"A"},
            {"id":12,"url":"https://docs.invalid/prev?q=private","title":"B\u{202e}"},
            {"id":13,"url":HERE,"title":"Page"},
            {"id":19,"url":"https://next.invalid:8443/path#part","title":"Next"}
        ]})
        .to_string()
    }

    #[test]
    fn addresses_never_cross_the_bridge_and_identical_urls_have_distinct_targets() {
        for (direction, offset, key, host) in [
            ("back", -1, 12, "docs.invalid"),
            ("back", -2, 11, "docs.invalid"),
            ("forward", 1, 19, "next.invalid:8443"),
        ] {
            let mut menu = Menu::default();
            let m = request(5, direction);
            let q = menu.begin(&m, 3).unwrap();
            let Response::Reply(reply) = menu.finish(q, HERE, from_protocol(q, &history())) else {
                panic!()
            };
            assert_eq!(reply["items"][0]["host"], host);
            assert!(!reply.to_string().contains("private"));
            assert!(!reply.to_string().contains('\u{202e}'));
            let mut jump = pick(m, offset);
            jump["key"] = json!(12345);
            jump["url"] = json!("https://ignored.invalid/");
            let q = menu.begin(&jump, 3).unwrap();
            assert!(menu.begin(&jump, 3).is_none());
            let Response::Jump {
                key: Some(found), ..
            } = menu.finish(q, HERE, from_protocol(q, &history()))
            else {
                panic!()
            };
            assert_eq!(found, key);
            assert!(menu.begin(&jump, 3).is_none());
            assert!(menu.entries.is_empty());
        }
    }

    #[test]
    fn wrong_direction_or_changed_intermediate_entry_cannot_trigger_a_jump() {
        let mut menu = Menu::default();
        let m = request(2, "back");
        let q = menu.begin(&m, 3).unwrap();
        menu.finish(q, HERE, from_protocol(q, &history()));
        for offset in [0, 1, -3, -13, i32::MIN] {
            assert!(menu.begin(&pick(m.clone(), offset), 3).is_none());
        }
        let jump = pick(m, -2);
        assert!(menu.begin(&jump, 4).is_none());
        let q = menu.begin(&jump, 3).unwrap();
        let mut changed = from_protocol(q, &history());
        changed[1].key = Some(77);
        assert!(matches!(menu.finish(q, HERE, changed), Response::Stale));
        assert!(menu.begin(&jump, 3).is_none());
    }

    #[test]
    fn cancellation_replacement_and_bad_protocol_data_are_safe() {
        let mut menu = Menu::default();
        let mut m = request(1, "back");
        let old = menu.begin(&m, 3).unwrap();
        m["cmd"] = json!("dismissPageHistory");
        menu.begin(&m, 3);
        assert!(menu.begin(&request(1, "back"), 3).is_none());
        let q = menu.begin(&request(2, "forward"), 3).unwrap();
        assert!(matches!(
            menu.finish(old, HERE, from_protocol(old, &history())),
            Response::Ignored
        ));
        for raw in ["{}", r#"{"currentIndex":1,"entries":[]}"#, "not a reply"] {
            assert!(from_protocol(q, raw).is_empty());
        }
        let Response::Reply(reply) =
            menu.finish(q, "https://other.invalid/", from_protocol(q, &history()))
        else {
            panic!()
        };
        assert_eq!(reply["ok"], false);
        assert!(menu.entries.is_empty());
    }

    #[test]
    fn each_list_stops_before_an_unsafe_entry_and_at_twelve_steps() {
        let mut menu = Menu::default();
        for (index, expected) in [(1, 0), (4, 3), (17, 12)] {
            let q = menu.begin(&request(index as u64, "forward"), 3).unwrap();
            let mut entries: Vec<_> = (0..20)
                .map(|_| Entry {
                    url: HERE.into(),
                    title: "x".repeat(200),
                    key: None,
                })
                .collect();
            entries[index].url = "https://user:password@docs.invalid/".into();
            let Response::Reply(reply) = menu.finish(q, HERE, entries) else {
                panic!()
            };
            assert_eq!(reply["items"].as_array().unwrap().len(), expected);
            assert_eq!(menu.entries.len(), expected + 1);
            assert!(!reply.to_string().contains(&"x".repeat(181)));
        }
    }
}
