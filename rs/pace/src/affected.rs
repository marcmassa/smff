//! Package selectors. Only Cargo knows the workspace, its dependency graph and targets.
use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::{Component, Path, PathBuf};

use base::error::{Found, Trouble, wrong};
use base::files::LIST;
use base::json::Value;
use base::text::{path, utf8};
use checks::{Check, Name, Selected};
use kernel::{look, python::os_error};

const AFFECTED: &str = "{affected:cargo}";
const OWNERS: &str = "{owners:cargo}";

mod cargo;

fn invalid(field: &str) -> Trouble {
    Trouble::Other(format!("missing or invalid {field}"))
}

fn list<'a>(object: &'a Value, key: &str) -> Found<&'a [Value]> {
    object.get(key).and_then(Value::list).ok_or_else(|| invalid(key))
}

fn text<'a>(object: &'a Value, key: &str) -> Found<&'a str> {
    object
        .get(key)
        .and_then(Value::text)
        .filter(|s| !s.is_empty() && !s.contains('\0') && utf8(s).is_some())
        .ok_or_else(|| invalid(key))
}

// Disk spelling matters on case- and normalization-insensitive volumes. Resolve
// the nearest existing directory, retaining the suffix even after a deletion.
fn directory(place: &Path) -> Found<PathBuf> {
    for parent in place.ancestors() {
        if let Some(meta) = look::entry(parent)? {
            if !meta.is_dir() && !(meta.is_symlink() && look::seen(parent)?.is_some_and(|target| target.is_dir())) {
                return wrong(format!("not a directory: {}", place.display()));
            }
            let real = parent.canonicalize().map_err(|e| os_error(&e, parent))?;
            let rest = place.strip_prefix(parent).expect("ancestor of place");
            if rest.components().any(|c| c == Component::ParentDir) {
                return wrong(format!("cannot resolve {}", place.display()));
            }
            return Ok(real.join(rest));
        }
    }
    wrong(format!("cannot resolve {}", place.display()))
}

// Follow a manifest link, but never a changed file's final link.
fn home(manifest: &Path) -> Found<PathBuf> {
    if !manifest.is_absolute() || manifest.file_name().is_none() {
        return wrong(format!("invalid manifest_path {}", manifest.display()));
    }
    if look::read(manifest, LIST)?.is_some() || look::entry(manifest)?.is_some() {
        let mut file = manifest.canonicalize().map_err(|e| os_error(&e, manifest))?;
        file.pop();
        return Ok(file);
    }
    directory(manifest.parent().expect("manifest has a file name"))
}

fn workspace_input(root: &Path, top: Option<&Path>, file: &Path) -> Found<bool> {
    const FILES: [&str; 6] = ["Cargo.toml", "Cargo.lock", "clippy.toml", ".clippy.toml", "rust-toolchain", "rust-toolchain.toml"];
    // Cargo starts in the project, which can itself be a member. Its config
    // can include other files in .cargo, even several directories below it.
    let shared = |base: &Path| {
        file.strip_prefix(base).is_ok_and(|rel| rel.starts_with(".cargo") || rel.to_str().is_some_and(|s| FILES.contains(&s)))
    };
    if shared(root) || top.is_some_and(shared) {
        return Ok(true);
    }
    // A reply without the workspace root is sufficient only for unrelated files.
    if top.is_none() && (FILES.iter().any(|name| file.ends_with(name)) || file.iter().any(|part| part == ".cargo")) {
        return Err(invalid("workspace_root"));
    }
    Ok(false)
}

fn linked_manifests(root: &Path, top: Option<&Path>) -> Found<Vec<PathBuf>> {
    let mut targets = Vec::new();
    for base in std::iter::once(root).chain(top.filter(|p| *p != root)) {
        let manifest = base.join("Cargo.toml");
        if look::entry(&manifest)?.is_some_and(|meta| meta.is_symlink()) {
            targets.push(manifest.canonicalize().map_err(|e| os_error(&e, &manifest))?);
        }
    }
    Ok(targets)
}

type Members<'a> = HashMap<&'a str, &'a Value>;

