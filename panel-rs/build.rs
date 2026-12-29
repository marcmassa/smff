//! Embed the page at build time. Directory watches also pick up additions and removals.
use std::fmt::Write;
use std::fs;
use std::path::Path;

#[path = "src/digest.rs"]
pub mod digest;

fn files(folder: &str) -> Vec<String> {
    let path = Path::new("../.agents").join(folder);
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
        let source = if address == "/text-act.js" {
            let script = fs::read_to_string("../.agents/panel/text-act.js").unwrap();
            let mut lines = script.lines().filter(|line| line.starts_with("  'act.why.system':"));
            let at = lines.next().expect("review action reasons in text-act.js");
            assert!(lines.next().is_none());
            let rendered = script.replace(at, include_str!("src/action_reasons.js").trim_end());
            let dir = std::env::var_os("OUT_DIR").unwrap();
            fs::write(Path::new(&dir).join("text-act.js"), rendered).unwrap();
            r#"concat!(env!("OUT_DIR"), "/text-act.js")"#.to_string()
        } else if address == "/app.js" {
            // The Python page has no partial action reads. Add just the Rust warning.
            let script = fs::read_to_string("../.agents/panel/app.js").unwrap();
            let at = "  renew(at('notice'), notice(view));";
            assert_eq!(script.matches(at).count(), 1, "review the action warning in app.js");
            let answer = "    const said = await answer.json().catch(() => null);";
            assert_eq!(script.matches(answer).count(), 1, "review tell in app.js");
            let rendered = script
                .replace(at, include_str!("src/action_notice.js").trim_end())
                .replace(answer, include_str!("src/action_excluded.js").trim_end());
            let dir = std::env::var_os("OUT_DIR").unwrap();
            fs::write(Path::new(&dir).join("app.js"), rendered).unwrap();
            r#"concat!(env!("OUT_DIR"), "/app.js")"#.to_string()
        } else {
            let file = format!("/../.agents/{folder}/{name}");
            format!(r#"concat!(env!("CARGO_MANIFEST_DIR"), {file:?})"#)
        };
        writeln!(out, "Page {{ address: {address:?}, kind: {kind:?}, text: include_bytes!({source}) }},").unwrap();
    }
    out.push(']');
    out
}

// A search can include everything on the runtime PATH, even links from
// outside the search. Pin the tools of the trusted build alongside its helpers.
fn tool(name: &str) -> String {
    let path = std::env::var_os("PATH").unwrap_or_default();
    let file = std::env::split_paths(&path)
        .filter(|dir| dir.is_absolute())
        .find_map(|dir| {
            let entry = dir.join(name);
            let resolved = entry.canonicalize().ok().filter(|file| file.is_file())?;
            if entry != resolved {
                println!("cargo:rerun-if-changed={}", entry.display());
            }
            Some(resolved)
        })
        .unwrap_or_else(|| Path::new("/usr/bin").join(name));
    println!("cargo:rerun-if-changed={}", file.display());
    file.display().to_string()
}

fn main() {
    println!("cargo:rerun-if-env-changed=PATH");
    println!("cargo:rerun-if-changed=src/action_reasons.js");
    println!("cargo:rerun-if-changed=src/action_notice.js");
    println!("cargo:rerun-if-changed=src/action_excluded.js");
    println!("cargo:rustc-env=PANEL_PYTHON={}", tool("python3"));
    println!("cargo:rustc-env=PANEL_GIT={}", tool("git"));
    let core = pages("panel", "");
    let mut out = format!("pub const PAGES: &[Page] = {core};\nconst VIEWS: &[(&str, &[Page])] = &[\n");
    for name in ["measures", "orders", "create"] {
        let files = pages(name, &format!("/{name}"));
        writeln!(out, "({name:?}, {files}),").unwrap();
    }
    // A runtime catalogue can name a different installation. Never import its Python.
    out.push_str("];\nconst SOURCES: &[(&str, &str)] = &[\n");
    for name in files("lib").iter().filter(|name| name.ends_with(".py")) {
        let path = format!(".agents/lib/{name}");
        let bytes = fs::read(format!("../{path}")).unwrap();
        writeln!(out, "({path:?}, {:?}),", digest::sha256(&bytes)).unwrap();
    }
    out.push_str("];\n");
    let dir = std::env::var_os("OUT_DIR").unwrap();
    fs::write(Path::new(&dir).join("pages.rs"), out).unwrap();
}
