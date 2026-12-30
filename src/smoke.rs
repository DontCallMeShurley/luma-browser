use std::{
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    sync::{
        atomic::{AtomicUsize, Ordering},
        Arc,
    },
    time::Duration,
};

#[derive(Default)]
struct Probes {
    cache: AtomicUsize,
    direct: AtomicUsize,
    armed: AtomicUsize,
    redirects: AtomicUsize,
    accepted: AtomicUsize,
    posts: AtomicUsize,
    unexpected: AtomicUsize,
}

// Abort only a connection accepted by the disposable loopback smoke server.
// A graceful close without a response can be indistinguishable from a bad
// HTTP message. WebView2 needs an actual connection reset for this test.
#[cfg(windows)]
fn reset(stream: TcpStream) -> std::io::Result<()> {
    use std::os::windows::io::AsRawSocket;
    use windows::Win32::Networking::WinSock::{setsockopt, SOCKET, SOL_SOCKET, SO_LINGER};
    let socket = SOCKET(stream.as_raw_socket() as usize);
    let linger = [1u16.to_ne_bytes(), 0u16.to_ne_bytes()];
    if unsafe { setsockopt(socket, SOL_SOCKET, SO_LINGER, Some(linger.as_flattened())) } != 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(())
}

#[cfg(unix)]
fn reset(stream: TcpStream) -> std::io::Result<()> {
    use std::os::fd::AsRawFd;
    extern "C" {
        fn luma_smoke_reset(fd: i32) -> i32;
    }
    // The stream owns this accepted socket until the function returns.
    if unsafe { luma_smoke_reset(stream.as_raw_fd()) } != 0 {
        return Err(std::io::Error::last_os_error());
    }
    Ok(())
}

fn retry_probe(mut stream: TcpStream, request: &[u8], probes: &Probes) -> std::io::Result<()> {
    let body = if request.starts_with(b"GET /retry-direct HTTP/") {
        let hits = probes.direct.fetch_add(1, Ordering::SeqCst) + 1;
        if probes.armed.load(Ordering::SeqCst) == 0 {
            return reset(stream);
        }
        format!("<title>Direct {hits}</title>")
    } else if request.starts_with(b"GET /retry-arm HTTP/") {
        // The network stack may reconnect before reporting a terminal error.
        // The shell opens this separate tab only after seeing Retry.
        let baseline = probes.direct.load(Ordering::SeqCst);
        probes.armed.store(baseline, Ordering::SeqCst);
        format!("<title>Ready {baseline}</title>")
    } else if request.starts_with(b"GET /retry-redirect HTTP/") {
        return write!(
            stream,
            "HTTP/1.1 302 Found\r\nLocation: /retry-target\r\n\
            Content-Length: 0\r\nConnection: close\r\n\r\n"
        );
    } else if request.starts_with(b"GET /retry-target HTTP/") {
        probes.redirects.fetch_add(1, Ordering::Relaxed);
        return reset(stream);
    } else if request.starts_with(b"GET /retry-valid-form HTTP/") {
        "<form method='post' action='/retry-accept'></form><script>document.forms[0].submit()</script>".into()
    } else if request.starts_with(b"POST /retry-accept HTTP/") {
        let accepted = probes.accepted.fetch_add(1, Ordering::SeqCst) + 1;
        format!("<title>Accepted {accepted}</title>")
    } else if request.starts_with(b"GET /retry-form HTTP/") {
        "<form method='post' action='/retry-submit'></form><script>document.forms[0].submit()</script>".into()
    } else if request.starts_with(b"POST /retry-submit HTTP/") {
        probes.posts.fetch_add(1, Ordering::Relaxed);
        return reset(stream);
    } else if request.starts_with(b"GET /retry-counts HTTP/")
        || request.starts_with(b"GET /retry-audit HTTP/")
    {
        format!(
            "<title>Requests {} {} {} {} {}</title>",
            probes.direct.load(Ordering::SeqCst),
            probes.redirects.load(Ordering::SeqCst),
            probes.accepted.load(Ordering::SeqCst),
            probes.posts.load(Ordering::SeqCst),
            probes.unexpected.load(Ordering::SeqCst)
        )
    } else {
        // A fresh GET to either POST endpoint is also a test failure.
        probes.unexpected.fetch_add(1, Ordering::SeqCst);
        return write!(
            stream,
            "HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
        );
    };
    write!(
        stream,
        "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nCache-Control: no-store\r\n\
         Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    )
}

fn respond(mut stream: TcpStream, probes: &Probes) -> std::io::Result<()> {
    stream.set_read_timeout(Some(Duration::from_millis(500)))?;
    stream.set_write_timeout(Some(Duration::from_secs(1)))?;
    let mut request = [0u8; 4096];
    let mut used = 0;
    while used < request.len() {
        let n = stream.read(&mut request[used..])?;
        if n == 0 {
            return Ok(());
        }
        used += n;
        if request[..used].windows(4).any(|s| s == b"\r\n\r\n") {
            break;
        }
    }
    if request[..used].starts_with(b"GET /retry-") || request[..used].starts_with(b"POST /retry-") {
        return retry_probe(stream, &request[..used], probes);
    }
    if request[..used].starts_with(b"GET /live-draft HTTP/") {
        let body = r#"<!doctype html><link rel="icon" href="data:,"><textarea></textarea>
<script>
const box = document.querySelector("textarea");
box.value = "Unsent test draft";
let hidden = false;
document.title = "Draft ready";
document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
        hidden = true;
        document.title = "Draft hidden";
    } else if (hidden) {
        document.title = box.value === "Unsent test draft" ? "Draft retained" : "Draft lost";
    }
});
</script>"#;
        return write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nCache-Control: no-store\r\n\
             Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
    }
    // Only a fresh subresource request can advance the title. The document
    // itself is never cached, so reloading just the HTML cannot pass the test.
    if request[..used].starts_with(b"GET /reload-probe HTTP/")
        || request[..used].starts_with(b"GET /reload-probe-warm HTTP/")
    {
        let body = "<!doctype html><link rel='icon' href='data:,'><script src='/reload-probe.js'></script>";
        return write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nCache-Control: no-store\r\n\
             Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
    }
    if request[..used].starts_with(b"GET /reload-probe.js HTTP/") {
        let hit = probes.cache.fetch_add(1, Ordering::Relaxed) + 1;
        let body = format!(
            "document.title = (location.pathname.endsWith('-warm') ? 'Luma warm ' : 'Luma cache ') + {hit};"
        );
        return write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Type: text/javascript\r\nCache-Control: public, max-age=3600\r\n\
             ETag: \"probe-{hit}\"\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
    }
    if request[..used].starts_with(b"GET /download HTTP/") {
        let body = "Luma download test\n";
        return write!(
            stream,
            "HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n\
             Content-Disposition: attachment; filename=\"luma-test.txt\"\r\n\
             Content-Length: {}\r\nConnection: close\r\n\r\n{body}",
            body.len()
        );
    }
    let second = request[..used].starts_with(b"GET /second");
    let page = if second { "Second" } else { "First" };
    let body = format!(
        "<!doctype html><title>Luma {page}</title><link rel='icon' href='data:,'>\
         <h1>{page}</h1><a href='/second'>Next</a>"
    );
    write!(
        stream,
        "HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",
        body.len()
    )
}

