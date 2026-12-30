//! Inspect Git objects by id. Paths are bytes throughout, including in the attribute protocol.
use std::collections::HashSet;
use std::env;
use std::fs::{self, DirBuilder, File};
use std::io::{self, BufRead, BufReader, Read, Write};
use std::os::unix::fs::DirBuilderExt;
use std::path::Path;
use std::process::{Command, Stdio};

use base::error::{Found, Trouble, wrong};
use base::json::{self, Json, Value};
use base::text::{from_system, quoted};
use kernel::git_state::{Env, git_as, is_object_id};

const LIMIT: usize = 20_000;
const USAGE: &str = "Usage: pre-commit [--initial --candidate C | [--direct] --base B --candidate C]";
const ATTRS: [&str; 3] = ["linguist-generated", "generated", "token-limit-ignore"];

#[derive(Default)]
struct Options<'a> {
    base: Option<&'a str>,
    candidate: Option<&'a str>,
    direct: bool,
    initial: bool,
}

pub(super) fn run(args: &[String], running: Option<&str>) -> Found<u8> {
    let (root, args) = super::run_hooks::arguments(args, running)?;
    let mut options = Options::default();
    let mut words = args.iter().map(String::as_str);
    while let Some(word) = words.next() {
        let (key, inline) = word.split_once('=').map_or((word, None), |(k, v)| (k, Some(v)));
        match key {
            "--base" | "--candidate" => {
                let Some(value) = inline.or_else(|| words.next()).filter(|v| !v.trim().is_empty() && !v.starts_with("--")) else {
                    return wrong(USAGE);
                };
                let slot = if key == "--base" { &mut options.base } else { &mut options.candidate };
                if slot.replace(value).is_some() {
                    return wrong(USAGE);
                }
            }
            "--direct" if inline.is_none() => options.direct = true,
            "--initial" if inline.is_none() => options.initial = true,
            _ => return wrong(USAGE),
        }
    }
    if !matches!(
        (options.base, options.candidate, options.direct, options.initial),
        (None, None, false, false) | (Some(_), Some(_), _, false) | (None, Some(_), false, true)
    ) {
        return wrong(USAGE);
    }
    match check(&root, options) {
        Ok(()) => Ok(0),
        Err(e) => {
            let _ = writeln!(io::stderr(), "Commit blocked: {e}");
            Ok(1)
        }
    }
}

fn git(root: &Path, args: &[&str], input: Option<&[u8]>) -> Found<Vec<u8>> {
    let mut order = vec!["--no-replace-objects"];
    order.extend(args);
    let result = git_as(Env::Keep, root, &order, input, None)?;
    if !result.well() {
        return wrong(format!("git {} (exit {}): {}", args[0], result.code, from_system(&result.errors).trim()));
    }
    Ok(result.out)
}

fn revision(root: &Path, args: &[&str]) -> Found<String> {
    let out = git(root, args, None)?;
    let id = from_system(&out);
    if !is_object_id(id.trim()) {
        return wrong("Git did not give a commit id");
    }
    Ok(id.trim().to_owned())
}

struct Entry<'a> {
    name: &'a [u8],
    oid: &'a str,
    generated: bool,
}

fn incomplete() -> Trouble {
    Trouble::Other("incomplete or invalid answer from Git".into())
}

