use std::io::{self, Write};
use std::{env, process::ExitCode};

mod cut;
mod entries;
mod gates;
use entries::{CLASSES, Class, Group};

const SOURCE_DIGEST: Option<&str> = option_env!("SMFF_SOURCE");

type Family = (Class, Group, &'static [&'static str]);
type Serve = (&'static [Family], fn(&str, &[String]) -> Option<u8>);
// No command belongs to this check. It can refuse a call before its one handler runs.
const BEFORE: Family = (Class::Other, Group::Shell, &[]);

// Each unit owns exactly the names next to it. An unlisted command can
// never fall through to a handler, even if that handler would accept it.
const UNITS: &[Serve] = &[
    (&[BEFORE], |command, args| {
        let names = CLASSES.iter().map(|&(name, class, _)| (name, class == Class::Gate));
        shell::before(command, args, SOURCE_DIGEST, names)
    }),
    (&[(Class::Hook, Group::Log, &["on-agent"])], log::serve),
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
            // The pieces of FEAT-025, each with the names of its crate.
            (
                Class::Other,
                Group::Render,
                &[
                    "opencode",
                    "gemini-cli",
                    "claude-code",
                    "cursor",
                    "codex",
                    "antigravity",
                    "--all",
                    "--check",
                    "init",
                    "detect",
                    "--detect",
                    "clean",
                    "prune",
                    "--list-orphans",
                ],
            ),
            (
                Class::Other,
                Group::Update,
                &[
                    "export",
                    "update-plan",
                    "update-apply",
                    "update-restore",
                    "update-keep",
                    "update-accept",
                    "update-remove",
                    "update-adopt",
                    "inventory-adopt",
                ],
            ),
            (Class::Gate, Group::Gates, &["check", "pre-commit", "run-hooks"]),
            (Class::Other, Group::Gates, &["sync-skills"]),
            (Class::Other, Group::Insight, &["report", "emit", "digest"]),
            (Class::Hook, Group::Insight, &["on-run-end"]),
            (
                Class::Other,
                Group::Briefs,
                &[
                    "brief",
                    "archive-log",
                    "next-phase",
                    "phase-brief",
                    "review-brief",
                    "review-copy",
                    "spec-check",
                    "approvals",
                    "trace",
                ],
            ),
            (Class::Other, Group::Orders, &["order"]),
            (Class::Other, Group::Room, &["room"]),
            (Class::Other, Group::Talk, &["talk"]),
            (Class::Other, Group::Create, &["create"]),
            (Class::Other, Group::Panel, &["panel"]),
            (Class::Other, Group::Shell, &["help", "--help", "-h", "version"]),
        ],
        |command, args| {
            let listeners = gates::listeners();
            let services = gates::services(&listeners);
            gates::enter(command, args, |args| {
                checks::serve(command, args, SOURCE_DIGEST, pace::planner)
                    .or_else(|| pace::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| proofs::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| flow::serve(command, args, SOURCE_DIGEST, &services))
                    .or_else(|| factory::serve(command, args, SOURCE_DIGEST, services.listeners))
                    .or_else(|| render::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| update::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| ::gates::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| insight::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| briefs::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| orders::serve(command, args, SOURCE_DIGEST, Some(&gates::Pieces)))
                    .or_else(|| room::serve(command, args, panel::pages::SOURCE))
                    .or_else(|| talk::serve(command, args, talk::RESTS))
                    .or_else(|| create::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| panel::serve(command, args, SOURCE_DIGEST))
                    .or_else(|| shell::serve(command, args, SOURCE_DIGEST))
            })
        },
    ),
    (&[(Class::Other, Group::Gates, &["zones"])], |_, args| Some(::gates::zones(args))),
    (&[(Class::Other, Group::Changes, &["changes"])], changes::serve),
    (&[], look::serve),
];

fn refuse(why: &str) -> ExitCode {
    let _ = writeln!(io::stderr(), "{why}");
    ExitCode::from(2)
}

fn main() -> ExitCode {
    let args: Vec<String> = env::args_os().skip(1).map(|arg| base::text::from_os(&arg)).collect();
    let args = if args.is_empty() && !UNITS.is_empty() { vec!["help".into()] } else { args };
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
    if let Some(code) = cut::refused(command, rest) {
        return ExitCode::from(code);
    }
    for (families, serve) in UNITS.iter() {
        if (families.contains(&BEFORE) || families.iter().any(|(_, _, names)| names.contains(&command.as_str())))
            && let Some(code) = serve(command, rest)
        {
            return ExitCode::from(code);
        }
    }
    refuse(&format!("smff does not serve {}", base::text::quoted(command)))
}
