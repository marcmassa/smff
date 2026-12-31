//! What an order or a talk may not say in the name of a person: an approval, a waiver, or a review that is not of an agent.
use base::json::Value::{self, Text};

/// Refused before anything of the project is read: who approves a spec or waives a review is always a person.
pub fn refused(name: &str, decision: Option<&str>, reviewer: Option<&str>) -> Option<&'static str> {
    Some(match name {
        "approve" => "approve a spec: the person does it, in the panel or in their own terminal",
        "review" if decision == Some("waived") => {
            "waive a review: the owner does it outside the order, in their own terminal or conversation"
        }
        "recover" => "decide after a hook that failed: the person does it, in their own terminal",
        "review" if !agent(reviewer.unwrap_or_default()) => PERSON,
        _ => return None,
    })
}

const PERSON: &str =
    "record a review with the name of a person: say in --reviewer which agent reviewed it, as \"a review sub-agent\"";

fn words(said: &str) -> Vec<String> {
    said.to_lowercase().split(|one: char| !one.is_alphanumeric()).filter(|one| !one.is_empty()).map(Into::into).collect()
}

/// Whether it says that it is an agent. The name of a model is not enough: a person can be called Claude.
fn agent(reviewer: &str) -> bool {
    words(reviewer).iter().any(|one| matches!(one.as_str(), "agent" | "agents" | "subagent" | "subagents"))
}

/// Refused too when it names somebody who approved a spec of this list, whatever it says besides.
pub fn signed(list: &Value, reviewer: &str) -> Option<&'static str> {
    let said = words(reviewer);
    let features = list.get("features").and_then(Value::list).unwrap_or_default();
    let mut people = features.iter().filter_map(|one| match one.get("spec_approval")?.get("reviewer")? {
        // What follows the name is what they are: `Ana (owner)`.
        Text(by) if !agent(by) => Some(words(by.split('(').next().unwrap_or(by))),
        _ => None,
    });
    people.any(|name| !name.is_empty() && said.windows(name.len()).any(|part| part == name)).then_some(PERSON)
}

#[cfg(test)]
#[path = "../tests/unit/person.rs"]
mod tests;
