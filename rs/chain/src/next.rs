//! What comes next in a feature that is not in the main line, and who does it.
use crate::{Next, Step, Work};

pub(crate) fn next(work: &Work, steps: &[Step]) -> Option<Next> {
    let feature = work.feature;
    let name = feature.id.unwrap_or(feature.key);
    let ask = |what, who, order: &str| Some(Next { what, who, command: format!("{order} {name}") });
    let of = |kind: &'static str| steps.iter().filter(move |one| one.kind == kind);
    match feature.status {
        Some("blocked") => {
            let command = format!("./.agents/bootstrap.sh workflow-transition --feature-id {name} --target in_progress");
            return Some(Next { what: "unblock", who: "person", command });
        }
        Some("spec_ready") if feature.approved => return ask("start", "person", "/approve"),
        Some("spec_ready") => return ask("approve", "person", "/approve"),
        Some("pending") if feature.sdd => return ask("spec", "agent", "/spec"),
        Some("pending" | "in_progress") => {}
        _ => return None, // done, cancelled, or a word of the project
    }
    if of("main").any(|one| one.state == "done") {
        return ask("finish", "agent", "/done");
    }
    if of("phase").any(|one| one.state == "failed") {
        return ask("repair", "agent", "/implement");
    }
    let begun = of("review").any(|one| one.state != "todo");
    if of("phase").any(|one| one.state != "done") || of("phase").next().is_none() && !begun {
        return ask("build", "agent", if feature.sdd { "/implement" } else { "/fix" });
    }
    if of("fix").any(|one| one.state == "now") {
        return ask("correct", "agent", "/done");
    }
    if of("review").any(|one| one.state != "done") {
        return ask("review", "agent", "/done");
    }
    match of("verify").next_back().map(|one| one.state) {
        Some("failed") => ask("repair", "agent", "/done"),
        Some("todo" | "now" | "unknown") => ask("verify", "agent", "/done"),
        _ => ask("merge", "agent", "/done"),
    }
}
