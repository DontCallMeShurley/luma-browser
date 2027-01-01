use base64::{Engine, engine::general_purpose::STANDARD};
use std::{env, fs, path::PathBuf};

fn main() {
    if env::var("CARGO_CFG_TARGET_ENV").as_deref() == Ok("msvc") {
        println!("cargo:rustc-link-arg=/STACK:16777216");
    }
    let read = |name: &str| {
        println!("cargo:rerun-if-changed={name}");
        fs::read_to_string(name).expect("read Luma interface source")
    };
    // The browser controls are a separate, packaged document. No live site
    // receives these scripts. Share Luma's markup, icons and styles.
    let markup = read("../ui/shell.html");
    let (head, _) = markup.split_once("</header>").expect("Luma toolbar");
    let app = read("../ui/app.js");
    let start = app.find("const ico = {").expect("Luma icons");
    let end = app[start..].find("const esc = ").expect("Luma icon helper") + start;
    let styles = read("../ui/style.css") + "\n" + &read("src/toolbar.css");
    let address_bar = head
        .replace(
            "<html lang=\"en\">",
            "<html lang=\"en\" data-theme=\"dark\">",
        )
        .replace("/*STYLE*/", &styles)
        .replace("Local Luma profile", "Servo preview");
    let icon = STANDARD.encode(read("../ui/marks/app.svg"));
    let adapter = read("src/toolbar.js").replace("LUMA_MARK", &icon);
    let html = format!(
        "{address_bar}</header><script>\n{}\n{adapter}\n</script></body></html>",
        app[start..end].replace("stroke=\"currentColor\"", "stroke=\"#d6dbe4\"")
    );
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    fs::write(out.join("toolbar.html"), html).expect("write Luma toolbar");
}
