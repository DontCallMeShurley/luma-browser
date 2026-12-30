//! File paths never cross the shell bridge. The picker produces a snapshot,
//! so confirmation has no reason to reopen a potentially replaced file.
use crate::{
    bookmark_html::{self, ExportError, MAX_BYTES},
    i18n::tr,
    library::{Library, Link},
};
use serde_json::{json, Value};
use std::{
    collections::HashSet,
    fs::{self, File, OpenOptions},
    io::{Read, Write},
    path::{Path, PathBuf},
};

const OPEN: &str = "Could not open this bookmarks file.";
const INVALID: &str = "Choose a Chrome bookmarks HTML file up to 16 MiB.";
const STALE: &str = "Bookmarks changed. Choose the file again.";
const EXPORT: &str = "Could not export bookmarks. Choose a new HTML file.";
const SIZE: &str = "Export supports up to 10,000 bookmarks and 16 MiB of bookmark data.";
const UNSUPPORTED: &str =
    "Cannot export all bookmarks. Check for unsupported addresses or long names and folder paths.";
const INCOMPLETE: &str = "Writing the export failed. The new file may be incomplete.";
const EMPTY: &str = "No bookmarks to export.";
type Selection = Result<Option<PathBuf>, ()>;

fn html_file(path: &Path) -> bool {
    #[cfg(windows)]
    if path.to_string_lossy().starts_with(r"\\")
        || path
            .file_name()
            .is_some_and(|s| s.to_string_lossy().contains(':'))
    {
        return false;
    }
    path.is_absolute()
        && path
            .extension()
            .is_some_and(|s| s.eq_ignore_ascii_case("html") || s.eq_ignore_ascii_case("htm"))
}

fn read(path: &Path) -> Result<(Vec<Link>, usize), &'static str> {
    if !html_file(path) {
        return Err(INVALID);
    }
    let meta = fs::symlink_metadata(path).map_err(|_| OPEN)?;
    if !meta.is_file() || meta.len() > MAX_BYTES {
        return Err(INVALID);
    }
    let file = File::open(path).map_err(|_| OPEN)?;
    if !file.metadata().map_err(|_| OPEN)?.is_file() {
        return Err(INVALID);
    }
    let mut buf = Vec::with_capacity(meta.len() as usize);
    file.take(MAX_BYTES + 1)
        .read_to_end(&mut buf)
        .map_err(|_| OPEN)?;
    if buf.len() as u64 > MAX_BYTES {
        return Err(INVALID);
    }
    bookmark_html::parse(&buf).map_err(|_| INVALID)
}

fn write_new(
    path: &Path,
    write: impl FnOnce(&mut File) -> std::io::Result<()>,
) -> Result<(), &'static str> {
    if !html_file(path) {
        return Err(EXPORT);
    }
    let mut opts = OpenOptions::new();
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;
        opts.mode(0o600);
    }
    let mut file = opts
        .create_new(true)
        .write(true)
        .open(path)
        .map_err(|_| EXPORT)?;
    // The name may now point to a replacement. Never unlink it on failure.
    write(&mut file)
        .and_then(|_| file.sync_all())
        .map_err(|_| INCOMPLETE)
}

fn export(stars: &[Link], choose: impl FnOnce(bool) -> Selection) -> Result<Value, &'static str> {
    if stars.is_empty() {
        return Err(EMPTY);
    }
    // Validate and render the whole snapshot before asking for a destination.
    let text = bookmark_html::render(stars).map_err(|error| match error {
        ExportError::Size => SIZE,
        ExportError::Unsupported => UNSUPPORTED,
    })?;
    let Some(path) = choose(true).map_err(|_| EXPORT)? else {
        return Ok(json!({"kind":"bookmarkTransfer","action":"export","cancelled":true}));
    };
    write_new(&path, |file| file.write_all(text.as_bytes()))?;
    Ok(
        json!({"kind":"bookmarkTransfer","action":"export","ok":true,
              "count":stars.len(),"backup":true}),
    )
}

