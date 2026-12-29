//! Phase 4: `optional` and `spec_paths`.
use base::error::Found;
use base::json::Value;
use kernel::optional::{self, Catalogue, Module};
use kernel::spec_paths::{self, SPEC_BASES};

use crate::ask::{Ask, Give, dict};

pub fn answer(name: &str, ask: &Ask) -> Option<Found<Value>> {
    let (module, function) = name.split_once('.')?;
    match module {
        "optional" => modules(function, ask),
        "spec_paths" => places(function, ask),
        _ => return None,
    }
    .transpose()
}

fn module(one: &Module) -> Value {
    dict([
        ("name", one.name.give()),
        ("purpose", one.purpose.give()),
        ("paths", one.paths.give()),
        ("settings", one.settings.give()),
        ("commands", one.commands.give()),
        ("listeners", one.listeners.give()),
        ("needs", one.needs.give()),
    ])
}

fn modules(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let (root, framework) = (ask.root()?, ask.framework()?);
    let catalogue = || -> Found<Catalogue> { optional::catalogue(&framework) };
    Ok(Some(match function {
        "catalogue" => {
            let found = catalogue()?;
            let modules: Vec<Value> = found.modules.iter().map(module).collect();
            dict([("modules", modules.give()), ("on_by_default", found.on_by_default.give())])
        }
        "manifest" => optional::manifest(&root)?,
        "valid" => optional::valid(ask.value("names")?, &catalogue()?, ask.text("place")?)?.give(),
        "selection" => optional::selection(&root, &framework)?.give(),
        "owner" => optional::owner(ask.text("relative")?, &catalogue()?).give(),
        "missing" => optional::missing(&root, ask.text("module")?)?.give(),
        "installed" => optional::installed(&root, ask.text("module")?)?.give(),
        "gate" => optional::gate(&root, ask.text("module")?, ask.text("what")?)?.give(),
        "lacks" => optional::lacks(&root, ask.text("module")?)?.give(),
        "settings_on" => optional::settings_on(&root, ask.text("module")?, &framework)?.give(),
        "needs" => optional::needs(&root, ask.text("module")?, &framework)?.give(),
        "require_configured" => optional::require_configured(&root)?.give(),
        "require_command" => optional::require_command(&root, ask.text("command")?)?.give(),
        _ => return Ok(None),
    }))
}

fn places(function: &str, ask: &Ask) -> Found<Option<Value>> {
    let feature = || ask.value("feature");
    let base = ask.maybe_text("base").unwrap_or(spec_paths::PRIMARY_BASE);
    let bases = ask.maybe("bases").map(|_| ask.texts("bases")).transpose()?;
    let bases: Vec<&str> = bases.as_ref().map_or(SPEC_BASES.to_vec(), |bases| bases.iter().map(String::as_str).collect());
    let marker = ask.maybe_text("marker");
    Ok(Some(match function {
        "spec_dir_name" => spec_paths::spec_dir_name(feature()?)?.give(),
        "dir_names" => spec_paths::dir_names(feature()?).give(),
        "spec_dir_relative" => spec_paths::spec_dir_relative(feature()?, base)?.give(),
        "spec_dir_forms" => spec_paths::spec_dir_forms(feature()?, base)?.give(),
        "find_spec_dir" => spec_paths::find_spec_dir(&ask.root()?, feature()?, &bases, marker)?.give(),
        "resolve_spec_dir" => spec_paths::resolve_spec_dir(&ask.root()?, feature()?, &bases, marker)?.give(),
        "accepted_spec_dirs" => spec_paths::accepted_spec_dirs(feature()?, base, &spec_paths::in_tree(&ask.root()?))?.give(),
        "gate_spec_dir" => spec_paths::gate_spec_dir(feature()?, base, &spec_paths::in_tree(&ask.root()?))?.give(),
        "feature_for_dir" => spec_paths::feature_for_dir(ask.list("features")?, ask.text("folder")?).give(),
        "load_features" => spec_paths::load_features(&ask.root()?)?.give(),
        "printed" => spec_paths::printed(&ask.root()?, ask.text("asked")?)?.give(),
        _ => return Ok(None),
    }))
}
