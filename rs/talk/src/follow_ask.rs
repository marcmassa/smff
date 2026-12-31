//! What who follows a talk does with a question: it shows it, gives its answer to the CLI and keeps both.
use base::json::Value;
use held::record::{of, or_null, word};

use super::{Follow, Why};
use crate::ask::{Answer, Asked, Now};
use crate::channel::Fields;
use crate::may::Verdict;

/// What Claude Code says of a command that it did not run: a hook or a rule refused it, it was not understood, or the turn was stopped.
const REFUSED: [&str; 6] =
    ["SMFF", "PreToolUse:", "<tool_use_error>", "Permission ", "this works with a permission", "[Request interrupted"];

impl Follow<'_> {
    /// `asked`: whether the question is still to be kept, for nobody saw it.
    pub(super) fn answered(&mut self, asked: &Asked, answer: &Answer, new: bool) {
        self.pipes.give.extend(self.channel.answer(asked, answer));
        let no = match answer {
            Answer::Yes(_) => None,
            Answer::No(why) | Answer::Ends(why) => Some(("text", word(why))),
        };
        if new {
            let what = or_null(asked.tool.as_ref());
            self.keep("question", vec![("what", what), ("input", asked.input.clone()), ("id", word(&asked.id))]);
        }
        let mut fields = vec![("id", word(&asked.id)), ("yes", Value::Bool(no.is_none()))];
        fields.extend(no);
        self.keep("answer", fields);
    }

    /// What was decided of a new request.
    pub(super) fn now(&mut self, now: Now, person: bool) {
        match now {
            // What the permission covers has its own line, that of the tool.
            Now::Answer(asked, answer @ Answer::Yes(_)) if !person => {
                self.pipes.give.extend(self.channel.answer(&asked, &answer));
            }
            Now::Answer(asked, answer) => self.answered(&asked, &answer, !person),
            Now::Waits => {
                self.again();
                let view = self.asks.newest();
                let [what, id] = ["tool", "id"].map(|name| of(&view, name).clone());
                self.keep("question", vec![("what", what), ("id", id), ("asked", view)]);
            }
        }
        self.show();
    }

    /// The question that waits is in the record, for the page.
    pub(super) fn show(&mut self) {
        let question = self.asks.shown();
        let state = match (&question, self.now.works) {
            (_, false) => return,
            (Value::Null, _) => "works",
            _ => "asks",
        };
        if *self.record.get("question") != question || self.record.get("state").text() != Some(state) {
            self.set([("question", question), ("state", word(state))]);
        }
    }

    pub(super) fn refuse_all(&mut self, why: &str) {
        for asked in self.asks.over(None) {
            self.answered(&asked, &Answer::Ends(why.into()), false);
        }
        self.show();
    }

    /// The CLI does not wait for these any more.
    pub(super) fn gone(&mut self, id: Option<&str>) {
        for asked in self.asks.over(id) {
            let why = word("the CLI does not ask it any more");
            self.keep("answer", vec![("id", word(asked.id)), ("yes", Value::Bool(false)), ("text", why)]);
        }
        self.show();
    }

    /// A tool that ran, and that nobody allowed here: another hook, or a rule, let it pass. Then the talk ends.
    pub(super) fn uses(&mut self, kind: &str, fields: &Fields) {
        let field = |name| fields.iter().find(|(one, _)| *one == name).map(|(_, said)| said);
        let is = |name| field(name).is_some_and(Value::is_true);
        let Some(id) = field("id").and_then(Value::text) else { return };
        if let ("tool", Some(tool)) = (kind, field("tool").and_then(Value::text)) {
            // Claude Code asks again for some of what the hook lets pass, and not for all.
            let said = field("input").map(|input| self.asks.verdict(tool, input));
            if said != Some(Verdict::Pass) {
                self.now.uses.insert(id.into(), (tool.into(), matches!(said, Some(Verdict::Ask(_)))));
            }
        } else if kind == "result"
            && let Some((tool, asks)) = self.now.uses.remove(id)
            && let text = field("text").and_then(Value::text).unwrap_or_default()
            // One that failed can have done something before. `ran` says it, and without it what was asked or refused did not run.
            && (!is("error")
                || is("ran")
                || asks && tool == "Bash" && field("ran").is_none() && self.now.stop.is_none() && !self.asks.came(id) && !REFUSED.iter().any(|one| text.starts_with(one)))
            && self.asks.unasked(&tool, id)
        {
            let why = format!("{tool} ran, and it was not asked here: a hook or a setting of yours lets it pass");
            self.now.end = Some(Why::Wrong(why));
        }
    }
}
