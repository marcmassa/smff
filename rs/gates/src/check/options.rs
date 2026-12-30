//! The words of `check.sh`.
use base::error::{Found, wrong};

#[derive(Debug, Default)]
pub struct Options {
    /// Its launcher gives it. It is never one of the environment (G10).
    pub root: String,
    /// The private folder of a run that `check.sh` started itself.
    pub inside: Option<String>,
    /// `all`, `py`, `ts`, `go` or `spec`.
    pub mode: &'static str,
    /// The last `--*-only`, as it was written.
    pub only: Option<String>,
    pub group: Option<String>,
    pub fresh: bool,
    pub full: bool,
    pub quiet: bool,
    pub plain: bool,
}

const MODES: [(&str, &str); 4] = [("--py-only", "py"), ("--ts-only", "ts"), ("--go-only", "go"), ("--spec-only", "spec")];

impl Options {
    pub fn of(args: &[String]) -> Found<Self> {
        let mut found = Self { root: ".".into(), mode: "all", ..Self::default() };
        let mut words = args.iter().map(String::as_str);
        let mut place = None;
        while let Some(word) = words.next() {
            match word {
                "--group" => match words.next() {
                    Some(name) if !name.is_empty() && !name.starts_with("--") => found.group = Some(name.into()),
                    _ => return wrong("check.sh: --group needs the name of a group"),
                },
                "--root" | "--inside" => {
                    let Some(value) = words.next().filter(|value| !value.is_empty()) else {
                        return wrong(format!("check.sh: {word} needs a folder"));
                    };
                    if word == "--root" { found.root = value.into() } else { found.inside = Some(value.into()) }
                }
                // Nothing is shorter without it since the checks have an output of their own.
                "--verbose" => (),
                "--fresh" => found.fresh = true,
                "--full" => found.full = true,
                "--quiet" => found.quiet = true,
                "--no-color" => found.plain = true,
                _ => {
                    let Some(at) = MODES.iter().position(|(name, _)| *name == word) else {
                        return wrong(format!("check.sh: unknown option: {word} (see the usage at the top of check.sh)"));
                    };
                    // Of two, the last one of that list counts, wherever it was written.
                    place = place.max(Some(at));
                    found.only = Some(word.into());
                }
            }
        }
        if found.group.is_some() && found.only.is_some() {
            return wrong("check.sh: --group does not go with --py-only, --ts-only, --go-only or --spec-only");
        }
        if let Some(at) = place {
            found.mode = MODES[at].1;
        }
        Ok(found)
    }

    /// Whether it can be a proof: a part of the checks proves nothing, and takes nothing away.
    pub fn whole(&self) -> bool {
        self.only.is_none() && self.group.is_none()
    }
}

/// The same words without the folder of the project.
pub fn without_root(args: &[String]) -> impl Iterator<Item = &str> {
    let mut words = args.iter().map(String::as_str);
    std::iter::from_fn(move || {
        let mut word = words.next()?;
        while word == "--root" {
            words.next();
            word = words.next()?;
        }
        Some(word)
    })
}
