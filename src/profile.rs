//! Personal library storage. No page data or login material belongs in the recovery copy.
use crate::library::Library;
use std::{
    fs::{self, File, OpenOptions},
    io::{self, Write},
    path::{Path, PathBuf},
    time::{SystemTime, UNIX_EPOCH},
};

const PRIMARY: &str = "library.json";
const BACKUP: &str = "library.recovery.json";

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
    let dir = path
        .parent()
        .ok_or_else(|| io::Error::other("Profile path unavailable"))?;
    let tmp = temporary(dir, "tmp");
    let mut file = OpenOptions::new().write(true).create_new(true).open(&tmp)?;
    let result = file.write_all(bytes).and_then(|_| file.sync_all());
    drop(file);
    let result = result.and_then(|_| fs::rename(&tmp, path));
    if result.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    result
}

fn load(path: &Path) -> io::Result<Library> {
    let bytes = fs::read(path)?;
    // Missing collection fields must not silently replace a user's bookmarks
    // with empty defaults. Other fields may be absent in earlier versions.
    let clean = bytes.strip_prefix(&[0xef, 0xbb, 0xbf]).unwrap_or(&bytes);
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

fn snapshot(dir: &Path, library: &Library) -> io::Result<()> {
    let path = dir.join(BACKUP);
    let mut data = serde_json::to_value(library)?;
    data["history"] = serde_json::json!([]);
    let bytes = serde_json::to_vec(&data)?;
    if fs::read(&path).is_ok_and(|s| s == bytes) {
        return Ok(());
    }
    atomic_write(&path, &bytes)
}

pub fn open(dir: &Path) -> io::Result<Opened> {
    let path = dir.join(PRIMARY);
    let backup = dir.join(BACKUP);
    match load(&path) {
        Ok(library) => {
            let recovery_ready = snapshot(dir, &library).is_ok();
            Ok(Opened {
                library,
                recovered: false,
                recovery_ready,
            })
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound && !backup.try_exists()? => Ok(Opened {
            library: Library::default(),
            recovered: false,
            recovery_ready: true,
        }),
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
            Ok(Opened {
                library,
                recovered: true,
                recovery_ready: true,
            })
        }
        Err(e) => Err(e),
    }
}

fn write_primary(dir: &Path, library: &Library) -> io::Result<()> {
    atomic_write(&dir.join(PRIMARY), &serde_json::to_vec(library)?)
}

pub fn save(dir: &Path, library: &Library) -> io::Result<()> {
    write_primary(dir, library)?;
    snapshot(dir, library)
}

// If the primary file fails, keep both the previous library and the editor.
// If only the backup fails, the edit is committed. Never ask to add it twice.
pub fn change_bookmarks(
    dir: &Path,
    library: &mut Library,
    msg: &serde_json::Value,
    tabs: impl IntoIterator<Item = crate::library::Link>,
) -> Result<(usize, bool), &'static str> {
    let mut edited = library.stars.clone();
    let count = crate::bookmarks::apply(&mut edited, msg, tabs)?;
    std::mem::swap(&mut library.stars, &mut edited);
    if write_primary(dir, library).is_err() {
        library.stars = edited;
        return Err("Could not save bookmarks. Check the profile folder.");
    }
    Ok((count, snapshot(dir, library).is_ok()))
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;
    use crate::library::Link;
    #[test]
    fn bookmark_edits_fail_safely_without_a_writable_profile() {
        let temp = Temp::new();
        let mut db = Library::default();
        let message = serde_json::json!({"cmd":"saveBookmark","url":"https://example.org/","title":"Test","folder":""});
        let missing = temp.0.join("missing").join("profile");
        assert!(change_bookmarks(&missing, &mut db, &message, []).is_err());
        assert!(db.stars.is_empty());
        assert_eq!(
            change_bookmarks(&temp.0, &mut db, &message, []),
            Ok((1, true))
        );
        assert_eq!(open(&temp.0).unwrap().library.stars[0].title, "Test");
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
        let opened = open(&tmp.0).unwrap();
        assert!(opened.recovery_ready && !opened.recovered);
        assert_eq!(opened.library.history.len(), 1);
        assert!(!fs::read_to_string(tmp.0.join(BACKUP))
            .unwrap()
            .contains("history.invalid"));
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
}
