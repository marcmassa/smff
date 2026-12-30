use super::*;

#[test]
fn a_file_is_behind_only_when_nobody_changed_it() {
    let file = |digest: &str| Entry { sha256: Some(digest.into()), accepted: None, is_seed: false };
    let (old, new, seed) = (file("a"), file("b"), Entry { is_seed: true, ..file("a") });
    let unknown = Entry { sha256: None, accepted: None, is_seed: false };
    let accepted = Entry { accepted: Some("a".into()), ..unknown.clone() };
    for (installed, incoming, current, action) in [
        (Some(&old), Some(&new), Some("a"), Action::Replace),
        (Some(&old), Some(&new), Some("b"), Action::Leave),
        (Some(&old), Some(&new), Some("c"), Action::Conflict),
        (Some(&old), Some(&new), None, Action::Conflict),
        (None, Some(&new), None, Action::Add),
        (None, Some(&new), Some("a"), Action::Conflict),
        (Some(&unknown), Some(&new), Some("a"), Action::Conflict),
        (Some(&accepted), Some(&new), Some("a"), Action::Replace),
        (Some(&accepted), None, Some("a"), Action::Conflict),
        (Some(&old), None, Some("a"), Action::Remove),
        (Some(&old), None, Some("c"), Action::Conflict),
        (Some(&unknown), None, Some("c"), Action::Conflict),
        (Some(&old), None, None, Action::Leave),
        (Some(&seed), None, Some("c"), Action::Leave),
        (Some(&seed), Some(&new), Some("c"), Action::Leave),
    ] {
        assert_eq!(decide(installed, incoming, current), action, "{installed:?} {incoming:?} {current:?}");
    }
}
