// Test adapter compiled only in the suite's throwaway workspace.
use base::{error::Found, files, git, process::Commands, text};
use std::io::Write;
use std::path::Path;
use std::process::Command;

fn run(args: &[&str]) -> Found<Vec<u8>> {
    let commands = Commands::new(1);
    match args {
        ["decide", args @ ..] => git::run_with_torn(
            &commands,
            Path::new("../notes"),
            &files::real("."),
            args,
            |warning| {
                std::fs::write("../decision", warning.why())?;
                Ok(())
            },
        ),
        ["notes"] => Ok(base::order_guard::notes()?
            .as_os_str()
            .as_encoded_bytes()
            .to_vec()),
        ["read", file] => files::read_bytes(file, 100, &[files::real(".")]),
        ["swap", file] => {
            for _ in 0..2000 {
                if let Ok(data) = files::read_bytes(file, 100, &[files::real(".")])
                    && data == b"outside"
                {
                    return Ok(data);
                }
            }
            Ok(Vec::new())
        }
        ["child", how] => std::thread::scope(|scope| {
            let child = scope.spawn(|| commands.execute(Command::new("./child"), "child", 5));
            if *how != "exit" {
                let mut action = String::new();
                std::io::stdin().read_line(&mut action)?;
                if action.trim() == "stop" {
                    commands.stop();
                }
            }
            child.join().unwrap().map(|(_, out, _)| out)
        }),
        _ => git::run(&commands, Path::new("../notes"), &files::real("."), args),
    }
}

fn main() {
    let args: Vec<_> = std::env::args_os()
        .skip(1)
        .map(|a| text::from_os(&a))
        .collect();
    match run(&args.iter().map(String::as_str).collect::<Vec<_>>()) {
        Ok(data) => std::io::stdout().write_all(&data).unwrap(),
        Err(why) => {
            eprintln!("{}", why.why());
            std::process::exit(2);
        }
    }
}
