//! What a map needs of TOML: tables, lists of tables, texts, lists and inline tables. A number or a date stays as it is written.
use std::collections::BTreeMap;

/// How deep a value or a name can be in others.
const DEEPEST: usize = 32;

pub(crate) type Table = BTreeMap<String, Toml>;

#[derive(Debug, PartialEq)]
pub(crate) enum Toml {
    Text(String),
    Bool(bool),
    List(Vec<Toml>),
    Table(Table),
}

impl Toml {
    pub(crate) fn text(&self) -> Option<&str> {
        if let Toml::Text(said) = self { Some(said) } else { None }
    }

    pub(crate) fn table(&self) -> Option<&Table> {
        if let Toml::Table(items) = self { Some(items) } else { None }
    }

    pub(crate) fn list(&self) -> &[Toml] {
        if let Toml::List(items) = self { items } else { &[] }
    }

    pub(crate) fn get(&self, name: &str) -> Option<&Toml> {
        self.table()?.get(name)
    }
}

/// The table at the end of some names.
pub(crate) fn at<'a>(table: &'a Table, names: &[&str]) -> Option<&'a Table> {
    names.iter().try_fold(table, |table, name| table.get(*name)?.table())
}

/// What a file says, or None when it is not TOML that this understands.
pub(crate) fn parse(text: &str) -> Option<Table> {
    let mut reader = Reader { text, at: 0 };
    let (mut root, mut under) = (Table::new(), Vec::new());
    loop {
        reader.blank();
        if reader.at == text.len() {
            return Some(root);
        }
        if reader.takes("[[") {
            under = reader.names()?;
            reader.takes("]]").then_some(())?;
            let (last, before) = under.split_last()?;
            match reach(&mut root, before)?.entry(last.clone()).or_insert_with(|| Toml::List(Vec::new())) {
                Toml::List(items) => items.push(Toml::Table(Table::new())),
                _ => return None,
            }
        } else if reader.takes("[") {
            under = reader.names()?;
            reader.takes("]").then_some(())?;
            reach(&mut root, &under)?;
        } else {
            reader.pair(reach(&mut root, &under)?, 0)?;
        }
        reader.ends()?;
    }
}

fn reach<'a>(mut table: &'a mut Table, names: &[String]) -> Option<&'a mut Table> {
    for name in names {
        table = match table.entry(name.clone()).or_insert_with(|| Toml::Table(Table::new())) {
            Toml::Table(inner) => inner,
            Toml::List(items) => match items.last_mut()? {
                Toml::Table(inner) => inner,
                _ => return None,
            },
            _ => return None,
        };
    }
    Some(table)
}

struct Reader<'a> {
    text: &'a str,
    at: usize,
}

