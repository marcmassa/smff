//! What Claude Code says and hears, in `stream-json`: as 2.1.358 did (`tests/fixtures/talk/claude-*.jsonl`).
use base::json::{Json, Value, parse};
use held::record::{dict, of, or_null, word};
use orders::cli::Session;

use crate::ask::{Answer, Asked};
use crate::ask_hook::ASKS;
use crate::channel::{Channel, Fields, Heard};
use crate::may::{May, tools};

/// What its help must have, some with the value that it must take. `--permission-prompt-tool` is not here, for not every help has it: a
/// version without it does not start, and says so.
pub const NEEDS: &str = "--print --input-format=stream-json --output-format=stream-json --verbose --include-partial-messages \
    --permission-mode=manual --tools --setting-sources=user --strict-mcp-config --settings --session-id --resume";
const WORDS: &str = "-p --input-format stream-json --output-format stream-json --verbose --include-partial-messages \
    --permission-prompt-tool stdio --permission-mode manual --setting-sources user --strict-mcp-config";
/// What it says of itself that is of no use here. The tool that starts a sub-agent is a line already.
const SILENT: &str = "hook_started hook_progress hook_response status thinking_tokens task_started task_progress task_updated \
    task_notification";

/// What goes after the program. `again`: the session is there already. `settings`: those of the gate.
pub fn words<'a>(session: &'a Session, again: bool, may: May, settings: &'a str) -> Vec<&'a str> {
    let session = [if again { "--resume" } else { "--session-id" }, session.as_str()];
    let begins = [session[0], session[1], "--settings", settings, "--tools", tools(may)];
    WORDS.split_whitespace().chain(begins).collect()
}

pub struct Claude {
    session: Session,
    interrupts: usize,
    /// What was used until now. The CLI counts the cost from the first start of the session, and the rest from its own.
    cost: f64,
    used: [i64; 2],
    context: Value,
    window: Value,
}

fn number(said: &Value) -> i64 {
    if let Value::Int(said) = said { *said } else { 0 }
}

fn float(said: &Value) -> f64 {
    match said {
        Value::Float(said) => *said,
        said => number(said) as f64,
    }
}

/// The tokens that went in and out.
fn tokens(usage: &Value) -> [i64; 2] {
    let of = |name| number(of(usage, name));
    [of("input_tokens") + of("cache_creation_input_tokens") + of("cache_read_input_tokens"), of("output_tokens")]
}

/// The text of what a tool gave: a text, or a list with texts.
fn text(said: &Value) -> String {
    match said {
        Value::Text(said) => said.clone(),
        Value::List(all) => {
            all.iter().map(|one| of(one, "text").text().map_or_else(|| one.to_json(), Into::into)).collect::<Vec<_>>().join("\n")
        }
        Value::Null => String::new(),
        said => said.to_json(),
    }
}

pub fn note(said: &str) -> Heard {
    Heard::Line("note", vec![("text", word(said))])
}

pub fn unknown(said: &Value) -> Heard {
    Heard::Line("note", vec![("text", word("the CLI said something that is not known")), ("said", said.clone())])
}

/// What a CLI said in a line of JSON; or what is kept of one that is not.
pub fn read(line: &[u8]) -> Result<Value, Vec<Heard>> {
    let line = String::from_utf8_lossy(line);
    let said = parse(&line).filter(|said| said.dict().is_some());
    said.ok_or_else(|| if line.trim().is_empty() { Vec::new() } else { vec![unknown(&word(line))] })
}