// Dates do not distinguish two imports of the same bookmark. Different
// names and folder locations do, even if the destination is identical.
fn identity(link: &Link) -> (&str, &[String], &str, &str) {
    let group = match link.group.as_str() {
        "bookmark_bar" => "",
        other => other,
    };
    (group, &link.folders, &link.title, &link.url)
}

fn additions(old: &[Link], links: Vec<Link>) -> Vec<Link> {
    let mut seen = HashSet::with_capacity(old.len() + links.len());
    seen.extend(old.iter().map(identity));
    let keep: Vec<_> = links
        .iter()
        .map(|link| seen.insert(identity(link)))
        .collect();
    drop(seen);
    links
        .into_iter()
        .zip(keep)
        .filter_map(|(link, keep)| keep.then_some(link))
        .collect()
}

struct Preview {
    token: u64,
    revision: u64,
    links: Vec<Link>,
}

#[derive(Default)]
pub struct Transfer {
    sequence: u64,
    pending: Option<Preview>,
}

pub struct Reply {
    pub refresh: bool,
    pub message: Value,
}

impl Transfer {
    pub fn handle(
        &mut self,
        message: &Value,
        revision: u64,
        dir: &Path,
        db: &mut Library,
        choose: impl FnOnce(bool) -> Selection,
    ) -> Option<Reply> {
        let token = message["token"].as_u64();
        let cmd = message["cmd"].as_str()?;
        let action = if cmd == "exportBookmarkFile" {
            "export"
        } else {
            "import"
        };
        let result = match cmd {
            "cancelBookmarkImport" => {
                if self
                    .pending
                    .as_ref()
                    .is_some_and(|p| Some(p.token) == token)
                {
                    self.pending = None;
                }
                return None;
            }
            "confirmBookmarkImport" => self.confirm(token, revision, dir, db),
            "exportBookmarkFile" => {
                self.pending = None;
                export(&db.stars, choose)
            }
            "chooseBookmarkFile" => {
                self.pending = None;
                match choose(false) {
                    Err(()) => Err(OPEN),
                    Ok(None) => {
                        Ok(json!({"kind":"bookmarkTransfer","action":"import","cancelled":true}))
                    }
                    Ok(Some(path)) => self.preview(&path, revision, &db.stars),
                }
            }
            _ => return None,
        };
        Some(Reply {
            refresh: cmd == "confirmBookmarkImport" && result.is_ok(),
            message: result.unwrap_or_else(|error| {
                json!({"kind":"bookmarkTransfer","action":action,"ok":false,"error":tr(error)})
            }),
        })
    }

    fn preview(&mut self, path: &Path, revision: u64, old: &[Link]) -> Result<Value, &'static str> {
        let (links, skipped) = read(path)?;
        let total = links.len() + skipped;
        let links = additions(old, links);
        let count = links.len();
        self.sequence = self.sequence % 9_007_199_254_740_991 + 1;
        let token = self.sequence;
        if count > 0 {
            self.pending = Some(Preview {
                token,
                revision,
                links,
            });
        }
        Ok(json!({"kind":"bookmarkPreview","token":token,"count":count,"skipped":total-count}))
    }

    fn confirm(
        &mut self,
        token: Option<u64>,
        revision: u64,
        dir: &Path,
        db: &mut Library,
    ) -> Result<Value, &'static str> {
        if !self
            .pending
            .as_ref()
            .is_some_and(|p| Some(p.token) == token)
        {
            return Err(STALE);
        }
        let preview = self.pending.take().ok_or(STALE)?;
        if revision == 0 || preview.revision != revision {
            return Err(STALE);
        }
        let count = preview.links.len();
        let backup = crate::profile::append_bookmarks(dir, db, preview.links)?;
        Ok(
            json!({"kind":"bookmarkTransfer","action":"import","ok":true,"count":count,"backup":backup}),
        )
    }
}