fn members(data: &Value) -> Found<Members<'_>> {
    let mut ids = HashSet::new();
    for member in list(data, "workspace_members")? {
        let id = member.text().filter(|s| !s.is_empty()).ok_or_else(|| invalid("workspace_members"))?;
        if !ids.insert(id) {
            return wrong("duplicate workspace member");
        }
    }
    let mut packages = HashMap::new();
    let mut names = HashSet::new();
    for package in list(data, "packages")? {
        let id = text(package, "id")?;
        if ids.contains(id) && (packages.insert(id, package).is_some() || !names.insert(text(package, "name")?)) {
            return wrong("duplicate workspace package");
        }
    }
    if packages.is_empty() || packages.len() != ids.len() {
        return wrong("empty or incomplete workspace packages");
    }
    Ok(packages)
}

type Users<'a> = HashMap<&'a str, HashSet<&'a str>>;

// The resolved graph can omit an optional dependency enabled by the actual
// check. Use Cargo's declared paths too, including those of nonmembers.
fn path_edges<'a>(
    all: &Members<'a>,
    members: &Members<'a>,
    mut at: HashMap<PathBuf, &'a str>,
    users: &mut Users<'a>,
) -> Found<()> {
    let mut paths = HashMap::<PathBuf, Vec<&str>>::new();
    for (&id, &package) in all {
        if package.get("dependencies").is_none() {
            continue;
        }
        for dep in list(package, "dependencies")? {
            if dep.dict().is_none() {
                return Err(invalid("package dependency"));
            }
            // Cargo never builds the dev-dependencies of a nonmember.
            if !members.contains_key(id) && dep.get("kind").and_then(Value::text) == Some("dev") {
                continue;
            }
            if !matches!(dep.get("path"), None | Some(Value::Null)) {
                paths.entry(path(text(dep, "path")?)).or_default().push(id);
            }
        }
    }
    if paths.is_empty() {
        return Ok(());
    }
    for (&id, &package) in all {
        // Registry and git dependencies have a source and cannot be local path destinations.
        if !members.contains_key(id) && package.get("source").is_none_or(|v| *v == Value::Null) {
            let dir = home(&path(text(package, "manifest_path")?))?;
            if at.insert(dir, id).is_some() {
                return wrong("ambiguous package directories");
            }
        }
    }
    for (folder, callers) in paths {
        let dir = if at.contains_key(&folder) { folder } else { home(&folder.join("Cargo.toml"))? };
        // An unresolved optional path could pass the change on to another member.
        let Some(&needed) = at.get(&dir) else {
            return wrong(format!("unknown path dependency {}", dir.display()));
        };
        users.entry(needed).or_default().extend(callers);
    }
    Ok(())
}

fn dependents<'a>(
    data: &'a Value,
    packages: &Members<'a>,
    homes: HashMap<PathBuf, &'a str>,
    reached: &mut HashSet<&'a str>,
) -> Found<()> {
    let mut users = Users::new();
    let mut seen = HashSet::new();
    let mut all = Members::new();
    for package in list(data, "packages")? {
        if all.insert(text(package, "id")?, package).is_some() {
            return wrong("duplicate package id");
        }
    }
    for node in list(data.get("resolve").ok_or_else(|| invalid("resolve"))?, "nodes")? {
        let id = text(node, "id")?;
        if !all.contains_key(id) {
            return wrong(format!("unknown dependency node {id}"));
        }
        if !seen.insert(id) {
            return wrong("duplicate dependency node");
        }
        for dep in list(node, "deps")? {
            let needed = text(dep, "pkg")?;
            if !all.contains_key(needed) {
                return wrong(format!("unknown dependency {needed}"));
            }
            users.entry(needed).or_default().insert(id);
        }
        // Cargo also reports package ids without the dependency names.
        if node.get("dependencies").is_some() {
            for value in list(node, "dependencies")? {
                let needed = value.text().ok_or_else(|| invalid("dependencies"))?;
                if !users.get(needed).is_some_and(|edges| edges.contains(id)) {
                    return wrong(format!("incomplete dependencies for {id}"));
                }
            }
        }
    }
    if seen.len() != all.len() {
        return wrong("incomplete workspace dependency graph");
    }
    path_edges(&all, packages, homes, &mut users)?;
    let mut pending: Vec<_> = reached.iter().copied().collect();
    while let Some(done) = pending.pop() {
        for user in users.remove(done).unwrap_or_default() {
            if reached.insert(user) {
                pending.push(user);
            }
        }
    }
    // A nonmember may carry the change between two members, but cannot be passed to -p.
    reached.retain(|id| packages.contains_key(id));
    Ok(())
}

