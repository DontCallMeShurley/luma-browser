use super::*;
use windows::Win32::Graphics::{Dwm::*, Gdi::*};
use windows::Win32::System::LibraryLoader::GetModuleHandleW;
use windows::Win32::UI::{HiDpi::*, Input::KeyboardAndMouse::ReleaseCapture};

// WS_OVERLAPPED implicitly gets a caption. The tab strip owns these controls.
fn normal_style() -> WINDOW_STYLE {
    WS_POPUP | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_CLIPCHILDREN
}
/// The bar and content windows belong to the frame, not an individual tab.
/// Keep region and geometry inputs together so a page switch can reuse both.
#[derive(Clone, Copy, PartialEq, Eq)]
struct Layout {
    width: i32,
    height: i32,
    dpi: i64,
    page_top: i32,
    home: bool,
    overlay: Option<[i32; 4]>,
}

// Title, URL, history and zoom notifications can all describe the same
// window caption. Remember only successful writes, without borrowing
// across the synchronous window message.
#[derive(Default)]
struct Caption(RefCell<Option<String>>);

impl Caption {
    fn update(&self, name: &str, apply: impl FnOnce(&str) -> bool) {
        if self.0.borrow().as_deref() == Some(name) {
            return;
        }
        if apply(&format!("{name} — Luma")) {
            self.0.replace(Some(name.to_owned()));
        }
    }
}

#[test]
fn caption_changes_retry_on_failure_and_skip_unchanged_titles() {
    let caption = Caption::default();
    let mut attempts = Vec::new();
    for (title, ok) in [
        ("Docs", true),
        ("Docs", true),
        ("Mail", false),
        ("Mail", true),
        ("Mail", true),
        ("Docs", true),
    ] {
        caption.update(title, |text| {
            attempts.push(text.to_owned());
            ok
        });
    }
    assert_eq!(
        attempts,
        ["Docs — Luma", "Mail — Luma", "Mail — Luma", "Docs — Luma"]
    );
}

pub struct Frame {
    pub hwnd: HWND,
    pub bar: HWND,
    pub content: HWND,
    restore: Option<WINDOWPLACEMENT>,
    applied: Cell<Option<Layout>>,
    caption: Caption,
}
unsafe extern "system" fn window_proc(hwnd: HWND, msg: u32, wp: WPARAM, lp: LPARAM) -> LRESULT {
    match msg {
        WM_NCCALCSIZE if wp.0 != 0 => {
            let p = lp.0 as *mut NCCALCSIZE_PARAMS;
            let top = (*p).rgrc[0].top;
            DefWindowProcW(hwnd, msg, wp, lp);
            let dpi = GetDpiForWindow(hwnd).max(96);
            (*p).rgrc[0].top = top
                + if IsZoomed(hwnd).as_bool() {
                    GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi)
                        + GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi)
                } else {
                    0
                };
            return LRESULT(0);
        }
        WM_GETMINMAXINFO => {
            let m = &mut *(lp.0 as *mut MINMAXINFO);
            let dpi = GetDpiForWindow(hwnd).max(96) as i32;
            m.ptMinTrackSize = POINT {
                x: 560 * dpi / 96,
                y: 375 * dpi / 96,
            };
            return LRESULT(0);
        }
        WM_DPICHANGED => {
            let r = *(lp.0 as *const RECT);
            let _ = SetWindowPos(
                hwnd,
                None,
                r.left,
                r.top,
                r.right - r.left,
                r.bottom - r.top,
                SWP_NOZORDER | SWP_NOACTIVATE,
            );
            post(Event::Resize);
        }
        WM_SIZE if wp.0 != SIZE_MINIMIZED as usize => post(Event::Resize),
        WM_MOVE => post(Event::Moved),
        WM_CLOSE => {
            post(Event::Quit);
            return LRESULT(0);
        }
        WM_DESTROY => {
            PostQuitMessage(0);
            return LRESULT(0);
        }
        WM_TIMER if wp.0 == 44 => post(Event::Timeout),
        WM_TIMER if wp.0 == 45 => crate::vault::expire(hwnd),
        WM_TIMER if wp.0 == BlankController::TIMER => post(Event::ExpireBlank),
        WM_TIMER if wp.0 == idle::TIMER => post(Event::IdleSweep),
        WM_NCHITTEST => {
            let def = DefWindowProcW(hwnd, msg, wp, lp);
            if def.0 == HTCLIENT as isize
                && !IsZoomed(hwnd).as_bool()
                && GetWindowLongW(hwnd, GWL_STYLE) as u32 & WS_THICKFRAME.0 != 0
            {
                let mut rc = RECT::default();
                let _ = GetWindowRect(hwnd, &mut rc);
                if ((lp.0 >> 16) as i16 as i32) < rc.top + 5 {
                    return LRESULT(HTTOP as isize);
                }
            }
            return def;
        }
        _ => (),
    }
    DefWindowProcW(hwnd, msg, wp, lp)
}