#[cfg(windows)]
pub fn choose_windows(hwnd: windows::Win32::Foundation::HWND, saving: bool) -> Selection {
    use windows::{
        core::{w, HSTRING},
        Win32::{
            System::Com::{CoCreateInstance, CLSCTX_INPROC_SERVER},
            UI::Shell::{
                Common::COMDLG_FILTERSPEC, FileOpenDialog, FileSaveDialog, IFileDialog,
                FOS_DONTADDTORECENT, FOS_FILEMUSTEXIST, FOS_FORCEFILESYSTEM, FOS_NOCHANGEDIR,
                FOS_PATHMUSTEXIST, SIGDN_FILESYSPATH,
            },
        },
    };
    // Called by the UI thread after COM initialization, outside the WebView callback.
    unsafe {
        let class = if saving {
            &FileSaveDialog
        } else {
            &FileOpenDialog
        };
        let picker: IFileDialog =
            CoCreateInstance(class, None, CLSCTX_INPROC_SERVER).map_err(|_| ())?;
        let mut options =
            FOS_DONTADDTORECENT | FOS_FORCEFILESYSTEM | FOS_NOCHANGEDIR | FOS_PATHMUSTEXIST;
        if saving {
            picker
                .SetFileName(&HSTRING::from("Luma Bookmarks.html"))
                .map_err(|_| ())?;
            picker.SetDefaultExtension(w!("html")).map_err(|_| ())?;
        } else {
            options |= FOS_FILEMUSTEXIST;
        }
        picker.SetOptions(options).map_err(|_| ())?;
        picker
            .SetFileTypes(&[COMDLG_FILTERSPEC {
                pszName: w!("HTML (*.html, *.htm)"),
                pszSpec: w!("*.html;*.htm"),
            }])
            .map_err(|_| ())?;
        if let Err(error) = picker.Show(Some(hwnd)) {
            if error.code().0 as u32 == 0x800704c7 {
                return Ok(None);
            }
            return Err(());
        }
        let raw = picker
            .GetResult()
            .and_then(|item| item.GetDisplayName(SIGDN_FILESYSPATH))
            .map_err(|_| ())?;
        Ok(Some(PathBuf::from(webview2_com::take_pwstr(raw))))
    }
}

#[cfg(all(not(windows), not(test)))]
pub fn choose_desktop(saving: bool) -> Selection {
    use std::ffi::{c_char, CStr};
    extern "C" {
        fn luma_choose_bookmarks(saving: i32, path: *mut *mut c_char) -> i32;
        fn luma_free_path(path: *mut c_char);
    }
    unsafe {
        let mut raw = std::ptr::null_mut();
        let result = luma_choose_bookmarks(i32::from(saving), &mut raw);
        if raw.is_null() {
            return if result == 0 { Ok(None) } else { Err(()) };
        }
        let path = CStr::from_ptr(raw)
            .to_str()
            .map(PathBuf::from)
            .map_err(|_| ());
        luma_free_path(raw);
        if result != 1 {
            return Err(());
        }
        path.map(Some)
    }
}

