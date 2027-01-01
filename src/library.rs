use serde::{Deserialize, Serialize};
#[cfg(test)]
use std::fs;
use std::{
    path::Path,
    time::{SystemTime, UNIX_EPOCH},
};
use url::Url;

#[derive(Clone, Default, Serialize, Deserialize, Debug)]
#[serde(default)]
pub struct Link {
    pub title: String,
    pub url: String,
    pub time: u64,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub folders: Vec<String>,
    #[serde(skip_serializing_if = "String::is_empty")]
    pub group: String,
}
impl Link {
    pub fn new(title: &str, url: &str) -> Self {
        let title = title.trim().chars().take(160).collect::<String>();
        Self {
            title: if title.is_empty() {
                url.to_owned()
            } else {
                title
            },
            url: url.into(),
            folders: vec![],
            group: String::new(),
            time: SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_secs(),
        }
    }
}

#[derive(Serialize, Deserialize)]
#[serde(default)]
pub struct Library {
    pub history: Vec<Link>,
    pub stars: Vec<Link>,
    pub pins: Vec<Link>,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub reading: Vec<crate::reading::Entry>,
    #[serde(
        default,
        deserialize_with = "crate::site_search::load",
        skip_serializing_if = "Vec::is_empty"
    )]
    pub site_search: Vec<crate::site_search::Site>,
    pub theme: String,
    #[serde(deserialize_with = "optional_setting")]
    pub engine: String,
    #[serde(
        default,
        deserialize_with = "crate::site_search::load_default",
        skip_serializing_if = "Option::is_none"
    )]
    pub default_site: Option<crate::site_search::Site>,
    pub show_bar: bool,
    pub show_pins: bool,
    #[serde(
        default,
        deserialize_with = "optional_setting",
        skip_serializing_if = "std::ops::Not::not"
    )]
    pub show_home: bool,
    #[serde(
        default,
        deserialize_with = "optional_setting",
        skip_serializing_if = "String::is_empty"
    )]
    pub home_url: String,
    pub save_passwords: bool,
    #[serde(skip_serializing_if = "std::ops::Not::not")]
    pub reduce_background_memory: bool,
    #[serde(
        default,
        deserialize_with = "optional_setting",
        skip_serializing_if = "std::ops::Not::not"
    )]
    pub pause_idle_tabs: bool,
    #[serde(default, deserialize_with = "optional_setting")]
    pub prepare_new_tabs: bool,
    #[serde(
        default,
        deserialize_with = "optional_setting",
        skip_serializing_if = "std::ops::Not::not"
    )]
    pub prepare_next_view: bool,
    #[serde(
        default,
        deserialize_with = "optional_setting",
        skip_serializing_if = "std::ops::Not::not"
    )]
    pub spare_renderer: bool,
    pub startup: crate::session::Startup,
    #[serde(skip_serializing_if = "Vec::is_empty")]
    pub startup_pages: Vec<String>,
    pub accent: String,
    pub languages: Vec<String>,
    pub locale: crate::i18n::Locale,
    pub site_zoom: std::collections::BTreeMap<String, f64>,
}
impl Default for Library {
    fn default() -> Self {
        let sites = [
            ("YouTube", "https://www.youtube.com/"),
            ("VK", "https://vk.com/"),
            ("GitHub", "https://github.com/"),
            ("Maps", "https://www.google.com/maps"),
            ("ChatGPT", "https://chatgpt.com/"),
            ("Wikipedia", "https://en.wikipedia.org/"),
        ];
        Self {
            pins: sites.iter().map(|(a, b)| Link::new(a, b)).collect(),
            stars: vec![],
            history: vec![],
            reading: vec![],
            site_search: vec![],
            theme: "system".into(),
            engine: "Google".into(),
            default_site: None,
            show_bar: false,
            show_pins: true,
            show_home: false,
            home_url: String::new(),
            save_passwords: false,
            reduce_background_memory: false,
            pause_idle_tabs: false,
            prepare_new_tabs: false,
            prepare_next_view: false,
            spare_renderer: false,
            startup: crate::session::Startup::default(),
            startup_pages: vec![],
            accent: String::new(),
            languages: vec![],
            locale: crate::i18n::Locale::default(),
            site_zoom: Default::default(),
        }
    }
}
// An incorrectly typed optional setting must not force restoration of
// the entire library from its history-free backup.
fn optional_setting<'de, D, T>(input: D) -> Result<T, D::Error>
where
    D: serde::Deserializer<'de>,
    T: serde::de::DeserializeOwned + Default,
{
    let value = serde_json::Value::deserialize(input)?;
    Ok(serde_json::from_value(value).unwrap_or_default())
}

