use base64::{engine::general_purpose::STANDARD, Engine};
use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};

fn ui_asset(name: &str) -> Vec<u8> {
    let path = format!("ui/{name}");
    println!("cargo:rerun-if-changed={path}");
    fs::read(&path).unwrap_or_else(|err| panic!("Read {path}: {err}"))
}

fn build_shell(out: &Path, target_os: &str) {
    let mut marks = serde_json::Map::new();
    for (key, mime, file) in [
        ("app", "svg+xml", "app.svg"),
        ("g", "png", "g.png"),
        ("google", "png", "google.png"),
        ("yt", "png", "yt.png"),
        ("chatgpt", "svg+xml", "chatgpt.svg"),
        ("github", "png", "github.png"),
        ("maps", "png", "maps.png"),
        ("vk", "png", "vk.png"),
        ("wiki", "x-icon", "wiki.ico"),
    ] {
        let data = STANDARD.encode(ui_asset(&format!("marks/{file}")));
        let uri = format!("data:image/{mime};base64,{data}");
        marks.insert(key.to_owned(), uri.into());
    }
    let marks = serde_json::to_string(&marks).expect("Serialize built-in icons");
    let text = |name| String::from_utf8(ui_asset(name)).expect("UTF-8 shell source");
    let html = text("shell.html")
        .replace("/*STYLE*/", &text("style.css"))
        .replace("/*SCRIPT*/", &text("app.js"))
        .replace("LUMA_BUILD_VERSION", env!("CARGO_PKG_VERSION"))
        .replace("LUMA_TARGET_OS", target_os)
        .replace("LUMA_BUILTIN_MARKS", &marks);
    fs::write(out.join("shell.html"), html).expect("Write embedded interface");
}

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=Cargo.toml");
    // Fail once with a file and line number before a broken catalog can
    // poison the shared locale on first use.
    for path in ["locales/es.json", "locales/ru.json"] {
        println!("cargo:rerun-if-changed={path}");
        let bytes = fs::read(path).unwrap_or_else(|err| panic!("Read {path}: {err}"));
        serde_json::from_slice::<std::collections::BTreeMap<String, String>>(&bytes)
            .unwrap_or_else(|err| panic!("Invalid translation file {path}: {err}"));
    }
    let target_os = env::var("CARGO_CFG_TARGET_OS").unwrap();
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    build_shell(&out, &target_os);
    if target_os != "windows" {
        build_webkit();
        return;
    }
    println!("cargo:rerun-if-env-changed=LUMA_NOTICES_FILE");
    let notices = out.join("notices.txt");
    if let Some(path) = env::var_os("LUMA_NOTICES_FILE") {
        let path = PathBuf::from(path);
        println!("cargo:rerun-if-changed={}", path.display());
        fs::copy(path, notices).expect("Embed Windows dependency notices");
    } else {
        fs::write(notices, "").expect("Create development notice file");
    }
    let sizes = [16u32, 24, 32, 48, 64, 128, 256];
    let mut ico = vec![0, 0, 1, 0, sizes.len() as u8, 0];
    let mut data = vec![];
    for n in sizes {
        let mask = ((n + 31) / 32) * 4 * n;
        let bytes = 40 + 4 * n * n + mask;
        ico.extend([n as u8, n as u8, 0, 0, 1, 0, 32, 0]);
        ico.extend(bytes.to_le_bytes());
        ico.extend(((6 + 16 * sizes.len() + data.len()) as u32).to_le_bytes());
        for v in [40, n, n * 2, 0x00200001, 0, n * n * 4, 0, 0, 0, 0] {
            data.extend(v.to_le_bytes())
        }
        for j in (0..n).rev() {
            for i in 0..n {
                let mut px = [0.0f64; 4];
                for sy in 0..4 {
                    for sx in 0..4 {
                        let x = ((i * 4 + sx) as f64 + 0.5) / (2 * n) as f64 - 1.;
                        let y = ((j * 4 + sy) as f64 + 0.5) / (2 * n) as f64 - 1.;
                        if x * x + y * y > 0.98 * 0.98 {
                            continue;
                        }
                        let a = (x * 0.8 + y * 0.6 + 1.) * 0.5;
                        let mut rgb = [82. + 82. * a, 193. - 114. * a, 252.];
                        if (x - 0.22).hypot(y + 0.26) < 0.72 {
                            rgb = [67. + 38. * a, 73. - 31. * a, 196. + 51. * a]
                        }
                        if (x + 0.03).hypot(y + 0.03) < 0.60 && (x - 0.22).hypot(y + 0.20) > 0.54 {
                            rgb = [232., 251., 255.]
                        }
                        if ((x - 0.32).abs().sqrt() + (y + 0.32).abs().sqrt()) < 0.48 {
                            rgb = [255.; 3]
                        }
                        px[0] += rgb[2];
                        px[1] += rgb[1];
                        px[2] += rgb[0];
                        px[3] += 1.;
                    }
                }
                for v in &px[..3] {
                    data.push((v / px[3].max(1.)) as u8)
                }
                data.push((px[3] * 255. / 16.) as u8)
            }
        }
        data.resize(data.len() + mask as usize, 0);
    }
    ico.extend(data);
    fs::write(out.join("luma.ico"), ico).unwrap();
    let version = env!("CARGO_PKG_VERSION");
    let numbers = concat!(
        env!("CARGO_PKG_VERSION_MAJOR"),
        ",",
        env!("CARGO_PKG_VERSION_MINOR"),
        ",",
        env!("CARGO_PKG_VERSION_PATCH"),
        ",0"
    );
    fs::write(
        out.join("app.rc"),
        format!(
            r#"
1 ICON "luma.ico"
1 VERSIONINFO
FILEVERSION {numbers}
PRODUCTVERSION {numbers}
FILETYPE 1
BEGIN
 BLOCK "StringFileInfo"
 BEGIN
 BLOCK "040904b0"
 BEGIN
 VALUE "FileDescription", "Luma Browser\0"
 VALUE "InternalName", "luma\0"
 VALUE "ProductName", "Luma\0"
 VALUE "OriginalFilename", "Luma.exe\0"
 VALUE "FileVersion", "{version}\0"
 VALUE "ProductVersion", "{version}\0"
 END
 END
 BLOCK "VarFileInfo"
 BEGIN
 VALUE "Translation", 0x409, 1200
 END
END
"#
        ),
    )
    .unwrap();
    let status = Command::new("rc.exe")
        .current_dir(&out)
        .args(["/nologo", "/fo", "app.res", "app.rc"])
        .status();
    if status.is_ok_and(|s| s.success()) {
        println!("cargo:rustc-link-arg={}", out.join("app.res").display());
    }
}

