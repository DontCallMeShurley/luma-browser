//! Make the reviewed page address scannable without sending it to a service.
use qrcode::{Color, QrCode};
use serde_json::{json, Value};
use url::Url;

fn share_address(raw: &str) -> Option<String> {
    if raw.len() > 8192 || raw.contains('\\') || raw.contains(char::is_control) {
        return None;
    }
    let (_, tail) = raw.split_once("://")?;
    let authority = tail.split(['/', '?', '#']).next()?;
    if authority.is_empty() || authority.contains('@') {
        return None;
    }
    let mut address = Url::parse(raw).ok()?;
    if !matches!(address.scheme(), "http" | "https")
        || !address.has_host()
        || !address.username().is_empty()
        || address.password().is_some()
    {
        return None;
    }
    address.set_query(None);
    address.set_fragment(None);
    (address.as_str().len() <= 512).then(|| address.into())
}

pub fn reply(message: &Value, active: u64, page: Option<&str>) -> Option<Value> {
    let request = message["request"].as_u64()?;
    let id = message["id"].as_u64()?;
    if id == 0 || !(1..(1 << 53)).contains(&request) {
        return None;
    }
    // Encode only the host's current page. Never accept a replacement text
    // from the caller, or return the original URL in an error message.
    let code = page
        .filter(|raw| id == active && message["url"].as_str() == Some(*raw))
        .and_then(share_address)
        .and_then(|address| {
            let matrix = QrCode::new(address.as_bytes()).ok()?;
            let size = matrix.width();
            let bits: String = matrix
                .into_colors()
                .into_iter()
                .map(|color| if color == Color::Dark { '1' } else { '0' })
                .collect();
            Some(json!({"kind":"pageQr","id":id,"request":request,
                "address":address,"size":size,"bits":bits}))
        });
    Some(code.unwrap_or_else(
        || json!({"kind":"pageQr","id":id,"request":request,"error":"unavailable"}),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn cleans_only_the_query_and_fragment_and_limits_the_encoded_size() {
        assert_eq!(
            share_address("https://Example.org:443/a%3Fb%23c/part?q=1#token").as_deref(),
            Some("https://example.org/a%3Fb%23c/part")
        );
        assert_eq!(
            share_address("http://example.org:8080?query#hash").as_deref(),
            Some("http://example.org:8080/")
        );
        for bad in [
            "file:///test",
            "about:blank",
            "https://a@host.test/path",
            "https://@host.test/",
            "https:///host.test/",
            "https://a:b@host.test",
            "https://site.test/path\n",
            "https://a.test\\b",
            "data:text/plain,x",
        ] {
            assert!(share_address(bad).is_none());
        }
        let address = format!("https://a.test/{}", "b".repeat(497));
        assert_eq!(address.len(), 512);
        assert_eq!(share_address(&address).as_deref(), Some(address.as_str()));
        assert_eq!(share_address(&(address + "x")), None);
    }

    #[test]
    fn matrix_matches_the_clean_url_and_errors_never_echo_the_page() {
        let raw = "https://example.org/guide?q=sample#fragment";
        let address = "https://example.org/guide";
        let mut req = json!({"cmd":"pageQr","request":4,"id":3,"url":raw,"address":"other"});
        let response = reply(&req, 3, Some(raw)).unwrap();
        assert_eq!(response["address"], address);
        let matrix = QrCode::new(address).unwrap();
        let size = matrix.width();
        assert_eq!(response["size"], size);
        let bits = response["bits"].as_str().unwrap().as_bytes();
        assert_eq!(bits.len(), size * size);
        for y in 0..size {
            for x in 0..size {
                assert_eq!(
                    bits[y * size + x],
                    if matrix[(x, y)] == Color::Dark {
                        b'1'
                    } else {
                        b'0'
                    }
                );
            }
        }
        for (active, page) in [(3, None), (2, Some(raw)), (3, Some(address))] {
            assert_eq!(
                reply(&req, active, page),
                Some(json!({"kind":"pageQr","id":3,
                "request":4,"error":"unavailable"}))
            );
        }
        for invalid in [
            json!(0),
            json!(1.7),
            json!(1u64 << 53),
            json!("1"),
            Value::Null,
        ] {
            req["request"] = invalid;
            assert_eq!(reply(&req, 3, Some(raw)), None);
        }
    }
}