pub fn server() -> std::io::Result<String> {
    let socket = TcpListener::bind("127.0.0.1:0")?;
    let address = format!("http://{}/", socket.local_addr()?);
    let probes = Arc::new(Probes::default());
    // Only used in the short-lived test process. Speculative connections and
    // favicon requests must never exhaust the fixture before the final visit.
    for _ in 0..3 {
        let listener = socket.try_clone()?;
        let probes = Arc::clone(&probes);
        std::thread::spawn(move || {
            while let Ok((stream, _)) = listener.accept() {
                let _ = respond(stream, &probes);
            }
        });
    }
    Ok(address)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn reload_probe_counts_only_network_fetches_of_the_cacheable_script() {
        let origin = server().unwrap();
        let address = origin.trim_start_matches("http://").trim_end_matches('/');
        let fetch = |path: &str| {
            let mut client = TcpStream::connect(address).unwrap();
            client
                .set_read_timeout(Some(Duration::from_secs(2)))
                .unwrap();
            write!(client, "GET {path} HTTP/1.1\r\nHost: {address}\r\n\r\n").unwrap();
            let mut response = String::new();
            client.read_to_string(&mut response).unwrap();
            response
        };
        for hit in 1..=2 {
            let document = fetch("/reload-probe");
            assert!(document.contains("Cache-Control: no-store"));
            assert!(document.contains("src='/reload-probe.js'"));
            let script = fetch("/reload-probe.js");
            assert!(script.contains("Cache-Control: public, max-age=3600"));
            assert!(script.contains(&format!("+ {hit};")));
        }
    }

    #[test]
    fn fixture_handles_idle_connections_and_repeated_visits() {
        let url = server().unwrap();
        let address = url.trim_start_matches("http://").trim_end_matches('/');
        let _idle = TcpStream::connect(address).unwrap();
        for i in 0..32 {
            let mut client = TcpStream::connect(address).unwrap();
            client
                .set_read_timeout(Some(Duration::from_secs(2)))
                .unwrap();
            let second = i % 2 == 1;
            let path = if second { "/second" } else { "/" };
            write!(client, "GET {path} HTTP/1.1\r\nHost: {address}\r\n\r\n").unwrap();
            let mut response = String::new();
            client.read_to_string(&mut response).unwrap();
            assert!(response.contains(if second { "Luma Second" } else { "Luma First" }));
        }
    }
}
