//! E7. The catalogue names the files the project actually receives.
//! The kernel already counts a directory only when it has entries and requires every path.
use std::io::{self, Write};
use std::path::Path;

use base::error::{Found, wrong};
use base::files::plain_path;
use base::json::Value;
use base::text::quoted;
use kernel::optional::{self, Catalogue, MANIFEST, SELECTORS};
use kernel::{inventory, look};

fn required(root: &Path, name: &str, what: &str) -> Found<()> {
    let absent = optional::missing(root, name)?;
    if absent.is_empty() {
        return Ok(());
    }
    wrong(format!(
        "{what} needs the module {}, which is not installed. Use export --modules for a new project \
         or update-apply --modules for an existing one. Missing: {}",
        quoted(name),
        absent.join(", ")
    ))
}

fn selector(manifest: &Value) -> Option<&str> {
    manifest
        .get("quality_checks")?
        .list()?
        .iter()
        .filter_map(|check| check.get("command")?.list())
        .flatten()
        .filter_map(Value::text)
        .find(|word| SELECTORS.contains(word))
}

pub fn configured(root: &Path, catalogue: &Catalogue) -> Found<()> {
    let manifest = optional::manifest(root)?;
    if let Some(said) = manifest.get("modules") {
        let names = optional::current(said, catalogue);
        if names != *said {
            writeln!(io::stderr(), "[WARN] modules: team was retired. Take it out of \"modules\" in {MANIFEST}.")?;
        }
        for name in optional::valid(&names, catalogue, &format!("modules in {MANIFEST}"))? {
            required(root, &name, "modules")?;
        }
    }
    for module in &catalogue.modules {
        if !module.settings.is_empty()
            && let Some(setting) = optional::needs(root, &module.name, root)?.first()
        {
            required(root, &module.name, setting)?;
        }
    }
    if let Some(word) = selector(&manifest) {
        required(root, "pace", word)?;
    }
    Ok(())
}

pub fn for_command(root: &Path, command: &str) -> Found<Catalogue> {
    let catalogue = optional::catalogue(root)?;
    for module in &catalogue.modules {
        if let Some(bad) = module.paths.iter().find(|p| !plain_path(p.strip_suffix('/').unwrap_or(p))) {
            return wrong(format!("{}: invalid module path {}", optional::CATALOGUE, quoted(bad)));
        }
        if module.commands.iter().any(|word| word == command) {
            required(root, &module.name, command)?;
        }
    }
    Ok(catalogue)
}

/// Standalone hooks and listeners also run outside an installation. A listener catalogue
/// alone supplies event destinations, without a launcher, inventory or versioned manifest.
pub fn installed(root: &Path, command: &str) -> Found<bool> {
    for name in [inventory::INVENTORY, inventory::VERSIONS, ".agents/bootstrap.sh", ".agents/program/source"] {
        if look::entry(&root.join(name))?.is_some() {
            return Ok(true);
        }
    }
    if command != "emit" && look::entry(&root.join(optional::CATALOGUE))?.is_some() {
        return Ok(true);
    }
    let manifest = optional::manifest(root)?;
    Ok(manifest.get("version").is_some() || manifest.get("modules").is_some())
}
