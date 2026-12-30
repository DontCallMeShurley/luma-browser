//! User-selected CSV imports only. No browser databases or session data.
//! Protect the index and each secret separately. UI receives no password.
use super::*;
use base64::{engine::general_purpose::STANDARD, Engine};
use serde::{Deserialize, Serialize};
use std::{collections::HashSet, io::Read};
use windows::Win32::{
    Security::Cryptography::*,
    System::{DataExchange::*, Memory::*},
    UI::Shell::{
        Common::COMDLG_FILTERSPEC, FileOpenDialog, IFileOpenDialog, FOS_DONTADDTORECENT,
        FOS_FILEMUSTEXIST, FOS_FORCEFILESYSTEM, FOS_NOCHANGEDIR, FOS_PATHMUSTEXIST,
        SIGDN_FILESYSPATH,
    },
};
use zeroize::{Zeroize, Zeroizing};
type VResult<T> = std::result::Result<T, &'static str>;
const BAD_FILE: &str =
    "Choose a Google Password Manager CSV containing url, username and password columns.";
const BAD_STORE: &str =
    "The vault is unavailable. Check your Windows account. Your data has not changed.";
const BAD_CLIP: &str = "The clipboard is busy. Try again.";
const WRONG_SITE: &str = "Open the matching HTTPS site and choose the entry again.";
const FILE: &str = "LumaPasswords.v1";
const MAX_BYTES: u64 = 16 * 1024 * 1024;
const MAX_ROWS: usize = 10000;

#[derive(Serialize, Deserialize)]
struct Entry {
    site: String,
    login: String,
    protected: String,
}
#[derive(Default, Serialize, Deserialize)]
struct Store {
    entries: Vec<Entry>,
}
#[derive(Default, Serialize)]
struct Report {
    added: usize,
    duplicate: usize,
    skipped: usize,
}
fn protect(bytes: &[u8], scope: &str, seal: bool) -> VResult<Zeroizing<Vec<u8>>> {
    let data = CRYPT_INTEGER_BLOB {
        cbData: bytes.len().try_into().map_err(|_| BAD_STORE)?,
        pbData: bytes.as_ptr() as *mut u8,
    };
    let purpose = CRYPT_INTEGER_BLOB {
        cbData: scope.len() as u32,
        pbData: scope.as_ptr() as *mut u8,
    };
    let mut output = CRYPT_INTEGER_BLOB::default();
    unsafe {
        if seal {
            CryptProtectData(
                &data,
                w!("Luma Browser"),
                Some(&purpose),
                None,
                None,
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut output,
            )
        } else {
            CryptUnprotectData(
                &data,
                None,
                Some(&purpose),
                None,
                None,
                CRYPTPROTECT_UI_FORBIDDEN,
                &mut output,
            )
        }
        .map_err(|_| BAD_STORE)?;
        if output.pbData.is_null() {
            return Err(BAD_STORE);
        }
        let mem = std::slice::from_raw_parts_mut(output.pbData, output.cbData as usize);
        let result = Zeroizing::new(mem.to_vec());
        mem.zeroize();
        let _ = LocalFree(Some(HLOCAL(output.pbData.cast())));
        Ok(result)
    }
}
fn origin(text: &str, importing: bool) -> Option<String> {
    let mut u = url::Url::parse(&safe_url(text)?).ok()?;
    if u.scheme() == "http" && importing && u.port().is_none() {
        u.set_scheme("https").ok()?;
    }
    if u.scheme() != "https" {
        return None;
    }
    Some(u.origin().ascii_serialization())
}
fn scope(site: &str, login: &str) -> String {
    format!("Luma/entry/1/{site}\0{login}")
}
impl Store {
    fn load(dir: &Path) -> VResult<Self> {
        let path = dir.join(FILE);
        match fs::metadata(&path) {
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Self::default()),
            Ok(m) if m.is_file() && m.len() < 64 * 1024 * 1024 => (),
            _ => return Err(BAD_STORE),
        }
        let b = fs::read(path).map_err(|_| BAD_STORE)?;
        serde_json::from_slice(&protect(&b, "Luma/index/1", false)?).map_err(|_| BAD_STORE)
    }
    fn save(&self, dir: &Path) -> VResult<()> {
        let b = Zeroizing::new(serde_json::to_vec(self).map_err(|_| BAD_STORE)?);
        let data = protect(&b, "Luma/index/1", true)?;
        if data.len() >= 64 * 1024 * 1024 {
            return Err(BAD_STORE);
        }
        let path = dir.join(FILE);
        let tmp = dir.join(format!("LumaPasswords-{}.tmp", std::process::id()));
        fs::write(&tmp, &*data).map_err(|_| BAD_STORE)?;
        fs::rename(&tmp, path).map_err(|_| BAD_STORE)
    }
    fn merge(&mut self, input: &[u8]) -> VResult<Report> {
        let mut r = csv::ReaderBuilder::new().flexible(false).from_reader(input);
        let h = r.headers().map_err(|_| BAD_FILE)?;
        let col = |name: &str| {
            h.iter()
                .position(|s| s.trim().eq_ignore_ascii_case(name))
                .ok_or(BAD_FILE)
        };
        let (url, usr, pw) = (col("url")?, col("username")?, col("password")?);
        let mut known: HashSet<_> = self
            .entries
            .iter()
            .map(|e| (e.site.clone(), e.login.clone()))
            .collect();
        let mut out = Report::default();
        let mut batch = Vec::new();
        for (idx, row) in r.records().enumerate() {
            if idx >= MAX_ROWS {
                return Err("A file can contain up to 10,000 entries.");
            }
            let row = row.map_err(|_| BAD_FILE)?;
            let Some(site) = origin(row[url].trim(), true) else {
                out.skipped += 1;
                continue;
            };
            let login = &row[usr];
            let secret = &row[pw];
            if login.len() > 1024
                || login.chars().any(char::is_control)
                || secret.is_empty()
                || secret.len() > 8192
                || secret.contains('\0')
            {
                out.skipped += 1;
                continue;
            }
            if !known.insert((site.clone(), login.to_owned())) {
                out.duplicate += 1;
                continue;
            }
            if known.len() > MAX_ROWS {
                return Err("The vault can hold up to 10,000 entries.");
            }
            let encrypted = protect(secret.as_bytes(), &scope(&site, login), true)?;
            batch.push(Entry {
                site,
                login: login.into(),
                protected: STANDARD.encode(&*encrypted),
            });
            out.added += 1;
        }
        self.entries.extend(batch);
        Ok(out)
    }
}

