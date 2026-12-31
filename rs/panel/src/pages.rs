//! All request paths are exact keys in the embedded table. A project's files are never served.
use std::fmt::Write;

use crate::catalogue::{Module, catalogue};
use crate::files::{is_file, is_link, join, real};

pub struct Page {
    pub address: &'static str,
    pub kind: &'static str,
    pub text: &'static [u8],
}

include!(concat!(env!("OUT_DIR"), "/pages.rs"));
pub const SOURCE: &[u8] = include_bytes!(concat!(env!("OUT_DIR"), "/pages.rs"));

/// Check only the module's own files. Other modules are optional.
fn installed(home: &str, module: &Module, assets: &[Page]) -> bool {
    let folder = format!(".agents/{}/", module.name);
    if is_link(&join(home, folder.trim_end_matches('/'))) {
        eprintln!("panel: the module '{}' is left out: {folder} is a link", module.name);
        return false;
    }
    if assets.is_empty() {
        return false;
    }
    for relative in &module.paths {
        if relative.split('/').any(|part| matches!(part, "" | "." | "..")) {
            return false;
        }
        let path = join(home, relative);
        if is_link(&path) || !is_file(&path) {
            return false;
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
}

#[cfg(test)]
#[path = "../tests/unit/pages.rs"]
mod tests;
