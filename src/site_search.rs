//! Opt-in site searches. The shell names a saved shortcut and supplies text.
//! Only a complete, validated HTTPS query value can receive that text.
use serde::{Deserialize, Deserializer, Serialize};
use serde_json::Value;
use std::collections::HashMap;
use url::{form_urlencoded, Url};

const MAX_SITES: usize = 32;
const MAX_TEMPLATE: usize = 4096;
const MAX_QUERY: usize = 8192;
// Both the previous and proposed lists travel in a single shell message.
const MAX_LIST: usize = 8192;
const STALE: &str = "Search shortcuts changed. Try again.";
const COUNT: &str = "Use up to 32 search shortcuts.";
const SIZE: &str = "Search shortcuts are too large. Shorten the addresses.";
const KEYWORD: &str = "Use a unique keyword starting with a lowercase letter.";
const TEMPLATE: &str = "Use an HTTPS address with %s as the entire value of one query parameter.";

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Site {
    pub keyword: String,
    pub template: String,
}

fn keyword(s: &str) -> bool {
    s.len() <= 24
        && s.as_bytes().first().is_some_and(u8::is_ascii_lowercase)
        && s.bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b, b'_' | b'-'))
        && !matches!(s, "tabs" | "bookmarks" | "history" | "reading")
}

fn escapes(s: &str) -> bool {
    s.split('%').skip(1).all(|part| {
        matches!(part.as_bytes(), [a,b,..] if a.is_ascii_hexdigit() && b.is_ascii_hexdigit())
    })
}

fn template(raw: &str) -> Option<Url> {
    if raw.len() > MAX_TEMPLATE
        || raw.contains(['#', '\\'])
        || raw.chars().any(|c| c.is_whitespace() || c.is_control())
    {
        return None;
    }
    let (scheme, rest) = raw.split_once("://")?;
    let authority = rest.split(['/', '?']).next()?;
    if !scheme.eq_ignore_ascii_case("https") || authority.is_empty() || authority.contains('@') {
        return None;
    }
    // Check the raw spelling before URL parsing can normalize it. Any other
    // '%' (including a second placeholder) must begin a valid hex escape.
    let (before, after) = raw.split_once("%s")?;
    if !escapes(before) || !escapes(after) {
        return None;
    }
    let url = Url::parse(raw).ok()?;
    if url.scheme() != "https"
        || !url.has_host()
        || !url.username().is_empty()
        || url.password().is_some()
    {
        return None;
    }
    let slot = url
        .query()?
        .split('&')
        .find(|pair| matches!(pair.split_once('='), Some((_, "%s"))))?;
    let (key, _) = form_urlencoded::parse(slot.as_bytes()).next()?;
    if key.trim().is_empty()
        || key.contains(char::is_control)
        || url.query_pairs().filter(|(name, _)| name == &key).count() != 1
    {
        return None;
    }
    Some(url)
}

fn validate(sites: &[Site]) -> Result<(), &'static str> {
    if sites.len() > MAX_SITES {
        return Err(COUNT);
    }
    for (i, site) in sites.iter().enumerate() {
        if !keyword(&site.keyword) || sites[..i].iter().any(|s| s.keyword == site.keyword) {
            return Err(KEYWORD);
        }
        template(&site.template).ok_or(TEMPLATE)?;
    }
    if serde_json::to_vec(sites).map_err(|_| SIZE)?.len() > MAX_LIST {
        return Err(SIZE);
    }
    Ok(())
}

/// Isolate damage in this optional setting from bookmarks and history.
/// Never guess which of two conflicting destinations a keyword meant.
pub(crate) fn load<'de, D: Deserializer<'de>>(input: D) -> Result<Vec<Site>, D::Error> {
    let Value::Array(rows) = Value::deserialize(input)? else {
        return Ok(Vec::new());
    };
    let mut counts = HashMap::new();
    for row in &rows {
        if let Some(key) = row["keyword"].as_str().filter(|key| keyword(key)) {
            *counts.entry(key).or_insert(0usize) += 1;
        }
    }
    let mut sites = Vec::new();
    let mut bytes = 2; // Brackets around the compact JSON list.
    for row in &rows {
        let Ok(site) = Site::deserialize(row) else {
            continue;
        };
        if counts.get(site.keyword.as_str()) != Some(&1) || template(&site.template).is_none() {
            continue;
        }
        let Ok(encoded) = serde_json::to_vec(&site) else {
            continue;
        };
        let next = bytes + usize::from(!sites.is_empty()) + encoded.len();
        if next <= MAX_LIST {
            sites.push(site);
            bytes = next;
            if sites.len() == MAX_SITES {
                break;
            }
        }
    }
    Ok(sites)
}

