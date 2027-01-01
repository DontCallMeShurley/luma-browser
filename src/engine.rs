use super::*;
use std::rc::{Rc, Weak};
use std::sync::mpsc;
use windows::Win32::UI::Input::KeyboardAndMouse::*;

pub type Outcome<T> = std::result::Result<T, Box<dyn std::error::Error>>;
// Only the host writes these properties. Do not call into WebView2 on an
// unchanged layout. Forget the previous value after any failed setter.
#[derive(Default)]
struct Applied<T: Copy>(Cell<Option<T>>);
impl<T: Copy + PartialEq> Applied<T> {
    fn update(&self, value: T, apply: impl FnOnce() -> bool) {
        if self.0.get() != Some(value) {
            self.0.set(apply().then_some(value));
        }
    }
}

// Only the controller owner holds a strong reference. Queued callbacks keep
// their original source even when the same tab wakes with a new controller.
pub(super) type ViewSource = Weak<Cell<Navigation>>;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Navigation {
    Initial,
    Pending(u64),
    Succeeded(u64),
    Failed(u64),
}

// Navigate submits a fresh GET. Never retry a page's own navigation via
// Reload, which can submit form data or reload an older document.
#[derive(Default)]
enum DirectGet {
    #[default]
    None,
    Issued(String),
    Pending(u64, String),
    Failed(u64, String, u64),
}

impl DirectGet {
    fn redirect(&mut self, nav: u64) {
        // Redirect callbacks can arrive after a different address was
        // submitted, even after its error page has appeared. Only the
        // still-pending request that redirected loses eligibility.
        if matches!(self, Self::Pending(id, _) if *id == nav) {
            *self = Self::None;
        }
    }

    fn start(&mut self, nav: u64, url: &str, direct: bool) {
        if let Self::Issued(original) = std::mem::take(self) {
            if direct && original == url {
                *self = Self::Pending(nav, original);
            }
        }
    }

    fn finish(&mut self, nav: u64, error: COREWEBVIEW2_WEB_ERROR_STATUS) {
        if !matches!(self, Self::Pending(id, _) if *id == nav) {
            return;
        }
        let Self::Pending(_, url) = std::mem::take(self) else {
            return;
        };
        if matches!(
            error,
            COREWEBVIEW2_WEB_ERROR_STATUS_CANNOT_CONNECT
                | COREWEBVIEW2_WEB_ERROR_STATUS_CONNECTION_RESET
                | COREWEBVIEW2_WEB_ERROR_STATUS_DISCONNECTED
                | COREWEBVIEW2_WEB_ERROR_STATUS_HOST_NAME_NOT_RESOLVED
                | COREWEBVIEW2_WEB_ERROR_STATUS_SERVER_UNREACHABLE
                | COREWEBVIEW2_WEB_ERROR_STATUS_TIMEOUT
        ) {
            // Navigation IDs can repeat after unloading and recreating a view.
            thread_local! {static TICKET: Cell<u64> = const {Cell::new(0)};}
            let ticket = TICKET.get() + 1;
            TICKET.set(ticket);
            *self = Self::Failed(nav, url, ticket);
        }
    }

    fn token(&self, navigation: Navigation, url: &str) -> Option<u64> {
        match self {
            Self::Failed(nav, original, ticket)
                if navigation == Navigation::Failed(*nav) && original == url =>
            {
                Some(*ticket)
            }
            _ => None,
        }
    }
}

// The browser reads the controller's live Source when handling an event. Check
// the ID both in the callback and again after any time spent in the UI queue.
#[derive(Clone)]
pub(super) struct NavigationToken {
    view: ViewSource,
    id: u64,
}

impl NavigationToken {
    pub(super) fn new(view: &ViewSource, id: u64) -> Self {
        Self {
            view: view.clone(),
            id,
        }
    }

    fn start(self, tab: u64, redirect: bool) {
        let Some(view) = self.view.upgrade() else {
            return;
        };
        // Redirects repeat the original navigation ID. A late redirect cannot
        // make its superseded navigation current again.
        if redirect && view.get() != Navigation::Pending(self.id) {
            return;
        }
        view.set(Navigation::Pending(self.id));
        post(Event::Loading(tab, true, self));
    }

    fn finish(self, tab: u64, success: bool) {
        let Some(view) = self.view.upgrade() else {
            return;
        };
        if view.get() != Navigation::Pending(self.id) {
            return;
        }
        if success {
            view.set(Navigation::Succeeded(self.id));
            // A visit completes loading and refreshes the same controller.
            // Sending both events would read and publish the tab twice.
            post(Event::Visit(tab, self));
        } else {
            view.set(Navigation::Failed(self.id));
            post(Event::Loading(tab, false, self));
        }
    }

    pub(super) fn pending(&self) -> bool {
        self.view
            .upgrade()
            .is_some_and(|view| view.get() == Navigation::Pending(self.id))
    }

    pub(super) fn current(&self) -> bool {
        self.view.upgrade().is_some_and(|view| match view.get() {
            Navigation::Initial => false,
            Navigation::Pending(id) | Navigation::Succeeded(id) | Navigation::Failed(id) => {
                id == self.id
            }
        })
    }
}

fn sender(navigation: &Rc<Cell<Navigation>>) -> impl Fn(Event) + 'static {
    let source = Rc::downgrade(navigation);
    move |event| post_from(event, Some(source.clone()))
}

/// Only the shell controller has a gate. No page can acquire one.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum ShellPhase {
    Initial,
    Booting,
    ReadyPending,
    Fallback,
    Loading(u64),
    Running,
}

impl ShellPhase {
    fn accept_command(gate: &Cell<Self>, message: &Value) -> bool {
        // WebView2 can deliver ready before the ExecuteScript completion.
        // Hold just that signal. Do not accept commands until both the
        // trusted document and successful execution have been confirmed.
        match gate.get() {
            Self::Running => true,
            Self::Booting if *message == json!({"cmd":"ready"}) => {
                gate.set(Self::ReadyPending);
                false
            }
            _ => false,
        }
    }

    fn allow_navigation(gate: &Cell<Self>, id: u64, url: &str, redirect: bool) -> bool {
        if gate.get() != Self::Fallback || redirect {
            return false;
        }
        // Some runtimes report the encoded document in NavigationStarting.
        // The smoke and benchmark drivers change only the separate script.
        if url != "about:blank" {
            use base64::{engine::general_purpose::STANDARD, Engine};
            let Some(data) = url.strip_prefix("data:text/html;charset=utf-8;base64,") else {
                return false;
            };
            let (markup, _) = crate::shell::split_interface(crate::shell::interface_html());
            if data != STANDARD.encode(markup) {
                return false;
            }
        }
        gate.set(Self::Loading(id));
        true
    }
}

pub struct ShellDocument {
    combined: HSTRING,
    markup: HSTRING,
    script: String,
}

impl ShellDocument {
    // Only the static, script-free markup is written into the initial document.
    // An explicit false response means the application script has not run.
    fn bootstrap(markup: &str) -> String {
        let quoted = serde_json::to_string(&markup).expect("Embedded shell markup");
        format!(
            r#"(() => {{
            try {{
                if (top !== self || location.href !== "about:blank" || document.body?.children.length) return false;
                document.open();
                document.write({quoted});
                document.close();
                return document.compatMode === "CSS1Compat" &&
                    !!document.getElementById("tabs") && !!document.getElementById("address") &&
                    typeof window.chrome?.webview?.postMessage === "function" &&
                    typeof window.chrome?.webview?.addEventListener === "function" &&
                    top === self && location.href === "about:blank";
            }} catch {{ return false; }}
        }})()"#
        )
    }
    pub fn new(html: &str) -> Self {
        let (markup, script) = crate::shell::split_interface(html);
        let bootstrap = Self::bootstrap(&markup);
        // One IPC round trip. Keep the application's strict mode directive
        // first in its own function. Do not evaluate any page-supplied text.
        let combined = format!("({bootstrap}) ? (() => {{\n{script}\nreturn true;\n}})() : false");
        Self {
            combined: HSTRING::from(combined.as_str()),
            markup: HSTRING::from(markup.as_str()),
            script,
        }
    }
}

