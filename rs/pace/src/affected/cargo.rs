//! Run Cargo in the execution tree, with the caller's environment. A stop
//! belongs to the gate. Cargo's own failure only widens package selection.
use std::path::Path;
use std::process::Command;
use std::sync::mpsc::{self, RecvTimeoutError};
use std::thread;
use std::time::Duration;

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::{Value, parse};
use base::process::Commands;
use checks::turns;
use kernel::look;

const LIMIT: u64 = 300;

pub(super) fn proceed() -> Found<()> {
    turns::stopped().map_or(Ok(()), |signal| Err(Trouble::Stopped(signal)))
}

fn execute(cargo: Command) -> Found<(bool, Vec<u8>, Vec<u8>)> {
    proceed()?;
    // Commands owns just this process group. Its stop kills the group before
    // reaping the leader, even if a descendant holds both pipes open.
    let commands = Commands::new(1);
    let result = thread::scope(|scope| {
        let (done, wait) = mpsc::channel::<()>();
        let group = &commands;
        scope.spawn(move || {
            while let Err(RecvTimeoutError::Timeout) = wait.recv_timeout(Duration::from_millis(10)) {
                if turns::stopped().is_some() {
                    group.stop();
                    break;
                }
            }
        });
        let result = commands.execute(cargo, "cargo metadata", LIMIT);
        drop(done);
        result
    });
    proceed()?;
    result
}

pub(super) fn metadata(root: &Path) -> Found<Value> {
    let manifest = root.join("Cargo.toml");
    // Don't let a pipe at the workspace root stall Cargo. No manifest contents
    // are interpreted here. Cargo can also find a workspace above this folder.
    let before = look::read(&manifest, LIST)?;
    let mut why = String::new();
    for offline in [true, false] {
        let mut cargo = Command::new("cargo");
        cargo.current_dir(root).args(["metadata", "--format-version", "1"]);
        if offline {
            cargo.arg("--offline");
        }
        let (ok, data, errors) = execute(cargo)?;
        if ok {
            if before != look::read(&manifest, LIST)? {
                return wrong("Cargo.toml changed during cargo metadata");
            }
            return std::str::from_utf8(&data).ok().and_then(parse).ok_or_else(|| Trouble::Other("invalid or cut JSON".into()));
        }
        // Only an ordinary unsuccessful offline exit warrants a retry.
        if let Some(line) = String::from_utf8_lossy(&errors).lines().next().filter(|s| !s.is_empty()) {
            why = format!(": {line}");
        }
    }
    wrong(format!("command failed{why}"))
}
