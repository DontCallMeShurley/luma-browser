//! Bookmark folders are paths on links. The bar also includes imports whose
//! group is explicitly named "bookmark_bar".
use crate::library::{safe_url, Link};
use crate::tab_state::Summary;
use serde::Deserialize;
use serde_json::Value;
use std::collections::{HashMap, HashSet};

const BAD_FOLDER: &str = "Enter a folder name of up to 80 characters";
const DUPLICATE_FOLDER: &str = "That folder already exists";
const NO_PAGES: &str = "No open pages to bookmark";
const BAD_URL: &str = "Enter an HTTP or HTTPS address";
const BAD_TITLE: &str = "Use up to 160 characters for the bookmark title";
const STALE_LINK: &str = "This bookmark changed. Open it again.";
const STALE_FOLDER: &str = "This folder no longer exists";
const STALE_TABS: &str = "Open tabs changed. Try again.";

/// Check exactly what was shown in the confirmation before filtering addresses
/// or changing any bookmarks. Only batch commands enumerate the tabs.
pub fn apply<'a>(
    stars: &mut Vec<Link>,
    revision: u64,
    m: &Value,
    tabs: impl IntoIterator<Item = Summary<'a>>,
) -> Result<usize, &'static str> {
    match m["cmd"].as_str() {
        Some("saveBookmark") => save(stars, m).map(|()| 1),
        Some("renameFolder") => rename_folder(stars, revision, m),
        Some("moveFolder") => move_folder(stars, revision, m),
        Some("saveAllBookmarks") => {
            let urls = m["urls"].as_array().ok_or(STALE_TABS)?;
            let tabs: Vec<_> = tabs
                .into_iter()
                .filter(|t| !t.url.is_empty())
                .map(|t| Link::new(t.title, t.url))
                .collect();
            if !urls
                .iter()
                .map(Value::as_str)
                .eq(tabs.iter().map(|tab| Some(tab.url.as_str())))
            {
                return Err(STALE_TABS);
            }
            bookmark_all(stars, m["folder"].as_str().ok_or(BAD_FOLDER)?, tabs)
        }
        Some("saveMarkedBookmarks") => {
            let links = marked_tabs(&m["targets"], tabs)?;
            bookmark_all(stars, m["folder"].as_str().ok_or(BAD_FOLDER)?, links)
        }
        _ => Err(STALE_LINK),
    }
}

/// The shell owns the marks. Validate their relative order against the live
/// tab strip, allowing unrelated tabs to move or navigate in the meantime.
fn marked_tabs<'a>(
    targets: &Value,
    tabs: impl IntoIterator<Item = Summary<'a>>,
) -> Result<Vec<Link>, &'static str> {
    let targets = targets.as_array().ok_or(STALE_TABS)?;
    if targets.is_empty() {
        return Err(NO_PAGES);
    }
    let mut wanted = HashMap::with_capacity(targets.len());
    for (position, target) in targets.iter().enumerate() {
        let id = target["id"]
            .as_u64()
            .filter(|id| (1..=9_007_199_254_740_991).contains(id))
            .ok_or(STALE_TABS)?;
        let url = target["url"].as_str().ok_or(STALE_TABS)?;
        if target.as_object().map(|t| t.len()) != Some(2)
            || url.is_empty()
            || wanted.insert(id, (position, url)).is_some()
        {
            return Err(STALE_TABS);
        }
    }
    let mut links = Vec::with_capacity(targets.len());
    for tab in tabs {
        let Some(&(position, url)) = wanted.get(&tab.id) else {
            continue;
        };
        if position != links.len() || tab.url != url {
            return Err(STALE_TABS);
        }
        // Bookmark all skips unsupported URLs. A marked selection is exact.
        if address(url).is_none() {
            return Err(BAD_URL);
        }
        links.push(Link::new(tab.title, tab.url));
    }
    if links.len() != targets.len() {
        return Err(STALE_TABS);
    }
    Ok(links)
}

fn folder_name(raw: &str) -> Result<&str, &'static str> {
    let name = raw.trim();
    if name.is_empty() || name.chars().count() > 80 || raw.chars().any(char::is_control) {
        return Err(BAD_FOLDER);
    }
    Ok(name)
}

fn address(raw: &str) -> Option<String> {
    if raw.chars().any(char::is_control) {
        return None;
    }
    safe_url(raw.trim())
}

