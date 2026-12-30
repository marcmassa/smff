//! Only for the tests (`--features probe`). It says all that looking gives: what a `folder` has over its `head`, each file from
//! `before` with its difference, the merge of `commit` into `onto`, or one
//! command `inside` the folder. `tests/bun/changes.js` is the other side.
use std::io::Read;

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};
use base::text::{from_system, path};
use changes::aside::Aside;
use changes::tree;
use kernel::safe_fs::Name;

fn text(said: &str) -> Value {
    Value::Text(said.into())
}

fn names<'a>(all: impl IntoIterator<Item = &'a Name>) -> Value {
    Value::List(all.into_iter().map(|name| text(name.as_str())).collect())
}

fn dict(all: Vec<(&str, Value)>) -> Value {
    Value::Dict(all.into_iter().map(|(name, value)| (name.to_string(), value)).collect())
}

fn asked(question: &Value, name: &str) -> Found<Vec<Name>> {
    question.get(name).and_then(Value::list).unwrap_or(&[]).iter().map(|one| Name::new(one.text().unwrap_or_default())).collect()
}

fn whole(number: Option<u64>) -> Value {
    number.map_or(Value::Null, |number| Value::Int(number as i64))
}

fn look(question: &Value) -> Found<Value> {
    let word = |name: &str| question.get(name).and_then(Value::text);
    let Some(root) = word("root") else { return wrong("no root") };
    let aside = Aside::new(&path(root))?;
    let mut found = Vec::new();
    for (kind, free) in [("inside", true), ("listed", false)] {
        if let (Some(folder), Some(args)) = (word("folder"), question.get(kind).and_then(Value::list)) {
            let args: Vec<&str> = args.iter().filter_map(Value::text).collect();
            let git = aside.inside(&path(folder))?;
            return Ok(text(&from_system(&if free { git.free(&args) } else { git.ask(&args) }?)));
        }
    }
    if let (Some(before), Some(after), Some(name)) = (word("before"), word("after"), word("text")) {
        return Ok(text(&from_system(&aside.text(before, after, &Name::new(name)?)?)));
    }
    let mut after = word("after").map(str::to_string);
    if let (Some(folder), Some(head)) = (word("folder"), word("head")) {
        let folder = path(folder);
        let seen = tree::read(&aside, &folder, head, &asked(question, "asked")?, &asked(question, "only")?)?;
        let unknown = seen.unknown.iter().map(|(name, why)| (name.as_str().to_string(), text(why))).collect();
        let changed =
            seen.changed.iter().map(|one| (one.name.as_str().to_string(), text(&format!("{:?}: {}", one.why, one.said))));
        found.push(("unknown", Value::Dict(unknown)));
        found.push(("changed", Value::Dict(changed.collect())));
        found.push(("submodules", names(&seen.submodules)));
        found.push(("filtered", names(&seen.filtered)));
        let rules = seen.rules.iter().map(|(file, left)| (file.as_str().to_string(), names(left)));
        found.push(("rules", Value::Dict(rules.collect())));
        found.push(("ignored", Value::Int(seen.ignored as i64)));
        found.push(("tree", text(&seen.tree)));
        after = Some(seen.tree);
    }
    if let (Some(before), Some(after)) = (word("before"), &after) {
        let mut files = Vec::new();
        for one in aside.files(before, after)? {
            files.push(dict(vec![
                ("name", text(one.name.as_str())),
                ("kind", text(&one.kind.to_string())),
                ("more", whole(one.lines.map(|(more, _)| more))),
                ("less", whole(one.lines.map(|(_, less)| less))),
                ("size", whole(one.size)),
                ("text", text(&from_system(&aside.text(before, after, &one.name)?))),
            ]));
        }
        found.push(("files", Value::List(files)));
    }
    if let (Some(one), Some(other)) = (word("one"), word("other")) {
        found.push(("shared", aside.shared(one, other)?.map_or(Value::Null, |commit| text(&commit))));
    }
    if let (Some(onto), Some(commit)) = (word("onto"), word("commit")) {
        found.push(match aside.merged(onto, commit) {
            Ok((tree, conflicts)) => ("merged", Value::List(vec![text(&tree), names(&conflicts)])),
            Err(why) => ("not known", text(&why.why())),
        });
    }
    Ok(dict(found))
}

fn main() {
    let mut said = Vec::new();
    std::io::stdin().read_to_end(&mut said).expect("the question can be read");
    let found = match look(&parse_bytes(&said).expect("the question is JSON")) {
        Ok(value) => vec![("gave", value)],
        Err(why) => vec![("raised", text(why.said())), ("late", Value::Bool(matches!(why, Trouble::Late(_))))],
    };
    println!("{}", dict(found).to_json());
}
