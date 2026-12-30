//! The panel reads a small, single-line header. Everything after it is the author's Markdown.
use std::env;
use std::path::Path;

use base::chars::{is_printable, is_space};
use base::error::{Found, Trouble, wrong};
use base::files::{LIST, MANIFEST};
use base::json;
use base::text::{lines, squeezed, strip, word_of};
use kernel::safe_fs::{self, Name};

use super::LIMIT;
use crate::telemetry;

#[derive(Default, PartialEq)]
pub(super) struct Header<'a> {
    pub title: Option<&'a str>,
    pub by: Option<&'a str>,
    pub feature: Option<&'a str>,
    pub ask: Option<&'a str>,
}

pub(super) struct Document {
    pub slug: String,
    pub text: String,
}

pub(super) fn line(s: &str) -> String {
    squeezed(&s.replace(|c| !is_printable(c), " "))
}

fn heading(body: &str) -> Option<String> {
    let mut fence = None;
    for row in lines(body).map(strip) {
        if row.starts_with("```") || row.starts_with("~~~") {
            let marker = row.as_bytes()[0];
            if fence.is_none() {
                fence = Some(marker);
            } else if fence == Some(marker) {
                fence = None;
            }
        } else if fence.is_none() {
            let rest = row.trim_start_matches('#');
            if (1..=6).contains(&(row.len() - rest.len())) && rest.starts_with(is_space) {
                let title = line(&rest.replace(['*', '`'], ""));
                if !title.is_empty() {
                    return Some(title);
                }
            }
        }
    }
    None
}

// Keep common accented letters useful in file names. The title itself retains its full alphabet.
fn slug(title: &str) -> String {
    let mut out = String::new();
    for c in title.chars().flat_map(char::to_lowercase) {
        let c = match c {
            'à' | 'á' | 'â' | 'ã' | 'ä' | 'å' => 'a',
            'ç' | 'ć' | 'č' => 'c',
            'è' | 'é' | 'ê' | 'ë' | 'ě' => 'e',
            'ì' | 'í' | 'î' | 'ï' => 'i',
            'ñ' | 'ń' => 'n',
            'ò' | 'ó' | 'ô' | 'õ' | 'ö' => 'o',
            'ś' | 'š' => 's',
            'ù' | 'ú' | 'û' | 'ü' => 'u',
            'ý' | 'ÿ' => 'y',
            'ź' | 'ž' => 'z',
            _ if !c.is_ascii() => continue,
            _ => c,
        };
        if c.is_ascii_alphanumeric() {
            out.push(c);
        } else if !out.is_empty() && !out.ends_with('-') {
            out.push('-');
        }
        if out.len() == 60 {
            break;
        }
    }
    if out.is_empty() { "report".into() } else { out.trim_end_matches('-').into() }
}

impl Header<'_> {
    pub fn document(&self, root: &Path, bytes: &[u8], fallback: &str, order: Option<&str>) -> Found<Document> {
        let bytes = bytes.strip_prefix(b"\xef\xbb\xbf").unwrap_or(bytes);
        let body = nonempty(bytes, "report")?;
        let title = self.title.map(line).filter(|s| !s.is_empty()).or_else(|| heading(body)).unwrap_or_else(|| line(fallback));
        let title = if title.is_empty() { "report" } else { &title };
        let by = self
            .by
            .map(line)
            .filter(|s| !s.is_empty())
            .or_else(|| env::var("HARNESS_AGENT").ok().map(|s| line(&s)).filter(|s| !s.is_empty()))
            .unwrap_or_else(telemetry::agent);
        let feature = line(self.feature.unwrap_or_default());
        let ask = line(self.ask.unwrap_or_default());
        if ask.chars().count() > 2000 {
            return wrong("the question has more than 2000 characters. Put the rest in the text");
        }
        let order = line(order.unwrap_or_default());
        let mut text = String::from("---\n");
        for (field, value, limit) in
            [("title", title, 200), ("by", &by, 100), ("feature", &feature, 100), ("ask", &ask, 2000), ("order", &order, 100)]
        {
            if !value.is_empty() {
                text.push_str(field);
                text.push_str(": ");
                text.extend(value.chars().take(limit));
                text.push('\n');
            }
        }
        text.push_str("---\n");
        if text.len() + body.len() > LIMIT {
            return wrong("a report has at most 512 KB with its header");
        }
        text.push_str(body);
        let slug = slug(title);
        without_keys(root, &text, &slug)?;
        Ok(Document { slug, text })
    }
}

