use super::*;
use std::fs;
use std::os::unix::fs::{PermissionsExt, symlink};
use std::path::PathBuf;

pub struct Folder(pub PathBuf);

impl Folder {
    pub fn new(name: &str) -> Self {
        let place = std::env::temp_dir().canonicalize().unwrap().join(format!("orders-{name}-{}", std::process::id()));
        fs::create_dir(&place).unwrap();
        Self(place)
    }
}

impl Drop for Folder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn put(orders: &Orders, name: &str, record: &str) -> PathBuf {
    let folder = orders.folder().join(name);
    fs::create_dir(&folder).unwrap();
    fs::write(folder.join(RECORD), record).unwrap();
    folder
}

const ENDED: &str = r#"{"result": "pass", "pid": 2, "folder": ".", "later": [1.5, "\u00e9"]}"#;

#[test]
fn r12_a_record_is_whole_private_and_never_a_link() {
    let at = Folder::new("whole");
    assert!(Orders::of(&at.0).unwrap().is_none());
    let orders = Orders::make(&at.0).unwrap();
    let id = orders.begin().unwrap();
    let record = Record::new(base::json::parse(ENDED).unwrap()).unwrap();
    orders.save(&id, &record).unwrap();
    assert_eq!(orders.find(id.as_str()).unwrap().1, record);
    let place = orders.folder().join(id.as_str()).join(RECORD);
    assert_eq!(fs::read_to_string(&place).unwrap(), ENDED, "a field that is not known stays");
    let mode = |place: &Path| fs::metadata(place).unwrap().permissions().mode() & 0o777;
    assert_eq!((mode(&place), mode(&orders.folder()), mode(place.parent().unwrap())), (0o600, 0o700, 0o700));

    // One that cannot be written: that of before stays, and nothing half done.
    fs::set_permissions(place.parent().unwrap(), fs::Permissions::from_mode(0o500)).unwrap();
    assert!(orders.save(&id, &record).is_err());
    fs::set_permissions(place.parent().unwrap(), fs::Permissions::from_mode(0o700)).unwrap();
    fs::create_dir(place.with_file_name("taken")).unwrap();
    assert!(orders.write(&id, "taken", b"x").is_err());
    assert_eq!(fs::read_dir(place.parent().unwrap()).unwrap().count(), 2);
    assert_eq!(orders.find(id.as_str()).unwrap().1, record);

    fs::rename(&place, at.0.join("kept")).unwrap();
    symlink(at.0.join("kept"), &place).unwrap();
    assert!(orders.find(id.as_str()).is_err());
    for name in ["", "o-1", "../orders/x", &format!("{}\n", id.as_str()), &id.as_str().to_uppercase()] {
        assert!(orders.find(name).unwrap_err().said().contains("is not the name of an order"), "{name}");
    }
    let other = Folder::new("linked");
    symlink(at.0.join("smff"), other.0.join("smff")).unwrap();
    assert!(Orders::of(&other.0).is_err() && Orders::make(&other.0).is_err());
}

#[test]
fn r12_only_the_oldest_that_ended_go() {
    let at = Folder::new("prune");
    let orders = Orders::make(&at.0).unwrap();
    let name = |number: usize| format!("o-{number:013}-00000a");
    put(&orders, &name(0), &ENDED.replace("pass", "running"));
    put(&orders, &name(1), "{");
    for number in 2..KEEP + 4 {
        put(&orders, &name(number), ENDED);
    }
    orders.prune().unwrap();
    let left: Vec<Id> = orders.list().unwrap().into_iter().map(|(id, _)| id).collect();
    let wanted: Vec<Id> = [0, 1].into_iter().chain(4..KEEP + 4).map(|number| Id::new(&name(number)).unwrap()).collect();
    assert_eq!(left, wanted);
}
