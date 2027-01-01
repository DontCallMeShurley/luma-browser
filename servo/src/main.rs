#![cfg_attr(windows, windows_subsystem = "windows")]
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
        [] => window::run(false),
        [flag] if flag == "--window-test" => window::run(true),
        [flag] if flag == "--self-test" => probe::run(None, false),
        [flag] if parse_port(flag).is_some() => probe::run(parse_port(flag), false),
        [flag, mode] if parse_port(flag).is_some() && mode == "--benchmark-memory" => {
            probe::run(parse_port(flag), true)
        }
        _ => Err("Use --self-test, --window-test or --benchmark-port=PORT".into()),
    }
}
