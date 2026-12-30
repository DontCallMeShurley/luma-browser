//! Sequence checks for the Windows loopback benchmark. A step is complete only
//! after normal history storage and an acknowledgment from the local shell.
use crate::library::Link;
use std::ffi::OsString;

const LINKS: &[usize] = &[0, 1, 2, 3, 4, 5, 6, 7, 8];
const TRAVERSAL: &[usize] = &[0, 1, 2, 3, 4, 3, 2, 1, 0, 1, 2, 3, 4];

/// Validate dedicated traversal and low-memory runs before choosing a profile path.
/// Other modes keep their existing --self-test behavior.
pub fn self_test(args: impl Iterator<Item = OsString>) -> Result<bool, &'static str> {
    let mut test = false;
    let mut traversal = false;
    let mut memory = false;
    let mut low = false;
    let mut port = false;
    let mut count = 0;
    for arg in args {
        count += 1;
        if arg == "--self-test" {
            test = true;
        } else if arg == "--benchmark-traversal" {
            traversal = true;
        } else if arg == "--benchmark-memory" {
            memory = true;
        } else if arg == "--benchmark-memory-low" {
            low = true;
        } else if let Some(s) = arg.to_str() {
            if s.starts_with("--benchmark-memory-low=") {
                return Err("Low memory mode takes no argument");
            }
            if s.starts_with("--benchmark-traversal=") {
                return Err("Traversal takes no argument");
            }
            if let Some(raw) = s.strip_prefix("--benchmark-port=") {
                port = raw.parse::<u16>().is_ok_and(|p| p >= 1024);
            }
        }
    }
    if traversal && !(test && port && count == 3) {
        return Err("Traversal requires only --self-test and a dedicated benchmark port");
    }
    if low && !(test && port && memory && count == 4) {
        return Err("Low memory measurement requires an isolated memory test");
    }
    Ok(test)
}

#[derive(Default)]
pub struct Visits {
    next: usize,
    pending: bool,
    traversal: bool,
}

impl Visits {
    pub fn traversal() -> Self {
        Self {
            traversal: true,
            ..Self::default()
        }
    }

    pub fn begin(&mut self, base: &str, url: &str) -> Result<Option<usize>, &'static str> {
        if self.pending {
            return Err("Overlapping benchmark visits");
        }
        let route = if self.traversal { TRAVERSAL } else { LINKS };
        let Some(&page) = route.get(self.next) else {
            return if url == format!("{base}finish") {
                Ok(None)
            } else {
                Err("Unexpected page after the last benchmark step")
            };
        };
        if !matches_step(base, page, url) {
            return Err("Unexpected benchmark navigation");
        }
        self.pending = true;
        Ok(Some(self.next))
    }

    /// The last occurrence of each page in the fixture defines its expected
    /// rank. This is independent of both the library and its insertion logic.
    pub fn history_urls(&self, base: &str) -> Option<Vec<String>> {
        if !self.traversal || !self.pending {
            return None;
        }
        let mut pages = Vec::new();
        for &page in TRAVERSAL[..=self.next].iter().rev() {
            if !pages.contains(&page) {
                pages.push(page);
            }
        }
        Some(
            pages
                .into_iter()
                .map(|page| {
                    if page == 0 {
                        base.to_owned()
                    } else {
                        format!("{base}step/{page}")
                    }
                })
                .collect(),
        )
    }

    pub fn confirm(
        &mut self,
        base: &str,
        step: usize,
        history: &[Link],
    ) -> Result<(), &'static str> {
        if !self.pending || step != self.next {
            return Err("Unexpected benchmark acknowledgment");
        }
        let correct = if let Some(expected) = self.history_urls(base) {
            history.iter().map(|entry| &entry.url).eq(expected.iter())
        } else {
            history.len() == step + 1
                && history
                    .iter()
                    .zip((0..=step).rev())
                    .all(|(entry, n)| matches_step(base, n, &entry.url))
        };
        if !correct {
            return Err("Navigation history is out of order");
        }
        self.pending = false;
        self.next += 1;
        Ok(())
    }
}