// Validate both on save and on use. Only the explicit empty string selects
// the local new-tab page, independently of the toolbar visibility setting.
pub fn home_address(raw: &str, test_origin: Option<&str>) -> Result<String, &'static str> {
    if raw.is_empty() {
        return Ok(String::new());
    }
    crate::session::startup_pages(std::iter::once(raw), test_origin)?
        .pop()
        .ok_or(crate::session::PAGE_URL_ERROR)
}

impl Library {
    /// Stored profiles must include history, stars and pins, even when empty.
    /// Keep the more permissive Library defaults for imports and older settings.
    pub(crate) fn from_profile(text: &str) -> serde_json::Result<Self> {
        #[derive(Deserialize)]
        struct Profile {
            history: Vec<Link>,
            stars: Vec<Link>,
            pins: Vec<Link>,
            #[serde(default)]
            reading: Vec<crate::reading::Entry>,
            #[serde(default, deserialize_with = "crate::site_search::load")]
            site_search: Vec<crate::site_search::Site>,
            #[serde(flatten)]
            settings: Library,
        }
        let profile: Profile = serde_json::from_str(text)?;
        Ok(Self {
            history: profile.history,
            stars: profile.stars,
            pins: profile.pins,
            reading: profile.reading,
            site_search: profile.site_search,
            // Keep the existing live-page policy if a hand-edited profile has both.
            pause_idle_tabs: profile.settings.pause_idle_tabs
                && !profile.settings.reduce_background_memory,
            ..profile.settings
        })
    }

    pub fn set_startup(
        &mut self,
        message: &serde_json::Value,
        test_origin: Option<&str>,
    ) -> Result<(), &'static str> {
        use crate::session::{self, Startup};
        let mode: Startup = serde_json::from_value(message["value"].clone())
            .map_err(|_| "Invalid startup setting")?;
        let pages = if mode == Startup::Pages {
            let items = message["pages"]
                .as_array()
                .ok_or(session::PAGE_COUNT_ERROR)?;
            session::startup_pages(
                items.iter().map(|v| v.as_str().unwrap_or_default()),
                test_origin,
            )?
        } else {
            if message.get("pages").is_some() {
                return Err("Invalid startup setting");
            }
            vec![]
        };
        self.startup_pages = pages;
        self.startup = mode;
        Ok(())
    }

    pub fn startup_snapshot(
        &self,
        dir: &Path,
        test_origin: Option<&str>,
    ) -> std::io::Result<Option<crate::session::Snapshot>> {
        use crate::session::{self, Snapshot, Startup};
        if self.startup != Startup::Pages {
            return Snapshot::load(dir, self.startup, test_origin);
        }
        // Recheck stored settings before opening anything. Never persist a
        // custom page list as browsing history or as a recovery snapshot.
        let urls =
            session::startup_pages(self.startup_pages.iter().map(String::as_str), test_origin)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
        session::store(dir, None)?;
        Ok(Some(Snapshot {
            clean: true,
            active: Some(0),
            pinned: 0,
            urls,
        }))
    }

    // Migrate only built-in names. Preserve custom shortcut labels and all bookmarks.
    pub fn migrate_defaults(&mut self) {
        let source = crate::i18n::Locale::Ru;
        if self.engine == source.translate("Yandex") {
            self.engine = "Yandex".into()
        }
        for link in &mut self.pins {
            for (en, address) in [
                ("VK", "https://vk.com/"),
                ("Maps", "https://www.google.com/maps"),
                ("Wikipedia", "https://ru.wikipedia.org/"),
            ] {
                if link.title == source.translate(en) && link.url == address {
                    link.title = en.into();
                    if en == "Wikipedia" {
                        link.url = "https://en.wikipedia.org/".into()
                    }
                }
            }
        }
    }
    pub fn zoom(&self, address: &str) -> f64 {
        let Some(host) = host_name(address) else {
            return 1.0;
        };
        self.site_zoom
            .get(&host)
            .copied()
            .unwrap_or(1.0)
            .clamp(0.25, 5.0)
    }
    pub fn save(&self, dir: &Path) -> std::io::Result<()> {
        crate::profile::save(dir, self)
    }
    /// Only accepted visits may be sent as incremental shell updates.
    /// Keep this operation confined to history. LiveLibrary retains the
    /// serialized bytes of every other field across consecutive visits.
    pub fn visit(&mut self, link: Link) -> bool {
        if link.url.len() > 4096 || safe_url(&link.url).is_none() {
            return false;
        }
        self.history.retain(|l| l.url != link.url);
        self.history.insert(0, link);
        self.history.truncate(400);
        true
    }
}
pub fn host_name(raw: &str) -> Option<String> {
    Url::parse(raw).ok()?.host_str().map(str::to_lowercase)
}
pub fn safe_url(raw: &str) -> Option<String> {
    let u = Url::parse(raw).ok()?;
    if matches!(u.scheme(), "https" | "http")
        && u.has_host()
        && u.username().is_empty()
        && u.password().is_none()
    {
        Some(u.into())
    } else {
        None
    }
}
// Shell links already have an address. Never turn a stale or invalid link
// into a search request sent to the user's default engine.
pub fn background_url(message: &serde_json::Value, active: u64) -> Option<String> {
    let raw = message["url"].as_str()?;
    if message["id"].as_u64()? != active || raw.len() > 8192 || raw.contains(char::is_control) {
        return None;
    }
    safe_url(raw).filter(|url| url.len() <= 8192)
}

