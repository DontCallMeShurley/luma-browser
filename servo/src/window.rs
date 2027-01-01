use crate::engine::{BAR, Browser, Size};
use serde_json::json;
use servo::{
    DevicePoint, EventLoopWaker, InputEvent, Key, KeyState, KeyboardEvent, Modifiers, MouseButton,
    MouseButtonAction, MouseButtonEvent, MouseMoveEvent, NamedKey, WheelDelta, WheelEvent,
    WheelMode,
};
use softbuffer::{Context, Surface};
use std::num::NonZeroU32;
use std::sync::Arc;
use std::{
    cell::Cell,
    rc::Rc,
    time::{Duration, Instant},
};
use winit::{
    application::ApplicationHandler,
    event::{ElementState, MouseButton as Button, MouseScrollDelta, WindowEvent},
    event_loop::{ActiveEventLoop, EventLoop, EventLoopProxy},
    keyboard::{Key as Logical, ModifiersState, NamedKey as Named},
    window::{Window, WindowId},
};

#[derive(Clone)]
struct Wake(EventLoopProxy<()>);
impl EventLoopWaker for Wake {
    fn clone_box(&self) -> Box<dyn EventLoopWaker> {
        Box::new(self.clone())
    }
    fn wake(&self) {
        let _ = self.0.send_event(());
    }
}

struct Frame {
    browser: Browser,
    surface: Surface<Arc<Window>, Arc<Window>>,
    window: Arc<Window>,
    point: DevicePoint,
    modifiers: ModifiersState,
}

impl Frame {
    fn new(events: &ActiveEventLoop, wake: Wake, hidden: bool) -> Result<Self, String> {
        let window = Arc::new(
            events
                .create_window(
                    Window::default_attributes()
                        .with_title("Luma - Servo preview")
                        .with_visible(false)
                        .with_inner_size(Size::new(1240, 820))
                        .with_min_inner_size(Size::new(440, 300)),
                )
                .map_err(|e| e.to_string())?,
        );
        let ctx = Context::new(window.clone()).map_err(|e| e.to_string())?;
        let surface = Surface::new(&ctx, window.clone()).map_err(|e| e.to_string())?;
        let browser = Browser::new(window.inner_size(), None, None, Box::new(wake))?;
        if !hidden {
            window.set_visible(true);
        }
        Ok(Self {
            browser,
            surface,
            window,
            point: DevicePoint::zero(),
            modifiers: ModifiersState::default(),
        })
    }

    fn draw(&mut self) -> Result<(), String> {
        let pixels = self.browser.paint(true)?;
        let size = self.browser.size;
        if size.width == 0
            || size.height <= BAR
            || pixels.len() != size.width as usize * size.height as usize
        {
            return Ok(());
        }
        self.surface
            .resize(
                NonZeroU32::new(size.width).unwrap(),
                NonZeroU32::new(size.height).unwrap(),
            )
            .map_err(|e| e.to_string())?;
        let mut buf = self.surface.buffer_mut().map_err(|e| e.to_string())?;
        buf.copy_from_slice(&pixels);
        buf.present().map_err(|e| e.to_string())
    }

    fn target(&self) -> (&servo::WebView, DevicePoint) {
        if self.point.y < BAR as f32 {
            (&self.browser.toolbar, self.point)
        } else {
            (
                self.browser.page(),
                DevicePoint::new(self.point.x, self.point.y - BAR as f32),
            )
        }
    }

