//! A data-only reader and writer for UTF-8 Netscape bookmark exports.
//! Never load the source as a page or copy arbitrary markup or attributes.
use crate::library::{safe_url, Link};

pub const MAX_BYTES: u64 = 16 * 1024 * 1024;
const LIMIT: usize = MAX_BYTES as usize;
const MAX_LINKS: usize = 10_000;
const MAX_DEPTH: usize = 16;
const MAX_FOLDER: usize = 80;
const MAX_URL: usize = 4096;
const MAX_TEXT_BYTES: usize = 10 * 1024;
const MAX_TIME: u64 = (1 << 53) - 1;
const DOCTYPE: &str = "<!DOCTYPE NETSCAPE-Bookmark-file-1>";

fn address(raw: &str) -> Option<String> {
    if raw.len() > MAX_URL || raw.contains(char::is_control) {
        return None;
    }
    let raw = raw.trim();
    let (_, rest) = raw.split_once("://")?;
    let host = rest.split(['/', '?', '#', '\\']).next()?;
    if host.is_empty() || host.contains('@') {
        return None;
    }
    safe_url(raw).filter(|url| url.len() <= MAX_URL)
}

fn valid_folder(name: &str) -> bool {
    !name.trim().is_empty() && name.chars().count() <= MAX_FOLDER
}

// An edit sends the original and proposed entries together. Each gets 10 KiB
// for its JSON-escaped address and title, plus at most 5 KiB for its folder
// names (16 × 80 Unicode scalars). That leaves 2 KiB for keys and delimiters.
// Control characters are rejected separately.
fn fits_editor(url: &str, title: &str) -> bool {
    let bytes = url.len() + title.len();
    let escapes = url
        .bytes()
        .chain(title.bytes())
        .filter(|&b| matches!(b, b'"' | b'\\'));
    bytes <= MAX_TEXT_BYTES && bytes + escapes.count() <= MAX_TEXT_BYTES
}

// Bound lookahead so a long string of literal ampersands is still linear.
// Unknown entities and raw query parameter separators stay literal.
fn decode(mut raw: &str) -> Option<String> {
    let mut out = String::new();
    while let Some((prefix, tail)) = raw.split_once('&') {
        out.push_str(prefix);
        raw = tail;
        let Some(n) = tail.bytes().take(16).position(|b| b == b';') else {
            out.push('&');
            continue;
        };
        let ch = match &tail[..n] {
            "amp" | "AMP" => '&',
            "quot" | "QUOT" => '"',
            "apos" => '\'',
            "lt" | "LT" => '<',
            "gt" | "GT" => '>',
            "nbsp" => '\u{a0}',
            "ndash" => '–',
            "mdash" => '—',
            "hellip" => '…',
            "Tab" => '\t',
            "NewLine" => '\n',
            s if s.starts_with("#x") || s.starts_with("#X") => {
                char::from_u32(u32::from_str_radix(&s[2..], 16).ok()?)?
            }
            s if s.starts_with('#') => char::from_u32(s[1..].parse().ok()?)?,
            _ => {
                out.push('&');
                continue;
            }
        };
        out.push(ch);
        raw = &tail[n + 1..];
    }
    out.push_str(raw);
    (!out.contains(char::is_control)).then_some(out)
}

#[derive(Default)]
struct Tag<'a> {
    name: String,
    href: Option<&'a str>,
    date: Option<&'a str>,
    toolbar: bool,
    mobile: bool,
}

fn word<'a>(s: &mut &'a str) -> Result<&'a str, ()> {
    let n = s
        .bytes()
        .take_while(|b| b.is_ascii_alphanumeric() || b"_:.-".contains(b))
        .count();
    if !(1..=128).contains(&n) {
        return Err(());
    }
    let (name, rest) = s.split_at(n);
    *s = rest;
    Ok(name)
}

fn value<'a>(s: &mut &'a str) -> Result<&'a str, ()> {
    *s = s.trim_ascii_start();
    if let Some(quote @ ('\'' | '"')) = s.chars().next() {
        let (v, rest) = s[1..].split_once(quote).ok_or(())?;
        *s = rest;
        Ok(v)
    } else {
        let end = s
            .find(|c: char| c.is_ascii_whitespace() || c == '>')
            .ok_or(())?;
        let (v, rest) = s.split_at(end);
        if v.is_empty() || v.contains(['<', '\'', '"']) {
            return Err(());
        }
        *s = rest;
        Ok(v)
    }
}

