//! The checkout of SMFF whose files the panel shows and gives to the projects: that where this program was compiled, while it is in it, or
//! that of the folder that starts it. It is decided once: a catalogue given with `--home` never gives what runs.
use std::env;
use std::sync::OnceLock;

use kernel::optional::CATALOGUE;

use crate::files::{base_name, is_file, join, real};
use crate::text::from_os;
use crate::trouble::{Found, wrong};

static START: OnceLock<String> = OnceLock::new();

/// The nearest folder with the catalogue of the framework, from a file up.
fn home_of(file: &str) -> Option<String> {
    let mut here = file;
    while !base_name(here).is_empty() {
        here = here.rsplit_once('/')?.0;
        // Below no folder a name is of the one that this program runs in.
        if !here.is_empty() && is_file(&join(here, CATALOGUE)) {
            return Some(here.into());
        }
    }
    None
}

/// The checkout of SMFF where this program was compiled, when it is still in it.
fn own() -> Option<String> {
    let program = env::current_exe().map(|own| real(&from_os(own.as_os_str()))).ok()?;
    home_of(&program).filter(|home| is_file(&join(home, "rs/smff/Cargo.toml")))
}

/// The checkout with a catalogue: that of the program, or that of the folder that starts it, which the launcher gives.
pub fn home(root: &str) -> Option<String> {
    own().or_else(|| home_of(&format!("{}/.", real(root))))
}

/// Only the first call decides.
pub fn begin(root: &str) {
    START.get_or_init(|| home(root).unwrap_or_else(|| real(root)));
}

pub fn folder() -> &'static str {
    begin(".");
    START.get().map_or("", String::as_str)
}

/// Without it the panel has nothing to give to a project, and each answer would only say that something failed.
pub fn check() -> Found<()> {
    if is_file(&join(folder(), CATALOGUE)) {
        return Ok(());
    }
    let order = "Start it with ./.agents/bootstrap.sh panel, in a project that has the module";
    wrong(format!("{} has no {CATALOGUE}: it is no copy of SMFF. {order}", folder()))
}
