use std::fs::{create_dir_all, metadata, remove_dir_all, rename, write};
use std::os::unix::fs::{MetadataExt, symlink};
use std::path::PathBuf;

use super::*;

struct Place(PathBuf);

impl Place {
    fn new(name: &str) -> Self {
        let place = std::env::temp_dir().join(format!("look-{name}-{}", std::process::id()));
        create_dir_all(&place).unwrap();
        Self(place.canonicalize().unwrap())
    }

    fn at(&self, name: &str) -> String {
        self.0.join(name).to_str().unwrap().into()
    }
}

impl Drop for Place {
    fn drop(&mut self) {
        let _ = remove_dir_all(&self.0);
    }
}

#[test]
fn a_search_ends_at_its_limits_and_keeps_what_it_told() {
    let place = Place::new("limits");
    for name in ["a", "b", "c"] {
        create_dir_all(place.at(&format!("{name}/.agents"))).unwrap();
        write(place.at(&format!("{name}/{MANIFEST}")), "{}").unwrap();
    }
    for (most, end, found) in [
        (Most { seconds: 20, folders: 3, projects: 9 }, Some("folders"), 2),
        (Most { seconds: 20, folders: 9, projects: 1 }, Some("projects"), 1),
        (Most { seconds: 0, folders: 9, projects: 9 }, Some("seconds"), 0),
        (Most { seconds: 20, folders: 9, projects: 9 }, None, 3),
    ] {
        let told = Arc::new(Mutex::new(Gathered::default()));
        let hears = Arc::clone(&told);
        let said = search(&place.at(""), "/", &most, Arc::new(move |line| hears.lock().unwrap().add(line.clone()))).unwrap();
        assert_eq!(said.get("end").and_then(Value::text), end);
        assert_eq!(said.get("found").and_then(Value::list).unwrap().len(), found);
        assert_eq!(told.lock().unwrap().found.len(), found);
    }
}

#[test]
fn a_folder_that_became_a_link_is_not_entered() {
    let place = Place::new("swap");
    create_dir_all(place.at("one/in")).unwrap();
    create_dir_all(place.at("other/secret")).unwrap();
    let info = metadata(place.at("one")).unwrap();
    let which = (info.dev(), info.ino());
    assert_eq!(inner(&place.at("one"), which).unwrap().len(), 1);
    rename(place.at("one"), place.at("kept")).unwrap();
    symlink(place.at("other"), place.at("one")).unwrap();
    assert!(inner(&place.at("one"), which).is_err());
    // A link in a folder above leads to another one too.
    assert!(inner(&place.at("one/secret"), which).is_err());
}

#[test]
fn one_of_some_clones_is_the_project() {
    let one = |folder: &str, origin: Option<&str>| (folder.to_string(), origin.map(String::from));
    let web = Some("https://host/shop");
    let found = [(one("/b", web), false), (one("/a", web), false), (one("/c", Some("/a")), false), (one("/z", None), false)];
    let copies = |found: &[(Clone, bool)], known: &[Clone]| {
        let mut said: Vec<_> = clones(found, known).into_iter().collect();
        said.sort();
        said
    };
    let pair = |folder: &str, of: &str| (folder.to_string(), of.to_string());
    assert_eq!(copies(&found, &[]), [pair("/b", "/a"), pair("/c", "/a")]);
    assert_eq!(copies(&found, &[one("/y", web)]), [pair("/a", "/y"), pair("/b", "/y"), pair("/c", "/y")]);
}
