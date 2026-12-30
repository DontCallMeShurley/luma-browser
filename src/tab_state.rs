//! The native hosts expose the same small set of fields to the local shell.
//! Borrow titles, addresses and icons until the JSON message has been written.
use serde::{Serialize, Serializer};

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

#[derive(Serialize)]
#[serde(tag = "kind", rename = "state", bound(serialize = "T: Describe"))]
pub struct State<'a, T> {
    #[serde(serialize_with = "rows")]
    pub tabs: &'a [T],
    pub active: u64,
    pub home: bool,
    pub back: bool,
    pub forward: bool,
    pub max: bool,
    pub full: bool,
    pub recovery: usize,
    pub zoom: i32,
    pub reopen: bool,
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

    fn current(tabs: &[Example]) -> String {
        serde_json::to_string(&State {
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