#[cfg(test)]
pub fn choose_desktop(_: bool) -> Selection {
    Err(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::profile::tests::Temp;

    fn item(name: &str) -> Link {
        let mut link = Link::new(name, "https://example.org/");
        link.folders = vec!["Trip".into()];
        link
    }

    fn write(path: &Path, stars: &[Link]) -> Result<(), &'static str> {
        export(stars, |_| Ok(Some(path.into()))).map(|_| ())
    }

    fn choose(transfer: &mut Transfer, dir: &Temp, db: &mut Library, file: &Path) -> Value {
        let message = json!({"cmd":"chooseBookmarkFile","path":"not-a-real-path.html"});
        let result = transfer
            .handle(&message, 7, &dir.0, db, |save| {
                assert!(!save);
                Ok(Some(file.into()))
            })
            .unwrap();
        assert!(!result.refresh);
        result.message
    }

    fn confirm(
        transfer: &mut Transfer,
        dir: &Path,
        db: &mut Library,
        token: &Value,
        revision: u64,
    ) -> Reply {
        let message =
            json!({"cmd":"confirmBookmarkImport", "token":token, "count":900, "links":[]});
        transfer
            .handle(&message, revision, dir, db, |_| panic!("File reopened"))
            .unwrap()
    }

    #[test]
    fn confirm_uses_the_preview_once_and_excludes_paths_from_messages() {
        let tmp = Temp::new();
        let path = tmp.0.join("in.HTML");
        let mut db = Library::default();
        let mut early = item("Already there");
        early.time = 5;
        early.group = "bookmark_bar".into();
        db.stars.push(early);
        let mut other = item("New");
        other.folders.push("More".into());
        write(
            &path,
            &[item("Already there"), item("New"), item("New"), other],
        )
        .unwrap();
        let mut transfer = Transfer::default();
        let reply = choose(&mut transfer, &tmp, &mut db, &path);
        assert_eq!(
            reply,
            json!({"kind":"bookmarkPreview","count":2,"skipped":2,"token":1})
        );
        assert_eq!(db.stars.len(), 1);
        assert!(!tmp.0.join("library.json").exists());
        fs::write(&path, b"Replaced").unwrap();
        let reply = confirm(&mut transfer, &tmp.0, &mut db, &json!(1), 7);
        assert!(reply.refresh);
        assert_eq!(
            reply.message,
            json!({"kind":"bookmarkTransfer","action":"import","ok":true,
                                        "count":2,"backup":true})
        );
        assert_eq!(db.stars[0].time, 5);
        assert_eq!(db.stars[1].title, "New");
        assert_eq!(db.stars[2].folders, ["Trip", "More"]);
        assert_eq!(crate::profile::open(&tmp.0).unwrap().library.stars.len(), 3);
        assert!(!confirm(&mut transfer, &tmp.0, &mut db, &json!(1), 7).refresh);
        assert_eq!(db.stars.len(), 3);
    }

    #[test]
    fn cancellation_wrong_token_revision_and_failed_save_leave_library_untouched() {
        let tmp = Temp::new();
        let path = tmp.0.join("in.htm");
        write(&path, &[item("Incoming")]).unwrap();
        let mut db = Library::default();
        db.stars.push(item("Existing"));
        let mut t = Transfer::default();
        let first = choose(&mut t, &tmp, &mut db, &path);
        let second = choose(&mut t, &tmp, &mut db, &path);
        assert_ne!(first["token"], second["token"]);
        assert!(!confirm(&mut t, &tmp.0, &mut db, &first["token"], 7).refresh);
        assert!(t.pending.is_some());
        let cancel = json!({"cmd":"cancelBookmarkImport","token":second["token"]});
        assert!(t
            .handle(&cancel, 7, &tmp.0, &mut db, |_| panic!())
            .is_none());
        assert!(!confirm(&mut t, &tmp.0, &mut db, &second["token"], 7).refresh);
        let third = choose(&mut t, &tmp, &mut db, &path);
        assert!(!confirm(&mut t, &tmp.0, &mut db, &third["token"], 8).refresh);
        let fourth = choose(&mut t, &tmp, &mut db, &path);
        let failed = confirm(&mut t, &tmp.0.join("missing"), &mut db, &fourth["token"], 7);
        assert!(!failed.refresh);
        assert_eq!(failed.message["ok"], false);
        assert!(t.pending.is_none());
        assert_eq!(db.stars.len(), 1);
        assert_eq!(db.stars[0].title, "Existing");
        assert!(!tmp.0.join("library.json").exists());
    }

    #[test]
    fn distinct_long_titles_survive_import_and_edits_without_false_duplicates() {
        let tmp = Temp::new();
        let path = tmp.0.join("titles.html");
        let prefix = "🌍".repeat(160);
        let first = format!("{prefix} One");
        let second = format!("{prefix} Two");
        let oversized = "\\".repeat(6 * 1024);
        let mut html = String::from("<DL>");
        for title in [&first, &second, &first, &oversized] {
            html.push_str(&format!("<DT><A HREF='https://example.org/'>{title}</A>"));
        }
        html.push_str("</DL>");
        fs::write(&path, html).unwrap();
        let mut db = Library::default();
        let mut transfer = Transfer::default();
        let reply = choose(&mut transfer, &tmp, &mut db, &path);
        assert_eq!(reply["count"], 2);
        assert_eq!(reply["skipped"], 2);
        assert!(confirm(&mut transfer, &tmp.0, &mut db, &reply["token"], 7).refresh);
        assert_eq!(db.stars[0].title, first);
        assert_eq!(db.stars[1].title, second);
        let mut edit = json!({"cmd":"saveBookmark","index":0,"original":db.stars[0],
                              "title":first,"url":"https://example.org/updated"});
        crate::bookmarks::save(&mut db.stars, &edit).unwrap();
        assert_eq!(db.stars[0].title, first);
        edit["original"] = json!(db.stars[0]);
        edit["title"] = json!("Shorter title");
        crate::bookmarks::save(&mut db.stars, &edit).unwrap();
        assert_eq!(db.stars[0].title, "Shorter title");
    }

    #[test]
    fn unsupported_and_oversized_exports_fail_before_the_picker() {
        let tmp = Temp::new();
        let mut t = Transfer::default();
        let mut db = Library::default();
        let mut long = item("Too long");
        long.url.push_str(&"x".repeat(4096));
        for (stars, error) in [
            (vec![item("First"), long], UNSUPPORTED),
            (vec![item("Saved"); 10_001], SIZE),
        ] {
            db.stars = stars;
            let reply = t
                .handle(
                    &json!({"cmd":"exportBookmarkFile"}),
                    1,
                    &tmp.0,
                    &mut db,
                    |_| panic!("Picker opened for invalid export"),
                )
                .unwrap();
            assert_eq!(reply.message["ok"], false);
            assert_eq!(reply.message["error"], tr(error));
            assert!(!reply.refresh);
        }
    }

    #[test]
    fn failed_writes_warn_and_never_delete_by_name() {
        let tmp = Temp::new();
        let path = tmp.0.join("incomplete.html");
        let result = write_new(&path, |file| {
            file.write_all(b"incomplete")?;
            Err(std::io::Error::other("Simulated write failure"))
        });
        assert_eq!(result, Err(INCOMPLETE));
        assert_eq!(fs::read_to_string(&path).unwrap(), "incomplete");
        #[cfg(unix)]
        {
            let target = tmp.0.join("moved.html");
            let result = write_new(&target, |_| {
                fs::rename(&target, tmp.0.join("elsewhere.html"))?;
                fs::write(&target, b"unrelated")?;
                Err(std::io::Error::other("Simulated write failure"))
            });
            assert_eq!(result, Err(INCOMPLETE));
            assert_eq!(fs::read_to_string(&target).unwrap(), "unrelated");
        }
    }

    #[test]
    fn exports_only_bookmarks_and_never_replaces_a_file() {
        let tmp = Temp::new();
        let path = tmp.0.join("out.html");
        let mut db = Library::default();
        db.history.push(item("Private history"));
        db.pins.push(item("Private pin"));
        let mut t = Transfer::default();
        let export = json!({"cmd":"exportBookmarkFile"});
        let empty = t.handle(&export, 1, &tmp.0, &mut db, |_| panic!()).unwrap();
        assert_eq!(empty.message["ok"], false);
        db.stars.push(item("Bookmark"));
        let cancelled = t.handle(&export, 1, &tmp.0, &mut db, |_| Ok(None)).unwrap();
        assert_eq!(cancelled.message["cancelled"], true);
        let response = t
            .handle(&export, 1, &tmp.0, &mut db, |save| {
                assert!(save);
                Ok(Some(path.clone()))
            })
            .unwrap();
        assert_eq!(response.message["count"], 1);
        assert!(!response.refresh);
        let content = fs::read_to_string(&path).unwrap();
        assert!(!content.contains("Private"));
        assert_eq!(write(&path, &[item("Replacement")]), Err(EXPORT));
        assert_eq!(fs::read_to_string(&path).unwrap(), content);
        let repeated = choose(&mut t, &tmp, &mut db, &path);
        assert_eq!(repeated["count"], 0);
        assert_eq!(repeated["skipped"], 1);
        assert!(t.pending.is_none());
        let bad = tmp.0.join("bookmark.txt");
        assert_eq!(write(&bad, &db.stars), Err(EXPORT));
        assert!(!bad.exists());
        assert!(read(&bad).is_err());
        assert!(!html_file(Path::new("relative.html")));
        let too_big = tmp.0.join("long.html");
        File::create(&too_big)
            .unwrap()
            .set_len(MAX_BYTES + 1)
            .unwrap();
        assert_eq!(read(&too_big).unwrap_err(), INVALID);
    }
}
