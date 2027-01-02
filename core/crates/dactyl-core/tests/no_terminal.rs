//! A computer with no free terminal says so.

#![cfg(target_os = "linux")]

mod common;

use common::*;

/// Starts the core where only `max` terminals can be open: its own devpts, in a user namespace.
fn start_with_room_for(s: &Session, max: u32) -> bool {
    if !s.program("unshare").args(["-r", "-m", "true"]).status().is_ok_and(|x| x.success()) {
        eprintln!("skipped: no user namespaces here");
        return false;
    }
    let script = format!(
        "mount -t devpts -o newinstance,max={max},ptmxmode=666 devpts /dev/pts && mount --bind /dev/pts/ptmx /dev/ptmx && exec \"$0\" server start"
    );
    assert!(s.program("unshare").args(["-r", "-m", "sh", "-c", &script, BIN]).status().unwrap().success());
    true
}

#[test]
fn no_free_terminal_is_named_and_closing_one_frees_it() {
    let s = Session::new();
    if !start_with_room_for(&s, 2) {
        return;
    }
    let first = s.json(&["run", "--bg", "sleep", "60"])["address"].as_str().unwrap().to_string();
    s.json(&["run", "--bg", "sleep", "60"]);
    let (_, full) = s.err(&["--json", "run", "--bg", "sleep", "60"]);
    let error = &full["error"];
    let message = error["message"].as_str().unwrap();
    assert!(message.contains("every terminal slot on this computer is in use"), "{full}");
    assert!(message.contains("os error 28"), "{full}");
    assert_eq!(error["hint"], "close terminals, or quit the program that holds them, to free some", "{full}");
    s.json(&["kill", &first]);
    wait_until("the slot is free again", || s.hc(&["run", "--bg", "sleep", "60"]).status.success());
}

#[test]
fn another_failure_keeps_its_words() {
    let s = Session::new();
    let (_, missing) = s.err(&["--json", "run", "--bg", "/no/such/program"]);
    assert_eq!(missing["error"]["hint"], "check the program name and cwd", "{missing}");
    assert!(!missing["error"]["message"].as_str().unwrap().contains("slot"), "{missing}");
}