/// A shorter value of the environment is no key, and is in any text.
const SHORTEST: usize = 8;

/// Whether what follows the name of a key gives one, and not `...`, `<yours>`, `$NAME`, nothing, or a sentence.
fn given(rest: &str) -> bool {
    let around = ['\'', '"', '`', ' ', '\t'];
    let rest = rest.trim_start_matches(around);
    let Some(said) = rest.strip_prefix([':', '=']) else { return false };
    let said = said.trim_start_matches(around);
    let value = said.split(|c: char| c.is_whitespace() || around.contains(&c)).next().unwrap_or_default();
    !value.is_empty()
        && !value.starts_with(['.', '…', '<', '$', '{', '*'])
        && (rest.starts_with('=') || value.len() >= SHORTEST && value.contains(|c: char| c.is_ascii_digit()))
}

/// Check the final text, including defaults and fields, without ever printing a match.
/// A configured token is private even when sending events is disabled.
pub(super) fn without_keys(root: &Path, text: &str, slug: &str) -> Found<()> {
    let manifest = safe_fs::read(root, &Name::new(MANIFEST)?, Some(LIST))?;
    let settings = manifest
        .as_deref()
        .map(|bytes| {
            json::parse_bytes(bytes)
                .filter(|v| v.dict().is_some())
                .ok_or_else(|| Trouble::Other("cannot read the project settings".into()))
        })
        .transpose()?;
    let token =
        settings.as_ref().and_then(|v| v.get("telemetry")).and_then(|v| v.get("posthog")).and_then(|v| v.get("token_env"));
    let custom = match token {
        None => "POSTHOG_API_KEY",
        Some(value) => value
            .text()
            .filter(|v| !v.is_empty() && !v.contains(['=', '\0']))
            .ok_or_else(|| Trouble::Other("invalid telemetry token_env".into()))?,
    };
    for (name, value) in env::vars_os() {
        if (name == custom || name == "API_KEY" || name.as_encoded_bytes().ends_with(b"_API_KEY"))
            && let Some(key) = value.to_str().filter(|s| s.len() >= SHORTEST)
            && (text.contains(key) || slug.contains(key))
        {
            return wrong("remove the key before saving this text");
        }
    }
    let lower = text.to_ascii_lowercase();
    if lower.contains("private key-----")
        || ["api_key", "api-key", "api key"].iter().any(|label| lower.split(label).skip(1).any(given))
        || lower.contains("x-panel-secret:")
        || lower.split("127.0.0.1:").skip(1).any(|s| s.trim_start_matches(|c: char| c.is_ascii_digit()).starts_with("/#"))
    {
        return wrong("remove the key before saving this text");
    }
    Ok(())
}

pub(super) fn nonempty<'a>(bytes: &'a [u8], what: &str) -> Found<&'a str> {
    let text = std::str::from_utf8(bytes).map_err(|_| Trouble::Other(format!("the {what} is not UTF-8")))?;
    if strip(text).is_empty() {
        return wrong(format!("the {what} is empty"));
    }
    Ok(text)
}

pub(super) fn answer(bytes: &[u8]) -> Found<&str> {
    if bytes.len() > LIMIT {
        return wrong("an answer has at most 512 KB");
    }
    nonempty(bytes, "answer")
}

/// Match both panels. Only the first ask field in a complete header is a question.
pub(super) fn asks(report: &str) -> bool {
    let head = &report[..report.floor_char_boundary(report.len().min(16384))];
    head.split_once("\n---\n")
        .and_then(|(header, _)| header.strip_prefix("---\n"))
        .and_then(|fields| fields.split('\n').find_map(|s| s.strip_prefix("ask:")))
        .is_some_and(|s| word_of(s, 2000).is_some())
}
