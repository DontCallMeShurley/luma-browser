//! Per-controller state for optional WebView2 suspension. No document data.
use std::time::{Duration, Instant};

pub const TIMER: usize = 47;
pub const INTERVAL_MS: u32 = 60_000;
const DELAY: Duration = Duration::from_secs(5 * 60);

#[derive(Clone, Copy, Default, PartialEq)]
enum Phase {
    #[default]
    Awake,
    Pending,
    Cancelled,
    Paused,
}

#[derive(Clone, Copy, Default)]
pub struct Tracker {
    since: Option<Instant>,
    phase: Phase,
}

impl Tracker {
    /// Return true when the controller needs Resume. Keep a cancelled attempt
    /// outstanding until its callback, even if the tab becomes hidden again.
    pub fn track(&mut self, hidden: bool, now: Instant) -> bool {
        if hidden {
            self.since.get_or_insert(now);
            return false;
        }
        self.since = None;
        self.phase = match self.phase {
            Phase::Pending => Phase::Cancelled,
            Phase::Paused => Phase::Awake,
            _ => return false,
        };
        true
    }

    pub fn due(&self, now: Instant, immediate: bool) -> bool {
        self.phase == Phase::Awake
            && self
                .since
                .is_some_and(|since| immediate || now.saturating_duration_since(since) >= DELAY)
    }

    // A failed wake must not make a paused page look ready for a second
    // suspension. A cancelled request still needs to consume its callback.
    pub fn wake_failed(&mut self) {
        if self.phase == Phase::Awake {
            self.phase = Phase::Paused;
        }
    }

    pub fn begin(&mut self) {
        self.phase = Phase::Pending;
    }

    /// A successful but superseded attempt must be undone. Engine refusal
    /// leaves the page running and permits another attempt on a later sweep.
    pub fn complete(&mut self, success: bool, eligible: bool) -> bool {
        if !matches!(self.phase, Phase::Pending | Phase::Cancelled) {
            return false;
        }
        let keep = success && eligible && self.phase == Phase::Pending;
        self.phase = if keep { Phase::Paused } else { Phase::Awake };
        success && !keep
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_uninterrupted_hidden_time_counts() {
        let mut idle = Tracker::default();
        let start = Instant::now();
        let late = start + DELAY - Duration::from_millis(1);
        assert!(!idle.due(start, true));
        assert!(!idle.track(true, start));
        assert!(!idle.track(true, late));
        assert!(!idle.due(late, false));
        assert!(idle.due(start + DELAY, false));
        assert!(!idle.track(false, start + DELAY));
        assert!(!idle.due(start + DELAY, true));
        idle.track(true, start + DELAY);
        assert!(!idle.due(late + DELAY, false));
    }

    #[test]
    fn pending_pause_cannot_survive_a_selection_pin_or_disable_and_reenable() {
        let now = Instant::now();
        let mut idle = Tracker::default();
        idle.track(true, now);
        idle.begin();
        assert!(!idle.due(now, true));
        assert!(idle.track(false, now));
        assert!(!idle.track(false, now));
        idle.track(true, now);
        assert!(!idle.due(now + DELAY, false));
        assert!(idle.complete(true, true));
        assert!(idle.due(now + DELAY, false));
    }

    #[test]
    fn failed_wake_preserves_a_pause_and_a_cancelled_request() {
        let now = Instant::now();
        let mut idle = Tracker::default();
        idle.track(true, now);
        idle.begin();
        assert!(idle.track(false, now));
        idle.wake_failed();
        assert!(idle.complete(true, true));
        idle.wake_failed();
        idle.track(true, now);
        assert!(!idle.due(now + DELAY, true));
        assert!(idle.track(false, now));
        assert!(!idle.track(false, now));
    }

    #[test]
    fn refusal_or_changed_page_never_leaves_a_pause_behind() {
        let mut idle = Tracker::default();
        let now = Instant::now();
        idle.track(true, now);
        idle.begin();
        assert!(!idle.complete(false, true));
        assert!(idle.due(now, true));
        idle.begin();
        assert!(idle.complete(true, false));
        idle.begin();
        assert!(!idle.complete(true, true));
        assert!(!idle.complete(true, true));
        assert!(!idle.due(now + DELAY, false));
        assert!(idle.track(false, now));
        assert!(!idle.track(false, now));
    }
}
