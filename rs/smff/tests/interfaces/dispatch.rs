// Wrap the on-edit entry point only in the private checkout. Exercise the real smff dispatcher
// in a fresh process, where signal handlers from a previous test cannot interfere.
pub(crate) fn main(args: &[String], running: Option<&str>, planner: crate::Planner) -> base::error::Found<u8> {
    match args.first().map(String::as_str) {
        Some("--return-stop") => Err(base::error::Trouble::Stopped(args[1].parse().unwrap())),
        Some("--raise-term") => {
            signal_hook::low_level::raise(signal_hook::consts::SIGTERM)?;
            base::error::wrong("on-edit caught TERM")
        }
        _ => original_main(args, running, planner),
    }
}