// Consume one tag without copying ICON, event handlers, or other attributes.
fn tag<'a>(s: &mut &'a str) -> Result<Tag<'a>, ()> {
    *s = s.strip_prefix('<').ok_or(())?;
    let closing = s.starts_with('/');
    if closing {
        *s = &s[1..];
    }
    let mut name = word(s)?.to_ascii_lowercase();
    if closing {
        name.insert(0, '/');
    }
    let mut t = Tag {
        name,
        ..Tag::default()
    };
    loop {
        let rest = s.trim_ascii_start();
        if let Some(tail) = rest.strip_prefix('>').or_else(|| rest.strip_prefix("/>")) {
            *s = tail;
            return Ok(t);
        }
        if closing || rest.len() == s.len() {
            return Err(());
        }
        *s = rest;
        let key = word(s)?;
        let v = if let Some(tail) = s.trim_ascii_start().strip_prefix('=') {
            *s = tail;
            value(s)?
        } else {
            ""
        };
        if key.eq_ignore_ascii_case("href") {
            if t.href.replace(v).is_some() {
                return Err(());
            }
        } else if key.eq_ignore_ascii_case("add_date") {
            t.date = Some(v);
        } else if key.eq_ignore_ascii_case("personal_toolbar_folder") {
            t.toolbar = v.eq_ignore_ascii_case("true") || v == "1";
        } else if key.eq_ignore_ascii_case("data-luma-group") {
            t.mobile = v == "synced";
        }
    }
}

fn next<'a>(s: &mut &'a str) -> Result<Option<Tag<'a>>, ()> {
    loop {
        *s = s.trim_ascii_start();
        if s.is_empty() {
            return Ok(None);
        }
        if let Some(rest) = s.strip_prefix("<!--") {
            *s = rest.split_once("-->").ok_or(())?.1;
            continue;
        }
        let t = tag(s)?;
        match t.name.as_str() {
            "p" | "/p" | "/dt" | "/dd" => continue,
            "dd" => *s = &s[s.find('<').ok_or(())?..],
            _ => return Ok(Some(t)),
        }
    }
}

fn text<'a>(s: &mut &'a str, end: &str) -> Result<&'a str, ()> {
    let (content, rest) = s.split_at(s.find('<').ok_or(())?);
    *s = rest;
    if tag(s)?.name != end {
        return Err(());
    }
    Ok(content)
}

// Each stored Link owns its entire path. A small input can otherwise expand
// into gigabytes when many anchors share a single long folder name.
fn charge(budget: &mut usize, url: &str, title: &str, folders: &[String]) -> Result<(), ()> {
    let size = url.len() + title.len() + folders.iter().map(String::len).sum::<usize>();
    *budget = budget.checked_sub(size).ok_or(())?;
    Ok(())
}

pub fn parse(bytes: &[u8]) -> Result<(Vec<Link>, usize), ()> {
    if bytes.len() > LIMIT {
        return Err(());
    }
    let mut s = std::str::from_utf8(bytes).map_err(|_| ())?;
    s = s.strip_prefix('\u{feff}').unwrap_or(s).trim_ascii_start();
    if s.get(..DOCTYPE.len())
        .is_some_and(|d| d.eq_ignore_ascii_case(DOCTYPE))
    {
        s = &s[DOCTYPE.len()..];
    }
    let mut links = Vec::new();
    let mut skipped = 0;
    let mut budget = LIMIT;
    let mut folders = Vec::new();
    let mut group = "other";
    let (mut opened, mut closed) = (false, false);
    while let Some(t) = next(&mut s)? {
        match t.name.as_str() {
            "meta" if !opened => {}
            "title" | "h1" if !opened => {
                text(&mut s, if t.name == "title" { "/title" } else { "/h1" })?;
            }
            "dl" if !opened => opened = true,
            "/dl" if opened && !closed => {
                if folders.pop().is_none() {
                    if group == "other" {
                        closed = true;
                    } else {
                        group = "other";
                    }
                }
            }
            "hr" if opened && !closed => {}
            "dt" if opened && !closed => {
                let item = next(&mut s)?.ok_or(())?;
                match item.name.as_str() {
                    "hr" => {}
                    "h3" => {
                        let label = decode(text(&mut s, "/h3")?).ok_or(())?;
                        if next(&mut s)?.ok_or(())?.name != "dl" {
                            return Err(());
                        }
                        if item.toolbar || item.mobile {
                            if !folders.is_empty()
                                || group != "other"
                                || item.toolbar == item.mobile
                            {
                                return Err(());
                            }
                            group = if item.toolbar {
                                "bookmark_bar"
                            } else {
                                "synced"
                            };
                        } else {
                            if folders.len() == MAX_DEPTH || !valid_folder(&label) {
                                return Err(());
                            }
                            folders.push(label);
                        }
                    }
                    "a" => {
                        if links.len() + skipped >= MAX_LINKS {
                            return Err(());
                        }
                        let title = decode(text(&mut s, "/a")?);
                        let url = item.href.and_then(decode).and_then(|v| address(&v));
                        let (Some(title), Some(url)) = (title, url) else {
                            skipped += 1;
                            continue;
                        };
                        let title = title.trim();
                        let title = if title.is_empty() { &url } else { title };
                        // Identity includes the complete title. Truncating here
                        // could merge distinct entries during duplicate removal.
                        if !fits_editor(&url, title) {
                            skipped += 1;
                            continue;
                        }
                        charge(&mut budget, &url, title, &folders)?;
                        links.push(Link {
                            title: title.to_owned(),
                            url,
                            time: item
                                .date
                                .and_then(|d| d.parse().ok())
                                .filter(|&d| d <= MAX_TIME)
                                .unwrap_or_default(),
                            folders: folders.clone(),
                            group: group.into(),
                        });
                    }
                    _ => return Err(()),
                }
            }
            _ => return Err(()),
        }
    }
    if !closed || links.is_empty() && skipped == 0 {
        return Err(());
    }
    Ok((links, skipped))
}

