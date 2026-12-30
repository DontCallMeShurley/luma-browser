type Outcome<T> = Result<T, Box<dyn std::error::Error>>;
use std::{
    io::{Read, Write},
    net::TcpListener,
};
pub fn server() -> Outcome<String> {
    let socket = TcpListener::bind("127.0.0.1:0")?;
    let address = format!("http://{}/", socket.local_addr()?);
    std::thread::spawn(move || {
        for mut c in socket.incoming().flatten().take(24) {
            let mut buf = [0u8; 4096];
            let _ = c.set_read_timeout(Some(std::time::Duration::from_secs(3)));
            let n = c.read(&mut buf).unwrap_or(0);
            let second = buf[..n].starts_with(b"GET /second");
            let page = if second { "Second" } else { "First" };
            let body=format!("<!doctype html><title>Luma {page}</title><h1>{page}</h1><a href='/second'>Next</a>");
            let _=write!(c,"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{body}",body.len());
        }
    });
    Ok(address)
}