type Targets<'a> = HashSet<(&'a str, &'a str)>;

fn targets<'a>(package: &'a Value, available: &mut Targets<'a>) -> Found<()> {
    let targets = list(package, "targets")?;
    if targets.is_empty() {
        return Err(invalid("targets"));
    }
    for target in targets {
        let kinds = list(target, "kind")?;
        if kinds.is_empty() {
            return Err(invalid("kind"));
        }
        for kind in kinds {
            match kind.text() {
                Some("lib" | "rlib" | "dylib" | "cdylib" | "staticlib" | "proc-macro") => {
                    available.insert(("lib", ""));
                }
                Some(kind @ ("bin" | "test" | "example" | "bench")) => {
                    available.insert((kind, text(target, "name")?));
                }
                Some("custom-build") => (),
                _ => return Err(invalid("target kind")),
            }
        }
    }
    Ok(())
}

struct Selection<'a> {
    names: BTreeSet<&'a str>,
    available: Targets<'a>,
}

/// None means every member was reached. Unknown reach is an error with a reason.
fn reach<'a>(root: &Path, data: &'a Value, changed: &[Name], affected: bool, fit_targets: bool) -> Found<Option<Selection<'a>>> {
    let root = root.canonicalize().map_err(|e| os_error(&e, root))?;
    let top = match data.get("workspace_root") {
        None => None,
        Some(_) => {
            let place = path(text(data, "workspace_root")?);
            if !place.is_absolute() {
                return Err(invalid("workspace_root"));
            }
            Some(place.canonicalize().map_err(|e| os_error(&e, &place))?)
        }
    };
    let top = top.as_deref();
    let linked = linked_manifests(&root, top)?;
    let packages = members(data)?;
    let mut homes = HashMap::new();
    for (&id, package) in &packages {
        let dir = home(&path(text(package, "manifest_path")?))?;
        if homes.insert(dir, id).is_some() {
            return wrong("ambiguous package directories");
        }
    }
    let mut reached = HashSet::new();
    for name in changed {
        // Deleted files count too. Resolve the package directory, never the
        // changed file itself: a changed symlink belongs to its own directory.
        let relative = path(name);
        if name.is_empty()
            || name.contains('\0')
            || relative.is_absolute()
            || relative.components().any(|c| c == Component::ParentDir)
        {
            return wrong(format!("invalid changed path {name}"));
        }
        let given = root.join(relative);
        let leaf = given.file_name().ok_or_else(|| invalid("changed path"))?;
        let file = directory(given.parent().ok_or_else(|| invalid("changed path"))?)?.join(leaf);
        if workspace_input(&root, top, &given)? || workspace_input(&root, top, &file)? || linked.contains(&file) {
            return Ok(None);
        }
        let Some(&owner) = file.ancestors().find_map(|dir| homes.get(dir)) else {
            return wrong(format!("{name} belongs to no workspace package"));
        };
        reached.insert(owner);
    }
    if affected {
        dependents(data, &packages, homes, &mut reached)?;
    }
    if reached.len() == packages.len() {
        return Ok(None);
    }
    let mut names = BTreeSet::new();
    let mut available = Targets::new();
    for (id, package) in packages {
        if fit_targets && package.get("targets").is_none() {
            return Err(invalid("targets"));
        }
        if reached.contains(id) {
            names.insert(text(package, "name")?);
            if fit_targets {
                targets(package, &mut available)?;
            }
        }
    }
    Ok(Some(Selection { names, available }))
}

fn flag_and_value(arg: &str) -> (&str, &str) {
    arg.split_once('=').unwrap_or((arg, ""))
}

fn named(flag: &str) -> bool {
    matches!(flag, "--bin" | "--test" | "--bench" | "--example")
}

// Argument count, target kind and name. Use the same recognition for patterns
// and for literals so a pattern never reaches literal target filtering.
fn target(args: &[String]) -> Option<(usize, (&str, &str))> {
    let part = args.first()?.as_str();
    let (flag, value) = flag_and_value(part);
    if part == "--lib" {
        Some((1, ("lib", "")))
    } else if named(flag) && !value.is_empty() {
        Some((1, (&flag[2..], value)))
    } else if named(part) && args.get(1).is_some_and(|s| s != "--") {
        Some((2, (&part[2..], &args[1])))
    } else {
        None
    }
}

