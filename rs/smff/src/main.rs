use std::{env, process::ExitCode};

/// Each unit says whether a command is its own, so a new command changes only its unit. Today only `log` serves one, `on-agent`: the
/// others are empty crates that serve nothing, and Python has their commands.
type Serve = fn(&str, &[String]) -> Option<u8>;
const UNITS: [Serve; 19] = [
    log::serve,
    insight::serve,
    checks::serve,
    pace::serve,
    proofs::serve,
    flow::serve,
    briefs::serve,
    factory::serve,
    team::serve,
    render::serve,
    gates::serve,
    shell::serve,
    update::serve,
    release::serve,
    changes::serve,
    look::serve,
    orders::serve,
    create::serve,
    panel::serve,
];

fn main() -> ExitCode {
    let args: Vec<String> = env::args_os().skip(1).map(|arg| base::text::from_os(&arg)).collect();
    let Some((command, rest)) = args.split_first() else {
        eprintln!("Usage: smff --version | <command> [...]");
        return ExitCode::from(2);
    };
    if command == "--version" && rest.is_empty() {
        let Some(source) = base::SOURCE_DIGEST else {
            eprintln!("Build smff with ./rs/build.sh to set its source digest.");
            return ExitCode::from(2);
        };
        println!("smff {source}");
        return ExitCode::SUCCESS;
    }
    match UNITS.iter().find_map(|serve| serve(command, rest)) {
        Some(code) => ExitCode::from(code),
        None => {
            eprintln!("smff does not serve {}", base::text::quoted(command));
            ExitCode::from(2)
        }
    }
}
