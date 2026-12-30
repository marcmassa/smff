use super::*;

#[test]
fn the_median_of_two_goes_to_the_even_number() {
    let of = |times: &[i64]| middle(times.iter().map(|&time| Number::Whole(time)));
    assert_eq!((of(&[1, 2]), of(&[3, 2]), of(&[9, 1, 4]), of(&[])), (Some(2), Some(2), Some(4), None));
}
