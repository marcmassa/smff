//! What Codex says and hears, in `codex app-server`: as 0.180.0 did (`tests/fixtures/talk/codex.jsonl`), or as its source says.
//!
//! The policy `untrusted` asks before each command and patch, but for what a rule allows: with one there is no talk, and `codex_home`
//! leaves out those of the person. The tools that do not ask are off, and one that is seen ends the talk.
use std::collections::HashMap;
use std::path::Path;

use base::json::{Json, Value};
use base::text::{from_os, path};
use held::copies::resolved;
use held::record::{dict, of, word};
use orders::cli::Session;

use crate::ask::{Answer, Asked};
use crate::channel::{Channel, Heard};
use crate::claude::{note, unknown};
use crate::may::May;
use crate::may_codex::{inner, rules};
use crate::text;

/// What its help must have; and that of `app-server`, which the panel does not read.
pub const NEEDS: &str = "--config --sandbox=read-only --sandbox=workspace-write";
pub const SERVES: &str = "--config --listen";
/// Features that run, read, go out or answer without a question.
const OFF: &str = "apps browser_use computer_use exec_permission_approvals goals hooks image_generation memories \
    multi_agent_v2 plugins remote_plugin request_permissions_tool standalone_web_search tool_suggest unified_exec_tty view_image";
/// The panel gives the instructions of the project.
const SET: &str = "agents.enabled=false web_search=\"disabled\" allow_login_shell=false project_doc_max_bytes=0 \
    sandbox_workspace_write.writable_roots=[] sandbox_workspace_write.network_access=false";
/// What a request of approval can have, and no more.
const KNOWN: &str = "kind threadId turnId itemId startedAtMs approvalId environmentId reason command cwd commandActions \
    proposedExecpolicyAmendment availableDecisions";
/// The items that use no tool, or only a plan.
const PLAIN: &str = "userMessage agentMessage plan reasoning contextCompaction functionCallOutput sleep hookPrompt";

/// Its words. The project is not trusted: nothing of its `.codex` is loaded. `own`: with a folder of its own, whose login in
/// the keyring would leave that of the person old.
pub fn words(root: &Path, own: bool) -> Vec<String> {
    let root = from_os(root.as_os_str()).replace('\\', "\\\\").replace('"', "\\\"");
    let off = OFF.split_whitespace().map(|name| format!("features.{name}=false"));
    let all = SET.split_whitespace().map(Into::into).chain(off);
    let all = all.chain([format!("projects={{\"{root}\"={{trust_level=\"untrusted\"}}}}")]);
    let all = all.chain(own.then(|| "cli_auth_credentials_store=\"file\"".into()));
    ["app-server".into()].into_iter().chain(all.flat_map(|one| ["-c".into(), one])).collect()
}

#[derive(Default)]
pub struct Codex {
    root: String,
    may: May,
    /// It has a folder of its own.
    own: bool,
    /// The thread that is continued.
    before: Option<Session>,
    thread: String,
    turn: String,
    /// A message that waits until there is a thread.
    first: Option<String>,
    /// To stop as soon as the turn has a name.
    stops: bool,
    /// What each use of a tool was given.
    uses: HashMap<String, Value>,
    out: String,
}

/// A command as the person reads it, and the shell that runs it.
fn command(said: &Value) -> Value {
    let whole = text(said, "command");
    let (command, shell) = inner(whole).map_or((whole, None), |(shell, command)| (command, Some(shell)));
    let all = [("command", Some(command)), ("shell", shell), ("reason", of(said, "reason").text())];
    Value::Dict(all.into_iter().filter_map(|(name, said)| Some((name.into(), word(said?)))).collect())
}

fn patch(item: &Value) -> Value {
    let changes = of(item, "changes");
    let one = changes.list().filter(|all| all.len() == 1).map_or(&Value::Null, |all| of(&all[0], "path"));
    dict([("changes", changes.clone()), ("file_path", one.clone())])
}

impl Codex {
    pub fn new(root: &Path, may: May, before: Option<Session>, own: bool) -> Self {
        Self { root: from_os(root.as_os_str()), may, own, before, ..Self::default() }
    }