#[derive(Debug, PartialEq, Eq)]
pub enum ExportError {
    Size,
    Unsupported,
}

fn escape(html: &mut String, value: &str) -> Result<(), ExportError> {
    for ch in value.chars() {
        match ch {
            '&' => html.push_str("&amp;"),
            '<' => html.push_str("&lt;"),
            '>' => html.push_str("&gt;"),
            '"' => html.push_str("&quot;"),
            '\'' => html.push_str("&#39;"),
            c if c.is_control() => return Err(ExportError::Unsupported),
            c => html.push(c),
        }
        if html.len() > LIMIT {
            return Err(ExportError::Size);
        }
    }
    Ok(())
}

/// Stream adjacent paths in the original order. A path that reappears later
/// reopens its folder so even interleaved duplicates keep their positions.
pub fn render(links: &[Link]) -> Result<String, ExportError> {
    use ExportError::{Size, Unsupported};
    if links.is_empty() {
        return Err(Unsupported);
    }
    if links.len() > MAX_LINKS {
        return Err(Size);
    }
    let mut html = format!("{DOCTYPE}\n<META HTTP-EQUIV=\"Content-Type\" CONTENT=\"text/html; charset=UTF-8\">\n<TITLE>Bookmarks</TITLE>\n<H1>Bookmarks</H1>\n<DL><p>\n");
    let mut budget = LIMIT;
    let mut group = "other";
    let mut previous: &[String] = &[];
    for link in links {
        let url = address(&link.url).ok_or(Unsupported)?;
        if link.folders.len() > MAX_DEPTH || link.time > MAX_TIME || !fits_editor(&url, &link.title)
        {
            return Err(Unsupported);
        }
        charge(&mut budget, &url, &link.title, &link.folders).map_err(|_| Size)?;
        let root = match link.group.as_str() {
            "" | "bookmark_bar" => "bookmark_bar",
            "other" => "other",
            "synced" => "synced",
            _ => return Err(Unsupported),
        };
        let common = previous
            .iter()
            .zip(&link.folders)
            .take_while(|(a, b)| root == group && a == b)
            .count();
        for _ in common..previous.len() {
            html.push_str("</DL><p>\n");
        }
        if root != group {
            if group != "other" {
                html.push_str("</DL><p>\n");
            }
            match root {
                "bookmark_bar" => html.push_str(
                    "<DT><H3 PERSONAL_TOOLBAR_FOLDER=\"true\">Bookmarks bar</H3>\n<DL><p>\n",
                ),
                "synced" => html.push_str(
                    "<DT><H3 DATA-LUMA-GROUP=\"synced\">Mobile bookmarks</H3>\n<DL><p>\n",
                ),
                _ => {}
            }
            group = root;
        }
        for name in &link.folders[common..] {
            if !valid_folder(name) {
                return Err(Unsupported);
            }
            html.push_str("<DT><H3>");
            escape(&mut html, name)?;
            html.push_str("</H3>\n<DL><p>\n");
        }
        previous = &link.folders;
        html.push_str("<DT><A HREF=\"");
        escape(&mut html, &url)?;
        html.push_str("\" ADD_DATE=\"");
        html.push_str(&link.time.to_string());
        html.push_str("\">");
        escape(&mut html, &link.title)?;
        html.push_str("</A>\n");
    }
    for _ in 0..previous.len() + usize::from(group != "other") + 1 {
        html.push_str("</DL><p>\n");
    }
    (html.len() <= LIMIT).then_some(html).ok_or(Size)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chrome_toolbar_nested_folders_entities_and_other_bookmarks() {
        let sample = concat!(
            "\u{feff}<!DOCTYPE NETSCAPE-Bookmark-file-1>\r\n",
            "<!-- <DT><A HREF='https://ignored.invalid/'>Comment</A> -->",
            "<META HTTP-EQUIV=\"Content-Type\" CONTENT=\"text/html; charset=UTF-8\">",
            "<title>Bookmarks</title><H1>Bookmarks</H1>\n<DL><p>",
            "<DT><h3 personal_toolbar_folder = 'TRUE'>Local toolbar</h3><DL><p>",
            "<DT><H3>Maps &amp; travel</H3><DL><DT><H3>Europe / Asia</H3><DL>",
            "<DT><a ICON='data:image/png;base64,unused>text'\n",
            " href = \"HTTPS://Example.invalid/?a=1&amp;b=2&raw=3\" ADD_DATE='123'>",
            "Caf&#233; &lt;A&gt; &quot;test&quot; &amp;amp; &#x1F30D;</a></DT>",
            "<DD>Ignored description\n</DL></DL><p></DL><p>",
            "<DT><A href=http://second.invalid>Second</A></DL><p>",
        );
        let (links, skipped) = parse(sample.as_bytes()).unwrap();
        assert_eq!((links.len(), skipped), (2, 0));
        assert_eq!(links[0].group, "bookmark_bar");
        assert_eq!(links[0].folders, ["Maps & travel", "Europe / Asia"]);
        assert_eq!(links[0].title, "Café <A> \"test\" &amp; 🌍");
        assert_eq!(links[0].url, "https://example.invalid/?a=1&b=2&raw=3");
        assert_eq!(links[0].time, 123);
        assert_eq!(links[1].group, "other");
        assert!(links[1].folders.is_empty());
        assert_eq!(links[1].url, "http://second.invalid/");
        assert!(!render(&links).unwrap().contains("data:image"));
    }

    #[test]
    fn round_trip_escaped_interleaved_paths_and_duplicates() {
        let bookmark = |group: &str, folders: &[&str]| Link {
            title: "<script>\"A\" & 'B'</script>".into(),
            url: "https://site.invalid/find?one=1&two=2".into(),
            time: 1234567890,
            group: group.into(),
            folders: folders.iter().map(|s| s.to_string()).collect(),
        };
        let mut links = vec![
            bookmark("", &["Notes & <drafts>"]),
            bookmark("bookmark_bar", &["Notes & <drafts>", "Nested"]),
            bookmark("bookmark_bar", &["Notes & <drafts>", "Nested"]),
            bookmark("other", &["Mobile bookmarks"]),
            bookmark("synced", &[]),
            bookmark("other", &[]),
            bookmark("bookmark_bar", &[]),
        ];
        let html = render(&links).unwrap();
        assert!(html.starts_with(DOCTYPE));
        assert!(html.contains("one=1&amp;two=2"));
        assert!(html.contains("Notes &amp; &lt;drafts&gt;"));
        assert!(html.contains("&lt;script&gt;&quot;A&quot; &amp; &#39;B&#39;&lt;/script&gt;"));
        assert!(!html.contains("<script>"));
        let (back, skipped) = parse(html.as_bytes()).unwrap();
        assert_eq!(skipped, 0);
        links[0].group = "bookmark_bar".into();
        assert_eq!(
            serde_json::to_value(back).unwrap(),
            serde_json::to_value(links).unwrap()
        );
    }

    #[test]
    fn unsupported_or_unsafe_anchors_count_as_skipped() {
        let sample = concat!(
            "<DL><DT><A>Missing address</A>",
            "<DT><A HREF='javascript:alert(1)'>Script</A>",
            "<DT><A HREF='file:///ignored'>Local</A>",
            "<DT><A HREF='https://name:secret@site.invalid/'>Credentials</A>",
            "<DT><A HREF='https://@site.invalid/'>User info</A>",
            "<DT><A HREF='https://site.invalid/&#x0a;'>Control</A>",
            "<DT><A HREF='https://site.invalid/'>Bad&#0;</A>",
            "<DT><A HREF='https://site.invalid/' onClick='ignored()'>Safe</A></DL>",
        );
        let (links, skipped) = parse(sample.as_bytes()).unwrap();
        assert_eq!((links.len(), skipped), (1, 7));
        assert!(!render(&links).unwrap().contains("ignored()"));
        let mut link = links[0].clone();
        link.title.push('\n');
        assert!(render(&[link]).is_err());
        assert!(render(&[Link::new("Bad", "data:text/html,ignored")]).is_err());
    }

    #[test]
    fn malformed_or_unrelated_input_never_returns_a_partial_list() {
        for sample in [
            "",
            "<DL><p></DL>",
            "<html><a href='https://site.invalid'>Unrelated</a></html>",
            "<DL><DT><A href='https://site.invalid'>Truncated</A>",
            "<DL><DT><A href='https://site.invalid'>Mismatched</H3></DL>",
            "<DL><DT><H3>Missing list</H3></DL>",
            "<DL><DT><A href='https://site.invalid' href='javascript:bad'>Two</A></DL>",
            "<DL><DT><A href='https://site.invalid'>Valid</A><script>ignored()</script></DL>",
            "<DL><DT><A href='https://site.invalid'>Valid</A></DL><!--",
        ] {
            assert!(parse(sample.as_bytes()).is_err(), "{sample}");
        }
        assert!(parse(b"<DL><DT><A HREF='https://site.invalid/'>\xff</A></DL>").is_err());
    }

    #[test]
    fn import_preserves_long_title_destinations_and_bounds_edit_messages() {
        let title = "🌍".repeat((MAX_TEXT_BYTES - MAX_URL) / 4);
        let path = vec!["🌍".repeat(MAX_FOLDER); MAX_DEPTH];
        let prefix = "https://site.invalid/?";
        let url = format!("{prefix}{}", "x".repeat(MAX_URL - prefix.len()));
        let link = Link {
            title: title.clone(),
            url: url.clone(),
            time: MAX_TIME,
            group: "bookmark_bar".into(),
            folders: path.clone(),
        };
        let html = render(std::slice::from_ref(&link)).unwrap();
        assert!(html.contains(&title));
        let (links, skipped) = parse(html.as_bytes()).unwrap();
        assert_eq!((links.len(), skipped), (1, 0));
        let original = &links[0];
        assert_eq!(original.url, url);
        assert_eq!(original.title, title);
        assert_eq!(original.time, MAX_TIME);
        let edit = serde_json::json!({
            "cmd":"saveBookmark", "original":original, "index":9999,
            "title":original.title, "url":url, "folder":{"group":"bookmark_bar","folders":path}
        });
        assert!(edit.to_string().len() < 32 * 1024);
        let escaped = "\\".repeat((MAX_TEXT_BYTES - MAX_URL) / 2);
        assert!(fits_editor(&url, &escaped));
        assert!(!fits_editor(&url, &(escaped + "x")));
        let too_late = html.replace(&MAX_TIME.to_string(), &(MAX_TIME + 1).to_string());
        assert_eq!(parse(too_late.as_bytes()).unwrap().0[0].time, 0);
        let mut invalid = link;
        invalid.time += 1;
        assert!(render(&[invalid]).is_err());
        let folder = "a".repeat(MAX_FOLDER + 1);
        let html = format!("<DL><DT><H3>{folder}</H3><DL><DT><A HREF='{prefix}'>X</A></DL></DL>");
        assert!(parse(html.as_bytes()).is_err());
        let html = format!("<DL><DT><A HREF='{url}x'>X</A></DL>");
        let (links, skipped) = parse(html.as_bytes()).unwrap();
        assert!(links.is_empty() && skipped == 1);
    }

    #[test]
    fn reject_excess_count_depth_expansion_and_escaped_output() {
        let too_many = format!("<DL>{}</DL>", "<DT><A>skip</A>".repeat(MAX_LINKS + 1));
        assert!(parse(too_many.as_bytes()).is_err());
        let link = Link::new("Entry", "https://site.invalid/");
        let mut deep = link.clone();
        deep.folders = vec!["shelf".into(); MAX_DEPTH + 1];
        assert!(render(&[deep]).is_err());
        let nested = "<DT><H3>shelf</H3><DL>".repeat(MAX_DEPTH + 1);
        let end = "</DL>".repeat(MAX_DEPTH + 2);
        let sample = format!("<DL>{nested}<DT><A HREF='https://site.invalid/'>Entry</A>{end}");
        assert!(parse(sample.as_bytes()).is_err());
        let mut budget = 1024;
        let path = vec!["s".repeat(512)];
        assert!(charge(&mut budget, &link.url, &link.title, &path).is_ok());
        assert!(charge(&mut budget, &link.url, &link.title, &path).is_err());
        let expanded = Link {
            title: "&".repeat(8192),
            ..link
        };
        assert_eq!(render(&vec![expanded; 410]), Err(ExportError::Size));
    }
}
