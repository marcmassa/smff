//! This program again, as a process apart: for what a disk that does not answer could hold, and for what has to go on without the
//! panel. Its words are for nobody else.
use std::env;

use look::looks::{Looks, Program};

use crate::process::WORD;

pub fn looks() -> Looks {
    let words = ["panel", WORD, "look"].map(Into::into).into();
    // Without its own name nothing starts, and that is said where it is asked.
    Looks::new(Program { exe: env::current_exe().unwrap_or_default(), words, smff: crate::checkout::folder().into() })
}

/// None: these are not the words of a worker.
pub(crate) fn serve(args: &[String], running: Option<&str>) -> Option<u8> {
    let [WORD, what] = [args.first()?.as_str(), args.get(1)?.as_str()] else { return None };
    Some(match what {
        "look" => look::worker::work(&args[2..]),
        "turns" => crate::turns::tell(),
        "act" => crate::supervise::work(),
        "order" => desk::follower::work(),
        "orders" => desk::records::tell(&args[2..], running),
        "where" => crate::list::tell(&args[2..]),
        _ => 2,
    })
}