fn check(root: &Path, options: Options<'_>) -> Found<()> {
    let commit = |name| revision(root, &["rev-parse", "--verify", "--end-of-options", &format!("{name}^{{commit}}")]);
    let candidate = options.candidate.map(commit).transpose()?;
    let mut diff =
        vec!["diff", "--raw", "--no-abbrev", "--no-relative", "--no-renames", "--no-ext-diff", "--ignore-submodules=none", "-z"];
    let data = match (&candidate, options.base) {
        (None, _) => {
            if let Some(index) = env::var_os("GIT_INDEX_FILE")
                && !fs::metadata(root.join(index))?.is_file()
            {
                return wrong("GIT_INDEX_FILE is not a file");
            }
            diff.extend(["--cached", "--"]);
            git(root, &diff, None)?
        }
        (Some(tip), None) => git(root, &["ls-tree", "-rz", "--full-tree", tip], None)?,
        (Some(tip), Some(base)) => {
            let base = commit(base)?;
            let start = if options.direct { base } else { revision(root, &["merge-base", &base, tip])? };
            diff.extend([&start, tip, "--"]);
            git(root, &diff, None)?
        }
    };
    let mut fields = data.split_inclusive(|&b| b == 0).map(|field| field.strip_suffix(&[0]).ok_or_else(incomplete));
    let mut entries = Vec::new();
    while let Some(record) = fields.next() {
        let row = record?;
        let (header, name) = if options.initial {
            let tab = row.iter().position(|&b| b == b'\t').ok_or_else(incomplete)?;
            (&row[..tab], &row[tab + 1..])
        } else {
            (row, fields.next().ok_or_else(incomplete)??)
        };
        let header = std::str::from_utf8(header).map_err(|_| incomplete())?;
        let words: Vec<_> = header.split(' ').collect();
        let (mode, oid) = match words.as_slice() {
            ["160000", "commit", oid] if options.initial => ("160000", *oid),
            [mode @ ("100644" | "100755" | "120000"), "blob", oid] if options.initial => (*mode, *oid),
            [_, "000000", _, _, "D"] if !options.initial => continue,
            [_, mode, _, oid, "A" | "M" | "T"] if !options.initial => (*mode, *oid),
            _ => return wrong(format!("cannot inspect {}: {header}", quoted(&from_system(name)))),
        };
        if !is_object_id(oid) || name.is_empty() {
            return Err(incomplete());
        }
        if mode == "160000" {
            continue;
        }
        if !matches!(mode, "100644" | "100755" | "120000") {
            return Err(incomplete());
        }
        entries.push(Entry { name, oid, generated: false });
    }
    if entries.is_empty() {
        return Ok(());
    }
    attributes(root, candidate.as_deref(), &mut entries)?;
    // Batch by object id, so newlines and non-UTF8 paths never enter the line protocol.
    let mut requests = Vec::new();
    for entry in &entries {
        writeln!(requests, "{}", entry.oid)?;
    }
    // Stream the reply instead of retaining a complete repository in memory.
    let mut child = Command::new("git")
        .current_dir(root)
        .args(["--no-replace-objects", "cat-file", "--batch"])
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .spawn()?;
    let result = (|| {
        let mut input = child.stdin.take().ok_or_else(incomplete)?;
        let mut output = BufReader::new(child.stdout.take().ok_or_else(incomplete)?);
        let feed = std::thread::Builder::new().spawn(move || input.write_all(&requests))?;
        let inspected = inspect(&mut output, &entries);
        drop(output);
        inspected?;
        feed.join().map_err(|_| incomplete())??;
        Ok::<(), Trouble>(())
    })();
    if result.is_err() {
        let _ = child.kill();
    }
    let status = child.wait()?;
    result?;
    if !status.success() {
        return wrong(format!("git cat-file failed: {status}"));
    }
    Ok(())
}

fn grouped(value: usize) -> String {
    let mut digits = value.to_string();
    for at in (1..digits.len()).rev().skip(2).step_by(3) {
        digits.insert(at, ',');
    }
    digits
}

