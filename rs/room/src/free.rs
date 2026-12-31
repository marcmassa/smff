use super::*;
use base::error::Trouble;
use orders::{place::Orders, record::May};
use rustix::fs::{AtFlags, Mode, OFlags, openat, statat, unlinkat};
use std::collections::{BTreeMap, HashMap};
use std::fs::{File, OpenOptions};
use std::os::unix::fs::OpenOptionsExt;
use tree::Stamp;

pub struct Request {
    pub path: PathBuf,
    pub builds: bool,
    pub ignored: bool,
    pub shown: String,
}

fn changed() -> Trouble {
    Trouble::Other("changed since shown".into())
}

fn directory(parent: &File, name: &std::ffi::OsStr) -> Found<File> {
    Ok(openat(parent, name, OFlags::RDONLY | OFlags::CLOEXEC | OFlags::DIRECTORY | OFlags::NOFOLLOW, Mode::empty())
        .map_err(io::Error::from)?
        .into())
}

type Inventory = BTreeMap<PathBuf, Stamp>;

/// Pin the parent so replacing an ancestor with a link cannot redirect unlinkat.
fn parent_of(root: &File, items: &Inventory, path: &Path) -> Found<File> {
    let mut folder = root.try_clone()?;
    let mut part = PathBuf::new();
    if Some(&Stamp::of(&folder.metadata()?)) != items.get(&part) {
        return Err(changed());
    }
    for name in path.iter() {
        part.push(name);
        folder = directory(&folder, name)?;
        if Some(&Stamp::of(&folder.metadata()?)) != items.get(&part) {
            return Err(changed());
        }
    }
    Ok(folder)
}

fn stamp(dir: &File, name: &std::ffi::OsStr) -> Found<Stamp> {
    let m = statat(dir, name, AtFlags::SYMLINK_NOFOLLOW).map_err(io::Error::from)?;
    Ok(Stamp {
        id: (m.st_dev as u64, m.st_ino as u64),
        links: m.st_nlink as u64,
        mode: m.st_mode as u32,
        size: m.st_size as u64,
        time: (m.st_mtime as i64, m.st_mtime_nsec as i64, m.st_ctime as i64, m.st_ctime_nsec as i64),
    })
}

fn clean(root: &Path, tree: &mut Tree, freed: &mut u64, after: &mut impl FnMut(&Path)) -> Found<()> {
    let dir = OpenOptions::new().read(true).custom_flags((OFlags::DIRECTORY | OFlags::NOFOLLOW).bits() as i32).open(root)?;
    let items = &mut tree.items;
    let mut links = HashMap::<Id, Vec<PathBuf>>::new();
    for (path, item) in items.iter().filter(|(_, item)| !item.dir() && item.links > 1) {
        links.entry(item.id).or_default().push(path.clone());
    }
    let mut order: Vec<_> = tree.builds.iter().rev().collect();
    order.sort_by_key(|path| tree.last.contains(*path));
    for rel in order {
        let before = items.get(rel).ok_or_else(changed)?;
        if before.dir() && items.range(rel.clone()..).nth(1).is_some_and(|(next, _)| next.starts_with(rel)) {
            continue;
        }
        let parent = rel.parent().ok_or_else(changed)?;
        let name = rel.file_name().ok_or_else(changed)?;
        let folder = parent_of(&dir, items, parent)?;
        let current = stamp(&folder, name)?;
        if &current != before {
            return Err(changed());
        }
        let flags = if current.dir() { AtFlags::REMOVEDIR } else { AtFlags::empty() };
        unlinkat(&folder, name, flags).map_err(io::Error::from)?;
        if !current.dir() && current.links == 1 {
            *freed += current.size
        }
        items.remove(rel);
        items.insert(parent.to_owned(), Stamp::of(&folder.metadata()?));
        if !current.dir() && current.links > 1 {
            for name in links.get(&current.id).into_iter().flatten() {
                let Some(item) = items.get_mut(name) else { continue };
                let left = Stamp::of(&root.join(name).symlink_metadata()?);
                item.links -= 1;
                item.time.2 = left.time.2;
                item.time.3 = left.time.3;
                if *item != left {
                    return Err(changed());
                }
            }
        }
        after(rel);
    }
    Ok(())
}

