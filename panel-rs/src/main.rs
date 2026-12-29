//! `panel`: serves the page on 127.0.0.1 until it is interrupted, or changes the list of projects.
use std::io::{self, Write};
use std::process::ExitCode;

use smff_panel::arguments::{Arguments, HELP, USAGE, Work, arguments};
use smff_panel::catalogue::home_of;
use smff_panel::files::real;
use smff_panel::list;
use smff_panel::server::Server;
use smff_panel::text::{from_os, path};
use smff_panel::trouble::Found;

/// Prints a line. A name that is no text is printed with the bytes that it has.
fn say(line: &str) -> io::Result<()> {
    let mut out = io::stdout().lock();
    out.write_all(path(line).as_os_str().as_encoded_bytes())?;
    out.write_all(b"\n")?;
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
    let own = std::env::current_exe().map(|own| real(&from_os(own.as_os_str()))).unwrap_or_default();
    let home = said.home.clone().or_else(|| home_of(&own)).or_else(|| home_of(&format!("{}/.", real(&said.root))));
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

fn run(said: &Arguments) -> Found<ExitCode> {
    match &said.work {
        Work::Help => Ok(say(USAGE).and_then(|()| say(HELP))?),
        Work::Serve(port) => serve(*port, said),
        Work::Add(folders) => return Ok(list::change(&said.root, "--add", folders)?),
        Work::Remove(folders) => return Ok(list::change(&said.root, "--remove", folders)?),
        Work::Look(folder) => return smff_panel::look::command(folder, false, said.json),
        Work::Find(folder) => return smff_panel::look::command(folder, true, said.json),
    }?;
    Ok(ExitCode::SUCCESS)
}

fn main() -> ExitCode {
    let said: Vec<String> = std::env::args_os().skip(1).map(|one| from_os(&one)).collect();
    let said = match arguments(&said) {
        Ok(said) => said,
        Err(why) => {
            eprintln!("{USAGE}\npanel: error: {why}");
            return ExitCode::from(2);
        }
    };
    match run(&said) {
        Ok(code) => code,
        Err(trouble) => {
            eprintln!("[FAIL] panel: {}", trouble.said());
            ExitCode::FAILURE
        }
    }
}
