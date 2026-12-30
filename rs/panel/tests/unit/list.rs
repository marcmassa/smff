use super::*;

#[test]
fn only_the_last_list_stays_fresh_but_every_path_keeps_its_last_answer() {
    let mut cache = Cache::default();
    let list = || vec!["alias".into(), "other".into(), "real".into()];
    let first = cache.resolve(list(), |_, led| {
        led.insert("alias".into(), "real".into());
    });
    assert_eq!(first, ["real", "other"]);
    assert_eq!(cache.resolve(list(), |_, _| panic!()), first);
    cache.until = Some(Instant::now());
    assert_eq!(
        cache.resolve(list(), |_, led| {
            led.insert("alias".into(), "moved".into());
        }),
        ["moved", "other", "real"]
    );
    assert_eq!(cache.resolve(vec!["alias".into()], |_, _| {}), ["moved"]);
    assert_eq!(cache.resolve(list(), |_, _| {}), ["moved", "other", "real"]);
}
