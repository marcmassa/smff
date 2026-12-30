use super::*;

const TITLES: [(&str, Option<&str>); 10] = [
    ("Read AGENTS.md whole and follow its rules. Do not touch the shop door today.", Some("Do not touch the shop door today.")),
    ("Read AGENTS.md whole and follow its rules. Do not touch the shop window.", Some("Do not touch the shop window.")),
    ("Read AGENTS.md whole and follow its rules. Paint the wall green", Some("…green")),
    ("Read AGENTS.md whole and follow its rules. Paint the wallpaper", Some("Paint the wallpaper")),
    ("# Work\nOne", Some("One")),
    ("# Work\nTwo\nThree", Some("Two")),
    (
        "Never edit v1.2 of the plans in the folder of the shop: only read",
        Some("Never edit v1.2 of the plans in the folder of the shop: only read"),
    ),
    (
        "Never edit v1.2 of the plans in the folder of the shopping list",
        Some("Never edit v1.2 of the plans in the folder of the shopping list"),
    ),
    ("Short", None),
    ("Shore", None),
];

#[test]
fn a_title_begins_where_an_order_parts_from_the_others_and_keeps_its_no() {
    let found = parted(TITLES.into_iter().map(|(text, _)| text));
    assert_eq!(TITLES.map(|(text, _)| (text, found.get(text).map(String::as_str))), TITLES);
}

#[test]
fn the_colours_of_a_terminal_go_and_the_rest_stays() {
    assert_eq!(plain("\u{1b}[1;31mred\u{1b}[0m\r\nplain \u{1b}[\u{1b}[2K\u{1b}[é"), "red\nplain \u{1b}[\u{1b}[é");
}
