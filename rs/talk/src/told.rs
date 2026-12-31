//! What the panel tells the follower, by its standard input: a line of JSON for each thing that the person does.
use base::chars::{is_mark, is_printable};
use base::error::{Found, wrong};
use base::json::{Value, parse_bytes};
use base::text::utf8;
use held::record::of;

use crate::{ask::Said, text};

/// Bytes of a message, and of a line, where each one can take six.
const TEXT: usize = 512 * 1024;
pub const LINE: usize = 6 * TEXT + 1024;

#[derive(Debug, PartialEq)]
pub enum Told {
    /// `now`: without waiting for the end of the turn.
    Say {
        text: String,
        now: bool,
        /// What goes before the first one, which the person saw.
        given: String,
    },
    /// Of one that waits, by its number: it is not sent, or it is sent now.
    TakeBack(i64),
    Now(i64),
    /// To the question that has this digest.
    Answer(Said),
    /// Ends the turn, and the talk stays open.
    Stop,
    /// Ends the CLI, and the talk can be continued.
    Rest,
}

impl Told {
    pub fn read(line: &[u8]) -> Found<Self> {
        let Some(said) = parse_bytes(line) else { return wrong("what the panel said is not JSON") };
        let number =
            || if let Value::Int(number) = of(&said, "number") { Ok(*number) } else { wrong("which message is not said") };
        match of(&said, "do").text() {
            Some("say") => {
                let [text, given] = ["text", "given"].map(|name| text(&said, name).to_owned());
                check(&text)?;
                if !given.is_empty() {
                    check(&given)?;
                }
                Ok(Self::Say { text, now: of(&said, "now").is_true(), given })
            }
            Some("take-back") => number().map(Self::TakeBack),
            Some("now") => number().map(Self::Now),
            Some("answer") => {
                let text = text(&said, "text").to_owned();
                // A yes is only a yes: anything else that is not a no is not known.
                let (Some(digest), Value::Bool(yes)) = (of(&said, "digest").text(), of(&said, "yes")) else {
                    return wrong("the answer does not say to what, or whether it is yes or no");
                };
                if text.len() > TEXT || text.contains('\0') || utf8(&text).is_none() {
                    return wrong("the reason is not a text, or it is too long");
                }
                let talk = *of(&said, "talk") == Value::Bool(true);
                Ok(Self::Answer(Said { digest: digest.into(), yes: *yes, text, answers: of(&said, "answers").clone(), talk }))
            }
            Some("stop") => Ok(Self::Stop),
            Some("rest") => Ok(Self::Rest),
            _ => wrong("what the panel said is not known"),
        }
    }
}

fn check(text: &str) -> Found<()> {
    if text.len() > TEXT {
        return wrong(format!("the message has more than {} KB", TEXT / 1024));
    }
    // What is not seen, a CLI may take away.
    match text.chars().find(|one| is_printable(*one) && *one != ' ' && !is_mark(*one)) {
        Some(first @ ('/' | '!')) => {
            wrong(format!("the message begins with `{first}`: a CLI can take it as a command of its own. Write a word before it"))
        }
        Some(_) if !text.contains('\0') && utf8(text).is_some() => Ok(()),
        _ => wrong("the message is empty, or it is not a text"),
    }
}
