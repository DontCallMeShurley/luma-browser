//! Sequence checks for the Windows loopback benchmark. A step is complete only
//! after normal history storage and an acknowledgment from the local shell.
use crate::library::Link;

const LAST: usize = 8;

#[derive(Default)]
pub struct Visits {
    next: usize,
    pending: bool,
}

impl Visits {
    pub fn begin(&mut self, base: &str, url: &str) -> Result<Option<usize>, &'static str> {
        if self.pending {
            return Err("Overlapping benchmark visits");
        }
        if self.next == LAST + 1 {
            return if url == format!("{base}finish") {
                Ok(None)
            } else {
                Err("Unexpected page after the last benchmark step")
            };
        }
        if !matches_step(base, self.next, url) {
            return Err("Unexpected benchmark navigation");
        }
        self.pending = true;
        Ok(Some(self.next))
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
        if history.len() != step + 1
            || !history
                .iter()
                .zip((0..=step).rev())
                .all(|(entry, n)| matches_step(base, n, &entry.url))
        {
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
