//! Validate the entire confirmation against the current tab model before
//! asking any native view to release its page.
use crate::{library::safe_url, tab_state::Describe};
use serde_json::Value;
use std::collections::HashMap;

const STALE: &str = "Tabs changed. No tabs were unloaded.";
const PARTIAL: &str = "Some tabs could not be unloaded.";

pub(crate) fn eligible(tab: &impl Describe, active: u64, url: &str) -> bool {
    let t = tab.describe();
    // Home tabs expose an empty URL. Unloaded pages are marked sleeping.
    t.id != 0
        && t.id != active
        && !t.pinned
        && !t.busy
        && !t.sleeping
        && t.url == url
        && !url.chars().any(char::is_control)
        && safe_url(url).is_some()
}

pub(crate) fn background<T: Describe>(
    tabs: &mut [T],
    active: u64,
    message: &Value,
    mut release: impl FnMut(&mut T, &str) -> bool,
) -> Result<(), &'static str> {
    let targets = message["targets"].as_array().ok_or(STALE)?;
    if active == 0
        || message["id"].as_u64() != Some(active)
        || targets.is_empty()
        || targets.len() >= tabs.len()
    {
        return Err(STALE);
    }
    let mut slots: HashMap<_, _> = tabs
        .iter()
        .enumerate()
        .map(|(i, t)| (t.describe().id, i))
        .collect();
    if slots.len() != tabs.len() || slots.remove(&active).is_none() {
        return Err(STALE);
    }
    let mut plan = Vec::with_capacity(targets.len());
    for target in targets {
        let id = target["id"].as_u64().ok_or(STALE)?;
        let url = target["url"].as_str().ok_or(STALE)?;
        // Removing each ID also rejects duplicates, regardless of URL.
        let i = slots.remove(&id).ok_or(STALE)?;
        if !eligible(&tabs[i], active, url) {
            return Err(STALE);
        }
        plan.push((i, url));
    }

    // A native navigation can race the shell. Stop at the first refusal.
    // Reloading prior successes to undo them would lose their sleeping state.
    for (position, (i, url)) in plan.into_iter().enumerate() {
        if !release(&mut tabs[i], url) {
            return Err(if position == 0 { STALE } else { PARTIAL });
        }
    }
    Ok(())
}
