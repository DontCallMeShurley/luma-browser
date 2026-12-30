use i18n::tr;
mod browser;
mod engine;
mod find;
mod frame;
mod vault;
use browser::Browser;
use engine::*;
use frame::Frame;
use library::*;
use serde_json::{json, Value};
use std::{
    cell::{Cell, RefCell},
    collections::VecDeque,
    fs,
    path::{Path, PathBuf},
};
use webview2_com::{Microsoft::Web::WebView2::Win32::*, *};
use windows::{
    core::{w, Interface, BOOL, HSTRING, PCWSTR, PWSTR},
    Win32::{Foundation::*, System::Com::*, UI::WindowsAndMessaging::*},
};

enum Event {
    Created(u64, ICoreWebView2Controller),
    Error(u64, String),
    Resize,
    Moved,
    Quit,
    Timeout,
    Captured(bool),
    FindReady(u64, bool, bool),
    Command(Value),
    Loading(u64, bool),
    Visit(u64),
    Update(u64),
    Video(u64, bool),
    FocusPage(u64),
    Icon(u64),
    IconData(u64, String),
}
thread_local! {
    static QUEUE:RefCell<VecDeque<Event>>=RefCell::new(VecDeque::new());
    static OWNER:Cell<HWND>=Cell::new(HWND::default());
}
fn post(e: Event) {
    QUEUE.with(|q| q.borrow_mut().push_back(e));
    OWNER.with(|h| unsafe {
        if !h.get().0.is_null() {
            let _ = PostMessageW(Some(h.get()), WM_APP + 11, WPARAM(0), LPARAM(0));
        }
    });
}
fn trace(line: &str) {
    if std::env::args_os().any(|s| s == "--self-test")
        && !std::env::args_os().any(|s| s.to_string_lossy().starts_with("--benchmark-port="))
    {
        use std::io::Write;
        let dir = std::env::temp_dir().join(format!("LumaCheck-{}", std::process::id()));
        if let Ok(mut file) = fs::OpenOptions::new()
            .append(true)
            .create(true)
            .open(dir.join("trace.txt"))
        {
            let _ = writeln!(file, "{}", line.chars().take(140).collect::<String>());
        }
    }
}
fn main() {
    let test = std::env::args_os().any(|s| s == "--self-test");
    let base = if test {
        std::env::temp_dir().join(format!("LumaCheck-{}", std::process::id()))
    } else {
        PathBuf::from(std::env::var_os("LOCALAPPDATA").unwrap_or_default()).join("LumaBrowser")
    };
    let _ = fs::create_dir_all(&base);
    let result = unsafe { run(&base, test) };
    if let Err(e) = result {
        let _ = fs::write(base.join("error.log"), format!("{e:?}"));
        if !test {
            unsafe {
                MessageBoxW(
                    None,
                    &HSTRING::from(format!("{}\n{e}", tr("Luma could not start."))),
                    w!("Luma"),
                    MB_ICONERROR,
                );
            }
        }
        std::process::exit(1);
    }
}

unsafe fn run(dir: &Path, test: bool) -> Outcome<()> {
    let Some(_owner) = profile::acquire(dir)? else {
        if !test {
            if let Ok(existing) = FindWindowW(w!("Luma.Native.Browser.1"), PCWSTR::null()) {
                if IsWindowVisible(existing).as_bool() {
                    if IsIconic(existing).as_bool() {
                        let _ = ShowWindow(existing, SW_RESTORE);
                    }
                    let _ = SetForegroundWindow(existing);
                    return Ok(());
                }
            }
        }
        return Err(
            "This profile is already open in Luma. Wait for the window to open or close.".into(),
        );
    };
    let loaded = profile::open(dir)?;
    CoInitializeEx(None, COINIT_APARTMENTTHREADED).ok()?;
    let frame = Frame::create()?;
    let h = frame.hwnd;
    OWNER.with(|o| o.set(h));
    i18n::select(loaded.library.locale);
    let lang = Some(loaded.library.locale.web());
    let env = environment(&dir.join("WebView2"), lang)?;
    if test {
        SetTimer(Some(h), 44, 45000, None);
    }
    let mut app = Browser::new(frame, env, dir, test, loaded)?;
    let mut msg = MSG::default();
    while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
        let _ = TranslateMessage(&msg);
        DispatchMessageW(&msg);
        loop {
            let Some(event) = QUEUE.with(|q| q.borrow_mut().pop_front()) else {
                break;
            };
            if !app.on(event)? {
                vault::expire(h);
                drop(app);
                OWNER.with(|o| o.set(HWND::default()));
                let _ = DestroyWindow(h);
                CoUninitialize();
                return Ok(());
            }
        }
    }
    Ok(())
}