unsafe fn choose_csv(h: HWND) -> VResult<Option<PathBuf>> {
    let err = "Could not open the CSV file picker.";
    let filter = HSTRING::from(tr("Chrome passwords (*.csv)"));
    let picker: IFileOpenDialog =
        CoCreateInstance(&FileOpenDialog, None, CLSCTX_INPROC_SERVER).map_err(|_| err)?;
    picker
        .SetOptions(
            FOS_DONTADDTORECENT
                | FOS_FILEMUSTEXIST
                | FOS_FORCEFILESYSTEM
                | FOS_NOCHANGEDIR
                | FOS_PATHMUSTEXIST,
        )
        .map_err(|_| err)?;
    picker
        .SetTitle(&HSTRING::from(tr("Import passwords into Luma")))
        .map_err(|_| err)?;
    picker
        .SetFileTypes(&[COMDLG_FILTERSPEC {
            pszName: PCWSTR(filter.as_ptr()),
            pszSpec: w!("*.csv"),
        }])
        .map_err(|_| err)?;
    if let Err(e) = picker.Show(Some(h)) {
        if e.code().0 as u32 == 0x800704c7 {
            return Ok(None);
        }
        return Err(err);
    }
    let name = picker
        .GetResult()
        .and_then(|v| v.GetDisplayName(SIGDN_FILESYSPATH))
        .map_err(|_| err)?;
    let path = PathBuf::from(take_pwstr(name));
    if !path
        .extension()
        .is_some_and(|e| e.eq_ignore_ascii_case("csv"))
        || path.to_string_lossy().starts_with(r"\\")
    {
        return Err("Choose a CSV on a local drive.");
    }
    Ok(Some(path))
}
unsafe fn import(h: HWND, dir: &Path) -> VResult<Option<Report>> {
    let Some(path) = choose_csv(h)? else {
        return Ok(None);
    };
    let err = "Could not read this file. Choose a local CSV of up to 16 MB.";
    let f = fs::File::open(&path).map_err(|_| err)?;
    let meta = f.metadata().map_err(|_| err)?;
    if !meta.is_file() || meta.len() > MAX_BYTES {
        return Err(err);
    }
    let mut input = Zeroizing::new(Vec::with_capacity(meta.len() as usize));
    f.take(MAX_BYTES + 1)
        .read_to_end(&mut input)
        .map_err(|_| err)?;
    if input.len() as u64 > MAX_BYTES {
        return Err(err);
    }
    let mut db = Store::load(dir)?;
    let result = db.merge(&input)?;
    drop(input);
    if result.added > 0 {
        let prompt=tr("Add {added} entries to the Luma vault?\n\nAlready saved {duplicate}. Skipped {skipped}.\nWindows will protect these entries for your account. Chrome sessions stay in Chrome.\n\nAfter checking your entries, delete the plain-text CSV.")
            .replace("{added}",&result.added.to_string()).replace("{duplicate}",&result.duplicate.to_string()).replace("{skipped}",&result.skipped.to_string());
        if MessageBoxW(
            Some(h),
            &HSTRING::from(prompt),
            &HSTRING::from(tr("Luma • Import passwords")),
            MB_YESNO | MB_DEFBUTTON2 | MB_ICONQUESTION,
        ) != IDYES
        {
            return Ok(None);
        }
        db.save(dir)?;
    }
    Ok(Some(result))
}

