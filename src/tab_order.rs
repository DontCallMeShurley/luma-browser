//! Pinned tabs form a prefix. These operations do not select or wake a page.
use crate::tab_state::Describe;
use serde_json::Value;

pub fn toggle<T>(tabs: &mut Vec<T>, index: usize, pin: impl Fn(&mut T) -> &mut bool) {
    if index >= tabs.len() {
        return;
    }
    let mut tab = tabs.remove(index);
    let flag = pin(&mut tab);
    *flag = !*flag;
    let mut boundary = 0;
    for t in tabs.iter_mut() {
        if !*pin(t) {
            break;
        }
        boundary += 1;
    }
    tabs.insert(boundary, tab);
}

pub fn move_to<T>(tabs: &mut Vec<T>, from: usize, to: usize, pinned: impl Fn(&T) -> bool) {
    if from == to
        || from >= tabs.len()
        || to >= tabs.len()
        || pinned(&tabs[from]) != pinned(&tabs[to])
    {
        return;
    }
    let item = tabs.remove(from);
    tabs.insert(to, item);
}

/// A fresh tab is unpinned, so it cannot split the pinned prefix.
pub fn right_of<T>(tabs: &[T], anchor: u64, describe: impl Fn(&T) -> (u64, bool)) -> Option<usize> {
    let index = tabs.iter().position(|t| describe(t).0 == anchor)?;
    Some(if describe(&tabs[index]).1 {
        tabs.partition_point(|t| describe(t).1)
    } else {
        index + 1
    })
}

pub fn move_one<T>(
    tabs: &mut [T],
    anchor: u64,
    right: bool,
    describe: impl Fn(&T) -> (u64, bool),
) -> bool {
    let Some(from) = tabs.iter().position(|t| describe(t).0 == anchor) else {
        return false;
    };
    let Some(to) = from.checked_add_signed(if right { 1 } else { -1 }) else {
        return false;
    };
    if to >= tabs.len() || describe(&tabs[from]).1 != describe(&tabs[to]).1 {
        return false;
    }
    tabs.swap(from, to);
    true
}

/// Match only the fields shown by the shell, including the empty URL on Home.
/// A single forward scan rejects missing, duplicated and reordered target IDs.
fn marked<T: Describe>(tabs: &[T], message: &Value) -> Option<Vec<bool>> {
    let targets = message["targets"].as_array()?;
    if targets.is_empty() || targets.len() > tabs.len() {
        return None;
    }
    let mut selected = vec![false; tabs.len()];
    let mut remaining = tabs.iter().map(Describe::describe).enumerate();
    for target in targets {
        let id = target["id"].as_u64().filter(|id| *id != 0)?;
        let (i, row) = remaining.find(|(_, row)| row.id == id)?;
        if target["pinned"].as_bool()? != row.pinned || target["url"].as_str()? != row.url {
            return None;
        }
        selected[i] = true;
    }
    Some(selected)
}

pub fn pin_marked<T: Describe>(
    tabs: &mut [T],
    message: &Value,
    pin: impl Fn(&mut T) -> &mut bool,
) -> bool {
    let Some(pinned) = message["pinned"].as_bool() else {
        return false;
    };
    let Some(selected) = marked(tabs, message) else {
        return false;
    };
    let mut changed = false;
    for (tab, selected) in tabs.iter_mut().zip(selected) {
        if selected {
            let flag = pin(tab);
            changed |= *flag != pinned;
            *flag = pinned;
        }
    }
    if changed {
        // Stable ordering puts the moved tabs at the existing pin boundary.
        tabs.sort_by_key(|tab| !tab.describe().pinned);
    }
    changed
}

/// Return the fallback selection and closed tabs in display order. The host
/// tears down views only after the complete confirmation has been validated.
pub fn take_batch<T: Describe>(
    tabs: &mut Vec<T>,
    active: u64,
    message: &Value,
) -> Option<(u64, Vec<T>)> {
    let cmd = message["cmd"].as_str()?;
    if matches!(cmd, "closeOthers" | "closeRight") {
        let anchor = message["id"].as_u64().unwrap_or(active);
        let ids = serde_json::from_value::<Vec<u64>>(message["targets"].clone()).ok()?;
        let removed = take_group(tabs, anchor, cmd == "closeRight", &ids, |t| {
            let row = t.describe();
            (row.id, row.pinned)
        });
        return (!removed.is_empty()).then_some((anchor, removed));
    }
    if cmd != "closeMarked" || active == 0 || message["id"].as_u64()? != active {
        return None;
    }
    let selected = marked(tabs, message)?;
    let index = tabs.iter().position(|t| t.describe().id == active)?;
    if tabs
        .iter()
        .zip(&selected)
        .any(|(t, &close)| close && t.describe().pinned)
    {
        return None;
    }
    // Prefer the right on a tie, as in a single close. No survivor means no
    // change, even if the active tab was included in the confirmation.
    let next = (0..tabs.len())
        .filter(|&i| !selected[i])
        .min_by_key(|&i| (i.abs_diff(index), i < index))?;
    let fallback = tabs[next].describe().id;
    let count = message["targets"].as_array()?.len();
    Some((fallback, remove_group(tabs, count, |i, _| selected[i])))
}