pub(crate) fn load_default<'de, D: Deserializer<'de>>(input: D) -> Result<Option<Site>, D::Error> {
    let row = Value::deserialize(input)?;
    Ok(Site::deserialize(&row)
        .ok()
        .filter(|site| validate(std::slice::from_ref(site)).is_ok()))
}

pub(crate) fn replacement(current: &[Site], message: &Value) -> Result<Vec<Site>, &'static str> {
    if message["cmd"] != "saveSiteSearch"
        || message.as_object().is_none_or(|m| m.len() != 3)
        || Vec::<Site>::deserialize(&message["previous"]).map_err(|_| STALE)? != current
    {
        return Err(STALE);
    }
    let sites = Vec::<Site>::deserialize(&message["sites"]).map_err(|_| TEMPLATE)?;
    validate(&sites)?;
    Ok(sites)
}

pub fn resolve(sites: &[Site], message: &Value) -> Option<String> {
    if message["cmd"] != "siteSearch" || !message["other"].is_boolean() {
        return None;
    }
    resolve_saved(
        sites,
        message["keyword"].as_str()?,
        message["template"].as_str()?,
        message["query"].as_str()?,
    )
}

pub(crate) fn confirmed<'a>(sites: &'a [Site], key: &str, raw: &str) -> Option<&'a Site> {
    validate(sites).ok()?;
    sites.iter().find(|s| s.keyword == key && s.template == raw)
}

