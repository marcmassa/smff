//! The chain of a feature, by the crate `chain`. It is kept until the log, a branch, a last commit, its `tasks.md`, what is known
//! of it, a title, a verification, the map or `agentic.json` is another.
use chain::{Branch, Commit, Event, Merge, Project};

use super::*;
use crate::json::Json;
use crate::trouble::{Found, wrong};

impl Maps {
    /// The answer of `/chain`. None for a feature that is not there.
    pub fn chain(self: &Arc<Self>, root: &str, key: &str, raw: Arc<Raw>) -> Found<Option<String>> {
        let Some(place) = raw.features.iter().position(|one| one.key == key) else { return Ok(None) };
        let kept = Arc::clone(locked(&self.chains).entry((root.into(), key.into())).or_default());
        let own = Arc::clone(self);
        let work = move || own.chained(&raw, &raw.features[place], &mut locked(&kept));
        within(&format!("chain {root} {key}"), SECONDS, work).map(Some).or_else(wrong)
    }

    fn chained(&self, raw: &Raw, feature: &Feature, kept: &mut (String, String)) -> String {
        let runs = crate::verifications::running(&raw.verifications);
        let manifest = load(&join(&raw.root, MANIFEST), &[real(&raw.root)]).ok();
        let spec = self.spec(raw, feature).unwrap_or_default();
        let heads: Vec<_> = raw.worktrees.iter().map(|tree| &tree.head).collect();
        let titles = titles(raw);
        let from = format!("{:?}", (feature, &raw.events, &raw.branches, heads, &runs, &spec, &manifest, &titles));
        let from = crate::digest::sha256(from.as_bytes());
        let whole = || self.same(&raw.root).map(|map| format!("{from}{map:?}"));
        if whole().is_some_and(|whole| kept.0 == whole) {
            return kept.1.clone();
        }
        let (named, mut seen) = (Named::new(&raw.features), BTreeSet::new());
        let mut agents = Vec::new();
        for mut one in crate::swarm::worked(raw, crate::clock::now()) {
            let Kind::Agent { id, task, .. } = &mut one.kind else { continue };
            let id = (one.cli.clone(), one.session.clone(), id.clone());
            let title = titles.get(&id).map(String::as_str);
            // By hand, only its title says the feature.
            if title.is_some_and(|said| said.contains(&feature.key)) {
                task.feature.get_or_insert_with(|| feature.key.clone());
            }
            if one.feature() == Some(&feature.key)
                && let Some((phase, true)) = phase(&one, title, raw, &named)
                && seen.insert((id, phase))
            {
                agents.push((phase, one.span.from)); // once, also when it was asked to go on
            }
        }
        let graph = self.graph(&raw.root).ok();
        let approval = feature.approval.as_ref().filter(|one| !one.stale);
        let events = raw.events.iter().map(|one| {
            let feature = named.key(one.feature.as_deref());
            Event { event: one.event, at: one.at, feature, fields: &one.fields }
        });
        let commits = raw.commits.iter().map(|one| {
            let (on, merge) = (one.on.as_deref(), one.merge.as_deref());
            Commit { id: &one.id, parents: &one.parents, at: one.at, on, merge }
        });
        let merges = raw.merges.iter().map(|one| {
            let branch = one.branch.as_deref();
            Merge { commit: &one.commit, at: one.at, tip: &one.tip, branch, names: &one.names }
        });
        let branches = raw.branches.iter().map(|one| Branch { name: &one.name, tip: &one.tip, feature: one.feature.as_deref() });
        let running = runs.open.iter().filter(|one| one.alive != Some(false)).map(|one| &*one.run);
        let queued = runs.queued.iter().map(|one| &*one.commit).chain(runs.merging.iter().map(|one| &**one));
        let project = Project {
            main: raw.main.as_deref(),
            events: &Vec::from_iter(events),
            commits: &Vec::from_iter(commits),
            merges: &Vec::from_iter(merges),
            branches: &Vec::from_iter(branches),
            sides: &raw.sides,
            running: &Vec::from_iter(running),
            queued: &Vec::from_iter(queued),
            checks: manifest.as_ref().and_then(|said| said.get("quality_checks")),
        };
        let said = chain::Feature {
            key: &feature.key,
            id: feature.id.as_deref(),
            name: feature.name.as_deref(),
            status: feature.status.as_deref(),
            sdd: feature.sdd,
            approved: approval.is_some(),
            approved_at: approval.and_then(|one| one.at),
            spec_at: spec.times.get(FIRST).copied().flatten().filter(|_| !raw.cut),
            tasks: &spec.text,
            marks: &spec.times,
            agents: &agents,
            pieces: &|title| {
                let owns = spec.owns(&raw.root, title);
                let of = |graph| places(graph, &graph.owned(owns.iter().map(String::as_str)));
                graph.as_deref().map(of).unwrap_or_default().into_iter().map(|one| (one.id, one.name)).collect()
            },
        };
        let said = chain::chain(&project, &said).to_json();
        if let Some(whole) = whole().filter(|_| graph.is_some()) {
            *kept = (whole, said.clone()); // one without the map is worked out again
        }
        said
    }
}
