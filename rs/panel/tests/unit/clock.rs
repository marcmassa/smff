use super::*;

#[test]
fn a_moment_has_the_forms_of_a_record() {
    let noon = 1_766_318_400;
    for (said, found) in [
        ("2025-12-21T12:00:00Z", Some(noon)),
        ("2025-12-21 12:00:00.5+00:00", Some(noon)),
        ("2025-12-21T12:00+01:00", Some(noon - 3600)),
        ("2025-12-21T12:00:00-0130", Some(noon + 5400)),
        ("1970-01-01T00:00:00+05:00", Some(-18000)),
        ("2025-12-21T12:00:00", None),
        ("2025-12-21", None),
        ("2025-12-21T24:00:00Z", None),
        ("2025-12-21T12:00:00.Z", None),
        ("2025-12-21T12:0:000Z", None),
        ("2025-12-21T12:00:00-24:00", None),
        ("1969-12-31T23:59:59Z", None),
        ("2025-02-29T00:00:00Z", None),
        ("2025-12-2ñT12:00:00Z", None),
        ("", None),
    ] {
        assert_eq!(moment(said), found, "{said}");
    }
}

#[test]
fn a_day_that_is_none_is_said() {
    assert_eq!(asked("2025-12-21").map(written).as_deref(), Ok("2025-12-21"));
    for said in ["x", "2025-1-1", "2025-01-011", "2025-02-30", "2025-+1-01", "0000-01-01"] {
        assert_eq!(asked(said), Err(format!("'{said}' is not a day, as 2026-12-21")));
    }
}

#[test]
fn days_are_numbered_and_begin() {
    for day in [-719_162, -1, 0, 59, 20_000, 2_932_895] {
        assert_eq!(dated(civil(day).0, civil(day).1, civil(day).2), Some(day));
        assert_eq!(day_of(begins(day)), day);
    }
}
