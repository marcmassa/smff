//! The words of a command, only when a shell would take them as they are written. Of any other nothing is said: it is asked.
use std::path::Path;

use base::chars::is_printable;
use base::text::squeezed;
use kernel::git_state::runs;
use orders::program::Programs;

/// Known programs that change nothing, and those of Git.
const KNOWN: [&str; 8] = ["ls", "cat", "grep", "rg", "head", "tail", "wc", "git"];
const GIT: [&str; 4] = ["status", "log", "diff", "show"];
/// Options that write a file or run a program. Git takes the beginning of one as the whole.
const GIT_NOT: [&str; 3] = ["--output", "--ext-diff", "--textconv"];
const RG_NOT: [&str; 3] = ["--pre", "--hostname-bin", "--search-zip"];
/// Settings of Git by which those four run a program.
const RUN: [&str; 6] = ["diff.", "core.fsmonitor", "core.pager", "pager.", "filter.", "gpg."];
/// It helps the eye, and is no wall: each one alone, or in any place.
const DANGER: [&str; 4] = ["push", "rm", "curl", "sudo"];
const DANGER_IN: [&str; 5] = ["smff_order", "env -u", "approve", "workflow", "127.0.0.1"];

pub fn words(command: &str) -> Option<Vec<String>> {
    let (mut found, mut word, mut quote) = (Vec::new(), None::<String>, None);
    for one in command.chars() {
        if one != ' ' && !is_printable(one) {
            return None;
        }
        match (quote, one) {
            (Some(end), _) if one == end => quote = None,
            (Some('"'), '$' | '`' | '\\' | '!') => return None,
            (Some(_), _) => word.get_or_insert_default().push(one),
            (None, '\'' | '"') => {
                quote = Some(one);
                word.get_or_insert_default();
            }
            (None, ' ') => found.extend(word.take()),
            (None, '=') if word.is_none() => return None, // zsh looks for a program there
            (None, one) if "$`\\;&|<>(){}*?[]!#^~".contains(one) => return None,
            (None, one) => word.get_or_insert_default().push(one),
        }
    }
    found.extend(word);
    (quote.is_none() && !found.is_empty()).then_some(found)
}

/// Whether the person can allow this same command for the rest of the talk.
pub fn known(command: &str, root: &Path) -> bool {
    let Some(words) = words(command) else { return false };
    let name = words[0].as_str();
    let has = |not: &[&str], short: bool| {
        words.iter().any(|word| {
            let option = word.split('=').next().unwrap_or_default();
            option.len() > 2
                && option.starts_with("--")
                && not.iter().any(|not| option.starts_with(not) || short && not.starts_with(option))
        })
    };
    let zips = |word: &String| word.starts_with('-') && !word.starts_with("--") && word.contains('z');
    let safe = match name {
        "git" => words.get(1).is_some_and(|sub| GIT.contains(&sub.as_str())) && !has(&GIT_NOT, true) && quiet(root),
        "rg" => !has(&RG_NOT, false) && !words.iter().any(zips) && std::env::var_os("RIPGREP_CONFIG_PATH").is_none(),
        name => KNOWN.contains(&name),
    };
    // It says no to one that is in the project, also by a link.
    safe && Programs::of(root).and_then(|programs| programs.found(name)).is_ok_and(|found| found.is_some())
}

/// Whether Git runs no other program for what is known. Git LFS is one that each person installs.
fn quiet(root: &Path) -> bool {
    runs(&[root]).is_ok_and(|all| {
        !all.iter().any(|one| {
            let key = one.split('\n').next().unwrap_or_default().to_lowercase();
            RUN.iter().any(|run| key.starts_with(run)) && !key.starts_with("filter.lfs.")
        })
    })
}

/// What of a command deserves a second look, also when it is written with quotes in the middle.
pub fn danger(command: &str) -> Vec<&'static str> {
    let bare: String = command.chars().filter(|one| !matches!(one, '\'' | '"' | '\\')).collect();
    let said = [command, &bare].map(|said| squeezed(said).to_lowercase());
    let alone = |mark: &&str| {
        said.iter().any(|said| said.split(|one: char| !one.is_ascii_alphanumeric() && one != '_').any(|word| word == *mark))
    };
    let within = |mark: &&str| said.iter().any(|said| said.contains(*mark));
    DANGER_IN.into_iter().filter(within).chain(DANGER.into_iter().filter(alone)).collect()
}

#[cfg(test)]
#[path = "../tests/unit/may_words.rs"]
mod tests;
