//! A bounded list of page addresses, separate from the library and site data.
//! Never serialize a tab, its title, form values, or its navigation history.
use crate::{library::safe_url, profile::atomic_write};
use serde::{Deserialize, Serialize};
use std::{fs, io, path::Path};

const FILE: &str = "tabs.json";
const MAX_TABS: usize = 64;
const MAX_URL: usize = 1024;

#[derive(Clone, Copy, Debug, Default, Deserialize, Serialize, Eq, PartialEq)]
#[serde(rename_all = "lowercase")]
pub enum Startup {
    #[default]
    New,
    Recover,
    Continue,
    Pages,
}

pub const PAGE_COUNT_ERROR: &str = "Enter 1 to 16 different HTTPS addresses.";
pub const PAGE_URL_ERROR: &str =
    "Use simple HTTPS addresses without sign-in paths, queries or fragments.";

pub fn startup_pages<'a>(
    entries: impl ExactSizeIterator<Item = &'a str>,
    test_origin: Option<&str>,
) -> Result<Vec<String>, &'static str> {
    if !(1..=16).contains(&entries.len()) {
        return Err(PAGE_COUNT_ERROR);
    }
    let mut pages = Vec::with_capacity(entries.len());
    for raw in entries {
        let raw = raw.trim();
        let https = raw
            .get(..8)
            .is_some_and(|s| s.eq_ignore_ascii_case("https://"));
        let fixture = test_origin.is_some_and(|origin| raw.starts_with(origin));
        let authority = raw
            .split_once("://")
            .and_then(|(_, tail)| tail.split('/').next())
            .unwrap_or_default();
        if raw.len() > MAX_URL
            || (!https && !fixture)
            || authority.is_empty()
            || authority.contains('@')
            || raw.contains('\\')
            || raw.chars().any(|c| c.is_control() || c.is_whitespace())
        {
            return Err(PAGE_URL_ERROR);
        }
        let url = safe_url(raw)
            .filter(|url| eligible(url, test_origin))
            .ok_or(PAGE_URL_ERROR)?;
        if pages.contains(&url) {
            return Err(PAGE_COUNT_ERROR);
        }
        pages.push(url);
    }
    Ok(pages)
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Snapshot {
    pub clean: bool,
    pub active: Option<usize>,
    /// Number of consecutive pinned pages at the start of urls.
    #[serde(default, skip_serializing_if = "is_zero")]
    pub pinned: usize,
    pub urls: Vec<String>,
}

fn is_zero(n: &usize) -> bool {
    *n == 0
}

// Only restore simple HTTPS page addresses. Reject ambiguous paths rather than
// cutting off a query and silently loading a different page. During a hidden
// browser test the harness also owns one ephemeral loopback origin.
pub fn eligible(raw: &str, test_origin: Option<&str>) -> bool {
    if raw.len() > MAX_URL || safe_url(raw).as_deref() != Some(raw) {
        return false;
    }
    let Ok(u) = url::Url::parse(raw) else {
        return false;
    };
    if u.query().is_some() || u.fragment().is_some() {
        return false;
    }
    let local_test = test_origin.is_some_and(|origin| {
        origin.starts_with("http://127.0.0.1:") && origin.ends_with('/') && raw.starts_with(origin)
    });
    if !local_test {
        let Some(host) = u.domain() else { return false };
        if u.scheme() != "https"
            || u.port().is_some()
            || !host.contains('.')
            || [
                "localhost",
                "local",
                "lan",
                "internal",
                "home",
                "arpa",
                "onion",
                "",
            ]
            .contains(&host.rsplit('.').next().unwrap_or_default())
            || host.split('.').any(|s| private_segment(s))
        {
            return false;
        }
    }
    !u.path().split('/').any(private_segment)
}

