use super::*;

#[test]
fn core_assets_match_the_page_bytes_and_types() {
    let folder = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../../.agents/panel");
    for page in PAGES {
        let name = if page.address == "/" { "index.html" } else { &page.address[1..] };
        let kind = match name.rsplit_once('.').unwrap().1 {
            "html" => "text/html",
            "css" => "text/css",
            "js" => "text/javascript",
            _ => panic!("unexpected page {name}"),
        };
        assert_eq!(page.kind, kind, "{name}");
        let original = std::fs::read(folder.join(name)).unwrap();
        assert_eq!(page.text, original, "{name}");
    }
    assert!(PAGES.iter().any(|page| page.address == "/act.js"));
    assert!(!PAGES.iter().any(|page| page.address == "/index.html"));
}

#[test]
fn every_file_of_the_page_is_served() {
    let folder = concat!(env!("CARGO_MANIFEST_DIR"), "/../../.agents/panel");
    let mut names = vec![String::from("index.html")];
    for entry in std::fs::read_dir(folder).unwrap() {
        let entry = entry.unwrap();
        let name = entry.file_name().into_string().unwrap();
        if !name.starts_with('.') && (name.ends_with(".js") || name.ends_with(".css")) && entry.file_type().unwrap().is_file() {
            names.push(name);
        }
    }
    names.sort();
    let mut held: Vec<_> = PAGES.iter().map(|page| if page.address == "/" { "index.html" } else { &page.address[1..] }).collect();
    held.sort_unstable();
    assert_eq!(names, held);
}

#[test]
fn only_exact_public_addresses_are_served() {
    let pages = Pages::new(Some(concat!(env!("CARGO_MANIFEST_DIR"), "/../..")));
    assert!(pages.get("/act.css").is_some());
    for path in [
        "/chart.css",
        "/measures.js",
        "/text-measures.js",
        "/index.html",
        "/measures/../panel/app.js",
        "/measures/%2e%2e/panel/app.js",
        "/measures//measures.js",
        "/orders/",
        "/create/../../bootstrap.sh",
    ] {
        assert!(pages.get(path).is_none(), "{path}");
    }
}
