use base64::{Engine as _, engine::general_purpose::STANDARD};
use dpi::PhysicalSize;
use serde_json::{Value, json};
use servo::{
    DeviceIntPoint, DeviceIntRect, EventLoopWaker, JSValue, LoadStatus, NavigationRequest,
    PermissionRequest, RenderingContext, RgbaImage, Servo, ServoBuilder, SoftwareRenderingContext,
    WebView, WebViewBuilder, WebViewDelegate,
};
use std::cell::{Cell, RefCell};
use std::rc::Rc;
use url::Url;

pub type Size = PhysicalSize<u32>;
type Context = Rc<dyn RenderingContext>;
pub const BAR: u32 = 88;
const MAX_TABS: usize = 32;

fn document(text: &str) -> Url {
    Url::parse(&format!(
        "data:text/html;charset=utf-8;base64,{}",
        STANDARD.encode(text)
    ))
    .unwrap()
}

fn home() -> Url {
    document(include_str!("home.html"))
}

fn http(url: &Url) -> bool {
    matches!(url.scheme(), "https" | "http")
        && url.host().is_some()
        && url.username().is_empty()
        && url.password().is_none()
}

fn address(text: &str) -> Option<Url> {
    let text = text.trim();
    if text.is_empty() || text.len() > 8192 || text.chars().any(char::is_control) {
        return None;
    }
    if text.contains("://") {
        return Url::parse(text).ok().filter(http);
    }
    let authority = text.split('/').next()?;
    if !text.contains(char::is_whitespace)
        && (authority.contains('.')
            || authority == "localhost"
            || authority.starts_with("localhost:")
            || authority.starts_with('['))
    {
        return Url::parse(&format!("https://{text}")).ok().filter(http);
    }
    if text.split_whitespace().next()?.contains(':') {
        return None;
    }
    let mut url = Url::parse("https://www.google.com/search").unwrap();
    url.query_pairs_mut().append_pair("q", text);
    Some(url)
}

fn context(size: Size) -> Result<Context, String> {
    let ctx =
        SoftwareRenderingContext::new(size).map_err(|e| format!("rendering context: {e:?}"))?;
    ctx.make_current()
        .map_err(|e| format!("activate context: {e:?}"))?;
    Ok(Rc::new(ctx))
}

#[derive(Default)]
struct Inbox {
    commands: RefCell<Vec<Value>>,
    refresh: Cell<bool>,
    redraw: Cell<bool>,
    layout: Cell<bool>,
    error: RefCell<Option<String>>,
}

// Page delegates can update only their tab metadata. Commands are accepted
// solely from the immutable, self-contained toolbar document.
struct Delegate {
    inbox: Rc<Inbox>,
    toolbar: bool,
    local: Option<u16>,
}

impl Delegate {
    fn allowed(&self, url: &Url) -> bool {
        !self.toolbar
            && http(url)
            && self.local.is_none_or(|port| {
                url.scheme() == "http"
                    && url.host_str() == Some("127.0.0.1")
                    && url.port() == Some(port)
            })
    }
}

impl WebViewDelegate for Delegate {
    fn notify_new_frame_ready(&self, _: WebView) {
        self.inbox.redraw.set(true);
    }
    fn notify_page_title_changed(&self, _: WebView, title: Option<String>) {
        if self.toolbar {
            if let Some(text) = title.filter(|s| s.len() < 65536) {
                if let Ok(command) = serde_json::from_str(&text) {
                    self.inbox.commands.borrow_mut().push(command);
                }
            }
        } else {
            self.inbox.refresh.set(true);
        }
    }
    fn notify_load_status_changed(&self, _: WebView, _: LoadStatus) {
        if !self.toolbar {
            self.inbox.refresh.set(true);
        }
    }
    fn notify_url_changed(&self, _: WebView, _: Url) {
        if !self.toolbar {
            self.inbox.refresh.set(true);
        }
    }
    fn notify_history_changed(&self, _: WebView, _: Vec<Url>, _: usize) {
        if !self.toolbar {
            self.inbox.refresh.set(true);
        }
    }
    fn load_web_resource(&self, _: WebView, load: servo::WebResourceLoad) {
        let url = load.request().url.as_url();
        if !matches!(url.scheme(), "data" | "about" | "blob" | "servo-resource")
            && !self.allowed(url)
        {
            let response = servo::WebResourceResponse::new(url.clone());
            load.intercept(response).cancel();
        }
    }
    fn request_navigation(&self, _: WebView, request: NavigationRequest) {
        if self.allowed(&request.url) {
            request.allow();
        } else {
            request.deny();
        }
    }
    fn request_permission(&self, _: WebView, request: PermissionRequest) {
        request.deny();
    }
    fn notify_crashed(&self, _: WebView, reason: String, _: Option<String>) {
        *self.inbox.error.borrow_mut() = Some(format!("Servo stopped: {reason}"));
    }
    fn show_console_message(&self, _: WebView, _: servo::ConsoleLogLevel, message: String) {
        if self.toolbar {
            eprintln!("Toolbar: {message}");
        }
    }
}