impl Frame {
    pub unsafe fn init_dpi() {
        let _ = SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2);
    }
    pub unsafe fn create() -> windows::core::Result<Self> {
        let instance = HINSTANCE(GetModuleHandleW(None)?.0);
        let class = w!("Luma.Native.Browser.1");
        let wc = WNDCLASSW {
            hInstance: instance,
            lpfnWndProc: Some(window_proc),
            lpszClassName: class,
            hCursor: LoadCursorW(None, IDC_ARROW)?,
            hIcon: LoadIconW(Some(instance), PCWSTR(1 as *const u16)).unwrap_or_default(),
            hbrBackground: CreateSolidBrush(COLORREF(0x201f1f)),
            style: CS_DBLCLKS,
            ..Default::default()
        };
        RegisterClassW(&wc);
        let sw = GetSystemMetrics(SM_CXSCREEN);
        let sh = GetSystemMetrics(SM_CYSCREEN);
        let dpi = GetDpiForSystem() as i32;
        let width = (1400 * dpi / 96).min(sw * 92 / 100);
        let height = (920 * dpi / 96).min(sh * 90 / 100);
        let hwnd = CreateWindowExW(
            WS_EX_APPWINDOW,
            class,
            w!("Luma"),
            normal_style(),
            (sw - width) / 2,
            (sh - height) / 2,
            width,
            height,
            None,
            None,
            Some(instance),
            None,
        )?;
        SetWindowPos(
            hwnd,
            None,
            0,
            0,
            0,
            0,
            SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_NOZORDER,
        )?;
        let dark = 1i32;
        let _ = DwmSetWindowAttribute(
            hwnd,
            DWMWA_USE_IMMERSIVE_DARK_MODE,
            (&dark as *const i32).cast(),
            4,
        );
        let child = || {
            CreateWindowExW(
                WINDOW_EX_STYLE(0),
                w!("STATIC"),
                w!(""),
                WS_CHILD | WS_VISIBLE | WS_CLIPCHILDREN | WS_CLIPSIBLINGS,
                0,
                0,
                1,
                1,
                Some(hwnd),
                None,
                Some(instance),
                None,
            )
        };
        let content = child()?;
        let bar = child()?;
        SetWindowPos(bar, Some(HWND_TOP), 0, 0, 1, 1, SWP_NOACTIVATE)?;
        Ok(Self {
            hwnd,
            content,
            bar,
            restore: None,
            applied: Cell::new(None),
            caption: Caption::default(),
        })
    }
    pub unsafe fn set_caption(&self, name: &str) {
        self.caption.update(name, |text| {
            SetWindowTextW(self.hwnd, &HSTRING::from(text)).is_ok()
        });
    }
    pub unsafe fn single_titlebar(&self) -> bool {
        let mut r = RECT::default();
        let mut p = POINT::default();
        let style = GetWindowLongW(self.hwnd, GWL_STYLE) as u32;
        let ok =
            GetWindowRect(self.hwnd, &mut r).is_ok() && ClientToScreen(self.hwnd, &mut p).as_bool();
        let offset = p.y - r.top;
        trace(&format!("Win32 top inset {offset}px, style {style:X}"));
        ok && style & WS_CAPTION.0 == 0 && (0..=2).contains(&offset)
    }
    pub unsafe fn maximize(&self) {
        let _ = ShowWindow(
            self.hwnd,
            if IsZoomed(self.hwnd).as_bool() {
                SW_RESTORE
            } else {
                SW_MAXIMIZE
            },
        );
    }
    pub unsafe fn drag(&self, resize: bool) {
        let _ = ReleaseCapture();
        let mut p = POINT::default();
        let _ = GetCursorPos(&mut p);
        let _ = PostMessageW(
            Some(self.hwnd),
            WM_NCLBUTTONDOWN,
            WPARAM(if resize { HTTOP } else { HTCAPTION } as usize),
            LPARAM((p.x & 65535 | p.y << 16) as isize),
        );
    }
    pub fn full(&self) -> bool {
        self.restore.is_some()
    }
    pub unsafe fn fullscreen(&mut self, on: bool) {
        if self.full() == on {
            return;
        }
        let h = self.hwnd;
        if on {
            let mut wp = WINDOWPLACEMENT {
                length: std::mem::size_of::<WINDOWPLACEMENT>() as u32,
                ..Default::default()
            };
            if GetWindowPlacement(h, &mut wp).is_err() {
                return;
            }
            let mut mi = MONITORINFO {
                cbSize: std::mem::size_of::<MONITORINFO>() as u32,
                ..Default::default()
            };
            if !GetMonitorInfoW(MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST), &mut mi).as_bool() {
                return;
            }
            self.restore = Some(wp);
            SetWindowLongW(
                h,
                GWL_STYLE,
                (WS_POPUP | WS_VISIBLE | WS_CLIPCHILDREN).0 as i32,
            );
            let r = mi.rcMonitor;
            let _ = SetWindowPos(
                h,
                Some(HWND_TOP),
                r.left,
                r.top,
                r.right - r.left,
                r.bottom - r.top,
                SWP_FRAMECHANGED | SWP_NOACTIVATE,
            );
        } else if let Some(wp) = self.restore.take() {
            SetWindowLongW(h, GWL_STYLE, (normal_style() | WS_VISIBLE).0 as i32);
            let _ = SetWindowPlacement(h, &wp);
            let _ = SetWindowPos(
                h,
                None,
                0,
                0,
                0,
                0,
                SWP_FRAMECHANGED | SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE,
            );
        }
    }

    // The UI surface and the site are siblings. Only the toolbar and an open menu
    // may cover site content, leaving its native input and accessibility intact.
    pub unsafe fn layout(&self, home: bool, overlay: Option<[i32; 4]>, top: i32) -> (RECT, RECT) {
        let dpi = GetDpiForWindow(self.hwnd).max(96) as i64;
        let px = |n: i32| ((n as i64 * dpi + 48) / 96) as i32;
        let mut r = RECT::default();
        let measured = GetClientRect(self.hwnd, &mut r).is_ok();
        let (w, h) = (r.right.max(1), r.bottom.max(1));
        let y = if self.full() { 0 } else { px(top) };
        let key = Layout {
            width: w,
            height: h,
            dpi,
            page_top: y,
            home: home && !self.full(),
            overlay: if home || self.full() { None } else { overlay },
        };
        let bar = RECT {
            left: 0,
            top: 0,
            right: w,
            bottom: h,
        };
        let web = RECT {
            bottom: (h - y).max(1),
            ..bar
        };
        if measured && self.applied.get() == Some(key) {
            return (bar, web);
        }
        self.applied.set(None);
        let content_ok = SetWindowPos(
            self.content,
            None,
            0,
            y,
            w,
            (h - y).max(1),
            SWP_NOZORDER | SWP_NOACTIVATE,
        )
        .is_ok();
        let bar_ok = SetWindowPos(self.bar, Some(HWND_TOP), 0, 0, w, h, SWP_NOACTIVATE).is_ok();
        let region = CreateRectRgn(0, 0, w, if key.home { h } else { y });
        if region.0.is_null() {
            return (bar, web);
        }
        let mut overlay_ok = true;
        if let Some([x1, y1, x2, y2]) = key.overlay {
            let halo = CreateRoundRectRgn(px(x1), px(y1), px(x2) + 1, px(y2) + 1, px(22), px(22));
            overlay_ok = !halo.0.is_null();
            if overlay_ok {
                overlay_ok = CombineRgn(Some(region), Some(region), Some(halo), RGN_OR).0 != 0;
                let _ = DeleteObject(halo.into());
            }
        }
        if SetWindowRgn(self.bar, Some(region), true) == 0 {
            let _ = DeleteObject(region.into());
        } else if measured && content_ok && bar_ok && overlay_ok {
            self.applied.set(Some(key));
        }
        (bar, web)
    }
}
