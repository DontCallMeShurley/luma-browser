//! Pinned tabs form a prefix. These operations do not select or wake a page.
use crate::{recent::RecentTabs, tab_state::Describe};
use serde_json::Value;
use std::cell::Cell;

/// Repeated callbacks usually refer to the active tab or the one just left.
/// Store only offsets. Check the live ID even after a hit, since a close,
/// pin, drag or recovery can change the order between any two calls.
#[derive(Default)]
pub struct RecentPositions(Cell<[usize; 2]>);

impl RecentPositions {
    pub fn find<T>(&self, tabs: &[T], id: u64, key: impl Fn(&T) -> u64) -> Option<usize> {
        let [first, second] = self.0.get();
        if tabs.get(first).is_some_and(|t| key(t) == id) {
            return Some(first);
        }
        let found = if second != first && tabs.get(second).is_some_and(|t| key(t) == id) {
            second
        } else if tabs.last().is_some_and(|t| key(t) == id) {
            tabs.len() - 1
        } else {
            tabs.iter().position(|t| key(t) == id)?
        };
        self.0.set([found, first]);
        Some(found)
    }
}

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

fn index<T: Describe>(tabs: &[T], id: u64) -> Option<usize> {
    tabs.iter().position(|t| t.describe().id == id)
}

fn drag_indices<T: Describe>(tabs: &[T], message: &Value) -> Option<(usize, usize)> {
    let from = index(tabs, message["id"].as_u64()?)?;
    let to = index(tabs, message["to"].as_u64()?)?;
    (from != to && tabs[from].describe().pinned == tabs[to].describe().pinned).then_some((from, to))
}

