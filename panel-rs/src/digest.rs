//! SHA-256 and CRC-32: names for what is the same, never a protection.

const ROUNDS: [u32; 64] = constants();

/// The first 32 bits of the fraction of the cube root of each of the first 64 primes, worked out with whole numbers.
const fn constants() -> [u32; 64] {
    let (mut found, mut count, mut one) = ([0; 64], 0, 2_u128);
    while count < 64 {
        let mut by = 2;
        while by * by <= one && !one.is_multiple_of(by) {
            by += 1;
        }
        if by * by > one {
            found[count] = root(one << 96, 3) as u32;
            count += 1;
        }
        one += 1;
    }
    found
}

/// The whole root of a number, of degree 2 or 3.
const fn root(of: u128, degree: u32) -> u128 {
    let (mut low, mut high) = (0_u128, 1 << 42);
    while low + 1 < high {
        let middle = (low + high) / 2;
        if middle.pow(degree) <= of { low = middle } else { high = middle }
    }
    low
}

const START: [u32; 8] = {
    let (mut found, primes, mut place) = ([0; 8], [2_u128, 3, 5, 7, 11, 13, 17, 19], 0);
    while place < 8 {
        found[place] = root(primes[place] << 64, 2) as u32;
        place += 1;
    }
    found
};

fn block(state: &mut [u32; 8], part: &[u8; 64]) {
    let mut words = [0_u32; 64];
    for (word, bytes) in words.iter_mut().zip(part.as_chunks::<4>().0) {
        *word = bytes.iter().fold(0, |all, &byte| all << 8 | u32::from(byte));
    }
    for place in 16..64 {
        let (old, new) = (words[place - 15], words[place - 2]);
        let first = old.rotate_right(7) ^ old.rotate_right(18) ^ (old >> 3);
        let second = new.rotate_right(17) ^ new.rotate_right(19) ^ (new >> 10);
        words[place] = words[place - 16].wrapping_add(first).wrapping_add(words[place - 7]).wrapping_add(second);
    }
    let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = *state;
    for (word, round) in words.iter().zip(ROUNDS) {
        let first = (e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25)).wrapping_add((e & f) ^ (!e & g));
        let first = first.wrapping_add(h).wrapping_add(round).wrapping_add(*word);
        let second = (a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22)).wrapping_add((a & b) ^ (a & c) ^ (b & c));
        (h, g, f, e) = (g, f, e, d.wrapping_add(first));
        (d, c, b, a) = (c, b, a, first.wrapping_add(second));
    }
    for (kept, new) in state.iter_mut().zip([a, b, c, d, e, f, g, h]) {
        *kept = kept.wrapping_add(new);
    }
}

/// `hashlib.sha256(said).hexdigest()`.
pub fn sha256(said: &[u8]) -> String {
    let mut state = START;
    let (whole, last) = said.as_chunks::<64>();
    let mut last = last.to_vec();
    whole.iter().for_each(|part| block(&mut state, part));
    last.push(0x80);
    last.resize(if last.len() <= 56 { 56 } else { 120 }, 0);
    last.extend((said.len() as u64 * 8).to_be_bytes());
    last.as_chunks::<64>().0.iter().for_each(|part| block(&mut state, part));
    state.iter().map(|word| format!("{word:08x}")).collect()
}

const TABLE: [u32; 256] = {
    let (mut found, mut place) = ([0; 256], 0);
    while place < 256 {
        let (mut one, mut bit) = (place as u32, 0);
        while bit < 8 {
            one = if one & 1 == 1 { one >> 1 ^ 0xedb8_8320 } else { one >> 1 };
            bit += 1;
        }
        found[place] = one;
        place += 1;
    }
    found
};

/// `zlib.crc32`.
pub fn crc32(said: &[u8]) -> u32 {
    !said.iter().fold(!0, |all: u32, &byte| all >> 8 ^ TABLE[(all as u8 ^ byte) as usize])
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_digests_are_those_of_their_standards() {
        assert_eq!(crc32(b"123456789"), 0xcbf4_3926);
        for (said, found) in [
            (String::new(), "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
            ("abc".into(), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
            ("a".repeat(1_000_000), "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"),
        ] {
            assert_eq!(sha256(said.as_bytes()), found);
        }
        assert_eq!(sha256(&[b'a'; 56]), "b35439a4ac6f0948b6d6f9e3c6af0f5f590ce20f1bde7090ef7970686ec6738a");
    }
}
