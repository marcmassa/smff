//! The first answer means the order began. Keep the write end of its
//! lifetime pipe until the follower exits or this panel closes.
use crate::json::{Value, parse_bytes};
use crate::text::visible;
use std::io::{self, Read, Write};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

struct Follower(Child);
impl Drop for Follower {
    fn drop(&mut self) {
        drop(self.0.stdin.take());
        #[cfg(unix)]
        if let Some(group) = rustix::process::Pid::from_raw(self.0.id() as i32) {
            let _ = rustix::process::kill_process_group(group, rustix::process::Signal::KILL);
        }
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

pub(super) fn listen(mut command: Command, mut input: Vec<u8>, closing: impl Fn() -> bool, mut reply: impl FnMut(Value)) {
    if closing() {
        return;
    }
    #[cfg(unix)]
    std::os::unix::process::CommandExt::process_group(&mut command, 0);
    let Ok(child) = command.stdin(Stdio::piped()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn() else { return };
    let mut follower = Follower(child);
    let child = &mut follower.0;
    let mut read = child.stdout.take().unwrap();
    #[cfg(unix)]
    {
        use rustix::fs::{OFlags, fcntl_setfl};
        if fcntl_setfl(&read, OFlags::NONBLOCK).is_err() || fcntl_setfl(child.stdin.as_ref().unwrap(), OFlags::NONBLOCK).is_err()
        {
            return;
        }
    }
    input.push(b'\n');
    let mut bytes = &input[..];
    let mut received = Vec::new();
    let mut part = [0; 8192];
    let mut answered = false;
    let mut until = Instant::now() + Duration::from_secs(90);
    loop {
        if closing() && child.stdin.take().is_some() {
            until = until.min(Instant::now() + Duration::from_secs(45));
        }
        if Instant::now() >= until {
            return;
        }
        if !bytes.is_empty()
            && let Some(pipe) = child.stdin.as_mut()
        {
            match pipe.write(bytes) {
                Ok(0) => return,
                Ok(n) => bytes = &bytes[n..],
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => {}
                Err(_) => return,
            }
        }
        match read.read(&mut part) {
            Ok(0) => return,
            Ok(n) => {
                received.extend_from_slice(&part[..n]);
                if answered || received.len() > 4 * 1024 * 1024 {
                    return;
                }
                if received.ends_with(b"\n") {
                    let Some(Value::Dict(mut fields)) = parse_bytes(&received) else { return };
                    for (key, v) in &mut fields {
                        if key == "output"
                            && let Some(s) = v.text()
                        {
                            *v = Value::Text(visible(s, true));
                        }
                    }
                    reply(Value::Dict(fields));
                    answered = true;
                    // Python owns the actual deadline, guard and stop escalation.
                    if child.stdin.is_some() {
                        until = Instant::now() + Duration::from_secs(24 * 3600 + 120);
                    }
                }
                continue;
            }
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => {}
            Err(_) => return,
        }
        std::thread::sleep(Duration::from_millis(if answered { 50 } else { 5 }));
    }
}

#[cfg(all(test, unix))]
mod tests {
    use super::*;
    use rustix::process::{Pid, Signal, kill_process, test_kill_process};

    #[test]
    fn closing_prevents_even_starting_the_command() {
        let mut command = Command::new("/bin/sh");
        command.args(["-c", "echo '{}'"]);
        listen(command, Vec::new(), || true, |_| panic!("started after close"));
    }

    #[test]
    fn last_reply_and_eof_leave_no_grandchild() {
        let mut command = Command::new("/bin/sh");
        command.args([
            "-c",
            r#"read -r line
            trap '' HUP
            /bin/sleep 15 </dev/null >/dev/null &
            echo "{\"pid\":$!}"
            exec 1>&-
            wait"#,
        ]);
        let mut reply = None;
        listen(command, b"ticket".to_vec(), || false, |answer| reply = Some(answer));
        let answer = reply.unwrap();
        let Some(Value::Int(raw)) = answer.get("pid") else { panic!("missing pid") };
        let pid = Pid::from_raw(*raw as i32).unwrap();
        let until = Instant::now() + Duration::from_secs(2);
        while test_kill_process(pid).is_ok() {
            if Instant::now() >= until {
                let _ = kill_process(pid, Signal::KILL);
                panic!("follower descendant survived");
            }
            std::thread::sleep(Duration::from_millis(10));
        }
    }
}
