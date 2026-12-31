use super::*;

fn drawn(uses: &[(&str, &str, bool)]) -> Vec<String> {
    let place = HashMap::from([("a", 0), ("b", 1), ("c", 2), ("d", 3)]);
    let uses = uses.iter().map(|(from, to, declared)| (((*from).to_owned(), (*to).to_owned()), *declared)).collect();
    reduce(uses, &place).0.into_iter().map(|(from, to, _)| from + &to).collect()
}

#[test]
fn a_connection_that_another_path_explains_is_not_drawn() {
    assert_eq!(drawn(&[("a", "b", true), ("b", "c", true), ("a", "c", true)]), ["ab", "bc"]);
    // What is deduced explains nothing that is declared.
    assert_eq!(drawn(&[("a", "b", false), ("b", "c", true), ("a", "c", true)]), ["ab", "ac", "bc"]);
    assert_eq!(drawn(&[("a", "b", true), ("b", "c", true), ("a", "c", false)]), ["ab", "bc"]);
    // A circle keeps a way to each one.
    assert_eq!(drawn(&[("a", "b", true), ("b", "a", true)]), ["ab", "ba"]);
}

#[test]
fn a_longer_path_can_hide_a_shortcut_but_not_its_own_first_step() {
    let cycle = [("a", "b", true), ("b", "c", true), ("c", "a", true), ("c", "d", true)];
    let mut edges = cycle.to_vec();
    edges.push(("a", "d", true));
    assert_eq!(drawn(&edges), ["ab", "bc", "ca", "cd"]);
    // Now a -> d must stay, so c -> a -> d explains c -> d.
    edges[1].2 = false;
    assert_eq!(drawn(&edges), ["ab", "ad", "bc", "ca"]);
}

#[test]
fn all_directed_triangles_keep_the_same_visible_and_hidden_edges() {
    // On three nodes the only alternative to a direct edge goes through the third node.
    // Use positions on both sides of 64 and the last position of a full map.
    let place = HashMap::from([("a", MOST - 1), ("b", 0), ("c", 64)]);
    let nodes = ["a", "b", "c"];
    for mut code in 0..3_usize.pow(6) {
        let mut edges = BTreeMap::new();
        for from in nodes {
            for to in nodes.into_iter().filter(|to| *to != from) {
                if code % 3 != 0 {
                    edges.insert((from, to), code % 3 == 2);
                }
                code /= 3;
            }
        }
        let mut kept = edges.clone();
        for required in [false, true] {
            for (&(from, to), &declared) in &edges {
                let via = nodes.into_iter().find(|&n| n != from && n != to).unwrap();
                let usable = |edge| kept.get(&edge).is_some_and(|&given| given || !required);
                if declared == required && usable((from, via)) && usable((via, to)) {
                    kept.remove(&(from, to));
                }
            }
        }
        let input = edges.iter().map(|(&(a, b), &d)| ((a.to_owned(), b.to_owned()), d)).collect();
        let expected = edges
            .iter()
            .map(|(&(a, b), &d)| (a.to_owned(), b.to_owned(), d))
            .partition(|(a, b, _)| kept.contains_key(&(a.as_str(), b.as_str())));
        assert_eq!(reduce(input, &place), expected, "{edges:?}");
    }
}