struct Tab {
    id: u64,
    view: WebView,
}

pub struct Browser {
    pub toolbar: WebView,
    tabs: Vec<Tab>,
    selected: usize,
    seq: u64,
    inbox: Rc<Inbox>,
    servo: Servo,
    pub size: Size,
    pub bar_focus: bool,
    focus_address: bool,
    local: Option<u16>,
    ready: bool,
    pub exit: bool,
}

impl Browser {
    pub fn new(
        size: Size,
        start: Option<Url>,
        local: Option<u16>,
        waker: Box<dyn EventLoopWaker>,
    ) -> Result<Self, String> {
        let bar = context(Size::new(size.width, BAR))?;
        let inbox = Rc::new(Inbox::default());
        let mut prefs = servo::Preferences::default();
        if local.is_some() {
            prefs.network_http_proxy_uri.clear();
            prefs.network_https_proxy_uri.clear();
        }
        let servo = ServoBuilder::default()
            .preferences(prefs)
            .event_loop_waker(waker)
            .build();
        let toolbar = WebViewBuilder::new(&servo, bar)
            .url(document(include_str!(concat!(
                env!("OUT_DIR"),
                "/toolbar.html"
            ))))
            .delegate(Rc::new(Delegate {
                inbox: inbox.clone(),
                toolbar: true,
                local,
            }))
            .build();
        let mut browser = Self {
            toolbar,
            tabs: Vec::new(),
            selected: 0,
            seq: 0,
            inbox,
            servo,
            size,
            bar_focus: false,
            focus_address: false,
            local,
            ready: false,
            exit: false,
        };
        browser.open(start)?;
        Ok(browser)
    }

    pub(crate) fn open(&mut self, url: Option<Url>) -> Result<(), String> {
        if self.tabs.len() >= MAX_TABS {
            return Ok(());
        }
        let size = Size::new(self.size.width, self.size.height.saturating_sub(BAR).max(1));
        let view = WebViewBuilder::new(&self.servo, context(size)?)
            .url(url.clone().unwrap_or_else(home))
            .delegate(Rc::new(Delegate {
                inbox: self.inbox.clone(),
                toolbar: false,
                local: self.local,
            }))
            .build();
        self.seq += 1;
        self.tabs.push(Tab { id: self.seq, view });
        self.select(self.tabs.len() - 1);
        if url.is_none() {
            self.focus(true);
            self.focus_address = true;
        }
        Ok(())
    }

    fn select(&mut self, index: usize) {
        self.selected = index;
        for (i, tab) in self.tabs.iter().enumerate() {
            if i == index {
                tab.view.show();
            } else {
                tab.view.set_focused(false);
                tab.view.hide();
            }
        }
        self.focus(false);
        self.inbox.redraw.set(true);
        self.inbox.refresh.set(true);
    }
    pub fn focus(&mut self, bar: bool) {
        self.bar_focus = bar;
        if !bar {
            self.focus_address = false;
        }
        self.toolbar.set_focused(bar);
        self.page().set_focused(!bar);
    }
    pub fn page(&self) -> &WebView {
        &self.tabs[self.selected].view
    }
    pub fn layout_ready(&self) -> bool {
        self.inbox.layout.get()
    }
    pub fn tab_count(&self) -> usize {
        self.tabs.len()
    }
    pub fn active_id(&self) -> u64 {
        self.tabs[self.selected].id
    }

    pub fn command(&mut self, cmd: &str, value: &Value) -> Result<(), String> {
        let pos = self.tabs.iter().position(|t| Some(t.id) == value.as_u64());
        match cmd {
            "ready" => {
                self.ready = true;
                self.inbox.refresh.set(true);
            }
            "new" => self.open(None)?,
            "go" if self.local.is_none() => {
                if let Some(url) = value.as_str().and_then(address) {
                    self.focus(false);
                    self.page().load(url);
                } else {
                    self.command("address", &Value::Null)?;
                }
            }
            "address" => {
                self.focus(true);
                self.toolbar
                    .evaluate_javascript("address.focus();address.select()", |_| {});
            }
            "page" => self.focus(false),
            "select" => {
                if let Some(i) = pos {
                    self.select(i);
                }
            }
            "next" => self.select((self.selected + 1) % self.tabs.len()),
            "previous" => self.select((self.selected + self.tabs.len() - 1) % self.tabs.len()),
            "close" => {
                if let Some(i) = pos {
                    if self.tabs.len() == 1 {
                        self.exit = true;
                        return Ok(());
                    }
                    self.tabs.remove(i);
                    self.select(
                        (self.selected - usize::from(i < self.selected)).min(self.tabs.len() - 1),
                    );
                }
            }
            "back" if self.page().can_go_back() => {
                self.page().go_back(1);
            }
            "forward" if self.page().can_go_forward() => {
                self.page().go_forward(1);
            }
            "position" => {
                if let Some(number @ 1..=9) = value.as_u64() {
                    let index = if number == 9 {
                        self.tabs.len() - 1
                    } else {
                        number as usize - 1
                    };
                    if index < self.tabs.len() {
                        self.select(index);
                    }
                }
            }
            "zoomIn" | "zoomOut" | "resetZoom" => {
                let zoom = self.page().page_zoom();
                let next = match cmd {
                    "zoomIn" => zoom * 1.2,
                    "zoomOut" => zoom / 1.2,
                    _ => 1.0,
                };
                self.page().set_page_zoom(next.clamp(0.25, 5.0));
            }
            "reload" => self.page().reload(),
            _ => {}
        }
        Ok(())
    }

