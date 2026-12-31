//! Where each piece goes: columns from who is used by nobody, and an order with few crossings in each one.
use std::collections::HashMap;

use crate::Kind;

/// Columns of a map.
const MOST: usize = 6;
const PASSES: usize = 8;

/// The places of the pieces in each column. `uses` has their places too.
pub(crate) fn columns(kinds: &[Kind], uses: &[(usize, usize)]) -> Vec<Vec<usize>> {
    let deep = deep(kinds, uses);
    let stores = kinds.contains(&Kind::Store);
    let last = MOST - 1 - usize::from(stores);
    let top = (0..kinds.len()).filter(|&one| kinds[one] != Kind::Store).map(|one| deep[one]).max().unwrap_or(0);
    let mut found = vec![Vec::new(); MOST];
    for (one, kind) in kinds.iter().enumerate() {
        let column = match kind {
            Kind::Store => MOST - 1,
            // The first column is only of who is used by nobody.
            _ if top > last && deep[one] > 0 => 1 + (deep[one] - 1) * (last - 1) / (top - 1),
            _ => deep[one],
        };
        found[column].push(one);
    }
    found.retain(|column: &Vec<usize>| !column.is_empty());
    order(found, uses)
}

/// The longest path to each piece, that never puts a kind before the one that is nearer to a person.
fn deep(kinds: &[Kind], uses: &[(usize, usize)]) -> Vec<usize> {
    let mut out = vec![Vec::new(); kinds.len()];
    for &(from, to) in uses {
        out[from].push(to);
    }
    // First what each one uses: so the way back of a circle is known, and it counts for nothing.
    let (mut state, mut ended) = (vec![0_u8; kinds.len()], Vec::new());
    let mut forward = Vec::new();
    for start in 0..kinds.len() {
        let mut left = vec![(start, 0)];
        while let Some((one, next)) = left.pop() {
            if next == 0 {
                if state[one] != 0 {
                    continue;
                }
                state[one] = 1;
            }
            let Some(&to) = out[one].get(next) else {
                state[one] = 2;
                ended.push(one);
                continue;
            };
            left.push((one, next + 1));
            if state[to] != 1 {
                forward.push((one, to));
                left.push((to, 0));
            }
        }
    }
    let mut then = vec![Vec::new(); kinds.len()];
    for (from, to) in forward {
        then[from].push(to);
    }
    let has = |kind: Kind| usize::from(kinds.contains(&kind));
    let least = |kind: Kind| match kind {
        Kind::Ui => 0,
        Kind::App => has(Kind::Ui),
        Kind::Module => has(Kind::Ui) + has(Kind::App),
        Kind::Shared | Kind::Store => has(Kind::Ui) + has(Kind::App) + has(Kind::Module),
    };
    let mut deep: Vec<usize> = kinds.iter().map(|&kind| least(kind)).collect();
    for &from in ended.iter().rev() {
        for &to in &then[from] {
            deep[to] = deep[to].max(deep[from] + 1);
        }
    }
    deep
}

fn order(mut columns: Vec<Vec<usize>>, uses: &[(usize, usize)]) -> Vec<Vec<usize>> {
    let mut near: HashMap<usize, Vec<usize>> = HashMap::new();
    for &(from, to) in uses {
        near.entry(from).or_default().push(to);
        near.entry(to).or_default().push(from);
    }
    let mut best = (crossings(&columns, uses), columns.clone());
    for _ in 0..PASSES {
        if best.0 == 0 {
            break;
        }
        let mut at: HashMap<usize, f64> = columns.iter().flat_map(|column| heights(column)).collect();
        for column in &mut columns {
            let wanted: HashMap<usize, f64> = column
                .iter()
                .map(|one| {
                    let near = near.get(one).map_or(&[][..], Vec::as_slice);
                    let sum: f64 = near.iter().filter_map(|other| at.get(other)).sum();
                    (*one, if near.is_empty() { at.get(one).copied().unwrap_or(0.0) } else { sum / near.len() as f64 })
                })
                .collect();
            column.sort_by(|one, other| wanted[one].total_cmp(&wanted[other]));
            at.extend(heights(column));
        }
        let now = crossings(&columns, uses);
        if now < best.0 {
            best = (now, columns.clone());
        }
    }
    best.1
}

fn heights(column: &[usize]) -> impl Iterator<Item = (usize, f64)> {
    column.iter().enumerate().map(|(place, one)| (*one, (place as f64 + 0.5) / column.len() as f64))
}

/// Lines that cross, of those that go between the same two columns.
fn crossings(columns: &[Vec<usize>], uses: &[(usize, usize)]) -> usize {
    let at: HashMap<usize, (usize, usize)> = columns
        .iter()
        .enumerate()
        .flat_map(|(column, all)| all.iter().enumerate().map(move |(place, one)| (*one, (column, place))))
        .collect();
    let mut between: HashMap<(usize, usize), Vec<(usize, usize)>> = HashMap::new();
    for (from, to) in uses {
        let (mut one, mut other) = (at[from], at[to]);
        if one > other {
            (one, other) = (other, one);
        }
        between.entry((one.0, other.0)).or_default().push((one.1, other.1));
    }
    let cross = |lines: &Vec<(usize, usize)>| {
        let pairs = lines.iter().enumerate().flat_map(|(place, one)| lines[place + 1..].iter().map(move |other| (one, other)));
        pairs.filter(|(one, other)| (one.0 < other.0 && one.1 > other.1) || (one.0 > other.0 && one.1 < other.1)).count()
    };
    between.iter().filter(|((one, other), _)| one != other).map(|(_, lines)| cross(lines)).sum()
}

#[cfg(test)]
#[path = "../tests/unit/columns.rs"]
mod tests;
