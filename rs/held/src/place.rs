//! Where a kind of work of a repository is: `smff/<kind>/<id>/` in the Git folder that its copies share.
//!
//! What may write can also write here. So no link is followed, no pipe is waited for, and a name is never a path.
use std::fmt::{Display, Formatter};
use std::fs::{DirBuilder, File, remove_dir_all};
use std::io::{ErrorKind, Read};
use std::marker::PhantomData;
use std::os::unix::fs::DirBuilderExt;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use base::error::{Found, Trouble, wrong};
use base::json::{Json, Value, parse_bytes};
use kernel::python::os_error;
use kernel::safe_fs::{self, Name};
use rustix::fs::{Mode, OFlags, openat};
use rustix::io::Errno;

use crate::not;
use crate::record::Record;

pub const LARGEST: u64 = 64_000_000;
/// Those that ended and stay, of each kind.
pub const KEEP: usize = 50;
pub const RECORD: &str = "order.json";

/// A kind of work: its command, the folder of all, the record of each one, how a name begins, and what one is called.
pub trait Kind {
    const NAME: &'static str;
    const FOLDER: &'static str;
    const RECORD: &'static str;
    const LETTER: &'static str;
    const ONE: &'static str;
}

pub struct Order;

impl Kind for Order {
    const NAME: &'static str = "order";
    const FOLDER: &'static str = "smff/orders";
    const RECORD: &'static str = RECORD;
    const LETTER: &'static str = "o-";
    const ONE: &'static str = "an order";
}

/// The turns and the ledger are here too, for every kind.
pub type Orders = Place<Order>;

/// The name of one: `<letter>-<13 digits of milliseconds>-<6 hex>`. The names are in the order in which they began.
#[derive(Clone, Debug, Eq, Ord, PartialEq, PartialOrd)]
pub struct Id(String);

impl Id {
    pub fn new(said: &str) -> Found<Self> {
        Self::of::<Order>(said)
    }

