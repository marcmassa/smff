use super::*;
use Kind::{App, Module, Shared, Store, Ui};

#[test]
fn columns_go_from_the_page_to_the_stores() {
    let kinds = [Store, Shared, Module, App, Ui, Module];
    let found = columns(&kinds, &[(4, 3), (3, 2), (2, 1), (1, 0)]);
    assert_eq!(found, [vec![4], vec![3], vec![2, 5], vec![1], vec![0]]);
}

#[test]
fn a_long_chain_and_a_circle_fit_in_six() {
    let chain: Vec<(usize, usize)> = (0..19).map(|one| (one, one + 1)).collect();
    let found = columns(&[Module; 20], &chain);
    assert_eq!((found.len(), &found[0], found.iter().map(Vec::len).sum::<usize>()), (6, &vec![0], 20));
    let found = columns(&[Module; 3], &[(0, 1), (1, 2), (2, 0)]);
    assert_eq!(found, [[0], [1], [2]]);
}

#[test]
fn the_order_has_fewer_crossings() {
    let uses = [(0, 5), (1, 4), (2, 3)];
    let found = columns(&[App, App, App, Module, Module, Module], &uses);
    assert_eq!(crossings(&found, &uses), 0);
}