/// Return the two original indices only when the move changed the order.
pub fn move_single<T: Describe>(
    tabs: &mut Vec<T>,
    active: u64,
    message: &Value,
) -> Option<(usize, usize)> {
    let right = match message["cmd"].as_str()? {
        "move" => {
            let (from, to) = drag_indices(tabs, message)?;
            move_to(tabs, from, to, |t| t.describe().pinned);
            return Some((from, to));
        }
        "moveLeft" => false,
        "moveRight" => true,
        _ => return None,
    };
    let anchor = message.get("id").map_or(Some(active), Value::as_u64)?;
    let from = index(tabs, anchor)?;
    let to = from.checked_add_signed(if right { 1 } else { -1 })?;
    // Restrict the existing step operation to the adjacent pair to avoid
    // looking up the same anchor twice across a large strip.
    let pair = tabs.get_mut(from.min(to)..=from.max(to))?;
    move_one(pair, anchor, right, |t| {
        let row = t.describe();
        (row.id, row.pinned)
    })
    .then_some((from, to))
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

pub fn move_marked<T: Describe>(tabs: &mut Vec<T>, message: &Value) -> bool {
    if message["cmd"] != "moveMarked" {
        return false;
    }
    let Some(mut selected) = marked(tabs, message) else {
        return false;
    };
    if let Some(direction) = message.get("direction") {
        if message.get("id").is_some() || message.get("to").is_some() {
            return false;
        }
        let right = match direction.as_str() {
            Some("left") => false,
            Some("right") => true,
            _ => return false,
        };
        // Walk from the leading edge. Swapping the marks with their tabs
        // lets every member of a movable run follow its neighbour once.
        let n = tabs.len();
        let mut changed = false;
        for i in 1..n {
            let (from, to) = if right {
                (n - i - 1, n - i)
            } else {
                (i, i - 1)
            };
            if selected[from]
                && !selected[to]
                && tabs[from].describe().pinned == tabs[to].describe().pinned
            {
                tabs.swap(from, to);
                selected.swap(from, to);
                changed = true;
            }
        }
        return changed;
    }

    let Some((from, to)) = drag_indices(tabs, message) else {
        return false;
    };
    let pinned = tabs[to].describe().pinned;
    if !selected[from]
        || selected[to]
        || tabs
            .iter()
            .zip(&selected)
            .any(|(t, &marked)| marked && t.describe().pinned != pinned)
    {
        return false;
    }
    // Locate the unmarked destination in the remaining strip. A rightward
    // drag lands after it, a leftward drag before it, even for split marks.
    let at = selected[..to].iter().filter(|&&m| !m).count() + usize::from(from < to);
    let count = selected.iter().filter(|&&m| m).count();
    let group = remove_group(tabs, count, |i, _| selected[i]);
    tabs.splice(at..at, group);
    true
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
    closed: &mut RecentTabs,
) -> Option<(u64, Vec<T>)> {
    let cmd = message["cmd"].as_str()?;
    if matches!(cmd, "closeOthers" | "closeRight") {
        let anchor = message.get("id").map_or(Some(active), Value::as_u64)?;
        let ids = message["targets"].as_array()?.iter().map(Value::as_u64);
        let removed = take_group(tabs, anchor, cmd == "closeRight", ids, closed);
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
    Some((
        fallback,
        close_group(tabs, count, |i, _| selected[i], closed),
    ))
}

/// Validate the exact list that was shown in the confirmation. Another tab
/// can open, close or move before the native host receives the command.
fn take_group<T: Describe>(
    tabs: &mut Vec<T>,
    anchor: u64,
    right_only: bool,
    requested: impl ExactSizeIterator<Item = Option<u64>>,
    closed: &mut RecentTabs,
) -> Vec<T> {
    let Some(index) = index(tabs, anchor) else {
        return Vec::new();
    };
    let target = |i: usize, t: &T| i != index && (!right_only || i > index) && !t.describe().pinned;
    let ids = tabs
        .iter()
        .enumerate()
        .filter(|(i, t)| target(*i, t))
        .map(|(_, t)| Some(t.describe().id));
    let count = requested.len();
    if count == 0 || !ids.eq(requested) {
        return Vec::new();
    }
    close_group(tabs, count, target, closed)
}

fn close_group<T: Describe>(
    tabs: &mut Vec<T>,
    count: usize,
    target: impl Fn(usize, &T) -> bool,
    closed: &mut RecentTabs,
) -> Vec<T> {
    closed.record_many(
        tabs,
        tabs.iter()
            .enumerate()
            .filter_map(|(i, t)| target(i, t).then_some(i)),
    );
    remove_group(tabs, count, target)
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
    use serde_json::json;

    #[derive(Clone, Copy, Debug, PartialEq, Eq)]
    struct Row {
        id: u64,
        pinned: bool,
    }

    impl Describe for Row {
        fn describe(&self) -> crate::tab_state::Summary<'_> {
            crate::tab_state::Summary {
                id: self.id,
                pinned: self.pinned,
                title: "Home",
                url: "",
                busy: false,
                sleeping: false,
                mute: false,
                icon: "",
            }
        }
    }

    #[test]
    fn recent_positions_revalidate_both_slots_after_edits() {
        let positions = RecentPositions::default();
        let mut tabs = vec![32, 11, 7, 6, 14];
        let find = |tabs: &[u64], id| positions.find(tabs, id, |t| *t);
        assert_eq!(find(&tabs, 7), Some(2));
        assert_eq!(find(&tabs, 14), Some(4));
        tabs.swap(2, 4);
        assert_eq!(find(&tabs, 7), Some(4));
        tabs.remove(2);
        assert_eq!(find(&tabs, 14), None);
        assert_eq!(find(&tabs, 7), Some(3));
        tabs.insert(0, 12);
        assert_eq!(find(&tabs, 6), Some(3));
        assert_eq!(find(&tabs, 7), Some(4));
        assert_eq!(find(&[], 7), None);
        assert_eq!(find(&[8, 9], 9), Some(1));
        assert_eq!(find(&[8, 9], 7), None);
    }

    #[test]
    fn alternating_between_distant_tabs_checks_at_most_two_ids_after_warmup() {
        let tabs: Vec<u64> = (1..=5000).rev().collect();
        let positions = RecentPositions::default();
        for i in [1290, 4980] {
            assert_eq!(positions.find(&tabs, tabs[i], |t| *t), Some(i));
        }
        let reads = Cell::new(0);
        for i in [1290, 4980].into_iter().cycle().take(24) {
            let found = positions.find(&tabs, tabs[i], |t| {
                reads.set(reads.get() + 1);
                *t
            });
            assert_eq!(found, Some(i));
        }
        assert!(reads.get() <= 48);
    }

    // Reverse the IDs so the movement direction cannot be inferred from them.
    fn strips() -> impl Iterator<Item = Vec<Row>> {
        (1..=6).flat_map(|n| {
            (0..=n).map(move |pins| {
                (0..n)
                    .map(|i| Row {
                        id: (n - i) as u64,
                        pinned: i < pins,
                    })
                    .collect()
            })
        })
    }

    #[test]
    fn single_moves_report_original_indices_only_on_success() {
        for rows in strips() {
            for (from, source) in rows.iter().enumerate() {
                for (to, target) in rows.iter().enumerate() {
                    let mut expected = rows.clone();
                    let moved = from != to && source.pinned == target.pinned;
                    if moved {
                        expected.remove(from);
                        expected.insert(to, *source);
                    }
                    let mut commands = vec![json!({"cmd":"move","id":source.id,"to":target.id})];
                    if from.abs_diff(to) == 1 {
                        let cmd = if from < to { "moveRight" } else { "moveLeft" };
                        commands.extend([json!({"cmd":cmd}), json!({"cmd":cmd,"id":source.id})]);
                    }
                    for message in commands {
                        let mut tabs = rows.clone();
                        assert_eq!(
                            move_single(&mut tabs, source.id, &message),
                            moved.then_some((from, to))
                        );
                        assert_eq!(tabs, expected);
                    }
                }
            }
        }
    }

    #[test]
    fn every_mark_pattern_moves_whole_runs_or_drops_in_display_order() {
        for rows in strips() {
            let n = rows.len();
            for mask in 0..(1usize << n) {
                let selected = |i: usize| mask & (1 << i) != 0;
                let group: Vec<_> = (0..n).filter(|&i| selected(i)).map(|i| rows[i]).collect();
                let targets: Vec<_> = group
                    .iter()
                    .map(|r| json!({"id":r.id, "pinned":r.pinned, "url":""}))
                    .collect();
                let check = |message: Value, expected: &[Row]| {
                    let mut tabs = rows.clone();
                    assert_eq!(
                        move_marked(&mut tabs, &message),
                        expected != rows.as_slice(),
                        "{message}"
                    );
                    assert_eq!(tabs, expected, "{message}");
                };
                for direction in ["left", "right"] {
                    // Reference result: rotate each original run with its
                    // neighbouring gap, treating the pin boundary as an edge.
                    let mut expected = rows.clone();
                    let mut i = 0;
                    while i < n {
                        let start = i;
                        i += 1;
                        if !selected(start) {
                            continue;
                        }
                        let pin = rows[start].pinned;
                        while i < n && selected(i) && rows[i].pinned == pin {
                            i += 1;
                        }
                        if direction == "left" && start > 0 && rows[start - 1].pinned == pin {
                            expected[start - 1..i].rotate_left(1);
                        } else if direction == "right" && i < n && rows[i].pinned == pin {
                            expected[start..=i].rotate_right(1);
                        }
                    }
                    check(
                        json!({"cmd":"moveMarked","direction":direction,"targets":targets}),
                        &expected,
                    );
                }
                for (from, source) in rows.iter().enumerate() {
                    for (to, target) in rows.iter().enumerate() {
                        let mut expected = rows.clone();
                        if selected(from)
                            && !selected(to)
                            && group.iter().all(|r| r.pinned == target.pinned)
                        {
                            expected.clear();
                            for (i, row) in rows.iter().enumerate().filter(|(i, _)| !selected(*i)) {
                                if i == to && from > to {
                                    expected.extend_from_slice(&group);
                                }
                                expected.push(*row);
                                if i == to && from < to {
                                    expected.extend_from_slice(&group);
                                }
                            }
                        }
                        check(
                            json!({"cmd":"moveMarked","id":source.id,"to":target.id,"targets":targets}),
                            &expected,
                        );
                    }
                }
            }
        }
    }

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
        let row = |id| Row {
            id,
            pinned: id == 5,
        };
        let mut tabs = vec![row(5), row(2), row(8), row(7)];
        let mut closed = RecentTabs::default();
        let mut take = |tabs: &mut Vec<Row>, anchor, right, ids: &[u64]| {
            take_group(
                tabs,
                anchor,
                right,
                ids.iter().copied().map(Some),
                &mut closed,
            )
        };
        assert!(take(&mut tabs, 8, false, &[2]).is_empty());
        assert!(take(&mut tabs, 1, false, &[2, 8, 7]).is_empty());
        assert!(take(&mut tabs, 8, false, &[5, 2, 7]).is_empty());
        assert_eq!(take(&mut tabs, 8, true, &[7]), [row(7)]);
        assert_eq!(tabs, [row(5), row(2), row(8)]);
        assert_eq!(take(&mut tabs, 8, false, &[2]), [row(2)]);
        assert_eq!(tabs, [row(5), row(8)]);
        assert!(closed.is_empty()); // All fixture rows display Home.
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