    pub fn of<K: Kind>(said: &str) -> Found<Self> {
        let hex = |byte: u8| matches!(byte, b'0'..=b'9' | b'a'..=b'f');
        let form = said.strip_prefix(K::LETTER).and_then(|rest| rest.split_once('-')).is_some_and(|(at, more)| {
            at.len() == 13 && at.bytes().all(|byte| byte.is_ascii_digit()) && more.len() == 6 && more.bytes().all(hex)
        });
        if form { Ok(Self(said.into())) } else { wrong(format!("{} is not the name of {}", base::text::quoted(said), K::ONE)) }
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

impl Display for Id {
    fn fmt(&self, out: &mut Formatter) -> std::fmt::Result {
        out.write_str(&self.0)
    }
}

pub fn random<const N: usize>() -> Found<[u8; N]> {
    let mut random = [0; N];
    File::open("/dev/urandom")?.read_exact(&mut random)?;
    Ok(random)
}

pub fn since_1970() -> Found<Duration> {
    SystemTime::now().duration_since(UNIX_EPOCH).map_err(|_| Trouble::Other("the clock is before 1970".into()))
}

pub struct Place<K>(PathBuf, PhantomData<K>);

impl<K: Kind> Place<K> {
    /// None: this repository had none. A link in its place, or what is no folder, is an error.
    pub fn of(common: &Path) -> Found<Option<Self>> {
        for place in ["smff", K::FOLDER] {
            match safe_fs::folder_of(common, &Name::new(&format!("{place}/any"))?, false) {
                Ok(_) => (),
                Err(Trouble::Missing(_)) => return Ok(None),
                Err(error) => return wrong(format!("{} cannot be used: {error}", common.join(place).display())),
            }
        }
        Ok(Some(Self(common.into(), PhantomData)))
    }

    pub fn required(common: &Path) -> Found<Self> {
        Self::of(common)?.ok_or_else(|| Trouble::Other(format!("this repository has no {}s", K::NAME)))
    }

    pub fn make(common: &Path) -> Found<Self> {
        for place in ["smff", K::FOLDER] {
            match DirBuilder::new().mode(0o700).create(common.join(place)) {
                Err(error) if error.kind() != ErrorKind::AlreadyExists => return Err(os_error(&error, &common.join(place))),
                _ => (),
            }
            safe_fs::folder_of(common, &Name::new(&format!("{place}/any"))?, false)?; // before anything is made in it
        }
        Self::required(common)
    }

    pub fn common(&self) -> &Path {
        &self.0
    }

    pub fn folder(&self) -> PathBuf {
        self.0.join(K::FOLDER)
    }

    pub fn at(&self, id: &Id) -> PathBuf {
        self.folder().join(id.as_str())
    }

    fn name(&self, name: &str) -> Found<Name> {
        Name::new(&format!("{}/{name}", K::FOLDER))
    }

    pub fn begin(&self) -> Found<Id> {
        let [one, two, three] = random()?;
        let id = format!("{}{:013}-{one:02x}{two:02x}{three:02x}", K::LETTER, since_1970()?.as_millis());
        let id = Id::of::<K>(&id)?;
        let folder = self.at(&id);
        DirBuilder::new().mode(0o700).create(&folder).map_err(|error| os_error(&error, &folder))?;
        Ok(id)
    }

    pub fn forget(&self, id: &Id) -> Found<()> {
        remove_dir_all(self.at(id)).map_err(Into::into)
    }

    /// A file of one, or of the place itself, whole or as it was.
    pub fn put(&self, name: &str, bytes: &[u8]) -> Found<()> {
        safe_fs::replace_own(&self.0, &self.name(name)?, bytes)
    }

    pub fn write(&self, id: &Id, name: &str, bytes: &[u8]) -> Found<()> {
        self.put(&format!("{id}/{name}"), bytes)
    }

    /// An object of JSON; None when the file is missing.
    pub fn json(&self, name: &str) -> Found<Option<Value>> {
        let failed = |why: &str| wrong(format!("{} cannot be read: {why}", self.folder().join(name).display()));
        match safe_fs::read(&self.0, &self.name(name)?, Some(LARGEST)) {
            Ok(None) => Ok(None),
            Ok(Some(bytes)) => match parse_bytes(&bytes) {
                Some(value) if value.dict().is_some() => Ok(Some(value)),
                Some(_) => failed("it is not an object of JSON"),
                None => failed("it is not valid JSON"),
            },
            Err(error) => failed(error.said()),
        }
    }

    pub fn answer(&self, id: &Id) -> Found<String> {
        let said = safe_fs::read(&self.0, &self.name(&format!("{id}/answer.md"))?, None)?;
        Ok(String::from_utf8_lossy(&said.unwrap_or_default()).into_owned())
    }

    pub fn read(&self, id: &Id, name: &str) -> Found<Value> {
        let name = format!("{id}/{name}");
        self.json(&name)?.ok_or_else(|| Trouble::Missing(format!("{} is not there", self.folder().join(name).display())))
    }

    /// A file to lock, which stays. Its handle is not for the processes that this one starts, unless it is given to them.
    pub fn lockable(&self, name: &str, make: bool) -> Found<Option<File>> {
        let (parent, last) = safe_fs::folder_of(&self.0, &self.name(name)?, false)?;
        let more = if make { OFlags::RDWR | OFlags::CREATE } else { OFlags::RDONLY };
        let flags = more | OFlags::NOFOLLOW | OFlags::NONBLOCK | OFlags::CLOEXEC;
        let place = self.folder().join(name);
        let file = match openat(&parent, &last, flags, Mode::from_raw_mode(0o600)) {
            Err(Errno::NOENT) if !make => return Ok(None),
            found => File::from(found.map_err(|error| os_error(&error.into(), &place))?),
        };
        if file.metadata()?.is_file() { Ok(Some(file)) } else { not(place, "is not a file") }
    }

    pub fn names(&self) -> Found<Vec<String>> {
        Ok(safe_fs::list(&self.0, &Name::new(K::FOLDER)?)?.into_iter().map(|(name, _)| name).collect())
    }

    /// The record of one, by the name that somebody gave.
    pub fn find(&self, name: &str) -> Found<(Id, Record)> {
        let id = Id::of::<K>(name)?;
        let record = self.record(&id)?;
        Ok((id, record))
    }

    pub fn record(&self, id: &Id) -> Found<Record> {
        Record::new(self.read(id, K::RECORD)?)
            .map_err(|_| Trouble::Other(format!("{} is not a whole record", self.at(id).join(K::RECORD).display())))
    }

    pub fn save(&self, id: &Id, record: &Record) -> Found<()> {
        self.write(id, K::RECORD, record.value().to_json().as_bytes())
    }

    /// Every one, the oldest first; for one whose record cannot be used, why.
    pub fn list(&self) -> Found<Vec<(Id, Found<Record>)>> {
        let names = self.names()?;
        let mut found: Vec<Id> = names.iter().filter_map(|name| Id::of::<K>(name).ok()).collect();
        found.sort();
        Ok(found.into_iter().map(|id| (id.clone(), self.record(&id))).collect())
    }

    /// Leaves the newest of those that ended. One whose record cannot be read stays.
    pub fn prune(&self) -> Found<()> {
        let ended: Vec<Id> = self
            .list()?
            .into_iter()
            .filter(|(_, record)| matches!(record, Ok(said) if !said.running()))
            .map(|(id, _)| id)
            .collect();
        for id in &ended[..ended.len().saturating_sub(KEEP)] {
            let _ = self.forget(id); // what cannot be deleted now is looked at again after the next one
        }
        Ok(())
    }
}
