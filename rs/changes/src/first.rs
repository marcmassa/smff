//! What to look at first (R4): a closed list, which helps to read and is no wall.
use base::json::Value;
use kernel::safe_fs::Name;

use crate::tree::{secret, within};

/// Why, the files with these names in any folder, and the folders: one with a dot in any place, the others at the top.
const FIRST: [(&str, &[&str], &[&str]); 4] = [
    (
        "decides what is checked",
        &["check.sh", "conftest.py", ".pre-commit-config.yaml", ".gitattributes", ".gitignore"],
        &[".agents", ".github"],
    ),
    (
        "can run by itself",
        &[".gitmodules", ".mcp.json", "makefile", "package.json", "pyproject.toml", "build.rs", ".envrc", ".npmrc"],
        &[".githooks", "hooks", ".husky", ".vscode", ".claude", ".codex"],
    ),
    ("tells the agents what to do", &["agents.md", "claude.md", "gemini.md"], &[]),
    (
        "is a record that proves something",
        &["feature_list.json"],
        &["progress/proofs", "progress/work", "progress/changes", "specs"],
    ),
];

/// The words of the commands of `quality_checks`, which can be files or folders.
pub struct First(Vec<String>);

impl First {
    pub fn new(manifest: &Value) -> Self {
        let checks = manifest.get("quality_checks").and_then(Value::list).unwrap_or_default();
        let words = checks.iter().filter_map(|check| check.get("command")?.list()).flatten().filter_map(Value::text);
        let words = words.map(|word| word.trim_start_matches("./").trim_end_matches('/').to_lowercase());
        Self(words.filter(|word| !word.is_empty() && word != ".").collect())
    }

    /// Why a file is looked at first; None for the others.
    pub fn why(&self, name: &Name) -> Option<String> {
        // Where capitals are no difference, `Check.sh` is `check.sh`.
        let whole = name.as_str().to_lowercase();
        let last = whole.rsplit('/').next().unwrap_or_default();
        let nested = format!("/{whole}/");
        let inside = |folder: &&str| within(&whole, folder) || folder.starts_with('.') && nested.contains(&format!("/{folder}/"));
        let mut found: Vec<&str> = FIRST
            .iter()
            .filter(|(why, files, folders)| {
                files.contains(&last)
                    || folders.iter().any(inside)
                    || *why == FIRST[0].0 && self.0.iter().any(|word| within(&whole, word))
            })
            .map(|(why, ..)| *why)
            .collect();
        if secret(name) {
            found.push("has the name of a secret");
        }
        (!found.is_empty()).then(|| found.join(", and "))
    }
}

#[cfg(test)]
#[path = "../tests/unit/first.rs"]
mod tests;
