//! The words of `order`.
use base::error::{Found, wrong};
use base::text::quoted;
use kernel::events::Kind;

use crate::cli::Cli;
use crate::record::{May, limit, word};

pub const USAGE: &str =
    "usage: order --cli=claude|codex --may=read|write [--folder=<folder>] [--minutes=<n>] [--feature=<ID> | --new-feature]
       order --resume=<id> [--may=read|write] [--minutes=<n>]
       order --stop=<id>
Also --json, --shown and --until-closed=<fd>. The text of an order comes by standard input. See docs/orders.md.
";

#[derive(Debug, Default)]
pub struct Asked {
    root: Option<String>,
    folder: Option<String>,
    pub cli: Option<Cli>,
    pub may: Option<May>,
    pub minutes: Option<f64>,
    pub feature: Option<String>,
    pub new: bool,
    pub resume: Option<String>,
    pub stop: Option<String>,
    pub panel: Option<i32>,
    /// The first line of the input is what the person was shown.
    pub shown: bool,
    pub json: bool,
    pub help: bool,
}

impl Asked {
    pub fn read(args: &[String]) -> Found<Self> {
        let (mut asked, mut left) = (Self::default(), args.iter());
        while let Some(arg) = left.next() {
            let (name, value) = arg.split_once('=').map_or((arg.as_str(), None), |(name, value)| (name, Some(value)));
            let flag = match name {
                "--new-feature" => &mut asked.new,
                "--shown" => &mut asked.shown,
                "--json" => &mut asked.json,
                "--help" | "-h" => &mut asked.help,
                _ => {
                    let value =
                        value.or_else(|| left.as_slice().first().map(String::as_str).filter(|next| !next.starts_with('-')));
                    if !arg.contains('=') {
                        left.next();
                    }
                    asked.take(name, value)?;
                    continue;
                }
            };
            if value.is_some() {
                return wrong(format!("{name} takes no value"));
            }
            *flag = true;
        }
        if !asked.help {
            asked.agree()?;
        }
        Ok(asked)
    }

    fn take(&mut self, name: &str, value: Option<&str>) -> Found<()> {
        let bad = |what: &str| wrong(format!("{}: {what}", quoted(name)));
        let text = value.unwrap_or_default();
        match name {
            _ if text.is_empty() => return bad("it is not an option of order, or it needs a value"),
            "--root" => self.root = Some(text.into()),
            "--folder" => self.folder = Some(text.into()),
            "--cli" => self.cli = Some(Cli::new(text)?),
            "--may" if text == "read" => self.may = Some(May::Read),
            "--may" if text == "write" => self.may = Some(May::Write),
            "--may" => return bad("say read or write"),
            "--minutes" => self.minutes = Some(limit(text.trim().parse().unwrap_or(f64::NAN))?),
            "--feature" if !Kind::Word.holds(&word(text)) => return bad("this is not the name of a feature"),
            "--feature" => self.feature = Some(text.into()),
            "--resume" => self.resume = Some(text.into()),
            "--stop" => self.stop = Some(text.into()),
            "--until-closed" => match text.parse() {
                Ok(handle) => self.panel = Some(handle),
                Err(_) => return bad("this is not the number of a handle"),
            },
            _ => return bad("it is not an option of order"),
        }
        Ok(())
    }

    fn agree(&self) -> Found<()> {
        let begins = self.resume.is_none() && self.stop.is_none();
        if begins != self.cli.is_some() || begins && self.may.is_none() || self.resume.is_some() && self.stop.is_some() {
            return wrong("give --cli and --may, or --resume, or --stop");
        }
        if self.new && (!begins || self.may != Some(May::Write) || self.feature.is_some()) {
            return wrong(
                "--new-feature needs --may=write, and goes with neither --feature nor --resume: a continued one stays what it was",
            );
        }
        if !begins && self.feature.is_some() {
            return wrong("--feature is only for an order that begins: a continued one keeps its own");
        }
        Ok(())
    }

    pub fn folder(&self) -> &str {
        self.folder.as_deref().or(self.root.as_deref()).unwrap_or(".")
    }
}
