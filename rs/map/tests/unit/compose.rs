use super::*;

#[test]
fn it_reads_the_services_in_each_way_to_write_them() {
    let said = r#"
x-common: &common
  LEVEL: "info"
services:
  api:
    build:
      context: ..   # the root
      dockerfile: deploy/Dockerfile
      args:
        - ONE=1
    command: |
      services:
        not-one:
    environment: *common
    depends_on:
      db:
        condition: service_healthy
      cache: {condition: service_started}
  worker:
    build: ./worker
    healthcheck:
      test: ["CMD", "sh",
        "-c", "true"]
    depends_on:
    - db
    - "cache"
  page: {build: {context: web}, depends_on: [api, 'worker']}
  "db":
    image: ${DB_IMAGE:-postgres:16}
  cache:
    image: "redis:7"
volumes:
  data:
"#;
    let found = parse(said).unwrap();
    assert!(!found.more);
    let told: Vec<_> = found.services.iter().map(|one| (one.name.as_str(), one.needs.join(","))).collect();
    let wanted = [("api", "db,cache"), ("worker", "db,cache"), ("page", "api,worker"), ("db", ""), ("cache", "")];
    assert_eq!(told, wanted.map(|(name, needs)| (name, needs.to_owned())));
    let build = |place: usize| found.services[place].build.clone().unwrap();
    assert_eq!((build(0).context, build(0).dockerfile), ("..".into(), "deploy/Dockerfile".into()));
    assert_eq!((build(1).context.as_str(), build(2).context.as_str()), ("./worker", "web"));
    assert_eq!((found.services[3].image.as_str(), found.services[4].image.as_str()), ("postgres:16", "redis:7"));
}

#[test]
fn it_says_when_there_is_more_than_it_understands() {
    for said in ["  a:\n    <<: *base\n", "  a:\n    extends: b\n", "  a:\n    depends_on: *all\n", "  a: *b\n"] {
        assert!(parse(&format!("services:\n{said}")).unwrap().more, "{said}");
    }
    assert!(parse("include:\n  - other.yaml\n").unwrap().more);
    assert_eq!(parse("services:\n  a:\n    not a name\n"), None);
    assert_eq!(parse("services:\n\ta: 1\n"), None);
    assert_eq!(parse("{{ a template }}\n"), None);
}
