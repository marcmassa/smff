//! What of the project calls a file or a command that goes with an update. No update reaches those places, so the plan names them;
//! and it names those that it cannot read, for there nobody knows.

use crate::data::*;
use kernel::optional::Module;

use crate::notes::leaves_python;

const COMMIT: &str = ".githooks/pre-commit";
/// The commands that a version all in Rust no longer has.
pub(crate) const RETIRED: &str = "add-steering remove-steering add-hook remove-hook profile add-agent remove-examples --list-examples --list-renderers \
    --list-steering --list-hooks --list-adapters release-readiness pilot-validate capabilities workflow-init \
    workflow-scope-change workflow-evidence workflow-evidence-remove workflow-run-checks workflow-rollback workflow-claim \
    workflow-reassign workflow-handoff workflow-resume workflow-migrate-session";
/// Where a project calls something by itself, with what each place is.
const PLACES: [(&str, &str); 5] = [
    ("a hook", ".githooks hooks .husky"),
    ("hooks", "lefthook.yml .pre-commit-config.yaml"),
    ("a workflow", ".github .circleci .gitlab-ci.yml .travis.yml azure-pipelines.yml bitbucket-pipelines.yml Jenkinsfile"),
    ("orders", "Makefile justfile package.json scripts"),
    ("instructions", "AGENTS.md CLAUDE.md GEMINI.md CONTRIBUTING.md README.md steering .agents/commands .agents/subagents"),
];
const MOST_FILES: usize = 2000;
const MOST_BYTES: u64 = 1_000_000;

pub struct Gone {
    paths: Vec<String>,
    commands: Vec<String>,
    /// The hook of Git is no longer in Python, and a CI file can call it as if it was.
    commit: bool,
}

fn is_word(one: char, dot: bool) -> bool {
    one.is_alphanumeric() || one == '_' || one == '-' || dot && one == '.'
}

fn has_path(text: &str, name: &str) -> bool {
    text.match_indices(name).any(|(at, _)| {
        let mut rest = text[at + name.len()..].chars();
        // A point at the end of a sentence is not of the name.
        name.ends_with('/')
            || match rest.next() {
                Some('.') => !rest.next().is_some_and(|next| is_word(next, false)),
                next => !next.is_some_and(|next| is_word(next, false)),
            }
    })
}

/// The words after each `bootstrap.sh`.
fn asked(text: &str) -> impl Iterator<Item = &str> {
    text.match_indices("bootstrap.sh").filter_map(|(at, name)| {
        let rest = text[at + name.len()..].trim_start_matches(['"', '\'']);
        let word = rest.trim_start_matches([' ', '\t']);
        (word.len() < rest.len()).then_some(word)
    })
}

fn is_command(word: &str, name: &str) -> bool {
    word.strip_prefix(name).is_some_and(|rest| !rest.chars().next().is_some_and(|next| is_word(next, false)))
}

impl Gone {
    /// With `all`, also what goes with a module: of what is declared, that is said with the module.
    pub fn of(case: &Case, plan: &Plan, all: bool) -> Found<Self> {
        let &Case { root, release, .. } = case;
        let mut commands: Vec<String> =
            if leaves_python(case) { RETIRED.split(' ').map(String::from).collect() } else { Vec::new() };
        if all {
            commands.extend(plan.left(&release.catalogue).flat_map(|module| module.commands.clone()));
        }
        let goes = plan.of(Act::Remove).filter(|one| all || owner(&one.path, &release.catalogue).is_none());
        let python = |said: &str| said.lines().next().is_some_and(|line| line.contains("python"));
        let changed = plan.actions.iter().any(|one| one.path == COMMIT && one.act == Act::Replace);
        let commit = changed && !python(&release.text(COMMIT)) && {
            let now = bytes(root, COMMIT)?.unwrap_or_default();
            python(&String::from_utf8_lossy(&now))
        };
        Ok(Self { paths: goes.map(|one| one.path.clone()).collect(), commands, commit })
    }

    fn of_module(module: &Module) -> Self {
        Self { paths: module.paths.clone(), commands: module.commands.clone(), commit: false }
    }

    fn is_nothing(&self) -> bool {
        self.paths.is_empty() && self.commands.is_empty() && !self.commit
    }

    pub fn named(&self, text: &str) -> Vec<String> {
        let mut found: Vec<String> = self.paths.iter().filter(|name| has_path(text, name)).cloned().collect();
        let words: Vec<&str> = asked(text).collect();
        let used = self.commands.iter().filter(|name| words.iter().any(|word| is_command(word, name)));
        found.extend(used.map(|name| format!("bootstrap.sh {name}")));
        if self.commit && text.lines().any(|line| line.find("python").is_some_and(|at| line[at..].contains(COMMIT))) {
            found.push(format!("python3 {COMMIT}"));
        }
        found
    }
}

