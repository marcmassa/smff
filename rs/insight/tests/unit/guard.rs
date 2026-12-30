use super::*;

#[test]
fn r3_listener_drops_unsafe_lists_and_non_finite_numbers() {
    let labels = Value::List(vec![Value::Text("missing check".into()); 20]);
    let fields = vec![
        ("failed_checks".into(), labels.clone()),
        ("mixed".into(), Value::List(vec![Value::Text("ok".into()), Value::Text("src/place".into())])),
        ("too_many".into(), Value::List(vec![Value::Text("ok".into()); 21])),
        ("duration_s".into(), Value::Float(f64::NAN)),
        ("payload".into(), Value::Dict(vec![])),
        ("harness_project".into(), Value::Text("unconfigured".into())),
    ];
    assert_eq!(guard(&fields), [("failed_checks".into(), labels)]);
}
