//! Only a file that would be replaced or removed can show a project is ahead.
//! Keep one object set for the checkout, shared by every project at the same tip.
use std::collections::HashSet;

use crate::files::{blocked, is_file, join};
use crate::panel_git::run;
use crate::refs::Id;
use crate::trouble::{Found, wrong};

/// Each export rewrote it, so Git never had its text, and no release has it now: it shows nothing.
const EXPORTED: &str = "docs/team-policy/scenarios.json";

#[derive(Default)]
pub struct History {
    key: Option<(Id, bool)>,
    objects: HashSet<Box<[u8]>>,
}

impl History {
    fn refresh(&mut self, checkout: &str, tip: &Id, shallow: bool) -> Found<()> {
        let key = (tip.clone(), shallow);
        if self.key.as_ref() != Some(&key) {
            let bytes = run(checkout, &["rev-list", "--objects", tip])?;
            self.objects = bytes.split(|&b| b == b'\n').filter_map(|line| line.get(..tip.len()).map(Box::from)).collect();
            self.key = Some(key);
        }
        Ok(())
    }

    pub fn ahead(
        &mut self,
        checkout: &str,
        tip: &Id,
        shallow: bool,
        root: &str,
        release: &str,
        paths: &[String],
    ) -> Found<Option<bool>> {
        self.refresh(checkout, tip, shallow)?;
        // Git uses the checkout's object format (SHA-1 or SHA-256). Pass literal
        // absolute paths after -- and explicitly skip all attribute filters.
        for batch in paths.chunks(16) {
            let ours = blobs(checkout, root, batch, tip.len())?;
            let mut exported = Vec::new();
            for (relative, blob) in batch.iter().zip(ours) {
                if relative != EXPORTED && !self.objects.contains(blob.as_slice()) {
                    if !is_file(&join(release, relative)) {
                        return Ok((!shallow).then_some(true));
                    }
                    exported.push(relative.clone());
                }
            }
            // If neither blob was ever in Git, export itself can account for the difference.
            if blobs(checkout, release, &exported, tip.len())?.iter().any(|id| self.objects.contains(id.as_slice())) {
                return Ok((!shallow).then_some(true));
            }
        }
        Ok(Some(false))
    }
}

fn blobs(checkout: &str, folder: &str, paths: &[String], width: usize) -> Found<Vec<Vec<u8>>> {
    if paths.is_empty() {
        return Ok(Vec::new());
    }
    let mut files = Vec::new();
    for relative in paths {
        let path = join(folder, relative);
        if blocked(folder, relative) || !is_file(&path) {
            return wrong("a file changed while comparing the framework");
        }
        files.push(path);
    }
    let mut args = vec!["hash-object", "--no-filters", "--"];
    args.extend(files.iter().map(String::as_str));
    let bytes = run(checkout, &args)?;
    let ids: Vec<_> = bytes.split(|&b| b == b'\n').filter(|id| !id.is_empty()).map(<[u8]>::to_vec).collect();
    if ids.len() != paths.len() || ids.iter().any(|id| id.len() != width || !id.iter().all(u8::is_ascii_hexdigit)) {
        return wrong("git hash-object did not identify every file");
    }
    Ok(ids)
}
