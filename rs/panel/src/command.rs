//! `panel`: serves the page on 127.0.0.1 until it is interrupted, or changes the list of projects.
use std::io::{self, Write};

use crate::arguments::{Arguments, HELP, USAGE, Work, arguments};
use crate::checkout;
use crate::list;
use crate::server::Server;
use crate::text::path;
use crate::trouble::Found;

/// Prints a line. A name that is no text is printed with the bytes that it has. All at once: who reads the first line can close after it.
fn say(line: &str) -> io::Result<()> {
    let mut out = io::stdout().lock();
    let line = format!("{line}\n");
    out.write_all(path(&line).as_os_str().as_encoded_bytes())?;
    out.flush()
}

/// Waits until the person or the system asks this program to end.
#[cfg(unix)]
fn interrupted() -> io::Result<()> {
    use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};
    // A second interruption may leave the current supervisor with its
    // inherited turn. The waiting rows never leave this process.
    let draining = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    let signals = [SIGINT, SIGTERM, SIGHUP];
    for signal in signals {
        signal_hook::flag::register_conditional_shutdown(signal, 0, draining.clone())?;
    }
    signal_hook::iterator::Signals::new(signals)?.forever().next();
    draining.store(true, std::sync::atomic::Ordering::SeqCst);
    Ok(())
}

#[cfg(not(unix))]
fn interrupted() -> io::Result<()> {
    let asked = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    for signal in [signal_hook::consts::SIGINT, signal_hook::consts::SIGTERM] {
        signal_hook::flag::register(signal, std::sync::Arc::clone(&asked))?;
    }
    while !asked.load(std::sync::atomic::Ordering::Relaxed) {
        std::thread::sleep(std::time::Duration::from_millis(100));
    }
    Ok(())
}

fn serve(port: Option<u16>, said: &Arguments) -> Found<()> {
    let home = said.home.clone().or_else(|| checkout::home(&said.root));
    let server = Server::new(port, &said.root, home)?;
    say(&format!(
        "panel: http://{}/#{}\nOnly this machine can open it. Interrupt it (Ctrl-C) to stop.",
        server.address, server.secret
    ))?;
    let own = std::sync::Arc::clone(&server);
    std::thread::Builder::new().name("serve".into()).spawn(move || own.serve())?;
    interrupted()?;
    server.stop();
    let _ = say("\npanel: stopped"); // the terminal can be gone
    Ok(())
}

/// `--look` and `--find`: 130 for a Ctrl-C.
fn seen(folder: &str, search: bool, json: bool) -> Found<u8> {
    use signal_hook::consts::{SIGHUP, SIGINT, SIGTERM};
    let looks = crate::itself::looks();
    for signal in [SIGHUP, SIGINT, SIGTERM] {
        signal_hook::flag::register_usize(signal, looks.workers.closing(), signal as usize)?;
    }
    looks.command(folder, search, json, &mut io::stdout(), &mut io::stderr())
}

fn listed(add: bool, folders: &[String], started: &str) -> Found<u8> {
    let runs = std::sync::Arc::new(list::order_in) as look::leave::Runs;
    look::leave::command(add, folders, started, &runs, &mut io::stdout(), &mut io::stderr())
}

fn done(said: &Arguments) -> Found<u8> {
    match &said.work {
        Work::Help => say(USAGE).and_then(|()| say(HELP))?,
        Work::Serve(port) => checkout::check().and_then(|()| serve(*port, said))?,
        Work::Add(folders) => return listed(true, folders, &said.root),
        Work::Remove(folders) => return listed(false, folders, &said.root),
        Work::Look(folder) => return seen(folder, false, said.json),
        Work::Find(folder) => return seen(folder, true, said.json),
    }
    Ok(0)
}

/// Runs `panel` with these words, and gives its exit code.
pub(crate) fn run(words: &[String]) -> u8 {
    let said = match arguments(words) {
        Ok(said) => said,
        Err(why) => {
            eprintln!("{USAGE}\npanel: error: {why}");
            return 2;
        }
    };
    checkout::begin(&said.root);
    match done(&said) {
        Ok(code) => code,
        Err(trouble) => {
            eprintln!("[FAIL] panel: {}", trouble.said());
            1
        }
    }
}
