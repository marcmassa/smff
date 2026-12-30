//! What the panel knows of a project: everything that `read` gives, and that the model works with.
use std::collections::HashMap;
use std::sync::Arc;

use crate::events::{Event, Number};
use crate::history::{Branch, Commit, Merge};
use crate::json::Json;
use crate::log::Counts;
use crate::record::record;
use crate::refs::{Id, Tree};
use crate::tasks::Phase;
use crate::trouble::Problem;

#[path = "approval.rs"]
pub(crate) mod approval;
pub use approval::Approval;

record! {
    /// What another worktree says of a feature.
    Other { worktree: String, status: Option<String> }
}

record! {
    /// A feature. `key` is unique; `own`: its worktree is on its branch; `tested`: the requirements that its log names with a
    /// test, None without a log.
    Feature {
        key: String,
        id: Option<String>,
        name: Option<String>,
        title: Option<String>,
        status: Option<String>,
        r#type: Option<String>,
        sdd: bool,
        blocked_from: Option<String>,
        approval: Option<Approval>,
        worktree: String,
        own: bool,
        elsewhere: Vec<Other>,
        spec: Option<String>,
        spec_in: Option<String>,
        phases: Option<Vec<Phase>>,
        requirements: Option<Vec<u64>>,
        tested: Option<Vec<u64>>,
    }
}

record! {
    /// A full verification that ended.
    Verified { commit: Id, result: String, from: Option<Number>, to: Option<i64>, tree: Option<String>, branch: Option<Id> }
}

record! {
    /// One that began. `alive`: whether its process still runs; None when it is not known.
    Opened {
        run: String,
        commit: Option<Id>,
        from: i64,
        pid: Option<i64>,
        since: Option<i64>,
        alive: Option<bool>,
        branch: Option<Id>,
    }
}

record! {
    Queued { commit: Id, branch: Option<Id> }
}

record! {
    Verifications { results: Vec<Verified>, open: Vec<Opened>, queued: Vec<Queued>, merging: Vec<String> }
}

record! {
    /// A CLI of a project, and why its sessions are not recorded.
    Cli {
        reason: Option<String>,
        file: Option<String>,
        missing: Vec<String>,
        why: Option<String>,
        cli: String,
        declared: bool,
        recorded: Option<bool>,
    }
}

/// What one reading of a project gives. A copy shares all that is long.
#[derive(Clone, Debug)]
pub struct Raw {
    pub root: String,
    pub name: String,
    pub at: i64,
    /// None: not known.
    pub git: Option<bool>,
    pub main: Option<String>,
    /// The history lacks the parents of some commits, so no branch says when it began.
    pub cut: bool,
    /// The one of the main line first.
    pub worktrees: Vec<Tree>,
    pub features: Arc<Vec<Feature>>,
    /// Folders of specs that no feature lists.
    pub specs: Arc<Vec<String>>,
    /// Newest first, as the merges.
    pub commits: Arc<Vec<Commit>>,
    pub branches: Arc<Vec<Branch>>,
    pub merges: Arc<Vec<Merge>>,
    /// A merge that is not in the main line -> what it brings.
    pub sides: Arc<HashMap<Id, Id>>,
    pub verifications: Verifications,
    pub events: Arc<Vec<Arc<Event>>>,
    pub tests: Arc<Vec<Arc<Event>>>,
    /// None when the project is not there.
    pub skipped: Option<Counts>,
    /// The folder of the log.
    pub log: Option<String>,
    pub clis: Arc<Vec<Cli>>,
    pub problems: Vec<Problem>,
    /// To be read again even with the same stamp.
    pub retry: bool,
}

impl Raw {
    pub fn new(root: String, name: String, at: i64) -> Self {
        Raw {
            root,
            name,
            at,
            git: None,
            main: None,
            cut: false,
            worktrees: Vec::new(),
            features: Arc::default(),
            specs: Arc::default(),
            commits: Arc::default(),
            branches: Arc::default(),
            merges: Arc::default(),
            sides: Arc::default(),
            verifications: Verifications { results: Vec::new(), open: Vec::new(), queued: Vec::new(), merging: Vec::new() },
            events: Arc::default(),
            tests: Arc::default(),
            skipped: None,
            log: None,
            clis: Arc::default(),
            problems: Vec::new(),
            retry: false,
        }
    }

    /// The lines of the log that were skipped, as the page has them.
    pub fn skips(&self) -> Skips<'_> {
        Skips(self.skipped.as_ref())
    }

    pub fn has_problem(&self, code: &str) -> bool {
        self.problems.iter().any(|problem| problem.code == code)
    }
}

/// Without a project there are no counts, and it is written as an empty dictionary.
pub struct Skips<'a>(Option<&'a Counts>);

impl Json for Skips<'_> {
    fn write(&self, out: &mut String) {
        match self.0 {
            Some(counts) => counts.write(out),
            None => out.push_str("{}"),
        }
    }
}
