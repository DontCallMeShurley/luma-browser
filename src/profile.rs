//! Personal library storage. No page data or login material belongs in the recovery copy.
use crate::library::Library;
use std::{
    fs::{self, File, OpenOptions},
    io::{self, BufRead, BufReader, Write},
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

const PRIMARY: &str = "library.json";
const BACKUP: &str = "library.recovery.json";
const HISTORY_PREFIX: &[u8] = br#"{"history":"#;
const EMPTY_HISTORY: &[u8] = br#"{"history":[]"#;
const CACHE_BYTES: std::ops::RangeInclusive<usize> = 64 * 1024..=1024 * 1024;

pub struct Opened {
    pub library: Library,
    pub recovered: bool,
    pub recovery_ready: bool,
}

/// Keep this handle alive while the application owns the profile. A Windows
/// kernel lock, unlike a marker file, cannot be left locked after a crash.
pub fn acquire(dir: &Path) -> io::Result<Option<File>> {
    let file = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .open(dir.join("profile.lock"))?;
    match file.try_lock() {
        Ok(()) => Ok(Some(file)),
        Err(fs::TryLockError::WouldBlock) => Ok(None),
        Err(fs::TryLockError::Error(err)) => Err(err),
    }
}

fn temporary(dir: &Path, ext: &str) -> PathBuf {
    let ticks = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_nanos();
    dir.join(format!("library-{}-{ticks}.{ext}", std::process::id()))
}

pub(crate) fn atomic_write(path: &Path, bytes: &[u8]) -> io::Result<()> {
    atomic_write_parts(path, &[bytes])
}

fn atomic_write_parts(path: &Path, parts: &[&[u8]]) -> io::Result<()> {
    let dir = path
        .parent()
        .ok_or_else(|| io::Error::other("Profile path unavailable"))?;
    let tmp = temporary(dir, "tmp");
    let mut file = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
    let result = parts
        .iter()
        .try_for_each(|bytes| file.write_all(bytes))
        .and_then(|_| file.sync_all());
    drop(file);
    let result = result.and_then(|_| fs::rename(&tmp, path));
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result
}

fn load(path: &Path) -> io::Result<Library> {
    decode(&fs::read(path)?)
}

fn decode(bytes: &[u8]) -> io::Result<Library> {
    let clean = bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(bytes);
    // Serde may skip unknown fields without decoding their string contents.
    let text =
        std::str::from_utf8(clean).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))?;
    let mut library = Library::from_profile(text)?;
    library.migrate_defaults();
    Ok(library)
}

// Only examine bytes just serialized from Library. Let serde find the end of
// history, including nested arrays and escaped strings in page titles.
fn recovery_tail(primary: &[u8]) -> Option<&[u8]> {
    let fields = primary.strip_prefix(HISTORY_PREFIX)?;
    if !fields.starts_with(b"[") {
        return None;
    }
    let mut stream =
        serde_json::Deserializer::from_slice(fields).into_iter::<serde::de::IgnoredAny>();
    stream.next()?.ok()?;
    let (history, tail) = fields.split_at_checked(stream.byte_offset())?;
    (history.ends_with(b"]") && tail.starts_with(br#","stars":["#) && tail.ends_with(b"}"))
        .then_some(tail)
}

fn structured_backup(library: &Library) -> io::Result<Vec<u8>> {
    let mut data = serde_json::to_value(library)?;
    data["history"] = serde_json::json!([]);
    Ok(serde_json::to_vec(&data)?)
}

fn snapshot(dir: &Path, library: &Library, primary: &[u8]) -> io::Result<()> {
    snapshot_from_tail(dir, library, recovery_tail(primary))
}

// Compare the actual file through EOF, even after a same-size replacement.
// A damaged oversized backup must not determine the size of our allocation.
pub(crate) const VERIFY_BUFFER: usize = 64 * 1024;

fn matches_parts(path: &Path, parts: &[&[u8]]) -> io::Result<bool> {
    let expected = parts.iter().map(|part| part.len()).sum::<usize>();
    let mut reader = BufReader::with_capacity(expected.clamp(1, VERIFY_BUFFER), File::open(path)?);
    for &part in parts {
        let mut rest = part;
        while !rest.is_empty() {
            let chunk = reader.fill_buf()?;
            let count = chunk.len().min(rest.len());
            if count == 0 || chunk[..count] != rest[..count] {
                return Ok(false);
            }
            reader.consume(count);
            rest = &rest[count..];
        }
    }
    Ok(reader.fill_buf()?.is_empty())
}

fn snapshot_from_tail(dir: &Path, library: &Library, tail: Option<&[u8]>) -> io::Result<()> {
    let path = dir.join(BACKUP);
    if let Some(tail) = tail {
        let parts = [EMPTY_HISTORY, tail];
        if matches_parts(&path, &parts).unwrap_or(false) {
            return Ok(());
        }
        return atomic_write_parts(&path, &parts);
    }
    // A future schema or serializer may put history elsewhere.
    let bytes = structured_backup(library)?;
    if matches_parts(&path, &[&bytes]).unwrap_or(false) {
        return Ok(());
    }
    atomic_write(&path, &bytes)
}

pub fn open(dir: &Path) -> io::Result<Opened> {
    let (mut loaded, backup) = open_for_startup(dir)?;
    backup.finish(dir, &mut loaded);
    Ok(loaded)
}

/// Finish on the same locked profile before using recovery_ready or changing
/// the library. Only a successfully decoded primary needs a backup check.
#[must_use]
pub struct StartupBackup {
    pending: bool,
}

impl StartupBackup {
    pub fn finish(self, dir: &Path, loaded: &mut Opened) {
        if self.pending {
            let library = &loaded.library;
            loaded.recovery_ready = serde_json::to_vec(library)
                .is_ok_and(|bytes| snapshot(dir, library, &bytes).is_ok());
        }
    }
}

pub fn open_for_startup(dir: &Path) -> io::Result<(Opened, StartupBackup)> {
    let path = dir.join(PRIMARY);
    let backup = dir.join(BACKUP);
    let loaded = match load(&path) {
        Ok(library) => Opened {
            library,
            recovered: false,
            recovery_ready: false,
        },
        Err(e) if e.kind() == io::ErrorKind::NotFound && !backup.try_exists()? => Opened {
            library: Library::default(),
            recovered: false,
            recovery_ready: true,
        },
        Err(e)
            if matches!(
                e.kind(),
                io::ErrorKind::NotFound | io::ErrorKind::InvalidData | io::ErrorKind::UnexpectedEof
            ) =>
        {
            let library=load(&backup).map_err(|_|io::Error::new(io::ErrorKind::InvalidData,
                "The library.json file is damaged and no backup is available. The original profile is unchanged."))?;
            if e.kind() != io::ErrorKind::NotFound {
                // Keep the original file until the user can recover any history.
                let original = fs::read(&path)?;
                atomic_write(&temporary(dir, "damaged"), &original)?;
            }
            atomic_write(&path, &serde_json::to_vec(&library)?)?;
            Opened {
                library,
                recovered: true,
                recovery_ready: true,
            }
        }
        Err(e) => return Err(e),
    };
    let check = StartupBackup {
        pending: !loaded.recovery_ready,
    };
    Ok((loaded, check))
}

fn write_primary(dir: &Path, library: &Library) -> io::Result<Vec<u8>> {
    let bytes = serde_json::to_vec(library)?;
    atomic_write(&dir.join(PRIMARY), &bytes)?;
    Ok(bytes)
}

pub fn save(dir: &Path, library: &Library) -> io::Result<()> {
    let primary = write_primary(dir, library)?;
    snapshot(dir, library, &primary)
}

/// Only successful visit saves may retain serialized settings and bookmarks.
/// The cache belongs to this library and never contains history or disk input.
pub struct LiveLibrary {
    inner: Library,
    tail: Option<Box<[u8]>>,
    pending_visit: bool,
}

impl From<Library> for LiveLibrary {
    fn from(inner: Library) -> Self {
        Self {
            inner,
            tail: None,
            pending_visit: false,
        }
    }
}

impl std::ops::Deref for LiveLibrary {
    type Target = Library;

    fn deref(&self) -> &Library {
        &self.inner
    }
}

impl std::ops::DerefMut for LiveLibrary {
    fn deref_mut(&mut self) -> &mut Library {
        // Invalidate before exposing any field, including edits that may
        // fail or never cause a new library revision in the shell.
        self.tail = None;
        self.pending_visit = false;
        &mut self.inner
    }
}

impl LiveLibrary {
    pub fn visit(&mut self, link: crate::library::Link) -> bool {
        self.pending_visit = self.inner.visit(link);
        self.pending_visit
    }

    // Reference for the paired benchmark. Its fixture pre-seeds the exact
    // recovery copy, so a mismatch indicates a broken workload.
    #[cfg(test)]
    pub(crate) fn save_contiguous_fixture(&mut self, dir: &Path) -> io::Result<()> {
        assert!(std::mem::take(&mut self.pending_visit));
        fn verify(dir: &Path, expected: &[u8]) -> io::Result<()> {
            let bytes = fs::read(dir.join(BACKUP))?;
            if bytes.strip_prefix(EMPTY_HISTORY) != Some(expected) {
                return Err(io::Error::other("Unexpected recovery copy"));
            }
            Ok(())
        }
        if let Some(tail) = self.tail.take() {
            let mut primary = HISTORY_PREFIX.to_vec();
            serde_json::to_writer(&mut primary, &self.inner.history)?;
            primary.extend_from_slice(&tail);
            atomic_write(&dir.join(PRIMARY), &primary)?;
            verify(dir, &tail)?;
            self.tail = Some(tail);
        } else {
            let primary = write_primary(dir, &self.inner)?;
            let tail = recovery_tail(&primary).expect("Expected a serialized fixture");
            verify(dir, tail)?;
            if CACHE_BYTES.contains(&tail.len()) {
                self.tail = Some(tail.into());
            }
        }
        Ok(())
    }

    pub fn save_visit(&mut self, dir: &Path) -> io::Result<()> {
        if !std::mem::take(&mut self.pending_visit) {
            return save(dir, &self.inner);
        }
        if let Some(tail) = self.tail.take() {
            // Write history and cached settings to the same temporary file.
            // Release the history buffer before checking the recovery copy.
            let mut history = HISTORY_PREFIX.to_vec();
            serde_json::to_writer(&mut history, &self.inner.history)?;
            atomic_write_parts(&dir.join(PRIMARY), &[&history, &tail])?;
            drop(history);
            snapshot_from_tail(dir, &self.inner, Some(&tail))?;
            self.tail = Some(tail);
        } else {
            let primary = write_primary(dir, &self.inner)?;
            let tail = recovery_tail(&primary);
            snapshot_from_tail(dir, &self.inner, tail)?;
            self.tail = tail
                .filter(|bytes| CACHE_BYTES.contains(&bytes.len()))
                .map(Box::from);
        }
        Ok(())
    }
}

/// Roll back only if the primary failed. A stale recovery copy is reported
/// separately so the UI can still reflect the setting that will take effect.
pub fn save_startup(
    dir: &Path,
    library: &mut Library,
    message: &serde_json::Value,
    test_origin: Option<&str>,
) -> Result<bool, &'static str> {
    let prior = (library.startup, library.startup_pages.clone());
    library.set_startup(message, test_origin)?;
    let Ok(bytes) = write_primary(dir, library) else {
        (library.startup, library.startup_pages) = prior;
        return Err("Could not save startup pages.");
    };
    Ok(snapshot(dir, library, &bytes).is_ok())
}

pub fn save_home(
    dir: &Path,
    library: &mut Library,
    message: &serde_json::Value,
    test_origin: Option<&str>,
) -> Result<bool, &'static str> {
    const WRITE_ERROR: &str = "Could not save Home settings.";
    let enabled = message["enabled"].as_bool().ok_or(WRITE_ERROR)?;
    let raw = message["url"]
        .as_str()
        .ok_or(crate::session::PAGE_URL_ERROR)?;
    let address = crate::library::home_address(raw, test_origin)?;
    let prior = (
        library.show_home,
        std::mem::replace(&mut library.home_url, address),
    );
    library.show_home = enabled;
    let Ok(bytes) = write_primary(dir, library) else {
        (library.show_home, library.home_url) = prior;
        return Err(WRITE_ERROR);
    };
    Ok(snapshot(dir, library, &bytes).is_ok())
}