fn private_segment(s: &str) -> bool {
    if s.len() > 72
        || !s
            .bytes()
            .all(|c| c.is_ascii_alphanumeric() || b"._-~".contains(&c))
    {
        return true;
    }
    let lower = s.to_ascii_lowercase();
    let blocked = [
        "auth",
        "oauth",
        "sso",
        "saml",
        "oidc",
        "login",
        "logon",
        "logout",
        "signin",
        "signout",
        "signup",
        "register",
        "password",
        "passwd",
        "passkey",
        "token",
        "secret",
        "session",
        "callback",
        "redirect",
        "verify",
        "verification",
        "activate",
        "activation",
        "reset",
        "recover",
        "invite",
        "confirm",
        "unsubscribe",
        "checkout",
        "payment",
        "billing",
        "wallet",
        "delete",
        "remove",
        "account",
        "consent",
        "magiclink",
        "ticket",
        "connect",
        "access",
        "apikey",
        "credential",
        "handoff",
        "unlock",
        "2fa",
        "mfa",
        "otp",
        "redeem",
        "action",
        "suspend",
    ];
    let compact = lower.replace(['-', '_', '.'], "");
    if blocked.iter().any(|prefix| compact.starts_with(prefix)) {
        return true;
    }
    lower.split(['-', '_', '.', '~']).any(|word| {
        blocked.contains(&word)
            || (word.len() >= 12 && word.bytes().all(|b| b.is_ascii_hexdigit()))
            || (word.len() >= 12 && word.bytes().any(|b| b.is_ascii_digit()))
            || word.len() > 24
    }) || (s.len() >= 24 && s.bytes().filter(|b| b.is_ascii_digit()).count() >= 8)
}

#[derive(Debug, PartialEq, Eq)]
pub enum Checkpoint {
    Unchanged,
    // None removes the file, including when an earlier removal needs a retry.
    Write(Option<Snapshot>),
}

/// Callers supply only resumable, non-home pages. Borrow their addresses
/// until the final bounded list is known, including any active page beyond
/// the cap. Most UI events need no owned strings or disk access.
pub fn checkpoint<'a>(
    mode: Startup,
    clean: bool,
    pages: impl Iterator<Item = (bool, bool, &'a str)>,
    previous: Option<&Snapshot>,
    cached: Option<&Snapshot>,
    retry: bool,
) -> Checkpoint {
    plan_checkpoint::<true>(mode, clean, pages, previous, cached, retry)
}

// The test build instantiates the previous full scan for a paired comparison.
fn plan_checkpoint<'a, const BOUNDED: bool>(
    mode: Startup,
    clean: bool,
    pages: impl Iterator<Item = (bool, bool, &'a str)>,
    previous: Option<&Snapshot>,
    cached: Option<&Snapshot>,
    retry: bool,
) -> Checkpoint {
    // Keep an outstanding recovery offer only until new browsing takes over
    // or a clean exit discards it. Compare it before cloning it.
    let empty = || {
        let next = if clean { None } else { previous };
        if !retry && next == cached {
            Checkpoint::Unchanged
        } else {
            Checkpoint::Write(next.cloned())
        }
    };
    if mode == Startup::Pages {
        return if retry || cached.is_some() {
            Checkpoint::Write(None)
        } else {
            Checkpoint::Unchanged
        };
    }
    if mode == Startup::New || (clean && mode == Startup::Recover) {
        return empty();
    }
    let mut urls = [""; MAX_TABS];
    let mut len = 0;
    let mut pinned: usize = 0;
    let mut active = None;
    let mut pages = pages;
    loop {
        // Once full, only the single selected page can displace the last slot.
        let next = if BOUNDED && len == MAX_TABS {
            if active.is_some() {
                break;
            }
            pages.find(|(selected, _, _)| *selected)
        } else {
            pages.next()
        };
        let Some((current, pin, url)) = next else {
            break;
        };
        if len == MAX_TABS {
            if !current {
                continue;
            }
            len -= 1;
            pinned = pinned.min(len);
        }
        if pin && pinned == len {
            pinned += 1;
        }
        if current {
            active = Some(len);
        }
        urls[len] = url;
        len += 1;
    }
    if len == 0 {
        return empty();
    }
    let urls = &urls[..len];
    if !retry
        && cached.is_some_and(|s| {
            s.clean == clean
                && s.active == active
                && s.pinned == pinned
                && s.urls.as_slice() == urls
        })
    {
        return Checkpoint::Unchanged;
    }
    Checkpoint::Write(Some(Snapshot {
        clean,
        active,
        pinned,
        urls: urls.iter().map(|&s| s.to_owned()).collect(),
    }))
}

impl Snapshot {
    #[cfg(test)]
    pub fn capture<'a>(
        mode: Startup,
        clean: bool,
        pages: impl Iterator<Item = (bool, &'a str)>,
    ) -> Option<Self> {
        Self::capture_tabs(mode, clean, pages.map(|(active, url)| (active, false, url)))
    }

    fn capture_tabs<'a>(
        mode: Startup,
        clean: bool,
        pages: impl Iterator<Item = (bool, bool, &'a str)>,
    ) -> Option<Self> {
        match checkpoint(mode, clean, pages, None, None, false) {
            Checkpoint::Unchanged => None,
            Checkpoint::Write(next) => next,
        }
    }

