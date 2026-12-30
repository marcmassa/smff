//! The time zone of this machine: that of `TZ`, or `/etc/localtime`, as the system keeps it (TZif, RFC 9636) and with the rule at its
//! end for the years that its table does not reach. What cannot be read is UTC, as for the C library.
use crate::clock::{DAY, civil, number};

/// The day of a year when the clock changes.
#[derive(Clone, Copy)]
enum Day {
    /// From 1, and never counts the 29 of February.
    Julian(i64),
    /// From 0.
    Plain(i64),
    /// Month, week (5 is the last) and day of the week, from Sunday.
    Week(i64, i64, i64),
}

#[derive(Clone, Copy)]
struct Change {
    day: Day,
    time: i64,
}

impl Change {
    /// When it is in a year, in the clock that ends with it.
    fn of(self, year: i64) -> i64 {
        let first = number(year, 1, 1);
        let is_leap = number(year + 1, 1, 1) - first == 366;
        let day = match self.day {
            Day::Julian(day) => first + day - 1 + i64::from(is_leap && day > 59),
            Day::Plain(day) => first + day,
            Day::Week(month, week, day) => {
                let start = number(year, month, 1);
                let next = if month == 12 { number(year + 1, 1, 1) } else { number(year, month + 1, 1) };
                // The first of January of 1970 was a Thursday.
                let found = start + (day - (start + 4)).rem_euclid(7) + (week - 1) * 7;
                if found < next { found } else { found - 7 }
            }
        };
        day * DAY + self.time
    }
}

/// `CET-1CEST,M3.5.0,M10.5.0/3`: seconds to the east, and those of the summer with its two changes.
struct Rule {
    usual: i64,
    summer: Option<(i64, Change, Change)>,
}

impl Rule {
    fn read(said: &str) -> Option<Self> {
        let mut left = Left(said.as_bytes());
        left.name()?;
        let usual = -left.time()?;
        if left.0.is_empty() {
            return Some(Rule { usual, summer: None });
        }
        left.name()?;
        let summer = if matches!(left.0.first(), None | Some(b',')) { usual + 3600 } else { -left.time()? };
        if left.0.is_empty() {
            left = Left(b",M3.2.0,M11.1.0"); // what the C library takes
        }
        let changes = (left.change()?, left.change()?);
        left.0.is_empty().then_some(Rule { usual, summer: Some((summer, changes.0, changes.1)) })
    }

    fn offset(&self, at: i64) -> i64 {
        let Some((summer, start, end)) = self.summer else { return self.usual };
        let year = civil((at + self.usual).div_euclid(DAY)).0;
        let (start, end) = (start.of(year) - self.usual, end.of(year) - summer);
        let is_summer = if start < end { (start..end).contains(&at) } else { !(end..start).contains(&at) };
        if is_summer { summer } else { self.usual }
    }
}

struct Left<'a>(&'a [u8]);

impl Left<'_> {
    fn take(&mut self, wanted: u8) -> bool {
        let is_there = self.0.first() == Some(&wanted);
        self.0 = &self.0[usize::from(is_there)..];
        is_there
    }

    fn name(&mut self) -> Option<()> {
        let end = if self.take(b'<') {
            self.0.iter().position(|&one| one == b'>')? + 1
        } else {
            self.0.iter().position(|one| !one.is_ascii_alphabetic()).unwrap_or(self.0.len())
        };
        self.0 = &self.0[end..];
        (end > 2).then_some(())
    }

    fn number(&mut self) -> Option<i64> {
        let end = self.0.iter().position(|one| !one.is_ascii_digit()).unwrap_or(self.0.len());
        let (said, left) = self.0.split_at(end);
        self.0 = left;
        std::str::from_utf8(said).ok()?.parse().ok().filter(|&found: &i64| found < 1000)
    }

    /// `[+-]hh[:mm[:ss]]`
    fn time(&mut self) -> Option<i64> {
        let sign = if self.take(b'-') { -1 } else { i64::from(self.take(b'+')).max(1) };
        let mut found = self.number()? * 3600;
        for unit in [60, 1] {
            if !self.take(b':') {
                break;
            }
            found += self.number()? * unit;
        }
        Some(sign * found)
    }

    fn change(&mut self) -> Option<Change> {
        if !self.take(b',') {
            return None;
        }
        let day = if self.take(b'M') {
            let (month, _, week, _, day) = (self.number()?, self.take(b'.'), self.number()?, self.take(b'.'), self.number()?);
            ((1..=12).contains(&month) && (1..=5).contains(&week) && day < 7).then_some(Day::Week(month, week, day))?
        } else if self.take(b'J') {
            Day::Julian(self.number()?)
        } else {
            Day::Plain(self.number()?)
        };
        Some(Change { day, time: if self.take(b'/') { self.time()? } else { 7200 } })
    }
}