/// Pass non-home tabs in display order. Saving a tab is independent of any
/// other bookmark for its URL, including other open tabs in this same batch.
pub fn bookmark_all(
    stars: &mut Vec<Link>,
    folder: &str,
    tabs: impl IntoIterator<Item = Link>,
) -> Result<usize, &'static str> {
    let folder = folder_name(folder)?;
    let key = folder.to_lowercase();
    if stars.iter().any(|link| {
        !matches!(link.group.as_str(), "other" | "synced")
            && link
                .folders
                .first()
                .is_some_and(|name| name.trim().to_lowercase() == key)
    }) {
        return Err(DUPLICATE_FOLDER);
    }
    let links: Vec<_> = tabs
        .into_iter()
        .filter_map(|mut tab| {
            tab.url = address(&tab.url)?;
            tab.group.clear();
            tab.folders = vec![folder.to_owned()];
            Some(tab)
        })
        .collect();
    let count = links.len();
    if count == 0 {
        return Err(NO_PAGES);
    }
    stars.splice(..0, links);
    Ok(count)
}

// Never fall back to searching by URL. Two entries can legitimately share
// an address but have different names, dates or locations.
fn edit_index(stars: &[Link], message: &Value) -> Result<Option<usize>, &'static str> {
    let (index, original) = match (message.get("index"), message.get("original")) {
        (None, None) => return Ok(None),
        (Some(index), Some(original)) if original.is_object() => (index, original),
        _ => return Err(STALE_LINK),
    };
    let index = index
        .as_u64()
        .and_then(|i| usize::try_from(i).ok())
        .ok_or(STALE_LINK)?;
    let current = stars.get(index).ok_or(STALE_LINK)?;
    let old = Link::deserialize(original).map_err(|_| STALE_LINK)?;
    if current.url != old.url
        || current.title != old.title
        || current.time != old.time
        || current.group != old.group
        || current.folders != old.folders
    {
        return Err(STALE_LINK);
    }
    Ok(Some(index))
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Folder {
    #[serde(default)]
    group: String,
    folders: Vec<String>,
}

impl Folder {
    fn contains(&self, link: &Link) -> bool {
        root(&link.group) == root(&self.group) && link.folders.starts_with(&self.folders)
    }

    // The picker shows one name per child of this exact parent, even when
    // that child only has links further down its tree.
    fn sibling_name<'a>(&self, link: &'a Link) -> Option<&'a str> {
        let (_, parent) = self.folders.split_last()?;
        if root(&link.group) != root(&self.group) || !link.folders.starts_with(parent) {
            return None;
        }
        let name = link.folders.get(parent.len())?;
        (!name.trim().is_empty()).then_some(name.as_str())
    }

    fn adjacent_start(&self, stars: &[Link], earlier: &str, later: &str) -> Option<usize> {
        // Repeated, interleaved members do not create new sibling positions.
        let mut seen = HashSet::new();
        let mut siblings = stars.iter().enumerate().filter_map(|(index, link)| {
            let name = self.sibling_name(link)?;
            seen.insert(name).then_some((index, name))
        });
        let (start, _) = siblings.find(|&(_, name)| name == earlier)?;
        (siblings.next()?.1 == later).then_some(start)
    }
}

fn root(group: &str) -> &str {
    match group {
        "bookmark_bar" => "",
        name => name,
    }
}

#[derive(Debug, PartialEq)]
pub struct FolderPage {
    pub title: String,
    pub url: String,
}

/// Resolve the confirmed library snapshot locally. A large folder can exceed
/// the shell message limit if the confirmation repeats every URL. Indices
/// preserve library order and distinguish duplicate links.
fn confirmed_folder(
    stars: &[Link],
    revision: u64,
    message: &Value,
) -> Result<(Folder, Vec<usize>), &'static str> {
    let target = &message["folder"];
    if revision == 0
        || message["revision"].as_u64() != Some(revision)
        || !target["group"].is_string()
    {
        return Err(STALE_FOLDER);
    }
    let folder = Folder::deserialize(target).map_err(|_| STALE_FOLDER)?;
    if folder.folders.is_empty() || folder.folders.iter().any(|part| part.trim().is_empty()) {
        return Err(STALE_FOLDER);
    }
    let members: Vec<_> = stars
        .iter()
        .enumerate()
        .filter_map(|(i, link)| folder.contains(link).then_some(i))
        .collect();
    if members.is_empty() || message["count"].as_u64() != Some(members.len() as u64) {
        return Err(STALE_FOLDER);
    }
    Ok((folder, members))
}

