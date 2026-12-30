//! A report and its one reply are local documents. Neither goes to listeners or to the approval workflow.
use std::env;
use std::io::{self, Read, Write};
use std::path::{Path, PathBuf};
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::text::{path, visible};
use signal_hook::{consts::SIGINT, flag};

mod markdown;
mod store;

use markdown::Header;
use store::Reports;

const LIMIT: usize = 512 * 1024;
const HELP: &str = "report <file> [--title T] [--by WHO] [--feature ID] [--ask Q [--wait [--minutes N]]]
report --answer=ID [--project F] < text
report --read-answer=ID
Waits up to 30 minutes by default, at most 1440. An answer approves no spec.";

enum Action<'a> {
    Leave(PathBuf, Header<'a>, Option<f64>),
    Answer(&'a str),
    Read(&'a str),
    Help,
}

fn options(args: &[String]) -> Found<(PathBuf, Action<'_>)> {
    let (mut root, mut project) = (".", None);
    let (mut file, mut answer, mut read) = (None, None, None);
    let (mut wait, mut minutes, mut positional) = (false, None, false);
    let mut header = Header::default();
    let mut args = args.iter().map(String::as_str);
    while let Some(word) = args.next() {
        if positional || !word.starts_with('-') || word == "-" {
            if file.replace(word).is_some() {
                return wrong("report: give only one file");
            }
            continue;
        }
        match word {
            "--" => positional = true,
            "--help" | "-h" => return Ok((path(root), Action::Help)),
            "--wait" => wait = true,
            _ => {
                let (key, inline) = word.split_once('=').map_or((word, None), |(k, v)| (k, Some(v)));
                let value = inline
                    .or_else(|| args.next().filter(|v| !v.starts_with("--")))
                    .ok_or_else(|| Trouble::Other("report: expected an option value".into()))?;
                match key {
                    "--root" => root = value,
                    "--project" => project = Some(value),
                    "--title" => header.title = Some(value),
                    "--feature" | "--feature-id" => header.feature = Some(value),
                    "--by" => header.by = Some(value),
                    "--ask" => header.ask = Some(value),
                    "--answer" => answer = Some(value),
                    "--read-answer" => read = Some(value),
                    "--minutes" => {
                        let Ok(n) = value.trim().parse::<f64>() else { return wrong("report: expected a number of minutes") };
                        if !(n > 0.0 && n <= 1440.0) {
                            return wrong("report: --minutes must be over 0 and at most 1440");
                        }
                        minutes = Some(n);
                    }
                    _ => return wrong("report: unknown option"),
                }
            }
        }
    }
    if wait && markdown::line(header.ask.unwrap_or_default()).is_empty() || minutes.is_some() && !wait {
        return wrong("report: --wait needs a question with --ask and --minutes needs --wait");
    }
    if file.is_none() && header != Header::default() {
        return wrong("report: an answer has only its text");
    }
    let action = match (file, answer, read) {
        (Some(input), None, None) => Action::Leave(path(input), header, wait.then_some(minutes.unwrap_or(30.0))),
        (None, Some(id), None) => Action::Answer(id),
        (None, None, Some(id)) => Action::Read(id),
        _ => return wrong("report: give a file, or --answer, or --read-answer"),
    };
    Ok((path(project.unwrap_or(root)), action))
}

fn later(id: &str, why: &str) -> Found<u8> {
    writeln!(io::stderr(), "report: {why}. To read the answer later run ./.agents/bootstrap.sh report --read-answer={id}")?;
    Ok(3)
}

fn show(answer: &str) -> Found<u8> {
    let mut out = io::stdout().lock();
    out.write_all(answer.as_bytes())?;
    if !answer.ends_with('\n') {
        out.write_all(b"\n")?;
    }
    out.flush()?;
    writeln!(io::stderr(), "report: this answer approves no spec. Approval is a separate action by the person.")?;
    Ok(0)
}

fn wait(reports: &Reports, id: &str, held: &std::fs::File, minutes: f64, interrupted: &AtomicBool) -> Found<u8> {
    writeln!(io::stdout(), "report: waiting for the answer to {id}, {minutes} minutes at most")?;
    io::stdout().flush()?;
    let end = Instant::now() + Duration::from_secs_f64(minutes * 60.0);
    loop {
        if interrupted.load(Ordering::Relaxed) {
            return later(id, "interrupted");
        }
        // A writer may have the folder. Leave it free to finish and try again on the next tick.
        match reports.read(id, Some(held)) {
            Ok(Some(answer)) => return show(&answer),
            Ok(None) | Err(Trouble::Late(_)) => (),
            Err(error) => return Err(error),
        }
        let left = end.saturating_duration_since(Instant::now());
        if left.is_zero() {
            return later(id, &format!("nobody answered in {minutes} minutes"));
        }
        std::thread::sleep(left.min(Duration::from_secs(1)));
    }
}

fn perform(root: &Path, action: Action<'_>) -> Found<u8> {
    let order = env::var_os("SMFF_ORDER").filter(|v| !v.is_empty());
    match action {
        Action::Help => writeln!(io::stdout(), "{HELP}")?,
        Action::Read(id) => {
            store::check_id(id)?;
            return match Reports::at(root)?.read(id, None)? {
                Some(answer) => show(&answer),
                None => later(id, "it has no answer yet"),
            };
        }
        Action::Answer(id) => {
            if order.is_some() {
                return wrong("this is inside an order and only the person answers");
            }
            store::check_id(id)?;
            let mut answer = Vec::new();
            io::stdin().take(LIMIT as u64 + 1).read_to_end(&mut answer)?;
            let text = markdown::answer(&answer)?;
            let reports = Reports::at(root)?;
            markdown::without_keys(root, text, "")?;
            reports.answer(id, text)?;
            writeln!(io::stdout(), "report: the answer to {id} is kept. An answer approves no spec.")?;
        }
        Action::Leave(input, header, minutes) => {
            let order =
                order.as_ref().map(|s| s.to_str().ok_or_else(|| Trouble::Other("SMFF_ORDER is not UTF-8".into()))).transpose()?;
            let body = store::source(&input)?;
            let fallback = input.file_stem().and_then(|s| s.to_str()).unwrap_or("report");
            let reports = Reports::at(root)?;
            let doc = header.document(root, &body, fallback, order)?;
            let waits = minutes.is_some() && order.is_none();
            let interrupted = Arc::new(AtomicBool::new(false));
            // Install before publication. A reader can send Ctrl-C as soon as the path is printed.
            if waits {
                flag::register(SIGINT, Arc::clone(&interrupted))?;
            }
            let (id, held) = reports.leave(&doc, waits)?;
            writeln!(io::stdout(), "report: {}", reports.path(&id).display())?;
            io::stdout().flush()?;
            if let Some(minutes) = minutes {
                if let Some(held) = held {
                    return wait(&reports, &id, &held, minutes, &interrupted);
                }
                return later(
                    &id,
                    "inside an order nobody waits. End with your question and the person answers by continuing it",
                );
            }
        }
    }
    Ok(0)
}

/// What a header may take.
const HEADER: usize = 4096;

/// The final text of an order is a report without a question, cut if with its header it would be too long. The caller records the
/// returned file name.
pub fn keep_order_report(root: &Path, text: &[u8], cli: &str, feature: Option<&str>, order: &str) -> Found<String> {
    let header = Header { by: Some(cli), feature, ..Header::default() };
    let reports = Reports::at(root)?;
    let mut end = text.len().min(LIMIT - HEADER);
    while end < text.len() && end > 0 && text[end] & 0xc0 == 0x80 {
        end -= 1; // not in the middle of a character
    }
    let doc = header.document(root, &text[..end], &format!("Answer of {cli}"), Some(order))?;
    let (id, _) = reports.leave(&doc, false)?;
    Ok(format!("{id}.md"))
}

pub(super) fn run(args: &[String]) -> Found<u8> {
    let (root, action) = options(args)?;
    match perform(&root, action) {
        Ok(code) => Ok(code),
        Err(error) => {
            let _ = writeln!(io::stderr(), "[FAIL] report: {}", visible(error.said(), false));
            Ok(1)
        }
    }
}