    pub fn tick(&mut self) -> Result<bool, String> {
        self.servo.spin_event_loop();
        if let Some(e) = self.inbox.error.take() {
            return Err(e);
        }
        for message in self.inbox.commands.take() {
            if let Some(cmd) = message["cmd"].as_str() {
                self.command(cmd, &message["value"])?;
            }
        }
        if self.ready && self.inbox.refresh.replace(false) {
            let tabs = self.tabs.iter().map(|t| {
                let v=&t.view;
                let url = v.url().filter(http).map(String::from).unwrap_or_default();
                let title: String = v.page_title().unwrap_or_default().chars().take(160).collect();
                json!({"id":t.id,"url":url,"title":title,"back":v.can_go_back(),"forward":v.can_go_forward()})
            }).collect::<Vec<_>>();
            let snapshot = json!({"active":self.active_id(),"tabs":tabs,"focus":std::mem::take(&mut self.focus_address)});
            let inbox = self.inbox.clone();
            self.toolbar
                .evaluate_javascript(format!("updateToolbar({snapshot})"), move |result| {
                    if matches!(result, Ok(JSValue::Boolean(true))) {
                        inbox.layout.set(true);
                    } else {
                        *inbox.error.borrow_mut() =
                            Some(format!("Invalid toolbar layout: {result:?}"));
                    }
                });
        }
        Ok(self.inbox.redraw.replace(false))
    }

    pub fn resize(&mut self, size: Size) {
        if size.width == 0 || size.height <= BAR || size == self.size {
            return;
        }
        self.size = size;
        self.toolbar.resize(Size::new(size.width, BAR));
        for t in &self.tabs {
            t.view.resize(Size::new(size.width, size.height - BAR));
        }
        self.inbox.redraw.set(true);
    }

    pub fn paint(&self, capture: bool) -> Result<Vec<u32>, String> {
        let mut pixels = Vec::new();
        for view in [&self.toolbar, self.page()] {
            let ctx = view.rendering_context();
            ctx.make_current().map_err(|e| format!("context: {e:?}"))?;
            view.paint();
            if capture {
                let size = ctx.size();
                let rect = DeviceIntRect::new(
                    DeviceIntPoint::zero(),
                    DeviceIntPoint::new(size.width as i32, size.height as i32),
                );
                let image: RgbaImage = ctx.read_to_image(rect).ok_or("Cannot read Servo frame")?;
                pixels.extend(
                    image
                        .pixels()
                        .map(|p| u32::from_be_bytes([0, p[0], p[1], p[2]])),
                );
            }
            ctx.present();
        }
        Ok(pixels)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn toolbar_and_probe_restrict_navigation() {
        let mut delegate = Delegate {
            inbox: Rc::default(),
            toolbar: true,
            local: None,
        };
        let local = Url::parse("http://127.0.0.1:8001/finish").unwrap();
        assert!(!delegate.allowed(&local));
        delegate.toolbar = false;
        delegate.local = Some(8001);
        assert!(delegate.allowed(&local));
        for other in [
            "http://127.0.0.1:8002/",
            "https://127.0.0.1:8001/",
            "http://localhost:8001/",
            "http://user@127.0.0.1:8001/",
            "file:///test",
        ] {
            assert!(!delegate.allowed(&Url::parse(other).unwrap()));
        }
    }

    #[test]
    fn only_web_addresses_or_encoded_queries() {
        for blocked in [
            "file:///local",
            "javascript:alert(1)",
            "data:text/html,foo",
            "https://user@example.org",
            "about:blank",
            "",
        ] {
            assert!(address(blocked).is_none(), "{blocked}");
        }
        assert_eq!(
            address("example.org").unwrap().as_str(),
            "https://example.org/"
        );
        assert_eq!(address("one & two").unwrap().query(), Some("q=one+%26+two"));
    }
}
