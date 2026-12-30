//! Times: a number of seconds since 1970, and the days of this machine.
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

use crate::text::quoted;
use crate::zone::Zone;

pub const DAY: i64 = 24 * 3600;

pub fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |since| since.as_secs() as i64)
}

fn zone() -> &'static Zone {
    static ZONE: OnceLock<Zone> = OnceLock::new();
    ZONE.get_or_init(Zone::system)
}

/// A time on the clock of this machine, in seconds since the 1970 of that clock.
fn local(at: i64) -> i64 {
    at + zone().offset(at)
}

/// The day of this machine that a time is in, by its number since 1970.
pub fn day_of(at: i64) -> i64 {
    local(at).div_euclid(DAY)
}

pub fn hour_of(at: i64) -> usize {
    (local(at).rem_euclid(DAY) / 3600) as usize
}

/// When a day of this machine begins.
pub fn begins(day: i64) -> i64 {
    day * DAY - zone().offset_when(day * DAY)
}

/// The day since 1970 of a date (the algorithm of Howard Hinnant).
pub(crate) fn number(year: i64, month: i64, date: i64) -> i64 {
    let year = if month <= 2 { year - 1 } else { year };
    let (age, of_age) = (year.div_euclid(400), year.rem_euclid(400));
    let of_year = (153 * ((month + 9) % 12) + 2) / 5 + date - 1;
    age * 146_097 + of_age * 365 + of_age / 4 - of_age / 100 + of_year - 719_468
}

/// The year, the month and the day of a number of days since 1970.
pub fn civil(day: i64) -> (i64, i64, i64) {
    let day = day + 719_468;
    let (age, of_age) = (day.div_euclid(146_097), day.rem_euclid(146_097));
    let year = (of_age - of_age / 1460 + of_age / 36_524 - of_age / 146_096) / 365;
    let of_year = of_age - (365 * year + year / 4 - year / 100);
    let month = (5 * of_year + 2) / 153;
    let (date, month) = (of_year - (153 * month + 2) / 5 + 1, if month < 10 { month + 3 } else { month - 9 });
    (year + age * 400 + i64::from(month <= 2), month, date)
}

/// `2026-12-21`.
pub fn written(day: i64) -> String {
    let (year, month, date) = civil(day);
    format!("{year:04}-{month:02}-{date:02}")
}

/// The number of a date that exists.
pub fn dated(year: i64, month: i64, date: i64) -> Option<i64> {
    let found = number(year, month, date);
    ((1..=9999).contains(&year) && civil(found) == (year, month, date)).then_some(found)
}

fn date(text: &str) -> Option<i64> {
    let [year, month, day] = [text.get(..4)?, text.get(5..7)?, text.get(8..)?].map(|part| part.parse().ok());
    dated(year?, month?, day?).filter(|&day| written(day) == text)
}

/// The day that a request names, as `2026-12-21`.
pub fn asked(text: &str) -> Result<i64, String> {
    date(text).ok_or_else(|| format!("{} is not a day, as 2026-12-21", quoted(text)))
}

/// A time that a record says: `2026-12-21T12:00:00Z`, with or without its seconds and a fraction, or with another zone.
pub fn moment(text: &str) -> Option<i64> {
    let day = date(text.get(..10)?).filter(|&day| day >= 0)?;
    let said = text.get(10..)?.strip_prefix(['T', ' '])?;
    let (said, zone) = match said.strip_suffix('Z') {
        Some(said) => (said, 0),
        None => {
            let (said, zone) = said.split_at(said.rfind(['+', '-'])?);
            let far = seconds(&zone[1..])?;
            (said, if zone.starts_with('-') { -far } else { far })
        }
    };
    let (said, part) = said.split_once('.').unwrap_or((said, "0"));
    let is_number = !part.is_empty() && part.bytes().all(|one| one.is_ascii_digit());
    is_number.then_some(day * DAY + seconds(said)? - zone)
}

/// The seconds of `12:00`, `12:00:00` or `1200`.
fn seconds(said: &str) -> Option<i64> {
    let is_long = said.len() == 8;
    let marks = said.match_indices(':').map(|(place, _)| place);
    if !marks.eq(if is_long {
        vec![2, 5]
    } else if said.len() == 5 {
        vec![2]
    } else {
        vec![]
    }) {
        return None;
    }
    let said = said.replace(':', "");
    let part = |place: usize, most: i64| {
        let part = said.get(place..place + 2).filter(|part| part.bytes().all(|one| one.is_ascii_digit()))?;
        part.parse().ok().filter(|part| *part <= most)
    };
    let last = if is_long { part(4, 59)? } else { 0 };
    (said.len() == if is_long { 6 } else { 4 }).then_some(part(0, 23)? * 3600 + part(2, 59)? * 60 + last)
}

#[cfg(test)]
#[path = "../tests/unit/clock.rs"]
mod tests;
