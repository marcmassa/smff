use super::*;

fn of(more: &str) -> Result<Event, Skipped> {
    event_of(format!("{{\"at\": \"2025-12-21T12:00:00Z\", {more}}}").as_bytes())
}

#[test]
fn the_table_is_the_one_of_the_public_format() {
    let schema = crate::json::parse(include_str!("../../../../.agents/schemas/activity.json")).unwrap();
    let events = schema.get("events").unwrap();
    assert_eq!(events.dict().unwrap().len(), KNOWN.len());
    for (event, fields) in KNOWN {
        let said = events.get(event).unwrap().get("fields").unwrap().dict().unwrap();
        assert_eq!(said.len(), fields.len(), "{event}");
        assert!(fields.iter().map(|(name, _)| *name).eq(said.iter().map(|(name, _)| name.as_str())), "{event}");
    }
}

#[test]
fn a_line_has_every_field_of_its_event_and_nothing_else() {
    let found =
        of(r#""v": 1, "event": "phase checked", "phase": 2, "phases": -1, "result": "x", "other": 1, "agent": "a b""#).unwrap();
    assert_eq!((found.count("phase"), found.get("phases"), found.agent.as_str()), (Some(2), Some(&Value::Null), "unknown"));
    assert!(found.get("result") == Some(&Value::Null) && found.get("other").is_none());
}

#[test]
fn a_line_that_is_not_known_says_why() {
    assert_eq!(of(r#""v": 1, "event": "other""#), Err(Skipped::Events));
    assert_eq!(of(r#""v": 2, "event": "other""#), Err(Skipped::Versions));
    assert_eq!(of(r#""v": true, "event": "spec started""#), Err(Skipped::Lines));
    assert_eq!(event_of(b"[]"), Err(Skipped::Lines));
    assert_eq!(event_of(br#"{"v": 1, "event": "spec started", "at": 5}"#), Err(Skipped::Lines));
}
