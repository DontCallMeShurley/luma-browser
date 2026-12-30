/// The build script inlines the styles, script and icons for the target OS.
pub fn interface_html() -> &'static str {
    include_str!(concat!(env!("OUT_DIR"), "/shell.html"))
}

/// Borrow large collections for both native hosts. The revision identifies
/// the exact bookmark snapshot used to build a folder confirmation.
#[derive(serde::Serialize)]
#[serde(tag = "kind", rename_all = "camelCase")]
pub enum LibraryUpdate<'a> {
    Library {
        revision: u64,
        data: &'a crate::library::Library,
    },
    HistoryUpdated {
        history: &'a [crate::library::Link],
    },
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
    fn library_revision_is_separate_from_history_only_updates() {
        let db = Library {
            history: vec![Link::new("History", "https://example.org/")],
            stars: vec![Link::new("Star", "https://example.com/")],
            ..Default::default()
        };
        let snapshot = LibraryUpdate::Library {
            revision: 42,
            data: &db,
        };
        let visit = LibraryUpdate::HistoryUpdated {
            history: &db.history,
        };
        assert_eq!(
            serde_json::to_value(snapshot).unwrap(),
            json!({"kind":"library","revision":42,"data":db})
        );
        assert_eq!(
            serde_json::to_value(visit).unwrap(),
            json!({"kind":"historyUpdated","history":db.history})
        );
    }
}
