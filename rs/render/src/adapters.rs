//! What each CLI gets: all of it in memory. Nothing here writes.
use base::digest::sha256;
use base::error::{Found, Trouble, wrong};
use base::json::{Value, parse};
use base::text::utf8;
use kernel::inventory::plain_path;

use crate::context::Context;
use crate::owned::{CODEX_MARK, OLD_ENTRY};
use crate::project::{Project, json, list, needed, of, put, text};
use crate::record::Files;
use crate::template::{Scope, fill};

pub const CLIS: [&str; 6] = ["opencode", "gemini-cli", "claude-code", "cursor", "codex", "antigravity"];
const EDIT_MARK: &str = "on-edit";

#[derive(Default)]
pub struct Plan {
    /// (path, content), each path once.
    pub files: Vec<(String, Vec<u8>)>,
    /// Folders where a file that SMFF generated, and that has none of these names, is left over.
    pub folders: Vec<(String, Vec<String>)>,
    /// Generated files that are not made any more, and why.
    pub retired: Vec<(String, String)>,
    pub warned: Vec<String>,
}

struct Making<'a> {
    project: &'a Project,
    context: &'a Context,
    cli: &'a str,
    plan: Plan,
}

/// All that the render of a CLI would write now. `known` is what the record has for it.
pub fn plan(project: &Project, context: &Context, cli: &str, known: &Files) -> Found<Plan> {
    let there = |cli: &str| project.root.join(".agents/adapters").join(cli).is_dir();
    if !there(cli) {
        let others: Vec<&str> = CLIS.into_iter().filter(|cli| there(cli)).collect();
        return wrong(format!(
            "there is no adapter for '{cli}'. There are: {}. For another CLI, read .agents/BOOTSTRAP.md",
            others.join(", ")
        ));
    }
    let mut making = Making { project, context, cli, plan: Plan::default() };
    match cli {
        "opencode" => making.opencode()?,
        "gemini-cli" => making.gemini()?,
        "claude-code" => making.claude()?,
        "cursor" => making.cursor()?,
        "codex" => making.codex()?,
        "antigravity" => making.antigravity(known)?,
        _ => return wrong(format!("no adapter for '{cli}'")),
    }
    Ok(making.plan)
}