fn build_webkit() {
    let mac = env::var("CARGO_CFG_TARGET_OS").unwrap() == "macos";
    let source = if mac {
        "native/macos.m"
    } else {
        "native/linux.c"
    };
    println!("cargo:rerun-if-changed={source}");
    println!("cargo:rerun-if-changed=native/luma.h");
    let obj = PathBuf::from(env::var("OUT_DIR").unwrap()).join("webkit.o");
    let mut cc = Command::new("cc");
    cc.args(["-O2", "-c", source, "-o"]).arg(&obj);
    println!("cargo:rustc-link-arg={}", obj.display());
    if mac {
        println!("cargo:rerun-if-env-changed=MACOSX_DEPLOYMENT_TARGET");
        let arch = match env::var("CARGO_CFG_TARGET_ARCH").unwrap().as_str() {
            "aarch64" => "arm64",
            "x86_64" => "x86_64",
            other => panic!("Unsupported macOS architecture: {other}"),
        };
        cc.args(["-arch", arch, "-fobjc-arc", "-fblocks"]);
        for name in [
            "Cocoa",
            "WebKit",
            "QuartzCore",
            "CoreGraphics",
            "UniformTypeIdentifiers",
        ] {
            println!("cargo:rustc-link-lib=framework={name}");
        }
        println!("cargo:rustc-link-lib=objc");
    } else {
        for flag in ["--cflags", "--libs"] {
            let result = Command::new("pkg-config")
                .args([flag, "gtk+-3.0", "webkit2gtk-4.1"])
                .output()
                .expect("Install pkg-config");
            assert!(
                result.status.success(),
                "Install libgtk-3-dev and libwebkit2gtk-4.1-dev"
            );
            let options = String::from_utf8(result.stdout).unwrap();
            if flag == "--cflags" {
                cc.args(options.split_whitespace());
            } else {
                for arg in options.split_whitespace() {
                    println!("cargo:rustc-link-arg={arg}");
                }
            }
        }
    }
    assert!(
        cc.status().expect("Run C compiler").success(),
        "Native WebKit adapter failed to compile"
    );
}
