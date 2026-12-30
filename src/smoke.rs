use std::{
    io::{Read, Write},
    net::{TcpListener, TcpStream},
    time::Duration,
};

fn respond(mut stream: TcpStream) -> std::io::Result<()> {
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
    // Only used in the short-lived test process. Speculative connections and
    // favicon requests must never exhaust the fixture before the final visit.
    for _ in 0..3 {
        let listener = socket.try_clone()?;
        std::thread::spawn(move || {
            while let Ok((stream, _)) = listener.accept() {
                let _ = respond(stream);
            }
        });
    }
    Ok(address)
}

#[cfg(test)]
mod tests {
    use super::*;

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
