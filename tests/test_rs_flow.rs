//! Test caller for the same flow::serve with two listeners, in reverse registration order.
//! Record the state visible from each callback. The first can fail after recording it.
use base::error::{Found, wrong};
use base::json::{Json, Value, parse_bytes};
use flow::{Listener, Services};
use std::fs::{OpenOptions, read};
use std::io::Write;
use std::path::Path;
use std::process::ExitCode;

struct Observe(&'static str);

type Fields = [(String, Value)];

impl Listener for Observe {
    fn place(&self) -> (&'static str, &'static str) {
        ("watch", self.0)
    }

    fn receive(&self, root: &Path, event: &str, properties: Option<&Fields>, log: Option<&Fields>) -> Found<()> {
        let data = parse_bytes(&read(root.join("feature_list.json"))?).unwrap();
        let visible = &data.get("features").unwrap().list().unwrap()[0];
        let fields = |items: &Fields| Value::Dict(items.to_vec());
        let row = Value::List(vec![
            Value::Text(self.0.into()),
            Value::Text(event.into()),
            properties.map_or(Value::Null, fields),
            log.map_or(Value::Null, fields),
            visible.clone(),
        ]);
        writeln!(OpenOptions::new().append(true).create(true).open(root.join("events"))?, "{}", row.to_json())?;
        if self.0 == "one" && std::env::var_os("FAIL_ONE").is_some() {
            return wrong("one failed");
        }
        Ok(())
    }
}

fn main() -> ExitCode {
    let args: Vec<_> = std::env::args_os().skip(1).map(|arg| base::text::from_os(&arg)).collect();
    let services =
        Services { policy: &flow::NoTeam, verified: &factory::Verifier, listeners: &[&Observe("two"), &Observe("one")] };
    let answer = flow::serve(&args[0], &args[1..], option_env!("SMFF_SOURCE"), &services).unwrap();
    ExitCode::from(checks::exit_code(answer))
}