fn inspect(output: &mut impl BufRead, entries: &[Entry<'_>]) -> Found<()> {
    let mut failures = Vec::new();
    for entry in entries {
        let blob =
            take_blob(output, entry.oid).map_err(|e| Trouble::Other(format!("{}: {e}", quoted(&from_system(entry.name)))))?;
        if blob.len() > LIMIT && !entry.generated && !exempt(entry.name, &blob) {
            let hint = if entry.name == b"feature_list.json" { " (counted by feature only for a valid list)" } else { "" };
            let size = blob.len();
            failures.push(format!(
                "{}: {} bytes ({}.{:02} tokens){hint}",
                quoted(&from_system(entry.name)),
                grouped(size),
                grouped(size / 4),
                size % 4 * 25
            ));
        }
    }
    if !output.fill_buf()?.is_empty() {
        return Err(incomplete());
    }
    if !failures.is_empty() {
        return wrong(format!(
            "{}\nLimit: {LIMIT} bytes. Split code by responsibility or move sections to separate files. \
            Do not mark authored files as generated. Review with git diff --cached.",
            failures.join("\n")
        ));
    }
    Ok(())
}

pub(super) fn take_blob(rest: &mut impl BufRead, oid: &str) -> Found<Vec<u8>> {
    let mut header = String::new();
    rest.by_ref().take(128).read_line(&mut header)?;
    let Some(size) = header
        .strip_suffix('\n')
        .and_then(|s| s.strip_prefix(oid))
        .and_then(|s| s.strip_prefix(" blob "))
        .and_then(|n| n.parse::<u64>().ok())
    else {
        return wrong(format!("git cat-file: expected blob {oid}, got {header}"));
    };
    let mut blob = Vec::new();
    rest.by_ref().take(size).read_to_end(&mut blob)?;
    let mut newline = [0];
    rest.read_exact(&mut newline)?;
    if blob.len() as u64 != size || newline != *b"\n" {
        return Err(incomplete());
    }
    Ok(blob)
}

fn attributes(root: &Path, candidate: Option<&str>, entries: &mut [Entry<'_>]) -> Found<()> {
    let mut names = Vec::new();
    for entry in entries.iter() {
        names.extend(entry.name);
        names.push(0);
    }
    let mut args = vec!["check-attr", "--cached", "-z", "--stdin"];
    args.extend(ATTRS);
    let output = if let Some(tip) = candidate {
        // Git 2.38 has no check-attr --source. Never change the caller's index.
        let dir = env::temp_dir().join(format!("smff-index-{}", checks::turns::nonce()));
        DirBuilder::new().mode(0o700).create(&dir)?;
        let result = temporary_index(root, &dir, tip, &args, &names);
        fs::remove_dir_all(dir)?;
        result?
    } else {
        git(root, &args, Some(&names))?
    };
    let mut parts = output.split(|&b| b == 0);
    for entry in entries {
        for attr in ATTRS {
            if parts.next() != Some(entry.name) || parts.next() != Some(attr.as_bytes()) {
                return Err(incomplete());
            }
            let value = parts.next().ok_or_else(incomplete)?;
            entry.generated |= matches!(value, b"set" | b"true" | b"1");
        }
    }
    if parts.next() != Some(&[][..]) || parts.next().is_some() {
        return Err(incomplete());
    }
    Ok(())
}

fn temporary_index(root: &Path, dir: &Path, tip: &str, args: &[&str], names: &[u8]) -> Found<Vec<u8>> {
    let dir = dir.canonicalize()?;
    fs::write(dir.join("names"), names)?;
    let cmd = || {
        let mut git = Command::new("git");
        git.current_dir(root).env("GIT_INDEX_FILE", dir.join("index")).args([
            "--no-replace-objects",
            "-c",
            "core.hooksPath=/dev/null",
        ]);
        git
    };
    let read = cmd().args(["read-tree", tip]).output()?;
    if !read.status.success() {
        return wrong(format!("git read-tree failed: {}", from_system(&read.stderr)));
    }
    let out = cmd().args(args).stdin(File::open(dir.join("names"))?).output()?;
    if !out.status.success() {
        return wrong(format!("git check-attr failed: {}", from_system(&out.stderr)));
    }
    Ok(out.stdout)
}

fn exempt(name: &[u8], blob: &[u8]) -> bool {
    let leaf = name.rsplit(|&b| b == b'/').next().unwrap_or_default();
    let locks = ["package-lock.json", "npm-shrinkwrap.json", "pnpm-lock.yaml", "bun.lockb", "go.sum", ".terraform.lock.hcl"];
    let generated = [".lock", ".min.js", ".min.css", ".js.map", ".css.map", ".pb.go", "_pb2.py", "_pb2.pyi"];
    locks.iter().any(|s| leaf == s.as_bytes())
        || generated.iter().any(|s| leaf.ends_with(s.as_bytes()))
        || name.starts_with(b"progress/archive/") && name.ends_with(b".md")
        || blob.contains(&0)
        || blob[..8192].to_ascii_lowercase().split(|&b| b == b'\n').any(header)
        || (name == b".harness/installed.json" || name.ends_with(b"/.harness/installed.json")) && inventory(blob)
        || name == b"feature_list.json" && features(blob)
}

fn header(line: &[u8]) -> bool {
    fn trim(mut s: &[u8]) -> &[u8] {
        while let [b' ' | b'\t', rest @ ..] = s {
            s = rest;
        }
        s
    }
    let line = trim(line);
    let comments = ["//", "#", "/*", "*", "<!--", "--", ";"];
    let text = comments.iter().find_map(|s| line.strip_prefix(s.as_bytes())).map(trim).unwrap_or(line);
    let starts = |s: &[u8], prefix: &str| {
        s.strip_prefix(prefix.as_bytes())
            .is_some_and(|tail| tail.first().is_none_or(|b| !b.is_ascii_alphanumeric() && *b != b'_'))
    };
    if starts(text, "@generated")
        || starts(text, "<auto-generated")
        || starts(text, "code generated")
            && text.split(|&b| b == b'\r').next().is_some_and(|s| s.windows(11).any(|w| w == b"do not edit"))
    {
        return true;
    }
    let main = text.strip_prefix(b"this file is ").or_else(|| text.strip_prefix(b"this file was ")).unwrap_or(text);
    ["auto-generated", "autogenerated", "automatically generated", "generated by", "generated from"]
        .iter()
        .any(|s| starts(main, s))
}

// An inventory is exempt only if its bytes are precisely those of the installer.
fn inventory(blob: &[u8]) -> bool {
    fn sorted(value: &Value) -> bool {
        match value {
            Value::Dict(fields) => fields.windows(2).all(|pair| pair[0].0 < pair[1].0) && fields.iter().all(|(_, v)| sorted(v)),
            Value::List(items) => items.iter().all(sorted),
            _ => true,
        }
    }
    let Some(mut data) = std::str::from_utf8(blob).ok().and_then(json::parse) else { return false };
    let mut pretty = String::new();
    if !sorted(&data) || json::pretty(&data, 0, &mut pretty).is_err() {
        return false;
    }
    pretty.push('\n');
    if !pretty.is_ascii() || pretty.contains('\x7f') {
        use std::fmt::Write;
        let mut ascii = String::new();
        for unit in pretty.encode_utf16() {
            if unit < 127 {
                ascii.push(unit as u8 as char);
            } else if write!(ascii, "\\u{unit:04x}").is_err() {
                return false;
            }
        }
        pretty = ascii;
    }
    if pretty.as_bytes() != blob {
        return false;
    }
    let Value::Dict(ref mut fields) = data else { return false };
    let Some(at) = fields.iter().position(|(key, _)| key == "files") else { return false };
    let Value::Dict(files) = fields.remove(at).1 else { return false };
    // An update can leave many files for the person: their names are not text that somebody wrote.
    fields.retain(|(key, said)| {
        let is_name = |one: &Value| one.text().is_some_and(|name| name.chars().count() < 1000);
        !matches!(key.as_str(), "conflicts" | "unshipped") || !said.list().is_some_and(|all| all.iter().all(is_name))
    });
    let is_digest = |said: &Value| said.text().is_some_and(|s| s.len() == 64 && is_object_id(s));
    !files.is_empty()
        && data.to_json().len() < 1000
        && files.iter().all(|(name, entry)| {
            name.chars().count() < 1000
                && entry.get("accepted").is_none_or(is_digest)
                && entry.dict().is_some_and(|d| d.len() == 2 + usize::from(entry.get("accepted").is_some()))
                && matches!(entry.get("ownership").and_then(Value::text), Some("framework" | "seed"))
                && entry.get("sha256").is_some_and(|said| *said == Value::Null || is_digest(said))
        })
}

fn keys(value: &Value) -> usize {
    match value {
        Value::Dict(fields) => fields.len() + fields.iter().map(|(_, v)| keys(v)).sum::<usize>(),
        Value::List(items) => items.iter().map(keys).sum(),
        _ => 0,
    }
}

fn features(blob: &[u8]) -> bool {
    let Some(data) = std::str::from_utf8(blob).ok().and_then(json::parse) else { return false };
    let Some(rows) = data.get("features").and_then(Value::list) else { return false };
    let mut ids = HashSet::new();
    for row in rows {
        for field in ["id", "name", "status"] {
            let Some(text) = row.get(field).and_then(Value::text).filter(|s| !s.trim().is_empty()) else { return false };
            if field == "id" && !ids.insert(text) {
                return false;
            }
        }
    }
    // The parser coalesces repeated keys. Count the original keys, and charge each row
    // its original bytes, including its leading comma and indentation.
    let (mut depth, mut count, mut opening, mut end) = (0, 0, 0, 0);
    let mut inside = false;
    let mut bytes = blob.iter().enumerate();
    while let Some((at, byte)) = bytes.next() {
        match byte {
            b'"' => {
                for (i, b) in bytes.by_ref() {
                    if *b == b'"' && blob[at..i].iter().rev().take_while(|&&c| c == b'\\').count() % 2 == 0 {
                        if depth == 1 {
                            inside = json::parse_bytes(&blob[at..=i]).as_ref().and_then(Value::text) == Some("features")
                                && blob[i + 1..].trim_ascii_start().starts_with(b":");
                        }
                        break;
                    }
                }
            }
            b':' => count += 1,
            b'N' | b'I' => return false, // NaN and Infinity are not JSON
            b'[' | b'{' => {
                if inside && depth == 1 {
                    opening = at + 1;
                    end = opening;
                }
                depth += 1;
            }
            b']' | b'}' => {
                depth -= 1;
                if inside && depth == 2 {
                    if at + 1 - end > LIMIT {
                        return false;
                    }
                    end = at + 1;
                }
                if depth == 1 {
                    inside = false;
                }
            }
            _ => (),
        }
    }
    !rows.is_empty() && count == keys(&data) && opening > 0 && blob.len() - end + opening <= LIMIT
}