pub fn panel(dir: &Path, current: &str) -> VResult<Value> {
    let db = Store::load(dir)?;
    let site = origin(current, false);
    let mut sites = std::collections::BTreeMap::new();
    let mut accounts = vec![];
    for (i, e) in db.entries.iter().enumerate() {
        *sites.entry(e.site.clone()).or_insert(0usize) += 1;
        if Some(&e.site) == site.as_ref() {
            let label = if e.login.is_empty() {
                tr("No username").to_string()
            } else {
                let mut c = e.login.chars();
                let first = c.next().unwrap_or('•');
                let tail = c.next_back().unwrap_or('•');
                format!("{first}•••{tail}")
            };
            accounts.push(json!({"index":i,"label":label,"hasLogin":!e.login.is_empty()}))
        }
    }
    Ok(
        json!({"kind":"vault","total":db.entries.len(),"site":site,"accounts":accounts,"sites":sites}),
    )
}
pub unsafe fn picker(h: HWND, dir: &Path) -> VResult<Option<Value>> {
    Ok(import(h, dir)?.map(|r| json!({"kind":"imported","report":r})))
}

thread_local! {static OUR_CLIP:Cell<Option<u32>>=const{Cell::new(None)};}
struct Clip;
impl Drop for Clip {
    fn drop(&mut self) {
        unsafe {
            let _ = CloseClipboard();
        }
    }
}
unsafe fn set_clip(format: u32, data: &[u16]) -> VResult<()> {
    let size = std::mem::size_of_val(data);
    let mem = GlobalAlloc(GMEM_MOVEABLE, size).map_err(|_| BAD_CLIP)?;
    let ptr = GlobalLock(mem);
    if ptr.is_null() {
        let _ = GlobalFree(Some(mem));
        return Err(BAD_CLIP);
    }
    std::ptr::copy_nonoverlapping(data.as_ptr(), ptr.cast(), data.len());
    let _ = GlobalUnlock(mem);
    if SetClipboardData(format, Some(HANDLE(mem.0))).is_err() {
        let p = GlobalLock(mem);
        if !p.is_null() {
            std::slice::from_raw_parts_mut(p as *mut u8, size).zeroize();
            let _ = GlobalUnlock(mem);
        }
        let _ = GlobalFree(Some(mem));
        return Err(BAD_CLIP);
    }
    Ok(())
}
unsafe fn put(h: HWND, text: &str) -> VResult<()> {
    let private = RegisterClipboardFormatW(w!("ExcludeClipboardContentFromMonitorProcessing"));
    if private == 0 {
        return Err(BAD_CLIP);
    }
    let utf16 = Zeroizing::new(
        text.encode_utf16()
            .chain(std::iter::once(0))
            .collect::<Vec<_>>(),
    );
    OpenClipboard(Some(h)).map_err(|_| BAD_CLIP)?;
    let _guard = Clip;
    EmptyClipboard().map_err(|_| BAD_CLIP)?;
    set_clip(private, &[1, 0])?;
    if SetTimer(Some(h), 45, 30000, None) == 0 {
        return Err(BAD_CLIP);
    }
    set_clip(13, &utf16)?; // CF_UNICODETEXT
    OUR_CLIP.set(Some(GetClipboardSequenceNumber()));
    Ok(())
}
pub unsafe fn expire(h: HWND) {
    let Some(seq) = OUR_CLIP.get() else {
        let _ = KillTimer(Some(h), 45);
        return;
    };
    if OpenClipboard(Some(h)).is_err() {
        SetTimer(Some(h), 45, 500, None);
        return;
    }
    let _guard = Clip;
    if GetClipboardSequenceNumber() == seq && GetClipboardOwner().ok() == Some(h) {
        let _ = EmptyClipboard();
    }
    OUR_CLIP.set(None);
    let _ = KillTimer(Some(h), 45);
}