pub(crate) fn resolve_saved(sites: &[Site], key: &str, raw: &str, query: &str) -> Option<String> {
    if query.len() > MAX_QUERY || query.trim().is_empty() || query.contains(char::is_control) {
        return None;
    }
    let saved = confirmed(sites, key, raw)?;
    let mut url = template(&saved.template)?;
    let encoded: String = form_urlencoded::byte_serialize(query.as_bytes()).collect();
    // Set only the query. Keep fixed parameters, flags, ordering and escapes.
    let terms = url.query()?.replacen("%s", &encoded, 1);
    url.set_query(Some(&terms));
    Some(url.into())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn site(keyword: &str) -> Site {
        Site {
            keyword: keyword.into(),
            template: "https://news.invalid/search?q=%s".into(),
        }
    }

    fn search(site: &Site, query: &str) -> Value {
        json!({"cmd":"siteSearch","keyword":site.keyword,"template":site.template,
            "query":query,"other":false,"url":"https://ignored.invalid/"})
    }

    #[test]
    fn terms_are_one_value_even_for_unicode_and_parameter_delimiters() {
        let entry = Site {
            keyword: "lib-1".into(),
            template: "https://bücher.invalid:8443/検索?flag&lang=fr%20CA&項=%s&keep=%25s&lang=de"
                .into(),
        };
        let text = "C++ &lang=evil#frag%20/?@例 + 🦀";
        let result = resolve(std::slice::from_ref(&entry), &search(&entry, text)).unwrap();
        let url = Url::parse(&result).unwrap();
        assert_eq!(url.host_str(), Some("xn--bcher-kva.invalid"));
        assert_eq!(url.port(), Some(8443));
        assert_eq!(url.path(), "/%E6%A4%9C%E7%B4%A2");
        assert_eq!(url.fragment(), None);
        let query = url.query().unwrap();
        assert!(query.starts_with("flag&lang=fr%20CA&%E9%A0%85=C%2B%2B"));
        assert!(query.ends_with("&keep=%25s&lang=de"));
        assert_eq!(url.query_pairs().count(), 5);
        let (key, value) = url.query_pairs().nth(2).unwrap();
        assert_eq!(key, "項");
        assert_eq!(value, text);
    }

    #[test]
    fn unsafe_or_ambiguous_templates_cannot_be_saved_or_used() {
        for raw in [
            "http://host.invalid/?q=%s",
            "javascript:alert(1)?q=%s",
            "https:///host.invalid?q=%s",
            "https://u:p@host.invalid?q=%s",
            "https://@host.invalid?q=%s",
            "https://host.invalid\\@evil.invalid/?q=%s",
            "https://host.invalid/\n?q=%s",
            "https://host.invalid/a b?q=%s",
            "https://host.invalid/?q=%s#",
            "https://host.invalid/?q=ok#q=%s",
            "https://%s.invalid/?q=ok",
            "https://host.invalid/%s?q=ok",
            "https://host.invalid/?%s=test",
            "https://host.invalid/?q=%25s",
            "https://host.invalid/?q=%s&a=%s",
            "https://host.invalid/?q=foo%s",
            "https://host.invalid/?q=%sfoo",
            "https://host.invalid/?=%s",
            "https://host.invalid/?%20=%s",
            "https://host.invalid/?q=%s&%71=other",
            "https://host.invalid/?q=x=%s",
            "https://host.invalid/a%?q=%s",
            "https://host.invalid/?q=%s&x=%aG",
        ] {
            let item = Site {
                template: raw.into(),
                ..site("q")
            };
            let entries = std::slice::from_ref(&item);
            assert_eq!(validate(entries), Err(TEMPLATE), "{raw}");
            assert!(load_default(&json!(item)).unwrap().is_none(), "{raw}");
            assert!(resolve(entries, &search(&item, "ok")).is_none(), "{raw}");
        }
    }

    #[test]
    fn keywords_are_unique_bounded_and_never_shadow_local_commands() {
        for bad in [
            "",
            "A",
            "1a",
            "_a",
            "-a",
            "a.b",
            "aé",
            "a b",
            "a\n",
            "a123456789012345678901234",
            "tabs",
            "bookmarks",
            "history",
            "reading",
        ] {
            assert_eq!(validate(&[site(bad)]), Err(KEYWORD), "{bad:?}");
        }
        assert!(validate(&[site("x"), site("a123456789012345678901-_")]).is_ok());
        assert_eq!(validate(&[site("x"), site("x")]), Err(KEYWORD));
        let sites: Vec<_> = (0..33).map(|i| site(&format!("s{i}"))).collect();
        assert!(validate(&sites[..32]).is_ok());
        assert_eq!(validate(&sites), Err(COUNT));
        assert_eq!(load(&json!(sites)).unwrap(), sites[..32]);
    }

    #[test]
    fn utf8_limits_apply_to_templates_lists_and_queries() {
        let mut a = site("a");
        let head = "https://news.invalid/?q=%s&lang=";
        a.template = format!("{head}{}", "é".repeat((MAX_TEMPLATE - head.len()) / 2));
        while a.template.len() < MAX_TEMPLATE {
            a.template.push('x');
        }
        assert!(validate(&[a.clone()]).is_ok());
        let mut b = Site {
            keyword: "b".into(),
            ..a.clone()
        };
        assert_eq!(validate(&[a.clone(), b.clone()]), Err(SIZE));
        assert_eq!(
            load(&json!([a, b, site("c")])).unwrap(),
            [a.clone(), site("c")]
        );
        b.template.push('x');
        assert_eq!(validate(&[b]), Err(TEMPLATE));
        let text = "é".repeat(MAX_QUERY / 2);
        assert!(resolve(std::slice::from_ref(&a), &search(&a, &text)).is_some());
        assert!(resolve(std::slice::from_ref(&a), &search(&a, &(text + "x"))).is_none());
    }

    #[test]
    fn stale_requests_and_untrusted_destinations_are_rejected() {
        let entries = [site("books"), site("news")];
        let request = search(&entries[0], "Rust");
        assert_eq!(
            resolve(&entries, &request).as_deref(),
            Some("https://news.invalid/search?q=Rust")
        );
        for (field, bad) in [
            ("cmd", json!("go")),
            ("keyword", json!("Books")),
            ("other", json!("false")),
            ("template", json!("https://attacker.invalid/search?q=%s")),
            ("query", json!(null)),
            ("query", json!("  ")),
            ("query", json!("a\nb")),
        ] {
            let mut stale = request.clone();
            stale[field] = bad;
            assert!(resolve(&entries, &stale).is_none());
        }
        assert!(resolve(&[], &request).is_none());
        assert!(resolve(&[site("books"), site("books")], &request).is_none());
        let mut save =
            json!({"cmd":"saveSiteSearch", "previous":[entries[1],entries[0]], "sites":[]});
        assert_eq!(replacement(&entries, &save), Err(STALE));
        save["previous"] = json!(entries);
        assert_eq!(replacement(&entries, &save), Ok(vec![]));
        save["previous"][1]["extra"] = json!(true);
        assert_eq!(replacement(&entries, &save), Err(STALE));
    }
}
