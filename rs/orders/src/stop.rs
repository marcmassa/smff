//! To stop an order from another process, whoever began it and in either language.
use std::collections::BTreeSet;
use std::thread::sleep;
use std::time::{Duration, Instant};

use base::error::{Found, Trouble, wrong};
use base::json::Value;
use flow::creation;
use held::guard::child;
use held::processes::{Tree, ps, strange};
use held::words::follows;
use rustix::process::{Pid, Signal, kill_process};

use crate::complain;
use crate::end::{Ended, Outcome, Why, finish};
use crate::place::{Id, Orders};
use crate::record::{May, Record, Root, number};
use crate::steps::GUARD;

const WAIT: Duration = Duration::from_secs(25);
const STEP: Duration = Duration::from_millis(200);

/// The number of who follows an order, if somebody does. An order can write its record, so first it is who started its guard, or the
/// guard when that one is gone. Without it, as in Python, that of the record, if it is the same process, with the words of an order and
/// no guard of another, and something has the turn.
pub fn followed(orders: &Orders, id: &Id, record: Result<&Record, &Trouble>) -> Found<Option<i32>> {
    let (mark, mut others) = (format!(" order {GUARD} "), Vec::new());
    for line in ps("C", &["-axww", "-o", "pid=,ppid=,command="])?.lines() {
        let Some((first, of)) = line.rsplit_once(&mark) else { continue };
        let pids: Vec<i32> = first.split_whitespace().take(2).filter_map(|one| one.parse().ok()).collect();
        for pid in pids.iter().rev() {
            if of == id.as_str() && *pid > 1 && follows(*pid)? {
                return Ok(Some(*pid));
            }
        }
        others.extend(pids);
    }
    let Some((pid, record)) = record.ok().and_then(|record| Some((number(record.get("pid"))?, record))) else { return Ok(None) };
    let is = pid > 1 && !others.contains(&pid) && record.runs()? && follows(pid)? && orders.held(id.as_str())?;
    Ok(is.then_some(pid))
}

/// Names what the record of an order says that runs, and nothing shows to be of it.
pub(crate) fn unknown(id: &Id, record: &Record) -> Found<BTreeSet<i32>> {
    let (pid, start) = child(record.get("child"));
    let others = pid.map_or_else(|| Ok(BTreeSet::new()), |pid| strange(pid, start, id))?;
    for one in &others {
        complain(format!("nothing shows that the process {one} is of {id}, so it goes on. If it is: kill {one}"));
    }
    Ok(others)
}

/// Ends an order. Its record, and whether it has ended; `Trouble::Late` when who follows it has not ended it in time. `stopped`: who
/// waits does not want to any more, and the order may go on.
pub fn stop(orders: &Orders, id: &Id, stopped: &dyn Fn() -> bool) -> Found<(Record, bool)> {
    let limit = Instant::now() + WAIT;
    while let Some(pid) = followed(orders, id, orders.record(id).as_ref())? {
        if Instant::now() >= limit {
            return Err(Trouble::Late(format!("{id} has not ended yet")));
        }
        if stopped() {
            return wrong("interrupted: the order may go on");
        }
        if let Some(pid) = Pid::from_raw(pid) {
            let _ = kill_process(pid, Signal::TERM);
            let _ = kill_process(pid, Signal::CONT); // one that is suspended does not hear
        }
        sleep(STEP);
    }
    let mut record = orders.record(id)?;
    if !record.running() && !Why::Left.is_in(&record) && !orders.held(id.as_str())? {
        return Ok((record, true));
    }

    // Nobody follows it.
    let (pid, start) = child(record.get("child"));
    let others = unknown(id, &record)?;
    let known = pid.zip(start).filter(|_| others.is_empty());
    let over = Tree::new(known, id, orders.common()).end(&mut || ()) && others.is_empty() && !orders.held(id.as_str())?;
    record = orders.record(id)?; // its end can be written by now
    if record.running() {
        let root = match record.root(orders.common()) {
            Ok(Root::Here(root) | Root::Gone(root)) => Some(root),
            Err(error) => {
                complain(error); // Git would run what that folder says, so nothing is looked at there
                None
            }
        };
        let why = if over { None } else { Some(Why::Left) };
        let (record, written) = finish(orders, id, record, root.as_deref(), &Ended::new(Outcome::Cut, why))?;
        return Ok((record, written && over));
    }
    if over && Why::Left.is_in(&record) {
        let writes = record.get("may").text() != Some(May::Read.as_str());
        if writes && let Some(said) = creation::end(orders.common(), id.as_str(), record.get("creation").text(), true)? {
            complain(said);
        }
        record = record.with([("why", Value::Null)])?;
        orders.save(id, &record)?;
    }
    Ok((record, over))
}
