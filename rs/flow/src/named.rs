//! What decides, proves or runs in a project by another name than its own: what links lead to, what Git reads or runs by its settings,
//! and the scripts that SMFF runs when a feature moves.
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};
use base::files::{MANIFEST, real};
use base::json::parse_bytes;
use base::order_guard::notes;
use base::text::{from_os, path};
use checks::inputs::matches;
use kernel::git_state::{common_folder, git};
use kernel::look;
use kernel::safe_fs::{self, Name};

/// How many levels of folders are looked at for links.
const DEEP: usize = 5;
const LARGEST: u64 = 64_000_000;

/// As the disk of a Mac compares names, or wider: `.AGENTS` and `progreſſ` are the same there.
pub fn folded(name: &str) -> String {
    name.to_uppercase().to_lowercase()
}

fn resolved(place: &Path) -> PathBuf {
    path(&real(&from_os(place.as_os_str())))
}

/// Where the links in a folder lead. A copy of a project in it has its own.
fn links(place: &Path, deep: usize, found: &mut Vec<PathBuf>) -> Found<()> {
    let Some(said) = look::entry(place)? else { return Ok(()) };
    if said.is_symlink() {
        let place = resolved(place);
        // Once each: a link can lead to where it is.
        if !found.contains(&place) {
            found.push(place.clone());
            links(&place, DEEP, found)?;
        }
    } else if said.is_dir() && deep > 0 && look::entry(&place.join(".git"))?.is_none() {
        let place = resolved(place);
        if let (Some(above), Some(name)) = (place.parent(), place.file_name()) {
            for (one, _) in safe_fs::list(above, &Name::new(&from_os(name))?)? {
                links(&place.join(path(&one)), deep - 1, found)?;
            }
        }
    }
    Ok(())
}

/// Each setting of Git, as `name\nvalue`, with the file that has it.
fn settings(root: &Path) -> Found<Vec<(PathBuf, String)>> {
    let said = git(root, &["config", "--list", "--show-origin", "-z"], None)?;
    if !said.well() || !said.errors.is_empty() {
        return wrong("the settings of Git cannot be read");
    }
    let said = said.text();
    let (mut all, mut found) = (said.split('\0'), Vec::new());
    while let (Some(from), Some(one)) = (all.next(), all.next()) {
        found.push((root.join(path(from.strip_prefix("file:").unwrap_or_default())), one.into()));
    }
    Ok(found)
}

fn all(root: &Path, names: &[&str]) -> Found<Vec<PathBuf>> {
    let (mut found, mut more) = (Vec::new(), vec![notes()?]);
    for name in names {
        links(&root.join(name), DEEP, &mut found)?;
    }
    if let Some(common) = common_folder(root)? {
        links(&common.join("hooks"), 1, &mut found)?;
        more.push(common);
    }
    let home = std::env::home_dir().unwrap_or_default();
    for (file, one) in settings(root)? {
        let (name, value) = one.split_once('\n').unwrap_or((&one, ""));
        // A path, or a command with paths in it. Git takes some from the project, and some from the file that has the setting.
        let words = value.split(|one: char| one.is_whitespace() || "'\"`;|&()<>=!$,{}".contains(one));
        // Also what goes after a variable, as in `$PWD/x`.
        let words = words.flat_map(|said| [Some(said), said.split_once('/').map(|(_, said)| said)]).flatten();
        for said in words.chain([value]).filter(|said| !said.is_empty()) {
            for from in [root, file.parent().unwrap_or(root)] {
                let place = said.strip_prefix("~/").map_or_else(|| from.join(path(said)), |said| home.join(path(said)));
                if name == "core.hookspath" {
                    links(&place, 1, &mut found)?;
                    found.push(resolved(&place));
                } else if said.contains('/') || !matches!(look::seen(&place), Ok(Some(said)) if said.is_dir()) {
                    more.push(place); // a word alone is no folder: a branch can be called as one
                }
            }
        }
        more.push(file);
    }
    let manifest = look::read(&root.join(MANIFEST), LARGEST)?.and_then(|said| parse_bytes(&said));
    let hooks = manifest.iter().filter_map(|said| said.get("hooks")?.list()).flatten();
    more.extend(hooks.filter_map(|hook| Some(root.join(path(hook.get("script")?.text()?)))));
    // One that has the whole project in it says nothing of a file.
    let root = resolved(root);
    found.extend(more.iter().map(|place| resolved(place)).filter(|place| !root.starts_with(place)));
    Ok(found)
}

/// The place that has a file, or is it, also when it is not there yet; None for a file that is only of the project. `names`: those of the
/// project whose links are followed.
pub fn place_of(root: &Path, file: &Path, names: &[&str]) -> Found<Option<PathBuf>> {
    let file = resolved(file);
    let fold = |one: &Path| path(&folded(&from_os(one.as_os_str())));
    let same = |one: &Path| look::seen(one).ok().flatten().map(|said| (said.dev(), said.ino()));
    let (name, above) = (fold(&file), Vec::from_iter(file.ancestors().filter_map(same)));
    let has = |place: &PathBuf| name.starts_with(fold(place)) || same(place).is_some_and(|one| above.contains(&one));
    // A repository in the project, or another worktree, has its own settings, and its paths count from its top.
    let mut tops = vec![root];
    for one in file.ancestors().skip(1) {
        if look::entry(&one.join(".git"))?.is_some() && same(one) != same(root) {
            tops.push(one);
        }
    }
    for top in tops {
        if let Some(place) = all(top, names)?.into_iter().find(has) {
            return Ok(Some(place));
        }
    }
    Ok(None)
}

/// A pattern for each choice of its braces, the inner ones first. One that is not closed, or that has many, can be any.
fn spread(pattern: &str) -> Vec<String> {
    let Some(from) = pattern.rfind('{') else { return vec![pattern.into()] };
    let Some(end) = pattern[from..].find('}').filter(|_| pattern.matches('{').count() < 6) else { return vec!["*".into()] };
    let [before, after] = [&pattern[..from], &pattern[from + end + 1..]];
    pattern[from + 1..from + end].split(',').flat_map(|one| spread(&format!("{before}{one}{after}"))).collect()
}

/// Whether some patterns, with spaces or commas between them, name the folder of Git, or take all from the top.
pub fn to_git(patterns: &str, top: bool) -> bool {
    let all = patterns.split_whitespace().flat_map(|one| spread(&format!("{{{}}}", folded(&one.replace('\\', "")))));
    let wide = |part: &str| part == "." || part.bytes().all(|one| one == b'*');
    all.filter(|one| !one.starts_with('!'))
        .any(|one| one.split('/').any(|part| !wide(part) && matches(".git", &[part.into()])) || top && one.split('/').all(wide))
}