pub fn save_engine(
    dir: &Path,
    library: &mut Library,
    message: &serde_json::Value,
) -> Result<bool, &'static str> {
    let prior = (library.engine.clone(), library.default_site.clone());
    if !library.set_engine(message) {
        return Err("Check the search shortcut and try again.");
    }
    let Ok(bytes) = write_primary(dir, library) else {
        (library.engine, library.default_site) = prior;
        return Err("Could not save the profile or update its backup");
    };
    Ok(snapshot(dir, library, &bytes).is_ok())
}

pub fn save_site_search(
    dir: &Path,
    library: &mut Library,
    message: &serde_json::Value,
) -> Result<bool, &'static str> {
    let sites = crate::site_search::replacement(&library.site_search, message)?;
    // A shortcut edit must never redirect ordinary searches. Require an
    // explicit change of default before deleting or modifying its template.
    if let Some(key) = library.engine.strip_prefix('@') {
        let prior = library.site_search.iter().find(|site| site.keyword == key);
        let next = sites.iter().find(|site| site.keyword == key);
        if prior != next {
            return Err("Choose another default search engine first.");
        }
    }
    let prior = std::mem::replace(&mut library.site_search, sites);
    let Ok(bytes) = write_primary(dir, library) else {
        library.site_search = prior;
        return Err("Could not save search shortcuts. Check the profile folder.");
    };
    Ok(snapshot(dir, library, &bytes).is_ok())
}

pub struct RemovedHistory {
    // A malformed or imported history can include a URL more than once.
    // Retain recovery entries if another row still references the same URL.
    pub forgotten: std::collections::HashSet<String>,
    pub backup_ok: bool,
}

pub fn remove_matches(
    dir: &Path,
    library: &mut Library,
    revision: u64,
    msg: &serde_json::Value,
) -> Result<RemovedHistory, &'static str> {
    const STALE: &str = "History changed. Review the matches and try again.";
    if revision == 0 || msg["historyRevision"].as_u64() != Some(revision) {
        return Err(STALE);
    }
    let rows = msg["indices"].as_array().ok_or(STALE)?;
    if rows.is_empty() || rows.len() > library.history.len().min(400) {
        return Err(STALE);
    }
    let mut marked = vec![false; library.history.len()];
    let mut previous = None;
    for index in rows {
        let i = index
            .as_u64()
            .and_then(|n| usize::try_from(n).ok())
            .ok_or(STALE)?;
        if i >= marked.len() || previous.is_some_and(|p| p >= i) {
            return Err(STALE);
        }
        marked[i] = true;
        previous = Some(i);
    }
    let mut forgotten = std::collections::HashSet::new();
    let mut remaining = Vec::with_capacity(library.history.len() - rows.len());
    for (entry, remove) in library.history.iter().zip(marked) {
        if remove {
            forgotten.insert(entry.url.clone());
        } else {
            remaining.push(entry.clone());
        }
    }
    for entry in &remaining {
        forgotten.remove(&entry.url);
    }
    let old = std::mem::replace(&mut library.history, remaining);
    let Ok(primary) = write_primary(dir, library) else {
        library.history = old;
        return Err("Could not save history. Check the profile folder.");
    };
    Ok(RemovedHistory {
        forgotten,
        backup_ok: snapshot(dir, library, &primary).is_ok(),
    })
}

/// Keep the original in memory until the new list has reached the primary file.
pub fn change_reading(
    dir: &Path,
    library: &mut Library,
    revision: u64,
    message: &serde_json::Value,
    active: Option<crate::library::Link>,
) -> Result<bool, &'static str> {
    let mut edited = library.reading.clone();
    crate::reading::apply(&mut edited, revision, message, active)?;
    std::mem::swap(&mut library.reading, &mut edited);
    let Ok(primary) = write_primary(dir, library) else {
        library.reading = edited;
        return Err("Could not save the reading list. Check the profile folder.");
    };
    Ok(snapshot(dir, library, &primary).is_ok())
}

// If the primary file fails, keep both the previous library and the editor.
// If only the backup fails, the edit is committed. Never ask to add it twice.
pub fn change_bookmarks<'a>(
    dir: &Path,
    library: &mut Library,
    revision: u64,
    msg: &serde_json::Value,
    tabs: impl IntoIterator<Item = crate::tab_state::Summary<'a>>,
) -> Result<(usize, bool), &'static str> {
    let mut edited = library.stars.clone();
    let count = crate::bookmarks::apply(&mut edited, revision, msg, tabs)?;
    std::mem::swap(&mut library.stars, &mut edited);
    let Ok(primary) = write_primary(dir, library) else {
        library.stars = edited;
        return Err("Could not save bookmarks. Check the profile folder.");
    };
    Ok((count, snapshot(dir, library, &primary).is_ok()))
}