impl Reader<'_> {
    fn left(&self) -> &str {
        &self.text[self.at..]
    }

    fn takes(&mut self, word: &str) -> bool {
        let there = self.left().starts_with(word);
        self.at += if there { word.len() } else { 0 };
        there
    }

    fn space(&mut self) {
        self.at += self.left().bytes().take_while(|one| matches!(one, b' ' | b'\t')).count();
    }

    fn comment(&mut self) {
        if self.left().starts_with('#') {
            self.at += self.left().find('\n').unwrap_or(self.left().len());
        }
    }

    /// Spaces, line breaks and comments.
    fn blank(&mut self) {
        loop {
            let from = self.at;
            self.at += self.left().bytes().take_while(|one| matches!(one, b' ' | b'\t' | b'\r' | b'\n')).count();
            self.comment();
            if self.at == from {
                return;
            }
        }
    }

    /// Nothing more in this line.
    fn ends(&mut self) -> Option<()> {
        self.space();
        self.comment();
        (self.left().is_empty() || self.takes("\n") || self.takes("\r\n")).then_some(())
    }

    /// A name, or several with dots.
    fn names(&mut self) -> Option<Vec<String>> {
        let mut found = Vec::new();
        loop {
            self.space();
            let bare = self.left().bytes().take_while(|one| one.is_ascii_alphanumeric() || matches!(one, b'_' | b'-')).count();
            if bare > 0 {
                found.push(self.left()[..bare].to_owned());
                self.at += bare;
            } else {
                found.push(self.string()?);
            }
            self.space();
            if !self.takes(".") {
                return Some(found);
            }
            (found.len() < DEEPEST).then_some(())?;
        }
    }

    fn pair(&mut self, table: &mut Table, deep: usize) -> Option<()> {
        let names = self.names()?;
        self.takes("=").then_some(())?;
        self.space();
        let value = self.value(deep)?;
        let (last, before) = names.split_last()?;
        reach(table, before)?.insert(last.clone(), value).is_none().then_some(())
    }

    fn value(&mut self, deep: usize) -> Option<Toml> {
        if self.left().starts_with(['"', '\'']) {
            return self.string().map(Toml::Text);
        }
        if self.left().starts_with(['[', '{']) && deep == DEEPEST {
            return None;
        }
        if self.takes("[") {
            let mut items = Vec::new();
            loop {
                self.blank();
                if self.takes("]") {
                    return Some(Toml::List(items));
                }
                items.push(self.value(deep + 1)?);
                self.blank();
                if !self.takes(",") {
                    return self.takes("]").then_some(Toml::List(items));
                }
            }
        }
        if self.takes("{") {
            let mut items = Table::new();
            loop {
                self.blank();
                if self.takes("}") {
                    return Some(Toml::Table(items));
                }
                self.pair(&mut items, deep + 1)?;
                self.blank();
                if !self.takes(",") {
                    return self.takes("}").then_some(Toml::Table(items));
                }
            }
        }
        let long = self.left().find([',', ']', '}', '#', '\n', '\r']).unwrap_or(self.left().len());
        let said = self.left()[..long].trim_end().to_owned();
        self.at += said.len();
        match said.as_str() {
            "true" => Some(Toml::Bool(true)),
            "false" => Some(Toml::Bool(false)),
            "inf" | "+inf" | "-inf" | "nan" | "+nan" | "-nan" => Some(Toml::Text(said)),
            _ => {
                let number = said.trim_start_matches(['+', '-']).starts_with(|one: char| one.is_ascii_digit());
                let plain = said.chars().all(|one| one.is_ascii_alphanumeric() || "+-_.: ".contains(one));
                (number && plain).then_some(Toml::Text(said))
            }
        }
    }

    fn string(&mut self) -> Option<String> {
        let (ends, raw) = match self.left() {
            left if left.starts_with("\"\"\"") => ("\"\"\"", false),
            left if left.starts_with("'''") => ("'''", true),
            left if left.starts_with('"') => ("\"", false),
            left if left.starts_with('\'') => ("'", true),
            _ => return None,
        };
        self.at += ends.len();
        let lines = ends.len() == 3;
        if lines && !self.takes("\n") {
            self.takes("\r\n");
        }
        let mut found = String::new();
        loop {
            if self.takes(ends) {
                // Up to two of its marks can be next to the end.
                while lines && self.left().starts_with(&ends[..1]) {
                    self.at += 1;
                    found.push_str(&ends[..1]);
                }
                return Some(found);
            }
            let one = self.left().chars().next()?;
            self.at += one.len_utf8();
            match one {
                '\n' if !lines => return None,
                '\\' if !raw => {
                    let next = self.left().chars().next()?;
                    self.at += next.len_utf8();
                    found.push(match next {
                        '"' | '\\' => next,
                        'b' => '\u{8}',
                        't' => '\t',
                        'n' => '\n',
                        'f' => '\u{c}',
                        'r' => '\r',
                        'e' => '\u{1b}',
                        'x' | 'u' | 'U' => {
                            let long = [('x', 2), ('u', 4), ('U', 8)].into_iter().find(|(name, _)| *name == next)?.1;
                            let code = u32::from_str_radix(self.left().get(..long)?, 16).ok()?;
                            self.at += long;
                            char::from_u32(code)?
                        }
                        _ if lines && next.is_whitespace() => {
                            self.at += self.left().len() - self.left().trim_start().len();
                            continue;
                        }
                        _ => return None,
                    });
                }
                _ => found.push(one),
            }
        }
    }
}

#[cfg(test)]
#[path = "../tests/unit/toml.rs"]
mod tests;