    fn ask(&mut self, id: &str, method: &str, params: &str) {
        self.out += &format!("{{\"id\":\"{id}\",\"method\":\"{method}\",\"params\":{{{params}}}}}\n");
    }

    /// What each thread and turn is given: no setting of the person counts.
    fn ours(&self) -> String {
        format!(r#""cwd":{},"approvalPolicy":"untrusted","approvalsReviewer":"user""#, word(&self.root).to_json())
    }

    fn begin_turn(&mut self) {
        let Some(said) = self.first.take() else { return };
        let more = r#","writableRoots":[],"excludeTmpdirEnvVar":true,"excludeSlashTmp":true"#;
        let (kind, more) = if self.may.writes() { ("workspaceWrite", more) } else { ("readOnly", "") };
        let sandbox = format!(r#""sandboxPolicy":{{"type":"{kind}"{more},"networkAccess":false}}"#);
        let (ours, thread, said) = (self.ours(), &self.thread, word(said).to_json());
        let all = format!(r#"{ours},"threadId":"{thread}",{sandbox},"input":[{{"type":"text","text":{said}}}]"#);
        self.ask("turn", "turn/start", &all);
    }

    fn stop(&mut self) {
        self.ask("stop", "turn/interrupt", &format!(r#""threadId":"{}","turnId":"{}""#, self.thread, self.turn));
    }

    /// Before there is a thread: an error when its settings are not those given.
    fn settings(&mut self, said: &Value) -> Result<(), String> {
        let config = of(said, "config");
        let on = |one: &Value| *one != Value::Bool(false) && *of(one, "enabled") != Value::Bool(false);
        let features = of(config, "features");
        // `-c` does not take this one, off if nothing says it.
        let more = Some("config_tools").filter(|name| *of(features, name) != Value::Null && on(of(features, name)));
        if let Some(name) = OFF.split_whitespace().find(|name| on(of(features, name))).or(more) {
            return Err(format!("Codex does not turn off {name}, which can work without asking"));
        }
        if on(of(config, "agents")) || text(config, "web_search") != "disabled" {
            return Err("Codex does not turn off its other agents, or its search in the network".into());
        }
        if self.own && of(config, "cli_auth_credentials_store").text().is_some_and(|store| store != "file") {
            return Err("without your rules Codex needs its login in a file, and it uses the keyring".into());
        }
        for layer in of(said, "layers").list().ok_or("Codex does not say where its settings are from")? {
            let name = of(layer, "name");
            if let Some(file) = of(name, "file").text() {
                rules(&path(file)).map_err(|error| error.to_string())?;
            } else if text(name, "type") == "project" && text(layer, "disabledReason").is_empty() {
                return Err("Codex loads the settings of this project".into());
            }
        }
        // A tool of a server can say that it needs no question.
        let servers = of(config, "mcp_servers").dict().unwrap_or_default().iter();
        let servers = servers.map(|(name, _)| (name.clone(), dict([("enabled", Value::Bool(false))]))).collect();
        let mode = if self.may.writes() { "workspace-write" } else { "read-only" };
        let more = format!(r#"{},"sandbox":"{mode}","config":{{"mcp_servers":{}}}"#, self.ours(), Value::Dict(servers).to_json());
        match self.before.as_ref().map(Session::as_str) {
            Some(before) => self.ask("thread", "thread/resume", &format!(r#"{more},"excludeTurns":true,"threadId":"{before}""#)),
            None => self.ask("thread", "thread/start", &more),
        }
        Ok(())
    }

    /// Whether a thread works with what it was given.
    fn holds(&self, said: &Value, sandbox: &str) -> bool {
        let sandbox = of(said, sandbox);
        [text(said, "approvalPolicy"), text(said, "approvalsReviewer")] == ["untrusted", "user"]
            && text(sandbox, "type") == if self.may.writes() { "workspaceWrite" } else { "readOnly" }
            && !of(sandbox, "networkAccess").is_true()
            && of(sandbox, "writableRoots").list().is_none_or(<[_]>::is_empty)
    }

    fn answered(&mut self, id: &str, said: &Value) -> Result<Vec<Heard>, String> {
        let (result, why) = (of(said, "result"), of(of(said, "error"), "message").text());
        match (id, why) {
            ("turn", Some(why)) => return Ok(vec![note(why), Heard::Over]),
            ("begin" | "config" | "thread", Some(why)) => return Err(format!("Codex said: {why}")),
            ("begin", _) => {
                let version = text(result, "userAgent").split_once('/').unwrap_or_default().1.split(['.', ' ']);
                if version.map_while(|part| part.parse().ok()).take(2).collect::<Vec<u32>>().as_slice() < [0, 180].as_slice() {
                    return Err("a talk needs Codex 0.180.0 or newer. Give it an order".into());
                }
                self.out += "{\"method\":\"initialized\"}\n";
                self.ask("config", "config/read", &format!(r#""includeLayers":true,"cwd":{}"#, word(&self.root).to_json()));
            }
            ("config", _) => self.settings(result)?,
            ("thread", _) => {
                let session = Session::new(text(of(result, "thread"), "id")).map_err(|error| error.to_string())?;
                if self.before.as_ref().is_some_and(|before| before.as_str() != session.as_str())
                    || !self.holds(result, "sandbox")
                {
                    return Err("Codex works in another thread, or with a permission that does not ask".into());
                }
                self.thread = session.as_str().into();
                self.begin_turn();
                return Ok(vec![Heard::Session(session)]);
            }
            _ => (), // the turn says itself that it began, and one that ended takes no more
        }
        Ok(Vec::new())
    }

    /// Without what it is given, a request is refused.
    fn asks(&self, id: &Value, method: &str, said: &Value) -> Heard {
        let using = of(said, "itemId").text().map(str::to_owned);
        let known = |name| KNOWN.split_whitespace().any(|known| known == name);
        let good = !self.turn.is_empty()
            && [text(said, "threadId"), text(said, "turnId")] == [&self.thread, &self.turn]
            && said.dict().is_some_and(|all| all.iter().all(|(name, said)| *said == Value::Null || known(name)));
        let (tool, input) = match method {
            "item/commandExecution/requestApproval" => {
                let here = matches!(of(said, "kind").text(), None | Some("command"))
                    && matches!(of(said, "environmentId").text(), None | Some("local"))
                    && resolved(&path(text(said, "cwd"))) == path(&self.root);
                (Some("Shell"), (here && !text(said, "command").is_empty()).then(|| command(said)))
            }
            "item/fileChange/requestApproval" => (Some("Patch"), using.as_ref().and_then(|using| self.uses.get(using)).cloned()),
            _ => (None, None),
        };
        let input = input.filter(|_| good).unwrap_or(Value::Null);
        Heard::Asks(Asked { id: id.to_json(), tool: tool.map(Into::into), using, input })
    }

    fn item(&mut self, item: &Value, over: bool) -> Vec<Heard> {
        let (kind, id) = (text(item, "type"), of(item, "id"));
        let (tool, input) = match kind {
            "commandExecution" => ("Shell", command(item)),
            "fileChange" => ("Patch", patch(item)),
            "agentMessage" | "plan" if over => return vec![Heard::Line("agent", vec![("text", of(item, "text").clone())])],
            _ if PLAIN.split(' ').any(|plain| plain == kind) => return Vec::new(),
            _ => return vec![Heard::Wrong(format!("it used {kind}, which does not ask and was turned off"))],
        };
        let mut found = Vec::new();
        // Also one that did not say that it began.
        if self.uses.insert(text(item, "id").into(), input.clone()).is_none() {
            found.push(Heard::Line("tool", vec![("tool", word(tool)), ("id", id.clone()), ("input", input)]));
        }
        if over {
            let is = |status: &str| Value::Bool(text(item, "status") != status);
            let [text, code] = ["aggregatedOutput", "exitCode"].map(|name| of(item, name).clone());
            let how = [("id", id.clone()), ("error", is("completed")), ("ran", is("declined")), ("text", text), ("code", code)];
            found.push(Heard::Line("result", how.into()));
        }
        found
    }

    fn told(&mut self, method: &str, whole: &Value) -> Vec<Heard> {
        let said = of(whole, "params");
        if of(said, "threadId").text().is_some_and(|thread| thread != self.thread) {
            let other = || Heard::Wrong("another agent works in Codex, and that was turned off".into());
            return Vec::from_iter(method.starts_with("item/").then(other));
        }
        match method {
            "item/started" | "item/completed" => self.item(of(said, "item"), method == "item/completed"),
            "item/agentMessage/delta" => vec![Heard::Part(text(said, "delta").into())],
            "serverRequest/resolved" => vec![Heard::Gone(of(said, "requestId").to_json())],
            "turn/started" => {
                self.turn = text(of(said, "turn"), "id").into();
                if self.stops {
                    self.stop();
                }
                vec![Heard::Began]
            }
            "turn/completed" => {
                self.turn.clear();
                self.uses.clear();
                let why = of(of(of(said, "turn"), "error"), "message").text().map(note);
                why.into_iter().chain([Heard::Over]).collect()
            }
            "thread/tokenUsage/updated" => {
                let used = of(said, "tokenUsage");
                let one = |from: &str, name| of(of(used, from), name).clone();
                vec![Heard::Used(dict([
                    ("input", one("total", "inputTokens")),
                    ("output", one("total", "outputTokens")),
                    ("context", one("last", "totalTokens")),
                    ("window", of(used, "modelContextWindow").clone()),
                ]))]
            }
            "thread/settings/updated" if !self.holds(of(said, "threadSettings"), "sandboxPolicy") => {
                vec![Heard::Wrong("Codex changed what it asks for".into())]
            }
            _ => {
                let why = [of(said, "message"), of(said, "summary"), of(of(said, "error"), "message")];
                match why.into_iter().find_map(Value::text) {
                    Some(why) => vec![note(why)],
                    None if method.contains('/') => Vec::new(), // of the account, the servers and the rest
                    None => vec![unknown(whole)],
                }
            }
        }
    }
}

impl Channel for Codex {
    fn said(&mut self, said: &Value) -> Vec<Heard> {
        match (of(said, "id"), of(said, "method").text()) {
            (Value::Null, Some(method)) => self.told(method, said),
            (id, Some(method)) => vec![self.asks(id, method, of(said, "params"))],
            (id, None) => self.answered(id.text().unwrap_or_default(), said).unwrap_or_else(|why| vec![Heard::Wrong(why)]),
        }
    }

    fn say(&mut self, text: &str) -> Vec<u8> {
        self.stops = false;
        self.first = Some(text.into());
        if self.thread.is_empty() {
            let who = concat!(r#""clientInfo":{"name":"smff","title":"SMFF","version":""#, env!("CARGO_PKG_VERSION"), "\"}");
            self.ask("begin", "initialize", &format!(r#"{who},"capabilities":{{"experimentalApi":false}}"#));
        } else {
            self.begin_turn();
        }
        self.more()
    }

    fn interrupt(&mut self) -> Vec<u8> {
        self.stops = true;
        if !self.turn.is_empty() {
            self.stop();
        }
        self.more()
    }

    fn answer(&mut self, asked: &Asked, answer: &Answer) -> Vec<u8> {
        let said = match (&asked.tool, answer) {
            (None, _) => r#""error":{"code":-32601,"message":"SMFF does not know this request"}"#,
            (_, Answer::Yes(_)) => r#""result":{"decision":"accept"}"#,
            _ => r#""result":{"decision":"decline"}"#,
        };
        self.out += &format!("{{\"id\":{},{said}}}\n", asked.id);
        // A no has no place for its reason, so it goes in the same turn.
        if let (Answer::No(why), false) = (answer, self.turn.is_empty()) {
            let (thread, turn, why) = (&self.thread, &self.turn, word(why).to_json());
            let more = format!(r#""threadId":"{thread}","expectedTurnId":"{turn}","input":[{{"type":"text","text":{why}}}]"#);
            self.ask("reason", "turn/steer", &more);
        }
        self.more()
    }

    fn more(&mut self) -> Vec<u8> {
        std::mem::take(&mut self.out).into_bytes()
    }
}

#[cfg(test)]
#[path = "../tests/unit/codex.rs"]
mod tests;
