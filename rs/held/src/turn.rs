//! The turn of a folder: `.turn-<device>-<inode>`, with `<who> <may>`, under a lock that all that an order started holds.
use std::fs::{File, TryLockError};
use std::io::Write;
use std::os::fd::{AsFd, BorrowedFd, OwnedFd};
use std::os::unix::fs::{FileExt, MetadataExt};
use std::path::{Path, PathBuf};

use base::error::{Found, wrong};

use crate::copies::{inside, there};
use crate::not;
use crate::place::Orders;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum May {
    Read,
    Write,
}

impl May {
    pub fn as_str(self) -> &'static str {
        if self == May::Read { "read" } else { "write" }
    }
}

/// Who has a turn. Both are empty for one that begins and does not say it yet.
#[derive(Debug, PartialEq)]
pub struct Holder {
    pub who: String,
    pub may: String,
}

impl Holder {
    /// Whether it is known that it only reads.
    pub fn reads(&self) -> bool {
        self.may == May::Read.as_str()
    }
}

/// Dropped, the folder stays taken while a process that got it lives. `free` ends it for all.
pub struct Turn(File);

impl Turn {
    /// The handle of a turn that another process took and gave to this one.
    pub fn given(handle: OwnedFd) -> Self {
        Self(handle.into())
    }

    pub fn free(self) -> Found<()> {
        self.0.unlock().map_err(Into::into)
    }
}

impl AsFd for Turn {
    fn as_fd(&self) -> BorrowedFd<'_> {
        self.0.as_fd()
    }
}

/// Also for a talk: so one sees the other.
impl Orders {
    fn turn(folder: &Path) -> Found<Option<String>> {
        Ok(there(folder)?.map(|said| format!(".turn-{}-{}", said.dev(), said.ino())))
    }

    pub fn holder(&self, folder: &Path) -> Found<Option<Holder>> {
        Self::turn(folder)?.map_or(Ok(None), |turn| self.held_by(&turn))
    }

    fn held_by(&self, turn: &str) -> Found<Option<Holder>> {
        let Some(file) = self.lockable(turn, false)? else { return Ok(None) };
        match file.try_lock_shared() {
            Ok(()) => Ok(None),
            Err(TryLockError::Error(error)) => Err(error.into()),
            Err(TryLockError::WouldBlock) => {
                let mut said = [0; 100];
                let size = file.read_at(&mut said, 0)?;
                let said = String::from_utf8_lossy(&said[..size]);
                let mut words = said.split_whitespace().map(str::to_owned);
                Ok(Some(Holder { who: words.next().unwrap_or_default(), may: words.next().unwrap_or_default() }))
            }
        }
    }

    /// Takes the turn of a folder. Refused when another one has it, or has that of one of the `copies` around or inside and the outer
    /// of the two may change files.
    pub fn lock(&self, root: &Path, who: &str, may: May, copies: &[PathBuf]) -> Found<Turn> {
        let Some(turn) = Self::turn(root)? else { return not(root, "is not there") };
        let Some(mut file) = self.lockable(&turn, true)? else { return wrong(format!("{turn} cannot be made")) };
        match file.try_lock() {
            Ok(()) => (),
            Err(TryLockError::Error(error)) => return Err(error.into()),
            Err(TryLockError::WouldBlock) => {
                let who = self.held_by(&turn)?.map(|holder| holder.who).filter(|who| !who.is_empty());
                let who = who.unwrap_or_else(|| "it is beginning".into());
                return wrong(format!("an order already runs in {}: {who}", root.display()));
            }
        }
        file.set_len(0)?;
        file.write_all(format!("{who} {}", may.as_str()).as_bytes())?;
        for other in copies {
            // After its own: of two that begin at once, one sees the other.
            let Some(has) = self.holder(other)?.filter(|has| !has.who.is_empty()) else { continue };
            let (outer, inner) = (inside(root, other)?, inside(other, root)?);
            if outer != inner && !(if outer { has.reads() } else { may == May::Read }) {
                return wrong(format!(
                    "{} runs in {}: one folder is inside the other, and the outer order may change files",
                    has.who,
                    other.display()
                ));
            }
        }
        Ok(Turn(file))
    }

    fn turns(&self) -> Found<Vec<Holder>> {
        let names = self.names()?;
        let turns = names.iter().filter(|name| name.starts_with(".turn-"));
        Ok(turns.map(|turn| self.held_by(turn)).collect::<Found<Vec<_>>>()?.into_iter().flatten().collect())
    }

    /// Whether something of an order has a turn, also of a folder that is not there any more.
    pub fn held(&self, who: &str) -> Found<bool> {
        Ok(self.turns()?.iter().any(|holder| holder.who == who))
    }

    /// Whether something works that is not known to only read.
    pub fn writes(&self) -> Found<bool> {
        Ok(self.turns()?.iter().any(|holder| !holder.reads()))
    }
}