fn fields(said: &Value, names: [(&'static str, &str); 3]) -> Fields {
    names.map(|(to, from)| (to, of(said, from).clone())).into()
}

fn line(kind: &'static str, by: &Value, mut fields: Fields) -> Heard {
    if by.text().is_some() {
        fields.push(("by", by.clone())); // of the sub-agent that this tool started
    }
    Heard::Line(kind, fields)
}

impl Claude {
    /// `used`: what the record of the talk has.
    pub fn new(session: Session, used: &Value) -> Self {
        let [cost, input, output, context, window] = ["cost", "input", "output", "context", "window"].map(|name| of(used, name));
        let used = [number(input), number(output)];
        Self { session, interrupts: 0, cost: float(cost), used, context: context.clone(), window: window.clone() }
    }

    fn system(&self, said: &Value) -> Vec<Heard> {
        match of(said, "subtype").text() {
            Some("init") => {
                let mode = super::text(said, "permissionMode");
                vec![if !ASKS.contains(&mode) {
                    Heard::Wrong(format!("the CLI works with the permission {mode}, and not with the one that asks"))
                } else if of(said, "session_id").text() != Some(self.session.as_str()) {
                    Heard::Wrong("the CLI works in another session".into())
                } else {
                    Heard::Began
                }]
            }
            Some("api_retry") => vec![note(&format!("the CLI had no answer, and tries again: {}", text(of(said, "error"))))],
            Some(one) if SILENT.split(' ').any(|silent| silent == one) => Vec::new(),
            _ => vec![unknown(said)],
        }
    }

    fn assistant(&mut self, said: &Value) -> Vec<Heard> {
        let (message, by) = (of(said, "message"), of(said, "parent_tool_use_id"));
        if by.text().is_none() {
            self.context = Value::Int(tokens(of(message, "usage")).iter().sum());
        }
        let blocks = of(message, "content").list().unwrap_or_default().iter();
        let each = blocks.filter_map(|block| match of(block, "type").text() {
            Some("text") => Some(line("agent", by, vec![("text", of(block, "text").clone())])),
            Some("tool_use") => Some(line("tool", by, fields(block, [("tool", "name"), ("id", "id"), ("input", "input")]))),
            // What it thinks comes empty, but for a model that tells it.
            Some("thinking") => {
                let thinks = of(block, "thinking");
                thinks.is_true().then(|| line("agent", by, vec![("text", thinks.clone()), ("thinks", Value::Bool(true))]))
            }
            Some("redacted_thinking") => None,
            _ => Some(unknown(block)),
        });
        each.collect()
    }

    /// What the tools gave.
    fn user(said: &Value) -> Vec<Heard> {
        let (by, mut found) = (of(said, "parent_tool_use_id"), Vec::new());
        for block in of(of(said, "message"), "content").list().unwrap_or_default() {
            match of(block, "type").text() {
                Some("tool_result") => {
                    let mut meta = of(said, "tool_result_meta").list().unwrap_or_default().iter();
                    let own = meta.find(|one| of(one, "id") == of(block, "tool_use_id"));
                    let mut fields = vec![
                        ("id", of(block, "tool_use_id").clone()),
                        ("error", Value::Bool(of(block, "is_error").is_true())),
                        ("text", word(text(of(block, "content")))),
                    ];
                    let not = own.and_then(|own| own.get("non_execution_kind"));
                    fields.extend(not.map(|_| ("ran", Value::Bool(false))));
                    found.push(line("result", by, fields));
                }
                // What a sub-agent was told is in the tool that started it.
                Some("text") if by.text().is_some() => (),
                Some("text") => found.push(note(&text(of(block, "text")))),
                _ => found.push(unknown(block)),
            }
        }
        let gave = of(said, "tool_use_result");
        if let (Some(_), Some(_)) = (of(gave, "filePath").text(), of(gave, "structuredPatch").list()) {
            found.push(line("file", by, fields(gave, [("path", "filePath"), ("how", "type"), ("patch", "structuredPatch")])));
        }
        found
    }

    fn result(&mut self, said: &Value) -> Vec<Heard> {
        let mut found = Vec::new();
        let stopped = of(said, "terminal_reason").text().is_some_and(|why| why.starts_with("aborted"));
        if of(said, "is_error").is_true() && !stopped {
            // As when the quota is over, or it asks to log in: in its own words.
            let why = [of(said, "result"), of(said, "errors")].into_iter().find(|one| one.is_true()).map(text);
            found.push(Heard::Line("note", vec![("text", or_null(why)), ("error", Value::Bool(true))]));
        }
        let turn = tokens(of(said, "usage"));
        self.used = [self.used[0] + turn[0], self.used[1] + turn[1]];
        let models = of(said, "modelUsage").dict().unwrap_or_default().iter();
        if let Some(window) = models.map(|(_, one)| number(of(one, "contextWindow"))).max().filter(|window| *window > 0) {
            self.window = Value::Int(window);
        }
        self.cost = self.cost.max(float(of(said, "total_cost_usd")));
        let used = dict([
            ("cost", Value::Float(self.cost)),
            ("input", Value::Int(self.used[0])),
            ("output", Value::Int(self.used[1])),
            ("context", self.context.clone()),
            ("window", self.window.clone()),
        ]);
        found.extend([Heard::Used(used), Heard::Over]);
        found
    }
}

fn asks(said: &Value) -> Heard {
    let request = of(said, "request");
    let tool = Some(request).filter(|request| of(request, "subtype").text() == Some("can_use_tool"));
    Heard::Asks(Asked {
        id: super::text(said, "request_id").into(),
        tool: tool.and_then(|request| of(request, "tool_name").text()).map(Into::into),
        using: of(request, "tool_use_id").text().map(Into::into),
        input: of(request, "input").clone(),
    })
}

fn bytes(said: &Value) -> Vec<u8> {
    format!("{}\n", said.to_json()).into_bytes()
}

impl Channel for Claude {
    fn said(&mut self, said: &Value) -> Vec<Heard> {
        match of(said, "type").text() {
            Some("system") => self.system(said),
            Some("assistant") => self.assistant(said),
            Some("user") => Self::user(said),
            Some("result") => self.result(said),
            Some("control_request") => vec![asks(said)],
            Some("control_cancel_request") => {
                of(said, "request_id").text().map(|id| Heard::Gone(id.into())).into_iter().collect()
            }
            Some("stream_event") => {
                let delta = of(of(said, "event"), "delta");
                let own = of(delta, "type").text() == Some("text_delta") && of(said, "parent_tool_use_id").text().is_none();
                of(delta, "text").text().filter(|_| own).map(|part| Heard::Part(part.into())).into_iter().collect()
            }
            Some("control_response" | "rate_limit_event") => Vec::new(),
            _ => vec![unknown(said)],
        }
    }

    fn say(&mut self, text: &str) -> Vec<u8> {
        bytes(&dict([("type", word("user")), ("message", dict([("role", word("user")), ("content", word(text))]))]))
    }

    fn interrupt(&mut self) -> Vec<u8> {
        self.interrupts += 1;
        let id = self.interrupts;
        format!("{{\"type\":\"control_request\",\"request_id\":\"stop-{id}\",\"request\":{{\"subtype\":\"interrupt\"}}}}\n")
            .into()
    }

    fn answer(&mut self, asked: &Asked, answer: &Answer) -> Vec<u8> {
        let id = ("request_id", word(&asked.id));
        let good = |said| dict([("subtype", word("success")), id.clone(), ("response", dict(said))]);
        let response = match answer {
            Answer::Yes(input) => good([("behavior", word("allow")), ("updatedInput", input.clone())]),
            Answer::No(why) | Answer::Ends(why) if asked.tool.is_none() => {
                dict([("subtype", word("error")), id, ("error", word(why))])
            }
            Answer::No(why) | Answer::Ends(why) => good([("behavior", word("deny")), ("message", word(why))]),
        };
        bytes(&dict([("type", word("control_response")), ("response", response)]))
    }
}

#[cfg(test)]
#[path = "../tests/unit/claude.rs"]
mod tests;
