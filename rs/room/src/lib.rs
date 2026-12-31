use crate::busy::{Busy, Context};
use crate::git::{Entry, Git, State, unknown};
use crate::tree::{Id, Tree, admin_recent};
use base::digest::sha256;
use base::error::{Found, wrong};
use base::json::{Json, Value};
use base::text::{path, visible};
use desk::dict;
use orders::copies::shared;
use std::collections::HashSet;
use std::env;
use std::io::{self, Write};
use std::path::{Path, PathBuf};

mod busy;
mod free;
mod git;
mod tree;
mod watch;

pub use watch::{answer, pause, resume};

struct Project {
    entries: Vec<Entry>,
    common: PathBuf,
    line: Option<String>,
}

impl Project {
    fn at(root: &Path) -> Found<Self> {
        let (root, common) = shared(&root.canonicalize()?)?;
        let git = Git::at(&root)?;
        let entries = git.list()?;
        let line = if root == entries[0].path { git.line()? } else { Git::at(&entries[0].path)?.line()? };
        Ok(Self { entries, common, line })
    }
    fn context(&self) -> Found<Context> {
        Context::with_starts(&self.entries[0].path, &self.common, watch::starts())
    }
    fn busy(&self, ctx: &Context) -> Found<Busy> {
        Busy::read(&self.common, &self.entries[0].path, ctx)
    }
    fn measure(&self, entry: &Entry, ctx: &Context, busy: Option<&Busy>, seen: &mut HashSet<Id>, ours: bool) -> Copy {
        let mut copy = Copy::default();
        if self.inspect(entry, ctx, busy, seen, ours, &mut copy).is_err() {
            copy.stays = Some("unknown");
            copy.keeps = copy.stays;
            copy.tree.partial = true;
        }
        copy
    }
    fn inspect(
        &self,
        entry: &Entry,
        ctx: &Context,
        busy: Option<&Busy>,
        seen: &mut HashSet<Id>,
        ours: bool,
        copy: &mut Copy,
    ) -> Found<()> {
        let root = &entry.path;
        if entry.invalid || !root.symlink_metadata()?.is_dir() || root.canonicalize()? != *root {
            return Err(unknown());
        }
        let git = Git::at(root)?;
        let main = root == &self.entries[0].path;
        let admin = git.admin(&self.common, main)?;
        let tree = &mut copy.tree;
        tree.walk(root, ctx.since, seen)?;
        tree.nested.extend(
            self.entries.iter().filter(|e| e.path != *root).filter_map(|e| e.path.strip_prefix(root).ok().map(PathBuf::from)),
        );
        copy.state = git.state(&admin, &entry.head)?;
        tree.classify(&git, root, &copy.state)?;
        copy.joined = git.joined(self.line.as_deref(), &entry.head)?;
        if tree.partial {
            return Err(unknown());
        }
        let busy = busy.ok_or_else(unknown)?;
        copy.who = busy.who(root).to_vec();
        copy.keeps = busy.why(ctx, &self.common, root, ours)?;
        if entry.locked {
            copy.keeps = Some("locked")
        }
        if !tree.nested.is_empty() {
            copy.state.block = Some("nested");
            if tree.builds.is_empty() && copy.keeps.is_none() {
                copy.keeps = Some("nested")
            }
        }
        if env::current_exe()?.strip_prefix(root).is_ok_and(|rel| tree.builds.contains(rel)) {
            copy.keeps = Some("program")
        }
        copy.stays = if main {
            Some("main")
        } else if let Some(reason) = copy.keeps.or(copy.state.block) {
            Some(reason)
        } else if !copy.state.only.is_empty() {
            Some("only-here")
        } else if self.line.is_none() {
            Some("unknown")
        } else if tree.recent || root.join(".git").symlink_metadata()?.modified()? > ctx.since || admin_recent(&admin, ctx.since)?
        {
            Some("recent")
        } else {
            None
        };
        copy.digest = sha256(
            format!(
                "{:?}{:?}{:?}{:?}{:?}{:?}{:?}{:?}",
                entry.path, entry.head, entry.branch, copy.joined, copy.state.changes, tree.items, tree.builds, tree.ignored
            )
            .as_bytes(),
        );
        Ok(())
    }
}

#[derive(Default)]
struct Copy {
    tree: Tree,
    state: State,
    joined: bool,
    who: Vec<String>,
    stays: Option<&'static str>,
    keeps: Option<&'static str>,
    digest: String,
}

impl Copy {
    fn json(&self, entry: &Entry, limit: usize) -> Value {
        let tree = &self.tree;
        let ignored = &tree.ignored;
        dict!(
            "path" => entry.path.to_str(), "branch" => entry.branch.as_deref(),
            "size" => tree.size, "builds" => tree.bytes, "folders" => tree.folders.clone(),
            "joined" => self.joined, "changes" => &self.state.changes[..],
            "ignored" => &ignored[..ignored.len().min(limit)], "ignoredCount" => ignored.len(),
            "more" => tree.partial, "stays" => self.stays, "keeps" => self.keeps,
            "only" => &self.state.only[..], "sessions" => &self.who[..],
            "selected" => self.stays.is_none() && self.joined && ignored.is_empty(), "digest" => &self.digest
        )
    }

