use super::*;
use rustix::process::{kill_process, test_kill_process};

fn shell(said: &str) -> Command {
    let mut command = Command::new("/bin/sh");
    command.args(["-c", said]);
    command
}

#[test]
fn closing_prevents_even_starting_the_command() {
    listen(shell("echo '{}'"), &Value::Null, || true, |_| panic!("started after close"));
}

#[test]
fn last_reply_and_eof_leave_no_grandchild() {
    let command = shell(
        r#"read -r line
            trap '' HUP
            /bin/sleep 15 </dev/null >/dev/null &
            echo "{\"pid\":$!}"
            exec 1>&-
            wait"#,
    );
    let mut reply = None;
    listen(command, &Value::Null, || false, |answer| reply = Some(answer));
    let answer = reply.unwrap();
    let Some(Value::Int(raw)) = answer.get("pid") else { panic!("missing pid") };
    let pid = Pid::from_raw(*raw as i32).unwrap();
    let until = Instant::now() + Duration::from_secs(2);
    while test_kill_process(pid).is_ok() {
        if Instant::now() >= until {
            let _ = kill_process(pid, Signal::KILL);
            panic!("follower descendant survived");
        }
        thread::sleep(Duration::from_millis(10));
    }
}
