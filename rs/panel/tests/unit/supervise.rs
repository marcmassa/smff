use super::*;
use std::fs::TryLockError;
use std::path::PathBuf;

/// A turn that somebody has, in a folder of its own.
struct Place(PathBuf);

// Other tests can be spawning commands with their own inheritable turns.
const HAS_TURN: &str = r#"has_turn() {
    for file in /dev/fd/[0-9]*; do
        [[ -f $file ]] && grep -qsF "${PWD##*/}" "$file" && return 0
    done
    return 1
}"#;

impl Place {
    fn new(name: &str) -> Self {
        let folder = std::env::temp_dir().canonicalize().unwrap().join(format!("panel-{name}-{}", std::process::id()));
        std::fs::create_dir_all(&folder).unwrap();
        Self(folder)
    }

    fn turn(&self) -> File {
        OpenOptions::new().read(true).write(true).create(true).truncate(false).open(self.0.join("turn")).unwrap()
    }

    fn run(&self, script: &str, more: Value) -> Value {
        // The panel has a process for each action. Here a command that starts meanwhile would get the turn of this one, and read it.
        static ONE: std::sync::Mutex<()> = std::sync::Mutex::new(());
        let _one = ONE.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let command = ["/bin/bash", "-c", script].map(String::from);
        let id = self.0.file_name().unwrap().to_str();
        let mut order = dict!("running" => dict!("id" => id, "what" => "digest", "action" => "start"), "command" => &command[..],
            "folder" => self.0.to_str(), "text" => "", "seconds" => 20_i64, "grace" => 20_i64, "whys" => dict!("3" => "changed"));
        for (name, value) in more.dict().unwrap_or_default() {
            set(&mut order, name, value.clone());
        }
        let turn = self.turn();
        turn.try_lock().unwrap();
        let said = run(&turn, &order, &|_| ());
        assert!(self.turn().try_lock().is_ok(), "the turn is free at the end");
        said
    }

    fn pid(&self) -> Pid {
        // With the computer full it can take a while to write it.
        let read = || {
            thread::sleep(STEP);
            std::fs::read_to_string(self.0.join("child")).ok()?.trim().parse().ok()
        };
        Pid::from_raw((0..400).find_map(|_| read()).unwrap()).unwrap()
    }
}

impl Drop for Place {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

fn is_gone(pid: Pid) -> bool {
    (0..100).any(|_| {
        rustix::process::test_kill_process(pid).is_err() || {
            thread::sleep(STEP);
            false
        }
    })
}

#[test]
fn it_says_how_it_ended_and_remembers_it_before_the_turn_is_free() {
    let place = Place::new("ended");
    let long = "x".repeat(100_000);
    let said = place.run("test -p /dev/stdin && wc -c | tr -d ' '; echo wrong >&2", dict!("text" => &long));
    assert_eq!((text(&said, "state"), text(&said, "output")), (Some("pass"), Some("100000\nwrong\n")));
    let kept = std::fs::read(place.0.join("turn")).unwrap();
    assert!(String::from_utf8(kept).unwrap().starts_with(r#"{"running": null, "ended": {"digest": "#));
    let said = place.run("exit 3", dict!());
    assert_eq!((text(&said, "state"), text(&said, "why")), (Some("fail"), Some("changed")));
    let said = place.run("", dict!("command" => vec!["/nothing/here"]));
    assert_eq!((text(&said, "state"), said.get("pid")), (Some("fail"), Some(&Value::Null)));
}

#[test]
fn the_command_keeps_the_turn_and_what_it_leaves_is_ended() {
    let place = Place::new("left");
    let turn = place.turn();
    let said = place.run(&format!("{HAS_TURN}\nsleep 30 & echo $! > child; has_turn && echo kept"), dict!());
    assert_eq!((text(&said, "state"), text(&said, "output")), (Some("pass"), Some("kept\n")));
    assert!(is_gone(place.pid()));
    drop(turn);
}

#[test]
fn a_limit_reaches_the_grandchildren_that_do_not_hear() {
    let place = Place::new("limit");
    let began = Instant::now();
    let limits = dict!("seconds" => Value::Float(0.5), "grace" => Value::Float(0.2));
    let said = place.run("trap '' INT; sleep 30 & echo $! > child; wait; wait", limits);
    assert_eq!(text(&said, "state"), Some("limit"));
    assert!(is_gone(place.pid()) && began.elapsed() < Duration::from_secs(8));
}

#[test]
fn an_interrupted_command_leaves_things_as_they_were() {
    let place = Place::new("grace");
    let said = place.run(
        "trap 'echo undone; exit 1' INT; echo began; sleep 30 & wait",
        dict!("seconds" => Value::Float(0.7), "grace" => 1_i64),
    );
    assert_eq!((text(&said, "state"), text(&said, "output")), (Some("limit"), Some("began\nundone\n")));
}

#[test]
fn an_output_is_cut_and_keeps_its_end() {
    let place = Place::new("cut");
    let said = place.run("head -c 9000000 /dev/zero | tr '\\0' x; sleep 0.3; echo last", dict!());
    let output = text(&said, "output").unwrap();
    assert!(output.starts_with(CUT) && output.ends_with("last\n") && output.len() < 210_000);
}

#[test]
fn a_verification_goes_on_alone_and_never_has_the_turn() {
    let place = Place::new("alone");
    let log = place.0.join("repeat.log");
    let script = format!("{HAS_TURN}\nhas_turn && exit 7; echo $$ > child; exec sleep 30");
    let said = place.run(&script, dict!("log" => log.to_str()));
    assert_eq!(text(&said, "state"), Some("pass"), "{said:?}");
    let is_alive = rustix::process::test_kill_process(place.pid()).is_ok();
    let _ = rustix::process::kill_process(place.pid(), Signal::KILL);
    assert!(is_alive);
    assert_eq!(text(&place.run("exit 7", dict!("log" => log.to_str())), "state"), Some("fail"));
}

#[test]
fn a_turn_that_is_held_is_seen_by_all() {
    let place = Place::new("held");
    let (one, other) = (place.turn(), place.turn());
    one.try_lock().unwrap();
    assert!(matches!(other.try_lock(), Err(TryLockError::WouldBlock)));
}