fn shell_error() {
    post(Event::Error(
        0,
        "Could not initialize the local interface".into(),
    ));
}

// Never fall back or retry once the application script has been submitted.
unsafe fn start_shell(web: &ICoreWebView2, gate: &Cell<ShellPhase>, script: &HSTRING) {
    if read_str(|s| web.Source(s)) != "about:blank" {
        return shell_error();
    }
    if gate.replace(ShellPhase::Running) == ShellPhase::Running {
        return;
    }
    let done = ExecuteScriptCompletedHandler::create(Box::new(|result, value| {
        if result.is_err() || value != "true" {
            shell_error();
        }
        Ok(())
    }));
    if web.ExecuteScript(script, &done).is_err() {
        shell_error();
    }
}

// Older runtimes may not have a usable initial document. Allow just one
// host-initiated local navigation and match its completion by navigation ID.
unsafe fn fallback_shell(
    web: &ICoreWebView2,
    gate: Rc<Cell<ShellPhase>>,
    doc: &ShellDocument,
) -> windows::core::Result<()> {
    if gate.get() != ShellPhase::Initial {
        return Ok(());
    }
    gate.set(ShellPhase::Fallback);
    trace("Shell fallback");
    let pending = Cell::new(Some(HSTRING::from(doc.script.as_str())));
    let mut token = 0;
    web.add_NavigationCompleted(
        &NavigationCompletedEventHandler::create(Box::new(move |sender, args| {
            let Some(args) = args else { return Ok(()) };
            let mut id = 0;
            args.NavigationId(&mut id)?;
            if gate.get() != ShellPhase::Loading(id) {
                return Ok(());
            }
            if let Some(script) = pending.take() {
                if let Some(web) = sender.filter(|_| read_bit(|ok| args.IsSuccess(ok))) {
                    start_shell(&web, &gate, &script);
                } else {
                    shell_error();
                }
            }
            Ok(())
        })),
        &mut token,
    )?;
    web.NavigateToString(&doc.markup)
}

pub struct View {
    shell: Option<Rc<Cell<ShellPhase>>>,
    visibility: Applied<bool>,
    idle: Cell<idle::Tracker>,
    reduced_memory: Applied<bool>,
    bounds: Applied<RECT>,
    navigation: Rc<Cell<Navigation>>,
    direct: Rc<RefCell<DirectGet>>,
    pub ctl: ICoreWebView2Controller,
    pub web: ICoreWebView2,
}
impl Drop for View {
    fn drop(&mut self) {
        unsafe {
            let _ = self.ctl.Close();
        }
    }
}

pub unsafe fn environment(
    folder: &Path,
    language: Option<&str>,
    spare_renderer: bool,
) -> Outcome<(ICoreWebView2Environment, Frame)> {
    let (tx, rx) = mpsc::channel();
    let path = HSTRING::from(folder.as_os_str());
    let options = CoreWebView2EnvironmentOptions::default();
    // Experimental, off by default. WebView2 owns the process lifetime and
    // may ignore this hint. Never change the user's global runtime options.
    if spare_renderer {
        options.set_additional_browser_arguments(
            "--enable-features=SpareRendererForSitePerProcess".into(),
        );
    }
    if let Some(lang) = language
        .filter(|l| l.len() < 36 && l.bytes().all(|c| c.is_ascii_alphanumeric() || c == b'-'))
    {
        options.set_language(lang.into());
    }
    let options: ICoreWebView2EnvironmentOptions = options.into();
    let handler =
        CreateCoreWebView2EnvironmentCompletedHandler::create(Box::new(move |result, env| {
            let _ = tx.send(
                result.and_then(|_| env.ok_or_else(|| windows::core::Error::from(E_POINTER))),
            );
            Ok(())
        }));
    startup::mark("engine_start");
    CreateCoreWebView2EnvironmentWithOptions(PCWSTR::null(), &path, &options, &handler)?;
    // Build the native window while WebView2 starts its processes. All COM
    // work and message dispatch remain on the original STA.
    let frame = Frame::create()?;
    OWNER.with(|o| o.set(frame.hwnd));
    startup::mark("frame_ready");
    let env = webview2_com::wait_with_pump(rx)??;
    startup::mark("engine_ready");
    Ok((env, frame))
}

pub unsafe fn create(
    env: &ICoreWebView2Environment,
    host: HWND,
    id: u64,
) -> windows::core::Result<()> {
    env.CreateCoreWebView2Controller(
        host,
        &CreateCoreWebView2ControllerCompletedHandler::create(Box::new(
            move |status, controller| {
                if let Some(c) = controller {
                    // The shell is created once, inside a frame that has not
                    // been shown yet. Content controllers always start hidden.
                    if id != 0 {
                        let _ = c.SetIsVisible(false);
                    }
                    post(Event::Created(id, c));
                } else {
                    post(Event::Error(id, format!("WebView2 {status:?}")))
                }
                Ok(())
            },
        )),
    )
}

enum BlankState<T> {
    Waiting,
    Ready(T),
    Submitted,
    Finished,
}

// Before Enter the draft owns the request. After an early Enter the tab owns
// it. The callback holds only a weak reference and never sees the address.
pub(super) struct BlankRequest<T = ICoreWebView2Controller>(Cell<BlankState<T>>);
pub(super) enum BlankClaim<T = ICoreWebView2Controller> {
    Ready(T),
    Pending(Rc<BlankRequest<T>>),
}

impl<T> BlankRequest<T> {
    fn new() -> Rc<Self> {
        Rc::new(Self(Cell::new(BlankState::Waiting)))
    }

    fn state_matches(&self, matches: fn(&BlankState<T>) -> bool) -> bool {
        // Inspect the state without cloning a ready COM controller.
        let state = self.0.replace(BlankState::Finished);
        let result = matches(&state);
        self.0.set(state);
        result
    }

    fn finished(&self) -> bool {
        self.state_matches(|s| matches!(s, BlankState::Finished))
    }

    fn ready(&self) -> bool {
        self.state_matches(|s| matches!(s, BlankState::Ready(_)))
    }

    // A pending callback captures its original tab ID. Only a completed,
    // unattached controller can be handed to a different tab.
    fn take_ready(&self) -> Option<T> {
        match self.0.replace(BlankState::Finished) {
            BlankState::Ready(c) => Some(c),
            other => {
                self.0.set(other);
                None
            }
        }
    }

    fn claim(self: Rc<Self>) -> Option<BlankClaim<T>> {
        match self.0.replace(BlankState::Finished) {
            BlankState::Waiting => {
                self.0.set(BlankState::Submitted);
                Some(BlankClaim::Pending(self))
            }
            BlankState::Ready(c) => Some(BlankClaim::Ready(c)),
            other => {
                self.0.set(other);
                None
            }
        }
    }

    fn cancel(&self) -> Option<T> {
        match self.0.replace(BlankState::Finished) {
            BlankState::Ready(c) => Some(c),
            _ => None,
        }
    }

    fn complete(
        request: &Weak<Self>,
        result: Option<T>,
        deliver: impl FnOnce(Option<T>),
        close: impl FnOnce(T),
    ) {
        if let Some(slot) = request.upgrade() {
            match slot.0.replace(BlankState::Finished) {
                BlankState::Waiting => {
                    if let Some(c) = result {
                        slot.0.set(BlankState::Ready(c));
                    }
                    return;
                }
                BlankState::Submitted => return deliver(result),
                other => slot.0.set(other),
            }
        }
        if let Some(c) = result {
            close(c);
        }
    }
}