    fn key(&mut self, e: winit::event::KeyEvent) -> Result<(), String> {
        let ctrl = self.modifiers.control_key() || self.modifiers.super_key();
        let shift = self.modifiers.shift_key();
        let alt = self.modifiers.alt_key();
        let name = match &e.logical_key {
            Logical::Character(c) => c.as_str().to_ascii_lowercase(),
            Logical::Named(Named::Tab) => "tab".into(),
            Logical::Named(Named::F5) => "f5".into(),
            Logical::Named(Named::ArrowLeft) => "left".into(),
            Logical::Named(Named::ArrowRight) => "right".into(),
            _ => String::new(),
        };
        if ctrl && let Ok(n @ 1..=9) = name.parse::<u8>() {
            if e.state.is_pressed() && !e.repeat {
                self.browser.command("position", &json!(n))?;
            }
            return Ok(());
        }
        let shortcut = match name.as_str() {
            "+" | "=" if ctrl => "zoomIn",
            "-" if ctrl => "zoomOut",
            "0" if ctrl => "resetZoom",
            "l" if ctrl => "address",
            "t" if ctrl => "new",
            "w" if ctrl => "close",
            "r" if ctrl => "reload",
            "f5" => "reload",
            "tab" if ctrl && shift => "previous",
            "tab" if ctrl => "next",
            "left" if alt => "back",
            "right" if alt => "forward",
            _ => "",
        };
        if !shortcut.is_empty() {
            if e.state.is_pressed() && !e.repeat {
                self.browser
                    .command(shortcut, &json!(self.browser.active_id()))?;
            }
            return Ok(());
        }
        let key = match &e.logical_key {
            Logical::Character(c) => Key::Character(c.to_string()),
            Logical::Named(Named::Space) => Key::Character(" ".into()),
            Logical::Named(n) => match format!("{n:?}").parse::<NamedKey>() {
                Ok(k) => Key::Named(k),
                Err(_) => return Ok(()),
            },
            _ => return Ok(()),
        };
        let state = if e.state == ElementState::Pressed {
            KeyState::Down
        } else {
            KeyState::Up
        };
        let mut event = KeyboardEvent::from_state_and_key(state, key);
        event.event.repeat = e.repeat;
        event.event.modifiers.set(Modifiers::SHIFT, shift);
        event
            .event
            .modifiers
            .set(Modifiers::CONTROL, self.modifiers.control_key());
        event.event.modifiers.set(Modifiers::ALT, alt);
        event
            .event
            .modifiers
            .set(Modifiers::META, self.modifiers.super_key());
        let view = if self.browser.bar_focus {
            &self.browser.toolbar
        } else {
            self.browser.page()
        };
        view.notify_input_event(InputEvent::Keyboard(event));
        Ok(())
    }

    fn handle(&mut self, event: WindowEvent) -> Result<(), String> {
        match event {
            WindowEvent::CloseRequested => self.browser.exit = true,
            WindowEvent::RedrawRequested => self.draw()?,
            WindowEvent::Resized(size) => self.browser.resize(size),
            WindowEvent::ModifiersChanged(m) => self.modifiers = m.state(),
            WindowEvent::KeyboardInput { event, .. } => self.key(event)?,
            WindowEvent::CursorMoved { position, .. } => {
                self.point = DevicePoint::new(position.x as f32, position.y as f32);
                let (view, pt) = self.target();
                view.notify_input_event(InputEvent::MouseMove(MouseMoveEvent::new(pt.into())));
            }
            WindowEvent::MouseInput { state, button, .. } => {
                let btn = match button {
                    Button::Left => MouseButton::Primary,
                    Button::Right => MouseButton::Secondary,
                    Button::Middle => MouseButton::Auxiliary,
                    Button::Back => MouseButton::Back,
                    Button::Forward => MouseButton::Forward,
                    Button::Other(v) => MouseButton::Other(v),
                };
                if state.is_pressed() {
                    self.browser.focus(self.point.y < BAR as f32);
                }
                let action = if state.is_pressed() {
                    MouseButtonAction::Down
                } else {
                    MouseButtonAction::Up
                };
                let (view, pt) = self.target();
                view.notify_input_event(InputEvent::MouseButton(MouseButtonEvent::new(
                    action,
                    btn,
                    pt.into(),
                )));
            }
            WindowEvent::MouseWheel { delta, .. } => {
                let (x, y) = match delta {
                    MouseScrollDelta::LineDelta(x, y) => (x as f64 * 44., y as f64 * 44.),
                    MouseScrollDelta::PixelDelta(p) => (p.x, p.y),
                };
                let (view, pt) = self.target();
                view.notify_input_event(InputEvent::Wheel(WheelEvent::new(
                    WheelDelta {
                        x,
                        y,
                        z: 0.,
                        mode: WheelMode::DeltaPixel,
                    },
                    pt.into(),
                    Modifiers::default(),
                )));
            }
            _ => {}
        }
        Ok(())
    }
}

