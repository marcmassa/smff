//! `--quiet`: the same checks and the same exit code. Only what passed is not said.

const FAILED: [&str; 2] = ["[FAIL]", "[ERROR]"];

/// What is printed of all that a run said.
pub fn shown(log: &str, code: u8, group: Option<&str>) -> Vec<String> {
    let bad = |line: &str| FAILED.iter().any(|mark| line.contains(mark));
    let warned = |line: &str| line.contains("[WARN]");
    let mut found: Vec<String> = Vec::new();
    if code == 0 {
        found.extend(log.lines().filter(|line| bad(line) || warned(line)).map(String::from));
        let passes = log.lines().filter(|line| line.contains("[PASS]")).count();
        found.push(match group {
            Some(group) => format!("check.sh: PARTIAL, only group {group} ({passes} checks passed)"),
            None => format!("check.sh: PASS ({passes} checks passed)"),
        });
        return found;
    }
    if !log.lines().any(bad) {
        return log.lines().map(String::from).collect();
    }
    for section in sections(log) {
        let failed = section.iter().any(|line| bad(line) || line.contains("DRIFT"));
        found.extend(section.into_iter().filter(|line| failed || warned(line)).map(String::from));
    }
    let more = group.map(|group| format!(" --group {group}")).unwrap_or_default();
    found.push(format!("check.sh: FAIL (run ./check.sh{more} for the full output)"));
    found
}

/// The lines of each section: a title is between two rules.
fn sections(log: &str) -> Vec<Vec<&str>> {
    let mut found = vec![Vec::new()];
    let mut inside = false;
    for line in log.lines() {
        if line == super::run::RULE {
            inside = !inside;
            if inside {
                found.push(Vec::new());
            }
        }
        found.last_mut().expect("it begins with one").push(line);
    }
    found
}

#[cfg(test)]
#[path = "../../tests/unit/quiet.rs"]
mod tests;
