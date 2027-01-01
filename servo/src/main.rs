mod engine;
mod probe;
mod window;

fn parse_port(arg: &str) -> Option<u16> {
    let port = arg.strip_prefix("--benchmark-port=")?.parse::<u16>().ok()?;
    (port >= 1024).then_some(port)
}

fn main() -> Result<(), String> {
    rustls::crypto::aws_lc_rs::default_provider()
        .install_default()
        .map_err(|_| "Cannot initialize TLS provider")?;
    let args: Vec<String> = std::env::args().skip(1).collect();
    match args.as_slice() {
        [] => window::run(),
        [flag] if flag == "--self-test" => probe::run(None),
        [flag] if parse_port(flag).is_some() => probe::run(parse_port(flag)),
        _ => Err("Use --self-test or --benchmark-port=PORT".into()),
    }
}