fn matches_step(base: &str, step: usize, url: &str) -> bool {
    if step == 0 {
        url == base
    } else {
        url == format!("{base}step/{step}")
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    const BASE: &str = "http://127.0.0.1:45678/";

    #[test]
    fn memory_comparison_cannot_run_in_the_regular_profile() {
        let launch = |args: &[&str]| self_test(args.iter().copied().map(OsString::from));
        let test = "--self-test";
        let port = "--benchmark-port=45678";
        let low = "--benchmark-memory-low";
        let memory = "--benchmark-memory";
        assert_eq!(launch(&[test, port, memory, low]), Ok(true));
        assert!(launch(&[port, memory, low]).is_err());
        assert!(launch(&[test, low, port]).is_err());
        assert!(launch(&[test, memory, low]).is_err());
        assert!(launch(&[test, port, memory, low, low]).is_err());
        assert!(launch(&["--benchmark-memory-low=on"]).is_err());
    }

    #[test]
    fn traversal_needs_a_dedicated_isolated_launch() {
        let launch = |args: &[&str]| self_test(args.iter().copied().map(OsString::from));
        let test = "--self-test";
        let traversal = "--benchmark-traversal";
        let port = "--benchmark-port=45678";
        assert_eq!(launch(&[]), Ok(false));
        assert_eq!(launch(&[test]), Ok(true));
        assert_eq!(launch(&[test, port, "--benchmark-visits"]), Ok(true));
        assert_eq!(launch(&[traversal, port, test]), Ok(true));
        assert_eq!(launch(&[test, port, traversal]), Ok(true));
        for args in [
            vec![traversal],
            vec![traversal, port],
            vec![test, traversal],
            vec![test, traversal, "--benchmark-port=1023"],
            vec![test, traversal, "--benchmark-port=65536"],
            vec![test, traversal, "--benchmark-port=invalid"],
            vec![test, traversal, port, port],
            vec![test, traversal, port, traversal],
            vec![test, traversal, port, "--benchmark-visits"],
            vec![test, traversal, port, "--benchmark-memory"],
            vec![test, traversal, port, "--benchmark-slot=0123456789abcdef"],
            vec![test, traversal, port, "--online-test"],
            vec!["--benchmark-traversal=true"],
        ] {
            assert!(launch(&args).is_err(), "Accepted {args:?}");
        }
    }

    fn page(n: usize) -> String {
        if n == 0 {
            BASE.into()
        } else {
            format!("{BASE}step/{n}")
        }
    }

    #[test]
    fn traversal_checks_each_history_move_and_requires_every_acknowledgment() {
        let orders: &[&[usize]] = &[
            &[0],
            &[1, 0],
            &[2, 1, 0],
            &[3, 2, 1, 0],
            &[4, 3, 2, 1, 0],
            &[3, 4, 2, 1, 0],
            &[2, 3, 4, 1, 0],
            &[1, 2, 3, 4, 0],
            &[0, 1, 2, 3, 4],
            &[1, 0, 2, 3, 4],
            &[2, 1, 0, 3, 4],
            &[3, 2, 1, 0, 4],
            &[4, 3, 2, 1, 0],
        ];
        let mut visits = Visits::traversal();
        let mut db = crate::library::Library::default();
        let finish = format!("{BASE}finish");
        for (step, order) in orders.iter().enumerate() {
            let urls: Vec<_> = order.iter().copied().map(page).collect();
            assert!(visits.begin(BASE, &finish).is_err());
            assert!(visits.begin(BASE, &page((order[0] + 1) % 5)).is_err());
            assert_eq!(visits.begin(BASE, &urls[0]), Ok(Some(step)));
            assert_eq!(visits.history_urls(BASE).as_ref(), Some(&urls));
            assert!(visits.begin(BASE, &urls[0]).is_err());
            assert!(visits.confirm(BASE, step, &db.history).is_err());
            let title = format!("Visit {step}");
            db.visit(Link::new(&title, &urls[0]));
            assert_eq!(db.history[0].title, title);
            assert!(visits.confirm(BASE, step + 1, &db.history).is_err());
            if step > 4 {
                let mut duplicate = db.history.clone();
                duplicate.push(db.history[0].clone());
                assert!(visits.confirm(BASE, step, &duplicate).is_err());
                let mut wrong_order = db.history.clone();
                wrong_order.swap(1, 2);
                assert!(visits.confirm(BASE, step, &wrong_order).is_err());
            }
            visits.confirm(BASE, step, &db.history).unwrap();
            assert!(visits.confirm(BASE, step, &db.history).is_err());
            assert!(visits.history_urls(BASE).is_none());
        }
        assert!(visits.begin(BASE, &page(5)).is_err());
        assert_eq!(visits.begin(BASE, &finish), Ok(None));
    }

    #[test]
    fn finish_requires_all_visits_in_the_same_tab_history() {
        let mut check = Visits::default();
        let mut history = Vec::new();
        for i in 0..=8 {
            let url = if i == 0 {
                BASE.to_owned()
            } else {
                format!("{BASE}step/{i}")
            };
            assert_eq!(check.begin(BASE, &url), Ok(Some(i)));
            assert!(check.history_urls(BASE).is_none());
            assert!(check.begin(BASE, &url).is_err());
            history.insert(0, Link::new("Page", &url));
            check.confirm(BASE, i, &history).unwrap();
            assert!(check.confirm(BASE, i, &history).is_err());
        }
        assert_eq!(check.begin(BASE, &format!("{BASE}finish")), Ok(None));
    }

    #[test]
    fn reject_skipped_repeated_or_cross_origin_pages_and_missing_history() {
        let mut check = Visits::default();
        assert!(check.begin(BASE, &format!("{BASE}finish")).is_err());
        assert!(check.begin(BASE, &format!("{BASE}step/1")).is_err());
        check.begin(BASE, BASE).unwrap();
        assert!(check.confirm(BASE, 0, &[]).is_err());
        let first = Link::new("First", BASE);
        check
            .confirm(BASE, 0, std::slice::from_ref(&first))
            .unwrap();
        assert!(check.begin(BASE, BASE).is_err());
        assert!(check.begin(BASE, "http://127.0.0.1:45679/step/1").is_err());
        assert!(check.begin(BASE, &format!("{BASE}step/1?extra")).is_err());
        check.begin(BASE, &format!("{BASE}step/1")).unwrap();
        let second = Link::new("Second", &format!("{BASE}step/1"));
        assert!(check.confirm(BASE, 1, &[first, second]).is_err());
    }
}
