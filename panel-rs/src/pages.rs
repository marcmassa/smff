//! All request paths are exact keys in the embedded table. A project's files are never served.
use std::fmt::Write;

use crate::catalogue::{Module, catalogue};
use crate::digest::sha256;
use crate::files::{TEXT, is_file, is_link, join, read_bytes, real};

pub struct Page {
    pub address: &'static str,
    pub kind: &'static str,
    pub text: &'static [u8],
}

include!(concat!(env!("OUT_DIR"), "/pages.rs"));

/// A module must be whole and match the panel code shipped with this binary.
/// Check only its own files. Missing optional modules are normal.
fn installed(home: &str, module: &Module, assets: &[Page]) -> bool {
    let folder = format!(".agents/{}/", module.name);
    if is_link(&join(home, folder.trim_end_matches('/'))) {
        eprintln!("panel: the module '{}' is left out: {folder} is a link", module.name);
        return false;
    }
    let handler = format!(".agents/lib/panel_{}.py", module.name);
    if !module.paths.contains(&handler) || assets.is_empty() {
        return false;
    }
    let roots = [home.to_owned()];
    for relative in &module.paths {
        if relative.split('/').any(|part| matches!(part, "" | "." | "..")) {
            return false;
        }
        let path = join(home, relative);
        if is_link(&path) || !is_file(&path) {
            return false;
        }
        if relative.ends_with(".py") {
            let Some((_, hash)) = SOURCES.iter().find(|(name, _)| *name == relative) else { return false };
            if !read_bytes(&path, TEXT, &roots).is_ok_and(|bytes| sha256(&bytes) == *hash) {
                eprintln!("panel: the module '{}' is left out: {relative} differs from the build", module.name);
                return false;
            }
        }
        if relative.starts_with(&folder) && !assets.iter().any(|page| Some(page.address) == relative.strip_prefix(".agents")) {
            return false;
        }
    }
    true
}

pub struct Pages {
    views: Vec<&'static str>,
    files: Vec<&'static Page>,
    index: Vec<u8>,
}

impl Pages {
    pub fn new(home: Option<&str>) -> Self {
        let mut views = Vec::new();
        let mut files: Vec<_> = PAGES.iter().collect();
        if let Some(home) = home.map(real)
            && let Ok(modules) = catalogue(&home)
        {
            for module in modules {
                let Some(&(name, assets)) = VIEWS.iter().find(|(name, _)| *name == module.name) else { continue };
                if installed(&home, &module, assets) {
                    views.push(name);
                    files.extend(assets.iter().filter(|page| module.paths.contains(&format!(".agents{}", page.address))));
                }
            }
        }
        let mut tags = String::new();
        let added = &files[PAGES.len()..];
        for kind in ["text/css", "text/javascript"] {
            for page in added.iter().filter(|page| page.kind == kind) {
                if kind == "text/css" {
                    writeln!(tags, "<link rel=\"stylesheet\" href=\"{}\">", page.address).unwrap();
                } else {
                    writeln!(tags, "<script type=\"module\" src=\"{}\"></script>", page.address).unwrap();
                }
            }
        }
        let html = PAGES.iter().find(|page| page.address == "/").unwrap().text;
        let mut index = html.to_vec();
        if let Some(at) = html.windows(7).position(|part| part == b"<script") {
            index.splice(at..at, tags.bytes());
        }
        Self { views, files, index }
    }

    pub fn has(&self, name: &str) -> bool {
        self.views.contains(&name)
    }

    pub fn get(&self, address: &str) -> Option<(&'static str, &[u8])> {
        let page = self.files.iter().find(|page| page.address == address)?;
        Some((page.kind, if address == "/" { &self.index } else { page.text }))
    }

    #[cfg(feature = "probe")]
    pub fn addresses(&self) -> impl Iterator<Item = &'static str> + '_ {
        self.files.iter().map(|page| page.address)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn core_assets_match_the_page_bytes_and_types() {
        let folder = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../.agents/panel");
        for page in PAGES {
            let name = if page.address == "/" { "index.html" } else { &page.address[1..] };
            let kind = match name.rsplit_once('.').unwrap().1 {
                "html" => "text/html",
                "css" => "text/css",
                "js" => "text/javascript",
                _ => panic!("unexpected page {name}"),
            };
            assert_eq!(page.kind, kind, "{name}");
            let original = std::fs::read(folder.join(name)).unwrap();
            if name == "text-act.js" {
                let script = std::str::from_utf8(page.text).unwrap();
                let old =
                    std::str::from_utf8(&original).unwrap().lines().find(|line| line.starts_with("  'act.why.system':")).unwrap();
                assert_eq!(script.replace(include_str!("action_reasons.js").trim_end(), old).as_bytes(), original);
            } else if name == "app.js" {
                let script = std::str::from_utf8(page.text).unwrap();
                assert!(script.contains("data?.actions_why"));
                assert!(script.contains("act.why.excluded"));
                assert_eq!(
                    script
                        .replace(include_str!("action_notice.js").trim_end(), "  renew(at('notice'), notice(view));")
                        .replace(
                            include_str!("action_excluded.js").trim_end(),
                            "    const said = await answer.json().catch(() => null);"
                        )
                        .as_bytes(),
                    original
                );
            } else {
                assert_eq!(page.text, original, "{name}");
            }
        }
        assert!(PAGES.iter().any(|page| page.address == "/act.js"));
        assert!(!PAGES.iter().any(|page| page.address == "/index.html"));
    }

    #[test]
    fn every_file_of_the_page_is_served() {
        let folder = concat!(env!("CARGO_MANIFEST_DIR"), "/../.agents/panel");
        let mut names = vec![String::from("index.html")];
        for entry in std::fs::read_dir(folder).unwrap() {
            let entry = entry.unwrap();
            let name = entry.file_name().into_string().unwrap();
            if !name.starts_with('.') && (name.ends_with(".js") || name.ends_with(".css")) && entry.file_type().unwrap().is_file()
            {
                names.push(name);
            }
        }
        names.sort();
        let mut held: Vec<_> =
            PAGES.iter().map(|page| if page.address == "/" { "index.html" } else { &page.address[1..] }).collect();
        held.sort_unstable();
        assert_eq!(names, held);
    }

    #[test]
    fn only_exact_public_addresses_are_served() {
        let pages = Pages::new(Some(concat!(env!("CARGO_MANIFEST_DIR"), "/..")));
        assert!(pages.get("/act.css").is_some());
        for path in [
            "/chart.css",
            "/measures.js",
            "/text-measures.js",
            "/index.html",
            "/measures/../panel/app.js",
            "/measures/%2e%2e/panel/app.js",
            "/measures//measures.js",
            "/orders/",
            "/create/create.py",
            "/lib/panel.py",
        ] {
            assert!(pages.get(path).is_none(), "{path}");
        }
    }
}
