//! A `check.sh` or a hook of Git that the person had: when that of SMFF takes its place with their yes, theirs stays beside it.
use crate::calls::Gone;
use crate::data::*;

const THEIRS: [&str; 2] = ["check.sh", ".githooks/pre-commit"];
/// Git runs no hook of such a name, and no check looks for it.
const KEPT: &str = ".yours";

/// Which of them a file is the kept one of.
pub fn of(name: &str) -> Option<&'static str> {
    THEIRS.into_iter().find(|one| name.strip_prefix(one).is_some_and(|rest| rest.starts_with(KEPT)))
}

/// A name that nothing has, for one of them.
pub fn place(root: &Path, name: &str) -> Found<Option<String>> {
    if !THEIRS.contains(&name) {
        return Ok(None);
    }
    let (mut place, mut number) = (format!("{name}{KEPT}"), 1);
    while there(root, &place)?.is_some() {
        number += 1;
        place = format!("{name}{KEPT}-{number}");
    }
    Ok(Some(place))
}

/// What leaves it there, when this replaces it.
pub fn action(root: &Path, one: &Action) -> Found<Option<Action>> {
    let (reason, new) = (format!("yours, as {} was", one.path), one.current.clone());
    let place = place(root, &one.path)?.filter(|_| new.is_some());
    Ok(place.map(|path| Action { path, act: Act::Add, reason, current: None, new }))
}

/// Where each one stays, and how its checks run again.
pub fn notes(case: &Case, plan: &Plan, actions: &[Action]) -> Found<Vec<String>> {
    let mut found = Vec::new();
    for Action { path: place, .. } in actions {
        let Some(name) = of(place) else { continue };
        let (how, more) = if name == THEIRS[0] { ("\"bash\", \"", "") } else { ("\"./", ", and no more at each commit") };
        let mut said = format!(
            "your {name} stays in {place}, and that of SMFF takes its place. So that ./check.sh runs your checks{more}, add each one to \
             \"quality_checks\" in {MANIFEST}, as here: {{\"id\": \"mine\", \"command\": [{how}{place}\"]}}. A command can be all of \
             {place}, if it runs no Python of SMFF and not ./check.sh"
        );
        let text = bytes(case.root, name)?.unwrap_or_default();
        let gone = Gone::of(case, plan, true)?.named(&String::from_utf8_lossy(&text));
        if !gone.is_empty() {
            said += &format!(". It names what goes with this update, and would fail there: {}", gone.join(", "));
        }
        found.push(said);
    }
    Ok(found)
}