fn builtin_engine(name: &str) -> Option<(&'static str, &'static str)> {
    match name {
        "Google" => Some(("https://www.google.com/search", "q")),
        "Yandex" => Some(("https://yandex.com/search/", "text")),
        "DuckDuckGo" => Some(("https://duckduckgo.com/", "q")),
        _ => None,
    }
}

impl Library {
    pub fn set_engine(&mut self, message: &serde_json::Value) -> bool {
        let (Some(fields), Some(value)) = (message.as_object(), message["value"].as_str()) else {
            return false;
        };
        if message["cmd"] != "engine" {
            return false;
        }
        let site = if let Some(key) = value.strip_prefix('@') {
            let Some(raw) = message["template"].as_str().filter(|_| fields.len() == 3) else {
                return false;
            };
            let Some(saved) = crate::site_search::confirmed(&self.site_search, key, raw) else {
                return false;
            };
            Some(saved.clone())
        } else if fields.len() == 2 && builtin_engine(value).is_some() {
            None
        } else {
            return false;
        };
        self.engine = value.to_owned();
        self.default_site = site;
        true
    }

    pub fn resolve_input(&self, text: &str) -> Option<String> {
        let s = text.trim();
        if s.is_empty() || s.len() > 8192 || s.contains('\0') {
            return None;
        }
        let lower = s.to_ascii_lowercase();
        if lower.starts_with("https:") || lower.starts_with("http:") {
            return safe_url(s);
        }
        let host = s.split(['/', '?', '#']).next()?;
        let local = host.split(':').next() == Some("localhost")
            || host.starts_with("127.")
            || host.starts_with("[::1]");
        if !host.contains(char::is_whitespace)
            && (local || host.contains('.') || host.starts_with('['))
        {
            let proto = if local { "http" } else { "https" };
            if let Some(url) = safe_url(&format!("{proto}://{s}")) {
                return Some(url);
            }
        }
        if lower.starts_with("luma:")
            || lower.starts_with("javascript:")
            || lower.starts_with("data:")
            || lower.starts_with("file:")
            || lower.contains("://") && !s.contains(' ')
        {
            return None;
        }
        // A missing or changed shortcut must never redirect a query to another
        // destination. Direct addresses above remain usable until the user repairs it.
        if let Some(site) = &self.default_site {
            let key = self.engine.strip_prefix('@')?;
            if site.keyword != key {
                return None;
            }
            return crate::site_search::resolve_saved(&self.site_search, key, &site.template, s);
        }
        let (base, k) = builtin_engine(&self.engine)?;
        Some(Url::parse_with_params(base, [(k, s)]).ok()?.into())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn addresses() {
        let mut db = Library::default();
        assert_eq!(
            db.resolve_input(" example.org/p?x=1 ").as_deref(),
            Some("https://example.org/p?x=1")
        );
        assert_eq!(
            db.resolve_input("localhost:8080").as_deref(),
            Some("http://localhost:8080/")
        );
        assert!(db.resolve_input("münchen.de").unwrap().contains("xn--"));
        assert!(db
            .resolve_input("rust & web")
            .unwrap()
            .ends_with("q=rust+%26+web"));
        db.engine = "Yandex".into();
        assert!(db
            .resolve_input("example search")
            .unwrap()
            .starts_with("https://yandex.com/search/?text="));
    }
    #[test]
    fn unsafe_schemes() {
        let db = Library::default();
        for s in [
            "file:///c:/test",
            "javascript:alert(1)",
            "data:text/html,foo",
            "https://user:pwd@foo.com",
            "chrome://settings",
            "luma:unknown",
            " LUMA://settings?search=private text ",
            "",
        ] {
            assert_eq!(db.resolve_input(s), None)
        }
    }
    #[test]
    fn migrated_profile() {
        let sample = r##"{"show_bar":true,"show_pins":false,"accent":"#8cabe4","stars":[{"folders":["Folder"],"group":"bookmark_bar","title":"Example","url":"https://example.org/"}],"site_zoom":{"example.org":1.25}}"##;
        let db: Library = serde_json::from_str(sample).unwrap();
        assert!(db.show_bar && !db.show_pins);
        assert_eq!(db.zoom("https://example.org/hello"), 1.25);
        assert_eq!(db.zoom("https://other.example.org/"), 1.);
        let restored: Library = serde_json::from_slice(&serde_json::to_vec(&db).unwrap()).unwrap();
        assert_eq!(restored.stars[0].folders[0], "Folder");
        assert!(!restored.save_passwords);
        assert!(!restored.reduce_background_memory);
    }
    #[test]
    fn reading_is_optional_in_older_profiles_and_typed_when_present() {
        use serde_json::json;
        let mut stored = json!({"history":[],"stars":[],"pins":[]});
        let old = Library::from_profile(&stored.to_string()).unwrap();
        assert!(old.reading.is_empty());
        assert!(json!(old).get("reading").is_none());

        let page =
            json!({"url":"https://example.org/page?q=1#part","title":"Café","time":42,"read":true});
        stored["reading"] = json!([page]);
        let loaded = Library::from_profile(&stored.to_string()).unwrap();
        assert_eq!(json!(loaded.reading), stored["reading"]);
        let copy: Library = serde_json::from_slice(&serde_json::to_vec(&loaded).unwrap()).unwrap();
        assert_eq!(copy.reading, loaded.reading);
        assert!(copy.stars.is_empty() && copy.history.is_empty());

        for bad in [
            json!(null),
            json!({}),
            json!([{}]),
            json!([{"url":"https://example.org/",
            "title":"Test","time":42,"read":"yes"}]),
        ] {
            stored["reading"] = bad;
            assert!(Library::from_profile(&stored.to_string()).is_err());
        }
    }
    #[test]
    fn site_shortcuts_are_optional_and_cleaned_without_losing_other_profile_data() {
        use serde_json::json;
        let mut data = json!({"history":[{"url":"https://private.invalid/"}],"pins":[],
            "stars":[{"url":"https://saved.invalid/"}],"theme":"dark"});
        let old = Library::from_profile(&data.to_string()).unwrap();
        assert!(old.site_search.is_empty());
        assert!(json!(old).get("site_search").is_none());
        assert_eq!(old.engine, "Google");
        assert!(json!(old).get("default_site").is_none());

        let good = json!({"keyword":"wiki","template":"https://wiki.invalid/café?q=%s"});
        data["site_search"] = json!([
            {"keyword":"dup","template":"https://one.invalid/?q=%s"},
            {"keyword":"history","template":"https://unsafe.invalid/?q=%s"},
            null, good, {"keyword":"bad","template":"http://unsafe.invalid/?q=%s"},
            {"keyword":"missing"}, {"keyword":"broken","template":2},
            {"keyword":"dup","template":"https://two.invalid/?q=%s"}
        ]);
        let loaded = Library::from_profile(&data.to_string()).unwrap();
        assert_eq!(json!(loaded.site_search), json!([good]));
        assert_eq!(loaded.history[0].url, "https://private.invalid/");
        assert_eq!(loaded.stars[0].url, "https://saved.invalid/");
        assert_eq!(loaded.theme, "dark");
        let direct: Library = serde_json::from_value(data.clone()).unwrap();
        assert_eq!(direct.site_search, loaded.site_search);
        data["site_search"] = json!({"unexpected":true});
        let damaged = Library::from_profile(&data.to_string()).unwrap();
        assert!(damaged.site_search.is_empty());
        assert_eq!(damaged.stars.len(), 1);
    }

    #[test]
    fn default_shortcut_requires_explicit_selection_and_encodes_one_query_value() {
        use serde_json::json;
        let raw = "https://docs.invalid/search?lang=en&q=%s&keep=%2F";
        let mut db: Library = serde_json::from_value(json!({
            "site_search":[{"keyword":"docs","template":raw}]
        }))
        .unwrap();
        assert_eq!(
            db.resolve_input("text").as_deref(),
            Some("https://www.google.com/search?q=text")
        );
        assert!(db.set_engine(&json!({"cmd":"engine","value":"@docs","template":raw})));
        let mut db = Library::from_profile(&serde_json::to_string(&db).unwrap()).unwrap();
        assert_eq!(db.engine, "@docs");
        assert_eq!(db.default_site.as_ref(), db.site_search.first());
        let query = "C++ &lang=fr #tag %s 🦀";
        let result = db.resolve_input(query).unwrap();
        let url = Url::parse(&result).unwrap();
        assert!(result.starts_with("https://docs.invalid/search?lang=en&q="));
        assert!(result.ends_with("&keep=%2F"));
        assert_eq!(url.query_pairs().count(), 3);
        assert_eq!(url.query_pairs().nth(1).unwrap().1, query);
        for invalid in ["a\nb", "file:///secret", "https://user:pw@host.invalid"] {
            assert!(db.resolve_input(invalid).is_none());
        }
        assert!(db.set_engine(&json!({"cmd":"engine","value":"DuckDuckGo"})));
        assert!(json!(db).get("default_site").is_none());
        assert_eq!(
            db.resolve_input("text").as_deref(),
            Some("https://duckduckgo.com/?q=text")
        );
    }

    #[test]
    fn malformed_or_stale_engine_commands_do_not_change_the_selected_destination() {
        use serde_json::json;
        let raw = "https://docs.invalid/?q=%s";
        let mut db: Library = serde_json::from_value(json!({
            "site_search":[{"keyword":"docs","template":raw}]
        }))
        .unwrap();
        let select = json!({"cmd":"engine","value":"@docs","template":raw});
        assert!(db.set_engine(&select));
        for bad in [
            json!(null),
            json!({"cmd":"go","value":"Google"}),
            json!({"cmd":"engine","value":"Unknown"}),
            json!({"cmd":"engine","value":"Google","template":raw}),
            json!({"cmd":"engine","value":"@docs"}),
            json!({"cmd":"engine","value":"@DOCS","template":raw}),
            json!({"cmd":"engine","value":"@docs","template":"https://docs.invalid?q=%s"}),
            json!({"cmd":"engine","value":"@docs","template":raw,"extra":true}),
        ] {
            assert!(!db.set_engine(&bad), "{bad}");
            assert_eq!(db.engine, "@docs");
            assert_eq!(db.default_site.as_ref(), db.site_search.first());
        }
        db.site_search.push(db.site_search[0].clone());
        assert!(!db.set_engine(&select));
        assert!(db.resolve_input("private query").is_none());
    }

    #[test]
    fn damaged_defaults_block_search_until_repaired_but_keep_history_and_navigation() {
        use serde_json::json;
        let site = json!({"keyword":"docs","template":"https://docs.invalid/?q=%s"});
        let other = json!({"keyword":"docs","template":"https://changed.invalid/?q=%s"});
        let original = json!({"history":[{"title":"Keep"}],"stars":[],"pins":[],
            "engine":"@docs","default_site":site,"site_search":[site]});
        for (field, value) in [
            ("engine", json!("Google")),
            ("engine", json!("docs")),
            ("engine", json!("@other")),
            ("engine", json!(42)),
            ("default_site", json!(null)),
            ("default_site", json!({"keyword":"docs","template":false})),
            ("default_site", other.clone()),
            ("site_search", json!([])),
            ("site_search", json!([other])),
            ("site_search", json!([site, other])),
        ] {
            let mut data = original.clone();
            data[field] = value;
            let mut db = Library::from_profile(&data.to_string()).unwrap();
            assert_eq!(db.history[0].title, "Keep");
            assert!(db.resolve_input("private query").is_none(), "{data}");
            assert_eq!(
                db.resolve_input("example.org").as_deref(),
                Some("https://example.org/")
            );
            assert!(db.set_engine(&json!({"cmd":"engine","value":"Google"})));
            assert!(db.default_site.is_none());
            assert_eq!(
                db.resolve_input("text").as_deref(),
                Some("https://www.google.com/search?q=text")
            );
        }
    }

    #[test]
    fn home_defaults_are_optional_and_damaged_fields_do_not_discard_history() {
        use serde_json::json;
        let mut data = json!({"history":[{"url":"https://example.org/"}],"stars":[],"pins":[]});
        let old = Library::from_profile(&data.to_string()).unwrap();
        assert!(!old.show_home && old.home_url.is_empty());
        let saved = json!(old);
        assert!(saved.get("show_home").is_none() && saved.get("home_url").is_none());

        data["show_home"] = json!("false");
        data["home_url"] = json!("https://work.example/");
        let db = Library::from_profile(&data.to_string()).unwrap();
        assert!(!db.show_home);
        assert_eq!(db.home_url, "https://work.example/");
        data["show_home"] = json!(true);
        data["home_url"] = json!({"url":"https://other.example/"});
        let db = Library::from_profile(&data.to_string()).unwrap();
        assert!(db.show_home && db.home_url.is_empty());
        assert_eq!(db.history[0].url, "https://example.org/");
    }

    #[test]
    fn home_addresses_follow_startup_rules_and_only_allow_the_isolated_test_origin() {
        assert_eq!(home_address("", None).as_deref(), Ok(""));
        assert_eq!(
            home_address(" https://WORK.example ", None).as_deref(),
            Ok("https://work.example/")
        );
        for raw in [
            " ",
            "test.example",
            "http://test.example/",
            "javascript:alert(1)",
            "https://@example.org/",
            "https://example.org/?query",
            "https://example.org/#",
            "https://office.local/",
            "https://example.org/signin",
            "https://127.0.0.1/",
        ] {
            assert_eq!(home_address(raw, None), Err(crate::session::PAGE_URL_ERROR));
        }
        let origin = "http://127.0.0.1:1234/";
        assert!(home_address(origin, None).is_err());
        assert_eq!(home_address(origin, Some(origin)).as_deref(), Ok(origin));
        assert!(home_address("http://127.0.0.1:1235/", Some(origin)).is_err());
        assert!(home_address("http://127.0.0.1:1234/?private", Some(origin)).is_err());
    }

    #[test]
    fn background_links_require_an_explicit_source_and_an_http_address() {
        use serde_json::json;
        let link = |s: &str| background_url(&json!({"id":3,"url":s}), 3);
        assert_eq!(
            link("https://example.org").as_deref(),
            Some("https://example.org/")
        );
        assert!(link("http://localhost:8000/page").is_some());
        for url in [
            "example.org",
            "two words",
            "file:///x",
            "javascript:alert(1)",
            "https://user:secret@example.org/",
            "https://exam\nple.org/",
            &format!("https://example.org/{}", "a".repeat(8192)),
            &format!("https://example.org/{}", " ".repeat(3000) + "a"),
        ] {
            assert!(link(url).is_none());
        }
        for id in [json!(2), json!("3"), json!(null)] {
            assert!(background_url(&json!({"id":id,"url":"https://example.org"}), 3).is_none());
        }
        assert!(background_url(&json!({"url":"https://example.org"}), 3).is_none());
    }

    #[test]
    fn new_tab_preparation_requires_an_explicit_boolean_opt_in() {
        use serde_json::json;
        let mut data = json!({"history":[{"title":"Keep"}],"stars":[],"pins":[]});
        let old = Library::from_profile(&data.to_string()).unwrap();
        assert!(!old.prepare_new_tabs);
        assert_eq!(json!(old)["prepare_new_tabs"], false);
        for value in [
            json!("true"),
            json!(1),
            json!(null),
            json!(false),
            json!(true),
        ] {
            data["prepare_new_tabs"] = value;
            let db = Library::from_profile(&data.to_string()).unwrap();
            assert_eq!(db.prepare_new_tabs, data["prepare_new_tabs"] == true);
            assert_eq!(db.history[0].title, "Keep");
            assert!(!db.reduce_background_memory);
        }
    }

    #[test]
    fn next_view_is_opt_in_and_independent_of_typing_preparation() {
        use serde_json::json;
        let mut data = json!({"history":[{"title":"Keep"}],"stars":[],"pins":[]});
        let old = Library::from_profile(&data.to_string()).unwrap();
        assert!(!old.prepare_next_view);
        assert!(!old.spare_renderer);
        assert!(json!(old).get("spare_renderer").is_none());
        assert!(json!(old).get("prepare_next_view").is_none());
        for typing in [false, true] {
            data["prepare_new_tabs"] = json!(typing);
            for value in [
                json!(null),
                json!(1),
                json!("true"),
                json!([]),
                json!({}),
                json!(false),
                json!(true),
            ] {
                let enabled = value == true;
                data["spare_renderer"] = value.clone();
                data["prepare_next_view"] = value;
                let db = Library::from_profile(&data.to_string()).unwrap();
                assert_eq!(db.history[0].title, "Keep");
                assert_eq!(db.spare_renderer, enabled);
                assert_eq!(db.prepare_next_view, enabled);
                let saved = serde_json::to_string(&db).unwrap();
                let restored = Library::from_profile(&saved).unwrap();
                assert_eq!(restored.spare_renderer, enabled);
                assert_eq!(restored.prepare_next_view, enabled);
                assert_eq!(restored.prepare_new_tabs, typing);
            }
        }
    }

    #[test]
    fn idle_pause_needs_an_explicit_boolean_and_preserves_old_profiles() {
        use serde_json::json;
        let mut data = json!({"history":[{"title":"Keep"}],"stars":[],"pins":[]});
        let old = Library::from_profile(&data.to_string()).unwrap();
        assert!(!old.pause_idle_tabs);
        assert!(json!(old).get("pause_idle_tabs").is_none());
        for value in [
            json!("true"),
            json!(1),
            json!(null),
            json!(false),
            json!(true),
        ] {
            data["pause_idle_tabs"] = value;
            let db = Library::from_profile(&data.to_string()).unwrap();
            assert_eq!(db.pause_idle_tabs, data["pause_idle_tabs"] == true);
            assert_eq!(db.history[0].title, "Keep");
            assert!(!db.reduce_background_memory && !db.prepare_new_tabs);
        }
        data["reduce_background_memory"] = json!(true);
        data["pause_idle_tabs"] = json!(true);
        let conflicting = Library::from_profile(&data.to_string()).unwrap();
        assert!(conflicting.reduce_background_memory && !conflicting.pause_idle_tabs);
    }

    #[test]
    fn background_memory_setting_is_opt_in_and_persists() {
        let mut db = Library::default();
        let encode = |db: &Library| serde_json::to_string(db).unwrap();
        let original = encode(&db);
        assert!(!original.contains("reduce_background_memory"));
        db.reduce_background_memory = true;
        let mut restored = Library::from_profile(&encode(&db)).unwrap();
        assert!(restored.reduce_background_memory);
        restored.reduce_background_memory = false;
        assert_eq!(encode(&restored), original);
    }

    #[test]
    fn import_roundtrip() {
        let Some(path) = std::env::var_os("LUMA_CHECK_LIBRARY") else {
            return;
        };
        let db: Library =
            serde_json::from_slice(&fs::read(path).unwrap()).expect("incompatible profile");
        assert!(!db.stars.is_empty());
        assert!(db
            .stars
            .iter()
            .all(|v| safe_url(&v.url).is_some() && !v.title.is_empty()));
        assert!(db.site_zoom.values().all(|z| (0.25..=5.).contains(z)));
        let again: Library = serde_json::from_slice(&serde_json::to_vec(&db).unwrap()).unwrap();
        assert!(serde_json::to_vec(&db).unwrap() == serde_json::to_vec(&again).unwrap());
        println!(
            "Verified {} bookmarks and {} site scales.",
            db.stars.len(),
            db.site_zoom.len()
        );
    }
    #[test]
    fn bounded_history() {
        let mut db = Library::default();
        for i in 0..420 {
            assert!(db.visit(Link::new("Test", &format!("https://example.org/{i}"))));
        }
        db.visit(Link::new("New title", "https://example.org/400"));
        assert_eq!(db.history.len(), 400);
        assert_eq!(db.history[0].title, "New title");
        assert!(!db.visit(Link::new("Rejected", "file:///private")));
        assert!(!db.visit(Link::new(
            "Long",
            &format!("https://example.org/{}", "a".repeat(4096))
        )));
        assert_eq!(db.history.len(), 400);
        assert_eq!(db.history[0].title, "New title");
    }
}