// One hidden controller at most, with neither a URL nor access to the draft.
pub struct BlankController {
    id: u64,
    timer_hwnd: HWND,
    since: std::time::Instant,
    idle: Option<Rc<BlankRequest>>,
}

impl BlankController {
    pub const TIMER: usize = 46;
    const TTL_MS: u32 = 10000;

    pub fn expired(&self) -> bool {
        self.since.elapsed() >= std::time::Duration::from_millis(Self::TTL_MS.into())
            || self.idle.as_ref().is_some_and(|slot| slot.finished())
    }
    // A queued timer can belong to a previous draft. An early tick must
    // neither drop the new view nor leave it alive for another full interval.
    pub unsafe fn on_timer(&self) -> bool {
        let remaining = std::time::Duration::from_millis(Self::TTL_MS.into())
            .saturating_sub(self.since.elapsed());
        remaining.is_zero()
            || self.idle.as_ref().is_some_and(|slot| slot.finished())
            || SetTimer(
                Some(self.timer_hwnd),
                Self::TIMER,
                remaining.as_millis() as u32 + 1,
                None,
            ) == 0
    }
    // The controller belongs to the content child. Only the frame window
    // handles WM_TIMER and posts ExpireBlank on the UI thread.
    pub unsafe fn request(
        env: &ICoreWebView2Environment,
        host: HWND,
        timer_hwnd: HWND,
        id: u64,
    ) -> Option<Self> {
        let idle = BlankRequest::new();
        let weak = Rc::downgrade(&idle);
        env.CreateCoreWebView2Controller(
            host,
            &CreateCoreWebView2ControllerCompletedHandler::create(Box::new(
                move |status, controller| {
                    let controller = controller.and_then(|c| {
                        if status.is_ok() && c.SetIsVisible(false).is_ok() {
                            // Size the hidden view off the navigation path.
                            // A new View still applies the live bounds on use.
                            let mut rect = RECT::default();
                            if GetClientRect(host, &mut rect).is_ok()
                                && rect.right > 0
                                && rect.bottom > 0
                            {
                                let _ = c.SetBounds(rect);
                            }
                            return Some(c);
                        }
                        let _ = c.Close();
                        None
                    });
                    let failed = controller.is_none();
                    BlankRequest::complete(
                        &weak,
                        controller,
                        |result| match result {
                            Some(c) => post(Event::Created(id, c)),
                            None => post(Event::Error(id, "Controller preparation failed".into())),
                        },
                        |c| {
                            let _ = c.Close();
                        },
                    );
                    // If the request is still idle, release the failed slot
                    // promptly. The UI checks its current owner before dropping.
                    if failed && weak.strong_count() != 0 {
                        post(Event::ExpireBlank);
                    }
                    Ok(())
                },
            )),
        )
        .ok()?;
        let blank = Self {
            id,
            timer_hwnd,
            since: std::time::Instant::now(),
            idle: Some(idle),
        };
        (SetTimer(Some(timer_hwnd), Self::TIMER, Self::TTL_MS, None) != 0).then_some(blank)
    }

    pub(super) fn claim(mut self, id: u64) -> Option<BlankClaim> {
        if id == self.id && !self.expired() {
            self.idle.take()?.claim()
        } else {
            None
        }
    }

    pub(super) fn ready(&self) -> bool {
        !self.expired() && self.idle.as_ref().is_some_and(|request| request.ready())
    }

    pub(super) fn take_ready(self, reserved: u64) -> Option<ICoreWebView2Controller> {
        if self.id != reserved || self.expired() {
            return None;
        }
        self.idle.as_ref()?.take_ready()
    }
}

impl Drop for BlankController {
    fn drop(&mut self) {
        unsafe {
            let _ = KillTimer(Some(self.timer_hwnd), Self::TIMER);
        }
        if let Some(c) = self.idle.take().and_then(|slot| slot.cancel()) {
            unsafe {
                let _ = c.Close();
            }
        }
    }
}

fn key_command(key: u32, ctrl: bool, shift: bool, alt: bool) -> Option<Value> {
    let name = if ctrl && !alt {
        match key {
            0x54 if shift => "reopen",
            0x41 if shift => "tabs",
            0x54 => "new",
            0x57 | 0x73 => "close",
            0x4c | 0x4b | 0x45 => "address",
            0x52 if shift => "reloadBypass",
            0x52 => "reload",
            0x74 => "reloadBypass",
            0x75 if !shift => "focusContent",
            0x46 if !shift => "find",
            0x50 if !shift => "print",
            0x48 => "history",
            0x4a => "downloads",
            0x44 if shift => "bookmarkAll",
            0x44 => "star",
            0x09 if shift => "prev",
            0x09 => "next",
            0x21 if shift => "moveLeft",
            0x22 if shift => "moveRight",
            0x21 => "prev",
            0x22 => "next",
            0x42 if shift => "toggleBar",
            0x4f if shift => "stars",
            0x31..=0x39 => return Some(json!({"cmd":"number","id":key-0x31})),
            _ => return None,
        }
    } else if alt && !ctrl {
        match key {
            0x25 => "back",
            0x27 => "forward",
            0x44 => "address",
            0x24 if !shift => "goHome",
            0x54 if shift => "focusToolbar",
            _ => return None,
        }
    } else if !alt && !ctrl {
        match key {
            0x74 if shift => "reloadBypass",
            0x74 => "reload",
            0x75 => "address",
            0x79 if !shift => "focusMenu",
            0x7a => "fullscreen",
            _ => return None,
        }
    } else {
        return None;
    };
    Some(json!({"cmd":name}))
}

pub unsafe fn read_str(f: impl FnOnce(*mut PWSTR) -> windows::core::Result<()>) -> String {
    let mut p = PWSTR::null();
    if f(&mut p).is_ok() && !p.is_null() {
        take_pwstr(p)
    } else {
        String::new()
    }
}
pub unsafe fn read_bit(f: impl FnOnce(*mut BOOL) -> windows::core::Result<()>) -> bool {
    let mut val = BOOL(0);
    f(&mut val).is_ok() && val.as_bool()
}

