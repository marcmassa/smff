use super::*;

const TEXT: &str = "# a note\nfiles always docs/\nsuites always test_docs\nfiles orders .agents/panel/order*.js rs/orders/\nfiles panel .agents/panel/panel*.js .agents/panel/panel_orders.js\nfiles orders .agents/panel/panel_orders.js\nsuites orders test_orders\nsuites panel test_panel\n";

fn said(text: &str, names: &[&str]) -> Result<String, String> {
    let names: Vec<String> = names.iter().map(|name| (*name).to_owned()).collect();
    match need(text, &names) {
        Ok(Need::Zones(_, suites)) => Ok(suites.into_iter().collect::<Vec<_>>().join(" ")),
        Ok(Need::All(why)) => Err(why),
        Err(error) => Err(error.to_string()),
    }
}

#[test]
fn r14_a_change_needs_the_suites_of_its_zones_and_the_common_ones() {
    assert_eq!(said(TEXT, &["docs/a.md"]).unwrap(), "test_docs");
    assert_eq!(said(TEXT, &["rs/orders/src/lib.rs"]).unwrap(), "test_docs test_orders");
    assert_eq!(said(TEXT, &[".agents/panel/orders.js", ".agents/panel/panel.js"]).unwrap(), "test_docs test_orders test_panel");
    assert_eq!(said(TEXT, &[".agents/panel/panel_orders.js"]).unwrap(), "test_docs test_orders test_panel");
}

#[test]
fn r14_what_the_list_does_not_say_needs_every_suite() {
    assert!(said(TEXT, &["docs/a.md", "tests/zones.txt"]).unwrap_err().contains("tests/zones.txt"));
    // A file that was moved from a zone to a place without one.
    assert!(said(TEXT, &["rs/orders/src/a.rs", "rs/kernel/src/a.rs"]).unwrap_err().contains("rs/kernel/src/a.rs"));
    assert!(said(TEXT, &[".agents/panel/order/deep.js"]).is_err());
}

#[test]
fn r14_a_list_that_is_broken_needs_every_suite() {
    for more in
        ["files", "files orders", "file orders a", "files orders *", "files orders a*b*c", "files new a", "suites new test_a"]
    {
        assert!(said(&format!("{TEXT}{more}\n"), &["docs/a.md"]).is_err(), "{more}");
    }
    assert!(said("files orders a\nsuites orders test_a\n", &["a"]).is_err());
    assert!(said("", &[]).is_err());
}