// Imported entries only append. Roll back the suffix on a failed primary
// write without cloning the user's existing bookmark tree for every import.
pub fn append_bookmarks(
    dir: &Path,
    library: &mut Library,
    links: Vec<crate::library::Link>,
) -> Result<bool, &'static str> {
    let old_len = library.stars.len();
    library.stars.extend(links);
    let Ok(primary) = write_primary(dir, library) else {
        library.stars.truncate(old_len);
        return Err("Could not save bookmarks. Check the profile folder.");
    };
    Ok(snapshot(dir, library, &primary).is_ok())
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use crate::library::Link;
    use serde_json::json;

    #[test]
    fn startup_pages_are_canonical_ordered_and_separate_from_recovery() {
        use crate::session::{Snapshot, Startup};
        let dir = Temp::new();
        let mut db = Library::default();
        let sites =
            json!({"value":"pages", "pages":["https://ONE.example"," https://two.example/blog "]});
        assert_eq!(save_startup(&dir.0, &mut db, &sites, None), Ok(true));
        let restored = open(&dir.0).unwrap().library;
        assert_eq!(restored.startup, Startup::Pages);
        let temp = Snapshot {
            clean: false,
            pinned: 1,
            active: Some(0),
            urls: vec!["https://prior.example/".into()],
        };
        crate::session::store(&dir.0, Some(&temp)).unwrap();
        let pages = restored.startup_snapshot(&dir.0, None).unwrap().unwrap();
        assert_eq!(
            pages.urls,
            ["https://one.example/", "https://two.example/blog"]
        );
        assert_eq!(
            (pages.clean, pages.active, pages.pinned),
            (true, Some(0), 0)
        );
        assert!(Snapshot::load(&dir.0, Startup::Continue, None)
            .unwrap()
            .is_none());
        assert!(restored.history.is_empty());
        for entry in [
            json!([]),
            json!(["https://one.example/", "https://ONE.example"]),
            json!([5]),
            json!(["https://two.example/", "http://one.example/"]),
            json!(["https://login.example/"]),
            json!(["https://u:p@one.example/"]),
            json!(["https://@one.example/"]),
            json!(["https:///one.example/"]),
            json!(["https://one.example/?s=token"]),
            json!(["https://one.example/#section"]),
            json!(["https://127.0.0.1/"]),
            json!(["https://example.org/signin"]),
            json!(["https://example.org/a\\b"]),
            json!((0..17)
                .map(|i| format!("https://one.example/{i}"))
                .collect::<Vec<_>>()),
        ] {
            assert!(
                save_startup(
                    &dir.0,
                    &mut db,
                    &json!({"value":"pages","pages":entry}),
                    None
                )
                .is_err(),
                "{entry:?}"
            );
            assert_eq!(db.startup_pages, pages.urls);
        }
        assert_eq!(open(&dir.0).unwrap().library.startup_pages, pages.urls);
        db.startup_pages.push("https://one.example/?unsafe".into());
        assert!(db.startup_snapshot(&dir.0, None).is_err());
        assert_eq!(
            save_startup(&dir.0, &mut db, &json!({"value":"new"}), None),
            Ok(true)
        );
        assert!(open(&dir.0).unwrap().library.startup_pages.is_empty());
        for file in [PRIMARY, BACKUP] {
            assert!(!fs::read_to_string(dir.0.join(file))
                .unwrap()
                .contains("one.example"));
        }
    }

    #[test]
    fn startup_settings_roll_back_only_before_primary_commit() {
        use crate::session::Startup;
        let dir = Temp::new();
        let mut db = Library::default();
        let sites = json!({"value":"pages","pages":["https://work.example/"]});
        let primary = dir.0.join(PRIMARY);
        fs::create_dir(&primary).unwrap();
        assert!(save_startup(&dir.0, &mut db, &sites, None).is_err());
        assert_eq!(db.startup, Startup::New);
        assert!(db.startup_pages.is_empty());
        fs::remove_dir(&primary).unwrap();
        fs::create_dir(dir.0.join(BACKUP)).unwrap();
        assert_eq!(save_startup(&dir.0, &mut db, &sites, None), Ok(false));
        assert_eq!(db.startup, Startup::Pages);
        assert_eq!(
            Library::from_profile(&fs::read_to_string(primary).unwrap())
                .unwrap()
                .startup_pages,
            ["https://work.example/"]
        );
    }

    #[test]
    fn home_changes_are_atomic_and_independent_of_startup_and_visit_saves() {
        let tmp = Temp::new();
        let mut db = visit_library();
        let startup = json!({"value":"pages","pages":["https://launch.example/"]});
        save_startup(&tmp.0, &mut db, &startup, None).unwrap();
        check_visit(
            &tmp.0,
            &mut db,
            Link::new("Private", "https://history.example/"),
        );
        let edit = json!({"enabled":true,"url":"https://WORK.example"});
        assert_eq!(save_home(&tmp.0, &mut db, &edit, None), Ok(true));
        assert!(db.show_home && db.tail.is_none());
        assert_eq!(db.home_url, "https://work.example/");
        assert_recovery(&tmp.0, &db);

        let primary = tmp.0.join(PRIMARY);
        let before = fs::read(&primary).unwrap();
        for bad in [
            json!({"enabled":false}),
            json!({"enabled":false,"url":null}),
            json!({"url":""}),
            json!({"enabled":"true","url":""}),
            json!({"enabled":false,"url":"https://login.example/"}),
        ] {
            assert!(save_home(&tmp.0, &mut db, &bad, None).is_err());
        }
        let hide = json!({"enabled":false,"url":db.home_url});
        assert!(save_home(&primary, &mut db, &json!({"enabled":false,"url":""}), None).is_err());
        assert_eq!(fs::read(&primary).unwrap(), before);
        assert!(db.show_home);
        assert_eq!(db.home_url, "https://work.example/");

        let backup = tmp.0.join(BACKUP);
        fs::remove_file(&backup).unwrap();
        fs::create_dir(&backup).unwrap();
        assert_eq!(save_home(&tmp.0, &mut db, &hide, None), Ok(false));
        fs::remove_dir(&backup).unwrap();
        let stored = load(&primary).unwrap();
        assert!(!stored.show_home && !db.show_home);
        assert_eq!(stored.home_url, "https://work.example/");
        assert_eq!(stored.startup, crate::session::Startup::Pages);
        assert_eq!(stored.startup_pages, ["https://launch.example/"]);
        assert_eq!(stored.history.len(), 1);
        check_visit(&tmp.0, &mut db, Link::new("Next", "https://next.example/"));
        assert_recovery(&tmp.0, &db);
        assert_eq!(load(&backup).unwrap().home_url, stored.home_url);
        let clear = json!({"enabled":true,"url":""});
        assert_eq!(save_home(&tmp.0, &mut db, &clear, None), Ok(true));
        for file in [primary, backup] {
            let stored = load(&file).unwrap();
            assert!(stored.show_home && stored.home_url.is_empty());
        }
    }

    #[test]
    fn default_engine_changes_are_explicit_atomic_and_recoverable() {
        let dir = Temp::new();
        let mut db = LiveLibrary::from(Library::default());
        let primary = dir.0.join(PRIMARY);
        let backup = dir.0.join(BACKUP);
        let url = "https://books.invalid/search?q=%s";
        let site = json!({"keyword":"books","template":url});
        let other = json!({"keyword":"other","template":"https://other.invalid/?q=%s"});
        let add = json!({"cmd":"saveSiteSearch","previous":[],"sites":[site]});
        let choose = json!({"cmd":"engine","value":"@books","template":url});
        let clear = json!({"cmd":"engine","value":"DuckDuckGo"});
        let remove = json!({"cmd":"saveSiteSearch","previous":[site],"sites":[]});
        assert_eq!(save_site_search(&dir.0, &mut db, &add), Ok(true));
        let before = fs::read(&primary).unwrap();
        let mut stale = choose.clone();
        stale["template"] = json!("https://other.invalid/?q=%s");
        assert!(save_engine(&dir.0, &mut db, &stale).is_err());
        assert!(save_engine(&primary, &mut db, &choose).is_err());
        assert_eq!(db.engine, "Google");
        assert!(db.default_site.is_none());
        assert_eq!(fs::read(&primary).unwrap(), before);
        assert_eq!(save_engine(&dir.0, &mut db, &choose), Ok(true));
        check_visit(
            &dir.0,
            &mut db,
            Link::new("Local", "https://visit.invalid/"),
        );
        let selected = fs::read(&primary).unwrap();
        let mut retarget = remove.clone();
        retarget["sites"] = json!([{"keyword":"books","template":other["template"]}]);
        assert!(save_site_search(&dir.0, &mut db, &remove).is_err());
        assert!(save_site_search(&dir.0, &mut db, &retarget).is_err());
        assert!(save_engine(&primary, &mut db, &clear).is_err());
        assert_eq!(db.engine, "@books");
        assert_eq!(json!(db.default_site), site);
        assert_eq!(fs::read(&primary).unwrap(), selected);
        let update = json!({"cmd":"saveSiteSearch","previous":[site],"sites":[other,site]});
        assert_eq!(save_site_search(&dir.0, &mut db, &update), Ok(true));
        for file in [&primary, &backup] {
            let saved = load(file).unwrap();
            assert_eq!(saved.engine, "@books");
            assert_eq!(json!(saved.default_site), site);
            assert_eq!(
                saved.resolve_input("rust").as_deref(),
                Some("https://books.invalid/search?q=rust")
            );
        }
        fs::remove_file(&backup).unwrap();
        fs::create_dir(&backup).unwrap();
        assert_eq!(save_engine(&dir.0, &mut db, &clear), Ok(false));
        assert!(db.default_site.is_none());
        assert_eq!(load(&primary).unwrap().engine, "DuckDuckGo");
        fs::remove_dir(&backup).unwrap();
        let drop_all = json!({"cmd":"saveSiteSearch","previous":[other,site],"sites":[]});
        assert_eq!(save_site_search(&dir.0, &mut db, &drop_all), Ok(true));
        assert_recovery(&dir.0, &db);
    }

    #[test]
    fn search_shortcuts_commit_atomically_and_survive_history_free_recovery() {
        let dir = Temp::new();
        let mut db = LiveLibrary::from(Library::default());
        let primary = dir.0.join(PRIMARY);
        let backup = dir.0.join(BACKUP);
        let first = json!({"keyword":"books","template":"https://library.invalid/search?q=%s"});
        let second = json!({"keyword":"shop","template":"https://store.invalid/?item=%s"});
        let add = json!({"cmd":"saveSiteSearch","previous":[],"sites":[first]});
        check_visit(
            &dir.0,
            &mut db,
            Link::new("Private", "https://history.invalid/"),
        );
        assert_eq!(save_site_search(&dir.0, &mut db, &add), Ok(true));
        assert_eq!(
            json!(open(&dir.0).unwrap().library.site_search),
            json!([first])
        );
        assert_recovery(&dir.0, &db);
        let edit = json!({"cmd":"saveSiteSearch","previous":[first],"sites":[second]});
        let before = fs::read(&primary).unwrap();
        assert!(save_site_search(&dir.0, &mut db, &add).is_err());
        let mut invalid = edit.clone();
        invalid["sites"][0]["template"] = json!("https://%s.invalid/");
        assert!(save_site_search(&dir.0, &mut db, &invalid).is_err());
        assert!(save_site_search(&primary, &mut db, &edit).is_err());
        assert_eq!(json!(db.site_search), json!([first]));
        assert_eq!(fs::read(&primary).unwrap(), before);
        assert_recovery(&dir.0, &db);

        fs::remove_file(&backup).unwrap();
        fs::create_dir(&backup).unwrap();
        let result = save_site_search(&dir.0, &mut db, &edit);
        fs::remove_dir(&backup).unwrap();
        assert_eq!(result, Ok(false));
        assert_eq!(json!(db.site_search), json!([second]));
        assert_eq!(load(&primary).unwrap().site_search, db.site_search);
        check_visit(
            &dir.0,
            &mut db,
            Link::new("Second", "https://history.invalid/next"),
        );
        fs::write(&primary, b"{").unwrap();
        let restored = open(&dir.0).unwrap();
        assert!(restored.recovered && restored.library.history.is_empty());
        assert_eq!(restored.library.site_search, db.site_search);
        let clear = json!({"cmd":"saveSiteSearch","previous":[second],"sites":[]});
        let mut library = restored.library;
        assert_eq!(save_site_search(&dir.0, &mut library, &clear), Ok(true));
        for file in [primary, backup] {
            let data: serde_json::Value = serde_json::from_slice(&fs::read(file).unwrap()).unwrap();
            assert!(data.get("site_search").is_none());
        }
    }

    #[test]
    fn filtered_history_is_atomic_and_keeps_unrelated_entries() {
        let dir = Temp::new();
        let mut db = Library::default();
        let a = Link::new("First", "https://one.example/");
        let b = Link::new("Second", "https://two.example/");
        let c = Link::new("Third", "https://three.example/");
        db.history = vec![a.clone(), b.clone(), c.clone(), a.clone()];
        db.stars.push(c.clone());
        db.save(&dir.0).unwrap();
        let request = |indices| json!({"historyRevision": 7, "indices":indices});
        let edit = request(json!([0, 2]));
        let before = serde_json::to_value(&db).unwrap();
        for indices in [
            json!([]),
            json!([0, 0]),
            json!([2, 1]),
            json!([-1]),
            json!([0, 4]),
            json!(["0"]),
            json!([true]),
        ] {
            assert!(remove_matches(&dir.0, &mut db, 7, &request(indices)).is_err());
        }
        assert!(remove_matches(&dir.0, &mut db, 8, &edit).is_err());
        assert!(remove_matches(&dir.0.join(PRIMARY), &mut db, 7, &edit).is_err());
        assert_eq!(serde_json::to_value(&db).unwrap(), before);
        assert_eq!(
            serde_json::to_value(open(&dir.0).unwrap().library).unwrap(),
            before
        );
        let changed = remove_matches(&dir.0, &mut db, 7, &edit).unwrap();
        assert!(changed.backup_ok);
        assert_eq!(changed.forgotten, [c.url.clone()].into_iter().collect());
        let reloaded = open(&dir.0).unwrap().library;
        assert_eq!(reloaded.history.len(), 2);
        assert_eq!(reloaded.history[0].url, b.url);
        assert_eq!(reloaded.history[1].url, a.url);
        assert_eq!(reloaded.stars[0].url, c.url);
    }

    // The previous on-disk reader, starting after fs::read.
    fn previous_decode(bytes: &[u8]) -> io::Result<Library> {
        let clean = bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(bytes);
        let value: serde_json::Value = serde_json::from_slice(clean)?;
        if !["stars", "pins", "history"]
            .iter()
            .all(|k| value[*k].is_array())
        {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "Invalid profile structure",
            ));
        }
        let mut library: Library = serde_json::from_value(value)?;
        library.migrate_defaults();
        Ok(library)
    }

    fn equivalent(bytes: &[u8]) -> Library {
        let previous = previous_decode(bytes).unwrap();
        let current = decode(bytes).unwrap();
        assert!(serde_json::to_vec(&previous).unwrap() == serde_json::to_vec(&current).unwrap());
        current
    }

    #[test]
    fn older_and_future_settings_keep_defaults_and_migrations() {
        let old =
            equivalent(br#"{"pins":[],"history":[],"stars":[{"url":"https://old.invalid/"}]}"#);
        assert!(old.pins.is_empty() && old.history.is_empty());
        assert!(old.stars[0].title.is_empty() && old.stars[0].folders.is_empty());
        assert_eq!(old.stars[0].time, 0);
        assert_eq!(old.theme, "system");
        assert_eq!(old.engine, "Google");
        assert!(old.show_pins && !old.show_bar && !old.save_passwords);
        assert_eq!(old.startup, crate::session::Startup::New);

        let ru = crate::i18n::Locale::Ru;
        let profile = json!({
            "future": {"nested":[{"pins":false}, null]}, "locale":"future",
            "engine":ru.translate("Yandex"), "startup":"continue",
            "pins":[{"title":ru.translate("Wikipedia"),"url":"https://ru.wikipedia.org/"}],
            "history":[{"url":"https://visited.invalid/","time":123}],
            "stars":[{"title":"Café 📚","url":"https://site.invalid/","group":"other",
                      "folders":["Top","Sub / folder"],"future":true}],
            "site_zoom":{"site.invalid":1.25}
        });
        let mut bytes = vec![0xef, 0xbb, 0xbf];
        serde_json::to_writer(&mut bytes, &profile).unwrap();
        let db = equivalent(&bytes);
        assert_eq!(db.locale, crate::i18n::Locale::En);
        assert_eq!(db.startup, crate::session::Startup::Continue);
        assert_eq!(db.engine, "Yandex");
        assert_eq!(db.pins[0].url, "https://en.wikipedia.org/");
        assert_eq!(db.stars[0].folders, ["Top", "Sub / folder"]);
        assert_eq!(db.zoom(&db.stars[0].url), 1.25);
    }

    #[test]
    fn disk_profiles_require_three_valid_arrays() {
        let reject = |bytes: &[u8]| {
            assert!(previous_decode(bytes).is_err());
            assert!(decode(bytes).is_err(), "Accepted invalid input {bytes:?}");
        };
        for bytes in [
            b"null".as_slice(),
            b"[[],[],[]]",
            br#"{"history":[],"stars":[],"pins":[],"show_bar":"yes"}"#,
            br#"{"history":[],"stars":[],"pins":[],"site_zoom":{"site.invalid":false}}"#,
            br#"{"history":[],"stars":[],"pins":[],"stars":null}"#,
            br#"{"history":[],"stars":[{"url":"ok","url":1}],"pins":[]}"#,
            b"{\"history\":[],\"stars\":[{\"future\":\"\xff\"}],\"pins\":[]}",
            br#"{"history":[],"stars":[],"pins":[]} trailing"#,
            br#"{"history":[],"stars":[],"pins":["#,
        ] {
            reject(bytes);
        }
        for field in ["history", "stars", "pins"] {
            let mut data = json!({"history":[],"stars":[],"pins":[]});
            data.as_object_mut().unwrap().remove(field);
            reject(&serde_json::to_vec(&data).unwrap());
            for bad in [
                json!(null),
                json!(false),
                json!(0),
                json!("[]"),
                json!({}),
                json!([null]),
                json!([{"url":42}]),
                json!([{"time":-1}]),
                json!([{"folders":[null]}]),
                json!([{"group":false}]),
            ] {
                data[field] = bad;
                reject(&serde_json::to_vec(&data).unwrap());
            }
        }
    }

    #[test]
    fn malformed_collections_cannot_replace_the_original_during_recovery() {
        let tmp = Temp::new();
        let primary = tmp.0.join(PRIMARY);
        let backup = tmp.0.join(BACKUP);
        let damaged = br#"{"stars":[{"title":"Keep"}],"history":[],"pins":null}"#;
        fs::write(&primary, damaged).unwrap();
        fs::write(&backup, br#"{"history":[],"pins":[]}"#).unwrap();
        assert!(open(&tmp.0).is_err());
        assert_eq!(fs::read(&primary).unwrap(), damaged);
        fs::write(
            &backup,
            br#"{"history":[],"pins":[],"stars":[{"title":"Saved"}]}"#,
        )
        .unwrap();
        let opened = open(&tmp.0).unwrap();
        assert!(opened.recovered && opened.recovery_ready);
        assert_eq!(opened.library.stars[0].title, "Saved");
        assert!(fs::read_dir(&tmp.0).unwrap().flatten().any(|entry| {
            entry.path().extension().is_some_and(|s| s == "damaged")
                && fs::read(entry.path()).unwrap() == damaged
        }));
    }

    #[test]
    fn bookmark_edits_fail_safely_without_a_writable_profile() {
        let temp = Temp::new();
        let mut db = Library::default();
        let message = serde_json::json!({"cmd":"saveBookmark","url":"https://example.org/","title":"Test","folder":""});
        let missing = temp.0.join("missing").join("profile");
        assert!(change_bookmarks(&missing, &mut db, 0, &message, []).is_err());
        assert!(db.stars.is_empty());
        assert_eq!(
            change_bookmarks(&temp.0, &mut db, 0, &message, []),
            Ok((1, true))
        );
        assert_eq!(open(&temp.0).unwrap().library.stars[0].title, "Test");
    }

    #[test]
    fn renaming_commits_the_entire_subtree_or_restores_the_original() {
        let tmp = Temp::new();
        let mut db = Library::default();
        let mut direct = Link::new("Direct", "https://example.org/");
        direct.folders.push("Work".into());
        let mut nested = direct.clone();
        nested.folders.push("Notes".into());
        db.stars = vec![direct, nested];
        db.visit(Link::new("Private", "https://history.invalid/"));
        db.save(&tmp.0).unwrap();
        let old = json!(db);
        let m = json!({"cmd":"renameFolder","revision":5,"count":2,"name":"Project",
            "folder":{"group":"","folders":["Work"]}});
        let primary = tmp.0.join(PRIMARY);
        assert!(change_bookmarks(&tmp.0, &mut db, 6, &m, []).is_err());
        assert!(change_bookmarks(&primary, &mut db, 5, &m, []).is_err());
        assert_eq!(json!(db), old);
        assert_eq!(json!(load(&primary).unwrap()), old);
        assert_recovery(&tmp.0, &db);

        assert_eq!(change_bookmarks(&tmp.0, &mut db, 5, &m, []), Ok((2, true)));
        assert_eq!(db.stars[0].folders, ["Project"]);
        assert_eq!(db.stars[1].folders, ["Project", "Notes"]);
        assert_eq!(json!(db.history), old["history"]);
        assert_eq!(json!(load(&primary).unwrap()), json!(db));
        assert_recovery(&tmp.0, &db);
    }

    #[test]
    fn reading_list_edits_roll_back_before_commit_and_recover_without_history() {
        let tmp = Temp::new();
        let mut db = Library::default();
        let url = "https://read.invalid/paper?edition=2#chapter";
        let article = Link::new("Saved", url);
        db.visit(Link::new("Other", "https://example.org/"));
        db.stars.push(article.clone());
        db.save(&tmp.0).unwrap();
        let primary = tmp.0.join(PRIMARY);
        let before = json!(db);
        let add = json!({"cmd":"readingAdd", "revision":1, "url":url});
        assert!(change_reading(&primary, &mut db, 1, &add, Some(article.clone())).is_err());
        assert_eq!(json!(db), before);
        assert_eq!(json!(load(&primary).unwrap()), before);
        assert_eq!(
            change_reading(&tmp.0, &mut db, 1, &add, Some(article)),
            Ok(true)
        );
        let mark = json!({"cmd":"readingMark", "revision":2, "url":url, "read":true});
        assert!(change_reading(&primary, &mut db, 2, &mark, None).is_err());
        assert!(!db.reading[0].read);
        assert_eq!(change_reading(&tmp.0, &mut db, 2, &mark, None), Ok(true));
        assert_eq!(json!(load(&primary).unwrap()), json!(db));
        assert_recovery(&tmp.0, &db);
        fs::write(&primary, b"{").unwrap();
        let mut recovered = open(&tmp.0).unwrap();
        assert!(recovered.recovered && recovered.library.history.is_empty());
        assert!(recovered.library.reading[0].read);
        let remove = json!({"cmd":"readingRemove", "revision":3, "url":url});
        assert!(change_reading(&primary, &mut recovered.library, 3, &remove, None).is_err());
        assert_eq!(recovered.library.reading.len(), 1);
        assert_eq!(
            change_reading(&tmp.0, &mut recovered.library, 3, &remove, None),
            Ok(true)
        );
        let saved = open(&tmp.0).unwrap().library;
        assert!(saved.reading.is_empty());
        assert_eq!(json!(saved.stars), before["stars"]);
        assert_recovery(&tmp.0, &saved);
    }

    #[test]
    fn reading_backup_failure_preserves_the_committed_edit() {
        let tmp = Temp::new();
        let mut db = Library::default();
        let link = Link::new("Saved", "https://read.invalid/");
        fs::create_dir(tmp.0.join(BACKUP)).unwrap();
        let add = json!({"cmd":"readingAdd", "revision":1, "url":link.url});
        assert_eq!(
            change_reading(&tmp.0, &mut db, 1, &add, Some(link)),
            Ok(false)
        );
        assert_eq!(db.reading.len(), 1);
        assert_eq!(json!(load(&tmp.0.join(PRIMARY)).unwrap()), json!(db));
    }

    #[test]
    fn reordering_folders_survives_reload_and_rolls_back_on_write_failure() {
        let tmp = Temp::new();
        let mut db = Library::default();
        let mut a = Link::new("First", "https://example.org/1");
        a.folders = vec!["Work".into()];
        let mut b = Link::new("Second", "https://example.org/2");
        b.folders = vec!["Read".into(), "Later".into()];
        let mut c = Link::new("Third", "https://example.org/3");
        c.folders = vec!["Read".into()];
        db.stars = vec![a, b, c];
        db.visit(Link::new("Private", "https://history.invalid/"));
        db.save(&tmp.0).unwrap();
        let old = json!(db);
        let m = json!({"cmd":"moveFolder","revision":9,"count":2,"direction":"up",
            "neighbor":"Work","folder":{"group":"bookmark_bar","folders":["Read"]}});
        let primary = tmp.0.join(PRIMARY);
        assert!(change_bookmarks(&tmp.0, &mut db, 10, &m, []).is_err());
        assert!(change_bookmarks(&primary, &mut db, 9, &m, []).is_err());
        assert_eq!(json!(db), old);
        assert_eq!(json!(load(&primary).unwrap()), old);
        assert_recovery(&tmp.0, &db);

        assert_eq!(change_bookmarks(&tmp.0, &mut db, 9, &m, []), Ok((2, true)));
        let stars = &old["stars"];
        assert_eq!(json!(db.stars), json!([stars[1], stars[2], stars[0]]));
        assert_eq!(json!(db.history), old["history"]);
        assert_eq!(json!(open(&tmp.0).unwrap().library), json!(db));
        assert_recovery(&tmp.0, &db);
    }

    pub(crate) struct Temp(pub(crate) PathBuf);
    impl Temp {
        pub(crate) fn new() -> Self {
            static COUNT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
            let n = COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            let path = temporary(&std::env::temp_dir(), &format!("luma-test-{n}"));
            fs::create_dir(&path).unwrap();
            Self(path)
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) {
            for entry in fs::read_dir(&self.0).unwrap().flatten() {
                if entry.file_type().is_ok_and(|ty| ty.is_file()) {
                    let _ = fs::remove_file(entry.path());
                }
            }
            let _ = fs::remove_dir(&self.0);
        }
    }
    #[test]
    fn one_writer_and_automatic_unlock() {
        let tmp = Temp::new();
        let first = acquire(&tmp.0).unwrap().unwrap();
        assert!(acquire(&tmp.0).unwrap().is_none());
        drop(first);
        assert!(acquire(&tmp.0).unwrap().is_some());
    }

    #[test]
    fn startup_checks_a_valid_primary_only_at_finish_and_matches_open() {
        let tmp = Temp::new();
        let _owner = acquire(&tmp.0).unwrap().unwrap();
        let primary = tmp.0.join(PRIMARY);
        let backup = tmp.0.join(BACKUP);
        let bytes =
            br#"{"pins":[],"history":[{"title":"Private"}],"stars":[{"title":"Keep"}],"future":1}"#;
        fs::write(&primary, bytes).unwrap();
        fs::write(&backup, b"stale").unwrap();
        let (mut loaded, check) = open_for_startup(&tmp.0).unwrap();
        assert!(!loaded.recovered && !loaded.recovery_ready);
        assert_eq!(loaded.library.history[0].title, "Private");
        assert_eq!(fs::read(&backup).unwrap(), b"stale");
        assert!(acquire(&tmp.0).unwrap().is_none());
        check.finish(&tmp.0, &mut loaded);
        assert!(loaded.recovery_ready);
        assert_recovery(&tmp.0, &loaded.library);
        let repaired = fs::read(&backup).unwrap();

        fs::remove_file(&backup).unwrap();
        let regular = open(&tmp.0).unwrap();
        assert!(regular.recovery_ready && !regular.recovered);
        assert_eq!(json!(regular.library), json!(loaded.library));
        assert_eq!(fs::read(&backup).unwrap(), repaired);
        assert_eq!(fs::read(&primary).unwrap(), bytes);
    }

    #[test]
    fn startup_defaults_and_recovery_finish_before_controller_creation() {
        let tmp = Temp::new();
        let primary = tmp.0.join(PRIMARY);
        let backup = tmp.0.join(BACKUP);
        let (mut fresh, check) = open_for_startup(&tmp.0).unwrap();
        assert!(fresh.recovery_ready && !fresh.recovered);
        check.finish(&tmp.0, &mut fresh);
        assert!(!primary.exists() && !backup.exists());

        fs::write(&primary, b"{").unwrap();
        assert!(open_for_startup(&tmp.0).is_err());
        assert_eq!(fs::read(&primary).unwrap(), b"{");
        let saved = br#"{"stars":[{"title":"Keep"}],"pins":[],"history":[]}"#;
        fs::write(&backup, saved).unwrap();
        for missing in [false, true] {
            if missing {
                fs::remove_file(&primary).unwrap();
            }
            let (mut restored, check) = open_for_startup(&tmp.0).unwrap();
            assert!(restored.recovered && restored.recovery_ready);
            assert_eq!(load(&primary).unwrap().stars[0].title, "Keep");
            check.finish(&tmp.0, &mut restored);
            assert_eq!(fs::read(&backup).unwrap(), saved);
        }
    }

    #[test]
    fn startup_backup_failure_preserves_the_primary_and_reports_the_warning() {
        let tmp = Temp::new();
        let bytes = write_primary(&tmp.0, &Library::default()).unwrap();
        let backup = tmp.0.join(BACKUP);
        fs::create_dir(&backup).unwrap();
        let (mut loaded, check) = open_for_startup(&tmp.0).unwrap();
        check.finish(&tmp.0, &mut loaded);
        assert!(!loaded.recovered && !loaded.recovery_ready);
        assert!(!open(&tmp.0).unwrap().recovery_ready);
        assert_eq!(fs::read(tmp.0.join(PRIMARY)).unwrap(), bytes);
        fs::remove_dir(&backup).unwrap();
        assert!(open(&tmp.0).unwrap().recovery_ready);
    }

    #[test]
    fn broken_profile_is_never_overwritten_without_backup() {
        let tmp = Temp::new();
        for bytes in [
            b"".as_slice(),
            b"{",
            b"{}",
            b"null",
            br#"{"stars":[],"pins":[]}"#,
        ] {
            fs::write(tmp.0.join(PRIMARY), bytes).unwrap();
            assert!(open(&tmp.0).is_err());
            assert_eq!(fs::read(tmp.0.join(PRIMARY)).unwrap(), bytes);
        }
    }
    #[test]
    fn upgrade_and_recover_without_history() {
        let tmp = Temp::new();
        let path = tmp.0.join(PRIMARY);
        fs::write(&path,br#"{"stars":[{"url":"https://example.org","title":"Demo"}],"pins":[],"history":[{"url":"https://history.invalid/"}]}"#).unwrap();
        let original = fs::read(&path).unwrap();
        let mut old = serde_json::to_value(load(&path).unwrap()).unwrap();
        old["history"] = serde_json::json!([]);
        let backup = tmp.0.join(BACKUP);
        fs::write(&backup, serde_json::to_vec(&old).unwrap()).unwrap();
        let opened = open(&tmp.0).unwrap();
        assert!(opened.recovery_ready && !opened.recovered);
        assert_eq!(opened.library.history.len(), 1);
        assert_eq!(fs::read(&path).unwrap(), original);
        assert_recovery(&tmp.0, &opened.library);
        assert!(recovery_tail(&fs::read(&backup).unwrap()).is_some());
        fs::write(&path, b"{").unwrap();
        let restored = open(&tmp.0).unwrap();
        assert!(restored.recovered && restored.library.history.is_empty());
        assert_eq!(restored.library.stars[0].title, "Demo");
        assert!(fs::read_dir(&tmp.0).unwrap().flatten().any(|e| e
            .path()
            .extension()
            .is_some_and(|s| s == "damaged")
            && fs::read(e.path()).unwrap() == b"{"));
        assert!(!open(&tmp.0).unwrap().recovered);
    }
    #[test]
    fn deletion_and_missing_primary() {
        let tmp = Temp::new();
        let mut db = open(&tmp.0).unwrap().library;
        db.stars.push(Link::new("Gone", "https://gone.invalid/"));
        db.theme = "green".into();
        db.save(&tmp.0).unwrap();
        db.stars.clear();
        db.save(&tmp.0).unwrap();
        fs::remove_file(tmp.0.join(PRIMARY)).unwrap();
        let restored = open(&tmp.0).unwrap();
        assert_eq!(restored.library.theme, "green");
        assert!(restored.library.stars.is_empty() && restored.recovered);
    }

    fn assert_recovery(dir: &Path, db: &Library) {
        let mut expected = serde_json::to_value(db).unwrap();
        expected["history"] = serde_json::json!([]);
        let bytes = fs::read(dir.join(BACKUP)).unwrap();
        assert_eq!(
            serde_json::from_slice::<serde_json::Value>(&bytes).unwrap(),
            expected
        );
    }

    #[test]
    fn recovery_skips_nested_and_escaped_history_as_one_value() {
        let tmp = Temp::new();
        let mut db = Library::default();
        db.history.push(Link {
            title: "Private\u{0}\n\\\"}],\"stars\":[{\"history\":[]}".into(),
            url: r#"https://private.invalid/?"}],"stars":[{\"url\":\"secret\"}]"#.into(),
            folders: vec![r#"],"stars":["#.into(), "Café 📚".into()],
            ..Default::default()
        });
        db.stars
            .push(Link::new(r#"Keep ],"history":["#, "https://saved.invalid/"));
        db.save(&tmp.0).unwrap();
        let primary = fs::read(tmp.0.join(PRIMARY)).unwrap();
        assert_eq!(primary, serde_json::to_vec(&db).unwrap());
        assert!(recovery_tail(&primary).is_some());
        assert_recovery(&tmp.0, &db);

        // Unexpected shapes must fall back to the structured library.
        for invalid in [
            br#"{"history":[{"title":"unterminated"#.as_slice(),
            br#"{"history":"[]","stars":[]}"#,
            br#"{"history":[],"other":[],"stars":[]}"#,
            br#"{"stars":[],"history":[]}"#,
        ] {
            assert!(recovery_tail(invalid).is_none());
            snapshot(&tmp.0, &db, invalid).unwrap();
            assert_recovery(&tmp.0, &db);
        }
    }

    #[test]
    fn visits_keep_current_backup_and_repair_changed_or_missing_copies() {
        let tmp = Temp::new();
        let path = tmp.0.join(BACKUP);
        let mut db = Library::default();
        db.site_zoom.insert("example.org".into(), 1.25);
        db.save(&tmp.0).unwrap();
        let original = fs::read(&path).unwrap();
        let stamp = UNIX_EPOCH + std::time::Duration::from_secs(1_000_000_000);
        let set_stamp = || {
            OpenOptions::new()
                .write(true)
                .open(&path)
                .unwrap()
                .set_modified(stamp)
                .unwrap();
        };
        set_stamp();
        db.visit(Link::new("Private", "https://history.invalid/"));
        db.save(&tmp.0).unwrap();
        assert_eq!(fs::metadata(&path).unwrap().modified().unwrap(), stamp);
        assert_eq!(load(&tmp.0.join(PRIMARY)).unwrap().history.len(), 1);

        db.theme = "custom".into();
        db.save(&tmp.0).unwrap();
        assert_recovery(&tmp.0, &db);
        set_stamp();
        let current = fs::read(&path).unwrap();
        assert_eq!(original.len(), current.len());
        assert_ne!(original, current);
        for changed in [Some(original), Some(b"{".to_vec()), None] {
            if let Some(bytes) = changed {
                fs::write(&path, bytes).unwrap();
                set_stamp();
            } else {
                fs::remove_file(&path).unwrap();
            }
            db.visit(Link::new("Reloaded", "https://history.invalid/"));
            db.save(&tmp.0).unwrap();
            assert_eq!(fs::read(&path).unwrap(), current);
        }
    }

    #[test]
    fn failed_backup_does_not_undo_bookmarks_and_next_visit_retries() {
        let tmp = Temp::new();
        let path = tmp.0.join(BACKUP);
        fs::create_dir(&path).unwrap();
        let mut db = Library::default();
        let msg = serde_json::json!({"cmd":"saveBookmark","url":"https://saved.invalid/","title":"Keep","folder":""});
        let edited = change_bookmarks(&tmp.0, &mut db, 0, &msg, []);
        let failed = db.save(&tmp.0);
        fs::remove_dir(&path).unwrap();
        assert_eq!(edited, Ok((1, false)));
        assert!(failed.is_err());
        assert_eq!(load(&tmp.0.join(PRIMARY)).unwrap().stars[0].title, "Keep");
        db.visit(Link::new("Private", "https://history.invalid/"));
        db.save(&tmp.0).unwrap();
        assert_recovery(&tmp.0, &db);
    }

    fn links(kind: &str, count: u64) -> Vec<Link> {
        (0..count)
            .map(|i| Link {
                title: format!("{kind} {i}"),
                url: format!("https://example.test/{kind}/{i}"),
                time: 1_700_000_000 + i,
                ..Default::default()
            })
            .collect()
    }

    fn large_library() -> Library {
        Library {
            stars: links("bookmark", 5_000),
            history: links("visit", 400),
            ..Default::default()
        }
    }

    fn check_visit(dir: &Path, db: &mut LiveLibrary, link: Link) {
        assert!(db.visit(link));
        db.save_visit(dir).unwrap();
        let primary = serde_json::to_vec(&**db).unwrap();
        assert!(fs::read(dir.join(PRIMARY)).unwrap() == primary);
        let tail = recovery_tail(&primary).unwrap();
        assert!(
            fs::read(dir.join(BACKUP))
                .unwrap()
                .strip_prefix(EMPTY_HISTORY)
                == Some(tail)
        );
        assert!(db.tail.as_deref() == CACHE_BYTES.contains(&tail.len()).then_some(tail));
    }

    #[test]
    fn cache_bounds_apply_to_the_tail_only_after_an_accepted_visit() {
        let tmp = Temp::new();
        for (size, eligible) in [
            (65_535, false),
            (65_536, true),
            (1_048_576, true),
            (1_048_577, false),
        ] {
            let mut data = Library::default();
            let bytes = serde_json::to_vec(&data).unwrap();
            data.accent = "a".repeat(size - recovery_tail(&bytes).unwrap().len());
            let mut db = LiveLibrary::from(data);
            assert!(!db.visit(Link::new("Rejected", "file:///private")));
            db.save_visit(&tmp.0).unwrap();
            assert!(db.tail.is_none());
            check_visit(
                &tmp.0,
                &mut db,
                Link::new("First", "https://visit.invalid/"),
            );
            assert_eq!(db.tail.is_some(), eligible);
        }
    }

    #[test]
    fn warm_visits_match_canonical_bytes_across_eviction_and_reordering() {
        let tmp = Temp::new();
        let mut db = LiveLibrary::from(large_library());
        check_visit(
            &tmp.0,
            &mut db,
            Link::new("New", "https://private.invalid/"),
        );
        assert!(db.tail.is_some());
        assert!(!db.history.iter().any(|l| l.url.ends_with("/399")));
        let mut repeat = db.history[17].clone();
        repeat.title = "Private\u{0}\n\\\"}],\"stars\":[{\"history\":[]}".into();
        repeat.folders = vec![r#"],"stars":["#.into(), "Café 📚".into()];
        check_visit(&tmp.0, &mut db, repeat.clone());
        assert_eq!(db.history.len(), 400);
        assert_eq!(db.history[0].title, repeat.title);
        assert_eq!(db.history.iter().filter(|l| l.url == repeat.url).count(), 1);
        assert_recovery(&tmp.0, &db);
    }

    fn visit_library() -> LiveLibrary {
        Library {
            stars: links("bookmark", 1_000),
            ..Default::default()
        }
        .into()
    }

    #[test]
    fn tab_preferences_survive_visits_and_can_be_disabled_in_both_copies() {
        let tmp = Temp::new();
        let mut db = visit_library();
        let page = Link::new("Private", "https://visit.example/");
        for (enabled, idle) in [(true, false), (false, true), (true, true), (false, false)] {
            db.prepare_new_tabs = enabled;
            db.pause_idle_tabs = idle;
            assert!(db.tail.is_none());
            db.save(&tmp.0).unwrap();
            let restored = open(&tmp.0).unwrap().library;
            assert_eq!(restored.prepare_new_tabs, enabled);
            assert_eq!(restored.pause_idle_tabs, idle);
            check_visit(&tmp.0, &mut db, page.clone());
            assert!(db.tail.is_some());
            let backup = load(&tmp.0.join(BACKUP)).unwrap();
            assert_eq!(backup.prepare_new_tabs, enabled);
            assert_eq!(backup.pause_idle_tabs, idle);
            assert!(backup.history.is_empty());
        }
    }

    #[test]
    fn mutable_borrows_invalidate_even_same_size_or_rolled_back_edits() {
        let tmp = Temp::new();
        let mut db = visit_library();
        let visit = Link::new("Article", "https://example.org/article");
        let rebuild = |db: &mut LiveLibrary| {
            assert!(db.tail.is_none());
            check_visit(&tmp.0, db, visit.clone());
            assert!(db.tail.is_some());
        };
        rebuild(&mut db);
        db.stars[0].title = "bookmark 9".into();
        rebuild(&mut db);
        db.site_zoom.insert("example.org".into(), 1.25);
        rebuild(&mut db);
        let add = json!({"cmd":"readingAdd","revision":1,"url":visit.url});
        assert_eq!(
            change_reading(&tmp.0, &mut db, 1, &add, Some(visit.clone())),
            Ok(true)
        );
        rebuild(&mut db);
        assert_eq!(
            append_bookmarks(&tmp.0, &mut db, vec![visit.clone()]),
            Ok(true)
        );
        rebuild(&mut db);
        let mode = json!({"value":"pages","pages":["https://example.org/"]});
        assert_eq!(save_startup(&tmp.0, &mut db, &mode, None), Ok(true));
        rebuild(&mut db);
        let search = json!({"cmd":"saveSiteSearch","previous":[],
            "sites":[{"keyword":"wiki","template":"https://wiki.invalid/?q=%s"}]});
        assert_eq!(save_site_search(&tmp.0, &mut db, &search), Ok(true));
        rebuild(&mut db);
        let before = db.stars.len();
        assert!(append_bookmarks(&tmp.0.join(PRIMARY), &mut db, vec![visit.clone()]).is_err());
        assert_eq!(db.stars.len(), before);
        rebuild(&mut db);
        // A setting can change between accepting a visit and saving it.
        assert!(db.visit(visit));
        db.theme = "custom".into();
        db.save_visit(&tmp.0).unwrap();
        assert!(db.tail.is_none());
        assert_eq!(load(&tmp.0.join(PRIMARY)).unwrap().theme, "custom");
        assert_recovery(&tmp.0, &db);
    }

    #[test]
    fn recovery_comparison_checks_chunk_edges_and_trailing_bytes() {
        let tmp = Temp::new();
        let path = tmp.0.join(BACKUP);
        for size in [
            0,
            1,
            VERIFY_BUFFER - 1,
            VERIFY_BUFFER,
            VERIFY_BUFFER + 1,
            3 * VERIFY_BUFFER + 17,
        ] {
            let tail = vec![b'x'; size];
            let parts = [EMPTY_HISTORY, &[], tail.as_slice()];
            atomic_write_parts(&path, &parts).unwrap();
            assert!(matches_parts(&path, &parts).unwrap());
            let mut bytes = fs::read(&path).unwrap();
            assert_eq!(bytes, parts.concat());
            let last = bytes.len() - 1;
            for i in [0, EMPTY_HISTORY.len() - 1, VERIFY_BUFFER.min(last), last] {
                bytes[i] ^= 1;
                fs::write(&path, &bytes).unwrap();
                assert!(!matches_parts(&path, &parts).unwrap());
                bytes[i] ^= 1;
            }
            fs::write(&path, &bytes[..last]).unwrap();
            assert!(!matches_parts(&path, &parts).unwrap());
            bytes.push(0);
            fs::write(&path, &bytes).unwrap();
            assert!(!matches_parts(&path, &parts).unwrap());
        }
    }

    #[test]
    fn cached_visits_recheck_disk_and_retry_failed_writes() {
        let tmp = Temp::new();
        let primary = tmp.0.join(PRIMARY);
        let backup = tmp.0.join(BACKUP);
        let mut db = visit_library();
        let link = Link::new("Visit", "https://private.invalid/");
        check_visit(&tmp.0, &mut db, link.clone());
        let stamp = fs::metadata(&backup).unwrap().modified().unwrap();
        let mut stale = fs::read(&backup).unwrap();
        let index = stale.iter().position(|&b| b == b'0').unwrap();
        stale[index] = b'9';
        fs::write(&backup, stale).unwrap();
        OpenOptions::new()
            .write(true)
            .open(&backup)
            .unwrap()
            .set_modified(stamp)
            .unwrap();
        check_visit(&tmp.0, &mut db, link.clone());
        fs::remove_file(&backup).unwrap();
        check_visit(&tmp.0, &mut db, link.clone());

        let old = fs::read(&primary).unwrap();
        assert!(db.visit(Link::new("Second", "https://private.invalid/next")));
        assert!(db.save_visit(&primary).is_err());
        assert!(db.tail.is_none() && fs::read(&primary).unwrap() == old);
        check_visit(&tmp.0, &mut db, link.clone());
        fs::remove_file(&backup).unwrap();
        fs::create_dir(&backup).unwrap();
        assert!(db.visit(Link::new("Third", "https://private.invalid/last")));
        let result = db.save_visit(&tmp.0);
        fs::remove_dir(&backup).unwrap();
        assert!(result.is_err() && db.tail.is_none());
        assert!(fs::read(&primary).unwrap() == serde_json::to_vec(&*db).unwrap());
        check_visit(&tmp.0, &mut db, link);
    }

    #[test]
    fn typed_load_preserves_large_collections_in_order() {
        let bytes = serde_json::to_vec(&large_library()).unwrap();
        let db = equivalent(&bytes);
        assert_eq!(db.stars.len(), 5_000);
        assert_eq!(db.history.len(), 400);
        assert_eq!(db.pins.len(), Library::default().pins.len());
        assert!(serde_json::to_vec(&db).unwrap() == bytes);
    }

    #[test]
    #[ignore = "manual release-mode profile decoding measurement"]
    fn measure_profile_load() {
        use std::{hint::black_box, time::Instant};
        let mut cases = Vec::new();
        for (name, db, iterations) in [
            ("default", Library::default(), 500),
            ("large", large_library(), 1),
        ] {
            let bytes = serde_json::to_vec(&db).unwrap();
            let verified = equivalent(&bytes);
            assert!(serde_json::to_vec(&verified).unwrap() == bytes);
            drop(verified);

            // Both parsers receive the same in-memory bytes. Include migration
            // and dropping the result, but no file access or serialization.
            let mut samples = [Vec::with_capacity(20), Vec::with_capacity(20)];
            for pair in 0..22usize {
                for mode in [pair % 2, 1 - pair % 2] {
                    let parse = if mode == 0 { previous_decode } else { decode };
                    let start = Instant::now();
                    for _ in 0..iterations {
                        drop(black_box(parse(black_box(bytes.as_slice())).unwrap()));
                    }
                    let ns = start.elapsed().as_nanos();
                    if pair >= 2 {
                        samples[mode].push(ns);
                    }
                }
            }
            cases.push(json!({
                "name":name, "bookmarks":db.stars.len(), "history":db.history.len(),
                "pins":db.pins.len(), "bytes":bytes.len(), "iterations":iterations,
                "previous":samples[0], "current":samples[1]
            }));
        }
        let report = json!({"unit":"ns_per_batch","warmup_pairs":2,"pairs":20,"cases":cases});
        if let Some(path) = std::env::var_os("LUMA_PROFILE_LOAD_JSON") {
            fs::write(path, serde_json::to_vec_pretty(&report).unwrap()).unwrap();
        }
        println!("\nPROFILE_LOAD_MEASUREMENT {report}");
    }

    #[test]
    #[ignore = "manual release-mode measurement, no filesystem access"]
    fn measure_backup_preparation() {
        use std::{hint::black_box, time::Instant};
        let db = Library {
            stars: links("bookmark", 5_000),
            history: links("visit", 400),
            pins: vec![],
            ..Default::default()
        };
        let old = structured_backup(&db).unwrap();
        let bytes = serde_json::to_vec(&db).unwrap();
        let new = [EMPTY_HISTORY, recovery_tail(&bytes).unwrap()].concat();
        let parse = |b: &[u8]| serde_json::from_slice::<serde_json::Value>(b).unwrap();
        let expected = parse(&old);
        assert_eq!(expected["history"], serde_json::json!([]));
        assert_eq!(parse(&new), expected);

        // Both routes include primary serialization and compare the exact
        // bytes of their own previous backup. Alternate which runs first.
        let mut samples = [Vec::new(), Vec::new()];
        for i in 0..22usize {
            for mode in [i % 2, 1 - i % 2] {
                let start = Instant::now();
                let primary = serde_json::to_vec(black_box(&db)).unwrap();
                let matches = if mode == 0 {
                    structured_backup(black_box(&db)).unwrap() == old
                } else {
                    new.strip_prefix(EMPTY_HISTORY) == Some(recovery_tail(&primary).unwrap())
                };
                black_box(matches);
                drop(black_box(primary));
                let ns = start.elapsed().as_nanos();
                assert!(matches);
                if i >= 2 {
                    samples[mode].push(ns);
                }
            }
        }
        println!(
            "\nBACKUP_MEASUREMENT {}",
            serde_json::json!({
                "bookmarks":db.stars.len(), "history":db.history.len(), "unit":"ns",
                "warmup_pairs":2, "old":samples[0], "new":samples[1]
            })
        );
    }
}
