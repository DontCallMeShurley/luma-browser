use serde_json::json;

const SHELL: &str = include_str!("../ui/shell.html");
const STYLE: &str = include_str!("../ui/style.css");
const SCRIPT: &str = include_str!("../ui/app.js");

pub fn interface_html() -> String {
    use base64::{engine::general_purpose::STANDARD, Engine};
    macro_rules! mark {
        ($mime:literal,$file:literal) => {
            format!(
                concat!("data:image/", $mime, ";base64,{}"),
                STANDARD.encode(include_bytes!(concat!("../ui/marks/", $file)))
            )
        };
    }
    let images = json!({
        "app":mark!("svg+xml","app.svg"),
        "g":mark!("png","g.png"),
        "google":mark!("png","google.png"),
        "yt":mark!("png","yt.png"),
        "chatgpt":mark!("svg+xml","chatgpt.svg"),
        "github":mark!("png","github.png"),
        "maps":mark!("png","maps.png"),
        "vk":mark!("png","vk.png"),
        "wiki":mark!("x-icon","wiki.ico")
    });
    SHELL
        .replace("/*STYLE*/", STYLE)
        .replace("/*SCRIPT*/", SCRIPT)
        .replace("LUMA_BUILD_VERSION", env!("CARGO_PKG_VERSION"))
        .replace("LUMA_TARGET_OS", std::env::consts::OS)
        .replace("LUMA_BUILTIN_MARKS", &images.to_string())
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
