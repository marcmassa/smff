//! Embed the page at build time. Directory watches also pick up additions and removals.
use std::fmt::Write;
use std::fs;
use std::path::Path;

fn files(folder: &str) -> Vec<String> {
    let path = Path::new("../../.agents").join(folder);
    println!("cargo:rerun-if-changed={}", path.display());
    if path.is_symlink() || !path.is_dir() {
        return Vec::new();
    }
    let mut files = Vec::new();
    for entry in fs::read_dir(path).unwrap() {
        let entry = entry.unwrap();
        if entry.file_type().unwrap().is_file()
            && let Ok(name) = entry.file_name().into_string()
        {
            files.push(name);
        }
    }
    files.sort();
    files
}

fn pages(folder: &str, prefix: &str) -> String {
    let mut out = String::from("&[\n");
    let names = files(folder);
    if prefix.is_empty() {
        assert!(names.iter().any(|name| name == "index.html"), "missing panel/index.html");
    }
    for name in names {
        if name.starts_with('.') || name.contains(['"', '<', '>', '&']) {
            continue;
        }
        let (address, kind) = match name.as_str() {
            "index.html" if prefix.is_empty() => ("/".into(), "text/html"),
            _ if name.ends_with(".js") => (format!("{prefix}/{name}"), "text/javascript"),
            _ if name.ends_with(".css") => (format!("{prefix}/{name}"), "text/css"),
            _ => continue,
        };
        let file = format!("/../../.agents/{folder}/{name}");
        let source = format!(r#"concat!(env!("CARGO_MANIFEST_DIR"), {file:?})"#);
        writeln!(out, "Page {{ address: {address:?}, kind: {kind:?}, text: include_bytes!({source}) }},").unwrap();
    }
    out.push(']');
    out
}

fn main() {
    let core = pages("panel", "");
    let mut out = format!("pub const PAGES: &[Page] = {core};\nconst VIEWS: &[(&str, &[Page])] = &[\n");
    for name in ["measures", "orders", "create", "room", "talk"] {
        let files = pages(name, &format!("/{name}"));
        writeln!(out, "({name:?}, {files}),").unwrap();
    }
    out.push_str("];\n");
    let dir = std::env::var_os("OUT_DIR").unwrap();
    fs::write(Path::new(&dir).join("pages.rs"), out).unwrap();
}