pub struct Zone {
    /// Of each change, when it is and the seconds to the east since then.
    changes: Vec<(i64, i64)>,
    before: i64,
    after: Option<Rule>,
}

impl Zone {
    const UTC: Zone = Zone { changes: Vec::new(), before: 0, after: None };

    /// The zone of this machine.
    pub fn system() -> Self {
        let said = std::env::var("TZ").ok();
        let Some(name) = said.as_deref().map(|said| said.strip_prefix(':').unwrap_or(said)) else {
            return Self::file("/etc/localtime").unwrap_or(Self::UTC);
        };
        if name.is_empty() {
            return Self::UTC;
        }
        if name.starts_with('/') {
            return Self::file(name).unwrap_or(Self::UTC);
        }
        let own = std::env::var("TZDIR").ok();
        let mut folders = own.as_deref().into_iter().chain(["/usr/share/zoneinfo", "/usr/share/lib/zoneinfo", "/etc/zoneinfo"]);
        let is_plain = !name.split('/').any(|part| matches!(part, "" | "." | ".."));
        let found = folders.find_map(|folder| is_plain.then(|| Self::file(&format!("{folder}/{name}")))?);
        let rule = || Rule::read(name).map(|rule| Zone { after: Some(rule), ..Self::UTC });
        found.or_else(rule).unwrap_or(Self::UTC)
    }

    fn file(place: &str) -> Option<Self> {
        Self::read(&std::fs::read(place).ok()?)
    }

    pub fn read(data: &[u8]) -> Option<Self> {
        let first = Table::read(data, 4)?;
        if data[4] == 0 {
            return first.zone(None);
        }
        // Since the second version there is another table, with times of 64 bits, and the rule.
        let table = Table::read(data.get(first.end..)?, 8)?;
        let rule = table.data.get(table.end..)?.strip_prefix(b"\n")?;
        let rule = std::str::from_utf8(rule.split(|&one| one == b'\n').next()?).ok()?;
        table.zone(if rule.is_empty() { None } else { Some(Rule::read(rule)?) })
    }

    /// Seconds to the east at a time.
    pub fn offset(&self, at: i64) -> i64 {
        match (self.changes.partition_point(|(from, _)| *from <= at), &self.after) {
            (place, Some(rule)) if place == self.changes.len() => rule.offset(at),
            (0, _) => self.before,
            (place, _) => self.changes[place - 1].1,
        }
    }

    /// Seconds to the east when the clocks of this zone say `said`. If they say it twice, or never, those of before the change.
    pub fn offset_when(&self, said: i64) -> i64 {
        let (before, after) = (self.offset(said - DAY), self.offset(said + DAY));
        let holds = |offset: i64| self.offset(said - offset) == offset;
        if !holds(before) && holds(after) { after } else { before }
    }
}

struct Table<'a> {
    data: &'a [u8],
    /// How many changes and how many kinds of time.
    counts: (usize, usize),
    wide: usize,
    end: usize,
}

impl<'a> Table<'a> {
    fn read(data: &'a [u8], wide: usize) -> Option<Self> {
        if data.len() < 44 || !data.starts_with(b"TZif") {
            return None;
        }
        let count = |place: usize| Some(whole(data, 20 + 4 * place, 4)? as usize & 0xff_ffff);
        let (utc, standard, leaps, changes, kinds, letters) = (count(0)?, count(1)?, count(2)?, count(3)?, count(4)?, count(5)?);
        let end = 44 + changes * (wide + 1) + kinds * 6 + letters + leaps * (wide + 4) + standard + utc;
        (kinds > 0 && end <= data.len()).then_some(Table { data, counts: (changes, kinds), wide, end })
    }

    fn zone(&self, after: Option<Rule>) -> Option<Zone> {
        let (changes, kinds) = self.counts;
        let kind = |one: usize| (one < kinds).then(|| whole(self.data, 44 + changes * (self.wide + 1) + one * 6, 4))?;
        let one = |at: usize| {
            let place = usize::from(self.data[44 + changes * self.wide + at]);
            Some((whole(self.data, 44 + at * self.wide, self.wide)?, kind(place)?))
        };
        Some(Zone { changes: (0..changes).map(one).collect::<Option<_>>()?, before: kind(0)?, after })
    }
}

/// A number of the file, with its sign.
fn whole(data: &[u8], from: usize, size: usize) -> Option<i64> {
    let part = data.get(from..from + size)?;
    let start = if part[0] > 127 { -1 } else { 0 };
    Some(part.iter().fold(start, |all, &byte| all << 8 | i64::from(byte)))
}