impl Making<'_> {
    /// Every file of a plan enters here: its name comes from the manifest, and cannot leave the project.
    fn file(&mut self, name: String, content: &str) -> Found<()> {
        plain_path(&text(&name)).map_err(|_| Trouble::Other(format!("{name} is not a path of the project")))?;
        let Some(content) = utf8(content) else {
            return wrong(format!("{name} would have half a character: look at the manifest"));
        };
        let content = content.into_owned().into_bytes();
        match self.plan.files.iter_mut().find(|(known, _)| *known == name) {
            Some(found) => found.1 = content,
            None => self.plan.files.push((name, content)),
        }
        Ok(())
    }

    fn template(&mut self, name: &str) -> Found<Option<String>> {
        let name = format!(".agents/adapters/{}/{name}", self.cli);
        let found = self.project.text(&name)?;
        if found.is_none() {
            self.plan.warned.push(format!("WARN: {name} is missing, and what it makes is left out"));
        }
        Ok(found)
    }

    fn single(&mut self, template: &str, name: &str) -> Found<()> {
        let Some(said) = self.template(template)? else { return Ok(()) };
        self.file(name.into(), &fill(&said, &Scope::new(&self.context.values))?)
    }

    /// One file for each entry, by `_template.<ext>.tmpl`; what is left of an entry that went is known by its folder.
    fn many(&mut self, templates: &str, entries: &str, alias: &str, folder: &str, prefix: &str) -> Found<()> {
        let at = format!(".agents/adapters/{}/{templates}", self.cli);
        let extension = |name: &String| {
            let found = name.strip_prefix("_template.")?.strip_suffix(".tmpl")?;
            (!found.is_empty() && found.bytes().all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())).then(|| found.to_owned())
        };
        let extensions: Vec<String> = self.project.names(&at)?.iter().filter_map(extension).collect();
        if extensions.is_empty() {
            self.plan.warned.push(format!("WARN: {at} has no _template.<ext>.tmpl, and what it makes is left out"));
            return Ok(());
        }
        let (context, mut keep) = (self.context, Vec::new());
        let all = Scope::new(&context.values);
        for extension in extensions {
            let Some(template) = self.template(&format!("{templates}/_template.{extension}.tmpl"))? else { continue };
            for entry in context.list(entries) {
                let name = format!("{prefix}{}.{extension}", needed(entry, "name", "an entry")?);
                self.file(format!("{folder}/{name}"), &fill(&template, &all.with("item", entry).with(alias, entry))?)?;
                keep.push(name);
            }
        }
        self.plan.folders.push((folder.into(), keep));
        Ok(())
    }

    fn opencode(&mut self) -> Found<()> {
        let context = self.context;
        let (mut agents, mut commands) = (Vec::new(), Vec::new());
        for role in context.list("subagents") {
            let name = needed(role, "name", "a role")?;
            let file = needed(role, "role_file", "the role")?;
            let Some(description) = role.get("description") else { return wrong(format!("the role {name} has no description")) };
            let soul = role.get("soul_section").and_then(Value::text).unwrap_or_default();
            let prompt = format!(
                "You are `{name}`. Your complete role is defined in `{file}` — read that file FIRST and follow it strictly.{soul}"
            );
            let mut agent = vec![
                ("mode".into(), role.get("mode").cloned().unwrap_or_else(|| text("subagent"))),
                ("description".into(), description.clone()),
                ("prompt".into(), text(prompt)),
            ];
            if let Some(files) = context.get("steering_per_agent").get(name) {
                agent.push(("instructions".into(), files.clone()));
            }
            let merged = Some(context.get("implementer_permission")).filter(|said| name == "implementer" && said.is_true());
            if let Some(permission) = merged.or_else(|| role.get("permission")) {
                agent.push(("permission".into(), permission.clone()));
            }
            put(&mut agents, name, Value::Dict(agent));
        }
        for command in context.list("commands") {
            let name = needed(command, "name", "a command")?;
            let Some(description) = command.get("description") else {
                return wrong(format!("the command {name} has no description"));
            };
            let body = command.get("inline").cloned().unwrap_or(Value::Null);
            put(&mut commands, name, Value::Dict(vec![("description".into(), description.clone()), ("template".into(), body)]));
        }
        let instructions = [context.list("instructions"), context.list("steering_global")].concat();
        let mut config = vec![
            ("$schema".into(), text("https://opencode.ai/config.json")),
            ("instructions".into(), Value::List(instructions)),
            ("skills".into(), Value::Dict(vec![("paths".into(), context.get("skills_paths").clone())])),
            ("agent".into(), Value::Dict(agents)),
            ("command".into(), Value::Dict(commands)),
        ];
        let default = context.get("default_agent");
        if default.is_true() {
            config.push(("default_agent".into(), default.clone()));
        }
        self.file("opencode.json".into(), &(json(&Value::Dict(config))? + "\n"))
    }

    fn gemini(&mut self) -> Found<()> {
        self.single("GEMINI.md.tmpl", "GEMINI.md")?;
        self.many("gemini-commands", "commands", "command", ".gemini/commands", "")
    }

    fn cursor(&mut self) -> Found<()> {
        self.single("cursor-rule.md.tmpl", ".cursor/rules/harness-sdd.mdc")?;
        self.many("cursor-commands", "commands", "command", ".cursor/commands", "harness-")
    }

    fn claude(&mut self) -> Found<()> {
        // Claude Code reads AGENTS.md only where there is no CLAUDE.md. One of the team stays (S2).
        let entry = self.project.root.join("CLAUDE.md");
        let to_the_map = entry.canonicalize().is_ok_and(|real| real == self.project.root.join("AGENTS.md"));
        if entry.is_file() && !to_the_map {
            let said = String::from_utf8_lossy(&self.project.bytes("CLAUDE.md")?.unwrap_or_default()).into_owned();
            if said.starts_with(OLD_ENTRY) && !entry.is_symlink() {
                self.plan.retired.push(("CLAUDE.md".into(), "AGENTS.md is now the entry file for Claude Code".into()));
            } else if !said.contains("@AGENTS.md") {
                let why = "WARN: CLAUDE.md is the project's own file; left as it is. Claude Code does not read AGENTS.md until it has a \
                           line `@AGENTS.md`";
                self.plan.warned.push(why.into());
            }
        }
        self.many("claude-agents", "subagents", "subagent", ".claude/agents", "")?;
        self.many("claude-commands", "commands", "command", ".claude/commands", "")?;
        self.settings()?;
        for name in self.project.names(".agents/adapters/claude-code/claude-workflows")? {
            // They are scripts, and not templates: no header can go before their `meta`.
            if name.ends_with(".js")
                && let Some(script) = self.project.text(&format!(".agents/adapters/claude-code/claude-workflows/{name}"))?
            {
                self.file(format!(".claude/workflows/{name}"), &script)?;
            }
        }
        Ok(())
    }

    /// With `insight`, also the hooks that record sessions, after those that are there.
    fn settings(&mut self) -> Found<()> {
        const NAME: &str = "claude-settings.json.tmpl";
        const HOOKS: &str = "agent-hooks.json.tmpl";
        let Some(said) = self.template(NAME)? else { return Ok(()) };
        let mut said = fill(&said, &Scope::new(&self.context.values))?;
        if self.project.has_module("insight")?
            && let Some(more) = self.template(HOOKS)?
        {
            let (Some(Value::Dict(mut settings)), Some(Value::Dict(more))) = (parse(&said), parse(&more)) else {
                return wrong(format!("{NAME} or {HOOKS} of claude-code is not a JSON object"));
            };
            let Some(Value::Dict(mut hooks)) = settings.iter().find(|(name, _)| name == "hooks").map(|(_, hooks)| hooks.clone())
            else {
                return wrong(format!("{NAME} of claude-code has no hooks"));
            };
            let before = Value::Dict(hooks.clone());
            for (event, entries) in &more {
                let Some(entries) = entries.list() else {
                    return wrong(format!("{HOOKS} of claude-code: {event} is not a list"));
                };
                put(&mut hooks, event, Value::List([list(&before, event)?, entries].concat()));
            }
            put(&mut settings, "hooks", Value::Dict(hooks));
            said = json(&Value::Dict(settings))? + "\n";
        }
        self.file(".claude/settings.json".into(), &said)
    }

    /// What is at the place of a file of hooks: whether anything is, and its text if it is a file and no link.
    fn hooks(&self, name: &str) -> Found<(bool, Option<String>)> {
        let place = self.project.root.join(name);
        let Some(there) = kernel::look::entry(&place)? else { return Ok((false, None)) };
        let said = if there.is_file() { self.project.bytes(name)? } else { None };
        Ok((true, said.map(|said| String::from_utf8_lossy(&said).into_owned())))
    }

    fn codex(&mut self) -> Found<()> {
        const NAME: &str = ".codex/hooks.json";
        let (there, said) = self.hooks(NAME)?;
        let ours = said.as_ref().is_some_and(|said| said.contains(CODEX_MARK));
        if !self.project.has_module("insight")? {
            if ours {
                self.plan.retired.push((NAME.into(), "it needs the module 'insight', which is not installed".into()));
            }
            return Ok(());
        }
        let Some(template) = self.template("hooks.json.tmpl")? else { return Ok(()) };
        if ours || !there {
            if !there {
                self.plan.warned.push(format!("NOTE: Codex runs {NAME} only after you trust it there with /hooks"));
            }
            return self.file(NAME.into(), &fill(&template, &Scope::new(&self.context.values))?);
        }
        let wanted = parse(&template).ok_or_else(|| of("hooks.json.tmpl of codex", &Trouble::Other("it is not JSON".into())))?;
        let theirs = said.and_then(|said| parse(&said)).and_then(|said| said.get("hooks").cloned()).unwrap_or(Value::Null);
        let has = |event: &str| theirs.get(event).is_some_and(|said| base::json::Json::to_json(said).contains("on-agent"));
        let lacks: Vec<&(String, Value)> =
            wanted.get("hooks").and_then(Value::dict).unwrap_or_default().iter().filter(|(event, _)| !has(event)).collect();
        if let Some((_, entries)) = lacks.first() {
            let hook = entries.list().and_then(|one| one.first()?.get("hooks")?.list()?.first()?.get("command")?.text());
            let events: Vec<&str> = lacks.iter().map(|(event, _)| event.as_str()).collect();
            self.plan.warned.push(format!(
                "WARN: {NAME} is the project's own file; left as it is. To record its agents, add to {} the command\n        {}",
                events.join(", "),
                hook.unwrap_or_default()
            ));
        }
        Ok(())
    }

    /// Its file has no header that tells a person not to edit it. So it is SMFF's only while it is as this computer wrote it, or
    /// has the same bytes: a changed one is of who changed it (S2).
    fn antigravity(&mut self, known: &Files) -> Found<()> {
        const NAME: &str = ".agents/hooks.json";
        let (there, said) = self.hooks(NAME)?;
        let Some(template) = self.template("hooks.json.tmpl")? else { return Ok(()) };
        let whole = fill(&template, &Scope::new(&self.context.values))?;
        let as_written = |said: &String| *said == whole || known.get(NAME) == Some(&sha256(said.as_bytes()));
        if !there || said.as_ref().is_some_and(as_written) {
            return self.file(NAME.into(), &whole);
        }
        let more = if said.is_some_and(|said| said.contains(EDIT_MARK)) {
            "It has the edit checks already".to_owned()
        } else {
            format!(
                "To run the edit checks, add to PostToolUse the command\n        ./.agents/bootstrap.sh {EDIT_MARK} --hook-input --reply-json"
            )
        };
        self.plan.warned.push(format!("WARN: {NAME} is the project's own file; left as it is. {more}"));
        Ok(())
    }
}
