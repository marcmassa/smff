//! The command `talk`, for a test, until the program has it (phase 5): with the milliseconds that a talk waits before its words. The steps
//! of a talk start this same program without them. Nobody installs it.
use std::process::ExitCode;
use std::time::Duration;

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let (rests, words) = match args[0].parse() {
        Ok(rests) => (Duration::from_millis(rests), &args[1..]),
        Err(_) => (talk::RESTS, &args[..]),
    };
    match talk::serve(&words[0], &words[1..], rests).expect("it is not a talk") {
        Ok(code) => code.into(),
        Err(error) => {
            eprintln!("{error}");
            2.into()
        }
    }
}
