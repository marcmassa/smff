//! Random names, and the comparison of a secret.
use crate::trouble::{Found, wrong};

const LETTERS: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

/// A text of so many random bytes of the system, in the base64 of addresses.
pub fn token(bytes: usize) -> Found<String> {
    let mut said = vec![0; bytes];
    if let Err(error) = getrandom::fill(&mut said) {
        return wrong(format!("the system gives no random number: {error}"));
    }
    let letters = said.chunks(3).flat_map(|part| {
        let all = part.iter().fold(0_u32, |all, &byte| all << 8 | u32::from(byte)) << (8 * (3 - part.len()));
        (0..=part.len()).map(move |place| LETTERS[(all >> (18 - 6 * place)) as usize % 64] as char)
    });
    Ok(letters.collect())
}

/// Whether two texts are the same, in a time that does not say where they differ.
pub fn is_same(one: &[u8], other: &[u8]) -> bool {
    one.len() == other.len() && one.iter().zip(other).fold(0, |all, (one, other)| all | std::hint::black_box(one ^ other)) == 0
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_secret_is_long_and_never_the_same() {
        let (one, other) = (token(32).unwrap(), token(32).unwrap());
        assert_eq!((one.len(), token(6).unwrap().len()), (43, 8));
        assert!(one != other && one.bytes().all(|byte| LETTERS.contains(&byte)));
        assert!(is_same(b"ab", b"ab") && !is_same(b"ab", b"ac") && !is_same(b"ab", b"a") && is_same(b"", b""));
    }
}