    fn show(&self, out: &mut impl Write, entry: &Entry) -> Found<()> {
        writeln!(
            out,
            "{} ({}) {}{} bytes, {} of builds, joined: {}",
            visible(&entry.path.to_string_lossy(), false),
            visible(entry.branch.as_deref().unwrap_or("detached"), false),
            if self.tree.partial { "at least " } else { "" },
            self.tree.size,
            self.tree.bytes,
            self.joined
        )?;
        writeln!(
            out,
            "  copy: {}, builds: {}, digest: {}",
            self.stays.unwrap_or("free"),
            self.keeps.unwrap_or("free"),
            self.digest
        )?;
        for (kind, items) in [
            ("change", &self.state.changes),
            ("ignored", &self.tree.ignored),
            ("only here", &self.state.only),
            ("session", &self.who),
        ] {
            for item in items {
                writeln!(out, "  {kind}: {}", visible(item, false))?;
            }
        }
        Ok(())
    }
}

fn inventory(project: &Project, ctx: &Context, mut show: impl FnMut(&Entry, &Copy, u64) -> Found<()>) -> Found<u64> {
    let busy = project.busy(ctx).ok();
    let mut seen = HashSet::new();
    let mut total = 0;
    for entry in &project.entries {
        let copy = project.measure(entry, ctx, busy.as_ref(), &mut seen, false);
        total += copy.tree.total;
        show(entry, &copy, total)?;
    }
    Ok(total)
}

fn list(project: &Project, ctx: &Context, json: bool, out: &mut impl Write) -> Found<()> {
    let mut copies = vec![];
    let total = inventory(project, ctx, |entry, copy, _| {
        if json {
            copies.push(copy.json(entry, usize::MAX))
        } else {
            copy.show(out, entry)?;
            out.flush()?
        }
        Ok(())
    })?;
    if json {
        writeln!(out, "{}", dict!("copies"=>copies, "total"=>total).to_json())?;
    } else {
        writeln!(out, "Total: {total} bytes")?
    }
    Ok(())
}

static PAGES: std::sync::OnceLock<String> = std::sync::OnceLock::new();

pub fn serve(command: &str, args: &[String], pages: &[u8]) -> Option<Found<u8>> {
    (command == "room").then(|| {
        PAGES.get_or_init(|| sha256(pages));
        run(args)
    })
}

const USAGE: &str =
    "usage: room [--root P] [--json] [--free COPY --shown DIGEST [--with-ignored] | --builds COPY --shown DIGEST]";

fn run(args: &[String]) -> Found<u8> {
    rustix::process::setpriority_process(None, 19).map_err(std::io::Error::from)?;
    if let [flag, root, mode] = args
        && flag == "--root"
        && mode == "--observe"
    {
        return watch::observe(&path(root));
    }
    let (root, json, request) = options(args, ordered())?;
    report(Project::at(&root)?, json, request)
}

fn ordered() -> bool {
    [orders::MARK, "SMFF_TALK"].iter().any(|name| env::var_os(name).is_some_and(|s| !s.is_empty()))
}

pub fn command(name: &str, root: &str, copy: &str, digest: &str, ignored: &str) -> Result<Vec<String>, &'static str> {
    if ordered() {
        return Err("order");
    }
    let flag = match name {
        "room-free" => "--free",
        "room-builds" => "--builds",
        _ => return Err("action"),
    };
    if !Path::new(copy).is_absolute() || !Path::new(root).is_absolute() || !matches!(ignored, "yes" | "no") {
        return Err("value");
    }
    let mut args = ["room", "--root", root, "--json", flag, copy, "--shown", digest].map(String::from).to_vec();
    if ignored == "yes" {
        args.push("--with-ignored".into());
    }
    options(&args[1..], false).map_err(|_| "value")?;
    Ok(args)
}

fn report(project: Project, json: bool, request: Option<free::Request>) -> Found<u8> {
    let out = &mut io::stdout().lock();
    if let Some(request) = request {
        let mut freed = 0;
        let result = request.apply(&project, &mut freed, Project::context, |_| {});
        if json {
            let error = result.as_ref().err().map(|e| e.said());
            writeln!(out, "{}", dict!("path"=>request.path.to_str(), "freed"=>freed, "error"=>error).to_json())?;
            return Ok(u8::from(result.is_err()));
        }
        writeln!(out, "{}: freed {freed} bytes", visible(&request.path.to_string_lossy(), false))?;
        result?;
    } else {
        list(&project, &project.context()?, json, out)?;
    }
    Ok(0)
}

fn options(args: &[String], order: bool) -> Found<(PathBuf, bool, Option<free::Request>)> {
    let mut root = None;
    let mut json = false;
    let mut action = None;
    let mut shown = None;
    let mut ignored = false;
    let mut args = args.iter();
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--root" if root.is_none() => root = Some(path(args.next().ok_or_else(unknown)?)),
            _ if root.is_none() && arg.starts_with("--root=") => root = Some(path(&arg[7..])),
            "--json" if !json => json = true,
            "--free" | "--builds" if action.is_none() => {
                action = Some((arg == "--builds", path(args.next().ok_or_else(unknown)?)))
            }
            "--shown" if shown.is_none() => shown = Some(args.next().ok_or_else(unknown)?.clone()),
            "--with-ignored" if !ignored => ignored = true,
            _ => return wrong(USAGE),
        }
    }
    let request = match (action, shown) {
        (None, None) if !ignored => None,
        (Some(_), _) if order => return wrong("an order or talk cannot free space"),
        (Some((builds, path)), Some(shown))
            if (!builds || !ignored) && shown.len() == 64 && shown.bytes().all(|b| b.is_ascii_hexdigit()) =>
        {
            Some(free::Request { path, shown, builds, ignored })
        }
        _ => return wrong(USAGE),
    };
    Ok((root.unwrap_or_else(|| PathBuf::from(".")), json, request))
}

#[cfg(test)]
#[path = "../tests/unit/mod.rs"]
mod tests;
