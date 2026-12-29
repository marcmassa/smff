//! Times: a number of seconds since 1970, and the days of this machine. The forms of a text are those of Python's `datetime`.
use std::sync::OnceLock;
use std::time::{SystemTime, UNIX_EPOCH};

use jiff::Timestamp;
use jiff::tz::{AmbiguousOffset, Offset, TimeZone};

use crate::chars::digit;
use crate::text::quoted;

pub const DAY: i64 = 24 * 3600;

pub fn now() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |since| since.as_secs() as i64)
}

fn zone() -> &'static TimeZone {
    static ZONE: OnceLock<TimeZone> = OnceLock::new();
    ZONE.get_or_init(TimeZone::system)
}

/// A time on the clock of this machine, in seconds since the 1970 of that clock.
fn local(at: i64) -> i64 {
    let there = Timestamp::from_second(at.clamp(Timestamp::MIN.as_second(), Timestamp::MAX.as_second()));
    at + there.map_or(0, |there| zone().to_offset(there).seconds().into())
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
    let (year, month, date) = civil(day);
    let offset = jiff::civil::Date::new(year as i16, month as i8, date as i8).map(|date| {
        match zone().to_ambiguous_timestamp(date.at(0, 0, 0, 0)).offset() {
            AmbiguousOffset::Unambiguous { offset } => offset,
            AmbiguousOffset::Gap { before, .. } | AmbiguousOffset::Fold { before, .. } => before,
        }
    });
    day * DAY - i64::from(offset.unwrap_or(Offset::UTC).seconds())
}