/// Validate the exact list that was shown in the confirmation. Another tab
/// can open, close or move before the native host receives the command.
pub fn take_group<T>(
    tabs: &mut Vec<T>,
    anchor: u64,
    right_only: bool,
    requested: &[u64],
    describe: impl Fn(&T) -> (u64, bool),
) -> Vec<T> {
    let Some(index) = tabs.iter().position(|t| describe(t).0 == anchor) else {
        return Vec::new();
    };
    let target = |i: usize, t: &T| i != index && (!right_only || i > index) && !describe(t).1;
    let ids = tabs
        .iter()
        .enumerate()
        .filter(|(i, t)| target(*i, t))
        .map(|(_, t)| describe(t).0);
    if requested.is_empty() || !ids.eq(requested.iter().copied()) {
        return Vec::new();
    }
    remove_group(tabs, requested.len(), target)
}

fn remove_group<T>(tabs: &mut Vec<T>, count: usize, target: impl Fn(usize, &T) -> bool) -> Vec<T> {
    let mut removed = Vec::with_capacity(count);
    let mut kept = Vec::with_capacity(tabs.len() - count);
    for (i, t) in tabs.drain(..).enumerate() {
        if target(i, &t) {
            removed.push(t)
        } else {
            kept.push(t)
        }
    }
    *tabs = kept;
    removed
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn new_tab_follows_the_anchor_or_the_last_pin() {
        let tabs = [(8, true), (4, true), (3, false), (1, false)];
        assert_eq!(right_of(&tabs, 8, |t| *t), Some(2));
        assert_eq!(right_of(&tabs, 4, |t| *t), Some(2));
        assert_eq!(right_of(&tabs[..2], 8, |t| *t), Some(2));
        assert_eq!(right_of(&tabs, 3, |t| *t), Some(3));
        assert_eq!(right_of(&tabs, 1, |t| *t), Some(4));
        assert_eq!(right_of(&tabs, 9, |t| *t), None);
        assert_eq!(right_of(&tabs[..0], 8, |t| *t), None);
    }

    #[test]
    fn one_step_never_wraps_or_crosses_the_pin_boundary() {
        let original = [(8, true), (4, true), (3, false), (1, false)];
        let mut tabs = original;
        for (id, right) in [(8, false), (4, true), (3, false), (1, true), (9, false)] {
            assert!(!move_one(&mut tabs, id, right, |t| *t));
            assert_eq!(tabs, original);
        }
        assert!(move_one(&mut tabs, 8, true, |t| *t));
        assert!(move_one(&mut tabs, 1, false, |t| *t));
        assert_eq!(tabs, [(4, true), (8, true), (1, false), (3, false)]);
    }

    #[test]
    fn group_close_never_touches_pins_or_a_changed_target_list() {
        let mut tabs = vec![(5, true), (2, false), (8, false), (7, false)];
        assert!(take_group(&mut tabs, 8, false, &[2], |t| *t).is_empty());
        assert!(take_group(&mut tabs, 1, false, &[2, 8, 7], |t| *t).is_empty());
        assert!(take_group(&mut tabs, 8, false, &[5, 2, 7], |t| *t).is_empty());
        assert_eq!(take_group(&mut tabs, 8, true, &[7], |t| *t), [(7, false)]);
        assert_eq!(tabs, [(5, true), (2, false), (8, false)]);
        assert_eq!(take_group(&mut tabs, 8, false, &[2], |t| *t), [(2, false)]);
        assert_eq!(tabs, [(5, true), (8, false)]);
    }

    #[test]
    fn toggling_preserves_both_groups() {
        let mut tabs = vec![(1, false), (2, false), (3, false), (4, false)];
        toggle(&mut tabs, 2, |t| &mut t.1);
        toggle(&mut tabs, 3, |t| &mut t.1);
        assert_eq!(tabs, [(3, true), (4, true), (1, false), (2, false)]);
        toggle(&mut tabs, 0, |t| &mut t.1);
        assert_eq!(tabs, [(4, true), (3, false), (1, false), (2, false)]);
    }

    #[test]
    fn drags_stay_in_the_same_group() {
        let mut tabs = vec![(1, true), (2, true), (3, false), (4, false)];
        move_to(&mut tabs, 0, 1, |t| t.1);
        move_to(&mut tabs, 3, 2, |t| t.1);
        move_to(&mut tabs, 1, 3, |t| t.1);
        move_to(&mut tabs, 2, 0, |t| t.1);
        move_to(&mut tabs, 0, 7, |t| t.1);
        toggle(&mut tabs, 4, |t| &mut t.1);
        assert_eq!(tabs, [(2, true), (1, true), (4, false), (3, false)]);
    }
}
