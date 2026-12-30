/// The build script inlines the styles, script and icons for the target OS.
pub fn interface_html() -> &'static str {
    // Give the embedded bytes a single address across code generation units.
    // A string literal can otherwise be emitted again for every caller.
    const N: usize = include_bytes!(concat!(env!("OUT_DIR"), "/shell.html")).len();
    static DOCUMENT: [u8; N] = *include_bytes!(concat!(env!("OUT_DIR"), "/shell.html"));
    const HTML: &str = match std::str::from_utf8(&DOCUMENT) {
        Ok(text) => text,
        Err(_) => panic!("Embedded shell must be UTF-8"),
    };
    HTML
}

/// Windows sends the static script separately so WebView2 only navigates
/// the small markup and CSS. Both pieces come from the same embedded file.
#[cfg(any(windows, test))]
pub fn split_interface(html: &str) -> (String, String) {
    let (head, script) = html.split_once("<script>").expect("Embedded script start");
    let (script, tail) = script
        .rsplit_once("</script>")
        .expect("Embedded script end");
    let markup = format!("{head}{tail}").replace("script-src 'unsafe-inline'", "script-src 'none'");
    (markup, format!("{script}\ntrue;"))
}

/// Keep a single embedded shell. Only native smoke runs assemble a larger
/// script, with the message handler and its state ready before send("ready").
pub fn smoke_html() -> String {
    let (head, rest) = interface_html()
        .split_once("/*SMOKE_MESSAGES*/")
        .expect("Missing smoke message insertion point");
    let (middle, tail) = rest
        .split_once("/*SMOKE_DRIVER*/")
        .expect("Missing smoke driver insertion point");
    [
        head,
        "receiveCheck(m);",
        middle,
        include_str!("../ui/check.js"),
        tail,
    ]
    .concat()
}

/// History can change without a new bookmark snapshot. A batch removal
/// refers to the exact visible snapshot by revision and ordered row indices.
#[derive(Default)]
pub struct HistoryRevision(std::cell::Cell<u64>);

impl HistoryRevision {
    pub fn next(&self) -> u64 {
        let n = self.0.get() + 1;
        self.0.set(n);
        n
    }

    pub fn current(&self) -> u64 {
        self.0.get()
    }

    pub fn snapshot<'a>(&self, history: &'a [crate::library::Link]) -> LibraryUpdate<'a> {
        LibraryUpdate::HistoryUpdated {
            history_revision: self.current(),
            history,
        }
    }

    pub fn push<'a>(&self, visit: &'a crate::library::Link) -> LibraryUpdate<'a> {
        LibraryUpdate::HistoryPush {
            history_revision: self.next(),
            visit,
        }
    }
}

/// Borrow large collections for both native hosts. The revision identifies
/// the exact bookmark snapshot used to build a folder confirmation.
#[derive(serde::Serialize)]
#[serde(tag = "kind", rename_all = "camelCase")]
pub enum LibraryUpdate<'a> {
    Library {
        revision: u64,
        #[serde(rename = "historyRevision")]
        history_revision: u64,
        data: &'a crate::library::Library,
    },
    ReadingResult {
        revision: u64,
        entries: &'a [crate::reading::Entry],
        ok: bool,
        backup: bool,
    },
    HistoryPush {
        #[serde(rename = "historyRevision")]
        history_revision: u64,
        visit: &'a crate::library::Link,
    },
    HistoryUpdated {
        #[serde(rename = "historyRevision")]
        history_revision: u64,
        history: &'a [crate::library::Link],
    },
}