struct App {
    wake: Wake,
    frame: Option<Frame>,
    error: Option<String>,
    test: Option<WindowTest>,
}

// Exercise the native event loop, keyboard routing and software presentation
// without showing a window or sending OS input to any application.
#[derive(Default)]
struct WindowTest {
    sent: Option<Instant>,
    pending: bool,
    result: Rc<Cell<Option<bool>>>,
}
impl WindowTest {
    fn step(&mut self, frame: &mut Frame) -> Result<bool, String> {
        if let Some(ok) = self.result.get() {
            if !ok {
                return Err("Servo did not type in the address bar".into());
            }
            frame.draw()?;
            return Ok(true);
        }
        if self.sent.is_none()
            && frame.browser.layout_ready()
            && frame.browser.page().load_status() == servo::LoadStatus::Complete
        {
            self.sent = Some(Instant::now());
            frame.draw()?;
            frame.browser.command("address", &json!(null))?;
            let view = &frame.browser.toolbar;
            for state in [KeyState::Down, KeyState::Up] {
                let key = KeyboardEvent::from_state_and_key(state, Key::Character("x".into()));
                view.notify_input_event(InputEvent::Keyboard(key));
            }
        }
        // Input and JS evaluation travel through separate Servo queues.
        if !self.pending
            && self
                .sent
                .is_some_and(|t| t.elapsed() > Duration::from_millis(300))
        {
            self.pending = true;
            let result = self.result.clone();
            frame.browser.toolbar.evaluate_javascript(
                "document.activeElement === address && address.value === 'x'",
                move |r| result.set(Some(matches!(r, Ok(servo::JSValue::Boolean(true))))),
            );
        }
        Ok(false)
    }
}
impl App {
    fn pump(&mut self, events: &ActiveEventLoop, event: Option<WindowEvent>) {
        let Some(frame) = self.frame.as_mut() else {
            return;
        };
        let res = event
            .map_or(Ok(()), |e| frame.handle(e))
            .and_then(|_| frame.browser.tick());
        match res {
            Err(e) => {
                self.error = Some(e);
                events.exit();
            }
            Ok(_) if frame.browser.exit => events.exit(),
            Ok(true) => frame.window.request_redraw(),
            _ => {}
        }
    }
}
impl ApplicationHandler<()> for App {
    fn resumed(&mut self, events: &ActiveEventLoop) {
        if self.frame.is_some() {
            return;
        }
        match Frame::new(events, self.wake.clone(), self.test.is_some()) {
            Ok(frame) => {
                self.frame = Some(frame);
                self.pump(events, None);
            }
            Err(e) => {
                self.error = Some(e);
                events.exit();
            }
        }
    }
    fn about_to_wait(&mut self, events: &ActiveEventLoop) {
        if self.test.is_none() || events.exiting() {
            return;
        }
        self.pump(events, None);
        if let (Some(test), Some(frame)) = (&mut self.test, &mut self.frame) {
            match test.step(frame) {
                Ok(true) => events.exit(),
                Err(e) => {
                    self.error = Some(e);
                    events.exit();
                }
                Ok(false) => events.set_control_flow(winit::event_loop::ControlFlow::WaitUntil(
                    Instant::now() + Duration::from_millis(16),
                )),
            }
        }
    }
    fn window_event(&mut self, events: &ActiveEventLoop, _: WindowId, e: WindowEvent) {
        self.pump(events, Some(e));
    }
    fn user_event(&mut self, events: &ActiveEventLoop, _: ()) {
        self.pump(events, None);
    }
}
pub fn run(hidden: bool) -> Result<(), String> {
    let events = EventLoop::<()>::with_user_event()
        .build()
        .map_err(|e| e.to_string())?;
    let mut app = App {
        wake: Wake(events.create_proxy()),
        frame: None,
        error: None,
        test: hidden.then(WindowTest::default),
    };
    events.run_app(&mut app).map_err(|e| e.to_string())?;
    app.error.map_or(Ok(()), Err)
}
