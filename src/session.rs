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

impl Snapshot {
    #[cfg(test)]
    pub fn capture<'a>(
        mode: Startup,
        clean: bool,
        pages: impl Iterator<Item = (bool, &'a str)>,
    ) -> Option<Self> {
        Self::capture_tabs(mode, clean, pages.map(|(active, url)| (active, false, url)))
    }

    /// Callers supply only resumable pages, using the same eligibility checks
    /// for pinned and ordinary tabs. Keep the active page even beyond the cap.
    pub fn capture_tabs<'a>(
        mode: Startup,
        clean: bool,
        pages: impl Iterator<Item = (bool, bool, &'a str)>,
    ) -> Option<Self> {
        if mode == Startup::New || (clean && mode == Startup::Recover) {
            return None;
        }
        let mut active = None;
        let mut pinned: usize = 0;
        let mut urls = Vec::new();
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
        (!urls.is_empty()).then_some(Self {
            clean,
            active,
            pinned,
            urls,
        })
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
        if mode == Startup::New {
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
}
