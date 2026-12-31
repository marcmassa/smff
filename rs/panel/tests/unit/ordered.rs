use super::*;
use crate::json::parse_bytes;

#[test]
fn r25_an_order_never_closes_or_labels_another_clis_turn() {
    let order = parse_bytes(br#"{"id":"o-1","session":"same","cli":"claude","from":2,"to":4}"#).unwrap();
    let orders = Orders { rows: vec![order], ..Orders::default() };
    let mut raw = Raw::new("shop".into(), "shop".into(), 5);
    Arc::make_mut(&mut raw.events).push(Arc::new(Event {
        event: "turn started",
        agent: "codex".into(),
        at: 1,
        feature: None,
        worktree: None,
        fields: vec![("session", "same".said())],
    }));
    let rows = crate::swarm::worked(&worked(&orders, &raw), 5);
    assert_eq!(rows.len(), 2);
    for (row, view) in rows.iter().zip(agents(&orders, &rows, &[])) {
        let owns = row.cli == "claude-code";
        assert_eq!(row.working, Some(!owns));
        let json = parse_bytes(view.to_json().as_bytes()).unwrap();
        assert_eq!(json.get("orders").unwrap().list().unwrap().len(), usize::from(owns));
    }
}
