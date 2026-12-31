//! What a map needs of a compose file: `services` and, of each one, `image`, `build` and `depends_on`. It is no reader of YAML:
//! it says when one of those uses more than this understands.

#[derive(Debug, Default, PartialEq)]
pub(crate) struct Service {
    pub(crate) name: String,
    pub(crate) image: String,
    pub(crate) build: Option<Build>,
    pub(crate) needs: Vec<String>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub(crate) struct Build {
    pub(crate) context: String,
    pub(crate) dockerfile: String,
}

#[derive(Debug, Default, PartialEq)]
pub(crate) struct Compose {
    pub(crate) services: Vec<Service>,
    /// There is something in them that was not understood.
    pub(crate) more: bool,
}

struct Line {
    deep: usize,
    said: String,
}

/// A name with what follows it in its line, and the lines below it.
struct Entry<'a> {
    name: String,
    said: String,
    below: &'a [Line],
}

/// None when it is not a list of names, as each compose file is.
pub(crate) fn parse(text: &str) -> Option<Compose> {
    let lines = lines(text)?;
    let mut found = Compose::default();
    for top in entries(&lines)? {
        match top.name.as_str() {
            "include" => found.more = true,
            "services" if top.said.is_empty() || matches!(top.said.as_str(), "{}" | "null" | "~") => {
                for one in entries(top.below)? {
                    let service = service(&one, &mut found.more)?;
                    found.services.push(service);
                }
            }
            "services" => found.more = true,
            _ => (),
        }
    }
    Some(found)
}

fn service(entry: &Entry, more: &mut bool) -> Option<Service> {
    let mut found = Service { name: entry.name.clone(), ..Service::default() };
    let mut parts = Vec::new();
    if entry.said.is_empty() {
        for part in entries(entry.below)? {
            parts.push((part.name, part.said, part.below));
        }
    } else {
        match flow(&entry.said) {
            Some(pairs) => parts.extend(pairs.into_iter().map(|(name, said)| (name, said, &[][..]))),
            None => *more = true,
        }
    }
    for (name, said, below) in parts {
        let strange = said.starts_with(['*', '!']);
        match name.as_str() {
            "<<" | "extends" => *more = true,
            "image" | "build" | "depends_on" if strange => *more = true,
            "image" => found.image = plain(&said),
            "build" if said.is_empty() || said.starts_with('{') => {
                let mut build = Build { context: ".".into(), ..Build::default() };
                for (name, said) in pairs(&said, below)? {
                    match name.as_str() {
                        "context" => build.context = plain(&said),
                        "dockerfile" => build.dockerfile = plain(&said),
                        "<<" => *more = true,
                        _ => (),
                    }
                }
                found.build = Some(build);
            }
            "build" => found.build = Some(Build { context: plain(&said), ..Build::default() }),
            "depends_on" if said.starts_with('[') => found.needs = parts_of(&said)?.iter().map(|one| plain(one)).collect(),
            "depends_on" if said.is_empty() && below.first().is_some_and(|line| item(&line.said).is_some()) => {
                found.needs = below.iter().filter_map(|line| item(&line.said)).map(plain).collect();
            }
            "depends_on" => found.needs = pairs(&said, below)?.into_iter().map(|(name, _)| name).collect(),
            _ => (),
        }
    }
    *more |= found.needs.iter().any(|name| name == "<<" || name.starts_with('*'));
    Some(found)
}

/// The names of a table, in one line or in several.
fn pairs(said: &str, below: &[Line]) -> Option<Vec<(String, String)>> {
    if said.is_empty() { Some(entries(below)?.into_iter().map(|one| (one.name, one.said)).collect()) } else { flow(said) }
}

fn item(said: &str) -> Option<&str> {
    if said == "-" { Some("") } else { said.strip_prefix("- ").map(str::trim_start) }
}

/// The names of the first level. A list can be as deep as the name that has it.
fn entries(lines: &[Line]) -> Option<Vec<Entry<'_>>> {
    let Some(deep) = lines.first().map(|line| line.deep) else { return Some(Vec::new()) };
    let mut starts: Vec<usize> = Vec::new();
    for (place, line) in lines.iter().enumerate() {
        (line.deep >= deep).then_some(())?;
        if line.deep == deep && (starts.is_empty() || item(&line.said).is_none()) {
            starts.push(place);
        }
    }
    let ends = starts.iter().skip(1).copied().chain([lines.len()]);
    starts
        .iter()
        .zip(ends)
        .map(|(&start, end)| {
            let (name, said) = named(&lines[start].said)?;
            // An anchor changes nothing of what has it.
            let said = match said.strip_prefix('&') {
                Some(rest) => rest.split_once(' ').map_or("", |(_, rest)| rest.trim_start()),
                None => said,
            };
            Some(Entry { name, said: said.into(), below: &lines[start + 1..end] })
        })
        .collect()
}