// A reading-list edit never changes bookmarks, history or preferences.
pub fn reading_saved<'a>(
    revision: &std::cell::Cell<u64>,
    entries: &'a [crate::reading::Entry],
    backup: bool,
) -> LibraryUpdate<'a> {
    let next = revision.get() + 1;
    revision.set(next);
    LibraryUpdate::ReadingResult {
        revision: next,
        entries,
        ok: true,
        backup,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::library::{Library, Link};
    use base64::{engine::general_purpose::STANDARD, Engine};
    use serde_json::json;

    #[test]
    fn embedded_interface_matches_the_original_template() {
        fn mark(mime: &str, bytes: &[u8]) -> String {
            format!("data:image/{mime};base64,{}", STANDARD.encode(bytes))
        }
        let images = json!({
            "app": mark("svg+xml", include_bytes!("../ui/marks/app.svg")),
            "g": mark("png", include_bytes!("../ui/marks/g.png")),
            "google": mark("png", include_bytes!("../ui/marks/google.png")),
            "yt": mark("png", include_bytes!("../ui/marks/yt.png")),
            "chatgpt": mark("svg+xml", include_bytes!("../ui/marks/chatgpt.svg")),
            "github": mark("png", include_bytes!("../ui/marks/github.png")),
            "maps": mark("png", include_bytes!("../ui/marks/maps.png")),
            "vk": mark("png", include_bytes!("../ui/marks/vk.png")),
            "wiki": mark("x-icon", include_bytes!("../ui/marks/wiki.ico"))
        });
        let expected = include_str!("../ui/shell.html")
            .replace("/*STYLE*/", include_str!("../ui/style.css"))
            .replace("/*SCRIPT*/", include_str!("../ui/app.js"))
            .replace("LUMA_BUILD_VERSION", env!("CARGO_PKG_VERSION"))
            .replace("LUMA_TARGET_OS", std::env::consts::OS)
            .replace("LUMA_BUILTIN_MARKS", &images.to_string());
        let html = interface_html();
        assert!(
            html == expected,
            "Generated shell differs from source bytes"
        );
        assert!(!html.contains('\0'), "WebKit expects a C string");
    }

    #[test]
    fn windows_bootstrap_keeps_the_script_out_of_the_navigation() {
        for html in [interface_html(), smoke_html().as_str()] {
            let (markup, script) = split_interface(html);
            assert!(markup.contains("script-src 'none'"));
            assert!(!markup.contains("<script") && !markup.contains("data:image/"));
            assert!(markup.contains("id=\"tabs\"") && markup.contains("id=\"address\""));
            assert!(!script.contains('\0') && script.ends_with("\ntrue;"));
            assert_eq!(script.matches("send(\"ready\");").count(), 1);
            let body = html
                .split_once("<script>")
                .unwrap()
                .1
                .split_once("</script>")
                .unwrap()
                .0;
            assert_eq!(script.strip_suffix("\ntrue;").unwrap(), body);
            assert!(markup.len() * 4 < html.len());
        }
    }

    #[test]
    fn only_the_smoke_shell_loads_the_native_checks() {
        let ordinary = interface_html();
        let smoke = smoke_html();
        let driver = include_str!("../ui/check.js");
        assert!(!driver.to_ascii_lowercase().contains("</script"));
        assert!(!smoke.contains('\0'));
        assert!(!smoke.contains("/*SMOKE_"));
        for marker in [
            "receiveCheck(m);",
            "function checkLargeLibrary()",
            "async function checkDesktop(url)",
            "async function check(url, online)",
            r#"m.kind === "desktopTest""#,
            r#"m.kind === "check""#,
        ] {
            assert!(!ordinary.contains(marker), "Leaked smoke code: {marker}");
            assert_eq!(smoke.matches(marker).count(), 1, "Smoke code: {marker}");
        }
        let (before, after) = smoke.split_once(driver).expect("Unmodified smoke driver");
        assert!(before.contains("receiveCheck(m);"));
        assert!(after.contains("bridge?.addEventListener"));
        assert!(after.contains(r#"send("ready");"#));
        for marker in ["benchmarkShellReady", "visitReady"] {
            assert!(ordinary.contains(marker) && smoke.contains(marker));
        }
        assert!(!ordinary.contains("benchmarkMemory") && !smoke.contains("benchmarkMemory"));
    }

    #[test]
    fn library_revision_is_separate_from_history_only_updates() {
        let db = Library {
            history: vec![Link::new("History", "https://example.org/")],
            stars: vec![Link::new("Star", "https://example.com/")],
            ..Default::default()
        };
        let history = HistoryRevision::default();
        let snapshot = LibraryUpdate::Library {
            revision: 42,
            history_revision: history.next(),
            data: &db,
        };
        let visit = history.push(&db.history[0]);
        assert_eq!(
            serde_json::to_value(snapshot).unwrap(),
            json!({"kind":"library","revision":42,"historyRevision":1,"data":db})
        );
        assert_eq!(
            serde_json::to_value(visit).unwrap(),
            json!({"kind":"historyPush","historyRevision":2,"visit":db.history[0]})
        );
        assert_eq!(
            serde_json::to_value(history.snapshot(&db.history)).unwrap(),
            json!({"kind":"historyUpdated","historyRevision":2,"history":db.history})
        );
    }
}
