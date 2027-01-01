use i18n::tr;
mod browser;
mod engine;
mod find;
mod frame;
mod idle;
mod startup;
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
    ExpireBlank,
    IdleSweep,
    IdleWakeFailed,
    IdleResult(u64, u64, bool),
    Captured(bool),
    FindReady(u64, bool, bool),
    PageHistory(page_history::Query, Vec<page_history::Entry>),
    HistoryUnavailable(u64),
    Command(Value),
    Loading(u64, bool, NavigationToken),
    Visit(u64, NavigationToken),
    Update(u64),
    Video(u64, bool),
    FocusPage(u64),
    Icon(u64),
    IconData(u64, String),
}
thread_local! {
    static QUEUE:RefCell<VecDeque<(Event, Option<ViewSource>)>>=RefCell::new(VecDeque::new());
    static OWNER:Cell<HWND>=Cell::new(HWND::default());
}
fn post(e: Event) {
    post_from(e, None)
}
fn post_from(e: Event, source: Option<ViewSource>) {
    let queued = QUEUE.with(|q| {
        let mut q = q.borrow_mut();
        // WM_SIZE and WM_DPICHANGED can request the same layout together.
        // Resize reads live geometry, so only adjacent frame requests can merge.
        if matches!(
            (&e, &source, q.back()),
            (Event::Resize, None, Some((Event::Resize, None)))
        ) {
            return false;
        }
        // Update reads the live title, URL, navigation state and zoom together.
        // Only an adjacent request from the same controller can reuse that read.
        if let (Event::Update(id), Some(view), Some((Event::Update(last), Some(previous)))) =
            (&e, &source, q.back())
        {
            if id == last && view.ptr_eq(previous) {
                return false;
            }
        }
        q.push_back((e, source));
        true
    });
    if !queued {
        return;
    }
    OWNER.with(|h| unsafe {
        if !h.get().0.is_null() {
            let _ = PostMessageW(Some(h.get()), WM_APP + 11, WPARAM(0), LPARAM(0));
        }
    });
}
fn next_event() -> Option<Event> {
    while let Some((event, source)) = QUEUE.with(|q| q.borrow_mut().pop_front()) {
        // A tab can be reselected and get a different controller under the same ID.
        if source.is_some_and(|s| s.strong_count() == 0) {
            continue;
        }
        // A visit can also be deferred and re-posted while the shell starts.
        if let Event::Loading(_, _, token) | Event::Visit(_, token) = &event {
            if !token.current() {
                continue;
            }
        }
        return Some(event);
    }
    None
}

#[test]
fn only_adjacent_frame_resizes_coalesce() {
    for event in [
        Event::Resize,
        Event::Resize,
        Event::Moved,
        Event::Resize,
        Event::Command(json!({"cmd":"syncTabs"})),
        Event::Resize,
        Event::Resize,
        Event::Update(2),
        Event::Resize,
    ] {
        post(event);
    }
    assert!(matches!(next_event(), Some(Event::Resize)));
    assert!(matches!(next_event(), Some(Event::Moved)));
    assert!(matches!(next_event(), Some(Event::Resize)));
    assert!(matches!(next_event(), Some(Event::Command(m)) if m["cmd"] == "syncTabs"));
    assert!(matches!(next_event(), Some(Event::Resize)));
    assert!(matches!(next_event(), Some(Event::Update(2))));
    assert!(matches!(next_event(), Some(Event::Resize)));
    assert!(next_event().is_none());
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
    let origin = std::time::Instant::now();
    let Ok(test) = visit_check::self_test(std::env::args_os().skip(1)) else {
        std::process::exit(2);
    };
    let base = if test {
        let Ok(dir) = startup::test_dir(origin) else {
            std::process::exit(2);
        };
        dir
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
    let (mut loaded, backup) = profile::open_for_startup(dir)?;
    startup::mark("profile_ready");
    CoInitializeEx(None, COINIT_APARTMENTTHREADED).ok()?;
    Frame::init_dpi();
    i18n::select(loaded.library.locale);
    let lang = Some(loaded.library.locale.web());
    if test && std::env::args_os().any(|a| a == "--benchmark-next-renderer") {
        loaded.library.spare_renderer = true;
    }
    let (env, frame) = environment(&dir.join("WebView2"), lang, loaded.library.spare_renderer)?;
    let h = frame.hwnd;
    // Cancel the startup watchdog on ready. Smoke runs keep it until exit.
    if SetTimer(Some(h), 44, 45000, None) == 0 {
        return Err("Could not start the interface timer".into());
    }
    // Start the shell controller while checking the recovery copy. Messages
    // are dispatched only after the check, before the first profile change.
    create(&env, frame.bar, 0)?;
    backup.finish(dir, &mut loaded);
    let mut app = Browser::new(frame, env, dir, test, loaded)?;
    let mut msg = MSG::default();
    while GetMessageW(&mut msg, None, 0, 0).0 > 0 {
        let _ = TranslateMessage(&msg);
        DispatchMessageW(&msg);
        loop {
            let Some(event) = next_event() else {
                break;
            };
            if !app.on(event)? {
                vault::expire(h);
                drop(app);
                OWNER.with(|o| o.set(HWND::default()));
                let _ = DestroyWindow(h);
                CoUninitialize();
                startup::save(dir)?;
                return Ok(());
            }
        }
    }
    Ok(())
}