impl View {
    pub unsafe fn attach(
        ctl: ICoreWebView2Controller,
        id: u64,
        save_passwords: bool,
    ) -> Outcome<Self> {
        trace(&format!("Controller {id}"));
        let web = ctl.CoreWebView2()?;
        let settings = web.Settings()?;
        settings.SetAreHostObjectsAllowed(false)?;
        settings.SetIsWebMessageEnabled(id == 0)?;
        if id == 0 {
            if let Ok(c) = ctl.cast::<ICoreWebView2Controller2>() {
                let _ = c.SetDefaultBackgroundColor(COREWEBVIEW2_COLOR {
                    A: 255,
                    R: 32,
                    G: 33,
                    B: 36,
                });
            }
        }
        if let Ok(c) = ctl.cast::<ICoreWebView2Controller4>() {
            let _ = c.SetAllowExternalDrop(false);
        }
        let mut token = 0;
        // Unloading is safe only after the latest navigation has succeeded.
        let navigation = Rc::new(Cell::new(Navigation::Initial));
        let send = sender(&navigation);
        ctl.add_AcceleratorKeyPressed(
            &AcceleratorKeyPressedEventHandler::create(Box::new(move |_, args| {
                if let Some(a) = args {
                    let mut kind = COREWEBVIEW2_KEY_EVENT_KIND_KEY_UP;
                    a.KeyEventKind(&mut kind)?;
                    if kind == COREWEBVIEW2_KEY_EVENT_KIND_KEY_DOWN
                        || kind == COREWEBVIEW2_KEY_EVENT_KIND_SYSTEM_KEY_DOWN
                    {
                        let mut key = 0;
                        a.VirtualKey(&mut key)?;
                        let down = |k: VIRTUAL_KEY| GetKeyState(k.0 as i32) < 0;
                        if matches!(key, 0x24 | 0x54 | 0x75 | 0x79)
                            && (down(VK_LWIN) || down(VK_RWIN))
                        {
                            return Ok(());
                        }
                        if let Some(cmd) =
                            key_command(key, down(VK_CONTROL), down(VK_SHIFT), down(VK_MENU))
                        {
                            a.SetHandled(true)?;
                            send(Event::Command(cmd));
                        }
                    }
                }
                Ok(())
            })),
            &mut token,
        )?;
        let send = sender(&navigation);
        web.add_NewWindowRequested(
            &NewWindowRequestedEventHandler::create(Box::new(move |_, args| {
                if let Some(a) = args {
                    a.SetHandled(true)?;
                    if id != 0 && read_bit(|v| a.IsUserInitiated(v)) {
                        if let Some(url) = safe_url(&read_str(|s| a.Uri(s))) {
                            send(Event::Command(json!({"cmd":"open","url":url})));
                        }
                    }
                }
                Ok(())
            })),
            &mut token,
        )?;
        let shell = (id == 0).then(|| Rc::new(Cell::new(ShellPhase::Initial)));
        let guard = shell.clone();
        let starting = Rc::downgrade(&navigation);
        let direct = Rc::new(RefCell::new(DirectGet::None));
        let request = direct.clone();
        web.add_NavigationStarting(
            &NavigationStartingEventHandler::create(Box::new(move |_, args| {
                if let Some(a) = args {
                    let url = read_str(|s| a.Uri(s));
                    if let Some(gate) = &guard {
                        let mut nav = 0;
                        a.NavigationId(&mut nav)?;
                        if !ShellPhase::allow_navigation(
                            gate,
                            nav,
                            &url,
                            read_bit(|b| a.IsRedirected(b)),
                        ) {
                            a.SetCancel(true)?;
                        }
                    } else {
                        let allowed = url == "about:blank" || safe_url(&url).is_some();
                        if !allowed {
                            // A failure to obtain navigation metadata must
                            // never permit a blocked address.
                            a.SetCancel(true)?;
                        }
                        let mut nav = 0;
                        a.NavigationId(&mut nav)?;
                        let mut redirect = BOOL(0);
                        let known = a.IsRedirected(&mut redirect).is_ok();
                        if known && redirect.as_bool() {
                            request.borrow_mut().redirect(nav);
                        } else if allowed {
                            request.borrow_mut().start(nav, &url, known);
                        } else {
                            request.take();
                        }
                        if allowed {
                            NavigationToken::new(&starting, nav).start(id, redirect.as_bool());
                        }
                    }
                }
                Ok(())
            })),
            &mut token,
        )?;
        if let Some(phase) = shell.clone() {
            settings.SetAreDevToolsEnabled(false)?;
            settings.SetAreDefaultContextMenusEnabled(false)?;
            settings.SetIsStatusBarEnabled(false)?;
            settings.SetIsZoomControlEnabled(false)?;
            settings.SetAreDefaultScriptDialogsEnabled(false)?;
            if let Ok(s) = settings.cast::<ICoreWebView2Settings3>() {
                s.SetAreBrowserAcceleratorKeysEnabled(false)?;
            }
            if let Ok(s) = settings.cast::<ICoreWebView2Settings5>() {
                s.SetIsPinchZoomEnabled(false)?;
            }
            web.add_WebMessageReceived(
                &WebMessageReceivedEventHandler::create(Box::new(move |_, args| {
                    if let Some(a) = args {
                        if !matches!(phase.get(), ShellPhase::Running | ShellPhase::Booting)
                            || read_str(|s| a.Source(s)) != "about:blank"
                        {
                            return Ok(());
                        }
                        let msg = read_str(|s| a.WebMessageAsJson(s));
                        if msg.len() < 32768 {
                            if let Ok(v) = serde_json::from_str::<Value>(&msg) {
                                if ShellPhase::accept_command(&phase, &v) {
                                    post(Event::Command(v));
                                }
                            }
                        }
                    }
                    Ok(())
                })),
                &mut token,
            )?;
        } else {
            if let Ok(s) = settings.cast::<ICoreWebView2Settings4>() {
                s.SetIsPasswordAutosaveEnabled(save_passwords)?;
                let _ = s.SetIsGeneralAutofillEnabled(false);
            }
            let send = sender(&navigation);
            ctl.add_GotFocus(
                &FocusChangedEventHandler::create(Box::new(move |_, _| {
                    send(Event::FocusPage(id));
                    Ok(())
                })),
                &mut token,
            )?;
            let send = sender(&navigation);
            ctl.add_ZoomFactorChanged(
                &ZoomFactorChangedEventHandler::create(Box::new(move |_, _| {
                    send(Event::Update(id));
                    Ok(())
                })),
                &mut token,
            )?;
            let send = sender(&navigation);
            web.add_DocumentTitleChanged(
                &DocumentTitleChangedEventHandler::create(Box::new(move |_, _| {
                    send(Event::Update(id));
                    Ok(())
                })),
                &mut token,
            )?;
            let send = sender(&navigation);
            web.add_HistoryChanged(
                &HistoryChangedEventHandler::create(Box::new(move |_, _| {
                    send(Event::Update(id));
                    Ok(())
                })),
                &mut token,
            )?;
            let send = sender(&navigation);
            web.add_SourceChanged(
                &SourceChangedEventHandler::create(Box::new(move |_, _| {
                    send(Event::Update(id));
                    Ok(())
                })),
                &mut token,
            )?;
            let finished = Rc::downgrade(&navigation);
            let request = direct.clone();
            web.add_NavigationCompleted(
                &NavigationCompletedEventHandler::create(Box::new(move |_, args| {
                    if let Some(a) = args {
                        let mut nav = 0;
                        a.NavigationId(&mut nav)?;
                        let success = read_bit(|b| a.IsSuccess(b));
                        let mut error = COREWEBVIEW2_WEB_ERROR_STATUS_UNKNOWN;
                        if !success && a.WebErrorStatus(&mut error).is_err() {
                            error = COREWEBVIEW2_WEB_ERROR_STATUS_UNKNOWN;
                        }
                        request.borrow_mut().finish(nav, error);
                        NavigationToken::new(&finished, nav).finish(id, success);
                    }
                    Ok(())
                })),
                &mut token,
            )?;
            let send = sender(&navigation);
            web.add_ContainsFullScreenElementChanged(
                &ContainsFullScreenElementChangedEventHandler::create(Box::new(move |v, _| {
                    if let Some(w) = v {
                        send(Event::Video(
                            id,
                            read_bit(|b| w.ContainsFullScreenElement(b)),
                        ))
                    }
                    Ok(())
                })),
                &mut token,
            )?;
            let send = sender(&navigation);
            web.add_WindowCloseRequested(
                &WindowCloseRequestedEventHandler::create(Box::new(move |_, _| {
                    send(Event::Command(json!({"cmd":"close","id":id})));
                    Ok(())
                })),
                &mut token,
            )?;
            if let Ok(v) = web.cast::<ICoreWebView2_15>() {
                let send = sender(&navigation);
                let _ = v.add_FaviconChanged(
                    &FaviconChangedEventHandler::create(Box::new(move |_, _| {
                        send(Event::Icon(id));
                        Ok(())
                    })),
                    &mut token,
                );
            }
        }
        Ok(Self {
            shell,
            web,
            ctl,
            navigation,
            direct,
            visibility: Applied::default(),
            idle: Cell::default(),
            // WebView2 starts each controller at the normal target. Leave it
            // alone until the user opts into reduced memory for a hidden tab.
            reduced_memory: Applied(Cell::new(Some(false))),
            bounds: Applied::default(),
        })
    }
    pub unsafe fn has_committed_url(&self, url: &str) -> bool {
        matches!(self.navigation.get(), Navigation::Succeeded(_))
            && read_str(|s| self.web.Source(s)) == url
    }
    pub unsafe fn navigate(&self, url: &str) -> bool {
        *self.direct.borrow_mut() = if url.len() <= 8192 {
            DirectGet::Issued(url.to_owned())
        } else {
            DirectGet::None
        };
        if self.web.Navigate(&HSTRING::from(url)).is_ok() {
            true
        } else {
            self.direct.take();
            false
        }
    }
    pub fn retry_token(&self, url: &str) -> Option<u64> {
        self.direct.borrow().token(self.navigation.get(), url)
    }
    pub unsafe fn load_interface(
        &self,
        doc: ShellDocument,
        force_fallback: bool,
    ) -> windows::core::Result<()> {
        let gate = self
            .shell
            .as_ref()
            .expect("Only the shell loads local markup");
        startup::mark("shell_nav");
        if force_fallback {
            return fallback_shell(&self.web, gate.clone(), &doc);
        }
        let doc = Rc::new(doc);
        let web = self.web.clone();
        let phase = gate.clone();
        let data = doc.clone();
        let done = ExecuteScriptCompletedHandler::create(Box::new(move |result, value| {
            if !matches!(phase.get(), ShellPhase::Booting | ShellPhase::ReadyPending) {
                return Ok(());
            }
            if result.is_ok() && value == "true" && read_str(|s| web.Source(s)) == "about:blank" {
                trace("Shell initial");
                if phase.replace(ShellPhase::Running) == ShellPhase::ReadyPending {
                    post(Event::Command(json!({"cmd":"ready"})));
                }
            } else if phase.get() == ShellPhase::Booting && result.is_ok() && value == "false" {
                // Only the markup guard can explicitly return false. A JS
                // exception or unknown result might follow side effects.
                phase.set(ShellPhase::Initial);
                if fallback_shell(&web, phase.clone(), &data).is_err() {
                    shell_error();
                }
            } else {
                shell_error();
            }
            Ok(())
        }));
        gate.set(ShellPhase::Booting);
        if self.web.ExecuteScript(&doc.combined, &done).is_err() {
            // Immediate submission failure means no script was scheduled.
            if gate.get() != ShellPhase::Booting {
                shell_error();
                return Ok(());
            }
            gate.set(ShellPhase::Initial);
            fallback_shell(&self.web, gate.clone(), &doc)?;
        }
        Ok(())
    }
    pub fn navigation_error(&self, id: u64) {
        sender(&self.navigation)(Event::Error(id, "Address unavailable".into()));
    }
    pub unsafe fn set_bounds(&self, rect: RECT) {
        self.bounds
            .update(rect, || self.ctl.SetBounds(rect).is_ok());
    }
    pub unsafe fn set_visible(&self, visible: bool) {
        self.visibility
            .update(visible, || self.ctl.SetIsVisible(visible).is_ok());
    }
    pub fn supports_idle_control(&self) -> bool {
        self.web.cast::<ICoreWebView2_3>().is_ok() && self.web.cast::<ICoreWebView2_8>().is_ok()
    }
    pub unsafe fn is_paused(&self) -> Option<bool> {
        let mut paused = BOOL(0);
        self.web
            .cast::<ICoreWebView2_3>()
            .ok()?
            .IsSuspended(&mut paused)
            .ok()?;
        Some(paused.as_bool())
    }
    unsafe fn resume_idle(&self) {
        if let Ok(web) = self.web.cast::<ICoreWebView2_3>() {
            // Retry once even after an error. A visibility change can already
            // have resumed the document by the time this call returns.
            for _ in 0..2 {
                let _ = web.Resume();
                if self.is_paused() == Some(false) {
                    return;
                }
            }
        }
        let mut idle = self.idle.get();
        idle.wake_failed();
        self.idle.set(idle);
        sender(&self.navigation)(Event::IdleWakeFailed);
    }
    pub unsafe fn track_idle(&self, background: bool) {
        let hidden = background && self.visibility.0.get() == Some(false);
        let mut idle = self.idle.get();
        let resume = idle.track(hidden, std::time::Instant::now());
        self.idle.set(idle);
        if resume {
            self.resume_idle();
        }
    }
    // Unlike read_bit, a failed COM read must never mean "silent" or "hidden".
    unsafe fn idle_document(&self, url: &str) -> Option<u64> {
        let Navigation::Succeeded(nav) = self.navigation.get() else {
            return None;
        };
        if self.shell.is_some()
            || self.visibility.0.get() != Some(false)
            || safe_url(url).is_none()
            || read_str(|s| self.web.Source(s)) != url
        {
            return None;
        }
        let mut audio = BOOL(1);
        self.web
            .cast::<ICoreWebView2_8>()
            .ok()?
            .IsDocumentPlayingAudio(&mut audio)
            .ok()?;
        let mut visible = BOOL(1);
        self.ctl.IsVisible(&mut visible).ok()?;
        (!audio.as_bool()
            && !visible.as_bool()
            && self.navigation.get() == Navigation::Succeeded(nav))
        .then_some(nav)
    }
    pub unsafe fn try_pause(&self, id: u64, url: &str, immediate: bool) -> bool {
        let mut idle = self.idle.get();
        if !idle.due(std::time::Instant::now(), immediate) || self.is_paused() != Some(false) {
            return false;
        }
        let Ok(web) = self.web.cast::<ICoreWebView2_3>() else {
            return false;
        };
        let Some(nav) = self.idle_document(url) else {
            return false;
        };
        let send = sender(&self.navigation);
        let done = TrySuspendCompletedHandler::create(Box::new(move |status, paused| {
            send(Event::IdleResult(id, nav, status.is_ok() && paused));
            Ok(())
        }));
        idle.begin();
        self.idle.set(idle);
        // WebView2 also checks active capture and other reasons to stay awake.
        // S_OK alone does not mean suspension was accepted.
        if web.TrySuspend(&done).is_err() {
            idle.complete(false, false);
            self.idle.set(idle);
            return false;
        }
        true
    }
    pub unsafe fn pause_result(&self, nav: u64, success: bool, eligible: bool, url: &str) {
        let keep = success
            && eligible
            && self.idle_document(url) == Some(nav)
            && self.is_paused() == Some(true);
        let mut idle = self.idle.get();
        let resume = idle.complete(success, keep);
        self.idle.set(idle);
        if resume {
            self.resume_idle();
            self.reduced_memory.0.set(None);
        }
    }
    pub fn supports_memory_control(&self) -> bool {
        self.web.cast::<ICoreWebView2_19>().is_ok()
    }
    pub unsafe fn set_memory_target(&self, reduced: bool) {
        self.reduced_memory.update(reduced, || {
            let target = if reduced {
                COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW
            } else {
                COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL
            };
            self.web
                .cast::<ICoreWebView2_19>()
                .and_then(|web| web.SetMemoryUsageTargetLevel(target))
                .is_ok()
        });
    }
    // Read back the actual target in isolated self-tests. The property is
    // advisory, so memory saved must be measured at the process level.
    pub unsafe fn memory_target(&self) -> Option<bool> {
        let mut target = COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_NORMAL;
        self.web
            .cast::<ICoreWebView2_19>()
            .and_then(|web| web.MemoryUsageTargetLevel(&mut target))
            .ok()?;
        Some(target == COREWEBVIEW2_MEMORY_USAGE_TARGET_LEVEL_LOW)
    }
    pub unsafe fn focus(&self) {
        let _ = self
            .ctl
            .MoveFocus(COREWEBVIEW2_MOVE_FOCUS_REASON_PROGRAMMATIC);
    }
    pub unsafe fn tell(&self, message: impl serde::Serialize) {
        if let Ok(json) = serde_json::to_string(&message) {
            let _ = self.web.PostWebMessageAsJson(&HSTRING::from(json));
        }
    }
    pub unsafe fn tell_library(&self, snapshot: crate::shell::LibraryUpdate<'_>) {
        // Keep one ordered message. Only large full snapshots use string
        // transport, never page data or an executable script.
        if let Ok(json) = serde_json::to_string(&snapshot) {
            let large = json.len() >= 64 * 1024;
            let payload = HSTRING::from(json);
            if !large || self.web.PostWebMessageAsString(&payload).is_err() {
                let _ = self.web.PostWebMessageAsJson(&payload);
            }
        }
    }
    pub unsafe fn history_list(
        &self,
        query: crate::page_history::Query,
    ) -> windows::core::Result<()> {
        let send = sender(&self.navigation);
        self.web.CallDevToolsProtocolMethod(
            w!("Page.getNavigationHistory"),
            w!("{}"),
            &CallDevToolsProtocolMethodCompletedHandler::create(Box::new(
                move |result, response| {
                    let entries = if result.is_ok() {
                        crate::page_history::from_protocol(query, &response)
                    } else {
                        Vec::new()
                    };
                    send(Event::PageHistory(query, entries));
                    Ok(())
                },
            )),
        )
    }
    pub unsafe fn history_jump(&self, id: u64, key: i32) -> windows::core::Result<()> {
        let send = sender(&self.navigation);
        // Only a key just returned by this controller may reach this call.
        self.web.CallDevToolsProtocolMethod(
            w!("Page.navigateToHistoryEntry"),
            &HSTRING::from(format!(r#"{{"entryId":{key}}}"#)),
            &CallDevToolsProtocolMethodCompletedHandler::create(Box::new(move |result, _| {
                if result.is_err() {
                    send(Event::HistoryUnavailable(id));
                }
                Ok(())
            })),
        )
    }
    pub unsafe fn reload_bypass(&self) -> windows::core::Result<()> {
        // Fixed, page-scoped request. Never retry on cancellation of a form repost.
        self.web.CallDevToolsProtocolMethod(
            w!("Page.reload"),
            w!(r#"{"ignoreCache":true,"checkForRepost":true}"#),
            &CallDevToolsProtocolMethodCompletedHandler::create(Box::new(|_, _| Ok(()))),
        )
    }
    pub unsafe fn icon(&self, id: u64) {
        if let Ok(w) = self.web.cast::<ICoreWebView2_15>() {
            let send = sender(&self.navigation);
            let _ = w.GetFavicon(
                COREWEBVIEW2_FAVICON_IMAGE_FORMAT_PNG,
                &GetFaviconCompletedHandler::create(Box::new(move |_, stream| {
                    if let Some(s) = stream {
                        let mut data = vec![0u8; 65536];
                        let mut count = 0;
                        if s.Read(
                            data.as_mut_ptr().cast(),
                            data.len() as u32,
                            Some(&mut count),
                        )
                        .is_ok()
                            && (8..65536).contains(&count)
                            && data.starts_with(b"\x89PNG")
                        {
                            use base64::Engine as _;
                            send(Event::IconData(
                                id,
                                base64::engine::general_purpose::STANDARD
                                    .encode(&data[..count as usize]),
                            ));
                        }
                    }
                    Ok(())
                })),
            );
        }
    }
}
#[cfg(test)]
mod test {
    use super::*;

    fn finish_blank(
        request: &Weak<BlankRequest<u32>>,
        controller: Option<u32>,
    ) -> (Vec<Option<u32>>, Vec<u32>) {
        let mut delivered = Vec::new();
        let mut closed = Vec::new();
        BlankRequest::complete(
            request,
            controller,
            |c| delivered.push(c),
            |c| closed.push(c),
        );
        (delivered, closed)
    }

    #[test]
    fn a_ready_blank_is_claimed_once_or_closed_on_expiry() {
        let draft = BlankRequest::new();
        assert!(!draft.finished());
        let callback = Rc::downgrade(&draft);
        assert_eq!(finish_blank(&callback, Some(1)), (vec![], vec![]));
        assert!(!draft.finished());
        assert_eq!(finish_blank(&callback, Some(2)), (vec![], vec![2]));
        assert!(matches!(draft.clone().claim(), Some(BlankClaim::Ready(1))));
        assert!(draft.claim().is_none());

        let draft = BlankRequest::new();
        finish_blank(&Rc::downgrade(&draft), Some(3));
        assert_eq!(draft.cancel(), Some(3));
        assert!(draft.claim().is_none());
    }

    #[test]
    fn a_wake_can_take_only_a_completed_unclaimed_controller() {
        let slot = BlankRequest::new();
        let callback = Rc::downgrade(&slot);
        assert!(!slot.ready());
        assert_eq!(slot.take_ready(), None);
        assert_eq!(finish_blank(&callback, Some(1)), (vec![], vec![]));
        assert!(slot.ready());
        assert_eq!(slot.take_ready(), Some(1));
        assert_eq!(slot.take_ready(), None);
        assert!(slot.clone().claim().is_none());
        assert_eq!(finish_blank(&callback, Some(2)), (vec![], vec![2]));

        let slot = BlankRequest::new();
        let callback = Rc::downgrade(&slot);
        let Some(BlankClaim::Pending(tab)) = slot.claim() else {
            panic!("Expected a pending submission");
        };
        assert_eq!(tab.take_ready(), None);
        assert_eq!(finish_blank(&callback, Some(3)), (vec![Some(3)], vec![]));
        assert_eq!(tab.take_ready(), None);
    }

    #[test]
    fn early_enter_routes_the_callback_once_even_if_the_draft_is_gone() {
        let draft = BlankRequest::new();
        let callback = Rc::downgrade(&draft);
        let Some(BlankClaim::Pending(tab)) = draft.claim() else {
            panic!("Expected an outstanding request");
        };
        assert!(tab.clone().claim().is_none());
        assert_eq!(finish_blank(&callback, Some(1)), (vec![Some(1)], vec![]));
        assert_eq!(finish_blank(&callback, Some(2)), (vec![], vec![2]));
        assert_eq!(finish_blank(&callback, None), (vec![], vec![]));
        assert!(tab.cancel().is_none());
    }

    #[test]
    fn late_controllers_close_after_draft_cancellation_or_tab_removal() {
        for submitted in [false, true] {
            let draft = BlankRequest::new();
            let callback = Rc::downgrade(&draft);
            if submitted {
                drop(draft.claim());
            } else {
                assert!(draft.cancel().is_none());
                drop(draft);
            }
            assert_eq!(finish_blank(&callback, Some(1)), (vec![], vec![1]));
            assert_eq!(finish_blank(&callback, None), (vec![], vec![]));
        }
    }

    #[test]
    fn failed_preparation_falls_back_on_claim_or_reports_one_failure_after_claim() {
        let draft = BlankRequest::new();
        assert_eq!(finish_blank(&Rc::downgrade(&draft), None), (vec![], vec![]));
        assert!(draft.finished());
        assert!(draft.claim().is_none());

        let draft = BlankRequest::new();
        let callback = Rc::downgrade(&draft);
        let Some(BlankClaim::Pending(_tab)) = draft.claim() else {
            panic!("Expected an outstanding request");
        };
        assert_eq!(finish_blank(&callback, None), (vec![None], vec![]));
        assert_eq!(finish_blank(&callback, None), (vec![], vec![]));
        assert_eq!(finish_blank(&callback, Some(1)), (vec![], vec![1]));
    }

    #[test]
    fn shell_navigation_is_closed_except_for_a_single_local_fallback() {
        use base64::{engine::general_purpose::STANDARD, Engine};
        let (markup, _) = crate::shell::split_interface(crate::shell::interface_html());
        let data = format!(
            "data:text/html;charset=utf-8;base64,{}",
            STANDARD.encode(markup)
        );
        for uri in ["about:blank", &data] {
            let gate = Cell::new(ShellPhase::Initial);
            let attempt =
                |id, url, redirect| ShellPhase::allow_navigation(&gate, id, url, redirect);
            assert!(!attempt(5, uri, false));
            gate.set(ShellPhase::Fallback);
            for bad in [
                "https://example.org",
                "about:blank#new",
                "data:text/plain,abc",
                "data:text/html;charset=utf-8;base64,Zm9v",
            ] {
                assert!(!attempt(6, bad, false));
            }
            assert!(!attempt(7, uri, true));
            assert!(attempt(8, uri, false));
            assert!(!attempt(9, uri, false));
            assert_eq!(gate.get(), ShellPhase::Loading(8));
            gate.set(ShellPhase::Running);
            assert!(!attempt(10, uri, false));
        }
    }

    #[test]
    fn pending_shell_rejects_commands_and_retains_exactly_one_ready_signal() {
        let gate = Cell::new(ShellPhase::Booting);
        let ready = json!({"cmd":"ready"});
        assert!(!ShellPhase::accept_command(&gate, &json!({"cmd":"open"})));
        assert!(!ShellPhase::accept_command(
            &gate,
            &json!({"cmd":"ready", "other":true})
        ));
        assert_eq!(gate.get(), ShellPhase::Booting);
        assert!(!ShellPhase::accept_command(&gate, &ready));
        assert_eq!(gate.get(), ShellPhase::ReadyPending);
        assert!(!ShellPhase::accept_command(&gate, &ready));
        assert!(!ShellPhase::allow_navigation(
            &gate,
            2,
            "about:blank",
            false
        ));
        gate.set(ShellPhase::Running);
        assert!(ShellPhase::accept_command(&gate, &ready));
    }

    #[test]
    fn markup_guard_cannot_start_the_application() {
        for html in [crate::shell::interface_html(), &crate::shell::smoke_html()] {
            let doc = ShellDocument::new(html);
            let setup = ShellDocument::bootstrap(&doc.markup.to_string_lossy());
            assert!(doc
                .combined
                .to_string_lossy()
                .starts_with(&format!("({setup}) ? (() =>")));
            assert!(doc.combined.to_string_lossy().ends_with("})() : false"));
            let (_, tail) = setup.split_once("document.write(").unwrap();
            let (json, _) = tail
                .split_once(");\n                document.close()")
                .unwrap();
            assert_eq!(
                serde_json::from_str::<String>(json).unwrap(),
                doc.markup.to_string_lossy()
            );
            assert!(!setup.contains("<script") && !setup.contains("send("));
            assert!(setup.contains("script-src 'none'"));
            assert!(doc.script.contains("send(\"ready\")"));
        }
    }

    fn token(view: &Rc<Cell<Navigation>>, id: u64) -> NavigationToken {
        NavigationToken::new(&Rc::downgrade(view), id)
    }

    #[test]
    fn replenishment_ignores_completed_replaced_and_closed_pages() {
        let view = Rc::new(Cell::new(Navigation::Pending(4)));
        let current = token(&view, 4);
        assert!(current.pending());
        for state in [
            Navigation::Failed(4),
            Navigation::Succeeded(4),
            Navigation::Pending(5),
        ] {
            view.set(state);
            assert!(!current.pending());
        }
        view.set(Navigation::Pending(4));
        drop(view);
        assert!(!current.pending());
    }

    #[test]
    fn retry_only_offers_a_fresh_direct_get_after_a_transient_error() {
        let url = "https://example.invalid/";
        let failure = COREWEBVIEW2_WEB_ERROR_STATUS_TIMEOUT;
        let failed = Navigation::Failed(8);
        let mut direct = DirectGet::Issued(url.into());
        direct.start(8, url, true);
        direct.finish(7, failure);
        assert_eq!(direct.token(failed, url), None);
        direct.finish(8, failure);
        let ticket = direct.token(failed, url).unwrap();
        assert_eq!(direct.token(failed, "https://other.invalid/"), None);
        assert_eq!(direct.token(Navigation::Failed(7), url), None);
        assert_eq!(direct.token(Navigation::Pending(8), url), None);
        direct.start(9, url, true);
        direct.finish(9, failure);
        assert_eq!(direct.token(Navigation::Failed(9), url), None);

        let mut next = DirectGet::Issued(url.into());
        next.start(8, url, true);
        next.finish(8, failure);
        assert_ne!(next.token(failed, url).unwrap(), ticket);
        for error in [
            COREWEBVIEW2_WEB_ERROR_STATUS_CERTIFICATE_IS_INVALID,
            COREWEBVIEW2_WEB_ERROR_STATUS_OPERATION_CANCELED,
            COREWEBVIEW2_WEB_ERROR_STATUS_UNKNOWN,
        ] {
            let mut denied = DirectGet::Issued(url.into());
            denied.start(8, url, true);
            denied.finish(8, error);
            assert_eq!(denied.token(failed, url), None);
        }
        for (destination, direct) in [(url, false), ("https://other.invalid/", true)] {
            let mut denied = DirectGet::Issued(url.into());
            denied.start(8, destination, direct);
            denied.finish(8, failure);
            assert_eq!(denied.token(failed, url), None);
        }
        let mut redirected = DirectGet::Issued(url.into());
        redirected.start(8, url, true);
        redirected.redirect(8);
        redirected.finish(8, failure);
        assert_eq!(redirected.token(failed, url), None);
    }

    #[test]
    fn late_redirect_preserves_a_different_get_and_its_retry_ticket() {
        let url = "https://example.invalid/new";
        let mut next = DirectGet::Issued(url.into());
        next.redirect(10);
        next.start(11, url, true);
        next.redirect(10);
        next.finish(11, COREWEBVIEW2_WEB_ERROR_STATUS_TIMEOUT);
        let failed = Navigation::Failed(11);
        let ticket = next.token(failed, url).unwrap();
        next.redirect(10);
        next.redirect(11);
        assert_eq!(next.token(failed, url), Some(ticket));
    }

    #[test]
    fn idle_results_do_not_reach_a_new_controller_with_the_same_tab_id() {
        let old = Rc::new(Cell::new(Navigation::Succeeded(4)));
        let late = sender(&old);
        late(Event::IdleResult(2, 4, true));
        drop(old);
        let new = Rc::new(Cell::new(Navigation::Succeeded(4)));
        late(Event::IdleResult(2, 4, false));
        sender(&new)(Event::IdleResult(2, 4, true));
        assert!(matches!(next_event(), Some(Event::IdleResult(2, 4, true))));
        assert!(next_event().is_none());
    }

    #[test]
    fn queued_events_belong_to_the_original_view_even_if_its_tab_id_is_reused() {
        let old = Rc::new(Cell::new(Navigation::Initial));
        let late = sender(&old);
        let old_nav = token(&old, 1);
        old_nav.clone().start(2, false);
        old_nav.clone().finish(2, true);
        late(Event::Error(2, "old".into()));
        late(Event::Command(json!({"cmd":"close","id":2})));
        post(Event::Resize);
        drop(old);
        let new = Rc::new(Cell::new(Navigation::Initial));
        token(&new, 1).start(2, false);
        old_nav.finish(2, false);
        late(Event::IconData(2, "old".into()));
        assert!(matches!(next_event(), Some(Event::Resize)));
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        assert!(next_event().is_none());
    }

    #[test]
    fn each_success_queues_one_completion_even_with_duplicate_callbacks() {
        let view = Rc::new(Cell::new(Navigation::Initial));
        let mut completions = 0;
        for id in 1..=64 {
            token(&view, id).start(2, false);
            assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
            token(&view, id).finish(2, true);
            token(&view, id).finish(2, true);
            token(&view, id).finish(2, false);
            while let Some(event) = next_event() {
                assert!(matches!(event, Event::Visit(2, _)));
                completions += 1;
            }
            assert_eq!(completions, id);
        }
    }

    #[test]
    fn superseded_redirect_and_completions_cannot_end_a_new_navigation() {
        let view = Rc::new(Cell::new(Navigation::Initial));
        token(&view, 10).start(2, false);
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        token(&view, 11).start(2, false);
        token(&view, 10).start(2, true);
        token(&view, 10).finish(2, false);
        token(&view, 10).finish(2, true);
        assert!(matches!(view.get(), Navigation::Pending(11)));
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        assert!(next_event().is_none());

        token(&view, 11).start(2, true);
        token(&view, 11).finish(2, true);
        token(&view, 11).finish(2, true);
        assert!(matches!(view.get(), Navigation::Succeeded(11)));
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        assert!(matches!(next_event(), Some(Event::Visit(2, _))));
        assert!(next_event().is_none());
    }

    #[test]
    fn queued_completion_expires_and_current_failure_only_clears_busy() {
        let view = Rc::new(Cell::new(Navigation::Initial));
        token(&view, 20).start(2, false);
        token(&view, 20).finish(2, true);
        token(&view, 21).start(2, false);
        token(&view, 21).finish(2, false);
        token(&view, 21).finish(2, true);
        assert!(matches!(view.get(), Navigation::Failed(21)));
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        assert!(matches!(next_event(), Some(Event::Loading(2, false, _))));
        assert!(next_event().is_none());
    }

    #[test]
    fn deferred_startup_visit_expires_while_same_document_updates_still_flow() {
        let view = Rc::new(Cell::new(Navigation::Initial));
        token(&view, 30).start(2, false);
        token(&view, 30).finish(2, true);
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        let deferred = next_event().unwrap();
        assert!(matches!(deferred, Event::Visit(2, _)));
        token(&view, 31).start(2, false);
        post(deferred);
        token(&view, 31).finish(2, true);
        sender(&view)(Event::Update(2));
        assert!(matches!(next_event(), Some(Event::Loading(2, true, _))));
        assert!(matches!(next_event(), Some(Event::Visit(2, _))));
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(next_event().is_none());
    }

    #[test]
    fn adjacent_updates_reuse_one_read_until_a_different_event_arrives() {
        let view = Rc::new(Cell::new(Navigation::Initial));
        let send = sender(&view);
        for _ in 0..4 {
            send(Event::Update(2));
        }
        send(Event::Update(3));
        send(Event::Update(2));
        send(Event::FocusPage(2));
        send(Event::Update(2));
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(matches!(next_event(), Some(Event::Update(3))));
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(matches!(next_event(), Some(Event::FocusPage(2))));
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(next_event().is_none());
    }

    #[test]
    fn a_recreated_controller_keeps_its_own_update_even_under_the_same_tab_id() {
        let old = Rc::new(Cell::new(Navigation::Initial));
        let replacement = Rc::new(Cell::new(Navigation::Initial));
        sender(&old)(Event::Update(2));
        sender(&replacement)(Event::Update(2));
        drop(old);
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(next_event().is_none());
        sender(&replacement)(Event::Update(2));
        post(Event::Update(2));
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(matches!(next_event(), Some(Event::Update(2))));
        assert!(next_event().is_none());
    }

    #[test]
    fn visibility_skips_unchanged_views_but_retries_errors() {
        let state = super::Applied::default();
        let mut requests = Vec::new();
        for (visible, success) in [
            (false, true),
            (false, true),
            (true, false),
            (true, true),
            (true, true),
            (false, true),
            (false, true),
        ] {
            state.update(visible, || {
                requests.push(visible);
                success
            });
        }
        assert_eq!(requests, [false, true, true, false]);
    }

    #[test]
    fn bounds_are_per_controller_and_retried_after_failed_resizes() {
        let first = super::Applied::default();
        let second = super::Applied::default();
        let old = super::RECT {
            right: 1280,
            bottom: 720,
            ..Default::default()
        };
        let new = super::RECT { right: 960, ..old };
        first.update(old, || true);
        first.update(old, || panic!("Repeated bounds"));
        assert!(second.0.get().is_none());
        second.update(old, || true);
        first.update(new, || false);
        assert!(first.0.get().is_none());
        first.update(new, || true);
        assert_eq!(first.0.get(), Some(new));
        assert_eq!(second.0.get(), Some(old));
    }

    #[test]
    fn focus_shortcuts_preserve_context_menu_and_tab_commands() {
        for ctrl in [false, true] {
            for shift in [false, true] {
                for alt in [false, true] {
                    let key = |code| key_command(code, ctrl, shift, alt);
                    assert_eq!(
                        key(0x79),
                        (!ctrl && !shift && !alt).then(|| json!({"cmd":"focusMenu"}))
                    );
                    assert_eq!(
                        key(0x75),
                        if !ctrl && !alt {
                            Some(json!({"cmd":"address"}))
                        } else {
                            (ctrl && !shift && !alt).then(|| json!({"cmd":"focusContent"}))
                        }
                    );
                    let shortcut = match (ctrl, shift, alt) {
                        (true, true, false) => Some("reopen"),
                        (true, false, false) => Some("new"),
                        (false, true, true) => Some("focusToolbar"),
                        _ => None,
                    };
                    assert_eq!(key(0x54), shortcut.map(|name| json!({"cmd":name})));
                }
            }
        }
    }

    #[test]
    fn only_alt_home_opens_home() {
        for ctrl in [false, true] {
            for shift in [false, true] {
                for alt in [false, true] {
                    assert_eq!(
                        key_command(0x24, ctrl, shift, alt),
                        (alt && !ctrl && !shift).then(|| json!({"cmd":"goHome"}))
                    );
                }
            }
        }
    }

    #[test]
    fn reload_shortcuts_keep_normal_and_bypass_distinct() {
        let normal = json!({"cmd":"reload"});
        let bypass = json!({"cmd":"reloadBypass"});
        for (key, ctrl, shift, expected) in [
            (0x52, true, false, &normal),
            (0x52, true, true, &bypass),
            (0x74, false, false, &normal),
            (0x74, false, true, &bypass),
            (0x74, true, false, &bypass),
            (0x74, true, true, &bypass),
        ] {
            assert_eq!(
                key_command(key, ctrl, shift, false).as_ref(),
                Some(expected)
            );
            assert!(key_command(key, ctrl, shift, true).is_none());
        }
        assert!(key_command(0x52, false, false, false).is_none());
        assert!(key_command(0x52, false, true, false).is_none());
    }

    #[test]
    fn moving_tabs_uses_shift_and_keeps_page_navigation_distinct() {
        for (key, select, reorder) in [(0x21, "prev", "moveLeft"), (0x22, "next", "moveRight")] {
            assert_eq!(
                key_command(key, true, false, false),
                Some(json!({"cmd": select}))
            );
            assert_eq!(
                key_command(key, true, true, false),
                Some(json!({"cmd": reorder}))
            );
            assert!(key_command(key, false, true, false).is_none());
            assert!(key_command(key, true, true, true).is_none());
        }
    }

    #[test]
    fn search_tabs_keeps_select_all_and_altgr_available() {
        assert_eq!(
            key_command(0x41, true, true, false),
            Some(json!({"cmd":"tabs"}))
        );
        assert!(key_command(0x41, true, false, false).is_none());
        assert!(key_command(0x41, false, true, false).is_none());
        assert!(key_command(0x41, true, true, true).is_none());
    }

    #[test]
    fn keys() {
        assert_eq!(
            key_command(0x44, true, false, false).unwrap()["cmd"],
            "star"
        );
        assert_eq!(
            key_command(0x44, true, true, false).unwrap()["cmd"],
            "bookmarkAll"
        );
        for (key, name) in [(0x46, "find"), (0x50, "print")] {
            assert_eq!(key_command(key, true, false, false).unwrap()["cmd"], name);
            assert!(key_command(key, true, true, false).is_none());
            assert!(key_command(key, false, false, false).is_none());
        }
        assert_eq!(
            key_command(0x54, true, true, false).unwrap()["cmd"],
            "reopen"
        );
        assert_eq!(key_command(0x54, true, false, false).unwrap()["cmd"], "new");
        assert_eq!(key_command(0x39, true, false, false).unwrap()["id"], 8);
        assert!(key_command(0x54, false, false, false).is_none());
    }
}
