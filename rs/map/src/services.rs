//! The services of the compose files: the applications that they build and the stores.
use std::collections::HashMap;

use crate::compose::{Build, Service, parse};
use crate::names::store;
use crate::{Kind, Member, Piece, Work, folder_of, resolve};

pub(crate) fn is_compose(name: &str) -> bool {
    let Some(stem) = name.strip_suffix(".yml").or_else(|| name.strip_suffix(".yaml")) else { return false };
    ["compose", "docker-compose"]
        .iter()
        .any(|one| stem.strip_prefix(one).is_some_and(|rest| rest.is_empty() || rest.starts_with(['.', '-'])))
}

pub(crate) fn read(work: &mut Work, mut files: Vec<&str>) {
    files.sort_by_key(|file| (file.matches('/').count(), *file));
    let mut known = Known::default();
    for file in files {
        let Some(said) = work.text(file) else { continue };
        let Some(compose) = parse(&said) else {
            work.problem(file, "broken", "");
            continue;
        };
        if compose.more {
            work.problem(file, "more", "");
        }
        // First those that have the name of a piece: the others can be the same code.
        let mut here: HashMap<&str, String> = HashMap::new();
        for service in &compose.services {
            if let Some(id) = by_name(work, service) {
                known.builds.entry(key(file, service)).or_insert_with(|| (file.into(), id.clone()));
                here.insert(&service.name, id);
            }
        }
        for service in &compose.services {
            if !here.contains_key(service.name.as_str())
                && let Some(id) = known.piece(work, file, service)
            {
                here.insert(&service.name, id);
            }
        }
        for service in &compose.services {
            for need in &service.needs {
                if let (Some(from), Some(to)) = (here.get(service.name.as_str()), here.get(need.as_str())) {
                    work.uses(from, to, true);
                }
            }
        }
    }
}

type Key = Option<(String, String)>;

/// What the files of before said, for one that says the same with another name.
#[derive(Default)]
struct Known {
    builds: HashMap<Key, (String, String)>,
    stores: HashMap<&'static str, (String, String)>,
}

fn context(file: &str, build: &Build) -> Option<String> {
    resolve(folder_of(file), &build.context).filter(|_| !build.context.contains("://"))
}

fn key(file: &str, service: &Service) -> Key {
    let build = service.build.as_ref()?;
    let context = context(file, build)?;
    let dockerfile = resolve(&context, &build.dockerfile)?;
    Some((context, dockerfile))
}

/// The piece that a service builds and whose name it has, alone or after another word.
fn by_name(work: &Work, service: &Service) -> Option<String> {
    service.build.as_ref()?;
    let same = |name: &str| service.name.strip_suffix(name).is_some_and(|rest| rest.is_empty() || rest.ends_with(['-', '_']));
    let runs = work.pieces.values().filter(|piece| piece.kind <= Kind::App && piece.path.is_some());
    runs.filter(|piece| !piece.name.is_empty() && same(&piece.name))
        .max_by_key(|piece| piece.name.len())
        .map(|piece| piece.id.clone())
}

impl Known {
    fn piece(&mut self, work: &mut Work, file: &str, service: &Service) -> Option<String> {
        let name = base::text::clean_to(&service.name, crate::NAME);
        let Some(build) = &service.build else {
            let tech = store(&service.image)?.tech;
            let id = format!("store:{}", service.name);
            if let Some((of, before)) = self.stores.get(tech)
                && (of != file || *before == id)
            {
                return Some(before.clone());
            }
            work.add(Piece::apart(id.clone(), &name, Kind::Store, tech));
            self.stores.entry(tech).or_insert_with(|| (file.into(), id.clone()));
            return Some(id);
        };
        let key = key(file, service);
        let same = self.builds.get(&key).filter(|_| key.is_some()).cloned();
        if let Some((of, id)) = &same
            && of != file
        {
            return Some(id.clone());
        }
        let context = context(file, build);
        let id = match (&same, &context) {
            (None, Some(context)) => {
                // The code is that of a piece with this folder, or with the one of the Dockerfile.
                let of = resolve(context, &build.dockerfile).map(|one| folder_of(&one).to_owned());
                [Some(context.clone()), of].into_iter().flatten().find(|one| work.pieces.contains_key(one))
            }
            _ => None,
        };
        let id = id.unwrap_or_else(|| {
            let id = format!("service:{}", service.name);
            let mut piece = Piece::apart(id.clone(), &name, Kind::App, "Docker");
            let code = same.as_ref().and_then(|(_, id)| work.pieces.get(id));
            if let Some(code) = code {
                // Another program of the same code: it shows its files, and they are of the first one.
                (piece.path, piece.tech) = (code.path.clone(), code.tech.clone());
                piece.libraries = code.libraries.clone();
            } else if let Some(context) = context.filter(|one| *one == "." || work.folders.contains(one.as_str())) {
                piece.members.push(Member { path: context.clone(), name });
                piece.path = Some(context);
            }
            work.add(piece);
            id
        });
        self.builds.entry(key).or_insert_with(|| (file.into(), id.clone()));
        Some(id)
    }
}
