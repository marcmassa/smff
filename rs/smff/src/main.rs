use std::io::{self, Write};
use std::{env, process::ExitCode};

mod entries;
use entries::{CLASSES, Class, Group};

const SOURCE_DIGEST: Option<&str> = option_env!("SMFF_SOURCE");

type Family = (Class, Group, &'static [&'static str]);
type Serve = (&'static [Family], fn(&str, &[String]) -> Option<u8>);

// Each unit owns exactly the names next to it. An unlisted command can
// never fall through to a handler, even if that handler would accept it.
const UNITS: &[Serve] = &[
    (&[(Class::Hook, Group::Log, &["on-agent"])], log::serve),
    (&[], insight::serve),
    (
        &[
            (Class::Gate, Group::Checks, &["check-turn", "project-checks", "phase-checks", "check-worker"]),
            (Class::Hook, Group::Checks, &["on-edit"]),
            (Class::Other, Group::Checks, &["suggest-checks"]),
            (Class::Gate, Group::Proof, &["proof-run"]),
            (
                Class::Gate,
                Group::States,
                &[
                    "spec-digest",
                    "workflow-validate",
                    "workflow-transition",
                    "workflow-approve",
                    "workflow-review",
                    "workflow-run-hook",
                    "workflow-recover",
                    "workflow-check",
                ],
            ),
            (Class::Gate, Group::Merges, &["verify", "integrate"]),
            (
                Class::Gate,
                Group::Team,
                &[
                    "workflow-init",
                    "workflow-scope-change",
                    "workflow-evidence",
                    "workflow-evidence-remove",
                    "workflow-run-checks",
                    "workflow-rollback",
                    "workflow-claim",
                    "workflow-reassign",
                    "workflow-handoff",
                    "workflow-resume",
                    "workflow-migrate-session",
                ],
            ),
        ],
        {
            #[cfg(not(feature = "unswitched"))]
            {
                |_, _| None
            }
            #[cfg(feature = "unswitched")]
            {
                #[path = "gates.rs"]
                mod gates;
                |command, args| {
                    let services = gates::services();
                    gates::enter(command, args, |args| {
                        checks::serve(command, args, SOURCE_DIGEST, pace::planner)
                            .or_else(|| pace::serve(command, args, SOURCE_DIGEST))
                            .or_else(|| proofs::serve(command, args, SOURCE_DIGEST))
                            .or_else(|| flow::serve(command, args, SOURCE_DIGEST, &services))
                            .or_else(|| factory::serve(command, args, SOURCE_DIGEST, services.listeners))
                    })
                }
            }
        },
    ),
    (&[], briefs::serve),
    (&[], team::serve),
    (&[], render::serve),
    (&[(Class::Other, Group::Gates, &["zones"])], gates::serve),
    (&[], shell::serve),
    (&[], update::serve),
    (&[], release::serve),
    (&[(Class::Other, Group::Changes, &["changes"])], changes::serve),
    (&[], look::serve),
    (&[], orders::serve),
    (&[], create::serve),
    (&[], panel::serve),
];

fn refuse(why: &str) -> ExitCode {
    let _ = writeln!(io::stderr(), "{why}");
    ExitCode::from(2)
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args_os().skip(1).map(|arg| base::text::from_os(&arg)).collect();
    let Some((command, rest)) = args.split_first() else {
        return refuse("Usage: smff --version | <command> [...]");
    };
    if command == "--version" && rest.is_empty() {
        let Some(source) = SOURCE_DIGEST else {
            return refuse("Build smff with ./rs/build.sh to set its source digest.");
        };
        return match writeln!(io::stdout(), "smff {source}") {
            Ok(()) => ExitCode::SUCCESS,
            Err(error) => refuse(&format!("smff: cannot write version: {error}")),
        };
    }
    if !entries::complete(CLASSES) {
        return refuse("smff: incomplete or inconsistent command classes and groups");
    }
    for (families, serve) in UNITS.iter() {
        if families.iter().any(|(_, _, names)| names.contains(&command.as_str()))
            && let Some(code) = serve(command, rest)
        {
            return ExitCode::from(code);
        }
    }
    refuse(&format!("smff does not serve {}", base::text::quoted(command)))
}
