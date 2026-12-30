//! One request per connection, with Python-compatible headers and HTTP/1.0 answers.
use std::borrow::Cow;
use std::io::{self, BufRead, Read};

use crate::json::{Value, parse};
use crate::text::decoded;

/// Bytes of the first line, and of each header.
const LINE: usize = 65536;
pub const SECRET: &str = "X-Panel-Secret";
pub const MAX_BODY: usize = 64 * 1024;
/// Lines of headers, with the empty one.
const LINES: usize = 100;

/// A request that is whole.
#[derive(Debug, PartialEq)]
pub struct Request {
    pub method: String,
    pub address: String,
    /// The answer has no first line nor headers: HTTP/0.9 has none.
    pub is_bare: bool,
    pub headers: Vec<(String, String)>,
}

#[derive(Debug, PartialEq)]
pub enum Asked {
    Whole(Request),
    /// It is broken, and is answered with this code.
    Refused(u16),
    /// Nothing is answered: it is empty, or of a protocol without the headers that say who asks.
    Nothing,
}

impl Request {
    pub fn is_ours(&self, host: &str) -> bool {
        let origins = self.all("Origin");
        self.all("Host") == [host] && (origins.is_empty() || origins == [format!("http://{host}")])
    }

    /// The values of a header.
    pub fn all(&self, name: &str) -> Vec<&str> {
        let own = self.headers.iter().filter(|(known, _)| known.eq_ignore_ascii_case(name));
        own.map(|(_, value)| value.as_str()).collect()
    }
}

/// As in panel_actions.JSON, the quotes around UTF-8 are independently optional.
fn json_type(kind: &str) -> bool {
    let Some((kind, charset)) = kind.split_once(';') else { return kind.eq_ignore_ascii_case("application/json") };
    let charset = charset.trim_start_matches(crate::chars::is_space).to_ascii_lowercase();
    kind.trim_end_matches(crate::chars::is_space).eq_ignore_ascii_case("application/json")
        && matches!(charset.as_str(), "charset=utf-8" | "charset=\"utf-8\"" | "charset=\"utf-8" | "charset=utf-8\"")
}

/// Only read the body after checking all credentials and framing. Keep the
/// very same buffered reader that read the headers (it can hold the body).
pub fn post(request: &Request, host: &str, secret: &str, from: &mut impl Read) -> Result<Value, u16> {
    if !request.is_ours(host) {
        return Err(403);
    }
    if !matches!(request.address.as_str(), "/look" | "/act") {
        return Err(405);
    }
    if request.all("Origin").is_empty()
        || !matches!(request.all(SECRET).as_slice(), [given] if crate::secret::is_same(given.as_bytes(), secret.as_bytes()))
    {
        return Err(403);
    }
    if !matches!(request.all("Content-Type").as_slice(), [kind] if json_type(kind)) {
        return Err(415);
    }
    let sizes = request.all("Content-Length");
    let [size] = sizes.as_slice() else { return Err(411) };
    if !request.all("Transfer-Encoding").is_empty() || size.is_empty() || !size.bytes().all(|b| b.is_ascii_digit()) {
        return Err(411);
    }
    let length = size.parse::<usize>().ok().filter(|n| size.len() <= 9 && *n <= MAX_BODY).ok_or(413u16)?;
    let mut body = vec![0; length];
    from.read_exact(&mut body).map_err(|_| 400u16)?;
    std::str::from_utf8(&body).ok().and_then(parse).filter(|v| v.dict().is_some()).ok_or(400)
}

/// A line with its end; None when it is longer than the limit.
fn line(from: &mut impl BufRead) -> io::Result<Option<Vec<u8>>> {
    let mut said = Vec::new();
    from.take(LINE as u64 + 1).read_until(b'\n', &mut said)?;
    Ok(Some(said).filter(|said| said.len() <= LINE))
}

fn latin(said: &[u8]) -> String {
    said.iter().map(|&byte| byte as char).collect()
}

/// The two numbers of `HTTP/1.1`.
fn version(said: &str) -> Option<(u64, u64)> {
    let number = |part: &str| (part.len() <= 10 && part.bytes().all(|one| one.is_ascii_digit())).then(|| part.parse().ok())?;
    let (one, two) = said.strip_prefix("HTTP/")?.split_once('.')?;
    Some((number(one)?, number(two)?))
}

/// The headers, as Python takes them: a line that is no header ends them.
fn headers(said: &str) -> Vec<(String, String)> {
    let mut found: Vec<(String, String)> = Vec::new();
    let mut is_open = false;
    let said = said.replace("\r\n", "\n").replace('\r', "\n");
    let lines: Vec<&str> = said.split('\n').collect();
    for line in &lines[..lines.len() - 1] {
        if line.starts_with([' ', '\t']) {
            if let Some((_, value)) = found.last_mut().filter(|_| is_open) {
                value.push('\n');
                value.push_str(line);
            }
            continue;
        }
        is_open = false;
        if line.starts_with("From ") {
            continue;
        }
        let Some((name, value)) = line.split_once(':').filter(|(name, _)| name.bytes().all(|one| (33..=126).contains(&one)))
        else {
            break;
        };
        if !name.is_empty() {
            is_open = true;
            found.push((name.into(), value.into()));
        }
    }
    for (_, value) in &mut found {
        *value = value.trim_start_matches([' ', '\t', '\r', '\n']).trim_end_matches(['\r', '\n']).into();
    }
    found
}

