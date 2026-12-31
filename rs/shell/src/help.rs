//! The dispatcher supplies the names it has checked against the routes. Descriptions never add a command.
use std::io::{self, Write};
use std::sync::OnceLock;

use base::error::{Found, Trouble};
use base::text::quoted;

static COMMANDS: OnceLock<Vec<&'static str>> = OnceLock::new();

pub fn register(names: impl Iterator<Item = &'static str>) {
    COMMANDS.get_or_init(|| names.collect());
}

fn commands() -> Found<&'static [&'static str]> {
    COMMANDS.get().map(Vec::as_slice).ok_or_else(|| Trouble::Other("smff: no command table".into()))
}

pub(super) fn cli(name: &str) -> bool {
    matches!(name, "opencode" | "gemini-cli" | "claude-code" | "cursor" | "codex" | "antigravity")
}

fn description(command: &str) -> Found<&'static str> {
    Ok(match command {
        "help" | "--help" | "-h" => "List the commands in this program",
        "version" => "Show framework and file formats and count changes to installed files",
        name if cli(name) => "Render this CLI’s adapter, or check it with --check",
        "--all" => "Render the CLIs in target_clis, or opencode if none are listed",
        "--check" => "Check generated adapters for drift",
        "init" => "Inspect project setup or apply a plan with --apply",
        "detect" | "--detect" => "Show the project stack or look for CLIs with --clis",
        "clean" => "Remove generated adapters for CLIs outside the selection",
        "prune" => "Remove unused role directories",
        "--list-orphans" => "List roles on disk missing from the manifest",
        "export" => "Install SMFF in a directory, optionally choosing modules with --modules",
        "update-plan" => "Show proposed changes to a project and their plan digest",
        "update-apply" => "Apply the reviewed update specified by --plan",
        "update-restore" => "Undo an update or recover an interrupted one",
        "update-keep" => "Keep conflicting files under project ownership",
        "update-accept" => "Back up conflicting files and take the release versions",
        "update-remove" => "Plan or apply removal of unchanged framework files",
        "update-adopt" | "inventory-adopt" => "Create an inventory for an older installation",
        "brief" => "Show current work, approvals and the next step",
        "approvals" => "List specs awaiting a decision",
        "archive-log" => "Move older log entries to progress/archive",
        "next-phase" => "Check the last phase and show what to do next",
        "phase-brief" => "Prepare the instructions for one phase",
        "review-brief" => "Prepare instructions for an independent review",
        "review-copy" => "Copy the project files for review",
        "spec-check" => "Prepare questions for an independent spec review",
        "trace" => "Match requirements to tests or save the table with --write",
        "spec-digest" => "Print the digest of requirements and design",
        "workflow-validate" => "Validate a proposed feature transition",
        "workflow-transition" => "Validate and record a change of feature status",
        "workflow-approve" => "Record a human decision on a spec",
        "workflow-review" => "Record a review or a human waiver",
        "workflow-run-hook" => "Run a workflow hook",
        "workflow-recover" => "Recover a failed workflow hook after confirmation",
        "workflow-check" => "Check workflow records and feature states",
        "verify" => "Verify a commit or inspect the verification queue",
        "integrate" => "Merge a verified branch or inspect the merge queue",
        "check" => "Run the delivery checks",
        "pre-commit" => "Check staged file sizes before a commit",
        "run-hooks" => "Run the project hooks for an event",
        "sync-skills" => "Install skills from the project registry",
        "project-checks" => "Run checks declared by the project",
        "phase-checks" => "Run the checks for the end of a phase",
        "suggest-checks" => "Suggest checks for the project stack",
        "check-turn" => "Run checks within the shared resource limits",
        "check-worker" => "Run an internal check worker",
        "proof-run" => "Begin or finish recording a check result",
        "zones" => "Select the SMFF test suites for a change",
        "on-agent" => "Record a CLI session or subagent event",
        "on-edit" => "Run advisory checks after edits",
        "on-run-end" => "Refresh log digests and run end-of-session hooks",
        "emit" => "Record a workflow event",
        "report" => "Leave a report or answer a question",
        "digest" => "Build or check digests of project logs",
        "changes" => "Inspect work outside the main branch",
        "order" => "Run, resume or stop an order for a local CLI",
        "room" => "Inspect working copies and free a confirmed copy or its builds",
        "talk" => "Follow a live talk with a local CLI, as the panel starts it",
        "create" => "Set up a new project",
        "panel" => "Open the local project panel",
        _ => return Err(Trouble::Other(format!("smff: missing help for {}", quoted(command)))),
    })
}

pub fn show() -> Found<u8> {
    let mut names = commands()?.to_vec();
    names.sort_unstable();
    let mut text = String::from("Usage: ./.agents/bootstrap.sh <command> [options]\n\n");
    for name in names {
        text.push_str(&format!("  {name:<22} {}\n", description(name)?));
    }
    io::stdout().write_all(text.as_bytes())?;
    Ok(0)
}

pub fn unknown(word: &str) -> Found<u8> {
    let clis: Vec<_> = commands()?.iter().copied().filter(|name| cli(name)).collect();
    writeln!(
        io::stderr(),
        "{} is no CLI. Available CLIs: {}. See .agents/BOOTSTRAP.md or run help.",
        quoted(word),
        clis.join(", ")
    )?;
    Ok(1)
}