/// Imported folders may exist only through descendants. Check the component
/// at this depth even on deeper paths, skipping the source subtree itself.
fn rename_folder(
    stars: &mut [Link],
    revision: u64,
    message: &Value,
) -> Result<usize, &'static str> {
    let (folder, members) = confirmed_folder(stars, revision, message)?;
    let (old, parent) = folder.folders.split_last().ok_or(STALE_FOLDER)?;
    let name = folder_name(message["name"].as_str().ok_or(BAD_FOLDER)?)?;
    let key = name.to_lowercase();
    if stars.iter().any(|link| {
        root(&link.group) == root(&folder.group)
            && link.folders.starts_with(parent)
            && link
                .folders
                .get(parent.len())
                .is_some_and(|s| s != old && s.trim().to_lowercase() == key)
    }) {
        return Err(DUPLICATE_FOLDER);
    }
    for &i in &members {
        stars[i].folders[parent.len()] = name.to_owned();
    }
    Ok(members.len())
}

fn move_folder(
    stars: &mut Vec<Link>,
    revision: u64,
    message: &Value,
) -> Result<usize, &'static str> {
    if message.as_object().map(|fields| fields.len()) != Some(6) {
        return Err(STALE_FOLDER);
    }
    let (folder, members) = confirmed_folder(stars, revision, message)?;
    let selected = folder.folders.last().ok_or(STALE_FOLDER)?.as_str();
    let neighbor = message["neighbor"].as_str().ok_or(STALE_FOLDER)?;
    let (earlier, later) = match message["direction"].as_str() {
        Some("up") => (neighbor, selected),
        Some("down") => (selected, neighbor),
        _ => return Err(STALE_FOLDER),
    };
    let start = folder
        .adjacent_start(stars, earlier, later)
        .ok_or(STALE_FOLDER)?;

    // Both directions move the later subtree before the first earlier link.
    // Extraction keeps the order of the moved links and of every other link.
    let moved: Vec<_> = stars
        .extract_if(start.., |link| folder.sibling_name(link) == Some(later))
        .collect();
    stars.splice(start..start, moved);
    Ok(members.len())
}

/// Validate the entire batch before either host creates a tab or navigates.
pub fn open_folder(
    stars: &[Link],
    revision: u64,
    message: &Value,
) -> Result<Vec<FolderPage>, &'static str> {
    let (_, members) = confirmed_folder(stars, revision, message)?;
    members
        .into_iter()
        .map(|i| {
            let link = &stars[i];
            let url = address(&link.url).ok_or(BAD_URL)?;
            let title = link.title.trim().chars().take(200).collect();
            Ok(FolderPage { title, url })
        })
        .collect()
}

/// Send only after a successful open and its state update. The shell can
/// identify the exact new rows even when the folder holds duplicate URLs.
pub fn opened_group(message: &Value, first: u64, last: u64) -> Option<Value> {
    if !message.get("groupTabs")?.as_bool()? || first == 0 {
        return None;
    }
    let count = last.checked_sub(first)?.checked_add(1)?;
    if message["count"].as_u64()? != count {
        return None;
    }
    let name = message["folder"]["folders"].as_array()?.last()?.as_str()?;
    let name: String = name
        .trim()
        .chars()
        .filter(|ch| !ch.is_control())
        .take(40)
        .collect();
    Some(serde_json::json!({"kind":"folderGroup", "first":first, "count":count, "name":name}))
}

#[test]
fn folder_group_identifies_only_the_accepted_batch() {
    let mut req = serde_json::json!({"count":2,"folder":{"folders":["Work"," Notes & links "]}});
    assert_eq!(opened_group(&req, 11, 12), None);
    req["groupTabs"] = serde_json::json!(true);
    assert_eq!(
        opened_group(&req, 11, 12),
        Some(serde_json::json!({
            "kind":"folderGroup","first":11,"count":2,"name":"Notes & links"
        }))
    );
    for (first, last) in [(1, 0), (0, 1), (11, 11), (11, 13)] {
        assert_eq!(opened_group(&req, first, last), None);
    }
    req["folder"]["folders"][1] = Value::String("a\n".repeat(80));
    assert_eq!(opened_group(&req, 11, 12).unwrap()["name"], "a".repeat(40));
}

fn destination(stars: &[Link], target: &Value) -> Result<Folder, &'static str> {
    if let Some(name) = target.as_str() {
        return Ok(Folder {
            group: String::new(),
            folders: if name.is_empty() {
                Vec::new()
            } else {
                vec![folder_name(name)?.to_owned()]
            },
        });
    }
    if !target.is_object() {
        return Err(STALE_FOLDER);
    }
    // Validate the actual path components, including any slash in an imported
    // folder name. A parent with links only in subfolders still exists.
    let folder = Folder::deserialize(target).map_err(|_| STALE_FOLDER)?;
    if !stars.iter().any(|link| folder.contains(link)) {
        return Err(STALE_FOLDER);
    }
    Ok(folder)
}