fn unique(items: &Inventory) -> u64 {
    let mut counts = HashMap::new();
    let mut size = 0;
    for file in items.values().filter(|f| !f.dir()) {
        let n = counts.entry(file.id).or_insert(0_u64);
        *n += 1;
        if *n == file.links {
            size += file.size
        }
    }
    size
}

/// Check parents last so adding a file during the scan changes a pending stamp.
fn unchanged(root: &Path, items: &Inventory) -> Found<()> {
    for (name, stamp) in items.iter().rev() {
        let current = if name.as_os_str().is_empty() { root.symlink_metadata()? } else { root.join(name).symlink_metadata()? };
        if Stamp::of(&current) != *stamp {
            return Err(changed());
        }
    }
    Ok(())
}

impl Project {
    fn entry(&self, request: &Request) -> Found<&Entry> {
        self.entries
            .iter()
            .find(|e| e.path.as_os_str() == request.path.as_os_str())
            .ok_or_else(|| Trouble::Other("not listed".into()))
    }
}

impl Request {
    pub fn apply(
        &self,
        project: &Project,
        freed: &mut u64,
        context: impl Fn(&Project) -> Found<Context>,
        after: impl FnMut(&Path),
    ) -> Found<()> {
        let entry = project.entry(self)?;
        if entry.invalid || entry.path.canonicalize()? != entry.path {
            return Err(changed());
        }
        let paths: Vec<_> = project.entries.iter().map(|e| e.path.clone()).collect();
        let orders = Orders::make(&project.common)?;
        let turn = orders.lock(&entry.path, "room", May::Write, &paths)?;
        let result = self.locked(project, freed, context, after);
        // A concurrent fork may still hold this descriptor until exec.
        turn.free()?;
        result
    }

    fn locked(
        &self,
        project: &Project,
        freed: &mut u64,
        context: impl Fn(&Project) -> Found<Context>,
        mut after: impl FnMut(&Path),
    ) -> Found<()> {
        let main = &project.entries[0].path;
        let fresh = Project::at(main)?;
        if fresh.common != project.common {
            return Err(changed());
        }
        let entry = fresh.entry(self)?;
        let ctx = context(&fresh)?;
        let busy = fresh.busy(&ctx)?;
        let mut copy = fresh.measure(entry, &ctx, Some(&busy), &mut HashSet::new(), true);
        if let Some(reason) = if self.builds { copy.keeps } else { copy.stays } {
            return wrong(reason);
        }
        if self.shown.is_empty() || copy.digest != self.shown {
            return Err(changed());
        }
        if !self.builds && !copy.tree.ignored.is_empty() && !self.ignored {
            return wrong("confirm ignored files with --with-ignored");
        }
        clean(&self.path, &mut copy.tree, freed, &mut after)?;
        let last = Project::at(main)?;
        let current = last.entry(self)?;
        if last.common != project.common || current.head != entry.head || current.branch != entry.branch {
            return Err(changed());
        }
        let ctx = context(&last)?;
        let busy = last.busy(&ctx)?;
        let left = last.measure(current, &ctx, Some(&busy), &mut HashSet::new(), true);
        if let Some(reason) = left.keeps
            && reason != "nested"
        {
            return wrong(reason);
        }
        if left.tree.nested != copy.tree.nested
            || left.tree.items != copy.tree.items
            || left.tree.ignored != copy.tree.ignored
            || left.joined != copy.joined
            || left.state.changes != copy.state.changes
        {
            return Err(changed());
        }
        if self.builds {
            unchanged(&self.path, &left.tree.items)?;
            return Ok(());
        }
        // Our own unlinks change the times of the already verified parents.
        if let Some(reason) = left.stays
            && (reason != "recent" || copy.tree.builds.is_empty())
        {
            return wrong(reason);
        }
        let admin = Git::at(&self.path)?.admin(&last.common, false)?;
        if self.path.join(".git").symlink_metadata()?.modified()? > ctx.since || admin_recent(&admin, ctx.since)? {
            return wrong("recent");
        }
        let bytes = unique(&left.tree.items);
        let git = Git::at(main)?;
        let ctx = context(&last)?;
        if let Some(reason) = last.busy(&ctx)?.why(&ctx, &last.common, &self.path, true)? {
            return wrong(reason);
        }
        unchanged(&self.path, &left.tree.items)?;
        git.run(&["worktree", "remove", "--", self.path.to_str().ok_or_else(unknown)?])?;
        *freed += bytes;
        Ok(())
    }
}
