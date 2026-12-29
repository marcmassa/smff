//! Give Git two private, fixed names, outside both repositories. No config,
//! text conversion, external diff, inherited Git environment or pager.
use std::fs::{self, DirBuilder};
use std::path::PathBuf;
use std::process::Command;

use crate::bridge;
use crate::panel_git::execute;
use crate::text::{literal, path, visible};
use crate::trouble::{Found, wrong};

struct Aside(PathBuf);
impl Drop for Aside {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn escaped(bytes: &[u8]) -> String {
    use std::fmt::Write;
    let mut text = String::new();
    for chunk in bytes.utf8_chunks() {
        literal(&mut text, chunk.valid());
        for byte in chunk.invalid() {
            write!(text, "\\x{byte:02x}").unwrap();
        }
    }
    visible(&text, true)
}

pub(super) fn compare(root: &str, ours: &[u8], smff: &[u8]) -> Found<String> {
    let project = path(root).canonicalize()?;
    let parent = std::env::temp_dir().canonicalize()?;
    if parent.starts_with(&project) {
        return wrong("the temporary directory is inside the project");
    }
    let place = parent.join(crate::secret::token(20)?);
    let mut builder = DirBuilder::new();
    #[cfg(unix)]
    std::os::unix::fs::DirBuilderExt::mode(&mut builder, 0o700);
    builder.create(&place)?;
    let aside = Aside(place);
    fs::write(aside.0.join("project"), ours)?;
    fs::write(aside.0.join("smff"), smff)?;
    // Commands reports success as a boolean. Translate exactly 0 and 1
    // inside its bounded group. No shell argument comes from a project.
    const DIFF: &str = "git --no-pager -c core.attributesFile=/dev/null -c core.autocrlf=false \
        diff --no-index --no-ext-diff --no-textconv --no-color --text -U3 -- project smff; test $? -le 1";
    let mut cmd = Command::new("/bin/sh");
    cmd.env_clear()
        .env("PATH", bridge::listed_paths(root, &[project])?)
        .env("LC_ALL", "C")
        .env("GIT_CONFIG_GLOBAL", "/dev/null")
        .env("GIT_CONFIG_NOSYSTEM", "1")
        .env("GIT_ATTR_NOSYSTEM", "1")
        .env("GIT_CEILING_DIRECTORIES", parent)
        .env("GIT_ALLOW_PROTOCOL", "")
        .env("GIT_NO_LAZY_FETCH", "1")
        .current_dir(&aside.0)
        .args(["-c", DIFF]);
    let (ok, bytes, err) = execute(cmd, "git diff", 20)?;
    if !ok {
        let message = crate::text::decoded(&err);
        let line = message.lines().find(|line| !line.trim().is_empty()).unwrap_or("git diff fails");
        return wrong(crate::text::clean(line.strip_prefix("fatal: ").or_else(|| line.strip_prefix("error: ")).unwrap_or(line)));
    }
    Ok(bytes.windows(2).position(|p| p == b"@@").map_or_else(String::new, |at| escaped(&bytes[at..])))
}

#[cfg(test)]
mod tests {
    #[test]
    fn show_bytes_and_controls() {
        assert_eq!(super::escaped(b"\xff\xe2\x80\xae\r\n"), "\\xff<U+202E>␍\n");
    }
}