/// Creating omits index and original. An edit supplies both. Omitting folder
/// keeps the current location, while an empty string explicitly selects the bar.
pub fn save(stars: &mut Vec<Link>, message: &Value) -> Result<(), &'static str> {
    let index = edit_index(stars, message)?;
    let original = index.map(|i| &stars[i]);
    let title = message["title"].as_str().ok_or(BAD_TITLE)?;
    let url = message["url"].as_str().ok_or(BAD_URL)?;
    let canonical = address(url).ok_or(BAD_URL)?;
    let same_title = original.is_some_and(|link| link.title == title);
    if !same_title && (title.chars().any(char::is_control) || title.trim().chars().count() > 160) {
        return Err(BAD_TITLE);
    }
    let mut link = Link::new(title, &canonical);
    if let Some(old) = original {
        // Imported titles may exceed the limit for newly entered text.
        if same_title {
            link.title.clone_from(&old.title);
        }
        if old.url == url {
            link.url.clone_from(&old.url);
        }
        link.time = old.time;
        link.group.clone_from(&old.group);
        link.folders.clone_from(&old.folders);
    }
    if let Some(target) = message.get("folder") {
        let location = destination(stars, target)?;
        link.group = location.group;
        link.folders = location.folders;
    }
    if let Some(index) = index {
        stars[index] = link;
    } else {
        stars.insert(0, link);
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    const A: &str = "https://example.org/a";
    const B: &str = "https://example.org/b";

    fn tab<'a>(id: u64, title: &'a str, url: &'a str) -> Summary<'a> {
        Summary {
            id,
            title,
            url,
            busy: false,
            sleeping: false,
            pinned: false,
            mute: false,
            icon: "",
        }
    }

    fn nested() -> Link {
        Link {
            url: A.into(),
            title: "Imported".into(),
            group: "bookmark_bar".into(),
            folders: vec!["Reading".into(), "Travel / Maps".into()],
            time: 123,
        }
    }

    fn imported(rows: &[(&str, &[&str])]) -> Vec<Link> {
        rows.iter()
            .enumerate()
            .map(|(i, &(group, path))| Link {
                group: group.into(),
                folders: path.iter().map(|&s| s.into()).collect(),
                time: i as u64,
                ..nested()
            })
            .collect()
    }

    #[test]
    fn moving_uneven_interleaved_subtrees_preserves_every_link_in_both_directions() {
        let original = imported(&[
            ("", &["Reading", "Older"]),
            ("other", &["Reading", "Places"]),
            ("bookmark_bar", &["Reading", "Travel / Maps", "One"]),
            ("", &["Reading"]),
            ("", &["Reading", "  "]),
            ("", &["Reading", "Older", "Nested"]),
            ("", &["Reading", "Places", "East"]),
            ("synced", &["Reading", "Places"]),
            ("", &["Elsewhere", "Places"]),
            ("", &["Reading", "Travel / Maps"]),
            ("", &["Reading", "Next"]),
            ("bookmark_bar", &["Reading", "Places", "West"]),
            ("", &["Reading", "Places", "West", "Coast"]),
        ]);
        let expected = [0, 1, 6, 11, 12, 2, 3, 4, 5, 7, 8, 9, 10].map(|i| &original[i]);
        for (group, selected, direction, neighbor, count) in [
            ("", "Travel / Maps", "down", "Places", 2),
            ("bookmark_bar", "Places", "up", "Travel / Maps", 3),
        ] {
            let mut stars = original.clone();
            let m = json!({"cmd":"moveFolder","revision":7,"count":count,
                "folder":{"group":group,"folders":["Reading",selected]},
                "direction":direction,"neighbor":neighbor});
            assert_eq!(apply(&mut stars, 7, &m, []), Ok(count));
            assert_eq!(json!(stars), json!(expected));
            assert_eq!(apply(&mut stars, 7, &m, []), Err(STALE_FOLDER));
            assert_eq!(json!(stars), json!(expected));
        }
    }

    #[test]
    fn moving_requires_a_current_snapshot_and_an_exact_adjacent_visible_sibling() {
        let mut stars = imported(&[
            ("other", &["A"]),
            ("", &["A"]),
            ("other", &["B"]),
            ("other", &[" B ", "Child"]),
            ("bookmark_bar", &["A", "Child"]),
            ("other", &["A"]),
            ("other", &["C"]),
            ("other", &[" B "]),
        ]);
        let before = json!(stars);
        let m = json!({"cmd":"moveFolder","revision":4,"count":1,
            "folder":{"group":"other","folders":["B"]},"direction":"down","neighbor":" B "});
        assert_eq!(apply(&mut stars, 5, &m, []), Err(STALE_FOLDER));
        for (field, value) in [
            ("revision", json!("4")),
            ("count", json!(0)),
            ("count", json!(2)),
            ("folder", json!({"group":"","folders":["B"]})),
            ("folder", json!({"group":"other","folders":[" "]})),
            ("folder", json!({"folders":["B"]})),
            ("neighbor", json!("A")),
            ("neighbor", json!("B")),
            ("neighbor", json!("C")),
            ("neighbor", Value::Null),
            ("direction", json!("up")),
            ("direction", json!("right")),
            ("direction", Value::Null),
            ("index", json!(0)),
        ] {
            let mut bad = m.clone();
            bad[field] = value;
            assert_eq!(apply(&mut stars, 4, &bad, []), Err(STALE_FOLDER));
        }
        for (name, count, direction, neighbor) in [("A", 2, "up", "B"), ("C", 1, "down", " B ")] {
            let edge = json!({"cmd":"moveFolder","revision":4,"count":count,
                "folder":{"group":"other","folders":[name]},"direction":direction,"neighbor":neighbor});
            assert_eq!(apply(&mut stars, 4, &edge, []), Err(STALE_FOLDER));
        }
        assert_eq!(json!(stars), before);
        assert_eq!(apply(&mut stars, 4, &m, []), Ok(1));
        assert_eq!(
            stars.iter().map(|s| s.time).collect::<Vec<_>>(),
            [0, 1, 3, 7, 2, 4, 5, 6]
        );
    }

    #[test]
    fn rename_changes_one_component_of_exact_members_preserving_imports() {
        let mut descendant = nested();
        descendant.group.clear();
        descendant.folders.push("Travel / Maps".into());
        let mut other = nested();
        other.group = "other".into();
        let mut separate = nested();
        separate.folders[0] = "Books".into();
        separate.folders[1] = "Places / Maps".into();
        let mut legacy = nested();
        legacy.url = "file:///local".into();
        let mut stars = vec![nested(), other, descendant, separate, legacy, nested()];
        let mut expected = stars.clone();
        for i in [0, 2, 4, 5] {
            expected[i].folders[1] = "Places / Maps".into();
        }
        let m = json!({"cmd":"renameFolder","revision":7,"count":4,"name":" Places / Maps ",
            "folder":{"group":"bookmark_bar","folders":["Reading","Travel / Maps"]}});
        assert_eq!(apply(&mut stars, 7, &m, []), Ok(4));
        assert_eq!(json!(stars), json!(expected));
    }

    #[test]
    fn rename_checks_nested_siblings_even_if_only_descendants_exist() {
        let mut sibling = nested();
        sibling.group.clear();
        sibling.folders[1] = "  Café ".into();
        sibling.folders.push("Subfolder".into());
        let mut stars = vec![nested(), sibling];
        let before = json!(stars);
        let mut m = json!({"cmd":"renameFolder","revision":4,"count":1,"name":"CAFÉ",
            "folder":{"group":"","folders":["Reading","Travel / Maps"]}});
        assert_eq!(apply(&mut stars, 4, &m, []), Err(DUPLICATE_FOLDER));
        assert_eq!(json!(stars), before);
        m["name"] = json!("travel / maps");
        assert_eq!(apply(&mut stars, 4, &m, []), Ok(1));
        assert_eq!(stars[0].folders, ["Reading", "travel / maps"]);
        assert_eq!(json!(stars[1]), before[1]);
    }

    #[test]
    fn rename_requires_a_current_nonempty_folder_and_valid_name() {
        let mut stars = vec![nested()];
        let before = json!(stars);
        let mut m = json!({"cmd":"renameFolder","revision":3,"count":1,"name":"Books",
            "folder":{"group":"","folders":["Reading"]}});
        assert_eq!(apply(&mut stars, 4, &m, []), Err(STALE_FOLDER));
        for (field, value) in [
            ("count", json!(2)),
            ("revision", Value::Null),
            ("folder", json!({"group":"","folders":[]})),
            ("folder", json!({"folders":["Reading"]})),
            ("folder", json!({"group":"other","folders":["Reading"]})),
        ] {
            let mut stale = m.clone();
            stale[field] = value;
            assert_eq!(apply(&mut stars, 3, &stale, []), Err(STALE_FOLDER));
        }
        for bad in [
            Value::Null,
            json!("  "),
            json!("A\nB"),
            json!("é".repeat(81)),
        ] {
            m["name"] = bad;
            assert_eq!(apply(&mut stars, 3, &m, []), Err(BAD_FOLDER));
        }
        assert_eq!(json!(stars), before);
        m["name"] = json!("é".repeat(80));
        assert_eq!(apply(&mut stars, 3, &m, []), Ok(1));
        assert_eq!(stars[0].folders, ["é".repeat(80), "Travel / Maps".into()]);
    }

    #[test]
    fn opening_a_folder_preserves_order_duplicates_and_exact_paths() {
        let mut other = nested();
        other.group = "other".into();
        other.title = "Other group".into();
        let direct = Link {
            folders: vec!["Reading".into()],
            ..Link::new("Direct", B)
        };
        let mut copy = nested();
        copy.title = "Copy".into();
        copy.folders.push("Nested".into());
        let stars = [nested(), other, direct, copy, Link::new("Root", B)];
        let mut m = json!({"revision":7, "folder":{"group":"","folders":["Reading"]}, "count":3});
        let pages = open_folder(&stars, 7, &m).unwrap();
        let pairs: Vec<_> = pages
            .iter()
            .map(|p| (p.title.as_str(), p.url.as_str()))
            .collect();
        assert_eq!(pairs, [("Imported", A), ("Direct", B), ("Copy", A)]);
        m["folder"] = json!({"group":"bookmark_bar","folders":["Reading","Travel / Maps"]});
        m["count"] = json!(2);
        let subfolder = open_folder(&stars, 7, &m).unwrap();
        assert_eq!(subfolder[0], pages[0]);
        assert_eq!(subfolder[1], pages[2]);
        m["folder"]["folders"] = json!(["Reading", "Travel", "Maps"]);
        assert_eq!(open_folder(&stars, 7, &m), Err(STALE_FOLDER));
        m["folder"] = json!({"group":"other","folders":["Reading"]});
        m["count"] = json!(1);
        assert_eq!(open_folder(&stars, 7, &m).unwrap()[0].title, "Other group");
    }

    #[test]
    fn opening_requires_a_current_nonempty_folder_and_exact_count() {
        let stars = [nested()];
        let mut m = json!({"revision":7, "folder":{"group":"","folders":["Reading"]}, "count":1});
        assert_eq!(open_folder(&stars, 8, &m), Err(STALE_FOLDER));
        m["revision"] = json!(0);
        assert_eq!(open_folder(&stars, 0, &m), Err(STALE_FOLDER));
        m["revision"] = json!(7);
        for count in [json!(0), json!(2), json!("1"), Value::Null] {
            m["count"] = count;
            assert_eq!(open_folder(&stars, 7, &m), Err(STALE_FOLDER));
        }
        m["count"] = json!(1);
        for folder in [
            json!({"group":"","folders":[]}),
            json!({"group":"","folders":[""]}),
            json!({"folders":["Reading"]}),
            json!({"group":"synced","folders":["Reading"]}),
            json!({"group":"other","folders":["Reading"]}),
            json!({"group":"","folders":["Read"]}),
            json!("Reading"),
        ] {
            m["folder"] = folder;
            assert_eq!(open_folder(&stars, 7, &m), Err(STALE_FOLDER));
        }
    }

    #[test]
    fn one_bad_folder_url_rejects_the_whole_batch() {
        let mut stars = [nested(), nested(), nested()];
        let m = json!({"revision":7, "folder":{"group":"bookmark_bar","folders":["Reading"]}, "count":3});
        for url in [
            "javascript:alert(1)",
            "file:///local",
            "https://u:p@example.org/",
            "search terms",
            "https://example.org/a\nb",
        ] {
            stars[1].url = url.into();
            assert_eq!(open_folder(&stars, 7, &m), Err(BAD_URL));
        }
        stars[1].url = "HTTP://EXAMPLE.ORG".into();
        assert_eq!(
            open_folder(&stars, 7, &m).unwrap()[1].url,
            "http://example.org/"
        );
        assert_eq!(stars[1].url, "HTTP://EXAMPLE.ORG");
    }

    #[test]
    fn all_tabs_use_a_new_folder_and_preserve_order_and_duplicates() {
        let mut existing = nested();
        existing.group = "other".into();
        let mut stars = vec![existing.clone()];
        let m = json!({
            "cmd":"saveAllBookmarks", "folder":" Reading ",
            "urls":[A,"file:///local",B,A]
        });
        let tabs = [
            tab(1, "First", A),
            tab(2, "Home", ""),
            tab(3, "Invalid", "file:///local"),
            tab(4, "Second", B),
            tab(5, "Third", A),
        ];
        assert_eq!(apply(&mut stars, 0, &m, tabs), Ok(3));
        assert_eq!(stars.len(), 4);
        assert_eq!(json!(stars[3]), json!(existing));
        for (link, (title, url)) in stars
            .iter()
            .zip([("First", A), ("Second", B), ("Third", A)])
        {
            assert_eq!(link.title, title);
            assert_eq!(link.url, url);
            assert_eq!(link.folders, ["Reading"]);
            assert!(link.group.is_empty());
        }
    }

    #[test]
    fn changed_confirmation_never_saves_a_partial_list() {
        let mut stars = vec![nested()];
        let before = json!(stars);
        let tabs = || [tab(1, "A", A), tab(2, "B", B), tab(3, "A2", A)];
        for urls in [
            json!([A, B]),
            json!([A, A, B]),
            json!([A, B, B]),
            json!([A, B, A, A]),
            json!([A, null, A]),
            Value::Null,
        ] {
            let m = json!({"cmd":"saveAllBookmarks","folder":"New","urls":urls});
            assert_eq!(apply(&mut stars, 0, &m, tabs()), Err(STALE_TABS));
            assert_eq!(json!(stars), before);
        }
    }

    #[test]
    fn marked_tabs_use_display_order_and_native_titles_without_url_deduplication() {
        let mut stars = vec![nested()];
        let tabs = [
            tab(9, "First", A),
            tab(4, "Skipped", B),
            tab(1, "Home", ""),
            tab(2, "Copy", A),
        ];
        let m = json!({"cmd":"saveMarkedBookmarks","folder":" Work ",
            "targets":[{"id":9,"url":A},{"id":2,"url":A}]});
        assert_eq!(apply(&mut stars, 0, &m, tabs), Ok(2));
        assert_eq!(stars.len(), 3);
        for (link, title) in stars.iter().zip(["First", "Copy"]) {
            assert_eq!(link.title, title);
            assert_eq!(link.url, A);
            assert_eq!(link.folders, ["Work"]);
        }
        assert_eq!(json!(stars[2]), json!(nested()));
    }

    #[test]
    fn stale_or_malformed_marked_tabs_never_save_a_subset() {
        let tabs = || [tab(9, "First", A), tab(4, "Home", ""), tab(2, "Copy", A)];
        let mut stars = vec![nested()];
        let before = json!(stars);
        let first = json!({"id":9,"url":A});
        let last = json!({"id":2,"url":A});
        let mut m = json!({"cmd":"saveMarkedBookmarks","folder":"Work","targets":[]});
        assert_eq!(apply(&mut stars, 0, &m, tabs()), Err(NO_PAGES));
        for targets in [
            Value::Null,
            json!([first, first]),
            json!([last, first]),
            json!([first, {"id":2,"url":B}]),
            json!([first, {"id":3,"url":A}]),
            json!([first, {"id":4,"url":""}]),
            json!([first, {"id":4,"url":A}]),
            json!([first, {"id":"2","url":A}]),
            json!([first, {"id":2,"url":null}]),
            json!([first, {"id":2,"url":A,"title":"Injected"}]),
            json!([first, [2, A]]),
        ] {
            m["targets"] = targets;
            assert_eq!(apply(&mut stars, 0, &m, tabs()), Err(STALE_TABS));
            assert_eq!(json!(stars), before);
        }
        for id in [0, 1u64 << 53] {
            m["targets"] = json!([{"id":id,"url":A}]);
            assert_eq!(
                apply(&mut stars, 0, &m, [tab(id, "Invalid", A)]),
                Err(STALE_TABS)
            );
        }
        for url in [
            "file:///local",
            "https://user:pass@example.org/",
            "https://example.org/a\nb",
        ] {
            m["targets"] = json!([first, {"id":2,"url":url}]);
            let unsafe_tabs = [tab(9, "First", A), tab(2, "Invalid", url)];
            assert_eq!(apply(&mut stars, 0, &m, unsafe_tabs), Err(BAD_URL));
        }
        m["targets"] = json!([first, last]);
        m["folder"] = json!(" reading ");
        assert_eq!(apply(&mut stars, 0, &m, tabs()), Err(DUPLICATE_FOLDER));
        assert_eq!(json!(stars), before);
    }

    #[test]
    fn reject_existing_or_invalid_batch_folders_and_empty_batches() {
        let mut stars = vec![nested()];
        let before = json!(stars);
        let tabs = [Link::new("A", A)];
        for name in ["", "  ", "A\nB", &"é".repeat(81)] {
            assert_eq!(
                bookmark_all(&mut stars, name, tabs.clone()),
                Err(BAD_FOLDER)
            );
        }
        assert_eq!(
            bookmark_all(&mut stars, " reading ", tabs.clone()),
            Err(DUPLICATE_FOLDER)
        );
        assert_eq!(bookmark_all(&mut stars, "Unused", []), Err(NO_PAGES));
        assert_eq!(
            bookmark_all(
                &mut stars,
                "Unused",
                [Link::new("", "https://u:p@example.org/")]
            ),
            Err(NO_PAGES)
        );
        assert_eq!(json!(stars), before);
        assert_eq!(bookmark_all(&mut stars, &"é".repeat(80), tabs), Ok(1));
    }

    #[test]
    fn edit_only_the_selected_copy_and_keep_its_date_and_path() {
        let mut stars = vec![Link::new("Copy", A), nested()];
        let before = json!(stars[0]);
        let edit = json!({"cmd":"saveBookmark","index":1,"original":stars[1],
                          "title":" Revised ","url":B});
        assert_eq!(apply(&mut stars, 0, &edit, []), Ok(1));
        assert_eq!(json!(stars[0]), before);
        assert_eq!(stars[1].title, "Revised");
        assert_eq!(stars[1].url, B);
        assert_eq!(stars[1].time, 123);
        assert_eq!(stars[1].group, "bookmark_bar");
        assert_eq!(stars[1].folders, nested().folders);
        let edited = json!(stars);
        assert_eq!(save(&mut stars, &edit), Err(STALE_LINK));
        assert_eq!(json!(stars), edited);
    }

    #[test]
    fn moving_an_import_preserves_long_titles_and_unspecified_fields() {
        let mut imported = Link::new("Example", "https://EXAMPLE.org");
        imported.title = "Example ".repeat(30);
        let mut mobile = nested();
        mobile.group = "synced".into();
        let mut stars = vec![imported.clone(), mobile.clone()];
        let original = json!(imported);
        assert!(original.get("group").is_none() && original.get("folders").is_none());
        let m = json!({
            "index":0, "original":original, "title":imported.title, "url":imported.url,
            "folder":{"group":"synced","folders":mobile.folders}
        });
        save(&mut stars, &m).unwrap();
        assert_eq!(stars[0].title, imported.title);
        assert_eq!(stars[0].url, imported.url);
        assert_eq!(stars[0].time, imported.time);
        assert_eq!(stars[0].group, mobile.group);
        assert_eq!(stars[0].folders, mobile.folders);
        assert_eq!(json!(stars[1]), json!(mobile));
    }

    #[test]
    fn explicit_moves_use_existing_paths_or_single_bar_folders() {
        let mut stars = vec![nested()];
        let create = json!({"title":"", "url":A, "folder":{"group":"","folders":["Reading"]}});
        save(&mut stars, &create).unwrap();
        assert_eq!(stars[0].title, A);
        assert_eq!(stars[0].folders, ["Reading"]);
        for (target, expected) in [
            (
                json!({"group":"bookmark_bar", "folders":nested().folders}),
                nested().folders,
            ),
            (json!(" New "), vec!["New".into()]),
            (json!(""), vec![]),
        ] {
            let m =
                json!({"index":0,"original":stars[0],"title":"Updated","url":B,"folder":target});
            save(&mut stars, &m).unwrap();
            assert_eq!(stars[0].folders, expected);
        }
        assert_eq!(json!(stars[1]), json!(nested()));
    }

    #[test]
    fn malformed_and_stale_edits_cannot_modify_another_link() {
        let mut stars = vec![nested(), nested()];
        stars[1].time += 1;
        let before = json!(stars);
        for m in [
            json!({"index":1,"original":stars[0],"title":"Old","url":B}),
            json!({"index":2,"original":stars[0],"title":"Old","url":B}),
            json!({"index":0,"title":"Old","url":B}),
            json!({"original":stars[0],"title":"Old","url":B}),
            json!({"title":"A","url":B,"folder":{"group":"other","folders":["Reading"]}}),
            json!({"title":"A","url":B,"folder":{"folders":["Reading","Gone"]}}),
            json!({"title":"A","url":B,"folder":null}),
            json!({"title":"A","url":"javascript:alert(1)"}),
            json!({"title":"A","url":"https://example.org/a\nb"}),
            json!({"title":"B".repeat(161),"url":B}),
        ] {
            assert!(save(&mut stars, &m).is_err());
            assert_eq!(json!(stars), before);
        }
    }
}