    pub fn without(&self, removed: &str) -> Option<Self> {
        self.excluding(|url| url == removed)
    }

    pub fn without_matches(&self, removed: &std::collections::HashSet<String>) -> Option<Self> {
        self.excluding(|url| removed.contains(url))
    }

    fn excluding(&self, skip: impl Fn(&str) -> bool) -> Option<Self> {
        let remaining = self
            .urls
            .iter()
            .enumerate()
            .filter(|(_, url)| !skip(url))
            .map(|(i, url)| (self.active == Some(i), i < self.pinned, url.as_str()));
        Self::capture_tabs(Startup::Continue, self.clean, remaining)
    }

    pub fn load(dir: &Path, mode: Startup, test_origin: Option<&str>) -> io::Result<Option<Self>> {
        let path = dir.join(FILE);
        if matches!(mode, Startup::New | Startup::Pages) {
            return store(dir, None).map(|()| None);
        }
        let file = match fs::File::open(&path) {
            Ok(f) => f,
            Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(e) => return Err(e),
        };
        let invalid = || io::Error::new(io::ErrorKind::InvalidData, "Invalid tab list");
        if file.metadata()?.len() > (MAX_TABS * (MAX_URL + 10) + 128) as u64 {
            return Err(invalid());
        }
        let s: Self = serde_json::from_reader(file).map_err(|_| invalid())?;
        if s.urls.is_empty()
            || s.urls.len() > MAX_TABS
            || s.pinned > s.urls.len()
            || s.active.is_some_and(|i| i >= s.urls.len())
            || !s.urls.iter().all(|u| eligible(u, test_origin))
        {
            return Err(invalid());
        }
        if s.clean && mode == Startup::Recover {
            return store(dir, None).map(|()| None);
        }
        Ok(Some(s))
    }
}

