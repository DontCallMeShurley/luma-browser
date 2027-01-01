use crate::engine::{BAR, Browser, Size};
use servo::{EventLoopWaker, JSValue, LoadStatus};
use std::cell::Cell;
use std::rc::Rc;
use std::thread;
use std::time::{Duration, Instant};
use url::Url;

#[derive(Clone)]
struct Wake(thread::Thread);
impl EventLoopWaker for Wake {
    fn clone_box(&self) -> Box<dyn EventLoopWaker> {
        Box::new(self.clone())
    }
    fn wake(&self) {
        self.0.unpark();
    }
}

// Both paths use the actual toolbar, content view, layout and renderer.
// No OS window, profile reuse, session import or page-controlled shell bridge.
pub fn run(port: Option<u16>) -> Result<(), String> {
    let start = Instant::now();
    let url = port.map(|p| Url::parse(&format!("http://127.0.0.1:{p}/")).unwrap());
    let finish = url.as_ref().map(|u| u.join("/finish").unwrap());
    let mut browser = Browser::new(
        Size::new(1024, 768),
        url,
        port,
        Box::new(Wake(thread::current())),
    )?;
    let mut announced = false;
    let mut phase = 0;
    let content_ok = Rc::new(Cell::new(false));
    let mut stable = None;
    loop {
        let redraw = browser.tick()?;
        if redraw {
            browser.paint(false)?;
        }
        if browser.layout_ready() && !announced {
            announced = true;
            if port.is_some() {
                let marker =
                    std::env::temp_dir().join(format!("LumaServo-{}-ready", std::process::id()));
                std::fs::write(marker, b"Servo 0.9.0").map_err(|e| e.to_string())?;
            }
        }
        let page = browser.page();
        let complete = page.load_status() == LoadStatus::Complete;
        if let Some(ref done) = finish {
            if announced && complete && page.url().as_ref() == Some(done) {
                return Ok(());
            }
        } else if announced && complete {
            match phase {
                0 => {
                    let flag = content_ok.clone();
                    page.evaluate_javascript(
                        "document.querySelector('h1')?.getBoundingClientRect().width > 0 && document.title === 'New tab'",
                        move |v|flag.set(matches!(v,Ok(JSValue::Boolean(true)))),
                    );
                    phase = 1;
                }
                1 if content_ok.get() => {
                    browser
                        .toolbar
                        .evaluate_javascript("document.getElementById('newtab').click()", |_| {});
                    phase = 2;
                }
                2 if browser.tab_count() == 2 && browser.active_id() == 2 => {
                    browser
                        .toolbar
                        .evaluate_javascript("document.getElementById('tab-1').click()", |_| {});
                    phase = 3;
                }
                3 if browser.active_id() == 1 => {
                    browser.toolbar.evaluate_javascript(
                        "document.querySelector('#tab-2 .close').click()",
                        |_| {},
                    );
                    phase = 4;
                }
                4 if browser.tab_count() == 1 => {
                    browser.resize(Size::new(960, 600));
                    stable = Some(Instant::now());
                    phase = 5;
                }
                5 if stable.is_some_and(|t| t.elapsed() > Duration::from_millis(350)) => {
                    let pixels = browser.paint(true)?;
                    if pixels.len() != 960 * 600 {
                        return Err("Unexpected frame dimensions".into());
                    }
                    let (top, bottom) = pixels.split_at(960 * BAR as usize);
                    for (label, area) in [("toolbar", top), ("page", bottom)] {
                        let colors: std::collections::HashSet<_> = area.iter().collect();
                        if colors.len() < 10 {
                            return Err(format!("Blank Servo {label} frame"));
                        }
                    }
                    if std::env::var_os("LUMA_SERVO_TEST_FRAME").is_some() {
                        let image = servo::RgbaImage::from_fn(960, 600, |x, y| {
                            let [_, r, g, b] = pixels[(x + 960 * y) as usize].to_be_bytes();
                            [r, g, b, 255].into()
                        });
                        image.save("servo-test.png").map_err(|e| e.to_string())?;
                    }
                    println!(
                        "Servo 0.9.0: toolbar, page layout, new tab, selection, close, resize and frame readback passed"
                    );
                    return Ok(());
                }
                _ => {}
            }
        }
        if start.elapsed() > Duration::from_secs(38) {
            return Err(format!(
                "Timed out at step {phase} (toolbar ready: {announced}, page complete: {complete})"
            ));
        }
        thread::park_timeout(Duration::from_millis(16));
    }
}