/// Remove only explicit targets that none of the selected packages offers.
/// Keep plural flags and everything beyond the argument separator.
fn fit(args: &mut Vec<String>, available: &Targets<'_>) -> bool {
    let mut dropped = false;
    let mut i = 0;
    while i < args.len() && args[i] != "--" {
        let Some((length, need)) = target(&args[i..]) else {
            i += 1;
            continue;
        };
        if available.contains(&need) {
            i += length;
        } else {
            args.drain(i..i + length);
            dropped = true;
        }
    }
    !dropped
        || args.iter().take_while(|s| *s != "--").any(|s| {
            let flag = flag_and_value(s).0;
            named(flag) || matches!(flag, "--lib" | "--bins" | "--tests" | "--examples" | "--benches" | "--all-targets" | "--doc")
        })
}

pub fn select(root: &Path, check: &Check, changed: Option<&[Name]>) -> Found<Selected> {
    select_reporting(root, check, changed, None, &super::warn)
}

/// Only preparation knows whether the caller expected a list of changes.
pub fn select_reporting(
    root: &Path,
    check: &Check,
    changed: Option<&[Name]>,
    unknown: Option<&str>,
    report: &dyn Fn(String),
) -> Found<Selected> {
    cargo::proceed()?;
    let mut args = list(check, "command")?
        .iter()
        .map(|arg| arg.text().map(String::from).ok_or_else(|| invalid("command")))
        .collect::<Found<Vec<_>>>()?;
    let selectors: Vec<_> = args.iter().map(String::as_str).filter(|s| matches!(*s, AFFECTED | OWNERS)).collect();
    let affected = match selectors.as_slice() {
        [] => return wrong("check command has no package selector"),
        [one] => *one == AFFECTED,
        _ => return wrong(format!("a check command may name one package selector: {}", selectors.join(" "))),
    };
    let selector = if affected { AFFECTED } else { OWNERS };
    let whole = |mut command: Vec<String>, why: Option<Trouble>| {
        if let Some(reason) = why {
            let id = check.get("id").and_then(Value::text).unwrap_or("check");
            report(format!("[WARN] {}: {}. Running the whole workspace.", base::text::clean(id), reason.why()));
        }
        for arg in &mut command {
            if arg == selector {
                *arg = "--workspace".into();
            }
        }
        Ok(Selected::Whole { command })
    };
    let changed = match changed {
        None => return whole(args, unknown.map(|why| Trouble::Other(why.into()))),
        Some([]) => return Ok(Selected::Skip),
        Some(names) => names,
    };
    let mut fit_targets = false;
    for (i, _) in args.iter().take_while(|s| *s != "--").enumerate() {
        if let Some((_, (_, name))) = target(&args[i..]) {
            // Even a valid pattern may have no matches in a subset. Preserve
            // the entire declaration, including literal targets before it.
            if name.contains(['*', '?', '[']) {
                return whole(args, None);
            }
            fit_targets = true;
        }
    }
    let fallback = |args, error: Trouble| {
        cargo::proceed()?;
        if matches!(error, Trouble::Stopped(_)) {
            return Err(error);
        }
        whole(args, Some(Trouble::Other(format!("cargo metadata: {error}"))))
    };
    let data = match cargo::metadata(root, &args) {
        Ok(data) => data,
        Err(error) => return fallback(args, error),
    };
    let reach = reach(root, &data, changed, affected, fit_targets);
    cargo::proceed()?;
    let Selection { names, available } = match reach {
        Ok(Some(found)) => found,
        Ok(None) => return whole(args, None),
        Err(error) => return fallback(args, error),
    };
    if fit_targets && !fit(&mut args, &available) {
        return Ok(Selected::Skip);
    }
    let packages: Vec<_> = names.into_iter().map(String::from).collect();
    let mut command = vec![];
    for arg in args {
        if arg == selector {
            for name in &packages {
                command.extend(["-p".into(), name.clone()]);
            }
        } else {
            command.push(arg);
        }
    }
    Ok(Selected::Packages { command, packages })
}