pub fn store(dir: &Path, snapshot: Option<&Snapshot>) -> io::Result<()> {
    let path = dir.join(FILE);
    if let Some(s) = snapshot {
        return atomic_write(&path, &serde_json::to_vec(s)?);
    }
    match fs::remove_file(path) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(()),
        result => result,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::profile::tests::Temp;

    // The old capture-then-compare path is the oracle for both the decision
    // to touch the file and the precise content a write would produce.
    fn previous_checkpoint<'a>(
        mode: Startup,
        clean: bool,
        pages: impl Iterator<Item = (bool, bool, &'a str)>,
        previous: Option<&Snapshot>,
        cached: Option<&Snapshot>,
        retry: bool,
    ) -> Checkpoint {
        let mut active = None;
        let mut pinned: usize = 0;
        let mut urls = Vec::new();
        if !matches!(mode, Startup::New | Startup::Pages) && !(clean && mode == Startup::Recover) {
            for (current, pin, url) in pages {
                if urls.len() == MAX_TABS {
                    if !current {
                        continue;
                    }
                    urls.pop();
                    pinned = pinned.min(urls.len());
                }
                if pin && pinned == urls.len() {
                    pinned += 1;
                }
                if current {
                    active = Some(urls.len());
                }
                urls.push(url.to_owned());
            }
        }
        let mut next = (!urls.is_empty()).then_some(Snapshot {
            clean,
            active,
            pinned,
            urls,
        });
        if !clean && mode != Startup::Pages && next.is_none() {
            next = previous.cloned();
        }
        if next.as_ref() == cached && !retry {
            Checkpoint::Unchanged
        } else {
            Checkpoint::Write(next)
        }
    }

    #[test]
    fn checkpoints_match_previous_capture_across_modes_caps_fallbacks_and_retries() {
        let urls: Vec<_> = (0..100)
            .map(|i| format!("https://example.org/{i}"))
            .collect();
        let pending = Snapshot::capture(
            Startup::Recover,
            false,
            [(true, "https://previous.example.org/")].into_iter(),
        )
        .unwrap();
        for (len, active, pins) in [
            (0, 0, 0),
            (3, 8, 1), // The selected tab is Home or otherwise omitted.
            (64, 63, 64),
            (100, 0, 0),
            (100, 20, 64),
            (100, 63, 99),
            (100, 64, 25),
            (100, 101, 10),
            (100, 90, 64),
            (100, 99, 100),
        ] {
            let pages = || {
                urls[..len]
                    .iter()
                    .enumerate()
                    .map(move |(i, s)| (i == active, i < pins, s.as_str()))
            };
            let live = Snapshot::capture_tabs(Startup::Continue, false, pages());
            for mode in [
                Startup::New,
                Startup::Recover,
                Startup::Continue,
                Startup::Pages,
            ] {
                for clean in [false, true] {
                    for previous in [None, Some(&pending)] {
                        for cached in [None, live.as_ref(), Some(&pending)] {
                            for retry in [false, true] {
                                let old = previous_checkpoint(
                                    mode,
                                    clean,
                                    pages(),
                                    previous,
                                    cached,
                                    retry,
                                );
                                let new = checkpoint(mode, clean, pages(), previous, cached, retry);
                                assert_eq!(
                                    new, old,
                                    "{mode:?} {clean} {len} {active} {pins} {retry}"
                                );
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn recovery_stops_only_when_the_single_active_page_cannot_change_the_list() {
        for (active, expected) in [
            (0, 64),
            (63, 64),
            (64, 65),
            (500, 501),
            (999, 1000),
            (1000, 1000),
        ] {
            let mut inspected = 0;
            let tabs = (0..1000).map(|i| {
                inspected += 1;
                (i == active, i < 70, "https://example.org/")
            });
            let Checkpoint::Write(Some(saved)) =
                checkpoint(Startup::Continue, false, tabs, None, None, false)
            else {
                panic!("Missing recovery plan")
            };
            assert_eq!(inspected, expected);
            assert_eq!(saved.urls.len(), MAX_TABS);
            assert_eq!(
                saved.active,
                (active < 1000).then_some(active.min(MAX_TABS - 1))
            );
            assert_eq!(
                saved.pinned,
                if (70..1000).contains(&active) { 63 } else { 64 }
            );
        }
    }

    #[test]
    fn equal_length_snapshots_check_each_field_and_url_order() {
        let pages = [
            (true, true, "https://one.example.org/"),
            (false, false, "https://two.example.org/"),
        ];
        let current = Snapshot::capture_tabs(Startup::Continue, false, pages.into_iter()).unwrap();
        let plan = |cached: &Snapshot| {
            checkpoint(
                Startup::Continue,
                false,
                pages.into_iter(),
                None,
                Some(cached),
                false,
            )
        };
        assert_eq!(plan(&current), Checkpoint::Unchanged);
        for i in 0..5 {
            let mut cached = current.clone();
            match i {
                0 => cached.clean = true,
                1 => cached.active = Some(1),
                2 => cached.pinned = 0,
                3 => cached.urls.reverse(),
                _ => cached.urls[1] = "https://one.example.org/".into(),
            }
            assert_eq!(plan(&cached), Checkpoint::Write(Some(current.clone())));
        }
    }

    #[test]
    fn filter_sensitive_addresses_and_actions() {
        assert!(eligible(
            "https://docs.example.org/posts/rust-2026.html",
            None
        ));
        for url in [
            "file:///local",
            "data:text/plain,hi",
            "javascript:void(0)",
            "http://example.org/",
            "https://localhost/",
            "https://127.0.0.1/",
            "https://[::1]/",
            "https://router.local/",
            "https://example.org:8443/",
            "https://user:demo@example.org/",
            "https://example.org/?q=query",
            "https://example.org/#fragment",
            "https://example.org/login",
            "https://example.org/log-in/",
            "https://example.org/user/sign_in",
            "https://example.org/auth/callback",
            "https://example.org/%61uth",
            "https://example.org/oauth2/",
            "https://accounts.example.org/",
            "https://example.org/reset-password/demo",
            "https://example.org/path;id=1",
            "https://example.org/checkout/",
            "https://example.org/a1b2c3d4f5a6b7c8",
            "https://example.org/12345678-a6b7-42df-bdeb-123456abcdef",
        ] {
            assert!(!eligible(url, None), "Accepted {url}");
        }
        let test = Some("http://127.0.0.1:1234/");
        assert!(eligible("http://127.0.0.1:1234/second", test));
        assert!(!eligible("http://127.0.0.1:1234/second", None));
        assert!(!eligible("http://127.0.0.1:12345/second", test));
    }

    #[test]
    fn mode_lifecycle_and_cleanup() {
        let dir = Temp::new();
        let pages = [
            (false, "https://one.example.org/"),
            (true, "https://two.example.org/"),
        ];
        assert!(Snapshot::capture(Startup::New, false, pages.into_iter()).is_none());
        assert!(Snapshot::capture(Startup::Recover, true, pages.into_iter()).is_none());
        for clean in [false, true] {
            let s = Snapshot::capture(Startup::Continue, clean, pages.into_iter()).unwrap();
            assert_eq!(s.active, Some(1));
            store(&dir.0, Some(&s)).unwrap();
            assert_eq!(
                Snapshot::load(&dir.0, Startup::Continue, None).unwrap(),
                Some(s.clone())
            );
            assert_eq!(
                Snapshot::load(&dir.0, Startup::Recover, None).unwrap(),
                (!clean).then_some(s)
            );
            assert!(Snapshot::load(&dir.0, Startup::New, None)
                .unwrap()
                .is_none());
            assert!(!dir.0.join(FILE).exists());
        }
    }

    #[test]
    fn forget_preserves_other_pages_and_reindexes_active() {
        let pages = [
            (false, "https://one.example.org/"),
            (true, "https://two.example.org/"),
            (false, "https://one.example.org/"),
        ];
        let snapshot = Snapshot::capture(Startup::Recover, false, pages.into_iter()).unwrap();
        let one = snapshot.without(pages[0].1).unwrap();
        assert_eq!(one.urls, vec![pages[1].1]);
        assert_eq!(one.active, Some(0));
        assert!(one.without(pages[1].1).is_none());
        assert_eq!(snapshot.without(pages[1].1).unwrap().active, None);
    }

    #[test]
    fn old_sessions_default_to_no_pins_and_keep_their_format() {
        let dir = Temp::new();
        let old = r#"{"clean":true,"active":0,"urls":["https://example.org/"]}"#;
        fs::write(dir.0.join(FILE), old).unwrap();
        let s = Snapshot::load(&dir.0, Startup::Continue, None)
            .unwrap()
            .unwrap();
        assert_eq!(s.pinned, 0);
        assert_eq!(serde_json::to_string(&s).unwrap(), old);
    }

    #[test]
    fn pinned_sessions_round_trip_and_forget_all_copies() {
        let dir = Temp::new();
        let pages = [
            (false, true, "https://one.example.org/"),
            (false, true, "https://two.example.org/"),
            (false, false, "https://one.example.org/"),
            (true, false, "https://three.example.org/"),
        ];
        let s = Snapshot::capture_tabs(Startup::Recover, false, pages.into_iter()).unwrap();
        assert_eq!(s.pinned, 2);
        store(&dir.0, Some(&s)).unwrap();
        assert_eq!(
            Snapshot::load(&dir.0, Startup::Recover, None).unwrap(),
            Some(s.clone())
        );
        let rest = s.without(pages[0].2).unwrap();
        assert_eq!(rest.urls, vec![pages[1].2, pages[3].2]);
        assert_eq!(rest.pinned, 1);
        assert_eq!(rest.active, Some(1));
        assert_eq!(rest.without(pages[1].2).unwrap().pinned, 0);
        let inactive = rest.without(pages[3].2).unwrap();
        assert_eq!(inactive.active, None);
        assert_eq!(inactive.pinned, 1);
    }

    #[test]
    fn pin_count_tracks_only_the_retained_prefix() {
        for (active_pinned, expected) in [(false, MAX_TABS - 1), (true, MAX_TABS)] {
            let pages = (0..=MAX_TABS).map(|i| {
                if i == MAX_TABS {
                    (true, active_pinned, "https://selected.org/")
                } else {
                    (false, true, "https://example.org/")
                }
            });
            let s = Snapshot::capture_tabs(Startup::Continue, true, pages).unwrap();
            assert_eq!(s.urls.len(), MAX_TABS);
            assert_eq!(s.active, Some(MAX_TABS - 1));
            assert_eq!(s.urls[MAX_TABS - 1], "https://selected.org/");
            assert_eq!(s.pinned, expected);
        }
        let pages = [
            (false, true, "https://one.example.org/"),
            (true, false, "https://two.example.org/"),
            (false, true, "https://three.example.org/"),
        ];
        let s = Snapshot::capture_tabs(Startup::Continue, true, pages.into_iter()).unwrap();
        assert_eq!(s.pinned, 1);
    }

    #[test]
    fn malformed_cache_never_opens_a_page() {
        let dir = Temp::new();
        for data in [
            "{",
            r#"{"clean":true,"active":0,"urls":[]}"#,
            r#"{"clean":true,"active":2,"urls":["https://example.org/"]}"#,
            r#"{"clean":true,"active":0,"pinned":2,"urls":["https://example.org/"]}"#,
            r#"{"clean":true,"active":0,"pinned":-1,"urls":["https://example.org/"]}"#,
            r#"{"clean":true,"active":0,"pinned":1,"urls":["https://example.org/login"]}"#,
            r#"{"clean":true,"active":0,"pinned":1,"urls":["https://example.org/?token=x"]}"#,
            r#"{"clean":true,"active":0,"urls":["https://example.org/","file:///a"]}"#,
            r#"{"clean":true,"active":0,"urls":["https://example.org/auth"]}"#,
            r#"{"clean":true,"active":0,"urls":["https://example.org/"],"title":"ignored"}"#,
        ] {
            fs::write(dir.0.join(FILE), data).unwrap();
            assert!(Snapshot::load(&dir.0, Startup::Continue, None).is_err());
        }
        fs::write(dir.0.join(FILE), vec![0u8; 100_000]).unwrap();
        assert!(Snapshot::load(&dir.0, Startup::Continue, None).is_err());
    }

    #[test]
    fn limit_preserves_active_and_missing_active_stays_blank() {
        let iter = (0..99).map(|i| {
            (
                i == 90,
                if i == 90 {
                    "https://selected.org/"
                } else {
                    "https://example.org/"
                },
            )
        });
        let s = Snapshot::capture(Startup::Continue, true, iter).unwrap();
        assert_eq!(s.urls.len(), MAX_TABS);
        assert_eq!(&s.urls[s.active.unwrap()], "https://selected.org/");
        let s = Snapshot::capture(
            Startup::Continue,
            true,
            [(false, "https://example.org/")].into_iter(),
        )
        .unwrap();
        assert_eq!(s.active, None);
    }

    #[test]
    #[ignore = "manual release-mode measurement of session planning without file I/O"]
    fn measure_session_checkpoint() {
        use serde_json::json;
        use std::{hint::black_box, time::Instant};
        fn rows(urls: &[String], selected: usize) -> impl Iterator<Item = (bool, bool, &str)> {
            urls.iter()
                .enumerate()
                .map(move |(i, s)| (i == selected, i < urls.len() / 8, s.as_str()))
        }
        let mut cases = Vec::new();
        for (name, count, selected) in [
            ("unchanged", 8, 7),
            ("unchanged", 64, 63),
            ("active_beyond_cap", 96, 95),
            ("pending_recovery", 64, 63),
            ("selection_changed", 64, 63),
            ("first", 1000, 0),
            ("first", 5000, 0),
            ("middle", 5000, 2499),
            ("last", 5000, 4999),
            ("omitted", 5000, 5000),
        ] {
            let urls: Vec<_> = (0..count)
                .map(|i| format!("https://docs.example.org/guide/chapter-{i}/examples.html"))
                .collect();
            let mut cached =
                Snapshot::capture_tabs(Startup::Continue, false, rows(&urls, selected)).unwrap();
            if name == "selection_changed" {
                cached.active = Some(0);
            }
            let pending = (name == "pending_recovery").then(|| cached.clone());
            let live = if pending.is_some() {
                &urls[..0]
            } else {
                &urls[..]
            };
            let run = |old: bool| {
                let pages = rows(black_box(live), black_box(selected));
                let previous = black_box(pending.as_ref());
                let cache = black_box(Some(&cached));
                if old {
                    plan_checkpoint::<false>(
                        Startup::Continue,
                        false,
                        pages,
                        previous,
                        cache,
                        false,
                    )
                } else {
                    checkpoint(Startup::Continue, false, pages, previous, cache, false)
                }
            };
            assert_eq!(run(true), run(false));
            let iterations = 1000;
            let mut samples = [Vec::new(), Vec::new()];
            for pair in 0..22 {
                for mode in [pair % 2, 1 - pair % 2] {
                    let start = Instant::now();
                    for _ in 0..iterations {
                        drop(black_box(run(mode == 0)));
                    }
                    let ns = start.elapsed().as_nanos();
                    if pair >= 2 {
                        samples[mode].push(ns);
                    }
                }
            }
            cases.push(json!({"name":name, "tabs":count, "selected":(selected < count).then_some(selected), "iterations":iterations,
                "previous":samples[0], "current":samples[1]}));
        }
        println!(
            "\nCHECKPOINT_MEASUREMENT {}",
            json!({"unit":"ns_per_batch", "warmup_pairs":2, "pairs":20, "cases":cases,
                "limit":MAX_TABS, "previous":"scan every eligible tab", "current":"stop once full and active included",
                "method":"Rust recovery planning with synthetic URLs. One eighth pinned. Alternating order. No browser launch, page work, recovery serialization or disk I/O."})
        );
    }
}
