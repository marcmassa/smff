# Space used by working copies

Run `./.agents/bootstrap.sh room` to see the working copies of this repository, their sizes and why a copy must stay.
Add `--json` for the file names, sizes in bytes and a digest of each copy. Use `--root PATH` for another project.

## In the panel

Open **Agents**, choose **Now** and press a project under **Resources**. One project is measured at a time.
The panel checks every two seconds while the view is visible and waits for other scans or cleanup to finish.
Returning to a hidden tab resumes measurement with your selection and removal mode intact. A choice is valid only
for the copy as measured. The total counts a file shared by hard links once.
An incomplete size is a lower bound. Open the lists under a copy for pending changes, commits with no branch or tag,
and files that Git ignores outside the build output.

1. Choose **Whole copies** or **Build files only**. The copies that can free the most space in that mode come first.
   Expand **Kept** to see why other copies stay. Select the copies and check the estimate.
2. Press the removal button to review each branch, path, size and command. For build cleanup, check the folder names
   and sizes. Files you put in `build`, `dist` or `node_modules` can go with the rest of the folder.
   For whole copies, ignored files appear in groups of 50.
   Use **Next**, **Previous** or a page number. Consent covers every file on that copy's list, including other pages.
   If a page fails to load, try again or reopen Resources to measure again.
3. Accept the ignored files for each affected copy to enable confirmation. Stop other writers before confirming.
   A file created during removal may be lost.
4. Confirm to queue one command per copy. Each has up to 15 minutes. A failure leaves the remaining commands in the queue.
   Measurement resumes after the last cleanup for this project, even while other actions are running.
   Check the space freed and any error next to each path. A refused command never ran. If a command stopped without
   a result, measure again.

## What stays

SMFF keeps the main folder, locked copies, copies containing another repository or worktree, and folders Git no longer lists.
It keeps a copy with a submodule, an unfinished Git operation, uncommitted changes, files Git may hide from status
or a commit that no branch or tag holds, even an old commit. A change to the copy or its Git metadata within the last
hour also protects it.

An open order, a pending verification, an unfinished update or a process working there can block both operations.
A session with no recorded end protects its copy as long as it remains in the activity log, unless SMFF can verify
that its process ended. The log records only the last part of the folder name. If that matches two copies, both stay.
SMFF protects verification folders and keeps files when a required check fails.

Build files have a separate decision (`keeps` in JSON, alongside `stays` for the whole copy). SMFF can clear
recognized build output in the main folder or a copy with pending changes. It skips nested repositories and protects
the program in use. Cargo's `incremental/<crate>-<id>/s-*/metadata.rmeta` counts as build output.
For generated Rust source, SMFF recognises only the panel's `pages.rs` under `build/panel/<hash>/out/`
or `build/panel-<hash>/out/`. The hash in the path must be 16 hexadecimal digits. SMFF checks the file's
SHA-256 against the source embedded in the running program. A changed file, a link, an executable or a file
from a different generator stays on the list for review. The scan never runs a project's build script.
Review ignored files even if they look like build output.

## Free space

Use the full path and digest from the same listing. Run the command from outside the copy you intend to clean.

```sh
./.agents/bootstrap.sh room --builds "$copy" --shown "$digest"
```

This removes recognized build files and leaves the working copy. To remove the whole copy instead, use `--free`
in place of `--builds`. Review the `ignored` list first. Removing the copy also deletes those files, which Git cannot
recover. If the list has any entries, the command requires `--with-ignored`.

The command checks the copy again before acting. If it changed, get a fresh listing and review it again.
There is no force option. Removing a working copy keeps its branch. A detached copy can go only if another branch
or tag holds its commit.

Keep other tools out of the copy until removal finishes. SMFF checks active processes, sessions and files
again just before calling Git. The filesystem and Git do not share a transaction. An ignored file created
between that final check and Git's removal can still be lost.