/// The checks, the hooks and, with `all`, the settings of the manifest: what each one is, and all that it says.
fn declared(manifest: &Value, all: bool) -> Vec<(String, String)> {
    let mut found = Vec::new();
    for (list, what, name, says) in [("quality_checks", "check", "id", "command"), ("hooks", "hook of", "event", "script")] {
        for one in manifest.get(list).and_then(Value::list).unwrap_or_default() {
            let text = match one.get(says) {
                Some(Value::List(words)) => words.iter().map(str_of).collect::<Vec<_>>().join(" "),
                Some(said) => str_of(said),
                None => continue,
            };
            found.push((format!("the {what} {}", quoted(&str_of(one.get(name).unwrap_or(&Value::Null)))), text));
        }
    }
    let settings = manifest.dict().unwrap_or_default().iter().filter(|(key, _)| all && key != "quality_checks" && key != "hooks");
    found.extend(
        settings.map(|(key, value)| (format!("the setting {}", quoted(key)), value.to_json().replace(['"', ',', '[', ']'], " "))),
    );
    found
}

/// The files of a place, and what there cannot be looked at.
fn files(root: &Path, place: &str, found: &mut Vec<String>, unknown: &mut Vec<String>) -> Found<()> {
    let mut left = vec![place.to_string()];
    while let Some(name) = left.pop() {
        match there(root, &name) {
            Ok(None) => {}
            Ok(Some(there)) if there.is_dir() && found.len() + left.len() < MOST_FILES => match names(root, &name) {
                Ok(inside) => {
                    let inside =
                        inside.into_iter().filter(|one| !matches!(one.as_str(), "node_modules" | "__pycache__" | ".git"));
                    left.extend(inside.map(|one| format!("{name}/{one}")));
                }
                Err(_) => unknown.push(name),
            },
            Ok(Some(there)) if there.is_file() && there.len() <= MOST_BYTES => found.push(name),
            _ => unknown.push(name),
        }
    }
    Ok(())
}

/// Each place of the project that calls what this version does not have, or a module that leaves, and those that cannot be known.
pub fn notes(case: &Case, plan: &Plan) -> Found<Vec<String>> {
    let &Case { root, release, .. } = case;
    let manifest = optional::manifest(root)?;
    let fails = |who: &str, what: &str| format!("{who} uses {what}: it would fail. Change it in {MANIFEST}");
    let mut found = Vec::new();
    for module in plan.left(&release.catalogue) {
        let gone = Gone::of_module(module);
        for (use_, text) in declared(&manifest, false) {
            if !gone.named(&text).is_empty() {
                found.push(fails(&use_, &format!("the module {}, which leaves", quoted(&module.name))));
            }
        }
    }
    let gone = Gone::of(case, plan, false)?;
    for (use_, text) in declared(&manifest, true) {
        let named = gone.named(&text);
        if !named.is_empty() {
            found.push(fails(&use_, &format!("{}, which this version no longer has", named.join(", "))));
        }
    }

    let gone = Gone::of(case, plan, true)?;
    if gone.is_nothing() {
        return Ok(found);
    }
    // A file that the update leaves as SMFF's is not the project's.
    let ours: BTreeSet<&str> =
        plan.actions.iter().filter(|one| one.act != Act::Keep && one.act != Act::Conflict).map(|one| one.path.as_str()).collect();
    let mut unknown = Vec::new();
    for (what, place) in PLACES.iter().flat_map(|(what, places)| places.split(' ').map(move |place| (what, place))) {
        let mut here = Vec::new();
        files(root, place, &mut here, &mut unknown)?;
        here.sort();
        for name in here.into_iter().filter(|name| !ours.contains(name.as_str())) {
            // Through a link, or without permission.
            let Some(said) = bytes(root, &name).ok().flatten() else {
                unknown.push(name);
                continue;
            };
            let text = String::from_utf8_lossy(&said).into_owned();
            // A render makes it again.
            if text.chars().take(600).collect::<String>().contains("AUTOGENERATED") {
                continue;
            }
            let named = gone.named(&text);
            if !named.is_empty() {
                let mut line = format!(
                    "{name} ({what} of the project) calls {}, which goes with this update: it would fail. Change it",
                    named.join(", ")
                );
                if named.iter().any(|one| one.ends_with("/spec_paths.py")) {
                    line +=
                        ": the folder of a spec is specs/$FEATURE_ID-$FEATURE_NAME, or specs/$FEATURE_NAME if that is not there";
                } else if named.iter().any(|one| one.starts_with("python3 ")) {
                    line += &format!(": write {COMMIT}, without python3");
                }
                found.push(line);
            }
            if asked(&text).any(|word| word.trim_start_matches(['"', '\'']).starts_with('$')) {
                found.push(format!(
                    "{name} ({what} of the project) gives bootstrap.sh a word that is only known when it runs, so nobody knows \
                     whether it asks for a command that goes: look at it"
                ));
            }
        }
    }
    if !unknown.is_empty() {
        unknown.sort();
        found.push(format!(
            "nobody knows whether these call something that goes, because they are links, too large or cannot be read: {}",
            unknown.join(", ")
        ));
    }
    Ok(found)
}
