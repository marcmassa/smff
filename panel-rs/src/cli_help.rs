//! The page waits at most three seconds. A slow help continues in the background.
//! Only absolute paths outside all listed projects and their copies are eligible.
use std::collections::HashMap;
use std::env;
use std::ffi::OsString;
use std::path::PathBuf;
use std::sync::{Arc, Condvar, Mutex};
use std::time::Duration;

use crate::bridge;
use crate::files::mark_of;
use crate::json::Value;
use crate::sync::locked;
use crate::values::dict;

const CLIS: [&str; 2] = ["claude", "codex"];
type Print = Option<(PathBuf, [i64; 4])>;

fn program(name: &str, paths: &OsString, excluded: &bridge::Excluded) -> Print {
    env::split_paths(paths).find_map(|dir| {
        let path = dir.join(name);
        let real = path.canonicalize().ok()?;
        if excluded.contains(&real) {
            return None;
        }
        let info = real.metadata().ok()?;
        #[cfg(unix)]
        if std::os::unix::fs::PermissionsExt::mode(&info.permissions()) & 0o111 == 0 {
            return None;
        }
        info.is_file().then(|| (path, mark_of(&info)))
    })
}

fn empty(why: &str) -> Value {
    dict!("why" => why, "may" => Vec::<Value>::new(), "lacks" => Vec::<Value>::new())
}

#[derive(Default)]
struct Looking {
    busy: bool,
    known: HashMap<&'static str, (Print, Value)>,
}

#[derive(Default)]
pub struct Help {
    state: Mutex<Looking>,
    done: Condvar,
}

impl Help {
    fn look(&self, excluded: bridge::Excluded) {
        let paths = excluded.paths();
        for name in CLIS {
            let print = program(name, &paths, &excluded);
            if locked(&self.state).known.get(name).is_some_and(|(before, _)| before == &print) {
                continue;
            }
            let mut command = bridge::reader(include_str!("cli_help.py"), &paths);
            command.arg(name);
            if let Some((file, _)) = &print {
                command.arg(file);
            }
            let input = print.as_ref().map(|_| excluded.help_input());
            let said = match bridge::ask_with_input(command, "CLI help", 20, input) {
                Ok(value) => value,
                Err(crate::error::Trouble::Late(_)) => {
                    let mut silent = bridge::reader(include_str!("cli_help.py"), &paths);
                    silent.args([name, ""]);
                    bridge::ask(silent, "CLI requirements", 3).unwrap_or_else(|_| empty("silent"))
                }
                Err(_) => empty("silent"),
            };
            locked(&self.state).known.insert(name, (print, said));
        }
    }

    pub fn known(self: &Arc<Self>, excluded: bridge::Excluded) -> Value {
        let mut state = locked(&self.state);
        if !state.busy {
            let own = Arc::clone(self);
            state.busy = std::thread::Builder::new()
                .name("cli-help".into())
                .spawn(move || {
                    let _ = crate::sync::guarded(|| own.look(excluded));
                    locked(&own.state).busy = false;
                    own.done.notify_all();
                })
                .is_ok();
        }
        let (state, _) =
            self.done.wait_timeout_while(state, Duration::from_secs(3), |s| s.busy).unwrap_or_else(|e| e.into_inner());
        Value::Dict(
            CLIS.into_iter()
                .map(|name| {
                    let row = state.known.get(name).map(|(_, said)| said.clone()).unwrap_or_else(|| empty("reading"));
                    (name.into(), row)
                })
                .collect(),
        )
    }
}