// Only an explicit click in the trusted toolbar can request a single field.
// Recheck the actual top-level HTTPS origin after the modal confirmation.
pub unsafe fn copy_one(
    h: HWND,
    dir: &Path,
    view: &View,
    index: usize,
    password: bool,
) -> VResult<()> {
    let db = Store::load(dir)?;
    let e = db.entries.get(index).ok_or(WRONG_SITE)?;
    let matches = || origin(&read_str(|p| view.web.Source(p)), false).as_ref() == Some(&e.site);
    if !matches() {
        return Err(WRONG_SITE);
    }
    if password {
        let text=tr("Copy the password for {site}?\n\nOther apps can read the clipboard. Luma will clear it after 30 seconds if the contents have not changed.").replace("{site}", &e.site);
        if MessageBoxW(
            Some(h),
            &HSTRING::from(text),
            &HSTRING::from(tr("Luma • Passwords")),
            MB_YESNO | MB_DEFBUTTON2 | MB_ICONQUESTION,
        ) != IDYES
        {
            return Err("Copy canceled");
        }
        if !matches() {
            return Err(WRONG_SITE);
        }
        let encrypted = STANDARD.decode(&e.protected).map_err(|_| BAD_STORE)?;
        let plain = protect(&encrypted, &scope(&e.site, &e.login), false)?;
        put(h, std::str::from_utf8(&plain).map_err(|_| BAD_STORE)?)
    } else {
        put(h, &e.login)
    }
}
pub unsafe fn forget(h: HWND, dir: &Path) -> VResult<()> {
    if MessageBoxW(Some(h),&HSTRING::from(tr("Delete all passwords imported into Luma? This cannot be undone. Chrome passwords and WebView2 autofill will stay unchanged.")),&HSTRING::from(tr("Luma • Delete passwords")),MB_YESNO|MB_ICONWARNING|MB_DEFBUTTON2)==IDYES{
        expire(h);
        Store::default().save(dir)?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn only_matching_sites() {
        assert!(origin("http://example.org/", false).is_none());
        assert!(origin("data:,hello", true).is_none());
        assert!(origin("https://user@site.test", true).is_none());
        assert_eq!(
            origin("https://EXAMPLE.org/path?a=5", true).as_deref(),
            Some("https://example.org")
        );
        assert_ne!(
            origin("https://example.org/", false),
            origin("https://example.org.other.test/", false)
        );
        assert_ne!(
            origin("https://site.test:8443", false),
            origin("https://site.test", false)
        );
    }
    #[test]
    fn synthetic_import() {
        let dir = std::env::temp_dir().join(format!(
            "LumaDemo-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        fs::create_dir(&dir).unwrap();
        let data="\u{feff}name,url,username,password,note\r\nmock,https://Example.org/a,fake-user,\"mock,quoted\"\"sample\",sample\r\nmock,https://example.org/b,fake-user,another,1\r\nother,https://example.org/,fake-second,xxx,1\r\nbad,javascript:invalid,one,pw,1\r\nnull,https://example.org,blank,,empty\r\n";
        let mut db = Store::default();
        let r = db.merge(data.as_bytes()).unwrap();
        assert_eq!((r.added, r.duplicate, r.skipped), (2, 1, 2));
        db.save(&dir).unwrap();
        let contents = fs::read(dir.join(FILE)).unwrap();
        assert!(!String::from_utf8_lossy(&contents).contains("fake-user"));
        let mut db = Store::load(&dir).unwrap();
        assert_eq!(db.merge(data.as_bytes()).unwrap().added, 0);
        assert_eq!(
            panel(&dir, "https://different.test/").unwrap()["accounts"]
                .as_array()
                .unwrap()
                .len(),
            0
        );
        let view = panel(&dir, "https://example.org/").unwrap();
        assert_eq!(view["accounts"].as_array().unwrap().len(), 2);
        assert!(!view.to_string().contains("mock,quoted"));
        let e = &db.entries[0];
        let enc = STANDARD.decode(&e.protected).unwrap();
        assert!(protect(&enc, "wrong", false).is_err());
        assert!(
            protect(&enc, &scope(&e.site, &e.login), false)
                .unwrap()
                .as_slice()
                == "mock,quoted\"sample".as_bytes()
        );
        fs::remove_file(dir.join(FILE)).unwrap();
        fs::remove_dir(&dir).unwrap()
    }
    #[test]
    fn invalid_schema() {
        let mut db = Store::default();
        assert!(db.merge(b"foo,bar\n1,2").is_err());
        assert!(db
            .merge(b"url,username,password\nhttps://example.org,x,one\nbroken,2")
            .is_err());
        assert!(db.entries.is_empty());
    }
}