/// `name: what follows`.
fn named(said: &str) -> Option<(String, &str)> {
    let quote = said.chars().next().filter(|one| matches!(one, '"' | '\''));
    let end = match quote {
        Some(quote) => said[1..].find(quote)? + 2,
        None => said.find(": ").or_else(|| said.ends_with(':').then(|| said.len() - 1))?,
    };
    let rest = said[end..].trim_start().strip_prefix(':')?;
    Some((plain(&said[..end]), rest.trim()))
}

/// `{name: value, name: value}`.
fn flow(said: &str) -> Option<Vec<(String, String)>> {
    said.starts_with('{').then_some(())?;
    let parts = parts_of(said)?;
    parts
        .into_iter()
        .map(|part| named(part).map_or_else(|| Some((plain(part), String::new())), |(name, said)| Some((name, said.into()))))
        .collect()
}

/// What is between the commas of a list or a table in one line.
fn parts_of(said: &str) -> Option<Vec<&str>> {
    let inner = said.get(1..said.len().checked_sub(1)?).filter(|_| said.ends_with([']', '}']))?;
    let (mut found, mut from) = (Vec::new(), 0);
    let mut state = State::default();
    for (place, one) in inner.char_indices() {
        if state.sees(one) && one == ',' && state.deep == 0 {
            found.push(inner[from..place].trim());
            from = place + 1;
        }
    }
    found.push(inner[from..].trim());
    found.retain(|part| !part.is_empty());
    Some(found)
}

#[derive(Default)]
struct State {
    quote: Option<char>,
    deep: usize,
}

impl State {
    /// Whether a sign is outside every text.
    fn sees(&mut self, one: char) -> bool {
        match self.quote {
            Some(quote) => {
                if quote == one {
                    self.quote = None;
                }
                return false;
            }
            None if matches!(one, '"' | '\'') => self.quote = Some(one),
            None if matches!(one, '[' | '{') => self.deep += 1,
            None if matches!(one, ']' | '}') => self.deep = self.deep.saturating_sub(1),
            None => (),
        }
        self.quote.is_none()
    }
}

/// A word without its quotes; of a variable, what it is when nobody gives it.
fn plain(said: &str) -> String {
    let said = said.trim();
    let bare = ['"', '\''].into_iter().find_map(|quote| said.strip_prefix(quote)?.strip_suffix(quote)).unwrap_or(said);
    let (mut found, mut rest) = (String::new(), bare);
    while let Some((before, after)) = rest.split_once("${") {
        let Some((variable, left)) = after.split_once('}') else { break };
        found.push_str(before);
        found.push_str(variable.split_once('-').map_or("", |(_, value)| value));
        rest = left;
    }
    found + rest
}

/// The lines that say something, without comments nor the texts of several lines. None if one begins with a tab.
fn lines(text: &str) -> Option<Vec<Line>> {
    let mut found: Vec<Line> = Vec::new();
    let mut text_below = None;
    let mut open = 0;
    for line in text.trim_start_matches('\u{feff}').lines() {
        let said = line.trim_start_matches(' ');
        let deep = line.len() - said.len();
        if said.trim().is_empty() || text_below.is_some_and(|above| deep > above) {
            continue;
        }
        text_below = None;
        let said = uncommented(said).trim();
        if said.is_empty() || matches!(said, "---" | "...") {
            continue;
        }
        if open > 0
            && let Some(last) = found.last_mut()
        {
            last.said.push(' ');
            last.said.push_str(said);
            open = left_open(said, open);
            continue;
        }
        (!line[deep..].starts_with('\t')).then_some(())?;
        let last = said.rsplit(' ').next().unwrap_or_default();
        if last.starts_with(['|', '>']) && last.len() < 4 {
            text_below = Some(deep);
        }
        let flows = [": {", ": ["].iter().any(|sign| said.contains(sign)) || said.starts_with("- {") || said.starts_with("- [");
        open = if flows { left_open(said, 0) } else { 0 };
        found.push(Line { deep, said: said.into() });
    }
    Some(found)
}

/// How many lists and tables go on in the next line.
fn left_open(said: &str, deep: usize) -> usize {
    let mut state = State { deep, ..State::default() };
    said.chars().for_each(|one| {
        state.sees(one);
    });
    state.deep
}

fn uncommented(said: &str) -> &str {
    let mut state = State::default();
    let mut before = ' ';
    for (place, one) in said.char_indices() {
        if state.sees(one) && one == '#' && before == ' ' {
            return &said[..place];
        }
        // An apostrophe in a word opens no text.
        if matches!(one, '"' | '\'') && state.quote == Some(one) && !matches!(before, ' ' | '[' | '{' | ',') {
            state.quote = None;
        }
        before = one;
    }
    said
}

#[cfg(test)]
#[path = "../tests/unit/compose.rs"]
mod tests;