/// The day since 1970 of a date (the algorithm of Howard Hinnant).
fn number(year: i64, month: i64, date: i64) -> i64 {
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

/// The day that a request names, as `strptime` with `%Y-%m-%d` reads it; else what Python says of it.
pub fn asked(text: &str) -> Result<i64, String> {
    let wrong = || format!("time data {} does not match format '%Y-%m-%d'", quoted(text));
    let said: Vec<char> = text.chars().collect();
    let year = said.get(..4).and_then(|part| part.iter().try_fold(0, |all, &one| Some(all * 10 + i64::from(digit(one)?))));
    let year = year.filter(|_| said.get(4) == Some(&'-')).ok_or_else(wrong)?;
    let one = |place: usize| said.get(place).copied().unwrap_or('\0');
    let (month, at) = match (one(5), one(6), one(7)) {
        ('1', second @ '0'..='2', '-') => (10 + second as i64 - '0' as i64, 8),
        ('0', second @ '1'..='9', '-') => (second as i64 - '0' as i64, 8),
        (first @ '1'..='9', '-', _) => (first as i64 - '0' as i64, 7),
        _ => return Err(wrong()),
    };
    let value = |one| i64::from(digit(one).unwrap_or(0));
    let (date, end) = match (one(at), one(at + 1)) {
        ('3', second @ '0'..='1') => (30 + value(second), at + 2),
        (first @ '1'..='2', second) if digit(second).is_some() => (value(first) * 10 + value(second), at + 2),
        ('0' | ' ', second @ '1'..='9') => (value(second), at + 2),
        (first @ '1'..='9', _) => (value(first), at + 1),
        _ => return Err(wrong()),
    };
    if end < said.len() {
        return Err(format!("unconverted data remains: {}", said[end..].iter().collect::<String>()));
    }
    if year == 0 || (year, month, date) == (1, 1, 1) {
        return Err("year 0 is out of range".into());
    }
    let day = dated(year, month, date).ok_or("day is out of range for month")?;
    if (year, month, date) == (9999, 12, 31) { Err("date value out of range".into()) } else { Ok(day) }
}

/// A time that a record says, with its zone, in any of the forms of ISO 8601 that `datetime.fromisoformat` takes.
pub fn moment(text: &str) -> Option<i64> {
    let said = text.replace('Z', "+00:00");
    let units: Vec<char> = said.chars().collect();
    let place = separator(&units)?;
    let day = date_of(units.get(..place)?)?;
    let (clock, zone) = clock_of(units.get(place + 1..)?)?;
    if clock[0] > 23 || clock[1] > 59 || clock[2] > 59 {
        return None;
    }
    let (sign, zone) = zone?;
    let millionths = |part: [i64; 4]| (part[0] * 3600 + part[1] * 60 + part[2]) * 1_000_000 + part[3];
    let zone = millionths(zone);
    if zone >= DAY * 1_000_000 || civil(day).0 < 1970 {
        return None;
    }
    Some((day * DAY * 1_000_000 + millionths(clock) - sign * zone) / 1_000_000)
}

fn separator(said: &[char]) -> Option<usize> {
    let is_digit = |place: usize| said.get(place).is_some_and(char::is_ascii_digit);
    match said.len() {
        0..=6 => return None,
        7 => return Some(7),
        _ => {}
    }
    if said[4] == '-' {
        if said[5] != 'W' {
            return Some(10);
        }
        if said.get(8) != Some(&'-') {
            return Some(8);
        }
        return if said.len() == 9 { None } else { Some(if is_digit(10) { 8 } else { 10 }) };
    }
    if said[4] != 'W' {
        return Some(8);
    }
    let end = (7..).find(|&place| !is_digit(place))?;
    Some(if end < 9 {
        end
    } else if end % 2 == 0 {
        7
    } else {
        8
    })
}

fn two(said: &[char], from: usize, size: usize) -> Option<i64> {
    let part = said.get(from..from + size)?;
    part.iter().try_fold(0, |all, one| Some(all * 10 + i64::from(one.to_digit(10)?)))
}

fn date_of(said: &[char]) -> Option<i64> {
    let year = two(said, 0, 4)?;
    let dash = usize::from(said.get(4) == Some(&'-'));
    let same = |place: usize| (said.get(place) == Some(&'-')) == (dash == 1);
    let place = 4 + dash;
    if said.get(place) == Some(&'W') {
        let week = two(said, place + 1, 2)?;
        let place = place + 3;
        let day = if said.len() > place { same(place).then(|| two(said, place + dash, 1))?? } else { 1 };
        if !(1..=9999).contains(&year) || !(1..=7).contains(&day) || !(1..=53).contains(&week) {
            return None;
        }
        // The fourth of January is always in the first week, which begins on a Monday.
        let first = |year| {
            let fourth = number(year, 1, 4);
            fourth - (fourth + 3).rem_euclid(7)
        };
        let found = first(year) + (week - 1) * 7 + day - 1;
        return (week < 53 || first(year + 1) - first(year) == 53 * 7).then_some(found);
    }
    let month = two(said, place, 2)?;
    let day = same(place + 2).then(|| two(said, place + 2 + dash, 2))??;
    dated(year, month, day)
}

type Clock = [i64; 4];

/// The hour of a text, and its zone with the sign.
fn clock_of(said: &[char]) -> Option<(Clock, Option<(i64, Clock)>)> {
    let sign = said.iter().position(|&one| one == '-').or_else(|| said.iter().position(|&one| one == '+'));
    let Some(place) = sign else { return Some((parts(said)?, None)) };
    let zone = &said[place + 1..];
    if matches!(zone.len(), 0 | 1 | 3) {
        return None;
    }
    Some((parts(&said[..place])?, Some((if said[place] == '-' { -1 } else { 1 }, parts(zone)?))))
}

/// `HH[:MM[:SS[.fraction]]]`, with the marks between or without them.
fn parts(said: &[char]) -> Option<Clock> {
    let (mut found, mut at, mut marks) = ([0; 4], 0, false);
    for (place, part) in found.iter_mut().take(3).enumerate() {
        *part = two(said, at, 2)?;
        at += 2;
        let next = said.get(at);
        marks = if place == 0 { next == Some(&':') } else { marks };
        if next.is_none() || place == 2 {
            break;
        }
        if marks && next != Some(&':') {
            return None;
        }
        at += usize::from(marks);
    }
    if at < said.len() {
        let rest = said.get(at + 1..).filter(|rest| matches!(said[at], '.' | ',') && !rest.is_empty())?;
        if !rest.iter().all(char::is_ascii_digit) {
            return None;
        }
        found[3] = two(rest, 0, rest.len().min(6))? * 10_i64.pow(6 - rest.len().min(6) as u32);
    }
    Some(found)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_moment_has_the_forms_of_iso() {
        let noon = 1_766_318_400;
        for (said, found) in [
            ("2025-12-21T12:00:00Z", Some(noon)),
            ("20251221T1200Z", Some(noon)),
            ("2025-12-21 12:00:00,5+00:00", Some(noon)),
            ("2025-12-21ñ12:00+01:00:30", Some(noon - 3630)),
            ("2025-W01-1T12Z", Some(1_735_560_000)),
            ("1970-01-01T00:00:00+05:00", Some(-18000)),
            ("2025-12-21T12:00:00+01:00:00.5", Some(noon - 3601)),
            ("2025-12-21T12:00:00", None),
            ("20251221Z", None),
            ("2025-12-21T24:00:00Z", None),
            ("2025-12-21T12:00:00.Z", None),
            ("2025-12-21T12:00:00-24:00", None),
            ("1969-12-31T23:59:59Z", None),
            ("2025-02-29T00:00:00Z", None),
            ("", None),
        ] {
            assert_eq!(moment(said), found, "{said}");
        }
    }

    #[test]
    fn a_day_that_is_none_is_said_as_python_does() {
        assert_eq!(asked("2025-12-21").map(written).as_deref(), Ok("2025-12-21"));
        assert_eq!(asked("2025-1-1").map(written).as_deref(), Ok("2025-01-01"));
        for (said, why) in [
            ("x", "time data 'x' does not match format '%Y-%m-%d'"),
            ("2025-01-011", "unconverted data remains: 1"),
            ("2025-02-30", "day is out of range for month"),
            ("9999-12-31", "date value out of range"),
        ] {
            assert_eq!(asked(said), Err(why.into()));
        }
    }

    #[test]
    fn days_are_numbered_and_begin() {
        for day in [-719_162, -1, 0, 59, 20_000, 2_932_895] {
            assert_eq!(dated(civil(day).0, civil(day).1, civil(day).2), Some(day));
            assert_eq!(day_of(begins(day)), day);
        }
    }
}
