//! Two plans in one process. A failure of the first reporter must not stop the caller.
use base::error::{Found, Trouble, wrong};
use checks::{Asked, Outcome, Stage, judge, turns};
use std::env;

fn run() -> Found<()> {
    let root = env::current_dir()?;
    let judge = judge::of(&root, &"a".repeat(64))?;
    let mut asked = Asked::new(root, Stage::Delivery);
    asked.group = Some("first".into());
    let first = pace::run::run(&judge, &asked, &mut |event| {
        if matches!(event, Outcome::Check { .. }) {
            wrong("reporter failed")
        } else {
            Ok(())
        }
    });
    eprintln!("first {first:?}");
    if let Err(Trouble::Stopped(signal)) = first {
        return Err(Trouble::Stopped(signal));
    }
    assert_eq!(first, wrong("reporter failed"));
    turns::proceed()?;
    asked.group = Some("next".into());
    assert!(pace::run::run(&judge, &asked, &mut |_| Ok(()))?);
    Ok(())
}

fn main() -> std::process::ExitCode {
    checks::exit_code(run().map(|()| 0)).into()
}