pub fn read(from: &mut impl BufRead) -> io::Result<Asked> {
    let Some(first) = line(from)? else { return Ok(Asked::Refused(414)) };
    let first = latin(&first);
    let is_space = |one: char| matches!(one, '\t'..='\r' | '\u{1c}'..=' ' | '\u{85}' | '\u{a0}');
    let words: Vec<&str> = first.split(is_space).filter(|word| !word.is_empty()).collect();
    let (method, address) = match words[..] {
        [] => return Ok(Asked::Nothing),
        ["GET", _] => return Ok(Asked::Nothing),
        [_] | [_, _] => return Ok(Asked::Refused(400)),
        [method, address, .., last] => match version(last) {
            None => return Ok(Asked::Refused(400)),
            Some((2.., _)) => return Ok(Asked::Refused(505)),
            Some(_) if words.len() > 3 => return Ok(Asked::Refused(400)),
            Some(_) => (method, address),
        },
    };
    let address = if address.starts_with("//") { format!("/{}", address.trim_start_matches('/')) } else { address.into() };
    let (mut said, mut count) = (Vec::new(), 0);
    loop {
        let Some(line) = line(from)? else { return Ok(Asked::Refused(431)) };
        count += 1;
        if count > LINES {
            return Ok(Asked::Refused(431));
        }
        said.extend_from_slice(&line);
        if matches!(&line[..], b"" | b"\n" | b"\r\n") {
            break;
        }
    }
    let is_bare = words[2] == "HTTP/0.9";
    Ok(Asked::Whole(Request { method: method.into(), address, is_bare, headers: headers(&latin(&said)) }))
}

/// Whether the part of an address that names a machine is one that Python takes.
fn is_machine(said: &str) -> bool {
    if said.contains('[') != said.contains(']') {
        return false;
    }
    let machine = said.rsplit_once('@').map_or(said, |(_, machine)| machine);
    if !said.contains('[') {
        return true;
    }
    let Some((name, port)) = machine.strip_prefix('[').and_then(|rest| rest.split_once(']')) else { return false };
    let is_future = |rest: &str| {
        rest.split_once('.').is_some_and(|(version, rest)| {
            !version.is_empty() && version.bytes().all(|one| one.is_ascii_hexdigit()) && !rest.is_empty()
        })
    };
    let is_sixth = || {
        let (address, scope) = name.split_once('%').map_or((name, None), |(address, scope)| (address, Some(scope)));
        address.parse::<std::net::Ipv6Addr>().is_ok() && scope.is_none_or(|scope| !scope.is_empty() && !scope.contains('%'))
    };
    (port.is_empty() || port.starts_with(':')) && name.strip_prefix('v').map_or_else(is_sixth, is_future)
}

/// The path and the query of an address; None for one that is none.
pub fn split(address: &str) -> Option<(&str, &str)> {
    let mut rest = address.trim_start_matches(|one: char| one <= ' ');
    if let Some((scheme, after)) = rest.split_once(':') {
        let is_part = |one: u8| one.is_ascii_alphanumeric() || matches!(one, b'+' | b'-' | b'.');
        if scheme.starts_with(|one: char| one.is_ascii_alphabetic()) && scheme.bytes().all(is_part) {
            rest = after;
        }
    }
    if let Some(after) = rest.strip_prefix("//") {
        let end = after.find(['/', '?', '#']).unwrap_or(after.len());
        is_machine(&after[..end]).then_some(())?;
        rest = &after[end..];
    }
    let rest = rest.split('#').next().unwrap_or_default();
    Some(rest.split_once('?').unwrap_or((rest, "")))
}

/// `%41` as the letter that it is. The bytes between two letters that are not ASCII are one text.
fn plain(said: &str) -> String {
    let said = said.replace('+', " ");
    let (mut found, mut bytes, mut left) = (String::new(), Vec::new(), said.chars());
    while let Some(one) = left.next() {
        if !one.is_ascii() {
            found.push_str(&decoded(&std::mem::take(&mut bytes)));
            found.push(one);
            continue;
        }
        let code = left.as_str().get(..2).filter(|code| one == '%' && code.bytes().all(|one| one.is_ascii_hexdigit()));
        match code.and_then(|code| u8::from_str_radix(code, 16).ok()) {
            Some(byte) => {
                bytes.push(byte);
                left.nth(1);
            }
            None => bytes.push(one as u8),
        }
    }
    found.push_str(&decoded(&bytes));
    found
}

/// The first value of a name in a query.
pub fn value(query: &str, name: &str) -> Option<String> {
    query
        .split('&')
        .map(|part| part.split_once('=').unwrap_or((part, "")))
        .find(|(known, _)| plain(known) == name)
        .map(|(_, value)| plain(value))
}

pub fn reason(code: u16) -> Cow<'static, str> {
    Cow::Borrowed(match code {
        200 => "OK",
        400 => "Bad Request",
        403 => "Forbidden",
        404 => "Not Found",
        405 => "Method Not Allowed",
        409 => "Conflict",
        411 => "Length Required",
        413 => "Content Too Large",
        415 => "Unsupported Media Type",
        414 => "URI Too Long",
        431 => "Request Header Fields Too Large",
        500 => "Internal Server Error",
        505 => "HTTP Version Not Supported",
        _ => "",
    })
}

/// A time as a header has it: `Mon, 21 Dec 2025 12:00:00 GMT`.
pub fn date(at: i64) -> String {
    use crate::clock::{DAY, civil};
    let (day, second) = (at.div_euclid(DAY), at.rem_euclid(DAY));
    let (year, month, date) = civil(day);
    let name = &"ThuFriSatSunMonTueWed"[day.rem_euclid(7) as usize * 3..][..3];
    let month = &"JanFebMarAprMayJunJulAugSepOctNovDec"[(month as usize - 1) * 3..][..3];
    format!("{name}, {date:02} {month} {year:04} {:02}:{:02}:{:02} GMT", second / 3600, second / 60 % 60, second % 60)
}

#[cfg(test)]
#[path = "../tests/unit/http.rs"]
mod tests;
