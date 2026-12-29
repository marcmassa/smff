//! Counterpart of the Python flock holder, compiled only in a temporary directory.
use std::fs::OpenOptions;
use std::io::{self, Read, Write};

fn main() -> io::Result<()> {
    let path = std::env::args_os().nth(1).unwrap();
    let file = OpenOptions::new().read(true).write(true).open(path)?;
    file.try_lock()?;
    println!("held");
    io::stdout().flush()?;
    io::stdin().read(&mut [0])?;
    Ok(())
}
